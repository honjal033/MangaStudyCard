"""Regression: startup/list must not read cards; opening one book must not prepare others."""
from support import SOURCE, create_test_app
import json,pathlib,sqlite3,tempfile,threading,types,urllib.request
from contextlib import closing
from http.server import HTTPServer
from unittest.mock import patch

ROOT=SOURCE
reader=create_test_app()

with tempfile.TemporaryDirectory(prefix='msc_lazy_') as folder:
    root=pathlib.Path(folder);reader.DATA=root/'db';reader.EXPORT=root/'study_card'
    reader.book_correction=lambda _:None;reader.import_draft=lambda *a:None
    reader.initialize_reader()
    original_db=reader.db
    with closing(reader.db()) as conn,conn:
        for bid in ('alpha','beta'):
            images=root/bid;images.mkdir()
            conn.execute('insert into books values(?,?,?,?,?)',(bid,str(images),json.dumps(['1.png']),0,'right'))
            conn.execute('insert into book_names values(?,?,?)',(bid,'Test',bid))
            conn.execute('insert into cards values(?,?,?)',(bid,0,json.dumps([dict(id=bid+'_card',original='source',translation='old' if bid=='alpha' else '',reading='',note='keep')])) )
    for bid in ('alpha','beta'):reader.export_book(bid)
    with closing(reader.db()) as conn:
        files={bid:reader.study_path(conn,bid) for bid in ('alpha','beta')}
    saved={bid:json.loads(path.read_text('utf-8')) for bid,path in files.items()}
    saved['alpha']['balloon_display']['style']['font_size']=27
    files['alpha'].write_text(json.dumps(saved['alpha']),encoding='utf-8')
    files['beta'].write_text('{broken',encoding='utf-8')
    with closing(reader.db()) as conn,conn:
        for bid in ('alpha','beta'):
            conn.execute('insert into translation_proposals values(?,?,?,?,?,?,?,?,?,?)',(bid+'_proposal','old_job',bid,0,bid+'_card','source',json.dumps(dict(translation='old' if bid=='alpha' else '',note='keep')),json.dumps(dict(translation='recovered',reading='read')), 'pending','test'))
    forbid_cards=[True];queries=[];reads=[]
    def db():
        conn=original_db()
        def authorizer(action,table,column,*rest):
            if forbid_cards[0] and action==sqlite3.SQLITE_READ and table=='cards' and column=='body':
                raise AssertionError('Startup/list read card contents')
            return sqlite3.SQLITE_OK
        conn.set_authorizer(authorizer);conn.set_trace_callback(queries.append);return conn
    reader.db=db
    old_read=pathlib.Path.read_text
    def read_file(path,*a,**kw):
        if path.suffix=='.mscd':reads.append(path)
        return old_read(path,*a,**kw)
    old_bytes=pathlib.Path.read_bytes
    def read_bytes(path,*a,**kw):
        if path.suffix=='.mscd':reads.append(path)
        return old_bytes(path,*a,**kw)
    with patch.object(pathlib.Path,'read_text',read_file),patch.object(pathlib.Path,'read_bytes',read_bytes):
        reader.initialize_reader()
        listing=reader.library_entries()
        assert len(listing)==2 and all(n['total_pages']==1 for n in listing)
        assert {n['book']:n['translated'] for n in listing}=={'alpha':1,'beta':0}
        with closing(reader.db()) as conn,conn:reader._box_module.get(conn)
        assert not reads and reader._recovery_books=={'alpha','beta'}
        server=HTTPServer(('127.0.0.1',0),reader.Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        def api(route,args):
            request=urllib.request.Request(f'http://127.0.0.1:{server.server_port}/'+route,data=json.dumps(args).encode(),headers={'X-Reader':reader.TOKEN,'Content-Type':'application/json'})
            with urllib.request.urlopen(request,timeout=10) as response:return json.load(response)
        try:
            assert len(api('library',{}))==2
            api('library-categories',{});api('ui-settings',{});api('box-translation-settings',{})
            # Saved views must work even with disconnected sources, without path probes or rebuilding categories.
            with patch.object(pathlib.Path,'resolve',side_effect=AssertionError('List resolved filesystem paths')), patch.object(reader,'build_library_categories',side_effect=AssertionError('Unchanged list rebuilt categories')):
                saved_view=api('library-view',{})
                assert len(saved_view['entries'])==2 and saved_view['categories']
                with closing(reader.db()) as conn,conn:
                    conn.execute("update books set page=3 where id='alpha'")
                    conn.execute("insert or replace into ui_settings values('library_order',?)",(json.dumps({'root':['book:beta','book:alpha']}),))
                view=api('library-view',{})
                assert next(e for e in view['entries'] if e['book']=='alpha')['page']==4
                assert view['order']['root']==['book:beta','book:alpha']
            # Explicit category changes invalidate the persisted tree without any filesystem resolution.
            with patch.object(pathlib.Path,'resolve',side_effect=AssertionError('Category list resolved filesystem paths')):
                categories=api('category-create',dict(name='Saved collection'))
                cid=next(c['id'] for c in categories if c['kind']=='manual')
                api('category-add',dict(category=cid,books=['alpha','beta']))
                api('category-rename',dict(category=cid,kind='manual',name='Renamed'))
                view=api('library-view',{})
                category=next(c for c in view['categories'] if c['id']==cid)
                assert category['name']=='Renamed' and set(category['books'])=={'alpha','beta'}
                auto=next(c for c in view['categories'] if c['kind']=='auto')
                api('category-delete',dict(category=auto['id'],kind='auto'))
                assert next(c for c in api('library-view',{})['categories'] if c['id']==auto['id'])['hidden']
                api('category-restore',dict(category=auto['id']))
                assert not next(c for c in api('library-view',{})['categories'] if c['id']==auto['id'])['hidden']
                api('category-delete',dict(category=cid,kind='manual'))
                assert len(api('library-view',{})['entries'])==2
            with patch.object(reader,'scan_manga_folder',return_value=dict(added=0,errors=[])) as scan:
                api('library-view',{});assert scan.call_count==0
                api('scan-manga',{});assert scan.call_count==1
            with closing(reader.db()) as conn,conn:conn.execute("update books set page=0 where id='alpha'")
            assert not reads
            forbid_cards[0]=False;queries.clear()
            result=api('load',dict(book='alpha'))
            assert result['cards']['0'][0]['translation']=='old'
            assert result['cards']['0'][0]['note']=='keep'
            assert reads and all(path==files['alpha'] for path in reads)
            assert not any('beta' in q and 'from cards' in q.lower() for q in queries)
            with closing(reader.db()) as conn:
                assert conn.execute('select count(*) from translation_proposals where book=?',('beta',)).fetchone()[0]==1
                assert reader._box_module.get(conn,'alpha')['style']['font_size']==27
            # A new comparison in this session must stay pending when the book is reopened.
            with closing(reader.db()) as conn,conn:
                conn.execute('insert into translation_proposals values(?,?,?,?,?,?,?,?,?,?)',('new','new_job','alpha',0,'alpha_card','source','{}',json.dumps(dict(translation='not auto applied')),'pending','test'))
            assert api('load',dict(book='alpha'))['cards']['0'][0]['translation']=='old'
            with closing(reader.db()) as conn:assert conn.execute("select count(*) from translation_proposals where id='new'").fetchone()[0]==1
            files['beta'].write_text(json.dumps(saved['beta']),encoding='utf-8')
            assert api('load',dict(book='beta'))['cards']['0'][0]['translation']=='recovered'
            # Card changes invalidate cached list statistics; export refreshes only that book.
            beta_stamp=files['beta'].stat().st_mtime_ns
            with closing(reader.db()) as conn,conn:
                card=json.loads(conn.execute("select body from cards where book='alpha'").fetchone()[0])[0];card['translation']=''
                conn.execute("update cards set body=? where book='alpha'",(json.dumps([card]),))
            assert next(n for n in reader.library_entries() if n['book']=='alpha')['translated'] is None
            reader.export_book('alpha')
            assert next(n for n in reader.library_entries() if n['book']=='alpha')['translated']==0
            assert files['beta'].stat().st_mtime_ns==beta_stamp
            reads.clear();forbid_cards[0]=True
            api('library',{});api('box-translation-settings',{})
            assert not reads
            forbid_cards[0]=False
            with closing(reader.db()) as conn,conn:conn.execute("delete from books where id='alpha'")
            with closing(reader.db()) as conn:assert not conn.execute("select 1 from library_summaries where book='alpha'").fetchone()
        finally:server.shutdown();server.server_close();thread.join()
print('PASS: metadata-only startup/list/global settings, broken unrelated file isolation, per-book crash recovery, current-session comparisons preserved, scoped file access and cached counts')
