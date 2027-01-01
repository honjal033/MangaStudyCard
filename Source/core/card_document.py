"""core / card_document: explicit application services; no process-wide reader globals."""
from pathlib import Path
from contextlib import closing
import json
import math
import re
import secrets
from features.cards.page_alignment import PageListChanged
from core import card_schema
TEXT_FIELDS = {'original': '원문', 'reading': '음역', 'translation': '번역', 'note': '주석'}

def study_path(app, conn,book):
    return app.card_storage().path(conn,book)


def migrate_display_files(app, book=None):
    """Read only the requested book before its first write; None is explicit all-book use."""
    with closing(app.db()) as conn,conn:
        app.initialize_display_defaults(conn)
        rows=conn.execute('select id,source from books'+(' where id=?' if book is not None else ''),(book,) if book is not None else ()).fetchall()
        for bid,source in rows:
            if not Path(source).exists():continue
            storage = app.card_storage()
            location = storage.location(conn, bid)
            if location.exists():
                storage.load(conn, bid, location=location)
                continue
            previous = storage.legacy(bid)
            target = previous[0] if len(previous) == 1 else None
            payload=json.loads(target.read_text('utf-8-sig')) if target else None
            if payload is not None and 'balloon_display' in payload:
                app._box_module.autoload_card(conn,bid,target,payload=payload)
            else:
                files=list(app.EXPORT.glob('*_'+bid[:12]+'_display.json'))
                if len(files)==1:app._box_module.autoload(conn,bid,files[0])


def prepare_book(app, book):
    """Defer file migration and crash recovery until this book is actually used."""
    if not book:return
    with app._prepare_lock:
        if book in app._prepared_books or book in app._preparing_books:return
        app._preparing_books.add(book)
        try:
            app.migrate_display_files(book)
            with closing(app.db()) as conn,conn:app._language_module.normalize_book(conn,book)
            if book in app._recovery_books and app.TRANSLATOR is not None:
                app.TRANSLATOR.finalize(book)
                app._recovery_books.discard(book)
            app._prepared_books.add(book)
        finally:
            app._preparing_books.discard(book)


def _relative_pages(names):
    # Repacking may change only the shared directory, never page identity or order.
    paths = []
    for name in names:
        if not isinstance(name, str):
            return None
        parts = name.replace('\\', '/').split('/')
        while parts and parts[0] == '.':
            parts.pop(0)
        if not parts or any(part in ('', '.', '..') for part in parts):
            return None
        paths.append(parts)
    common = 0
    for level in zip(*(parts[:-1] for parts in paths)):
        if len(set(level)) != 1:
            break
        common += 1
    return [parts[common:] for parts in paths]


def align_page_root(payload, refs):
    images = payload.get('images')
    if not refs or images == refs or not isinstance(images, list) or len(images) != len(refs):
        return payload
    names = _relative_pages(images)
    if not names or names != _relative_pages(refs):
        return payload
    pages = payload.get('pages')
    if not isinstance(pages, list):
        return payload
    aligned_pages = []
    for page in pages:
        number = page.get('page') if isinstance(page, dict) else None
        if type(number) is not int or not 1 <= number <= len(images) or page.get('image') != images[number-1]:
            return payload
        aligned_pages.append(dict(page, image=refs[number-1]))
    return dict(payload, images=refs, pages=aligned_pages)


