"""HTTP actions for library. Token/host checks belong to app.server."""
from pathlib import Path
from contextlib import closing
import json
import os
import secrets
from .service import save_manga_folders

def handle_manga_folders(app, self, args):
    if 'folders' in args:
        with closing(app.db()) as conn, conn:
            save_manga_folders(conn, args['folders'])
    return self.send(json.dumps(app.manga_folders()).encode(), 'application/json')


def handle_scan_manga(app, self, args):
    busy = any(engine and engine.status().get('running') for engine in (app.BATCH, app.OCR, app.TRANSLATOR))
    result = dict(added=0, errors=[], busy=True) if busy else app.scan_manga_folder()
    if not busy:
        with closing(app.db()) as conn, conn:app.library_categories(conn, refresh=True)
    return self.send(json.dumps(result).encode(), 'application/json')


def handle_library_import(app, self, args):
    if (app.BATCH and app.BATCH.status()['running']) or (app.OCR and app.OCR.status()['running']) or (app.TRANSLATOR and app.TRANSLATOR.status()['running']):
        raise ValueError('진행 중인 작업이 끝난 뒤 목록에 추가해 주세요.')
    path=Path(args['source']).expanduser().resolve()
    refs=app.pages(path)
    if not refs and path.is_dir():
        result=app.add_series_folder(str(path))
    else:
        if not refs:raise ValueError('이미지가 없는 책입니다.')
        with closing(app.db()) as conn, conn:
            existing=next((bid for bid,src in conn.execute('select id,source from books') if os.path.normcase(str(Path(src).resolve()))==os.path.normcase(str(path))),None)
            bid=existing or secrets.token_hex(32)
            if not existing:
                conn.execute('insert into books values(?,?,?,?,?)',(bid,str(path),json.dumps(refs),0,'right'))
                conn.execute('insert into book_names values(?,?,?)',(bid,app.folder_series(conn,path.parent),path.name if path.is_dir() else path.stem))
                app.import_draft(conn,bid,path,refs)
        app.export_book(bid)
        result=dict(added=0 if existing else 1,existing=1 if existing else 0,skipped=[])
    return self.send(json.dumps(result).encode(),'application/json')


def handle_add_series_folder(app, self, args):
    result = app.add_series_folder(args['source'], args.get('series',''))
    return self.send(json.dumps(result).encode(), 'application/json')


def handle_browse(app, self, args):
    path = Path(args.get("path") or str(app.ROOT.parent)).expanduser().resolve()
    if not path.is_dir():
        raise ValueError("폴더 경로를 입력해 주세요.")
    entries = []
    for item in path.iterdir():
        if item.is_dir() or item.suffix.lower() in app.EXT | {".epub", ".cbz", ".zip"}:
            entries.append(dict(name=item.name, path=str(item), folder=item.is_dir()))
    entries.sort(key=lambda item: (not item["folder"], app.natural(item["name"])))
    return self.send(json.dumps(dict(path=str(path), parent=str(path.parent), entries=entries)).encode(), "application/json")


