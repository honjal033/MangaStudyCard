"""Bounded per-book checkpoints. No automatic requests or saved credentials."""
import hashlib
import json


def identity(conn,book):
    row=conn.execute('select refs from books where id=?',(book,)).fetchone()
    if not row:
        return None
    linked=None
    if conn.execute("select 1 from sqlite_master where type='table' and name='study_card_sync'").fetchone():
        linked=conn.execute('select path from study_card_sync where book=?',(book,)).fetchone()
    return hashlib.sha256(json.dumps([row[0],linked]).encode()).hexdigest()


def pending(conn,book):
    if not conn.execute("select 1 from sqlite_master where type='table' and name='ai_resume'").fetchone():
        return None
    row=conn.execute('select job,refs,body from ai_resume where book=?',(book,)).fetchone()
    if row and row[1]==identity(conn,book):
        return dict(json.loads(row[2]),job=row[0])


def restrict(conn,args,phase):
    if not args.get('resume_job'):
        return None
    data=pending(conn,args['book'])
    if not data or data['job']!=args['resume_job'] or data['phase']!=phase:
        raise ValueError('이어서 진행할 작업이 변경되었습니다. 작품을 다시 열어 주세요.')
    return set(data['pages'])


def begin(app,args,phase,job,items):
    if args['mode'] not in ('book','range','cardless'):
        return None
    if not items:
        if args.get('resume_job'):
            with app.closing(app.db()) as conn,conn:
                conn.execute('delete from ai_resume where book=? and job=?',(args['book'],args['resume_job']))
        return None
    data=dict(phase=phase,mode=args['mode'],pages=sorted({item['page'] for item in items}),
              options={k:args[k] for k in ('fields','existing','ocr_model','vision_translate',
                       'vision_reading','overwrite') if k in args})
    with app.closing(app.db()) as conn,conn:
        conn.execute('create table if not exists ai_resume(book text primary key,job text,refs text,body text)')
        conn.execute('insert or replace into ai_resume values(?,?,?,?)',
                     (args['book'],job,identity(conn,args['book']),json.dumps(data)))
        conn.execute('delete from ai_resume where rowid not in (select rowid from ai_resume order by rowid desc limit 30)')
    return job


def complete(app,job,pages):
    if not job or not pages:
        return
    with app.closing(app.db()) as conn,conn:
        row=conn.execute('select body,book from ai_resume where job=?',(job,)).fetchone()
        if not row:
            return
        data=json.loads(row[0])
        data['pages']=[p for p in data['pages'] if p not in pages]
        if data['pages']:
            # First save can switch from an embedded subtitle to its external copy.
            conn.execute('update ai_resume set body=?,refs=? where job=?',(json.dumps(data),identity(conn,row[1]),job))
        else:
            conn.execute('delete from ai_resume where job=?',(job,))
