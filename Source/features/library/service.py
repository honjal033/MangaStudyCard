"""features / library / service: explicit application services; no process-wide reader globals."""
from xml.etree import ElementTree as ET
from pathlib import Path
from contextlib import closing
import hashlib
import json
import os
import secrets
import zipfile

def initialize_library_summaries(app, conn):
    conn.execute('CREATE TABLE IF NOT EXISTS library_summaries(book TEXT PRIMARY KEY,translated INTEGER NOT NULL)')
    # Mutations invalidate only the affected title; export refreshes it from already-loaded rows.
    conn.execute('CREATE TRIGGER IF NOT EXISTS library_summary_insert AFTER INSERT ON cards BEGIN DELETE FROM library_summaries WHERE book=NEW.book; END')
    conn.execute('CREATE TRIGGER IF NOT EXISTS library_summary_update AFTER UPDATE ON cards BEGIN DELETE FROM library_summaries WHERE book=OLD.book OR book=NEW.book; END')
    conn.execute('CREATE TRIGGER IF NOT EXISTS library_summary_delete AFTER DELETE ON cards BEGIN DELETE FROM library_summaries WHERE book=OLD.book; END')
    conn.execute('CREATE TRIGGER IF NOT EXISTS library_summary_book_delete AFTER DELETE ON books BEGIN DELETE FROM library_summaries WHERE book=OLD.id; END')


def library_entries(app):
    with closing(app.db()) as conn,conn:
        app.initialize_library_summaries(conn)
        rows=conn.execute("""select b.id,b.source,b.page,b.refs,n.series,n.volume,a.ja,a.en,a.ko,
            s.translated,coalesce(h.last_read,0) from books b
            left join book_names n on n.book=b.id left join book_authors a on a.book=b.id
            left join library_summaries s on s.book=b.id left join reading_history h on h.book=b.id
            order by b.source""").fetchall()
    entries=[]
    for bid,source,page,refs,series,volume,ja,en,ko,count,last_read in rows:
        if series is None:series=Path(source).name
        volume=volume or ''
        entries.append(dict(book=bid,source=source,series=series,volume=volume,title=series+(' - '+volume if volume else ''),
                            author=dict(ja=ja or '',en=en or '',ko=ko or ''),page=page+1,total_pages=len(json.loads(refs)),translated=count,last_read=last_read))
    return entries


def build_library_categories(app, rows, roots, names, hidden, manual, members):
    """Build from saved paths only: never stat/resolve a source or open a card file."""
    roots = [Path(os.path.abspath(path)) for path in roots]
    paths = {bid: Path(os.path.abspath(source)) for bid, source, series in rows}
    parent_names = {}
    for bid, source, series in rows:
        if series is not None:
            parent_names.setdefault(os.path.normcase(str(paths[bid].parent)), set()).add(series)
    def group_for(path):
        key = os.path.normcase(str(path))
        fallback = parent_names.get(key, set())
        name = names.get(key, next(iter(fallback)) if len(fallback) == 1 else path.name)
        return dict(id=key, name=name, kind='auto', path=str(path), books=[])
    groups = {}
    for bid, path in paths.items():
        parent = path.parent
        key = os.path.normcase(str(parent))
        if key not in groups:
            groups[key] = group_for(parent)
        groups[key]['books'].append(bid)
    direct_paths = [Path(group['path']) for group in groups.values()]
    for parent in direct_paths:
        boundaries = [root for root in roots if root == parent or root in parent.parents]
        boundaries.extend(path for path in direct_paths if path in parent.parents)
        if not boundaries:
            continue
        boundary = min(boundaries, key=lambda path: len(path.parts))
        for ancestor in parent.parents:
            if ancestor == boundary or boundary not in ancestor.parents:
                break
            key = os.path.normcase(str(ancestor))
            if key not in groups:
                groups[key] = group_for(ancestor)
    ancestors_by_book = {bid: set(path.parents) for bid, path in paths.items()}
    for key, group in groups.items():
        ancestors = (os.path.normcase(str(path)) for path in Path(group['path']).parents)
        group['parent'] = next((key for key in ancestors if key in groups and key not in hidden), None)
        group['descendant_books'] = [bid for bid, ancestors in ancestors_by_book.items() if Path(group['path']) in ancestors]
        group['hidden'] = key in hidden
    result = list(groups.values())
    for cid, name in manual:
        result.append(dict(id=cid, name=name, kind='manual', books=[bid for category, bid in members if category == cid]))
    return result