def handle_library_categories(app, self, args):
    with closing(app.db()) as conn, conn:
        saved = app.library_categories(conn)
        groups = {group['id']: group for group in saved if group['kind'] == 'auto'}
        hidden = {key for key,group in groups.items() if group['hidden']}
        rows = conn.execute('select id,source from books').fetchall()
        category=args.get('category')
        if self.path in ('/category-create','/category-rename'):
            name=args.get('name','').strip()
            if not name or len(name)>200:
                raise ValueError('카테고리 이름은 1~200자로 입력해 주세요.')
        if self.path == '/category-create':
            existing=conn.execute('select id from manual_categories where name=?',(name,)).fetchone()
            category=existing[0] if existing else secrets.token_hex(16)
            conn.execute('insert or ignore into manual_categories values(?,?)',(category,name))
        elif self.path == '/category-rename':
            if args.get('kind')=='auto':
                group=groups.get(category)
                if not group:raise ValueError('폴더 카테고리를 찾을 수 없습니다.')
                conn.execute('insert or replace into folder_categories values(?,?)',(category,name))
                for bid in group['books']:
                    source=next(src for key,src in rows if key==bid)
                    old=app.book_name(conn,bid,source)
                    conn.execute('insert or replace into book_names values(?,?,?)',(bid,name,old['volume']))
            else:
                conn.execute('update manual_categories set name=? where id=?',(name,category))
        elif self.path in ('/category-add','/category-remove'):
            if not conn.execute('select 1 from manual_categories where id=?',(category,)).fetchone():
                raise ValueError('직접 만든 카테고리에서만 추가·제외할 수 있습니다.')
            for bid in dict.fromkeys(args.get('books',[])):
                if self.path=='/category-add':
                    if conn.execute('select 1 from books where id=?',(bid,)).fetchone():
                        conn.execute('insert or ignore into category_members values(?,?)',(category,bid))
                else:conn.execute('delete from category_members where category=? and book=?',(category,bid))
        elif self.path=='/category-restore':
            conn.execute('delete from hidden_auto_categories where path=?',(category,))
            hidden.discard(category)
        elif self.path=='/category-delete':
            app.correction_storage().delete(conn,category)
            if args.get('kind')=='auto':
                conn.execute('insert or ignore into hidden_auto_categories values(?)',(category,))
                hidden.add(category)
            conn.execute('delete from category_members where category=?',(category,))
            conn.execute('delete from manual_categories where id=?',(category,))
        result = saved if self.path == '/library-categories' else app.library_categories(conn)
    return self.send(json.dumps(result).encode(),'application/json')


def handle_categories(app, self, args):
    with closing(app.db()) as conn:
        names = [r[0] for r in conn.execute("select name from categories order by name")]
    return self.send(json.dumps(names).encode(), "application/json")


def handle_create_category(app, self, args):
    series = args.get("series", "").strip()
    if not series or len(series) > 200:
        raise ValueError("분류 이름은 1~200자로 입력해 주세요.")
    with closing(app.db()) as conn, conn:
        conn.execute("insert or ignore into categories values(?)", (series,))
        if self.path == "/move-book":
            row = conn.execute("select source from books where id=?", (args["book"],)).fetchone()
            if row is None:
                raise ValueError("책을 찾을 수 없습니다.")
            old = app.book_name(conn, args["book"], row[0])
            volume = old["volume"] or Path(row[0]).name
            conn.execute("insert or replace into book_names values(?,?,?)", (args["book"], series, volume))
    if self.path == "/move-book":
        app.export_book(args["book"])
    return self.send(b"true", "application/json")


def handle_rename_series(app, self, args):
    series = args.get("series", "").strip()
    if not series or len(series) > 200:
        raise ValueError("작품명은 1~200자로 입력해 주세요.")
    with closing(app.db()) as conn, conn:
        conn.execute("delete from categories where name=?", (args["old_series"],))
        conn.execute("insert or ignore into categories values(?)", (series,))
        conn.execute('create table if not exists folder_categories(path text primary key,series text not null)')
        # Capture the parent association before changing its display name.
        for bid, source in conn.execute('select id,source from books').fetchall():
            if app.book_name(conn,bid,source)['series'] == args['old_series']:
                app.folder_series(conn,Path(source).parent)
        conn.execute('update folder_categories set series=? where series=?',(series,args['old_series']))
        matches = [(bid, app.book_name(conn, bid, source)) for bid, source in
                   conn.execute("select id,source from books").fetchall()]
        matches = [(bid, name) for bid, name in matches if name["series"] == args["old_series"]]
        for bid, name in matches:
            conn.execute("insert or replace into book_names values(?,?,?)",
                         (bid, series, name["volume"]))
    for bid, name in matches:
        app.export_book(bid)
    return self.send(json.dumps(dict(books=[bid for bid, name in matches], series=series)).encode(), "application/json")


