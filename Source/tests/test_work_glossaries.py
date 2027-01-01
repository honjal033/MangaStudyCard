from support import SOURCE, create_test_app
import hashlib
import json
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from test_correction_editor import CorrectionsTests
from test_sidecar_storage import SidecarTests
from translation_jobs import TranslationJobs


class WorkGlossaryTests(unittest.TestCase):
    setUp=SidecarTests.setUp
    add_book=SidecarTests.add_book
    endpoint=CorrectionsTests.endpoint

    def legacy(self,book='a',text=b'\xef\xbb\xbf# glossary\r\nname -> target\r\n',pair=('ja','ko')):
        with closing(self.r.db()) as c,c:
            storage=self.r.correction_storage();group=storage.owner(c,book)
            code=storage.identity(c,group['id'])
        p=self.r.correction_root(*pair)/'works'/code/'rules.md'
        p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(text)
        return p

    def test_nested_volumes_share_work_glossary_and_language_pairs(self):
        nested=self.source.parent/'1-5'/'02';nested.mkdir(parents=True);self.add_book('b',nested)
        with closing(self.r.db()) as c,c:
            a=self.r.correction_storage().path(c,'a',create_file=False)
            b=self.r.correction_storage().path(c,'b',create_file=False)
            en=self.r.correction_storage().path(c,'b','ja','en',create_file=False)
        self.assertEqual(a,self.source.parent/'glossary_ja_ko.md');self.assertEqual(a,b)
        self.assertEqual(en,a.with_name('glossary_ja_en.md'));self.assertFalse(a.exists())
        a.write_text('shared names',encoding='utf-8')
        self.assertEqual(self.r.book_correction('b').read_text('utf-8'),'shared names')

    def test_explicit_migration_preserves_bytes_and_leaves_source_until_commit(self):
        old=self.legacy();raw=old.read_bytes()
        with closing(self.r.db()) as c,c:
            moves=self.r.correction_storage().relocate(c)
        self.assertEqual(len(moves),1);source,target,digest=moves[0]
        self.assertEqual(Path(source),old);self.assertTrue(old.exists())
        self.assertEqual(Path(target).read_bytes(),raw);self.assertEqual(digest,hashlib.sha256(raw).hexdigest())
        old.unlink()
        self.assertEqual(self.r.book_correction('a'),Path(target))
        with closing(self.r.db()) as c,c:self.assertEqual(self.r.correction_storage().relocate(c),[])

    def test_conflicting_destination_is_not_overwritten_or_source_removed(self):
        old=self.legacy();destination=self.source.parent/'glossary_ja_ko.md';destination.write_bytes(b'other user data')
        with self.assertRaises(ValueError):
            with closing(self.r.db()) as c,c:self.r.correction_storage().relocate(c)
        self.assertTrue(old.exists());self.assertEqual(destination.read_bytes(),b'other user data')

    def test_portable_glossary_found_without_opening_settings(self):
        p=self.source.parent/'glossary_ja_ko.md';p.write_text('portable names',encoding='utf-8')
        self.assertEqual(self.r.book_correction('a'),p)
        with closing(self.r.db()) as c:
            self.assertEqual(c.execute('select count(*) from category_corrections').fetchone()[0],1)
        with patch.object(Path,'read_bytes',side_effect=AssertionError('unexpected startup file read')):
            self.r.initialize_reader();self.r.library_entries()

    def test_restore_rejects_old_editor_and_deletion_preserves_other_files(self):
        call=self.endpoint();_,first=call('corrections')
        args={k:first[k] for k in ('path','pair','exists','code')}
        args.update(previous_text='',text='work names')
        self.assertEqual(call('save-corrections',**args)[0],200)
        p=Path(first['path']);card=p.with_name('01.mscd');card.write_bytes(b'untouched')
        other=p.with_name('notes.md');other.write_text('notes',encoding='utf-8')
        with closing(self.r.db()) as c,c:
            storage=self.r.correction_storage();group=storage.owner(c,'a')
            storage.delete(c,group['id'])
        self.assertFalse(p.exists());self.assertEqual(card.read_bytes(),b'untouched');self.assertTrue(other.exists())
        _,second=call('corrections');self.assertEqual(first['path'],second['path']);self.assertNotEqual(first['code'],second['code'])
        self.assertEqual(call('save-corrections',**args)[0],400);self.assertFalse(p.exists())
        args['code']=second['code'];self.assertEqual(call('save-corrections',**args)[0],200)

    def test_deleted_last_book_can_cleanup_recorded_file(self):
        with closing(self.r.db()) as c,c:p=self.r.correction_storage().path(c,'a')
        with closing(self.r.db()) as c,c:
            c.execute('delete from books');self.r.correction_storage().cleanup(c)
            self.assertEqual(c.execute('select count(*) from category_correction_files').fetchone()[0],0)
        self.assertFalse(p.exists());self.assertTrue(self.source.is_dir())

    def test_manual_category_uses_card_directory_without_colliding(self):
        with closing(self.r.db()) as c,c:
            group=self.r.correction_storage().owner(c,'a');c.execute('insert into hidden_auto_categories values(?)',(group['id'],))
            c.execute('insert into manual_categories values(?,?)',('manual','Collection'))
            c.execute('insert into category_members values(?,?)',('manual','a'))
            p=self.r.correction_storage().path(c,'a',create_file=False)
            code=self.r.correction_storage().identity(c,'manual')
        self.assertEqual(p,self.source.parent/f'glossary_ja_ko_{code}.md')
        self.assertFalse(p.exists())

    def test_all_translation_engines_read_current_work_glossary(self):
        self.legacy(text=b'old rules')
        with closing(self.r.db()) as c,c:
            p=self.r.correction_storage().path(c,'a',create_file=False)
            c.execute('insert into cards values(?,?,?)',('a',0,json.dumps([dict(id='card',original='test',translation='')])))
        p.write_text('new work rules',encoding='utf-8')
        common=self.r.correction_root()/'common.md';common.write_text('local only',encoding='utf-8')
        for engine in ('local','xai','codex','grok'):
            manager=TranslationJobs(self.r)
            with patch.object(manager,'settings',return_value={}),patch.object(manager,'resolve_config',side_effect=lambda x:x),patch.object(self.r,'api_translation_settings') as api,patch.object(manager,'cli_config',return_value={'transport':engine}),patch('translation_jobs.threading.Thread') as thread:
                api.return_value.runtime.return_value={'transport':'openai','model':'fixture'}
                manager.start(dict(book='a',mode='book',page=0,engine=engine,fields=['translation']))
                config=thread.call_args.kwargs['args'][2]
                self.assertEqual(config['corrections'],'new work rules')
                self.assertEqual(config.get('common_corrections',''),'local only' if engine=='local' else '')


if __name__=='__main__':unittest.main()
