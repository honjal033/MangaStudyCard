"""HTTP actions for subtitles. Token/host checks belong to app.server."""
from contextlib import closing
import json


def edit_text(app, conn, args):
    """Save one displayed field and its line layout as a single undoable edit."""
    bid=args.get('book');page=args.get('page');cid=args.get('card');field=args.get('field')
    text=args.get('text');layout=args.get('layout_text');expected=args.get('expected_source')
    if type(page) is not int or page<0 or field not in ('original','reading','translation'):
        raise ValueError('자막 편집 대상을 확인해 주세요.')
    if not all(isinstance(value,str) for value in (text,layout,expected)) or '\n' in text or '\r' in text:
        raise ValueError('카드 본문은 한 줄로 저장해 주세요.')
    language=app.book_languages(conn,bid)
    if args.get('language_revision')!=language['language_revision']:
        raise ValueError('언어 설정이 변경되었습니다. 자막 편집을 다시 열어 주세요.')
    row=conn.execute('SELECT body FROM cards WHERE book=? AND page=?',(bid,page)).fetchone()
    cards=json.loads(row[0]) if row else []
    index=next((i for i,card in enumerate(cards) if card.get('id')==cid),None)
    if index is None:raise ValueError('카드를 찾을 수 없습니다.')
    if cards[index].get(field,'')!=expected:
        raise ValueError('카드 내용이 변경되었습니다. 자막 편집을 다시 열어 주세요.')
    before=dict(cards=json.loads(row[0]),display=app._box_module.embedded(conn,bid))
    state=app._box_module.get(conn,bid)
    custom=app._box_module.card_style_checked(dict(state['card_styles'].get(cid,{}),manual_layout=dict(field=field,source=text,text=layout)))
    cards[index]=app._language_module.sync(dict(cards[index],**{field:text}),language)
    conn.execute('UPDATE cards SET body=? WHERE book=? AND page=?',(json.dumps(cards,ensure_ascii=False),bid,page))
    conn.execute('INSERT OR REPLACE INTO box_translation_card_styles VALUES(?,?,?)',(bid,cid,json.dumps(custom,ensure_ascii=False)))
    after=dict(cards=cards,display=app._box_module.embedded(conn,bid))
    if before!=after:app.remember_edit(conn,bid,page,before,after)
    return dict(app._box_module.get(conn,bid),edited_card=dict(page=page,card=cards[index]))

def handle_box_translation_settings(app, self, args):
    action=args.get('action','get');bid=args.get('book')
    with closing(app.db()) as conn, conn:
        before=app._box_module.embedded(conn,bid) if bid and action not in ('get','export','import','edit_text') else None
        result = edit_text(app,conn,args) if action=='edit_text' else app._box_module.handle(conn,args)
        if before is not None and not result.get('needs_confirmation'):
            after=app._box_module.embedded(conn,bid)
            if before!=after:
                app.remember_edit(conn,bid,-1,before,after)
    if action=='export':
        if bid:target=app.export_book(bid)
        else:app.export_all();target=app.EXPORT
        result=dict(path=str(target))
    elif action not in ('get',) and not result.get('needs_confirmation'):
        if action=='import':app.export_all()
        elif bid:app.export_book(bid)
    with closing(app.db()) as conn:result.update(app.undo_status(conn,bid))
    return self.send(json.dumps(result,ensure_ascii=False).encode(),'application/json')