def import_study_card(app, conn,payload,current_book=None, *, layout_source=False):
    payload = card_schema.upgrade(payload)
    bid=current_book or payload.get('book_id')
    row=conn.execute('select refs from books where id=?',(bid,)).fetchone() if isinstance(bid,str) else None
    if row is None:raise ValueError('이 카드에 해당하는 만화를 먼저 열어 주세요.')
    app._box_module.require_book(conn,bid)
    if layout_source:
        # These are labels for the editor's source slots, never paths used to serve images.
        refs = payload.get('images')
        if payload.get('book_id') != bid or not isinstance(refs, list) or not refs or not all(isinstance(v,str) and v for v in refs):
            raise ValueError('이 작품의 자막 페이지 목록을 확인해 주세요.')
    else:
        refs=json.loads(row[0])
        payload = align_page_root(payload, refs)
        if payload.get('images')!=refs:
            raise PageListChanged('페이지 파일 목록과 순서가 일치하지 않습니다. 자막 페이지 편집에서 배치를 맞춰 주세요.')
    author=payload.get('author')
    if author is not None and (not isinstance(author,dict) or any(not isinstance(author.get(lang,''),str) or len(author.get(lang,''))>200 for lang in ('ja','en','ko'))):
        raise ValueError('작가 이름 형식을 확인해 주세요.')
    metadata=app._language_module.load_metadata(conn,bid,payload)
    pages_data=payload.get('pages');seen_pages=set();seen_cards=set();prepared=[]
    if not isinstance(pages_data,list):raise ValueError('카드 페이지 목록을 확인해 주세요.')
    for value in pages_data:
        if not isinstance(value,dict):raise ValueError('카드 페이지 형식을 확인해 주세요.')
        page=value.get('page');cards=value.get('cards')
        if type(page) is not int or not 1<=page<=len(refs) or page in seen_pages or value.get('image')!=refs[page-1] or not isinstance(cards,list):raise ValueError('카드 페이지 번호와 이미지 이름을 확인해 주세요.')
        seen_pages.add(page)
        for card in cards:
            if not isinstance(card,dict) or not isinstance(card.get('id'),str) or not card['id'] or card['id'] in seen_cards:raise ValueError('카드 ID를 확인해 주세요.')
            seen_cards.add(card['id'])
            if any(not isinstance(card.get(key,''),str) for key in ('original','reading','translation','note')):raise ValueError('카드 텍스트 형식을 확인해 주세요.')
            if 'bbox' in card:
                bbox=card['bbox'];iw=card.get('iw');ih=card.get('ih')
                if not isinstance(bbox,list) or len(bbox)!=4 or any(type(v) not in (int,float) or not math.isfinite(v) for v in bbox) or type(iw) not in (int,float) or type(ih) not in (int,float) or not iw>0 or not ih>0 or min(bbox[:2])<0 or min(bbox[2:])<=0 or bbox[0]+bbox[2]>iw or bbox[1]+bbox[3]>ih:raise ValueError('카드 영역 좌표를 확인해 주세요.')
        cards=[app._language_module.sync(card,metadata,legacy=True) for card in cards]
        prepared.append((bid,page-1,json.dumps(cards,ensure_ascii=False)))
    conn.execute('delete from cards where book=?',(bid,))
    conn.executemany('insert into cards values(?,?,?)',prepared)
    if author is not None:conn.execute('insert or replace into book_authors values(?,?,?,?)',(bid,*(author.get(lang,'') for lang in ('ja','en','ko'))))
    if payload.get('balloon_display') is not None:app._box_module.import_embedded(conn,bid,payload['balloon_display'])
    app._box_module.cleanup(conn,bid)
    conn.execute('delete from edit_history where book=?',(bid,))
    app.clear_redo(conn,bid)
    return bid


def study_file_stem(app, series, volume, book):
    def clean(value, fallback):
        return re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', value).strip(' .')[:70].rstrip(' .') or fallback
    return f"{clean(series,'작품')}_{clean(volume,'단권')}_{book[:12]}"


def export_text(app, books, fields):
    if not books or not fields or any(field not in TEXT_FIELDS for field in fields):
        raise ValueError("작품과 내보낼 항목을 선택해 주세요.")
    for book in dict.fromkeys(books):app.prepare_book(book)
    sections = []
    with closing(app.db()) as conn, conn:
        conn.execute("begin")
        for book in dict.fromkeys(books):
            row = conn.execute("select source,refs from books where id=?", (book,)).fetchone()
            if not row:
                raise ValueError("목록에서 작품을 찾을 수 없습니다.")
            name = app.book_name(conn, book, row[0])
            refs = json.loads(row[1])
            language=app.book_languages(conn,book)
            sections.append(name["title"]+" · "+app._language_module.key(language))
            for page, body in conn.execute("select page,body from cards where book=? order by page", (book,)):
                cards = sorted(json.loads(body), key=lambda c: c.get("order", c.get("rank", 0)))
                lines = []
                for index, card in enumerate(cards, 1):
                    values = [TEXT_FIELDS[key] + " · " + card[key] for key in TEXT_FIELDS if key in fields and card.get(key)]
                    if values:
                        lines.append("\n".join([f"[대사 {index}]", *values]))
                if lines:
                    sections.extend([f"{page + 1}페이지 · {refs[page]}", *lines])
    return "\n\n".join(sections) + "\n"


