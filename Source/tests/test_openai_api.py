"""OpenAI API isolation, Responses wire format and translation flow. No network."""
from support import SOURCE
import io
import json
import tempfile
import types
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

import test_card_languages as language
from features.translation.providers import local, openai_api as api, xai
from test_api_batches import target


def completed(cards):
    part = dict(type='output_text',text=json.dumps(dict(cards=cards)))
    return dict(status='completed',output=[dict(type='reasoning'),dict(type='message',
                role='assistant',status='completed',content=[part])])


def config():
    return dict(name='OpenAI test',model=api.DEFAULT_MODEL,api_key='fake-key',max_tokens=4096,
                source_language='en',target_language='ko',corrections='WORK_NAMES',common_corrections='PRIVATE_COMMON')


class OpenAIProviderTests(unittest.TestCase):
    def test_usage_is_taken_from_single_existing_response(self):
        output=io.StringIO()
        result=dict(completed([]),usage=dict(input_tokens=100,output_tokens=10))
        settings=dict(config(),model='gpt-6-luna',transport='openai',_track_usage=True)
        with patch.object(api,'request_json',return_value=result) as call,patch('sys.__stdout__',output):
            api.send_request(settings,'private instructions','private data',{},120,False)
        self.assertEqual(call.call_count,1)
        event=json.loads(output.getvalue())
        self.assertEqual(event['type'],'usage')
        self.assertEqual(event['incoming'],100)
        self.assertAlmostEqual(event['usd'],0.000015)
        self.assertNotIn('private',output.getvalue())
        self.assertNotIn('fake-key',output.getvalue())

    def test_default_and_custom_key_switch_without_copy_or_delete(self):
        with tempfile.TemporaryDirectory() as root, patch('urllib.request.build_opener') as http:
            folder=Path(root)/'Configs'/'MangaStudyCard'
            openai, grok=api.Settings(folder),xai.Settings(folder)
            shared=Path(root)/'Configs'/'OpenAI'/'openai.dpapi'
            shared.parent.mkdir(parents=True)
            shared.write_text(api.protect('sk-shared'.encode('utf-16-le')).hex(),'ascii')
            raw=shared.read_bytes()
            path=str(shared)
            self.assertFalse(openai.public()['key_saved'])
            openai.configure(dict(api_key='sk-local'))
            info=openai.configure(dict(key_path=path))
            self.assertTrue(info['key_saved'])
            self.assertEqual(info['key_path'],path)
            self.assertEqual(openai.runtime()['api_key'],'sk-shared')
            self.assertFalse(grok.public()['key_saved'])
            self.assertNotIn('sk-shared',json.dumps(info))
            self.assertNotIn('sk-shared',openai.path.read_text('utf-8'))
            openai.configure(dict(model='gpt-5.2-codex'))
            openai.configure(dict(key_path=''))
            self.assertEqual(openai.runtime()['api_key'],'sk-local')
            self.assertEqual(shared.read_bytes(),raw)
            openai.configure(dict(key_path=path))
            shared.write_text(api.protect('sk-rotated'.encode('utf-16-le')).hex(),'ascii')
            self.assertEqual(openai.runtime()['api_key'],'sk-rotated')
            for args in (dict(clear_key=True),dict(key_path='',clear_key=True),dict(key_path='relative.dpapi'),
                         dict(key_path=str(shared.with_suffix('.txt'))),dict(key_path='',api_key='other')):
                with self.assertRaises(ValueError):openai.configure(args)
            self.assertEqual(openai.runtime()['api_key'],'sk-rotated')
            openai.configure(dict(key_path=path,api_key='sk-updated'))
            data=shared.read_text('ascii')
            self.assertNotIn('sk-updated',data)
            self.assertEqual(api.protect(bytes.fromhex(data),decrypt=True).decode('utf-16-le'),'sk-updated')
            openai.configure(dict(key_path=path,clear_key=True))
            self.assertFalse(shared.exists())
            self.assertFalse(openai.public()['key_saved'])
            with self.assertRaisesRegex(ValueError,'지정 경로'):openai.runtime()
            openai.configure(dict(key_path=path,api_key='sk-created'))
            self.assertEqual(openai.runtime()['api_key'],'sk-created')
            shared.write_text('not a dpapi value','ascii')
            with self.assertRaisesRegex(ValueError,'지정한 OpenAI'):openai.runtime()
            openai.configure(dict(key_path=''))
            self.assertEqual(openai.runtime()['api_key'],'sk-local')
            http.assert_not_called()

    def test_provider_keys_and_defaults_stay_separate(self):
        with tempfile.TemporaryDirectory() as root:
            grok, openai = xai.Settings(root), api.Settings(root)
            grok.configure(dict(api_key='xai-fake',model='grok-test'))
            before = grok.path.read_bytes()
            self.assertEqual(grok.path.name,'api-translation.json')
            self.assertNotEqual(grok.path,openai.path)
            self.assertEqual(openai.public()['model'],'gpt-5.3-codex')
            with self.assertRaisesRegex(ValueError,'OpenAI'):
                openai.runtime()
            result = openai.configure(dict(api_key='sk-fake'))
            self.assertNotIn('sk-fake',json.dumps(result)+openai.path.read_text('utf-8'))
            self.assertTrue(result['key_saved'])
            self.assertEqual(openai.runtime()['api_key'],'sk-fake')
            self.assertEqual(openai.runtime('gpt-5.2-codex')['model'],'gpt-5.2-codex')
            self.assertEqual(openai.runtime()['model'],api.DEFAULT_MODEL)
            openai.configure(dict(clear_key=True))
            self.assertFalse(openai.public()['key_saved'])
            self.assertEqual(grok.path.read_bytes(),before)
            self.assertEqual(grok.runtime()['api_key'],'xai-fake')

    def test_models_and_requests_stay_on_openai_host(self):
        with tempfile.TemporaryDirectory() as root, patch('urllib.request.build_opener') as http:
            settings=api.Settings(root)
            settings.configure(dict(api_key='sk-fake'))
            items=['gpt-image-1','gpt-4o-realtime-preview','whisper-1','gpt-4.1','gpt-5.3-codex','gpt-4.1']
            http.return_value.open.return_value = io.BytesIO(json.dumps(dict(data=[dict(id=v) for v in items])).encode())
            self.assertEqual(settings.models()['models'],['gpt-4.1'])
            req=http.return_value.open.call_args.args[0]
            self.assertEqual((req.full_url,req.get_method()),('https://api.openai.com/v1/models','GET'))
            self.assertEqual(req.get_header('Authorization'),'Bearer sk-fake')
            http.return_value.open.return_value=io.BytesIO(json.dumps(completed([dict(id='1',translation='번역')])).encode())
            self.assertEqual(api.translate_batch(config(),[target(1)]),({'1':'번역'},{}))
            req=http.return_value.open.call_args.args[0]
            self.assertEqual((req.full_url,req.get_method()),('https://api.openai.com/v1/responses','POST'))
            for endpoint in ('/chat/completions','https://example.invalid/v1/responses'):
                with self.assertRaises(api.ApiError):api.request_json('sk-fake',endpoint)
            self.assertEqual(http.return_value.open.call_count,2)

    def test_luna_translation_request(self):
        result=completed([dict(id='1',translation='ok')])
        with patch.object(api,'request_json',return_value=result) as request:
            response=api.translate_batch(dict(config(),model='gpt-6-luna'),[target(1)])
        self.assertEqual(response,({'1':'ok'},{}))
        request.assert_called_once()
        _,endpoint,payload=request.call_args.args
        self.assertEqual(endpoint,'/responses')
        self.assertEqual(payload['model'],'gpt-6-luna')
        self.assertNotIn('reasoning',payload)

    def test_schema_batches_and_privacy(self):
        def reply(key,endpoint,payload):
            self.assertEqual(endpoint,'/responses')
            self.assertFalse(payload['store'])
            self.assertEqual(payload['reasoning'],{'effort':'low'})
            self.assertNotIn('temperature',payload)
            fmt=payload['text']['format']
            self.assertEqual(fmt['type'],'json_schema')
            self.assertTrue(fmt['strict'])
            self.assertIn('English (en) into Korean (ko)',payload['instructions'])
            self.assertEqual(payload['instructions'].count('WORK_NAMES'),1)
            for private in ('PRIVATE_COMMON','private note','old private text','fake-key'):
                self.assertNotIn(private,json.dumps(payload))
            cards=json.loads(payload['input'])['cards']
            self.assertTrue(all(set(card)=={'id','original'} for card in cards))
            self.assertEqual(fmt['schema']['properties']['cards']['items']['properties']['id']['enum'],
                             [card['id'] for card in cards])
            return completed([dict(id=c['id'],translation='out '+c['id']) for c in reversed(cards)])
        with patch.object(api,'request_json',side_effect=reply) as request,patch.object(local,'emit') as emit:
            api.run_targets(config(),[target(i) for i in range(21)])
        self.assertEqual(request.call_count,2)
        events=[c.args[0] for c in emit.call_args_list if c.args[0]['type']=='result']
        self.assertEqual([len(e['cards']) for e in events],[20,1])
        self.assertTrue(all(t['translation']=='out '+t['id'] for e in events for t in e['cards']))

    def test_partial_refusal_and_invalid_ids_never_retry(self):
        answer=completed([dict(id='1',translation='ok')])
        refusal=dict(type='message',role='assistant',content=[dict(type='refusal',refusal='private reason')])
        for result in (dict(answer,status='incomplete'),dict(answer,output=[refusal]),
                       dict(status='completed',output=[]),completed([dict(id='other',translation='wrong')]),None):
            with self.subTest(result=result),patch.object(api,'request_json',return_value=result) as request, \
                 patch.object(local,'emit') as emit:
                api.run_targets(config(),[target(1)])
                request.assert_called_once()
                events=[c.args[0] for c in emit.call_args_list]
                self.assertTrue(any(e['type']=='error' for e in events))
                self.assertFalse(any(e['type']=='result' for e in events))
                self.assertNotIn('private reason',str(events))
        with patch.object(api,'request_json',return_value=answer) as request:
            translated,errors=api.translate_batch(config(),[target(1),target(2)])
            self.assertEqual(translated,{'1':'ok'})
            self.assertEqual(set(errors),{'2'})
            request.assert_called_once()

    def test_fatal_error_redacts_key_and_stops_remaining_batches(self):
        for code in (401,429,500):
            error=urllib.error.HTTPError(api.BASE_URL,code,'fake-key',{},io.BytesIO(b'{"error":{"message":"fake-key"}}'))
            with patch('urllib.request.build_opener') as http,patch.object(local,'emit') as emit:
                http.return_value.open.side_effect=error
                api.run_targets(config(),[target(i) for i in range(25)])
                http.return_value.open.assert_called_once()
                text=str(emit.call_args_list)
                self.assertNotIn('fake-key',text)
                self.assertNotIn('xAI',text)
                self.assertIn('HTTP '+str(code),text)


