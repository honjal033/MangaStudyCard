"""HTTP actions for cards. Token/host checks belong to app.server."""
from contextlib import closing
import json

def handle_card_file_info(app, self, args):
    bid=args['book']
    if self.path!='/card-file-info':
        for engine in (app.BATCH,app.OCR,app.TRANSLATOR):
            state=engine.status() if engine else {}
            if state.get('running') and (state.get('book')==bid or bid in state.get('book_ids',[])):
                raise ValueError('이 작품의 작업이 끝난 뒤 카드 파일을 변경해 주세요.')
    if self.path=='/card-file-save-as':app.export_book(bid,destination=args['path'])
    with closing(app.db()) as conn,conn:
        if self.path=='/card-file-link':result=app.card_storage().link(conn,bid,args['path'])
        elif self.path=='/card-file-auto':result=app.card_storage().automatic(conn,bid)
        else:result=app.card_storage().info(conn,bid)
        if self.path in ('/card-file-link','/card-file-auto'):
            conn.execute('delete from translation_proposals where book=?',(bid,))
    if self.path!='/card-file-info':app._prepared_books.add(bid)
    return self.send(json.dumps(result).encode(),'application/json')


def handle_import_study_card(app, self, args):
    if args.get('book'):app.prepare_book(args['book'])
    with closing(app.db()) as conn,conn:
        bid=app.import_study_card(conn,args.get('payload'),args.get('book'))
    app.export_book(bid)
    return self.send(json.dumps(dict(book=bid)).encode(),'application/json')


def handle_export_text(app, self, args):
    content = app.export_text(args['books'], args['fields'])
    return self.send(json.dumps(content, ensure_ascii=False).encode(), 'application/json')


def handle_shift_card_pages(app, self, args):
    bid = args['book']
    batch = app.BATCH.status() if app.BATCH else {}
    if batch.get('running') and bid in batch.get('book_ids', []):
        raise ValueError('이 작품의 일괄 작업이 끝난 뒤 조정해 주세요.')
    for engine in (app.OCR, app.TRANSLATOR):
        state = engine.status() if engine else {}
        if state.get('running') and state.get('book') == bid:
            raise ValueError('이 작품의 작업이 끝난 뒤 조정해 주세요.')
    with closing(app.db()) as conn, conn:
        conn.execute('begin immediate')
        total = len(json.loads(conn.execute('select refs from books where id=?',(bid,)).fetchone()[0]))
        start,end,delta = (int(args[k]) for k in ('start','end','delta'))
        if not (0 <= start <= end < total) or not delta:
            raise ValueError('페이지 범위와 이동 칸 수를 확인해 주세요.')
        cards_by_page = {idx:json.loads(body) for idx,body in conn.execute('select page,body from cards where book=?',(bid,))}
        moved = {idx:cards_by_page[idx] for idx in range(start,end+1) if cards_by_page.get(idx)}
        if not moved or any(not 0 <= idx+delta < total for idx in moved):
            raise ValueError('옮길 카드가 없거나 카드가 책 범위를 벗어납니다.')
        completed = {idx for idx, in conn.execute('select page from ocr_completed where book=?',(bid,))}
        for idx in moved:
            cards_by_page[idx] = []
            conn.execute('delete from ocr_completed where book=? and page=?',(bid,idx))
        for idx,group in moved.items():
            dest=idx+delta
            target=cards_by_page.setdefault(dest,[])
            order=max((c.get('order',c.get('rank',0)) for c in target),default=-1)+1
            for card in sorted(group,key=lambda c:c.get('order',c.get('rank',0))):
                card['order']=card['rank']=order
                order+=1
                target.append(card)
                if card.get('draft_key'):
                    conn.execute('insert or ignore into dismissed_drafts values(?,?)',(bid,card['draft_key']))
                conn.execute("update translation_proposals set page=? where book=? and card=? and status='pending'",(dest,bid,card['id']))
            if idx in completed:
                conn.execute('insert or ignore into ocr_completed values(?,?)',(bid,dest))
        app.clear_redo(conn,bid)
        for idx in set(moved) | {i+delta for i in moved}:
            conn.execute('insert or replace into cards values(?,?,?)',(bid,idx,json.dumps(cards_by_page[idx],ensure_ascii=False)))
    app.export_book(bid)
    return self.send(b'true','application/json')
