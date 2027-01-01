from support import SOURCE, create_test_app
import io
import json
import types
import unittest
from unittest.mock import patch
import test_card_languages as language
import translation_worker as worker
from batch_jobs import BatchJobs
from features.ai_tasks.routes import handle_batch_start
from features.translation.jobs import UnsupportedReadingLanguage

class ChoiceTests(unittest.TestCase):
    setUp=language.LanguageTests.setUp
    add_book=language.LanguageTests.add_book
    payload=language.LanguageTests.payload
    cards=language.LanguageTests.cards
    write=language.LanguageTests.write
    seed=language.LanguageTests.seed
    update=language.LanguageTests.update
    switch=language.LanguageTests.switch

    def captured(self, fields, engine='local', overwrite=True):
        manager=self.r.TRANSLATOR
        manager.state['running']=False
        with patch.object(manager,'settings',return_value={'name':'test'}),patch.object(manager,'resolve_config',side_effect=lambda c:c),patch('translation_jobs.threading.Thread') as thread:
            state=manager.start(dict(book='a',mode='book',page=0,engine=engine,overwrite=overwrite,fields=fields))
        args=thread.call_args.kwargs['args'] if thread.called else None
        return state,args

    def run_result(self,args,candidate):
        process=types.SimpleNamespace(stdin=io.StringIO(),stdout=io.StringIO(json.dumps({'type':'result','cards':[candidate]})+'\n'),wait=lambda:0,poll=lambda:0)
        with patch('features.ai_tasks.worker.subprocess.Popen',return_value=process):self.r.TRANSLATOR.run(*args)

    def test_overwrite_clears_stale_reading_and_note_only_on_approval(self):
        old=self.seed();state,args=self.captured(['translation'])
        target=args[3][0]
        self.assertEqual(target['before'],{'translation':'KO'})
        self.assertTrue(state['review_required'])
        self.run_result(args,dict(id=old['id'],translation='new translation',reading='unrequested reading',warnings=[]))
        manager=self.r.TRANSLATOR;proposals=manager.proposals('a')
        self.assertEqual(proposals[0]['after'],{'translation':'new translation','reading':'','note':''})
        self.assertEqual(self.cards()[0]['note'],'keep')
        manager.review(dict(book='a',ids=[proposals[0]['id']],action='approve'))
        saved=self.cards()[0]
        self.assertEqual(saved['translation'],'new translation')
        self.assertEqual((saved['reading'],saved['note']),('',''))
        for key in ('original','bbox','extra'):self.assertEqual(saved[key],old[key])
        with self.r.closing(self.r.db()) as conn,conn:
            self.r.apply_edit_history(conn,'a')
        self.assertEqual(self.cards()[0]['note'],old['note'])
        self.assertEqual(self.cards()[0]['reading'],old['reading'])
        with patch.object(worker,'translate',return_value=[{'translation':'new'}]),patch.object(worker,'reading_with_issues',side_effect=AssertionError('unselected reading ran')):
            self.assertEqual(worker.process_target(None,{},target)['translation'],'new')

    def test_overwrite_protects_newer_note_and_keeps_fresh_japanese_reading(self):
        self.seed();self.update(original='日本語')
        manager=self.r.TRANSLATOR
        _,args=self.captured(['translation','reading'])
        self.run_result(args,dict(id='unchanged-id',translation='next',reading='새 음역',warnings=[]))
        proposal,=manager.proposals('a')
        self.assertEqual(proposal['after'],dict(translation='next',reading='새 음역',note=''))
        self.update(note='edited while waiting')
        result=manager.review(dict(book='a',ids=[proposal['id']],action='approve'))
        self.assertEqual(result['conflicts'],[proposal['id']])
        self.assertEqual(self.cards()[0]['note'],'edited while waiting')

    def test_reading_only_bypasses_keys_models_and_corrections(self):
        old=self.seed();self.update(reading='');manager=self.r.TRANSLATOR
        for engine in ('local','xai','codex','grok'):
            manager.state['running']=False
            with patch.object(manager,'settings',side_effect=AssertionError('model settings read')),patch.object(manager,'resolve_config',side_effect=AssertionError('model resolved')),patch.object(manager.reader,'api_translation_settings',side_effect=AssertionError('API key read')),patch.object(manager.reader,'correction_root',side_effect=AssertionError('common MD read')),patch.object(manager.reader,'book_correction',side_effect=AssertionError('work MD read')),patch('translation_jobs.threading.Thread') as thread:
                state=manager.start(dict(book='a',mode='book',page=0,engine=engine,fields=['reading']))
            args=thread.call_args.kwargs['args'];self.assertEqual(args[3][0]['before'],{'reading':''});self.assertFalse(state['review_required'])
            self.assertNotIn('api_key',args[2]);self.assertNotIn('model',args[2]);self.assertNotIn('common_corrections',args[2])
        self.run_result(args,dict(id=old['id'],reading='new reading',translation='must ignore',warnings=[]))
        saved=self.cards()[0];self.assertEqual(saved['reading'],'new reading');self.assertEqual(saved['translation'],'KO');self.assertEqual(saved['note'],old['note'])
        self.assertFalse(manager.proposals('a'))

    def test_reading_rewrite_comparison_close_preserves_existing(self):
        self.seed();self.update(translation='');manager=self.r.TRANSLATOR
        state,args=self.captured(['reading']);self.assertTrue(state['review_required'])
        self.run_result(args,dict(id=self.cards()[0]['id'],reading='replacement',warnings=[]))
        self.assertEqual(manager.proposals('a')[0]['before'],{'reading':'reading'})
        manager.finalize('a',args[1]);self.assertEqual(self.cards()[0]['reading'],'reading');self.assertEqual(self.cards()[0]['translation'],'')
        self.assertFalse(manager.proposals('a'))

    def test_missing_fields_non_japanese_and_invalid_selection(self):
        self.seed();manager=self.r.TRANSLATOR
        state,args=self.captured(None);self.assertEqual(set(args[3][0]['before']),{'reading','translation'})
        self.switch('en','ko',copy_original=True);state,args=self.captured(['reading','translation']);self.assertEqual(set(args[3][0]['before']),{'translation'})
        for fields in ([],['note'],'reading',['reading'],[None]):
            manager.state['running']=False
            with self.assertRaises(ValueError),patch('translation_jobs.threading.Thread') as thread:
                manager.start(dict(book='a',mode='book',page=0,fields=fields))
            thread.assert_not_called()

    def test_english_ocr_switches_before_selection_and_translation_and_preserves_japanese(self):
        original = self.seed()
        with self.r.closing(self.r.db()) as conn:
            revision = self.r.book_languages(conn,'a')['language_revision']
        args = dict(book='a',page=0,ocr_model='en',mode='empty',existing='keep',language_revision=revision)
        with patch('ocr_jobs.threading.Thread') as thread:
            state = self.r.OCR.start(args)
            request = thread.call_args.kwargs['args'][1]
        self.assertEqual((state['source_language'],state['target_language']),('en','ko'))
        self.assertGreater(state['language_revision'],revision)
        self.assertEqual(request['pages'][0]['original'],'')
        self.assertEqual(request['pages'][0]['card'],original['id'])
        event = dict(type='page',page=0,card=original['id'],cards=[dict(text='English line')])
        self.r.OCR.commit('a',request,event)
        self.r.OCR.state['running']=False
        saved=json.loads(self.sidecar.read_bytes())
        self.assertEqual((saved['source_language'],saved['target_language']),('en','ko'))
        card=saved['pages'][0]['cards'][0]
        self.assertEqual((card['id'],card['original'],card['translation']),(original['id'],'English line',''))
        self.assertEqual(card['language_data']['ja']['translations']['ko']['note'],'keep')
        with patch.object(self.r.TRANSLATOR,'local_config',return_value={'name':'fake'}), \
             patch.object(self.r.TRANSLATOR,'resolve_config',side_effect=lambda c:c), \
             patch.object(self.r,'book_correction',return_value=None) as correction, \
             patch('translation_jobs.threading.Thread') as worker:
            translated=self.r.TRANSLATOR.start(dict(book='a',page=0,mode='book',
                fields=['reading','translation'],language_revision=state['language_revision']))
        config,targets=worker.call_args.kwargs['args'][2:]
        self.assertEqual((config['source_language'],config['target_language']),('en','ko'))
        correction.assert_called_once_with('a','en','ko')
        self.assertEqual(translated['fields'],['translation'])
        self.assertEqual(targets[0]['original'],'English line')
        self.r.TRANSLATOR.state['running']=False
        self.switch('ja','ko')
        restored=self.cards()[0]
        for key in ('id','original','reading','translation','note','extra'):
            self.assertEqual(restored[key],original[key])

    def test_english_ocr_rejects_stale_or_invalid_scope_without_switching(self):
        self.seed()
        raw=self.sidecar.read_bytes()
        with self.r.closing(self.r.db()) as conn:
            before=self.r.book_languages(conn,'a')
        for extra in (dict(mode='page',language_revision=-1),dict(mode='cards',cards=['missing']),
                      dict(mode='range',first_page=1,last_page=3)):
            with self.assertRaises(ValueError),patch('ocr_jobs.threading.Thread') as worker:
                self.r.OCR.start(dict(book='a',page=0,ocr_model='en',**extra))
            worker.assert_not_called()
            with self.r.closing(self.r.db()) as conn:
                self.assertEqual(self.r.book_languages(conn,'a'),before)
            self.assertEqual(self.sidecar.read_bytes(),raw)

    def test_english_ocr_batch_uses_each_new_revision_without_reselecting_en_ko(self):
        self.seed()
        self.switch('en','ja')
        with patch('ocr_jobs.threading.Thread') as worker:
            state=self.r.OCR.start(dict(book='a',page=0,mode='page',ocr_model='en'))
            self.r.OCR.state['running']=False
            again=self.r.OCR.start(dict(book='a',page=0,mode='page',ocr_model='en'))
        self.r.OCR.state['running']=False
        self.assertEqual((state['source_language'],state['target_language']),('en','ko'))
        self.assertEqual(again['language_revision'],state['language_revision'])
        with patch.object(self.r.OCR,'start',side_effect=[dict(running=False,language_revision=i) for i in (4,8)]), \
             patch.object(self.r.TRANSLATOR,'start',return_value=dict(running=False)) as translate:
            self.r.BATCH.run(['ocr','translation'],[('a','A'),('b','B')],ocr_model='en')
        self.assertEqual([call.args[0]['language_revision'] for call in translate.call_args_list],[4,8])

    def test_reading_worker_never_starts_llm_or_network(self):
        target=dict(id='a',page=0,original='source',before={'reading':''})
        request=dict(config=dict(source_language='ja',target_language='ko'),targets=[target])
        with patch.object(worker.sys,'stdin',io.StringIO(json.dumps(request))),patch.object(worker,'reading_with_issues',return_value=('reading',[])),patch.object(worker,'emit') as emit,patch.object(worker.subprocess,'Popen',side_effect=AssertionError('LLM launched')),patch.object(worker,'post',side_effect=AssertionError('model request')):
            worker.main()
        result=[call.args[0] for call in emit.call_args_list if call.args[0]['type']=='result'][0]
        self.assertEqual(result['cards'][0]['reading'],'reading');self.assertNotIn('translation',result['cards'][0])

    def test_batch_forwards_choices_only_to_translation(self):
        calls=[]
        def fake(mode):return types.SimpleNamespace(start=lambda args:(calls.append((mode,args)) or dict(running=False,errors=[])),status=lambda:dict(running=False))
        manager=BatchJobs(fake('ocr'),fake('translation'))
        with patch('batch_jobs.threading.Thread') as thread:
            choices=['reading'];state=manager.start(['ocr','translation'],[('a','A')],fields=choices);choices.append('translation')
        self.assertEqual(state['fields'],['reading'])
        manager.run(*thread.call_args.kwargs['args'])
        self.assertEqual([mode for mode,args in calls],['ocr','translation']);self.assertNotIn('fields',calls[0][1]);self.assertEqual(calls[1][1]['fields'],['reading'])
        manager.state['running']=False
        with self.assertRaises(ValueError):manager.start('translation',[('a','A')],fields=[])

    def test_english_ocr_batch_excludes_reading_even_for_japanese_books(self):
        manager=self.r.BATCH
        for fields in (None,['reading','translation']):
            with patch('batch_jobs.threading.Thread') as thread:
                state=manager.start(['ocr','translation'],[('a','A')],fields=fields,ocr_model='en')
            self.assertEqual(state['fields'],['translation'])
            done=dict(running=False,errors=[])
            with patch.object(self.r.OCR,'start',return_value=done),patch.object(self.r.TRANSLATOR,'start',return_value=done) as translate:
                manager.run(*thread.call_args.kwargs['args'])
            self.assertEqual(translate.call_args.args[0]['fields'],['translation'])
        with patch('batch_jobs.threading.Thread') as thread,self.assertRaisesRegex(ValueError,'영어 OCR'):
            manager.start(['ocr','translation'],[('a','A')],fields=['reading'],ocr_model='en')
        thread.assert_not_called()

    def test_book_options_reach_each_translation_worker(self):
        self.add_book('b',self.source.parent/'02')
        send=lambda body,kind:json.loads(body)
        books=['b','a','b']
        options=handle_batch_start(self.r,types.SimpleNamespace(path='/batch-options',send=send),dict(books=books))
        self.assertEqual([b['book'] for b in options],['b','a'])
        self.assertTrue(all(b['source_language']=='ja' and b['target_language']=='ko' for b in options))
        start=types.SimpleNamespace(path='/batch-start',send=send)
        for engine,model in [('local',{'local_model':'chosen.gguf'}),('xai',{'api_model':'chosen-api','api_reread':False}),
                             ('openai',{'api_model':'gpt-5.3-codex','api_reread':True}),
                             ('codex',{}),('grok',{'grok_executable':'chosen.exe'})]:
            args=dict(books=books,modes=['ocr','translation'],ocr_existing='keep',ocr_model='en',engine=engine,
                      overwrite=False,fields=['translation'],**model)
            with self.subTest(engine=engine),patch('batch_jobs.threading.Thread') as thread:
                handle_batch_start(self.r,start,args)
            with patch.object(self.r.OCR,'start',return_value=dict(running=False)) as ocr, \
                 patch.object(self.r.TRANSLATOR,'start',return_value=dict(running=False)) as translate:
                self.r.BATCH.run(*thread.call_args.kwargs['args'])
            self.assertEqual([call.args[0]['book'] for call in translate.call_args_list],['b','a'])
            for call in translate.call_args_list:
                self.assertEqual(call.args[0],dict(book=call.args[0]['book'],mode='book',page=0,fields=['translation'],
                                                  engine=engine,overwrite=False,auto_detect=False,**model))
            self.assertTrue(all('engine' not in call.args[0] and call.args[0]['existing']=='keep' for call in ocr.call_args_list))
            self.assertEqual([call.args[0]['ocr_model'] for call in ocr.call_args_list],['en','en'])

    def test_batch_skips_failed_extraction_and_unsupported_reading(self):
        manager=self.r.BATCH
        done=dict(running=False,errors=[])
        with patch.object(self.r.OCR,'start',side_effect=[dict(running=False,errors=[{'message':'OCR failed'}]),done,done]), \
             patch.object(self.r.TRANSLATOR,'start',side_effect=[UnsupportedReadingLanguage(),done]) as translate:
            manager.run(['ocr','translation'],[('a','A'),('b','B'),('c','C')],fields=['reading'])
        self.assertEqual([call.args[0]['book'] for call in translate.call_args_list],['b','c'])
        self.assertEqual(manager.status()['errors'],['A · OCR failed'])
        self.assertIn('음역 미지원 1권',manager.status()['message'])

    def test_batch_scopes_and_empty_extraction_do_not_expand_translation(self):
        done=dict(running=False,errors=[])
        books=[('a','A'),('b','B'),('c','C'),('d','D')]
        outcomes=[dict(done,result_cards=['new-a']),dict(done,result_cards=[]),
                  dict(done,errors=[dict(message='failed')],result_cards=['partial-c']),dict(done,result_cards=['new-d'])]
        with patch.object(self.r.OCR,'start',side_effect=outcomes) as ocr,patch.object(self.r.TRANSLATOR,'start',return_value=done) as translate:
            self.r.BATCH.run(['ocr','translation'],books,scope={'mode':'cardless'})
            self.assertTrue(all(call.args[0]['mode']=='cardless' for call in ocr.call_args_list))
            self.assertEqual([(call.args[0]['book'],call.args[0]['mode'],call.args[0]['cards']) for call in translate.call_args_list],
                             [('a','cards',['new-a']),('d','cards',['new-d'])])
        route=types.SimpleNamespace(path='/batch-start',send=lambda body,kind:json.loads(body))
        request=dict(books=['a'],modes=['translation'],scope='range',first_page=1,last_page=2)
        with patch('batch_jobs.threading.Thread') as thread:
            with self.assertRaises(ValueError):handle_batch_start(self.r,route,request)
            thread.assert_not_called()
            handle_batch_start(self.r,route,dict(request,last_page=1))
        with patch.object(self.r.TRANSLATOR,'start',return_value=done) as translate:
            self.r.BATCH.run(*thread.call_args.kwargs['args'])
            args=translate.call_args.args[0]
            self.assertEqual((args['mode'],args['first_page'],args['last_page']),('range',1,1))

if __name__=='__main__':unittest.main()
