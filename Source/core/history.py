"""core / history: explicit application services; no process-wide reader globals."""
import json

def undo_limit(app, conn):
    conn.execute('create table if not exists ui_settings(key text primary key,value text not null)')
    row=conn.execute("select value from ui_settings where key='undo_history_limit'").fetchone()
    return max(1,min(99,int(row[0]))) if row else 5


def initialize_redo(app, conn):
    conn.execute('create table if not exists redo_history(seq integer primary key,book text,page integer,previous text,edited text)')
    app._language_module.history_init(conn)


def undo_status(app, conn,book):
    app.initialize_redo(conn)
    limit=app.undo_limit(conn)
    language=app._language_module.key(app.book_languages(conn,book))
    count=conn.execute('select count(*) from edit_history where book=? and (page<0 or language_pair=?)',(book,language)).fetchone()[0] if book else 0
    redo=conn.execute('select count(*) from redo_history where book=? and (page<0 or language_pair=?)',(book,language)).fetchone()[0] if book else 0
    return dict(undo_count=min(count,limit),redo_count=min(redo,limit),undo_limit=limit)


def trim_edits(app, conn):
    app.initialize_redo(conn)
    limit=app.undo_limit(conn)
    conn.execute('delete from edit_history where seq in (select seq from (select seq,row_number() over (partition by book order by seq desc) as step from edit_history) where step>?)',(limit,))
    # Both directions share the configured budget. Keep the closest steps first.
    conn.execute('delete from redo_history where seq in (select seq from (select seq,book,row_number() over (partition by book order by seq desc) as step from redo_history) as r where step>max(0,?-(select count(*) from edit_history as h where h.book=r.book)))',(limit,))


def clear_redo(app, conn,book):
    app.initialize_redo(conn)
    conn.execute('delete from redo_history where book=?',(book,))


def remember_edit(app, conn,book,page,previous,edited):
    app.clear_redo(conn,book)
    conn.execute('insert into edit_history(book,page,previous,edited,language_pair) values(?,?,?,?,?)',(book,page,json.dumps(previous),json.dumps(edited),app._language_module.key(app.book_languages(conn,book))))
    app.trim_edits(conn)


def normalized_display(app, value):
    return dict(value,style=app._box_module.style_checked(value.get('style',{})))


def apply_edit_history(app, conn,book,redo=False):
    app.initialize_redo(conn)
    source,destination=('redo_history','edit_history') if redo else ('edit_history','redo_history')
    language=app.book_languages(conn,book)
    row=conn.execute('select seq,page,previous,edited from '+source+' where book=? and (page<0 or language_pair=?) order by seq desc limit 1',(book,app._language_module.key(language))).fetchone()
    if not row:raise ValueError('다시 실행할 편집이 없습니다.' if redo else '되돌릴 편집이 없습니다.')
    seq,page,previous,edited=row
    previous,expected=json.loads(previous),json.loads(edited)
    current_display=app._box_module.embedded(conn,book)
    conflict='편집 이후 내용이 변경되어 '+('다시 실행' if redo else '되돌리기')+'할 수 없습니다.'
    if page==-1:
        if current_display!=app.normalized_display(expected):raise ValueError(conflict)
        current=current_display
        app._box_module.import_embedded(conn,book,previous)
        restored=app._box_module.embedded(conn,book)
        result=dict(display=True)
    else:
        row=conn.execute('select body from cards where book=? and page=?',(book,page)).fetchone()
        current_cards=json.loads(row[0]) if row else []
        expected_cards=expected.get('cards') if isinstance(expected,dict) else expected
        if app._language_module.comparable(current_cards)!=app._language_module.comparable(expected_cards):raise ValueError(conflict)
        if isinstance(expected,dict) and expected.get('display') and current_display!=app.normalized_display(expected['display']):raise ValueError(conflict)
        current=dict(cards=current_cards,display=current_display)
        restored_cards=previous.get('cards') if isinstance(previous,dict) else previous
        restored_cards=app._language_module.restore(restored_cards,current_cards,language)
        conn.execute('insert or replace into cards values(?,?,?)',(book,page,json.dumps(restored_cards)))
        if isinstance(previous,dict) and previous.get('display'):app._box_module.import_embedded(conn,book,previous['display'])
        remaining={card['id'] for card in restored_cards}
        for card in current_cards:
            if card['id'] not in remaining and card.get('draft_key'):
                conn.execute('insert or ignore into dismissed_drafts values(?,?)',(book,card['draft_key']))
        for card in restored_cards:
            if card.get('draft_key'):conn.execute('delete from dismissed_drafts where book=? and draft_key=?',(book,card['draft_key']))
        app._box_module.cleanup(conn,book)
        restored=dict(cards=restored_cards,display=app._box_module.embedded(conn,book))
        result=dict(page=page,cards=restored_cards)
    # Save the inverse operation, including display settings removed by card deletion.
    conn.execute('insert into '+destination+'(book,page,previous,edited,language_pair) values(?,?,?,?,?)',(book,page,json.dumps(current),json.dumps(restored),app._language_module.key(language)))
    conn.execute('delete from '+source+' where seq=?',(seq,))
    app.trim_edits(conn)
    return result