def library_categories(app, conn, refresh=False):
    """Persist the last category tree in the existing DB; metadata edits invalidate it."""
    conn.execute('create table if not exists manual_categories(id text primary key,name text not null)')
    conn.execute('create table if not exists category_members(category text,book text,primary key(category,book))')
    conn.execute('create table if not exists hidden_auto_categories(path text primary key)')
    conn.execute('create table if not exists library_category_snapshot(id integer primary key check(id=1),signature text not null,body text not null)')
    row = conn.execute("select value from ui_settings where key='manga_folders'").fetchone()
    roots = json.loads(row[0]) if row else [str(app.USER_DATA / 'manga')]
    rows = conn.execute('select b.id,b.source,n.series from books b left join book_names n on n.book=b.id order by b.id').fetchall()
    names = dict(conn.execute('select path,series from folder_categories order by path'))
    hidden = [r[0] for r in conn.execute('select path from hidden_auto_categories order by path')]
    manual = conn.execute('select id,name from manual_categories order by name,id').fetchall()
    members = conn.execute('select m.category,m.book from category_members m join books b on b.id=m.book order by m.category,m.book').fetchall()
    signature = hashlib.sha256(json.dumps([rows,roots,names,hidden,manual,members],ensure_ascii=False).encode()).hexdigest()
    cached = conn.execute('select signature,body from library_category_snapshot where id=1').fetchone()
    if not refresh and cached and cached[0] == signature:
        return json.loads(cached[1])
    result = app.build_library_categories(rows,roots,names,set(hidden),manual,members)
    conn.execute('insert or replace into library_category_snapshot values(1,?,?)',(signature,json.dumps(result,ensure_ascii=False)))
    return result


def folder_series(app, conn, folder, requested=''):
    conn.execute('create table if not exists folder_categories(path text primary key,series text not null)')
    folder = Path(folder).resolve()
    key = os.path.normcase(str(folder))
    row = conn.execute('select series from folder_categories where path=?',(key,)).fetchone()
    if requested.strip():
        name = requested.strip()
    elif row:
        return row[0]
    else:
        # Reuse a renamed category already assigned to books under this parent.
        names = {name for source,name in conn.execute('select b.source,n.series from books b join book_names n on b.id=n.book')
                 if os.path.normcase(os.path.abspath(Path(source).parent)) == key}
        name = next(iter(names)) if len(names)==1 else folder.name
    conn.execute('insert or replace into folder_categories values(?,?)',(key,name))
    return name


def add_series_folder(app, source, series=''):
    folder = Path(source).expanduser().resolve()
    if not folder.is_dir():
        raise ValueError('여러 권이 들어 있는 상위 폴더를 선택해 주세요.')
    requested_series = series.strip()
    series = requested_series or folder.name
    if not series or len(series) > 200:
        raise ValueError('작품명은 1~200자로 입력해 주세요.')
    candidates = sorted((p for p in folder.iterdir() if p.is_dir() or p.suffix.lower() in {'.zip','.cbz','.epub'}), key=lambda p:app.natural(p.name))
    if app.pages(folder):
        candidates.insert(0, folder)
    added, existing, skipped = [], [], []
    with closing(app.db()) as conn, conn:
        series = app.folder_series(conn, folder, requested_series)
        known = {os.path.normcase(str(Path(src).resolve())):bid for bid,src in conn.execute('select id,source from books')}
        for path in candidates:
            try:
                refs = app.pages(path)
                if not refs:
                    skipped.append(dict(name=path.name,reason='이미지 없음'));continue
            except (OSError,ValueError,KeyError,zipfile.BadZipFile,ET.ParseError) as exc:
                skipped.append(dict(name=path.name,reason=str(exc)));continue
            bid = known.get(os.path.normcase(str(path.resolve())))
            if bid:
                old_name = conn.execute('select volume from book_names where book=?',(bid,)).fetchone()
                volume = (old_name[0] if old_name else '') or (path.name if path.is_dir() else path.stem)
                conn.execute('insert or replace into book_names values(?,?,?)',(bid,series,volume))
                existing.append(bid)
                continue
            bid = hashlib.sha256(str(path).casefold().encode()).hexdigest()
            if conn.execute('select 1 from books where id=?',(bid,)).fetchone():
                bid = secrets.token_hex(32)
            conn.execute('insert into books values(?,?,?,?,?)',(bid,str(path),json.dumps(refs),0,'right'))
            volume = path.name if path.is_dir() else path.stem
            conn.execute('insert into book_names values(?,?,?)',(bid,series,volume))
            added.append(bid)
        if added or existing:
            conn.execute('insert or ignore into categories values(?)',(series,))
    return dict(series=series,added=len(added),existing=len(existing),skipped=skipped)


