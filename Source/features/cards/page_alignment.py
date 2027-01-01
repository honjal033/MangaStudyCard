"""Edit subtitle slots and remove individual pages from folder books."""
from contextlib import closing, ExitStack
from collections import defaultdict, deque
from pathlib import Path
import hashlib
import json
from app.guards import require_editable_book


class PageListChanged(ValueError):
    def __init__(self, message='원본의 페이지 목록이 변경되었습니다. 자막 페이지 편집에서 배치를 맞춰 주세요.'):
        super().__init__(message)


def page_state(app, conn, book):
    storage = app.card_storage()
    staged = None
    try:
        storage.load(conn, book, persist_upgrade=False)
    except PageListChanged:
        staged = storage.stage_layout_source(conn, book)
    row = conn.execute('select refs,source from books where id=?', (book,)).fetchone()
    if not row:
        raise ValueError('작품을 찾을 수 없습니다.')
    rows = conn.execute('select page,body from cards where book=? order by page', (book,)).fetchall()
    registered = json.loads(row[0])
    actual = app.pages(Path(row[1]), preferred=registered)
    if not actual:
        raise ValueError('페이지 이미지가 없는 작품입니다.')
    completed = [p for p, in conn.execute('select page from ocr_completed where book=? order by page', (book,))]
    sync = conn.execute('select path,digest from study_card_sync where book=?', (book,)).fetchone()
    revision = hashlib.sha256(json.dumps([row, actual, rows, completed, sync, staged], ensure_ascii=False).encode()).hexdigest()
    return registered, staged or registered, actual, dict(rows), completed, revision


def remap_completed(conn, book, targets):
    done = [targets[p] for p, in conn.execute('select page from ocr_completed where book=?', (book,)) if p in targets]
    conn.execute('delete from ocr_completed where book=?', (book,))
    conn.executemany('insert into ocr_completed values(?,?)', ((book, p) for p in done))


def update_proposals(conn, book, card_pages):
    rows = conn.execute('select id,card,page from translation_proposals where book=?', (book,)).fetchall()
    for proposal, card, old in rows:
        if card not in card_pages:
            conn.execute('delete from translation_proposals where id=?', (proposal,))
        elif old != card_pages[card]:
            conn.execute('update translation_proposals set page=? where id=?', (card_pages[card],proposal))


def rebind_images(conn, book, old_refs, refs, *, manual=False):
    """Follow surviving image filenames for reading position and bookmarks."""
    indices = defaultdict(deque)
    for i, name in enumerate(refs):
        indices[name].append(i)
    targets = {i: indices[name].popleft() for i, name in enumerate(old_refs) if indices[name]}
    if not targets and not manual:
        raise PageListChanged()
    def nearest(page):
        if not targets:
            return min(max(0,page), len(refs)-1)
        if page in targets:
            return targets[page]
        return targets[min(targets, key=lambda i: (abs(i-page), i < page))]
    page, = conn.execute('select page from books where id=?', (book,)).fetchone()
    conn.execute('update books set refs=?, page=? where id=?', (json.dumps(refs), nearest(page), book))
    marks = conn.execute('select page,created,view from bookmarks where book=? order by created desc', (book,)).fetchall()
    conn.execute('delete from bookmarks where book=?', (book,))
    # A bookmark on a surviving image takes priority if two locations collapse.
    marks.sort(key=lambda mark: mark[0] not in targets)
    conn.executemany('insert or ignore into bookmarks(book,page,created,view) values(?,?,?,?)',
                     ((book, nearest(p), created, view) for p, created, view in marks))
    return targets


def move_to_trash(app, conn, book, name, rollback):
    folder = app.card_storage().book_source(conn, book)
    if not folder.is_dir() or Path(name).name != name or Path(name).suffix.lower() not in app.EXT:
        raise ValueError('이미지 폴더에서만 페이지를 삭제할 수 있습니다.')
    image = folder / name
    trash = folder / '.mscd-trash'
    trash.mkdir(exist_ok=True)
    if trash.resolve() != folder.resolve() / trash.name or image.is_symlink():
        raise ValueError('연결된 경로의 이미지는 이동할 수 없습니다.')
    target = trash / (name + '.deleted')
    index = 1
    while target.exists() or target.is_symlink():
        target = trash / (name + '.' + str(index) + '.deleted')
        index += 1
    image.rename(target)
    # Restore the image if exporting the companion file or committing the DB fails.
    rollback.callback(target.rename, image)


