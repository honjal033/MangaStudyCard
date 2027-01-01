"""HTTP actions for ai_tasks. Token/host checks belong to app.server."""
from contextlib import closing
import json
from .scope import page_range

def selected_books(app, ids):
    if not isinstance(ids, list) or not ids or not all(isinstance(bid, str) for bid in ids):
        raise ValueError('작업할 책을 선택해 주세요.')
    books = []
    with closing(app.db()) as conn:
        for bid in dict.fromkeys(ids):
            row = conn.execute('select source,json_array_length(refs) from books where id=?',(bid,)).fetchone()
            if row is None:
                raise ValueError('선택한 책이 목록에서 변경되었습니다. 다시 선택해 주세요.')
            language = app.book_languages(conn, bid)
            books.append(dict(book=bid, title=app.book_name(conn,bid,row[0])['title'], page_count=row[1],
                              source_language=language['source_language'], target_language=language['target_language']))
    return books

def handle_batch_start(app, self, args):
    if self.path == '/batch-options':
        result = selected_books(app, args.get('books'))
    elif self.path == '/batch-start':
        selected = selected_books(app, args.get('books'))
        books = [(book['book'],book['title']) for book in selected]
        scope = dict(mode=args.get('scope','book'))
        if scope['mode'] == 'range':
            page_range(args, min(book['page_count'] for book in selected))
            scope.update(first_page=args['first_page'], last_page=args['last_page'])
        options = {key:args[key] for key in ('engine','local_model','api_model','api_reread','grok_executable','overwrite') if key in args}
        result = app.BATCH.start(args.get('modes',args.get('mode')),books,args.get('ocr_existing','keep'),
                                 args.get('fields'),options,scope,ocr_model=args.get('ocr_model','auto'))
    elif self.path == '/batch-cancel':
        result = app.BATCH.cancel()
    else:
        result = app.BATCH.status()
    return self.send(json.dumps(result).encode(),'application/json')
