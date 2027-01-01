from support import SOURCE, create_test_app
import json,sys,threading,unittest,urllib.request,urllib.error
from pathlib import Path
from contextlib import closing
from unittest.mock import patch
import test_sidecar_storage as sidecar
from translation_jobs import TranslationJobs

class CorrectionsTests(unittest.TestCase):
 setUp=sidecar.SidecarTests.setUp
 add_book=sidecar.SidecarTests.add_book
 def endpoint(self):
  from http.server import HTTPServer
  server=HTTPServer(('127.0.0.1',0),self.r.Handler);t=threading.Thread(target=server.serve_forever,daemon=True);t.start();self.addCleanup(server.server_close);self.addCleanup(server.shutdown)
  def call(route,**args):
   req=urllib.request.Request(f'http://127.0.0.1:{server.server_port}/'+route,data=json.dumps(dict(book='a',**args)).encode(),headers={'X-Reader':self.r.TOKEN})
   try:
    with urllib.request.urlopen(req) as f:return 200,json.load(f)
   except urllib.error.HTTPError as e:return e.code,e.read().decode()
  return call
 def test_missing_common_and_work_not_created_on_load(self):
  call=self.endpoint();status,common=call('corrections',kind='common');self.assertEqual(status,200);self.assertEqual(common['title'],'JP-KR 공통 교정');self.assertFalse(common['exists']);self.assertEqual(common['text'],'');self.assertFalse(Path(common['path']).parent.exists())
  self.assertIsNone(self.r.book_correction('a'))
  status,work=call('corrections');self.assertEqual(status,200);self.assertFalse(work['exists']);self.assertEqual(Path(work['path']).parent,self.source.parent);self.assertFalse(self.r.book_correction('a').exists())
 def test_save_isolated_pairs_and_old_pair_rejected(self):
  call=self.endpoint();_,v=call('corrections',kind='common');args=dict(kind='common',pair=v['pair'],path=v['path'],exists=False,previous_text='',text='JP-KR rule')
  status,saved=call('save-corrections',**args);self.assertEqual(status,200);self.assertTrue(saved['exists'])
  with closing(self.r.db()) as c,c:self.r._language_module.change(c,'a',dict(source_language='ja',target_language='en'))
  _,en=call('corrections',kind='common');self.assertEqual(en['pair'],['ja','en']);self.assertEqual(en['text'],'');self.assertFalse(Path(en['path']).exists());self.assertNotEqual(en['path'],v['path'])
  self.assertEqual(call('save-corrections',**args)[0],400);self.assertEqual(Path(v['path']).read_text('utf-8'),'JP-KR rule')
  status,_=call('save-corrections',kind='common',pair=en['pair'],path=en['path'],exists=False,previous_text='',text='JP-EN rule');self.assertEqual(status,200);self.assertEqual(Path(v['path']).read_text('utf-8'),'JP-KR rule')
 def test_conflict_deleted_file_and_no_card_history_changes(self):
  call=self.endpoint();_,v=call('corrections',kind='common');p=Path(v['path']);p.parent.mkdir(parents=True);p.write_text('before','utf-8');_,v=call('corrections',kind='common')
  with closing(self.r.db()) as c:before=[c.execute('select * from '+table).fetchall() for table in ['cards','edit_history','redo_history']]
  args=dict(kind='common',pair=v['pair'],path=v['path'],exists=True,previous_text='before',text='after')
  p.write_text('external','utf-8');self.assertEqual(call('save-corrections',**args)[0],400);self.assertEqual(p.read_text('utf-8'),'external')
  p.unlink();self.assertEqual(call('save-corrections',**args)[0],400);self.assertFalse(p.exists())
  self.assertEqual(call('save-corrections',kind='common',pair=v['pair'],path=v['path'],exists=False,previous_text='',text='manual')[0],200)
  with closing(self.r.db()) as c:after=[c.execute('select * from '+table).fetchall() for table in ['cards','edit_history','redo_history']]
  self.assertEqual(before,after)
 def test_translation_skips_missing_files_then_reads_selected_pair(self):
  with closing(self.r.db()) as c,c:c.execute('insert into cards values(?,?,?)',('a',0,json.dumps([dict(id='card',original='今日は晴れです。',reading='',translation='')])))
  manager=TranslationJobs(self.r)
  with patch.object(manager,'settings',return_value={}),patch.object(manager,'resolve_config',side_effect=lambda x:x),patch('translation_jobs.threading.Thread') as thread:
   manager.start(dict(book='a',mode='book',page=0));conf=thread.call_args.kwargs['args'][2];self.assertEqual(conf['common_corrections'],'');self.assertEqual(conf['corrections'],'');self.assertFalse((self.r.APP/'corrections').exists())
   root=self.r.correction_root();root.mkdir(parents=True);(root/'common.md').write_text('ko common','utf-8')
   manager.state['running']=False;manager.start(dict(book='a',mode='book',page=0));self.assertEqual(thread.call_args.kwargs['args'][2]['common_corrections'],'ko common')
   with closing(self.r.db()) as c,c:self.r._language_module.change(c,'a',dict(source_language='ja',target_language='en'))
   manager.state['running']=False;manager.start(dict(book='a',mode='book',page=0));conf=thread.call_args.kwargs['args'][2];self.assertEqual(conf['common_corrections'],'');self.assertEqual(conf['corrections'],'');self.assertFalse(self.r.correction_root('ja','en').exists())

if __name__=='__main__':unittest.main(verbosity=2)