def manga_folders(app, conn=None):
    if conn is None:
        with closing(app.db()) as db:
            return manga_folders(app, db)
    row = conn.execute("select value from ui_settings where key='manga_folders'").fetchone()
    return json.loads(row[0]) if row else []


def save_manga_folders(conn, paths):
    if not isinstance(paths, list) or any(not isinstance(p, str) or not p.strip() for p in paths):
        raise ValueError('폴더 경로를 확인해 주세요.')
    paths = [str(p) for p in dict.fromkeys(Path(p.strip()).expanduser().resolve() for p in paths)]
    conn.execute('insert or replace into ui_settings values(?,?)', ('manga_folders',json.dumps(paths)))


def scan_manga_folder(app):
    result = dict(added=0, errors=[])
    for source in app.manga_folders():
        folder = Path(source)
        if not folder.is_dir():
            result['errors'].append(dict(name=source, reason='폴더를 찾을 수 없습니다.'))
            continue
        scanned = app.scan_manga_path(folder)
        result['added'] += scanned['added']
        result['errors'].extend(scanned['errors'])
    return result


def scan_manga_path(app, folder):
    added, errors = [], []
    with closing(app.db()) as conn, conn:
        known = {os.path.normcase(str(Path(source).resolve())) for source, in conn.execute('select source from books')}
        for directory, subdirs, files in os.walk(folder, followlinks=False):
            subdirs.sort(key=app.natural)
            parent = Path(directory)
            candidates = [parent / name for name in sorted(files, key=app.natural)
                          if Path(name).suffix.lower() in {'.zip', '.cbz', '.epub'}]
            if any(Path(name).suffix.lower() in app.EXT for name in files):
                candidates.insert(0, parent)
                subdirs[:] = []
            for path in candidates:
                key = os.path.normcase(str(path.resolve()))
                if key in known:
                    continue
                conn.execute('savepoint manga_import')
                try:
                    refs = app.pages(path)
                    if not refs:
                        continue
                    bid = secrets.token_hex(32)
                    conn.execute('insert into books values(?,?,?,?,?)', (bid, str(path.resolve()), json.dumps(refs), 0, 'right'))
                    conn.execute('insert into book_names values(?,?,?)',
                                 (bid, app.folder_series(conn, path.parent), path.name if path.is_dir() else path.stem))
                    known.add(key)
                    added.append(bid)
                except (OSError, ValueError, KeyError, zipfile.BadZipFile, ET.ParseError) as exc:
                    conn.execute('rollback to manga_import')
                    errors.append(dict(name=str(path.relative_to(folder)), reason=str(exc)))
                finally:
                    conn.execute('release manga_import')
    return dict(added=len(added), errors=errors)


def book_name(app, conn, book, source):
    row = conn.execute("select series,volume from book_names where book=?", (book,)).fetchone()
    series, volume = row if row else (Path(source).name, "")
    return dict(series=series, volume=volume, title=series + (" - " + volume if volume else ""))


def book_author(app, conn, book):
    row=conn.execute('select ja,en,ko from book_authors where book=?',(book,)).fetchone()
    return dict(zip(('ja','en','ko'),row or ('','','')))
