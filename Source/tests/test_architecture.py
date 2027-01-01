"""Exercise real dispatch/resources after modularization without models or private data."""
from support import SOURCE, create_test_app
import json
import tempfile
import threading
import types
import unittest
import urllib.request
import urllib.error
import zipfile
from contextlib import closing
from http.server import HTTPServer
from pathlib import Path
from app.assets import PUBLIC, SCRIPTS, render_shell, script_bundle
from core import card_schema


class ArchitectureTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.app=create_test_app();self.app.DATA=Path(self.temp.name)/'db';self.app.EXPORT=Path(self.temp.name)/'cards'
        self.app.initialize_reader()
        self.started=[]
        def engine(name):
            return types.SimpleNamespace(status=lambda:dict(running=False,engine=name),start=lambda args:self.started.append((name,args)) or dict(started=name),cancel=lambda:dict(cancelled=name),settings_for_ui=lambda:dict(name=name),configure=lambda args:args,proposals=lambda book:[],review=lambda args:dict(reviewed=True),finalize=lambda *args:dict(finalized=True))
        self.app.OCR=engine('ocr');self.app.TRANSLATOR=engine('translation')
        self.app.BATCH=types.SimpleNamespace(status=lambda:dict(running=False))
        class Quiet(self.app.Handler):
            def log_message(self,*args):pass
        self.server=HTTPServer(('127.0.0.1',0),Quiet)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.addCleanup(self.close)
        self.url=f'http://127.0.0.1:{self.server.server_port}'
    def close(self):
        self.server.shutdown();self.server.server_close();self.thread.join()
    def call(self,route,args=None,token=True):
        headers={'X-Reader':self.app.TOKEN} if token else {}
        request=urllib.request.Request(self.url+route,data=json.dumps(args or {}).encode(),headers=headers)
        with urllib.request.urlopen(request) as response:return json.load(response)
    def test_two_embedded_subtitles_and_matching_neighbor(self):
        archive=Path(self.temp.name)/'vol.cbz'
        def payload(label):
            return json.dumps(dict(schema_version=1,images=['1.png'],pages=[
                dict(page=1,image='1.png',cards=[dict(id='card',original=label)])]))
        with zipfile.ZipFile(archive,'w') as z:
            z.writestr('1.png',b'fixture')
            for folder in ('alpha','beta'):
                z.writestr(folder+'/test.MSCD',payload(folder))
        archive.with_suffix('.mscd').write_text(payload('outside'),encoding='utf8')
        archive.with_name('vol (편집본).mscd').write_text(payload('ignore'),encoding='utf8')
        args=dict(source=str(archive))
        files=self.call('/open',args)['subtitle_choice']['files']
        self.assertEqual([f['name'] for f in files],['alpha/test.MSCD','beta/test.MSCD','vol.mscd','vol (편집본).mscd'])
        self.assertTrue(all(f['count']==1 and f['modified'] and f['pair']=='ja → ko' for f in files))
        headers={'X-Reader':self.app.TOKEN,'X-Subtitle-Choice':files[1]['token']}
        request=urllib.request.Request(self.url+'/open',data=json.dumps(args).encode(),headers=headers)
        with urllib.request.urlopen(request,timeout=10) as response:
            result=json.load(response)
        self.assertEqual(result['cards']['0'][0]['original'],'beta')
        book=result['book']
        self.assertEqual(self.call('/load',dict(book=book))['cards'],result['cards'])
        for route,params in [('/open',args),('/load',dict(book=book,offer_alignment=True)),
                             ('/load',dict(book=book,bookmark_page=0)),('/load',dict(book=book,volume_direction=1))]:
            self.assertEqual(self.call(route,params)['subtitle_choice']['files'],files)
        self.assertEqual(self.call('/load',dict(book=book))['cards'],result['cards'])

    def test_recovery_real_save_restore_prune_and_disable(self):
        import os,time
        from core import recovery
        folder,book,path,data=self.alignment_fixture()
        initial=path.read_bytes()
        self.assertEqual(self.call('/subtitle-recovery')['limit'],20)
        self.app.export_book(book)
        after=path.read_bytes()
        self.assertNotEqual(initial,after)
        result=self.call('/subtitle-recovery')
        self.assertEqual(len(result['files']),1)
        token=result['files'][0]['token']
        copy=Path(self.call('/subtitle-recovery',dict(restore=token))['restored'])
        self.assertEqual(copy.read_bytes(),initial)
        self.assertEqual(path.read_bytes(),after)
        with closing(self.app.db()) as conn,conn:
            recovery.maintain(self.app,conn,book,after)
        self.assertEqual(len(self.call('/subtitle-recovery')['files']),1)
        old=time.time()-8*86400
        for p in recovery.directory(self.app).glob('*.gz'):os.utime(p,(old,old))
        self.assertEqual(self.call('/subtitle-recovery')['used'],0)
        self.assertEqual(self.call('/subtitle-recovery',dict(limit=1))['limit'],1)
        with closing(self.app.db()) as conn,conn:
            conn.execute('insert into books values(?,?,?,?,?)',('second',str(folder.parent/'other.zip'),'[]',0,'right'))
            recovery.maintain(self.app,conn,book,os.urandom(600000))
            for p in recovery.directory(self.app).glob('*.gz'):os.utime(p,(old+86400*7,old+86400*7))
            recovery.maintain(self.app,conn,'second',os.urandom(600000))
        kept=self.call('/subtitle-recovery')
        self.assertEqual([f['name'] for f in kept['files']],['other.zip'])
        self.assertLessEqual(kept['used'],1048576)
        self.call('/subtitle-recovery',dict(limit=0))
        self.call('/subtitle-recovery',dict(limit=1))
        with closing(self.app.db()) as conn,conn:
            recovery.maintain(self.app,conn,book,os.urandom(1100000))
        self.assertEqual(self.call('/subtitle-recovery')['used'],0)
        self.call('/subtitle-recovery',dict(limit=0))
        with closing(self.app.db()) as conn,conn:recovery.maintain(self.app,conn,book,initial)
        self.assertEqual(self.call('/subtitle-recovery')['files'],[])

    def test_usage_local_only(self):
        from features.ai_tasks import usage
        source=dict(transport='openai',model='gpt-6.2-sol',api_key='never-store')
        sample=dict(usage=dict(input_tokens=1000,output_tokens=100,input_tokens_details=dict(cached_tokens=100)))
        event=usage.event(source,sample)
        self.assertAlmostEqual(event['usd'],.00281)
        self.assertEqual(event['kind'],'estimated')
        for _ in range(2):usage.record(self.app,event)
        usage.record(self.app,usage.event(dict(transport='xai',model='test'),dict(usage=dict(
            cost_in_usd_ticks=100000000,prompt_tokens=12,completion_tokens=45))))
        usage.record(self.app,usage.event(dict(transport='codex'),sample))
        self.assertIsNone(usage.event(source,{}))
        rows=self.call('/ai-usage')['rows']
        self.assertNotIn('never-store',str(rows))
        self.assertEqual(len(rows),3)
        self.assertEqual(rows[0]['kind'],'unknown')
        self.assertEqual(rows[1]['calls'],2)
        self.assertEqual(rows[1]['incoming'],2000)
        self.assertAlmostEqual(rows[2]['usd'],.01)
        self.assertEqual(self.call('/ai-usage',dict(reset=True))['rows'],[])

    def test_missing_selection_refreshes_even_one_or_no_candidates(self):
        archive=Path(self.temp.name)/'a.zip'
        with zipfile.ZipFile(archive,'w') as z:
            z.writestr('1.png',b'image')
        outside=archive.with_suffix('.mscd')
        copy=archive.with_name('a (편집본 1).mscd')
        for path in (outside,copy):
            path.write_text(json.dumps(dict(schema_version=1,images=['1.png'],pages=[])))
        args=dict(source=str(archive))
        choice=self.call('/open',args)['subtitle_choice']['files'][0]
        headers={'X-Reader':self.app.TOKEN,'X-Subtitle-Choice':choice['token']}
        for count,path in [(1,outside),(0,copy)]:
            path.unlink()
            request=urllib.request.Request(self.url+'/open',data=json.dumps(args).encode(),headers=headers)
            with urllib.request.urlopen(request,timeout=10) as response:
                refresh=json.load(response)['subtitle_choice']
            self.assertTrue(refresh['stale'])
            self.assertEqual(len(refresh['files']),count)

    def test_mismatch_preview_does_not_import_or_save(self):
        folder,book,path,data=self.alignment_fixture()
        data['images'][0]='different.png'
        data['pages'][0]['image']='different.png'
        data['pages'][0]['cards'][0]['original']='temporary'
        path.write_text(json.dumps(data),encoding='utf8')
        raw=path.read_bytes()
        view=self.call('/subtitle-preview',dict(book=book))
        self.assertEqual(view['previewBook'],book)
        self.assertEqual(view['refs'][0],'01.png')
        self.assertEqual(view['cards']['0'][0]['original'],'temporary')
        with closing(self.app.db()) as conn:
            self.assertNotIn('temporary',conn.execute('select body from cards where book=? and page=0',(book,)).fetchone()[0])
        self.assertEqual(path.read_bytes(),raw)

    def test_resume_filters_completed_pages_after_restart(self):
        from features.ai_tasks import resume
        folder,book,path,data=self.alignment_fixture()
        args=dict(mode='book',book=book,engine='openai',api_key='do not store')
        resume.begin(self.app,args,'translation','job',[dict(page=i) for i in (0,1,1,2)])
        resume.complete(self.app,'job',{0,2})
        state=self.call('/load',dict(book=book))['ai_resume']
        self.assertEqual(state['pages'],[1])
        self.assertNotIn('api_key',state['options'])
        with closing(self.app.db()) as conn:
            self.assertEqual(resume.restrict(conn,dict(args,resume_job='job'),'translation'),{1})
        resume.complete(self.app,'job',{1})
        self.assertIsNone(self.call('/load',dict(book=book))['ai_resume'])

    def test_upgrade_confirmation_before_conversion(self):
        from unittest.mock import patch
        folder=Path(self.temp.name)/'test-volume'
        folder.mkdir()
        (folder/'1.png').write_bytes(b'fixture')
        path=folder/'sub.mscd'
        data=dict(schema_version=1,images=['1.png'],pages=[])
        path.write_text(json.dumps(data),encoding='utf8')
        args=dict(source=str(folder))
        def approve(prompt):
            headers={'X-Reader':self.app.TOKEN,'X-Subtitle-Upgrade':prompt['token']}
            request=urllib.request.Request(self.url+'/open',data=json.dumps(args).encode(),headers=headers)
            with urllib.request.urlopen(request,timeout=10) as response:return json.load(response)
        with patch.object(card_schema,'FORMATS',((1,None),('1.1',lambda doc:doc.update(converted=True)))):
            prompt=self.call('/open',args)['subtitle_upgrade']
            self.assertEqual((prompt['version'],prompt['latest'],prompt['book']),(1,'1.1',folder.name))
            self.assertEqual(json.loads(path.read_bytes()),data)
            data['title']='outside edit'
            path.write_text(json.dumps(data),encoding='utf8')
            fresh=approve(prompt)['subtitle_upgrade']
            self.assertNotEqual(fresh['token'],prompt['token'])
            self.assertEqual(json.loads(path.read_bytes()),data)
            book=approve(fresh)['book']
            self.assertEqual(json.loads(path.read_bytes()),dict(data,schema_version='1.1',converted=True))
            self.assertEqual(self.call('/load',dict(book=book))['book'],book)

    def test_cache_threshold_persists_and_accepts_zero(self):
        self.assertEqual(self.call('/ui-settings')['cache_limit_mb'], 200)
        for limit in (350, 1, 0):
            self.call('/ui-settings',dict(cache_limit_mb=limit))
            self.assertEqual(self.call('/ui-settings')['cache_limit_mb'],limit)
        for invalid in [-1, True, 1.5, '10', None, 2147483648]:
            with self.assertRaises(urllib.error.HTTPError):
                self.call('/ui-settings',dict(cache_limit_mb=invalid))
        self.assertEqual(self.call('/ui-settings')['cache_limit_mb'],0)

    def test_ai_sizes_independent_of_model_selection(self):
        sizes=dict(base=26,minimum=19)
        self.call('/ui-settings',dict(ai_subtitle_sizes=sizes))
        for invalid in [dict(base=20,minimum=21),dict(base=97,minimum=17),dict(base=20,minimum=7)]:
            with self.assertRaises(urllib.error.HTTPError):
                self.call('/ui-settings',dict(ai_subtitle_sizes=invalid))
        self.assertEqual(self.call('/ui-settings')['ai_subtitle_sizes'],sizes)
        self.assertFalse(self.started)

    def test_ai_preferences_persist_without_starting_jobs(self):
        options=dict(engine='xai',provider='openai',api_model='gpt-6-luna',page_model='gpt-6.1-terra',local_model='',
                     cli='codex',grok_path='',existing='keep',ocr_model='auto',ocr=False,
                     translate=True,reading=False,make_translation=True,overwrite=False,reread=True)
        self.call('/ui-settings',dict(ai_work_options=options))
        with self.assertRaises(urllib.error.HTTPError):
            self.call('/ui-settings',dict(ai_work_options=dict(options,book='fixture')))
        self.assertEqual(self.call('/ui-settings')['ai_work_options'],options)
        reopened=create_test_app()
        reopened.DATA=self.app.DATA
        with closing(reopened.db()) as conn:
            value=conn.execute("select value from ui_settings where key='ai_work_options'").fetchone()[0]
            self.assertEqual(json.loads(value),options)
        self.assertFalse(self.started)

    def test_all_public_assets_and_private_files_denied(self):
        bundle_url,bundle=script_bundle(SOURCE)
        for route in ['/',bundle_url,*PUBLIC]:
            with urllib.request.urlopen(self.url+route) as response:
                body=response.read();self.assertTrue(body,route)
                if route=='/':
                    self.assertNotIn(b'<!-- view:',body);self.assertNotIn(b'__TOKEN__',body)
                    self.assertIn(b'id="editor"',body)
                    self.assertIn(bundle_url.encode(),body)
                    self.assertEqual(response.headers['Cache-Control'],'no-store')
                if route==bundle_url:
                    self.assertEqual(body,bundle)
                    self.assertIn('immutable',response.headers['Cache-Control'])
        for route in ['/reader.py','/app/context.py','/tests/browser_bindings.js','/../AGENTS.md']:
            with self.assertRaises(urllib.error.HTTPError) as error:urllib.request.urlopen(self.url+route)
            self.assertEqual(error.exception.code,404)
    def test_translation_and_ocr_dispatch_to_the_correct_services(self):
        for route in ['/translation-start','/ocr-start']:
            self.assertEqual(self.call(route,{'book':'fixture'})['started'],route.split('-')[0][1:])
        self.assertEqual([name for name,args in self.started],['translation','ocr'])
        for route in ['/translation-status','/ocr-status','/translation-settings','/translation-proposals','/translation-review','/translation-finalize','/translation-cancel','/ocr-cancel']:
            self.call(route,{'book':'fixture'})
    def test_job_guards_and_token_survive_dispatch_split(self):
        with self.assertRaises(urllib.error.HTTPError) as error:self.call('/translation-start',token=False)
        self.assertEqual(error.exception.code,403);self.assertFalse(self.started)
        self.app.BATCH.status=lambda:dict(running=True,book_ids=['fixture'])
        for route in ['/translation-start','/ocr-start','/save','/undo-edit']:
            with self.assertRaises(urllib.error.HTTPError) as error:self.call(route,{'book':'fixture','cards':[]})
            self.assertEqual(error.exception.code,400)
        self.assertFalse(self.started)
    def test_module_manifest_and_source_syntax(self):
        self.assertEqual(len(SCRIPTS),len(set(SCRIPTS)))
        for path in SCRIPTS:self.assertTrue((SOURCE/path).is_file(),path)
        for path in SOURCE.rglob('*.py'):compile(path.read_text('utf-8-sig'),str(path),'exec')
        from tools.datasets import build, proper_nouns
        self.assertEqual(build.APP,SOURCE.parent)
        self.assertEqual(proper_nouns.APP,SOURCE.parent)
    def test_text_export_preserves_selected_fields(self):
        self.app.prepare_book=lambda book:None
        with closing(self.app.db()) as conn,conn:
            conn.execute('insert into books values(?,?,?,?,?)',('text','fixture','["1.png"]',0,'right'))
            conn.execute('insert into cards values(?,?,?)',('text',0,json.dumps([dict(id='a',original='source',translation='translated',note='private note')])) )
        result=self.app.export_text(['text'],['translation'])
        self.assertIn('translated',result);self.assertNotIn('source',result);self.assertNotIn('private note',result)

    def test_live_folder_navigation_and_saved_shortcuts(self):
        from unittest.mock import patch
        root=Path(self.temp.name)/'Shelf';nested=root/'Series';nested.mkdir(parents=True)
        pages=nested/'01';pages.mkdir();(pages/'1.png').write_bytes(b'page')
        archive=nested/'02.cbz'
        with zipfile.ZipFile(archive,'w') as z:z.writestr('p.png',b'page')
        (nested/'other.txt').write_text('ignored')
        self.assertEqual(self.call('/library-folder')['entries'],[])
        self.call('/manga-folders',dict(folders=[str(root)]))
        with patch.object(self.app,'pages',side_effect=AssertionError('listing opened a book')):
            self.assertEqual([e['name'] for e in self.call('/library-folder')['entries']],['Series'])
            current=self.call('/library-folder',dict(path=str(nested)))
            self.assertEqual([e['name'] for e in current['entries']],['01','02.cbz'])
            self.assertEqual(self.call('/library-folder',dict(path=str(nested),stamp=current['stamp'])),{'unchanged':True})
            listing=self.call('/library-folder',dict(path=str(pages)))
            self.assertEqual(listing['images'],1)
            self.assertEqual(listing['entries'],[])
            self.assertEqual(listing['volume'],dict(path=str(pages),name='01',kind='pages',images=1,favorite=False))
        self.assertEqual(self.call('/library'),[])
        self.call('/library-favorite',dict(path=str(pages),kind='folder',enabled=True))
        book=self.call('/library-resolve',dict(paths=[str(pages)]))[0]
        self.call('/bookmark-add',dict(book=book,page=0))
        self.assertEqual(self.call('/open',dict(source=str(pages)))['book'],book)
        neighbors=self.call('/volume-list',dict(book=book))
        self.assertTrue(any(e.get('source')==str(archive) for e in neighbors))
        self.assertEqual(len(self.call('/library')),1)
        renamed=archive.with_suffix('.zip');archive.rename(renamed)
        self.assertEqual([e['name'] for e in self.call('/library-folder',dict(path=str(nested)))['entries']],['01','02.zip'])
        selection=self.call('/library-resolve',dict(paths=[str(nested)],folders=[str(nested)]))
        self.assertEqual(len(selection),2);self.assertIn(book,selection)
        (nested/'cover.PNG').write_bytes(b'cover')
        self.assertEqual(self.call('/library-pick',dict(path=str(nested)))['has_images'],True)
        direct=self.call('/library-resolve',dict(paths=[str(nested)],folders=[str(nested)],direct_image_folders=True))
        self.assertEqual(direct,[self.call('/open',dict(source=str(nested)))['book']])
        self.call('/manga-folders',dict(folders=[]))
        self.assertEqual(self.call('/library-folder',dict(path=str(nested)))['entries'],[])
        self.assertEqual(self.call('/bookmarks')[0]['book'],book)
        self.assertEqual(self.call('/library-folder',dict(favorites=True))['entries'][0]['path'],str(pages))
        self.assertEqual(self.call('/library-folder',dict(path=str(pages),favorite_root=str(pages)))['images'],1)
        self.app.initialize_reader()
        self.assertEqual(self.call('/library-folder',dict(favorites=True))['entries'][0]['path'],str(pages))
        self.call('/library-favorite',dict(path=str(pages),enabled=False))
        self.assertEqual(self.call('/library-folder',dict(favorites=True))['entries'],[])
        self.assertTrue(self.call('/library-pick',dict(path=str(nested)))['folder'])
        self.assertEqual([Path(p) for p in self.call('/manga-folders')],[nested])
        self.call('/library-pick',dict(path=str(renamed),parent_for_file=True))
        self.assertEqual([Path(p) for p in self.call('/manga-folders')],[nested])
    def alignment_fixture(self):
        folder = Path(self.temp.name)/'pages'
        folder.mkdir()
        refs = ['01.png','02.png','03.png','04.png']
        for name in refs:
            (folder/name).write_bytes(name.encode())
        book = self.call('/open', dict(source=str(folder)))['book']
        pages = [dict(page=i+1, image=name, page_note='meta-'+name,
                      cards=[dict(id=name, original=name, translation='tr-'+name, note='keep', custom=[1])])
                 for i,name in enumerate(refs)]
        doc = dict(schema_version=1,book_id=book,images=refs,pages=pages,extra={'keep':True})
        sidecar = folder/'captions.mscd'
        sidecar.write_text(json.dumps(doc), encoding='utf-8')
        self.call('/load', dict(book=book))
        return folder,book,sidecar,doc

    def test_archive_page_delete_rejected(self):
        archive=Path(self.temp.name)/'archive.cbz'
        with zipfile.ZipFile(archive,'w') as packed:
            for name in ['1.png','2.png']:
                packed.writestr(name,b'page')
        original=archive.read_bytes()
        opened=self.call('/open',dict(source=str(archive)))
        self.assertFalse(opened['folderSource'])
        book=opened['book']
        draft=self.call('/subtitle-page-layout',dict(book=book))
        with self.assertRaises(urllib.error.HTTPError):
            self.call('/subtitle-page-layout',dict(book=book,revision=draft['revision'],deletePage=0))
        self.assertEqual(archive.read_bytes(),original)
        self.assertEqual(self.call('/load',dict(book=book))['refs'],opened['refs'])

    def test_remove_folder_image_and_shift_subtitles(self):
        from unittest.mock import patch
        folder,book,sidecar,doc = self.alignment_fixture()
        self.call('/bookmark-add',dict(book=book,page=2))
        def remove(page):
            draft=self.call('/subtitle-page-layout',dict(book=book))
            self.call('/subtitle-page-layout',dict(book=book,revision=draft['revision'],deletePage=page))
        with patch.object(type(self.app.card_storage()),'save',side_effect=OSError('test')):
            with self.assertRaises(urllib.error.HTTPError):remove(1)
        self.assertEqual((folder/'02.png').read_bytes(),b'02.png')
        self.assertEqual(json.loads(sidecar.read_bytes()),doc)
        remove(1)
        self.assertFalse((folder/'02.png').exists())
        self.assertEqual((folder/'.mscd-trash'/'02.png.deleted').read_bytes(),b'02.png')
        saved=json.loads(sidecar.read_bytes())
        self.assertEqual(saved['images'],['01.png','03.png','04.png'])
        self.assertEqual(saved['pages'][1]['page_note'],'meta-03.png')
        opened=self.call('/open',dict(source=str(folder)))
        self.assertTrue(opened['folderSource'])
        self.assertEqual(opened['cards']['1'][0]['id'],'03.png')
        with urllib.request.urlopen(self.url+'/image/'+book+'/1?ref=03.png') as image:
            self.assertEqual(image.read(),b'03.png')
        self.assertEqual(self.call('/bookmarks')[0]['page'],1)
        remove(2)
        remove(0)
        with self.assertRaises(urllib.error.HTTPError):remove(0)
        self.assertTrue((folder/'03.png').exists())

    def test_subtitle_layout_save_preview_conflicts_and_portable_roundtrip(self):
        folder,book,sidecar,doc = self.alignment_fixture()
        original = sidecar.read_bytes()
        with closing(self.app.db()) as conn, conn:
            conn.execute('insert into ocr_completed values(?,?)',(book,1))
            for name in ('02.png','03.png'):
                conn.execute('insert into translation_proposals(id,book,card,page) values(?,?,?,?)',
                             (name,book,name,doc['images'].index(name)))
        draft = self.call('/subtitle-page-layout',dict(book=book))
        self.assertEqual(draft['captions']['1'], ['tr-02.png'])
        self.assertEqual(sidecar.read_bytes(),original)
        def save(layout,revision=draft['revision']):
            return self.call('/subtitle-page-layout',dict(book=book,revision=revision,layout=layout))
        for invalid in ([0,1,1,3],[0,-1,2,3],[0,1,2]):
            with self.assertRaises(urllib.error.HTTPError):save(invalid)
        with self.assertRaises(urllib.error.HTTPError):save([0,1,2,3],'stale')
        sidecar.write_bytes(original+b' ')
        with self.assertRaises(urllib.error.HTTPError):save([1,None,0,3])
        self.assertEqual(sidecar.read_bytes(),original+b' ')
        with closing(self.app.db()) as conn:
            self.assertEqual([json.loads(body)[0]['id'] for body, in conn.execute('select body from cards order by page')],doc['images'])
        sidecar.write_bytes(original)
        self.assertTrue(save([1,None,0,3]))
        saved=json.loads(sidecar.read_bytes())
        self.assertEqual(saved['images'], doc['images'])
        self.assertEqual(saved['extra'],doc['extra'])
        self.assertEqual([p['page_note'] for p in saved['pages']],['meta-02.png','meta-01.png','meta-04.png'])
        self.assertEqual([p['cards'][0]['id'] for p in saved['pages']],['02.png','01.png','04.png'])
        self.assertEqual(saved['pages'][0]['cards'][0]['note'],'keep')
        self.assertEqual(saved['pages'][0]['cards'][0]['custom'],[1])
        self.assertEqual([p['image'] for p in saved['pages']],['01.png','03.png','04.png'])
        self.assertTrue(all((folder/ref).read_bytes()==ref.encode() for ref in doc['images']))
        with closing(self.app.db()) as conn:
            self.assertEqual(conn.execute('select card,page from translation_proposals').fetchall(),[('02.png',0)])
            self.assertEqual(conn.execute('select page from ocr_completed').fetchall(),[(0,)])
        with self.assertRaises(urllib.error.HTTPError):save([0,1,2,3])
        self.app._prepared_books.clear()
        self.assertEqual(self.call('/open',dict(source=str(folder)))['cards']['2'][0]['id'],'01.png')

    def test_open_removed_image_then_repair_in_editor(self):
        folder,book,sidecar,doc = self.alignment_fixture()
        (folder/'translation-draft.json').write_text(json.dumps(dict(pages=[dict(image='02.png',cards=[])])),encoding='utf-8')
        self.call('/save',dict(book=book,page=3,mode='split'))
        self.call('/bookmark-add',dict(book=book,page=2))
        original=sidecar.read_bytes()
        (folder/'02.png').unlink()
        opened=self.call('/open',dict(source=str(folder),offer_alignment=True))
        self.assertEqual(opened,dict(alignment_book=book))
        draft=self.call('/subtitle-page-layout',dict(book=book))
        self.assertEqual(draft['sources'],doc['images'])
        self.assertEqual(draft['refs'],['01.png','03.png','04.png'])
        with urllib.request.urlopen(self.url+'/alignment-image/'+book+'/1') as reply:
            self.assertEqual(reply.read(),b'03.png')
        self.assertEqual(sidecar.read_bytes(),original)
        self.call('/subtitle-page-layout',dict(book=book,layout=[0,2,3],revision=draft['revision']))
        saved=json.loads(sidecar.read_bytes())
        self.assertEqual(saved['pages'][1]['page_note'],'meta-03.png')
        self.assertEqual(saved['images'],draft['refs'])
        opened=self.call('/open',dict(source=str(folder)))
        self.assertEqual((opened['page'],opened['cards']['1'][0]['id']),(2,'03.png'))
        self.assertEqual(self.call('/bookmarks')[0]['page'],1)

    def test_open_already_corrected_subtitles_without_rewriting(self):
        folder,book,sidecar,doc=self.alignment_fixture()
        (folder/'02.png').unlink()
        del doc['images'][1],doc['pages'][1]
        for i,page in enumerate(doc['pages']):page['page']=i+1
        invalid=json.loads(json.dumps(doc))
        invalid['pages'][1]['cards']=invalid['pages'][0]['cards']
        sidecar.write_text(json.dumps(invalid),encoding='utf-8')
        with self.assertRaises(urllib.error.HTTPError):self.call('/open',dict(source=str(folder)))
        with closing(self.app.db()) as conn:
            self.assertEqual(len(json.loads(conn.execute('select refs from books where id=?',(book,)).fetchone()[0])),4)
        sidecar.write_text(json.dumps(doc),encoding='utf-8')
        original=sidecar.read_bytes()
        opened=self.call('/open',dict(source=str(folder)))
        self.assertEqual(opened['refs'],doc['images'])
        self.assertEqual(opened['cards']['1'][0]['id'],'03.png')
        self.assertEqual(sidecar.read_bytes(),original)

    def test_volume_follows_same_book_split_page_order_across_reopens(self):
        folder = Path(self.temp.name)/'17'
        folder.mkdir()
        refs = ([f'{i:03d}.png' for i in range(1,13)] +
                [f'012{i:02d}.png' for i in range(1,15)] + ['013.png','101.png','229.png'])
        for name in refs:
            (folder/name).write_bytes(name.encode())
        book, = self.call('/library-resolve',dict(paths=[str(folder)]))
        with closing(self.app.db()) as conn, conn:
            conn.execute('update books set page=12 where id=?',(book,))
            conn.execute('insert into bookmarks(book,page,created) values(?,12,1)',(book,))
            conn.execute('insert into ocr_completed values(?,12)',(book,))
        sidecar = folder/'17.mscd'
        doc = dict(schema_version=1,book_id=book,images=refs,pages=[
            dict(page=i+1,image=name,cards=[dict(id=name,original=name,note='keep')])
            for i,name in enumerate(refs)])
        raw = json.dumps(doc).encode()
        sidecar.write_bytes(raw)
        for route, args in [('/open',dict(source=str(folder),volume_direction=1,volume_boundary=True)),
                            ('/load',dict(book=book)),('/open',dict(source=str(folder)))]:
            self.app._prepared_books.clear()
            opened = self.call(route,dict(args,offer_alignment=True))
            self.assertEqual(opened['refs'], refs)
            self.assertEqual(opened['cards']['12'][0]['id'],'01201.png')
            self.assertEqual(opened['cards']['26'][0]['note'],'keep')
        self.assertEqual(opened['page'],26)
        self.assertEqual(self.call('/bookmarks')[0]['page'],26)
        with closing(self.app.db()) as conn:
            self.assertEqual(conn.execute('select page from ocr_completed where book=?',(book,)).fetchone(),(26,))
        draft = self.call('/subtitle-page-layout',dict(book=book))
        self.assertEqual(draft['refs'],draft['sources'])
        for path in ('image','alignment-image'):
            with urllib.request.urlopen(self.url+'/'+path+'/'+book+'/12') as reply:
                self.assertEqual(reply.read(),b'01201.png')
        self.assertEqual(sidecar.read_bytes(),raw)

    def test_first_open_can_preview_and_repair_without_import_on_cancel(self):
        folder = Path(self.temp.name)/'new'
        folder.mkdir()
        for name in ['1.png','2.png','3.png']:
            (folder/name).write_bytes(name.encode())
        book, = self.call('/library-resolve',dict(paths=[str(folder)]))
        sidecar = folder/'new.mscd'
        raw = json.dumps(dict(schema_version=1,book_id=book,images=['1.png','3.png'],extra='keep',
            pages=[dict(page=2,image='3.png',page_note='keep',cards=[dict(id='third',original='orig',note='keep')])])).encode()
        sidecar.write_bytes(raw)
        for route, args in [('/open',dict(source=str(folder))),('/load',dict(book=book))]:
            self.assertEqual(self.call(route,dict(args,offer_alignment=True)),dict(alignment_book=book))
        draft = self.call('/subtitle-page-layout',dict(book=book))
        self.assertEqual(draft['refs'],['1.png','2.png','3.png'])
        self.assertEqual(draft['sources'],['1.png','3.png'])
        self.assertEqual(draft['captions'],{'1':['orig']})
        with closing(self.app.db()) as conn:
            for table in ('cards','study_card_sync'):
                self.assertIsNone(conn.execute('select 1 from '+table+' where book=?',(book,)).fetchone())
        self.assertEqual(sidecar.read_bytes(),raw)
        args=dict(book=book,layout=[0,None,1],revision=draft['revision'])
        sidecar.write_bytes(raw+b' ')
        with self.assertRaises(urllib.error.HTTPError):self.call('/subtitle-page-layout',args)
        self.assertEqual(sidecar.read_bytes(),raw+b' ')
        sidecar.write_bytes(raw)
        self.assertTrue(self.call('/subtitle-page-layout',args))
        reopened = self.call('/open',dict(source=str(folder),offer_alignment=True))
        self.assertEqual(reopened['cards']['2'][0]['id'],'third')
        saved=json.loads(sidecar.read_bytes())
        self.assertEqual((saved['extra'],saved['pages'][0]['page_note'],saved['pages'][0]['cards'][0]['note']),('keep',)*3)

    def test_unrelated_sidecar_cannot_reorder_or_replace_local_pages(self):
        folder,book,sidecar,doc=self.alignment_fixture()
        doc['book_id']='other'
        doc['images'].reverse()
        for page in doc['pages']:
            page['page']=doc['images'].index(page['image'])+1
            page['cards'][0]['id']='unrelated-'+page['image']
        raw=json.dumps(doc).encode()
        sidecar.write_bytes(raw)
        self.app._prepared_books.clear()
        self.assertEqual(self.call('/open',dict(source=str(folder),offer_alignment=True)),dict(alignment_book=book))
        with self.assertRaises(urllib.error.HTTPError):self.call('/subtitle-page-layout',dict(book=book))
        with closing(self.app.db()) as conn:
            self.assertEqual(json.loads(conn.execute('select refs from books where id=?',(book,)).fetchone()[0]),self.app.pages(folder))
            self.assertEqual(json.loads(conn.execute('select body from cards where book=? and page=0',(book,)).fetchone()[0])[0]['id'],'01.png')
        self.assertEqual(sidecar.read_bytes(),raw)

    def test_layout_of_embedded_subtitles_saves_in_adjacent_copy(self):
        folder,_,_,doc=self.alignment_fixture()
        archive=folder.parent/'other.cbz'
        with zipfile.ZipFile(archive,'w') as packed:
            for name in doc['images']:packed.writestr('pages/'+name,b'page')
            packed.writestr('captions.mscd',json.dumps(doc))
        original=archive.read_bytes()
        bid=self.call('/open',dict(source=str(archive)))['book']
        draft=self.call('/subtitle-page-layout',dict(book=bid))
        self.call('/subtitle-page-layout',dict(book=bid,revision=draft['revision'],layout=[None,0,1,2]))
        self.assertEqual(archive.read_bytes(),original)
        exported=json.loads(archive.with_suffix('.mscd').read_bytes())
        self.assertEqual(exported['pages'][0]['page_note'],'meta-01.png')
        self.assertEqual(exported['pages'][0]['image'],'pages/02.png')
        args=dict(source=str(archive))
        options=self.call('/open',args)['subtitle_choice']['files']
        external=next(item for item in options if not item['inside'])
        headers={'X-Reader':self.app.TOKEN,'X-Subtitle-Choice':external['token']}
        request=urllib.request.Request(self.url+'/open',data=json.dumps(args).encode(),headers=headers)
        with urllib.request.urlopen(request,timeout=10) as response:
            self.assertEqual(json.load(response)['cards']['1'][0]['id'],'01.png')
        self.assertIn('subtitle_choice',self.call('/open',args))

    def test_existing_favorite_category_and_bookmarks_survive_migration(self):
        source=Path(self.temp.name)/'old';source.mkdir();(source/'1.png').write_bytes(b'page')
        with closing(self.app.db()) as conn,conn:
            conn.execute('drop table library_favorites')
            conn.execute('insert into books values(?,?,?,?,?)',('old-id',source.as_posix(),'["1.png"]',0,'split'))
            self.app.library_categories(conn)
            conn.execute('insert into manual_categories values(?,?)',('star','즐겨찾기'))
            conn.execute('insert into category_members values(?,?)',('star','old-id'))
            conn.execute('insert into bookmarks(book,page,created) values(?,?,?)',('old-id',0,1))
        self.app.initialize_reader()
        favorite=self.call('/library-folder',dict(favorites=True))['entries'][0]
        self.assertEqual(Path(favorite['path']),source)
        self.assertEqual(self.call('/open',dict(source=favorite['path']))['book'],'old-id')
        self.assertEqual(self.call('/bookmarks')[0]['book'],'old-id')
        self.call('/library-favorite',dict(path=favorite['path'],enabled=False))
        self.app.initialize_reader()
        self.assertEqual(self.call('/library-folder',dict(favorites=True))['entries'],[])

if __name__=='__main__':unittest.main()
