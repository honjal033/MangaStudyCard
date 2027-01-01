"""Real temporary databases/files: sidecars, relinking and category ownership."""
from support import SOURCE, create_test_app
import json
import tempfile
import zipfile
import types
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from core import card_schema

ROOT=SOURCE
def load_reader():
    return create_test_app()

class SidecarTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='msc_sidecar_');self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name);self.r=load_reader();r=self.r
        r.APP=self.base/'app';r.DATA=self.base/'db';r.USER_DATA=self.base/'data';r.EXPORT=r.APP/'study_card'
        r.initialize_reader();r.EXPORT.mkdir(parents=True)
        self.manga=self.base/'manga';self.source=self.manga/'Work'/'01';self.source.mkdir(parents=True)
        (self.source/'1.png').write_bytes(b'fixture')
        with closing(r.db()) as c,c:c.execute('insert or replace into ui_settings values(?,?)',('manga_folders',json.dumps([str(self.manga)])))
        self.add_book('a',self.source)
    def add_book(self,bid,path):
        with closing(self.r.db()) as c,c:
            c.execute('insert into books values(?,?,?,?,?)',(bid,str(path),json.dumps(['1.png']),0,'right'))
            c.execute('insert into book_names values(?,?,?)',(bid,'Work',path.name))
    def payload(self,text='translation',bid='portable'):
        return dict(schema_version=1,book_id=bid,author=dict(ja='Author',en='Author',ko='Author',custom='keep'),images=['1.png'],pages=[dict(page=1,image='1.png',custom_page='keep',cards=[dict(id='unchanged-id',original='source',reading='reading',translation=text,note='keep',extra={'keep':True})])],extra_root={'keep':True})
    def cards(self,bid='a'):
        with closing(self.r.db()) as c:
            row=c.execute('select body from cards where book=?',(bid,)).fetchone();return json.loads(row[0]) if row else []
    def write(self,path,payload):path.write_text(json.dumps(payload),encoding='utf-8')
    def test_schema_upgrade_cached_file_only_once(self):
        path=self.source/'original.mscd'
        data=self.payload()
        self.write(path,data)
        raw=path.read_bytes()
        self.r.prepare_book('a')
        self.assertEqual(path.read_bytes(),raw)
        def add_field(doc):
            doc['pages'][0]['cards'][0]['new_field']='first'
        def next_step(doc):
            self.assertEqual(doc['schema_version'],'1.1')
            doc['pages'][0]['cards'][0]['new_field']+=' second'
        formats=((1,None),('1.1',add_field),('1.2',next_step))
        with patch.object(card_schema,'FORMATS',formats):
            self.r._prepared_books.clear()
            self.r.prepare_book('a')
            data['schema_version']='1.2'
            data['pages'][0]['cards'][0]['new_field']='first second'
            self.assertEqual(json.loads(path.read_bytes()),data)
            self.assertEqual(self.cards(),data['pages'][0]['cards'])
            with closing(self.r.db()) as c,c,patch.object(type(self.r.card_storage()),'save',side_effect=AssertionError):
                self.assertFalse(self.r.card_storage().load(c,'a'))
            self.assertEqual(self.r.export_book('a'),path)
            self.assertEqual(json.loads(path.read_bytes())['schema_version'],'1.2')

    def test_unknown_or_invalid_upgrade_never_replaces_file(self):
        path=self.source/'original.mscd'
        def invalid(doc):
            doc['pages'][0]['cards'][0]['id']=''
        with patch.object(card_schema,'FORMATS',((1,None),('1.1',invalid))):
            for version in ('1.10',True,None,1):
                with self.subTest(version=version):
                    self.write(path,dict(self.payload(),schema_version=version))
                    raw=path.read_bytes()
                    with self.assertRaises(ValueError):
                        self.r.prepare_book('a')
                    self.assertEqual(path.read_bytes(),raw)
                    self.assertEqual(self.cards(),[])

    def test_external_change_during_upgrade_rolls_back_import(self):
        path=self.source/'original.mscd'
        self.write(path,self.payload())
        external=self.payload('external')
        storage=self.r.card_storage()
        with patch.object(card_schema,'FORMATS',((1,None),('1.1',lambda doc:None))), closing(self.r.db()) as c,c:
            original=self.r.import_study_card
            def concurrent_edit(*args,**kwargs):
                original(*args,**kwargs)
                self.write(path,external)
            with patch.object(self.r,'import_study_card',side_effect=concurrent_edit):
                with self.assertRaisesRegex(ValueError,'변환 중'):
                    storage.load(c,'a')
        self.assertEqual(json.loads(path.read_bytes()),external)
        self.assertEqual(self.cards(),[])

    def test_archive_upgrade_uses_external_copy(self):
        archive=self.manga/'test.cbz'
        with zipfile.ZipFile(archive,'w') as z:
            z.writestr('1.png',b'fixture')
            z.writestr('captions.mscd',json.dumps(self.payload()))
        raw=archive.read_bytes()
        self.add_book('b',archive)
        with patch.object(card_schema,'FORMATS',((1,None),('1.1',lambda d:d.update(new_field=True)))):
            self.r.prepare_book('b')
            self.assertEqual(archive.read_bytes(),raw)
            target=archive.with_suffix('.mscd')
            self.assertEqual(json.loads(target.read_bytes()),dict(self.payload(),schema_version='1.1',new_field=True))
            with closing(self.r.db()) as c,c:
                self.assertEqual(self.r.card_storage().location(c,'b').source,target)
                self.assertFalse(self.r.card_storage().load(c,'b'))

    def test_adjacent_auto_and_portable_identity(self):
        p=self.source.with_name('01.mscd');data=self.payload();self.write(p,data)
        self.r.prepare_book('a');self.assertEqual(self.cards(),data['pages'][0]['cards'])
        before=p.read_bytes();saved=self.r.export_book('a')
        self.assertEqual(saved,self.source/'_01.mscd');self.assertEqual(p.read_bytes(),before)
        self.assertEqual(self.r.export_book('a'),saved)
        out=json.loads(saved.read_text('utf-8'))
        self.assertEqual(out['book_id'],'portable');self.assertEqual(out['extra_root'],data['extra_root']);self.assertEqual(out['pages'],data['pages']);self.assertEqual(out['author'],data['author'])
        for ext in ('.zip','.epub','.cbz'):
            bid=ext[1:];source=self.manga/('Second'+ext);self.add_book(bid,source)
            with closing(self.r.db()) as c:self.assertEqual(self.r.study_path(c,bid),self.manga/'Second.mscd')
    def test_manual_link_saved_back_and_removed_with_library(self):
        manual=self.base/'shared.mscd';data=self.payload();self.write(manual,data)
        self.add_book('portable',self.base/'other')
        with closing(self.r.db()) as c,c:self.r.card_storage().link(c,'a',str(manual))
        self.r._prepared_books.add('a');self.assertFalse(self.cards('portable'))
        with closing(self.r.db()) as c,c:
            updated=self.cards();updated[0]['translation']='edited';c.execute('update cards set body=? where book=?',(json.dumps(updated),'a'))
        self.r.export_book('a');self.assertEqual(json.loads(manual.read_text('utf-8'))['pages'][0]['cards'][0]['translation'],'edited')
        raw=manual.read_bytes()
        with closing(self.r.db()) as c,c:
            c.execute('delete from cards where book=?',('a',));c.execute('delete from book_names where book=?',('a',));c.execute('delete from books where id=?',('a',))
            self.assertFalse(c.execute('select * from study_card_links where book=?',('a',)).fetchall());self.assertFalse(c.execute('select * from study_card_sync where book=?',('a',)).fetchall())
        self.add_book('a',self.source)
        with closing(self.r.db()) as c:self.assertEqual(self.r.study_path(c,'a'),self.source/'_01.mscd')
        self.assertEqual(raw,manual.read_bytes())
    def test_automatic_disconnect_and_save_as(self):
        p=self.base/'linked.mscd';self.write(p,self.payload())
        with closing(self.r.db()) as c,c:self.r.card_storage().link(c,'a',str(p))
        self.r._prepared_books.add('a');original=p.read_bytes();target=self.base/'copy.mscd'
        self.r.export_book('a',destination=target)
        with closing(self.r.db()) as c,c:
            self.assertEqual(self.r.study_path(c,'a'),target);self.r.card_storage().automatic(c,'a')
        self.assertFalse(self.cards());self.assertTrue(target.is_file());self.assertEqual(original,p.read_bytes());self.assertFalse(self.source.with_name('01.mscd').exists())
    def test_external_edits_are_loaded_or_protected(self):
        p=self.source/'arbitrary.mscd';self.write(p,self.payload());self.r.prepare_book('a');self.r.export_book('a')
        changed=json.loads(p.read_text('utf-8'));changed['pages'][0]['cards'][0]['translation']='external';self.write(p,changed)
        with self.assertRaises(ValueError):self.r.export_book('a')
        self.assertEqual(json.loads(p.read_text('utf-8'))['pages'][0]['cards'][0]['translation'],'external')
        with closing(self.r.db()) as c,c:self.r.card_storage().load(c,'a')
        self.assertEqual(self.cards()[0]['translation'],'external')
        self.r.export_book('a')
    def test_invalid_link_rolls_back(self):
        p=self.base/'bad.mscd';bad=self.payload();bad['images']=['other.png'];self.write(p,bad)
        with self.assertRaises(ValueError):
            with closing(self.r.db()) as c,c:self.r.card_storage().link(c,'a',str(p))
        with closing(self.r.db()) as c:self.assertFalse(c.execute('select * from study_card_links').fetchall())
    def test_folder_internal_subtitles_take_precedence_and_keep_their_name(self):
        inside=self.source/'자막'/'임의 이름.MSCD';inside.parent.mkdir()
        outside=self.source.with_name('01.mscd')
        self.write(inside,self.payload('inside'));self.write(outside,self.payload('outside'))
        self.r.prepare_book('a');self.assertEqual(self.cards()[0]['translation'],'inside')
        self.assertEqual(self.r.export_book('a'),inside)
        self.assertEqual(json.loads(outside.read_bytes()),self.payload('outside'))
    def test_folder_skips_unrelated_siblings_and_nested_volumes(self):
        self.write(self.source.with_name('other.mscd'),self.payload('wrong'))
        child=self.source/'next';child.mkdir();(child/'1.png').write_bytes(b'page')
        self.write(child/'sub.mscd',self.payload('other volume'))
        self.r.prepare_book('a');self.assertEqual(self.cards(),[])
        self.assertEqual(self.r.export_book('a'),self.source/'_01.mscd')

    def test_existing_folder_subtitle_keeps_original_name(self):
        original=self.source/'01.mscd'
        self.write(original,self.payload())
        self.r.prepare_book('a')
        self.assertEqual(self.r.export_book('a'),original)
        self.assertEqual(list(self.source.glob('*.mscd')),[original])
    def test_repacked_pages_require_order_and_relative_subfolders(self):
        from core.card_document import align_page_root
        data=dict(images=[r'old\a\1.png',r'old\b\2.png'],pages=[dict(page=2,image=r'old\b\2.png',cards=[])])
        refs=['new/images/a/1.png','new/images/b/2.png']
        self.assertEqual(align_page_root(data,refs)['pages'][0]['image'],refs[1])
        self.assertIs(align_page_root(data,refs[::-1]),data)
        self.assertIs(align_page_root(data,[refs[0],'new/images/c/2.png']),data)
        self.assertIs(align_page_root(data,['../a/1.png','../b/2.png']),data)

    def test_archives_open_edit_reopen_and_restore(self):
        import threading, urllib.request
        from http.server import HTTPServer
        server=HTTPServer(('127.0.0.1',0),self.r.Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        self.addCleanup(thread.join);self.addCleanup(server.server_close);self.addCleanup(server.shutdown)
        def api(route,choice='',**args):
            req=urllib.request.Request(f'http://127.0.0.1:{server.server_port}/'+route,
                data=json.dumps(args).encode(),headers={'Content-Type':'application/json','X-Reader':self.r.TOKEN,'X-Subtitle-Choice':choice})
            with urllib.request.urlopen(req,timeout=10) as response:return json.load(response)
        for ext in ('zip','cbz','epub'):
            with self.subTest(ext=ext):
                archive=self.manga/('book-'+ext+'.'+ext);adjacent=archive.with_suffix('.mscd')
                with zipfile.ZipFile(archive,'w') as z:
                    if ext=='epub':
                        z.writestr('mimetype','application/epub+zip')
                        z.writestr('META-INF/container.xml','<container><rootfiles><rootfile full-path="OPS/book.opf"/></rootfiles></container>')
                        z.writestr('OPS/book.opf','<package><manifest><item id="p" href="1.png"/></manifest><spine><itemref idref="p"/></spine></package>')
                    z.writestr('OPS/1.png',b'image')
                    captions=self.payload('internal')
                    captions['images']=[r'Original\Images\1.png']
                    captions['pages'][0]['image']=captions['images'][0]
                    z.writestr('OPS/자막.MSCD',json.dumps(captions))
                    z.writestr('__MACOSX/OPS/._1.png',b'ignored')
                    z.writestr(r'__MACOSX\a.mscd',b'ignored')
                    z.writestr('__MACOSX/._자막.mscd',b'ignored')
                if ext=='zip':self.write(adjacent,self.payload('external'))
                other=adjacent.read_bytes() if adjacent.is_file() else None
                raw=archive.read_bytes()
                result=api('open',source=str(archive))
                if other:
                    options=result['subtitle_choice']['files']
                    self.assertEqual([f['name'] for f in options],['OPS/자막.MSCD',adjacent.name])
                    result=api('open',source=str(archive),choice=options[1]['token'])
                    bid=result['book']
                    self.assertEqual(result['cards']['0'][0]['translation'],'external')
                    self.assertEqual(api('load',book=bid)['cards']['0'][0]['translation'],'external')
                    choices=api('card-file-auto',book=bid)['subtitle_choice']['files']
                    self.assertEqual(api('load',book=bid)['cards']['0'][0]['translation'],'external')
                    api('card-file-auto',book=bid,choice=choices[0]['token'])
                    result=api('load',book=bid)
                bid=result['book'];cards=result['cards']['0']
                self.assertEqual(cards[0]['translation'],'internal')
                info=api('card-file-info',book=bid);self.assertIn('OPS/자막.MSCD',info['path'])
                target=Path(info['save_path']);self.assertFalse(target.exists())
                api('save',book=bid,page=0,mode='split');self.assertFalse(target.exists())
                cards[0]['translation']='edited';api('save',book=bid,page=0,mode='split',cards=cards)
                self.assertEqual(archive.read_bytes(),raw);self.assertEqual(target.parent,archive.parent)
                if other:self.assertEqual(adjacent.read_bytes(),other);self.assertNotEqual(target,adjacent)
                else:self.assertEqual(target,adjacent)
                saved=json.loads(target.read_bytes());self.assertEqual(saved['book_id'],'portable')
                self.assertEqual(saved['pages'][0]['custom_page'],'keep');self.assertEqual(saved['images'],['OPS/1.png'])
                self.assertEqual(saved['pages'][0]['cards'][0]['translation'],'edited')
                self.r._prepared_books.clear()
                self.assertEqual(api('load',book=bid)['cards']['0'][0]['translation'],'edited')
                self.assertTrue(api('card-file-info',book=bid)['edit_copy'])
                self.assertIn('subtitle_choice',api('open',source=str(archive)))
                self.assertEqual(api('load',book=bid)['cards']['0'][0]['translation'],'edited')
                options=api('card-file-auto',book=bid)['subtitle_choice']['files']
                self.assertEqual(len(options),3 if other else 2)
                if other:
                    self.assertEqual(target.name,'book-zip (편집본 1).mscd')
                    self.assertEqual(options[-1]['name'],target.name)
                api('card-file-auto',book=bid,choice=options[0]['token'])
                self.assertEqual(api('load',book=bid)['cards']['0'][0]['translation'],'internal')
                self.assertTrue(target.is_file())
    def test_archive_without_internal_file_uses_matching_sidecar_only(self):
        archive=self.source.parent/'volume.cbz';adjacent=archive.with_suffix('.mscd')
        with zipfile.ZipFile(archive,'w') as z:z.writestr('1.png',b'image')
        self.add_book('b',archive);self.write(archive.with_name('other.mscd'),self.payload('wrong'))
        self.r.prepare_book('b');self.assertEqual(self.cards('b'),[])
        self.write(adjacent,self.payload('matching'))
        with closing(self.r.db()) as c,c:self.r.card_storage().load(c,'b')
        self.assertEqual(self.cards('b')[0]['translation'],'matching')
        self.assertEqual(self.r.export_book('b'),adjacent)
    def test_registration_and_startup_do_not_create_empty_files(self):
        more=self.manga/'Other'/'02';more.mkdir(parents=True);(more/'1.png').write_bytes(b'fixture')
        self.r.scan_manga_path(self.manga)
        self.assertFalse(list(self.manga.rglob('*.mscd')))
        with patch.object(Path,'read_bytes',side_effect=AssertionError('Startup read file')):
            self.r.initialize_reader();self.assertEqual(len(self.r.library_entries()),2)
    def test_category_rename_delete_restore(self):
        
        with closing(self.r.db()) as c,c:old=self.r.correction_storage().path(c,'a')
        self.assertIsNotNone(old);old.write_text('custom corrections',encoding='utf-8')
        common=self.r.correction_root()/'common.md';common.parent.mkdir(parents=True,exist_ok=True);common.write_text('common',encoding='utf-8')
        with closing(self.r.db()) as c,c:
            owner=self.r.correction_storage().owner(c,'a')['id']
            c.execute('insert or replace into folder_categories values(?,?)',(owner,'Renamed'))
        self.assertEqual(old,self.r.book_correction('a'));self.assertEqual(old.read_text('utf-8'),'custom corrections')
        with closing(self.r.db()) as c,c:
            self.r.correction_storage().delete(c,owner);c.execute('insert into hidden_auto_categories values(?)',(owner,))
        self.assertFalse(old.exists());self.assertIsNone(self.r.book_correction('a'));self.assertEqual(common.read_text('utf-8'),'common');self.assertTrue(self.source.is_dir())
        with closing(self.r.db()) as c,c:c.execute('delete from hidden_auto_categories where path=?',(owner,))
        
        with closing(self.r.db()) as c,c:new=self.r.correction_storage().path(c,'a')
        self.assertEqual(old,new);self.assertNotIn('custom corrections',new.read_text('utf-8'))
    def test_legacy_migration_preserves_cards_and_corrections(self):
        data=self.payload(bid='a');legacy=self.r.EXPORT/'old_a.mscd';self.write(legacy,data)
        with closing(self.r.db()) as c,c:self.r.import_study_card(c,data,current_book='a')
        old=self.r.correction_file('Work');old.write_text('legacy work instructions',encoding='utf-8')
        self.r.export_book('a');self.assertFalse(legacy.exists());self.assertEqual(self.cards(),data['pages'][0]['cards'])
        with closing(self.r.db()) as c,c:moved=self.r.correction_storage().migrate(c)
        for previous in moved:Path(previous).unlink()
        self.assertFalse(old.exists());self.assertIn('legacy work instructions',self.r.book_correction('a').read_text('utf-8'))

    def test_http_link_switch_delete_and_stale_correction_editor(self):
        import threading,urllib.request,urllib.error
        from http.server import HTTPServer
        class Handler(self.r.Handler):
            def log_message(self,*args):pass
        server=HTTPServer(('127.0.0.1',0),Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        def api(route,**args):
            request=urllib.request.Request(f'http://127.0.0.1:{server.server_port}/'+route,data=json.dumps(args).encode(),headers={'Content-Type':'application/json','X-Reader':self.r.TOKEN})
            with urllib.request.urlopen(request,timeout=10) as response:return json.load(response)
        try:
            info=api('card-file-info',book='a');self.assertFalse(info['manual']);self.assertFalse(info['exists'])
            api('load',book='a');api('save',book='a',page=0,mode='right');self.assertFalse(Path(info['path']).exists())
            manual=self.base/'manual.mscd';self.write(manual,self.payload())
            info=api('card-file-link',book='a',path=str(manual));self.assertTrue(info['manual'])
            self.assertEqual(api('load',book='a')['cards']['0'][0]['id'],'unchanged-id')
            copy=self.base/'saved.mscd';self.assertEqual(Path(api('card-file-save-as',book='a',path=str(copy))['path']),copy)
            api('card-file-auto',book='a');self.assertFalse(self.cards());self.assertTrue(manual.exists() and copy.exists())
            api('card-file-link',book='a',path=str(manual))
            correction=api('corrections',book='a')
            owner=next(c for c in api('library-categories') if c['kind']=='auto' and not c['parent'])
            api('category-rename',category=owner['id'],kind='auto',name='New name')
            self.assertEqual(api('corrections',book='a')['path'],correction['path'])
            api('category-delete',category=owner['id'],kind='auto')
            self.assertFalse(Path(correction['path']).exists());self.assertEqual(len(api('library')),1)
            with self.assertRaises(urllib.error.HTTPError):api('save-corrections',book='a',path=correction['path'],previous_text=correction['text'],text='stale')
            api('category-restore',category=owner['id'])
            restored_info=api('corrections',book='a');restored=restored_info['path'];self.assertEqual(restored,correction['path']);self.assertNotEqual(restored_info['code'],correction['code'])
            raw=manual.read_bytes();api('delete-library',books=['a'])
            with closing(self.r.db()) as c:self.assertFalse(c.execute('select * from study_card_links').fetchall())
            self.assertEqual(raw,manual.read_bytes());self.assertFalse(Path(restored).exists())
        finally:server.shutdown();server.server_close();thread.join()

if __name__=='__main__':unittest.main()