def apply_layout(app, conn, book, args, rollback):
    registered, original, refs, rows, _, revision = page_state(app, conn, book)
    if args.get('revision') != revision:
        raise ValueError('편집 중 페이지나 카드가 바뀌었습니다. 창을 다시 열어 주세요.')
    layout = args.get('layout')
    if 'deletePage' in args:
        page = args['deletePage']
        if registered != original or original != refs:
            raise PageListChanged()
        if type(page) is not int or not 0 <= page < len(refs) or len(refs) < 2:
            raise ValueError('삭제할 페이지를 확인해 주세요. 마지막 한 쪽은 삭제할 수 없습니다.')
        move_to_trash(app, conn, book, refs[page], rollback)
        layout = [i for i in range(len(refs)) if i != page]
        refs = [refs[i] for i in layout]
    if not isinstance(layout,list) or len(layout) != len(refs):
        raise ValueError('이미지 쪽수와 자막 배치를 확인해 주세요.')
    sources = [i for i in layout if i is not None]
    if any(type(i) is not int or not 0 <= i < len(original) for i in sources) or len(set(sources)) != len(sources):
        raise ValueError('원래 자막 페이지는 한 곳에만 배치할 수 있습니다.')
    if registered != refs:
        rebind_images(conn, book, registered, refs, manual=True)
    targets = {old:new for new,old in enumerate(layout) if old is not None}
    card_pages = {}
    excluded = []
    for old,body in rows.items():
        new = targets.get(old)
        draft_moved = new is None or new != old or original[old] != refs[new]
        for card in json.loads(body):
            if new is not None:
                card_pages[card['id']] = new
            if draft_moved and card.get('draft_key'):
                excluded.append((book,card['draft_key']))
    conn.executemany('insert or ignore into dismissed_drafts values(?,?)',excluded)
    conn.execute('delete from cards where book=?',(book,))
    conn.executemany('insert into cards values(?,?,?)',((book,targets[p],body) for p,body in rows.items() if p in targets))
    remap_completed(conn,book,targets)
    update_proposals(conn,book,card_pages)
    # Old per-page undo entries must not restore cards to a different image.
    conn.executemany('delete from edit_history where book=? and page=?',
                     ((book,p) for p in range(len(original)) if targets.get(p)!=p))
    app.clear_redo(conn,book)
    app._box_module.cleanup(conn,book)
    return original, layout


def handle_page_alignment(app, handler, args):
    book = args['book']
    if 'layout' in args or 'deletePage' in args:
        require_editable_book(app,book)
        with ExitStack() as rollback:
            app.export_book(book, edit_pages=lambda conn: apply_layout(app,conn,book,args,rollback))
            rollback.pop_all()
        result = True
    else:
        try:
            app.prepare_book(book)
        except PageListChanged:
            # First-time mismatches can be previewed before any import is committed.
            pass
        with closing(app.db()) as conn, conn:
            conn.execute('begin immediate')
            registered,original,refs,rows,completed,revision = page_state(app,conn,book)
            captions = {}
            for page,body in rows.items():
                cards = sorted(json.loads(body), key=caption_order)
                captions[page] = [c.get('translation') or c.get('original') or c.get('reading') or '(빈 카드)' for c in cards]
            result = dict(refs=refs, sources=original, captions=captions, occupied=sorted(set(completed).union(rows)), revision=revision)
            if original != registered:
                conn.rollback()
    return handler.send(json.dumps(result).encode(),'application/json')


def caption_order(card):
    value = card.get('order', card.get('rank', 0))
    return value if isinstance(value,(int,float)) else 0
