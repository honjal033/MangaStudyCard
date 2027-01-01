"""HTTP actions for viewer. Token/host checks belong to app.server."""
from pathlib import Path
from contextlib import closing
import json
import os
import time
from features.library.explorer import directory_entries
from .service import normalize_view

def handle_bookmarks(app, self, args):
    with closing(app.db()) as conn, conn:
        if self.path != '/bookmarks':
            bid, page = args['book'], int(args['page'])
            if self.path == '/bookmark-add':
                row = conn.execute('select refs from books where id=?',(bid,)).fetchone()
                if not row or not 0 <= page < len(json.loads(row[0])):
                    raise ValueError('책갈피를 추가할 페이지를 찾을 수 없습니다.')
                saved = conn.execute('select settings from reading_views where book=?',(bid,)).fetchone()
                view = normalize_view(args.get('view', json.loads(saved[0]) if saved else None))
                conn.execute('insert into bookmarks(book,page,created,view) values(?,?,?,?) '
                             'on conflict(book,page) do update set created=excluded.created,view=excluded.view',
                             (bid,page,time.time(),json.dumps(view)))
            else:
                conn.execute('delete from bookmarks where book=? and page=?',(bid,page))
        result=[dict(book=bid,page=page,title=app.book_name(conn,bid,source)['title'])
                for bid,page,source in conn.execute('select m.book,m.page,b.source from bookmarks m join books b on b.id=m.book order by m.created desc')]
    return self.send(json.dumps(result).encode(),'application/json')


def handle_reading_touch(app, self, args):
    with closing(app.db()) as conn, conn:
        if conn.execute('select 1 from books where id=?',(args['book'],)).fetchone():
            conn.execute('insert or replace into reading_history values(?,?)',(args['book'],time.time()))
            if 'view' in args:
                conn.execute('insert or replace into reading_views values(?,?)',(args['book'],json.dumps(normalize_view(args['view']))))
                conn.execute('update books set page=? where id=?',(int(args['page']),args['book']))
            # Only an explicit committed direction changes the app-wide preference.
            if args.get('save_direction') is True and 'view' in args:
                direction=normalize_view(args['view'])['reverseSpread']
                conn.execute('create table if not exists ui_settings(key text primary key,value text not null)')
                conn.execute('insert or replace into ui_settings values(?,?)',('viewer_reverse_spread','1' if direction else '0'))
            app.trim_reading_history(conn)
    return self.send(b'true','application/json')


def handle_volume_list(app, self, args):
    with closing(app.db()) as conn:
        rows = conn.execute('select b.id,b.source,n.volume from books b left join book_names n on n.book=b.id').fetchall()
    source = next((Path(source) for bid,source,_ in rows if bid == args['book']), None)
    current = source.parent if source else None
    volumes = [dict(book=bid, volume=volume or Path(source).stem) for bid,source,volume in rows if Path(source).parent == current]
    roots = [Path(path) for path in app.manga_folders()]
    if source in roots:
        volumes = [item for item in volumes if item['book']==args['book']]
    elif source and source.suffix.lower() not in app.EXT and any(root in source.parents for root in roots):
        known = {Path(path): (bid, name) for bid,path,name in rows}
        volumes = []
        entries, _ = directory_entries(app, current)
        for entry in entries:
            path = Path(entry['path'])
            if entry['kind']=='folder':
                try:
                    with os.scandir(path) as children:
                        if not any(Path(child.name).suffix.lower() in app.EXT and child.is_file() for child in children):
                            continue
                except OSError:
                    continue
            bid, name = known.get(path, (None,None))
            volumes.append(dict(book=bid, source=str(path), volume=name or path.stem))
    return self.send(json.dumps(volumes).encode(), 'application/json')
