from support import SOURCE, create_test_app
import io,json,os,tempfile,types,unittest,urllib.error
from pathlib import Path
from unittest.mock import patch
import api_translation as api
import test_card_languages as language

class ApiTests(unittest.TestCase):
    def test_grok_custom_key_path_preserves_both_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = api.Settings(tmp)
            path = Path(tmp) / 'shared.dpapi'
            settings.configure(dict(api_key='fixture-default'))
            settings.configure(dict(key_path=str(path)))
            self.assertFalse(path.exists())
            settings.configure(dict(key_path=str(path), api_key='fixture-custom'))
            self.assertEqual(settings.runtime()['api_key'], 'fixture-custom')
            saved = path.read_bytes()
            settings.configure(dict(key_path=''))
            self.assertEqual(settings.runtime()['api_key'], 'fixture-default')
            self.assertEqual(saved, path.read_bytes())

    def test_protected_key_public_settings_update_clear(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings=api.Settings(tmp);key='xai-test-not-a-real-key'
            self.assertFalse(settings.public()['key_saved'])
            result=settings.configure(dict(api_key=key,model='grok-4.3'))
            self.assertTrue(result['key_saved']);self.assertNotIn(key,json.dumps(result));self.assertNotIn(key,settings.path.read_text())
            self.assertEqual(settings.runtime()['api_key'],key)
            settings.configure(dict(model='grok-4.7',api_key=''));self.assertEqual(settings.runtime()['api_key'],key)
            self.assertEqual(settings.runtime()['model'],'grok-4.7')
            settings.configure(dict(clear_key=True));self.assertFalse(settings.public()['key_saved'])
            with self.assertRaises(ValueError):settings.runtime()
            self.assertFalse(settings.path.with_suffix('.tmp').exists())
    def test_request_schema_target_identity_and_corrections(self):
        config=dict(model='grok-4.3',api_key='fake',max_tokens=4096,common_corrections='common rule',corrections='work rule',source_language='ja',target_language='ko')
        target=dict(id='test-card',original='source')
        reply=dict(choices=[dict(finish_reason='stop',message=dict(content=json.dumps({'cards':[dict(id='test-card',translation='result')]})))])
        with patch.object(api,'request_json',return_value=reply) as call:
            self.assertEqual(api.translate(config,target),'result')
        payload=call.call_args.args[2];self.assertEqual(payload['reasoning_effort'],'none');self.assertNotIn('chat_template_kwargs',payload)
        self.assertNotIn('common rule',json.dumps(payload));self.assertNotIn('[공통 교정]',payload['messages'][0]['content']);self.assertIn('work rule',payload['messages'][0]['content'])
        self.assertEqual(config['common_corrections'],'common rule')  # A stale config must not leak or be mutated.
        self.assertEqual(json.loads(payload['messages'][1]['content']),{'cards':[target]})
        for content in ('not-json',json.dumps({'cards':[]}),json.dumps({'cards':[dict(id='wrong',translation='result')]})):
            reply['choices'][0]['message']['content']=content
            with patch.object(api,'request_json',return_value=reply),self.assertRaises(api.ApiError):api.translate(config,target)
    def test_http_errors_no_secrets_or_provider_body(self):
        secret='xai-fake-secret';opener=types.SimpleNamespace(open=lambda *a,**k:None)
        for status in (400,401,403,404,429,500):
            exc=urllib.error.HTTPError(api.BASE_URL,status,'secret '+secret,{},io.BytesIO(secret.encode()))
            with patch('urllib.request.build_opener') as build:
                build.return_value.open.side_effect=exc
                with self.assertRaises(api.ApiError) as result:api.request_json(secret,'/models')
                self.assertNotIn(secret,str(result.exception));self.assertTrue(result.exception.fatal)
                req=build.return_value.open.call_args.args[0]
                self.assertEqual(req.full_url,api.BASE_URL+'/models');self.assertEqual(req.get_header('Authorization'),'Bearer '+secret)
        self.assertIsNone(api.NoRedirect().redirect_request(None,None,302,'',{},'https://other.invalid'))
    def test_http_400_invalid_key_has_actionable_safe_message(self):
        secret='fake-private-key'
        for error in ('Incorrect API key provided. '+secret,{'message':'Invalid API key '+secret}):
            exc=urllib.error.HTTPError(api.BASE_URL,400,'Bad Request',{},io.BytesIO(json.dumps({'error':error}).encode()))
            with patch('urllib.request.build_opener') as build:
                build.return_value.open.side_effect=exc
                with self.assertRaises(api.ApiError) as result:api.request_json(secret,'/models')
                text=str(result.exception);self.assertIn('API 키 인증',text);self.assertIn('Key ID',text);self.assertNotIn(secret,text)

    def test_model_list_uses_key_without_translation(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings=api.Settings(tmp);settings.configure(dict(api_key='fake',model='grok-4.3'))
            with patch.object(api,'request_json',return_value={'data':[{'id':'grok-4.3'},{'id':'grok-imagine-image'},{'id':'grok-4.7'}]}) as call:
                self.assertEqual(settings.models()['models'],['grok-4.3','grok-4.7']);self.assertEqual(call.call_args.args,('fake','/models'))

class JobTests(language.LanguageTests):
    def test_api_start_preserves_pipeline_and_never_loads_local_model(self):
        self.r.CONFIG=self.base/'config';self.seed();self.r.api_translation_settings().configure(dict(api_key='fake',model='grok-4.3'))
        engine=self.r.TRANSLATOR
        work=self.base/'api_work_rules.md';work.write_text('work-specific names',encoding='utf-8')
        with patch.object(engine.reader,'book_correction',return_value=work),patch.object(engine.reader,'correction_root',side_effect=AssertionError('API accessed common correction root')),patch.object(engine,'settings',side_effect=AssertionError('local config read')),patch.object(engine,'resolve_config',side_effect=AssertionError('local model loaded')),patch('translation_jobs.threading.Thread') as thread:
            state=engine.start(dict(book='a',page=0,mode='book',overwrite=True,engine='xai'))
            config,targets=thread.call_args.kwargs['args'][2:]
        self.assertTrue(state['review_required']);self.assertEqual(config['transport'],'xai');self.assertEqual(config['model'],'grok-4.3');self.assertFalse(targets[0]['auto_apply']);self.assertNotIn('api_key',state)
        self.assertNotIn('common_corrections',config);self.assertEqual(config['corrections'],'work-specific names');self.assertEqual(self.cards()[0]['translation'],'KO')
        engine.state['running']=False
    def test_api_endpoint_never_returns_key(self):
        self.r.CONFIG=self.base/'config';call=self.endpoint();key='fake-secret'
        status,result=call('api-translation-configure',api_key=key,model='grok-4.3');self.assertEqual(status,200);self.assertNotIn(key,json.dumps(result))
        for route in ('api-translation-settings','api-translation-ready'):
            status,result=call(route);self.assertEqual(status,200);self.assertNotIn(key,json.dumps(result));self.assertNotIn('api_key',result)
        self.assertEqual(call('api-translation-configure',clear_key=True)[0],200)
        self.assertEqual(call('api-translation-ready')[0],400)

if __name__=='__main__':unittest.main()
