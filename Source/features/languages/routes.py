"""HTTP actions for languages. Token/host checks belong to app.server."""
from contextlib import closing
import json

def handle_card_languages(app, self, args):
    bid=args['book'];app.prepare_book(bid)
    action=args.get('action','get')
    if action!='get':
        for engine in (app.BATCH,app.OCR,app.TRANSLATOR):
            state=engine.status() if engine else {}
            if state.get('running') and (state.get('book')==bid or bid in state.get('book_ids',[])):
                raise ValueError('이 작품의 작업을 마친 뒤 언어를 변경해 주세요.')
    with closing(app.db()) as conn,conn:
        if not conn.execute('select 1 from books where id=?',(bid,)).fetchone():raise ValueError('책을 먼저 열어 주세요.')
        if action=='get':result=app._language_module.counts(conn,bid)
        else:
            result=app._language_module.change_book(app,conn,bid,args)
            if action.startswith('delete_'):
                src=args['source_language'];dst=args.get('target_language')
                for pid, in conn.execute('select id from translation_proposals where book=?',(bid,)).fetchall():
                    language=app._language_module.proposal_pair(conn,pid)
                    if language['source_language']==src and (action=='delete_source' or language['target_language']==dst):conn.execute('delete from translation_proposals where id=?',(pid,))
    if action!='get':app.export_book(bid)
    with closing(app.db()) as conn:result.update(app.undo_status(conn,bid))
    return self.send(json.dumps(result).encode(),'application/json')


def handle_language_codes(app, self, args):
    return self.send(json.dumps(app._language_module.language_codes(),ensure_ascii=False).encode(),'application/json')