class OpenAIJobTests(unittest.TestCase):
    setUp=language.LanguageTests.setUp
    add_book=language.LanguageTests.add_book
    payload=language.LanguageTests.payload
    cards=language.LanguageTests.cards
    write=language.LanguageTests.write
    seed=language.LanguageTests.seed
    endpoint=language.LanguageTests.endpoint

    def test_routes_and_key_preflight_do_not_connect(self):
        self.r.CONFIG=self.base/'config'
        call=self.endpoint()
        with patch.object(api,'http_json') as http, patch.object(xai,'http_json') as grok_http:
            self.assertEqual(call('api-translation-settings',provider='invalid')[0],400)
            self.assertEqual(call('api-translation-ready',provider='openai')[0],400)
            status,public=call('api-translation-configure',provider='openai',api_key='sk-fixture')
            self.assertEqual(status,200)
            self.assertEqual(public['provider'],'openai')
            self.assertNotIn('sk-fixture',json.dumps(public))
            self.assertEqual(call('api-translation-ready',provider='openai')[1]['model'],api.DEFAULT_MODEL)
            self.assertEqual(call('api-translation-ready')[0],400)
            http.assert_not_called()
            grok_http.assert_not_called()
        with patch.object(api,'request_json',return_value={'data':[{'id':api.DEFAULT_MODEL}]}) as request:
            self.assertEqual(call('api-translation-models',provider='openai')[1]['models'],[])
            request.assert_called_once_with('sk-fixture','/models')

    def test_english_ocr_to_openai_pipeline_without_real_inference(self):
        self.r.CONFIG=self.base/'config'
        self.seed()
        self.r.api_translation_settings('openai').configure(dict(api_key='sk-fake'))
        with patch('ocr_jobs.threading.Thread') as thread:
            state=self.r.OCR.start(dict(book='a',page=0,mode='empty',ocr_model='en'))
        req=thread.call_args.kwargs['args'][1]
        self.r.OCR.commit('a',req,dict(page=0,card='unchanged-id',cards=[dict(text='Hello')]))
        self.r.OCR.state['running']=False
        manager=self.r.TRANSLATOR
        with patch.object(self.r,'book_correction',return_value=None) as correction, \
             patch.object(self.r,'correction_root',side_effect=AssertionError('common corrections')), \
             patch.object(manager,'cli_config',side_effect=AssertionError('CLI login')), \
             patch('translation_jobs.threading.Thread') as worker:
            status=manager.start(dict(book='a',page=0,mode='book',engine='openai',
                language_revision=state['language_revision'],fields=['translation','reading']))
        args=worker.call_args.kwargs['args']
        self.assertEqual(status['fields'],['translation'])
        self.assertNotIn('sk-fake',str(status))
        self.assertEqual(args[2]['transport'],'openai')
        correction.assert_called_once_with('a','en','ko')
        self.assertEqual(args[3][0]['original'],'Hello')
        with patch.object(api,'request_json',return_value=completed([dict(id='unchanged-id',translation='안녕')])) as request, \
             patch.object(local,'emit') as emit:
            api.run_targets(args[2],args[3])
        request.assert_called_once()
        events=''.join(json.dumps(c.args[0])+'\n' for c in emit.call_args_list)
        proc=types.SimpleNamespace(stdin=io.StringIO(),stdout=io.StringIO(events),wait=lambda:0,poll=lambda:0)
        with patch('features.ai_tasks.worker.subprocess.Popen',return_value=proc) as launch:
            manager.run(*args)
        command=launch.call_args.args[0]
        self.assertTrue(command[-1].endswith('openai_api.py'))
        self.assertNotIn('sk-fake',str(command))
        self.assertFalse(manager.status()['errors'])
        card=self.cards()[0]
        self.assertEqual((card['original'],card['translation']),('Hello','안녕'))
        self.assertEqual(card['language_data']['ja']['translations']['ko']['translation'],'KO')
        self.assertNotIn('sk-fake',self.sidecar.read_text('utf-8'))


if __name__=='__main__':
    unittest.main()
