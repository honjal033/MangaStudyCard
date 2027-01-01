"""Browse one live directory at a time. Opening a book is a separate operation."""
from contextlib import closing
from pathlib import Path
import hashlib
import json
import os
import secrets
from .service import save_manga_folders
from features.cards.page_alignment import PageListChanged

ARCHIVES = {'.epub', '.cbz', '.zip'}


def initialize_favorites(conn):
    if conn.execute("select 1 from sqlite_master where type='table' and name='library_favorites'").fetchone():
        return
    conn.execute('create table library_favorites(path text primary key collate nocase, kind text not null)')
    tables = {name for name, in conn.execute("select name from sqlite_master where type='table'")}
    if {'manual_categories', 'category_members'} <= tables:
        # Older libraries could keep favorite volumes in a user-created category.
        rows = conn.execute("""select b.source from books b join category_members m on b.id=m.book
            join manual_categories c on c.id=m.category where lower(trim(c.name)) in ('즐겨찾기','favorites','favourites')""")
        conn.executemany('insert or ignore into library_favorites values(?,?)',
                         ((str(Path(source)), 'book') for source, in rows))


def directory_entries(app, path):
    entries, image_count = [], 0
    with os.scandir(path) as children:
        for child in children:
            if child.is_dir():
                if child.name == '.mscd-trash':
                    continue
                kind = 'folder'
            elif Path(child.name).suffix.lower() in ARCHIVES:
                kind = 'book'
            else:
                image_count += Path(child.name).suffix.lower() in app.EXT and child.is_file()
                continue
            entries.append(dict(name=child.name, path=child.path, kind=kind))
    entries.sort(key=lambda entry: (entry['kind'] != 'folder', app.natural(entry['name'])))
    return entries, image_count


def register_book(app, conn, path, *, offer_alignment=False):
    path = Path(path).resolve()
    if not path.is_dir() and (not path.is_file() or path.suffix.lower() not in app.EXT | ARCHIVES):
        raise ValueError('이미지 폴더 또는 지원되는 만화 파일을 선택해 주세요.')
    row = conn.execute('select id,refs from books where source=? collate nocase', (str(path),)).fetchone()
    if row is None:
        # Older databases may use forward slashes or different Unicode casing on Windows.
        existing = next((bid for bid,source in conn.execute('select id,source from books')
                         if Path(source) == path), None)
        if existing:
            row = conn.execute('select id,refs from books where id=?', (existing,)).fetchone()
    registered = json.loads(row[1]) if row else None
    refs = app.pages(path, preferred=registered)
    if not refs:
        raise ValueError('페이지 이미지가 없는 작품입니다: ' + path.name)
    if row:
        if registered != refs:
            try:
                app.card_storage().load(conn, row[0], updated_refs=refs)
            except PageListChanged:
                if offer_alignment:
                    return dict(alignment_book=row[0])
                raise
        return row[0]
    book = hashlib.sha256(str(path).casefold().encode()).hexdigest()
    if conn.execute('select 1 from books where id=?', (book,)).fetchone():
        book = secrets.token_hex(32)
    series = app.folder_series(conn, path.parent) or path.name
    volume = path.name if path.is_dir() else path.stem
    conn.execute('insert into books values(?,?,?,?,?)', (book, str(path), json.dumps(refs), 0, 'split'))
    conn.execute('insert into book_names values(?,?,?)', (book, series, volume))
    conn.execute('insert or ignore into categories values(?)', (series,))
    return book