def export_book(app, book, destination=None, *, edit_pages=None):
    try:
        app.prepare_book(book)
    except PageListChanged:
        if edit_pages is None:
            raise
    storage = app.card_storage()
    with closing(app.db()) as conn,conn:
        # Serialize the card snapshot, first external copy and its remembered connection.
        conn.execute('begin immediate')
        # A layout edit and its sidecar export share one write transaction.
        edit = edit_pages(conn) if edit_pages else None
        source, refs, progress, mode = conn.execute(
            "select source,refs,page,mode from books where id=?", (book,)).fetchone()
        name = app.book_name(conn, book, source)
        author = app.book_author(conn,book)
        rows = conn.execute("select page,body from cards where book=? order by page", (book,)).fetchall()
        display = app._box_module.embedded(conn,book)
        language=app.book_languages(conn,book)
        connected = storage.location(conn, book)
        target=Path(destination).resolve() if destination else connected.target
        if target.suffix.lower()!='.mscd':raise ValueError('.mscd 확장자로 저장해 주세요.')
        if not target.parent.is_dir():raise OSError('카드 저장 폴더를 찾을 수 없습니다: '+str(target.parent))
        if destination is None:
            raw = storage.check_write(conn, book, connected)
        else:
            raw = connected.read_bytes() if connected.exists() else None
        previous = storage.legacy(book)
        refs = json.loads(refs)
        pages_data = [dict(page=page + 1, image=refs[page], cards=json.loads(body)) for page, body in rows]
        data = dict(schema_version=card_schema.current(), book_id=book, author=author, title=name["title"], series=name["series"], volume=name["volume"], source_language=language["source_language"], target_language=language["target_language"], language_catalog=language["language_catalog"],
                    last_page=progress + 1, mode=mode, images=refs, pages=pages_data,balloon_display=display)
        previous_data = None
        if raw is not None:
            previous_data = json.loads(raw.decode('utf-8-sig'))
        elif previous:
            previous_data = json.loads(previous[0].read_text('utf-8-sig'))
        original_data = previous_data
        if previous_data is not None:
            previous_data = card_schema.upgrade(previous_data)
            data=dict(previous_data,**data)
            if previous_data.get('book_id'):data['book_id']=previous_data['book_id']
            if isinstance(previous_data.get('author'),dict):data['author']=dict(previous_data['author'],**author)
            old_refs, page_sources = edit if edit else (refs, None)
            aligned = align_page_root(previous_data, old_refs)
            old_pages={(p.get('page'),p.get('image')):p for p in aligned.get('pages',[]) if isinstance(p,dict)}
            for page in pages_data:
                idx = page['page'] - 1
                origin = page_sources[idx] if page_sources is not None else idx
                if origin is not None:
                    for key, value in old_pages.get((origin+1,old_refs[origin]),{}).items():
                        page.setdefault(key,value)
        storage.save(conn, book, connected, target, raw, data, original_data, destination is not None)
        conn.execute('INSERT INTO box_translation_imports VALUES(?,?) ON CONFLICT(book) DO UPDATE SET digest=excluded.digest WHERE digest<>excluded.digest',(book,app._box_module.embedded_digest(display)))
        app.initialize_library_summaries(conn)
        translated=sum(bool(card.get('translation')) for page in pages_data for card in page['cards'])
        conn.execute('INSERT INTO library_summaries VALUES(?,?) ON CONFLICT(book) DO UPDATE SET translated=excluded.translated WHERE translated<>excluded.translated',(book,translated))
    for legacy in app.EXPORT.glob('*_'+book[:12]+'_display.json'):
        value=json.loads(legacy.read_text('utf-8-sig'))
        if value.get('format')=='manga-study-card-box-display' and all(v.get('book')==book for v in value.get('books',[])):
            legacy.unlink()
    for path in previous:
        if not destination and path != target and json.loads(path.read_text("utf-8-sig")).get("book_id") == book:
            path.unlink(missing_ok=True)
    return target


def export_all(app):
    with closing(app.db()) as conn:
        books = conn.execute("select id from books").fetchall()
    for (book,) in books:
        app.export_book(book)


def import_draft(app, conn, book, source, refs):
    if not source.is_dir():
        return
    draft_path = source / "translation-draft.json"
    if not draft_path.is_file():
        return
    draft = json.loads(draft_path.read_text("utf-8-sig"))
    batches = []
    page_indices = {}
    for idx, ref in enumerate(refs):
        page_indices.setdefault(ref, idx)
    for page in draft["pages"]:
        # Drafts can still refer to removable inserts that are no longer in this volume.
        idx = page_indices.get(page["image"])
        if idx is None:
            continue
        for card in page["cards"]:
            if not all(isinstance(card.get(k, ""), str) for k in ("original", "reading", "translation", "note")):
                raise ValueError("번역 초안의 카드 필드는 문자열이어야 합니다.")
        batches.append((idx, page["image"], page["cards"]))
    for idx, image, incoming in batches:
        row = conn.execute("select body from cards where book=? and page=?", (book, idx)).fetchone()
        current = json.loads(row[0]) if row else []
        for order, item in enumerate(incoming):
            key = f"translation-draft.json:{image}:{order}"
            if conn.execute("select 1 from dismissed_drafts where book=? and draft_key=?", (book, key)).fetchone():
                continue
            existing = next((c for c in current if c.get("draft_key") == key), None)
            if existing is not None:
                continue
            existing = next((c for c in current if c.get("original") == item["original"] and not c.get("draft_key")), None)
            if existing is not None:
                existing["draft_key"] = key
                for field in ("reading", "translation"):
                    if not existing.get(field):
                        existing[field] = item.get(field, "")
                continue
            current.append(dict(id=secrets.token_hex(16), draft_key=key,
                                original=item["original"], reading=item.get("reading", ""),
                                translation=item.get("translation", ""), note=item.get("note", ""),
                                side="right", rank=len(current), order=len(current)))
        conn.execute("insert or replace into cards values(?,?,?)", (book, idx, json.dumps(current, ensure_ascii=False)))
