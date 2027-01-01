"""Read one synthetic crop through the actual workers with an offline HTTP boundary."""
from support import SOURCE
import io
import json
import types
import unittest
from pathlib import Path
from unittest.mock import patch
import test_card_languages as language
from features.translation import direct_card
from features.translation.providers import local, openai_api, xai
from features.translation.providers.remote import RemoteError
from test_api_batches import reply
from test_api_reread import page_bytes, read_url
from test_openai_api import completed


class DirectCardTests(unittest.TestCase):
    add_book = language.LanguageTests.add_book
    payload = language.LanguageTests.payload
    cards = language.LanguageTests.cards
    write = language.LanguageTests.write
    seed = language.LanguageTests.seed
    update = language.LanguageTests.update
    switch = language.LanguageTests.switch
    endpoint = language.LanguageTests.endpoint

    def setUp(self):
        language.LanguageTests.setUp(self)
        self.r.CONFIG = self.base / 'config'
        (self.source / '1.png').write_bytes(page_bytes())
        self.work = self.base / 'work.md'
        self.work.write_text('CURRENT_WORK_RULES', encoding='utf-8')
        for provider in ('xai','openai'):
            self.r.api_translation_settings(provider).configure(dict(api_key='sk-fixture',model=provider+'-fixture'))
        self.rect = dict(bbox=[10,20,30,40],iw=100,ih=100)
        self.row = dict(id='1',original='Hello',translation='안녕',uncertain=False,note='')

    def request(self, **changes):
        setting = direct_card.defaults(self.r)
        with self.r.closing(self.r.db()) as conn:
            revision = self.r.book_languages(conn,'a')['language_revision']
        return dict(dict(book='a',mode='api_region',page=0,ref='1.png',engine=setting['provider'],
                         api_model=setting['model'],language_revision=revision),**changes)

    def run_job(self, *, existing=False, result=None, before_reply=None, **region):
        manager = self.r.TRANSLATOR
        if existing:
            region['card'] = 'unchanged-id'
        request = self.request(**(region or self.rect))
        engine = request['engine']
        provider, wrap = (openai_api,completed) if engine=='openai' else (xai,reply)
        with patch('translation_jobs.threading.Thread') as launch, \
                patch.object(self.r,'correction_root',side_effect=AssertionError('common correction read')), \
                patch.object(self.r,'book_correction',return_value=self.work) as book_rules:
            state = manager.start(request)
        self.assertTrue(state['running'])
        args = launch.call_args.kwargs['args']
        book_rules.assert_called_once_with('a',args[2]['source_language'],args[2]['target_language'])
        proc = types.SimpleNamespace(wait=lambda:0,poll=lambda:0,terminate=lambda:None)
        data = io.StringIO()
        proc.stdin = types.SimpleNamespace(write=data.write,close=lambda:None)

        def stdout():
            self.sent = json.loads(data.getvalue())
            response = result if isinstance(result,Exception) else wrap([self.row if result is None else result])
            with patch.object(provider,'request_json',side_effect=[response]) as send, \
                    patch.object(local,'emit') as emit, \
                    patch('features.translation.reading.reading_with_issues',return_value=('독음',[])) as reading:
                provider.run_targets(self.sent['config'],self.sent['targets'])
            self.calls = list(send.call_args_list)
            self.readings = [c.args[0] for c in reading.call_args_list]
            if before_reply:
                before_reply()
            for event in emit.call_args_list:
                yield json.dumps(event.args[0])+'\n'

        proc.stdout = stdout()
        with patch('features.ai_tasks.worker.subprocess.Popen',return_value=proc) as runner, \
                patch('urllib.request.build_opener',side_effect=AssertionError('real API')):
            manager.run(*args)
        self.assertNotIn('sk-fixture',str(runner.call_args))
        return manager.status()

    def check_request(self, engine):
        self.assertEqual(len(self.calls),1)
        wire = self.calls[0].args[2]
        self.assertEqual(wire['model'],engine+'-fixture')
        self.assertNotIn('common_corrections',self.sent['config'])
        target, = self.sent['targets']
        self.assertEqual(target['original'],'')
        self.assertNotIn('note',target)
        self.assertFalse(any(target['before'].values()))
        body = json.dumps(wire,ensure_ascii=False)
        self.assertIn('CURRENT_WORK_RULES',body)
        for secret in ('공통 교정','unchanged-id','SECRET_NOTE','SECRET_SOURCE','SECRET_TRANSLATION',
                       'sk-fixture','1.png','PRIVATE_METADATA','multiple independent cards'):
            self.assertNotIn(secret,body)
        parts = wire['input'][0]['content'] if engine=='openai' else wire['messages'][1]['content']
        self.assertEqual(len(parts),2)
        self.assertEqual(json.loads(parts[0]['text']),dict(cards=[dict(id='1',original='')]))
        image = parts[1]['image_url']
        with read_url(image if engine=='openai' else image['url']) as crop:
            self.assertEqual(crop.size,(60,80))
            self.assertEqual(crop.getcolors(),[(60*80,(0,0,255))])
            self.assertNotIn('comment',crop.info)

    def test_configured_ai_font_limits(self):
        self.seed()
        with self.r.closing(self.r.db()) as conn,conn:
            conn.execute("insert or replace into ui_settings values('ai_subtitle_sizes',?)",(json.dumps(dict(base=29,minimum=13,font='Batang')),))
        self.run_job()
        self.assertEqual(self.cards()[-1]['translation_font_size'],29)
        self.assertEqual(self.cards()[-1]['translation_font'],'Batang')
        self.run_job(result=dict(self.row,translation='긴 번역입니다 '*60),bbox=[10,20,12,15],iw=100,ih=100)
        self.assertEqual(self.cards()[-1]['translation_font_size'],13)

    def test_ai_translation_fits_new_and_approved_cards(self):
        self.seed()
        long_result=dict(self.row,translation='아주 긴 번역문입니다 '*45)
        state=self.run_job(result=long_result)
        self.assertFalse(state['errors'])
        self.assertEqual(self.cards()[-1]['translation_font_size'],17)
        self.run_job(existing=True,result=long_result)
        manager=self.r.TRANSLATOR
        proposal,=manager.proposals('a')
        self.assertNotIn('translation_font_size',self.cards()[0])
        manager.review(dict(action='approve',book='a',ids=[proposal['id']]))
        self.assertEqual(self.cards()[0]['translation_font_size'],17)
        self.run_job(existing=True)
        proposal,=manager.proposals('a')
        manager.review(dict(action='approve',book='a',ids=[proposal['id']]))
        self.assertNotIn('translation_font_size',self.cards()[0])

    def test_new_card_one_request_undo_and_no_data_leak(self):
        self.seed()
        old = self.cards()[0]
        state = self.run_job()
        self.assertEqual(state['errors'],[])
        self.assertFalse(state['review_required'])
        self.check_request('openai')
        self.assertEqual(self.readings,['Hello'])
        previous, new = self.cards()
        for key,value in old.items():
            self.assertEqual(previous[key],value)
        self.assertEqual(new['id'],state['result_card'])
        self.assertEqual((new['original'],new['original_ocr'],new['translation'],new['reading']),('Hello','Hello','안녕',''))
        self.assertEqual(new['bbox'],self.rect['bbox'])
        saved = self.sidecar.read_text('utf-8')
        self.assertIn(new['id'],saved)
        for part in ('data:image','sk-fixture','image_source','direct_image','CURRENT_WORK_RULES'):
            self.assertNotIn(part,saved)
        with self.r.closing(self.r.db()) as conn,conn:
            self.r.apply_edit_history(conn,'a')
        self.assertEqual(self.cards(),[old])

    def test_en_blank_card_from_existing_box_no_reading_or_prior_data(self):
        self.seed()
        self.switch('en','ko',copy_original=False)
        self.update(note='SECRET_NOTE')
        self.assertFalse(self.cards()[0]['original'])
        state = self.run_job(existing=True)
        self.assertEqual(state['errors'],[])
        self.assertFalse(state['review_required'])
        self.assertEqual(self.readings,[])
        self.check_request('openai')
        self.assertIn('English (en)',self.calls[0].args[2]['instructions'])
        new, = self.cards()
        self.assertEqual((new['id'],new['original'],new['translation'],new['note']),('unchanged-id','Hello','안녕','SECRET_NOTE'))
        self.assertEqual(new['extra'],{'keep':True})
        self.switch('ja','ko',copy_original=False)
        previous, = self.cards()
        self.assertEqual((previous['original'],previous['translation'],previous['reading']),('source','KO','reading'))

    def test_fill_unboxed_card_uncertainty_keeps_user_note(self):
        self.seed()
        self.update(original='',translation='',reading='',bbox=None,note='SECRET_NOTE')
        result = dict(self.row,original='He□lo',uncertain=True,note='한 글자를 문맥으로 추정함')
        state = self.run_job(existing=True,result=result,**self.rect)
        self.assertEqual(state['errors'],[])
        self.assertFalse(state['review_required'])
        new, = self.cards()
        self.assertEqual((new['id'],new['bbox'],new['original']),('unchanged-id',self.rect['bbox'],'He□lo'))
        self.assertEqual(new['note'],'SECRET_NOTE\n[이미지 판독 추정] 한 글자를 문맥으로 추정함')
        self.check_request('openai')

    def test_filled_card_grok_comparison_and_approval(self):
        self.seed()
        self.update(original='SECRET_SOURCE',original_ocr='previous raw',translation='SECRET_TRANSLATION',note='SECRET_NOTE')
        before = self.cards()
        direct_card.defaults(self.r,save=dict(provider='xai',make_reading=False))
        state = self.run_job(existing=True)
        self.assertTrue(state['review_required'])
        self.assertEqual(state['errors'],[])
        self.assertEqual(self.readings,[])
        self.check_request('xai')
        manager = self.r.TRANSLATOR
        manager.finalize('a',state['id'])
        self.assertEqual(self.cards(),before)
        self.run_job(existing=True)
        proposal, = manager.proposals('a')
        self.assertEqual(manager.review(dict(action='approve',book='a',ids=[proposal['id']]))['applied'],1)
        new, = self.cards()
        self.assertEqual((new['original'],new['translation'],new['original_ocr']),('Hello','안녕','previous raw'))
        self.assertEqual((new['note'],new['reading']),('',''))
        for key in ('id','extra','bbox'):
            self.assertEqual(new[key],before[0][key])

    def test_overwrite_replaces_old_note_with_only_the_new_finding(self):
        self.seed()
        self.run_job(existing=True,result=dict(self.row,uncertain=True,note='이번 판독 근거'))
        manager=self.r.TRANSLATOR
        proposal,=manager.proposals('a')
        self.assertEqual(proposal['before']['note'],'keep')
        self.assertEqual(proposal['after']['note'],'[이미지 판독 추정] 이번 판독 근거')
        self.assertEqual(proposal['after']['reading'],'')
        manager.review(dict(action='approve',book='a',ids=[proposal['id']]))
        self.assertEqual(self.cards()[0]['note'],'[이미지 판독 추정] 이번 판독 근거')
        self.run_job(existing=True,result=dict(self.row,original='こんにちは'))
        proposal,=manager.proposals('a')
        self.assertEqual(proposal['after']['reading'],'독음')
        self.assertEqual(proposal['after']['note'],'')

    def test_bad_or_failed_read_no_retry_no_placeholder_no_comparison(self):
        self.seed()
        old = self.cards()
        for result in (dict(self.row,original=''),dict(self.row,translation=''),dict(self.row,id='unknown'),
                       dict(self.row,uncertain=True),RemoteError('offline',True)):
            for existing in (True,False):
                with self.subTest(existing=existing,result=result):
                    state = self.run_job(existing=existing,result=result)
                    self.assertTrue(state['errors'])
                    self.assertEqual(len(self.calls),1)
                    self.assertFalse(state['review_required'])
                    self.assertEqual(self.cards(),old)
                    self.assertFalse(self.r.TRANSLATOR.proposals('a'))

    def test_no_outgoing_request_on_invalid_box_stale_page_or_model(self):
        self.seed()
        for changes in [dict(ref='2.png'),dict(page=-1),dict(language_revision=-1),dict(api_model='old'),
                        dict(card='unchanged-id',expected_box=None),dict(card='unchanged-id',expected_box=dict(self.rect,iw=200)),
                        dict(engine='codex'),dict(card='absent'),dict(bbox=[0,0,100,100]),dict(bbox=[100,90,3,3])]:
            with self.subTest(changes=changes),patch('translation_jobs.threading.Thread') as launch:
                with self.assertRaises(ValueError):
                    self.r.TRANSLATOR.start(self.request(**dict(self.rect,**changes)))
                launch.assert_not_called()
        (self.source/'1.png').write_bytes(b'not a page')
        state = self.run_job()
        self.assertTrue(state['errors'])
        self.assertFalse(self.calls)

    def test_edit_or_page_change_during_read_does_not_replace_anything(self):
        self.seed()
        self.update(original='',translation='',reading='')
        state = self.run_job(existing=True,before_reply=lambda:self.update(original='typed while waiting'))
        self.assertTrue(state['errors'])
        self.assertEqual(self.cards()[0]['original'],'typed while waiting')
        old = self.cards()
        def change_page():
            with self.r.closing(self.r.db()) as conn,conn:
                conn.execute('update books set refs=? where id=?',(json.dumps(['new.png']),'a'))
        state = self.run_job(before_reply=change_page)
        self.assertTrue(state['errors'])
        self.assertEqual(self.cards(),old)

    def test_box_uses_work_model_or_cli_image_without_api(self):
        from features.translation.providers import codex_cli,grok_cli,agent_cli
        self.seed()
        options=dict(engine='xai',provider='openai',api_model='gpt-6.2-sol',local_model='',
                     cli='codex',grok_path='',existing='keep',ocr_model='auto',ocr=False,
                     translate=True,reading=False,make_translation=True,overwrite=False,reread=False)
        call=self.endpoint()
        self.assertEqual(call('ui-settings',ai_work_options=options)[0],200)
        self.assertEqual(self.request()['api_model'],'gpt-6.2-sol')
        for engine,worker in [('codex',codex_cli),('grok',grok_cli),('antigravity',agent_cli),('claude',agent_cli),('gemini',agent_cli)]:
            options.update(engine='cli',cli=engine,grok_path='fixture.exe')
            self.assertEqual(call('ui-settings',ai_work_options=options)[0],200)
            request=self.request(**self.rect)
            self.assertEqual(request['engine'],engine)
            manager=self.r.TRANSLATOR
            with patch.object(worker,'runtime',return_value=dict(name=engine,transport=engine,executable=engine)) as runtime, \
                 patch('translation_jobs.threading.Thread') as launch, \
                 patch.object(self.r,'api_translation_settings',side_effect=AssertionError('API used')):
                manager.start(request)
                _,_,config,targets=launch.call_args.kwargs['args']
            manager.state['running']=False
            if engine=='grok':self.assertEqual(runtime.call_args.args[0],'fixture.exe')
            targets[0]['original']='PRIVATE_OLD_TEXT'
            with patch.object(worker.subprocess,'Popen') as start,patch.object(worker,'process_lifetime'),patch.object(local,'emit') as emit:
                proc=start.return_value.__enter__.return_value
                proc.returncode=0
                def respond(*args,**kwargs):
                    command=start.call_args.args[0]
                    image=Path(start.call_args.kwargs['cwd'])/'box.png' if worker is agent_cli else Path(command[command.index('--image')+1])
                    self.assertTrue(image.read_bytes().startswith(b'\x89PNG'))
                    self.assertNotEqual(image.read_bytes(),page_bytes())
                    prompt=args[0] if args else Path(command[command.index('--prompt-file')+1]).read_text('utf8')
                    self.assertNotIn('PRIVATE_OLD_TEXT',prompt)
                    self.assertIn('uncertain',prompt)
                    payload=json.dumps(dict(cards=[self.row]))
                    if engine=='antigravity':return json.dumps(dict(event='result',result=dict(response=payload))),''
                    if engine=='claude':return json.dumps(dict(result=payload)),''
                    if engine=='gemini':return json.dumps(dict(response=payload)),''
                    if engine=='codex':
                        Path(command[command.index('--output-last-message')+1]).write_text(payload,'utf8')
                    return json.dumps(dict(stopReason='end_turn',text=payload)),''
                proc.communicate.side_effect=respond
                worker.run_targets(config,targets)
                start.assert_called_once()
                self.assertFalse(Path(start.call_args.kwargs['cwd']).exists())
                result=next(c.args[0] for c in emit.call_args_list if c.args[0]['type']=='result')['cards'][0]
                self.assertEqual((result['id'],result['original'],result['translation']),(targets[0]['id'],'Hello','안녕'))

    def test_default_choice_is_persistent_and_shares_only_existing_settings(self):
        call = self.endpoint()
        path = self.r.api_translation_settings('openai').path
        original = path.read_bytes()
        status,initial = call('api-translation-defaults')
        self.assertEqual(status,200)
        self.assertEqual(initial,dict(provider='openai',model='openai-fixture',key_saved=True,make_reading=True))
        status,saved = call('api-translation-defaults',provider='xai',make_reading=False)
        self.assertEqual(status,200)
        self.assertEqual(saved,dict(provider='xai',model='xai-fixture',key_saved=True,make_reading=False))
        self.assertEqual(call('api-translation-defaults')[1],saved)
        self.r.api_translation_settings('xai').configure(dict(model='new-model'))
        self.assertEqual(call('api-translation-defaults')[1]['model'],'new-model')
        self.assertEqual(path.read_bytes(),original)
        with self.assertRaises(ValueError):
            direct_card.defaults(self.r,save=dict(provider='codex'))
        with self.assertRaises(ValueError):
            direct_card.defaults(self.r,save=dict(provider='xai',make_reading='yes'))


if __name__=='__main__':
    unittest.main()
