"""HTTP actions for cards. Token/host checks belong to app.server."""
from pathlib import Path
from contextlib import closing
import json
import time
from features.library.explorer import register_book
from features.viewer.service import bookmark_state, volume_state
from features.cards.page_alignment import PageListChanged
from features.ai_tasks import resume
from core import card_schema


def preview_document(app,conn,args):
    """Read current image order and render by slot without committing any imports."""
    book=args['book']
    conn.execute('begin immediate')
    try:
        storage=app.card_storage()
        source=storage.book_source(conn,book)
        old,page,mode=conn.execute('select refs,page,mode from books where id=?',(book,)).fetchone()
        refs=app.pages(source,preferred=json.loads(old))
        if not refs:
            raise ValueError('표시할 이미지가 없습니다.')
        location=storage.location(conn,book)
        if location.exists():
            payload=card_schema.upgrade(storage.read(location)[0])
            # The ID is only for validation of a portable file inside this rollback.
            app.import_study_card(conn,dict(payload,book_id=book),current_book=book,layout_source=True)
        cards={str(p):json.loads(body) for p,body in conn.execute(
            'select page,body from cards where book=? and page<?',(book,len(refs)))}
        view=conn.execute('select settings from reading_views where book=?',(book,)).fetchone()
        return dict(book='preview-'+book,previewBook=book,previewStyle=app._box_module.get(conn,book),
                    **app.book_languages(conn,book),**app.book_name(conn,book,str(source)),
                    view=json.loads(view[0]) if view else {},refs=refs,cards=cards,mode=mode,
                    page=max(0,min(args.get('bookmark_page',page),len(refs)-1)),folderSource=False,
                    display_warning='자막 임시 보기 · 페이지 순서로 표시 중입니다. 원본에는 저장하지 않습니다.')
    finally:
        conn.rollback()


def alignment_reply(handler,book):
    result=dict(alignment_book=book)
    if handler.headers.get('X-Subtitle-Preview'):
        result['preview_available']=True
    return handler.send(json.dumps(result).encode(),'application/json')

def handle_document(app, self, args):
    with closing(app.db()) as conn, conn:
        if self.path=='/subtitle-preview':
            return self.send(json.dumps(preview_document(app,conn,args)).encode(),'application/json')
        offer_alignment = args.get('offer_alignment') is True
        if self.path == "/open" or (self.path == "/load" and offer_alignment):
            conn.execute('begin immediate')
            source = args["source"] if self.path == "/open" else app.card_storage().book_source(conn, args['book'])
            book = register_book(app, conn, source, offer_alignment=offer_alignment)
            if isinstance(book,dict):
                return alignment_reply(self,book['alignment_book'])
            args["book"] = book
        if self.path in ("/open", "/load"):
            conn.commit()  # Finish registration before per-book recovery opens its transaction.
            try:
                app.prepare_book(args['book'])
            except PageListChanged:
                if not offer_alignment:
                    raise
                return alignment_reply(self,args['book'])
            row = conn.execute("select source,refs,page,mode from books where id=?", (args["book"],)).fetchone()
            if row is None:
                raise ValueError("목록에서 삭제된 책입니다. 다시 열어 주세요.")
            app.import_draft(conn, args["book"], Path(row[0]), json.loads(row[1]))
            display_warning = None
            try:
                if app.card_storage().load(conn,args['book']):
                    row = conn.execute("select source,refs,page,mode from books where id=?", (args["book"],)).fetchone()
            except (ValueError,OSError,UnicodeError) as exc:
                if offer_alignment and isinstance(exc,PageListChanged):
                    conn.rollback()
                    return alignment_reply(self,args['book'])
                if getattr(app.subtitle_request,'choice',''):
                    raise
                display_warning = '카드 파일을 불러오지 못했습니다: ' + str(exc)

            cards = conn.execute("select page,body from cards where book=?", (args["book"],)).fetchall()
            view = conn.execute('select settings from reading_views where book=?',(args['book'],)).fetchone()
            result = dict(book=args["book"], **app.book_languages(conn,args['book']), view=json.loads(view[0]) if view else {}, **app.book_name(conn, args["book"], row[0]), refs=json.loads(row[1]), page=row[2], mode=row[3], cards={str(p):json.loads(v) for p,v in cards})
            result['folderSource'] = Path(row[0]).is_dir()
            result['ai_resume'] = resume.pending(conn,args['book'])
            if 'bookmark_page' in args:
                result['page'],result['view'] = bookmark_state(conn,args['book'],int(args['bookmark_page']))
            elif 'volume_direction' in args:
                result['page'],result['view'] = volume_state(
                    conn,args['book'],args['volume_direction'],len(result['refs']),
                    from_boundary=args.get('volume_boundary') is True)
            # Direction follows the last explicit choice across works; page/mode/pair remain per work.
            direction=conn.execute("select value from ui_settings where key='viewer_reverse_spread'").fetchone()
            if direction:
                result['view']['reverseSpread']=direction[0]=='1'
            if display_warning:
                result['display_warning'] = display_warning
        elif self.path in ('/undo-edit','/redo-edit'):
            conn.execute('begin immediate')
            result=app.apply_edit_history(conn,args['book'],redo=self.path=='/redo-edit')
        elif self.path == "/save":
            if not conn.execute("select 1 from books where id=?", (args["book"],)).fetchone():
                raise ValueError("목록에서 삭제된 책입니다. 다시 열어 주세요.")
            conn.execute("update books set page=?,mode=? where id=?", (args["page"],args["mode"],args["book"]))
            conn.execute('insert or replace into reading_history values(?,?)',(args['book'],time.time()))
            app.trim_reading_history(conn)
            if "cards" in args:
                language=app.book_languages(conn,args['book'])
                if 'language_revision' in args and args['language_revision']!=language['language_revision']:raise ValueError('다른 창에서 언어가 변경되었습니다. 작품을 다시 열어 주세요.')
                args['cards']=[app._language_module.sync(card,language) for card in args['cards']]
                card_page = args.get("card_page", args["page"])
                previous = conn.execute("select body from cards where book=? and page=?", (args["book"], card_page)).fetchone()
                before=previous[0] if previous else '[]'
                if json.loads(before)!=args['cards']:
                    app.remember_edit(conn,args['book'],card_page,dict(cards=json.loads(before),display=app._box_module.embedded(conn,args['book'])),args['cards'])
                remaining_ids = {card["id"] for card in args["cards"]}
                for old in json.loads(previous[0]) if previous else []:
                    if old["id"] not in remaining_ids and old.get("draft_key"):
                        conn.execute("insert or ignore into dismissed_drafts values(?,?)", (args["book"], old["draft_key"]))
                conn.execute("insert or replace into cards values(?,?,?)",(args["book"],card_page,json.dumps(args["cards"])))
            result = {}
        else:
            raise ValueError("알 수 없는 요청")
    with closing(app.db()) as conn, conn:
        app._box_module.cleanup(conn,args.get('book'))
        if isinstance(result,dict):result.update(app.undo_status(conn,args.get('book')))
    try:
        if self.path not in ('/open','/load') and not (self.path=='/save' and 'cards' not in args):
            app.export_book(args["book"])
    except OSError as exc:
        raise OSError("앱 저장 완료, 학습 데이터 파일 갱신 실패. 책을 다시 열면 재시도합니다. " + str(exc))
    self.send(json.dumps(result).encode(), "application/json")