def folder_view(app, args):
    metadata = {}
    with closing(app.db()) as conn:
        roots = [Path(p) for p in app.manga_folders(conn)]
        favorites = dict(conn.execute('select path,kind from library_favorites order by path collate nocase'))
        if args.get('include_recent'):
            # Only the top-level list needs history. Use saved metadata even for offline volumes.
            rows = conn.execute("""select b.id,b.source,b.page,json_array_length(b.refs)
                from reading_history h join books b on b.id=h.book
                order by h.last_read desc,h.book limit 5""")
            metadata['recent'] = [dict(source=source, title=app.book_name(conn,bid,source)['title'],
                                       page=page+1, total_pages=total) for bid,source,page,total in rows]
    if args.get('favorites'):
        entries = [dict(path=p, name=Path(p).name or p, kind='folder' if kind=='book' and Path(p).is_dir() else kind, favorite=True)
                   for p, kind in favorites.items()]
        entries.sort(key=lambda entry: (entry['kind'] != 'folder', app.natural(entry['name'])))
        return dict(path='', root='', entries=entries, parent=None, images=0, **metadata)
    requested = args.get('path')
    path = Path(requested).resolve() if requested else (roots[0] if requested is None and len(roots)==1 else None)
    allowed = list(roots)
    favorite_root = args.get('favorite_root')
    if favorite_root in favorites and (favorites[favorite_root] == 'folder' or Path(favorite_root).is_dir()):
        allowed.append(Path(favorite_root))
    root = max((r for r in allowed if path and (path==r or r in path.parents)), key=lambda r:len(r.parts), default=None)
    starred = {os.path.normcase(p) for p in favorites}
    if root is None:
        entries = [dict(path=str(p), name=p.name or str(p), kind='folder') for p in roots]
        result = dict(path='', root='', parent=None, images=0, entries=entries)
    else:
        parent = '' if path==root else str(path.parent)
        result = dict(path=str(path), root=str(root), parent=parent, entries=[], images=0)
        try:
            # Stable folders need only a directory stat during foreground polling.
            stamp = hashlib.sha256(repr((path, path.stat().st_mtime_ns, roots, favorites)).encode()).hexdigest()
            if stamp == args.get('stamp'):
                return dict(unchanged=True, **metadata)
            result['entries'], result['images'] = directory_entries(app, path)
            result['stamp'] = stamp
        except OSError as exc:
            result['error'] = '폴더를 열 수 없습니다. 경로 또는 드라이브 연결을 확인해 주세요. ' + str(exc)
        if result['images']:
            result['volume'] = dict(path=str(path), name=path.name or str(path), kind='pages',
                                    images=result['images'], favorite=os.path.normcase(str(path)) in starred)
    for entry in result['entries']:
        entry['favorite'] = os.path.normcase(entry['path']) in starred
    return dict(result, **metadata)


def handle_explorer(app, handler, args):
    if handler.path == '/library-folder':
        result = folder_view(app, args)
    elif handler.path == '/library-favorite':
        path = args['path']
        with closing(app.db()) as conn, conn:
            if args['enabled']:
                target = Path(path).resolve()
                kind = args['kind']
                if kind not in ('folder','book','pages') or not target.exists():
                    raise ValueError('즐겨찾기에 추가할 항목을 찾을 수 없습니다.')
                conn.execute('insert or replace into library_favorites values(?,?)',
                             (str(target), 'folder' if target.is_dir() else 'book'))
            else:
                conn.execute('delete from library_favorites where path=?', (path,))
        result = True
    elif handler.path == '/library-pick':
        path = Path(args['path']).resolve()
        if not path.exists():
            raise ValueError('선택한 경로를 찾을 수 없습니다.')
        if args.get('parent_for_file') and path.is_file():
            path = path.parent
        if path.is_dir():
            with closing(app.db()) as conn, conn:
                conn.execute('begin immediate')
                roots = [Path(p) for p in app.manga_folders(conn)]
                if not any(p==path or p in path.parents for p in roots):
                    save_manga_folders(conn, [str(p) for p in [*roots,path]])
        result = dict(path=str(path), folder=path.is_dir())
        if result['folder'] and not args.get('parent_for_file'):
            with os.scandir(path) as children:
                result['has_images'] = any(Path(child.name).suffix.lower() in app.EXT and child.is_file() for child in children)
    else:
        folders = set(args.get('folders', []))
        paths = []
        for source in args['paths']:
            if source not in folders:
                paths.append(source)
                continue
            found = []
            for directory, subdirs, files in os.walk(source):
                subdirs.sort(key=app.natural)
                if any(Path(name).suffix.lower() in app.EXT for name in files):
                    found.append(directory)
                    if directory == source and args.get('direct_image_folders') is True:
                        # An explicitly selected image folder represents its own volume.
                        break
                found.extend(str(Path(directory)/name) for name in sorted(files,key=app.natural)
                             if Path(name).suffix.lower() in ARCHIVES)
            if not found:
                raise ValueError('폴더 안에 읽을 수 있는 만화가 없습니다: ' + source)
            paths.extend(found)
        with closing(app.db()) as conn, conn:
            conn.execute('begin immediate')
            result = [register_book(app,conn,path,offer_alignment=args.get('offer_alignment') is True) for path in dict.fromkeys(paths)]
    return handler.send(json.dumps(result).encode(), 'application/json')
