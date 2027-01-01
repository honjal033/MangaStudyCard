"""Run with OCR/Runtime/Scripts/python.exe -m unittest discover -s Source -p 'test_translation_processing.py'."""
from support import SOURCE, create_test_app
import io
import json
import sqlite3
import tempfile
import types
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import japanese_reading as jr
import translation_worker as worker
from translation_jobs import TranslationJobs
from batch_jobs import BatchJobs


class ProcessingTests(unittest.TestCase):
    def test_english_dialogue_in_japanese_book_has_no_reading_or_warning(self):
        with patch.object(jr,'_get_tagger',side_effect=AssertionError('not Japanese')):
            for text in ("WE'RE BACK!",'ＨＥＬＬＯ…','Café 2.0'):
                self.assertEqual(jr.reading_with_issues(text),('',[]))
                result=worker.process_target(None,{},dict(id='a',original=text,before={'reading':''}))
                self.assertEqual(result,dict(id='a',warnings=[]))
        self.assertFalse(jr.latin_dialogue('ABCです'))

    def test_verified_readings_and_particles(self):
        value,issues=jr.reading_with_issues('死ま田は光土銃を持つ。',series='대 다크')
        self.assertFalse(issues)
        self.assertIn('시마다 와',value)
        self.assertIn('코오도주우 오',value)
        self.assertEqual(jr.reading('32骨',series='대다크'),'산주우니 호온')
        self.assertEqual(jr.reading('林田球'),'하야시다 큐우')

    def test_work_readings_do_not_leak_or_override_verbs(self):
        self.assertEqual(jr.reading('黒井津燈香',series='괴인개발부 쿠로이츠'),'쿠로이츠 토오카')
        self.assertEqual(jr.reading('佐田巻始',series='괴인개발부 쿠로이츠'),'사다마키 하지메')
        self.assertNotEqual(jr.reading('死ま田',series='다른 작품'),'시마다')
        self.assertEqual(jr.reading('始まる',series='괴인개발부 쿠로이츠'),jr.reading('始まる'))
        self.assertEqual(jr.reading('光土銃',series='대다크'),jr.reading('光土銃',series='대 다크'))

    def test_worker_passes_work_to_reading_dictionary(self):
        target=self.target();target['before']={'reading':''}
        with patch.object(worker,'reading_with_issues',return_value=('음역',[])) as call:
            worker.process_target(None,{'reading_series':'대 다크'},target)
        call.assert_called_once_with(target['original'],series='대 다크')

    def test_abandoned_comparisons_recover_and_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            def db():return sqlite3.connect(root/'test.sqlite')
            cards=[dict(id=x,original='original',translation='old',reading='old reading',note='user note')
                   for x in ('unselected','keep','chosen','changed','empty','edited','cleared')]
            cards[3]['original']='edited source'
            cards[4].update(translation='',reading='user reading')
            cards[5]['translation']='manual translation'
            cards[6]['translation']=''
            exports=[]
            with closing(db()) as conn,conn:
                conn.executescript('create table cards(book,page,body);create table translation_proposals(id primary key,job,book,page,card,original,before_json,after_json,status,engine);')
                conn.execute('insert into cards values(?,?,?)',('book',0,json.dumps(cards)))
                for cid in [c['id'] for c in cards]+['deleted']:
                    before=dict(translation='' if cid in ('empty','edited') else 'old',reading='old reading',note='user note')
                    after=dict(translation='new',reading='new reading',note='generated note')
                    conn.execute('insert into translation_proposals values(?,?,?,?,?,?,?,?,?,?)',(cid,'job','book',0,cid,'original',json.dumps(before),json.dumps(after),'pending','test'))
                # Another job must not be finalized when one comparison closes.
                conn.execute('insert into translation_proposals values(?,?,?,?,?,?,?,?,?,?)',('other-job','other-job','book',0,'unselected','original','{}','{}','pending','test'))
            edits=[]
            manager=TranslationJobs(types.SimpleNamespace(ROOT=root,APP=root,CONFIG=root,db=db,closing=closing,export_book=exports.append,
                                                         remember_edit=lambda *args:edits.append(args[1:])))
            manager.review(dict(book='book',ids=['keep'],action='discard'))
            self.assertEqual(manager.review(dict(book='book',ids=['chosen'],action='approve'))['applied'],1)
            self.assertEqual(len(edits),1)
            result=manager.finalize('book','job')
            self.assertEqual(result,dict(applied=1,skipped=5))
            with closing(db()) as conn:
                saved={c['id']:c for c in json.loads(conn.execute('select body from cards').fetchone()[0])}
                self.assertEqual(conn.execute('select id from translation_proposals').fetchall(),[('other-job',)])
            self.assertEqual(saved['unselected'],cards[0])
            self.assertEqual(saved['keep'],cards[1])
            self.assertEqual(saved['chosen']['translation'],'new')
            self.assertEqual(saved['empty']['translation'],'new')
            self.assertEqual(saved['empty']['reading'],'user reading')
            for cid in ('changed','edited','cleared'):
                self.assertEqual(saved[cid],next(c for c in cards if c['id']==cid))
            self.assertEqual(manager.finalize(),dict(applied=0,skipped=1))
            self.assertEqual(manager.finalize(),dict(applied=0,skipped=0))
            self.assertEqual(exports,['book','book'])

    def test_context_expands_for_long_corrections_and_reserves_output(self):
        config=dict(context_size=8192,max_tokens=2048,common_corrections='공통 교정',corrections='작품 교정')
        with patch.object(worker.urllib.request,'urlopen',side_effect=lambda *a,**k:io.StringIO(json.dumps({'tokens':[1]*8669}))) as call:
            size=worker.required_context('http://localhost',config,[self.target()])
        self.assertEqual(size,12288)
        payload=json.loads(call.call_args.args[0].data)['content']
        self.assertIn('공통 교정',payload)
        self.assertIn('작품 교정',payload)
        self.assertIn(self.target()['original'],payload)
        config['context_size']=16384
        with patch.object(worker.urllib.request,'urlopen',side_effect=lambda *a,**k:io.StringIO(json.dumps({'tokens':[1]*100}))):
            self.assertEqual(worker.required_context('http://localhost',config,[self.target()]),16384)

    def test_batch_releases_finished_volumes_during_last_stage(self):
        from app.guards import require_editable_book
        for modes in (['translation'], ['ocr'], ['ocr','translation']):
            seen=[]
            def start(args):
                seen.append(manager.status()['book_ids'])
                if args['book']=='7' and len(seen)==2*len(modes):
                    require_editable_book(app,'4')
                return {'running':False}
            engine=types.SimpleNamespace(start=start,status=lambda:{'running':False})
            manager=BatchJobs(engine,engine)
            app=types.SimpleNamespace(BATCH=manager,OCR=engine,TRANSLATOR=engine)
            manager.state.update(running=True,books=2,book_ids=['4','7'],total=2*len(modes))
            manager.run(modes,[('4','4'),('7','7')])
            self.assertEqual(manager.status()['errors'],[])
            self.assertEqual(seen,[['4','7']]*(2*len(modes)-1)+[['7']])
            self.assertEqual(manager.status()['book_ids'],[])

    def test_library_batch_retranslates_and_preserves_stage_order(self):
        calls=[]
        def engine(mode):
            return types.SimpleNamespace(start=lambda args:(calls.append((mode,args)) or {'running':False,'review_required':mode=='translation','id':'job-'+args['book']}),status=lambda:{'running':False})
        manager=BatchJobs(engine('ocr'),engine('translation'))
        manager.state.update(completed=0,errors=[])
        manager.run(['ocr','translation'],[('a','A'),('b','B')])
        self.assertEqual([(mode,args['book']) for mode,args in calls],[('ocr','a'),('ocr','b'),('translation','a'),('translation','b')])
        self.assertEqual(manager.state['review_jobs'],[dict(book='a',job='job-a'),dict(book='b',job='job-b')])
        self.assertTrue(all(args['auto_detect'] for mode,args in calls if mode=='translation'))
        self.assertTrue(all(not args['overwrite'] for mode,args in calls if mode=='ocr'))
        self.assertTrue(all(args['existing']=='keep' for mode,args in calls if mode=='ocr'))
        calls.clear();manager.run(['ocr'],[('a','A')],ocr_existing='replace')
        self.assertEqual(calls[0][1]['existing'],'replace')

    def test_common_and_work_corrections_sent_to_model(self):
        config=dict(temperature=.2,max_tokens=2048,common_corrections='공통 지침 전체',corrections='작품별 이름 지침')
        response=dict(choices=[dict(finish_reason='stop',message=dict(content=json.dumps(dict(cards=[dict(id='one',translation='번역')]))))])
        with patch.object(worker,'post',return_value=response) as post:
            worker.translate('test',config,[self.target()])
        prompt=post.call_args.args[1]['messages'][0]['content']
        self.assertIn(config['common_corrections'],prompt)
        self.assertIn(config['corrections'],prompt)
        self.assertLess(prompt.index('[공통 교정]'),prompt.index('[작품별 교정]'))

    def target(self):
        return dict(id='one', page=0, original='今日は学校へ行こう。', before={'reading':'','translation':''}, note='사용자 주석')

    def test_punctuation_and_pronunciation(self):
        self.assertEqual(jr.kana_to_hangul('デュース'), '듀우스')
        self.assertEqual(jr.kana_to_hangul('ガッコー'), '각코오')
        for text in ['あー…', 'ア・ケ・ル', 'ー', 'こんにちは！']:
            self.assertFalse(jr.reading_with_issues(text)[1])

    def test_unknown_is_explicit(self):
        token=types.SimpleNamespace(surface='𠮷', feature=types.SimpleNamespace(pron=None))
        with patch.object(jr,'_get_tagger',return_value=lambda text: [token]):
            result,issues=jr.reading_with_issues('𠮷')
        self.assertIn('읽기 미확인',result)
        self.assertEqual(issues,['𠮷'])

    def test_reading_exception_preserves_translation(self):
        with patch.object(worker,'translate',return_value=[dict(id='one',translation='오늘 학교에 가자.')]), patch.object(worker,'reading_with_issues',side_effect=ValueError('dictionary failed')):
            result=worker.process_target(None,{},self.target())
        self.assertEqual(result['translation'],'오늘 학교에 가자.')
        self.assertNotIn('reading',result)
        self.assertTrue(result['warnings'])

    def test_retry_then_success(self):
        with patch.object(worker,'translate',side_effect=[ValueError('bad JSON'),[dict(id='one',translation='번역')]]) as call:
            result=worker.process_target(None,{},self.target())
        self.assertEqual(call.call_count,2)
        self.assertEqual(result['translation'],'번역')

    def test_translation_failure_preserves_reading(self):
        with patch.object(worker,'translate',side_effect=ValueError('empty')) as call:
            result=worker.process_target(None,{},self.target())
        self.assertEqual(call.call_count,2)
        self.assertTrue(result['reading'])
        self.assertNotIn('translation',result)

    def test_reading_only_does_not_translate(self):
        target=self.target();target['before']={'reading':''}
        with patch.object(worker,'translate') as call:
            result=worker.process_target(None,{},target)
        call.assert_not_called()
        self.assertTrue(result['reading'])

    def test_local_batches_keep_pages_and_map_out_of_order_results_by_id(self):
        targets = [dict(self.target(), id=str(index), page=index // 5, before={'translation': ''})
                   for index in range(7)]
        config = {'batch_size': 4}
        def translate(base, config, batch):
            return [dict(id=t['id'], translation=f"번역 {t['id']}") for t in reversed(batch)]
        with patch.object(worker, 'translate', side_effect=translate) as call, patch.object(worker, 'emit') as emit:
            worker.run_targets(None, config, targets)
        self.assertEqual([[t['id'] for t in request.args[2]] for request in call.call_args_list],
                         [['0', '1', '2', '3'], ['4'], ['5', '6']])
        events = [event.args[0] for event in emit.call_args_list if event.args[0]['type'] == 'result']
        self.assertEqual([event['cards'][0]['translation'] for event in events],
                         [f'번역 {index}' for index in range(7)])

    def test_bad_local_batch_falls_back_to_card_requests(self):
        targets = [dict(self.target(), id=key, before={'translation': ''}) for key in ('a', 'b')]
        with patch.object(worker, 'translate', side_effect=[
                ValueError('bad batch'), [{'id': 'a', 'translation': '가'}],
                [{'id': 'b', 'translation': '나'}]]) as call, patch.object(worker, 'emit') as emit, patch.object(worker.sys, 'stderr', io.StringIO()):
            worker.run_targets(None, {'batch_size': 4}, targets)
        self.assertEqual([len(request.args[2]) for request in call.call_args_list], [2, 1, 1])
        self.assertEqual([event.args[0]['cards'][0]['translation'] for event in emit.call_args_list
                          if event.args[0]['type'] == 'result'], ['가', '나'])

    def test_partial_result_review_preserves_note_and_original(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            def db(): return sqlite3.connect(root/'test.sqlite')
            target=self.target()
            original=dict(id='one', original=target['original'], reading='',translation='',note=target['note'],bbox=[1,2,3,4])
            with closing(db()) as conn,conn:
                conn.executescript('create table books(id primary key);create table cards(book,page,body);create table translation_proposals(id primary key,job,book,page,card,original,before_json,after_json,status,engine);')
                conn.execute('insert into books values(?)',('book',))
                conn.execute('insert into cards values(?,?,?)',('book',0,json.dumps([original])))
            manager=TranslationJobs(types.SimpleNamespace(ROOT=root,APP=root,CONFIG=root,DATA=root,db=db,closing=closing,export_book=lambda _:None))
            manager.state=dict(running=True,completed=0,errors=[])
            event=dict(type='result',cards=[dict(id='one',translation='오늘 학교에 가자.',warnings=['음역 실패: dictionary failed'])])
            process=types.SimpleNamespace(stdin=io.StringIO(),stdout=io.StringIO(json.dumps(event)+'\n'),wait=lambda:0,poll=lambda:0)
            with patch('features.ai_tasks.worker.subprocess.Popen',return_value=process):
                manager.run('book','job',{'name':'test'},[target])
            proposals=manager.proposals('book')
            self.assertEqual(len(proposals),1)
            self.assertNotIn('reading',proposals[0]['after'])
            self.assertTrue(proposals[0]['after']['note'].startswith('사용자 주석\n'))
            with closing(db()) as conn:
                self.assertEqual(json.loads(conn.execute('select body from cards').fetchone()[0])[0],original)
            self.assertEqual(manager.review(dict(book='book',ids=[proposals[0]['id']],action='approve'))['applied'],1)
            with closing(db()) as conn:
                card=json.loads(conn.execute('select body from cards').fetchone()[0])[0]
            self.assertEqual(card['original'],original['original'])
            self.assertEqual(card['bbox'],original['bbox'])
            self.assertEqual(card['translation'],'오늘 학교에 가자.')
            self.assertIn('사용자 주석',card['note'])
            # A normal translation applies automatically; a retranslation stays pending.
            with closing(db()) as conn,conn:
                conn.execute('update cards set body=?',(json.dumps([original]),))
            target['auto_apply']=True
            process=types.SimpleNamespace(stdin=io.StringIO(),stdout=io.StringIO(json.dumps(event)+'\n'),wait=lambda:0,poll=lambda:0)
            with patch('features.ai_tasks.worker.subprocess.Popen',return_value=process):
                manager.run('book','auto',{'name':'test'},[target])
            with closing(db()) as conn:
                card=json.loads(conn.execute('select body from cards').fetchone()[0])[0]
            self.assertEqual(card['translation'],'오늘 학교에 가자.')
            self.assertEqual(manager.proposals('book'),[])

    def test_selected_cards_and_retranslation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);correction=root/'correction.md';correction.write_text('',encoding='utf-8')
            common=root/'exports'/'corrections'/'ja-ko'/'common.md';common.parent.mkdir(parents=True);common.write_text('common v1',encoding='utf-8-sig')
            def db():return sqlite3.connect(root/'test.sqlite')
            with closing(db()) as conn,conn:
                conn.executescript('create table books(id primary key,refs);create table cards(book,page,body);create table book_names(book,series,volume);')
                conn.execute('insert into books values(?,?)',('book',json.dumps(['a','b','c'])))
                conn.execute('insert into book_names values(?,?,?)',('book','대 다크','032'))
                conn.execute('insert into cards values(?,?,?)',('book',0,json.dumps([
                    dict(id='a',original='今日は',reading='',translation=''),
                    dict(id='b',original='明日は',reading='아시타 와',translation='내일은'),
                    dict(id='c',original='昨日は',reading='',translation='')])) )
            manager=TranslationJobs(types.SimpleNamespace(ROOT=root,APP=root,CONFIG=root,EXPORT=root/'exports',correction_root=lambda:common.parent,db=db,closing=closing,book_correction=lambda _:correction))
            with patch.object(manager,'settings',return_value={}),patch.object(manager,'resolve_config',side_effect=lambda c:c),patch('translation_jobs.threading.Thread') as thread:
                result=manager.start(dict(mode='cards',book='book',page=0,cards=['a','b'],overwrite=False))
                targets=thread.call_args.kwargs['args'][3]
                self.assertEqual([t['id'] for t in targets],['a'])
                self.assertTrue(targets[0]['auto_apply'])
                self.assertEqual(thread.call_args.kwargs['args'][2]['common_corrections'],'common v1')
                self.assertEqual(thread.call_args.kwargs['args'][2]['reading_series'],'대 다크')
                common.write_text('common v2',encoding='utf-8-sig')
                manager.state['running']=False
                result=manager.start(dict(mode='cards',book='book',page=0,cards=['a','b'],overwrite=True))
                targets=thread.call_args.kwargs['args'][3]
                self.assertEqual([t['id'] for t in targets],['a','b'])
                self.assertEqual([t['auto_apply'] for t in targets],[True,False])
                manager.state['running']=False
                result=manager.start(dict(mode='cards',book='book',page=0,cards=['a','b'],auto_detect=True))
                targets=thread.call_args.kwargs['args'][3]
                self.assertEqual([t['id'] for t in targets],['a','b'])
                self.assertEqual([t['auto_apply'] for t in targets],[True,False])
                self.assertTrue(result['review_required'])
                self.assertEqual(thread.call_args.kwargs['args'][2]['common_corrections'],'common v2')

                # Two-page selections keep card IDs on both pages, but no unrelated cards.
                with closing(db()) as conn,conn:
                    conn.execute('insert into cards values(?,?,?)',('book',1,json.dumps([
                        dict(id='d',original='test source',reading='',translation=''),
                        dict(id='e',original='not selected',reading='',translation='')])))
                    conn.execute('insert into cards values(?,?,?)',('book',2,json.dumps([
                        dict(id='f',original='outside the spread',reading='',translation='')])))
                manager.state['running']=False
                manager.start(dict(mode='cards',book='book',page=0,cards=['a','d'],overwrite=False))
                targets=thread.call_args.kwargs['args'][3]
                self.assertEqual([(t['id'],t['page']) for t in targets],[('a',0),('d',1)])
                manager.state['running']=False
                manager.start(dict(mode='page',book='book',page=0,overwrite=False))
                self.assertEqual({t['page'] for t in thread.call_args.kwargs['args'][3]},{0})
                manager.state['running']=False
                state=manager.start(dict(mode='page',book='book',page=0,include_next_page=True,overwrite=False))
                self.assertEqual(state['total'],4)
                self.assertEqual([(t['id'],t['page']) for t in thread.call_args.kwargs['args'][3]],
                                 [('a',0),('c',0),('d',1),('e',1)])
                for first,last,expected in [(2,3,{'d','e','f'}),(3,3,{'f'})]:
                    manager.state['running']=False
                    manager.start(dict(mode='range',book='book',page=0,first_page=first,last_page=last,include_next_page=True))
                    self.assertEqual({t['id'] for t in thread.call_args.kwargs['args'][3]},expected)
                manager.state['running']=False
                with self.assertRaises(ValueError):manager.start(dict(mode='range',book='book',page=0,first_page=3,last_page=4))



if __name__ == '__main__':
    unittest.main()