def handle_rename_book(app, self, args):
    series = args.get("series", "").strip()
    volume = args.get("volume", "").strip()
    if not series or len(series) > 200 or len(volume) > 80:
        raise ValueError("작품명은 1~200자, 권수는 80자 이내로 입력해 주세요.")
    with closing(app.db()) as conn, conn:
        row = conn.execute("select source,refs from books where id=?", (args["book"],)).fetchone()
        if row is None:
            raise ValueError("목록에서 삭제된 책입니다.")
        source = row[0]
        requested = args.get("source", source).strip().strip('"')
        if requested != source:
            path = Path(requested).expanduser()
            if not path.is_absolute():
                raise ValueError("원본의 전체 경로를 입력해 주세요.")
            path = path.resolve()
            if not path.exists():
                raise ValueError("입력한 경로를 찾을 수 없습니다.")
            registered = json.loads(row[1])
            new_refs = app.pages(path, preferred=registered)
            if new_refs != registered:
                raise ValueError("새 원본의 페이지 파일명 또는 순서가 기존 책과 다릅니다. 동일한 페이지 구성을 가진 경로를 선택해 주세요.")
            for other_id, other_source in conn.execute("select id,source from books"):
                if other_id != args["book"] and os.path.normcase(str(Path(other_source).resolve())) == os.path.normcase(str(path)):
                    raise ValueError("이미 다른 항목에 등록된 경로입니다.")
            source = str(path)
            conn.execute("update books set source=? where id=?", (source, args["book"]))
        conn.execute("insert or replace into book_names values(?,?,?)",
                     (args["book"], series, volume))
        if 'author' in args:
            names=[args['author'].get(lang,'').strip() for lang in ('ja','en','ko')]
            if any(len(value)>200 for value in names):raise ValueError('작가 이름은 200자 이내로 입력해 주세요.')
            conn.execute('insert or replace into book_authors values(?,?,?,?)',(args['book'],*names))
        result = dict(**app.book_name(conn, args["book"], source), source=source,author=app.book_author(conn,args["book"]))
    app.export_book(args["book"])
    return self.send(json.dumps(result).encode(), "application/json")


def handle_delete_library(app, self, args):
    with closing(app.db()) as conn, conn:
        conn.execute('begin immediate')
        series = args.get('series')
        if series is not None:
            ids = [bid for bid,source in conn.execute('select id,source from books').fetchall()
                   if app.book_name(conn,bid,source)['series'] == series]
        else:
            ids = list(dict.fromkeys(args.get('books',[])))
        for bid in ids:
            app.clear_redo(conn,bid)
            for table in ('book_authors','edit_history','bookmarks','reading_views','reading_history','translation_proposals','ocr_completed','dismissed_drafts','book_names','cards'):
                conn.execute('delete from '+table+' where book=?',(bid,))
            conn.execute('delete from books where id=?',(bid,))
        if series is not None:
            conn.execute('delete from categories where name=?',(series,))
        app.correction_storage().cleanup(conn)
    return self.send(json.dumps(dict(deleted=ids)).encode(),'application/json')


def handle_delete_book(app, self, args):
    with closing(app.db()) as conn, conn:
        conn.execute('delete from edit_history where book=?',(args['book'],))
        app.clear_redo(conn,args['book'])
        conn.execute('delete from bookmarks where book=?',(args['book'],))
        conn.execute('delete from reading_views where book=?',(args['book'],))
        conn.execute('delete from reading_history where book=?',(args['book'],))
        conn.execute("delete from translation_proposals where book=?", (args["book"],))
        conn.execute("delete from ocr_completed where book=?", (args["book"],))
        conn.execute("delete from dismissed_drafts where book=?", (args["book"],))
        conn.execute("delete from book_names where book=?", (args["book"],))
        conn.execute("delete from cards where book=?", (args["book"],))
        conn.execute("delete from books where id=?", (args["book"],))
        app.correction_storage().cleanup(conn)
    return self.send(b"true", "application/json")


def handle_library_view(app, self, args):
    entries = app.library_entries()
    with closing(app.db()) as conn, conn:
        categories = app.library_categories(conn)
        row = conn.execute("select value from ui_settings where key='library_order'").fetchone()
        order = json.loads(row[0]) if row else {}
    return self.send(json.dumps(dict(entries=entries,categories=categories,order=order)).encode(), 'application/json')


def handle_library(app, self, args):
    return self.send(json.dumps(app.library_entries()).encode(), "application/json")
