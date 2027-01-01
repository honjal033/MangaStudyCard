"""Paid API requests are always mocked; verify grouping, identity and application."""
from support import SOURCE, create_test_app
import copy
import io
import json
import os
import types
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
from features.translation.providers import codex_cli, grok_cli
import api_translation as api
import translation_worker as worker
import japanese_reading
import test_card_languages as language


def config():
    return dict(name='Fixture',transport='xai',model='grok-4.3',api_key='fake',max_tokens=4096,
                source_language='ja',target_language='ko',corrections='WORK_GLOSSARY',common_corrections='DO_NOT_SEND_COMMON')

def target(index,fields=('translation',),original=None):
    return dict(id=str(index),page=index//8,original=original or f'original {index}',
                before={key:'old private text' for key in fields},note='private note')

def reply(cards,finish='stop'):
    return dict(choices=[dict(finish_reason=finish,message=dict(content=json.dumps(dict(cards=cards))))])

def echoed(key,endpoint,payload):
    cards=json.loads(payload['messages'][1]['content'])['cards']
    return reply([dict(id=c['id'],translation='new '+c['id']) for c in reversed(cards)])

def run(targets,side_effect=echoed):
    with patch.object(api,'request_json',side_effect=side_effect) as request,patch.object(worker,'emit') as emit,patch.object(japanese_reading,'reading_with_issues',return_value=('local reading',[])):
        api.run_targets(config(),targets)
    return request,[call.args[0] for call in emit.call_args_list]


class BatchApiTests(unittest.TestCase):
    def test_45_cards_make_three_requests_and_ids_survive_reverse_order(self):
        targets=[target(i) for i in range(45)]
        request,events=run(targets)
        self.assertEqual(request.call_count,3)
        self.assertEqual([len(json.loads(call.args[2]['messages'][1]['content'])['cards']) for call in request.call_args_list],[20,20,5])
        for call in request.call_args_list:
            payload=call.args[2];serialized=json.dumps(payload)
            self.assertEqual(serialized.count('WORK_GLOSSARY'),1)
            for private in ('DO_NOT_SEND_COMMON','old private text','private note'):self.assertNotIn(private,serialized)
            cards=json.loads(payload['messages'][1]['content'])['cards']
            self.assertTrue(all(set(c)=={'id','original'} for c in cards))
            self.assertEqual(payload['response_format']['json_schema']['schema']['properties']['cards']['items']['properties']['id']['enum'],[c['id'] for c in cards])
        results=[c for event in events if event['type']=='result' for c in event['cards']]
        self.assertEqual([c['id'] for c in results],[t['id'] for t in targets])
        self.assertTrue(all(c['translation']=='new '+c['id'] for c in results))
        self.assertEqual(len(results),45);self.assertFalse([e for e in events if e['type']=='error'])
        self.assertIn('3/3',events[-2]['message'])

    def test_length_limits_keep_whole_cards_and_output_is_bounded(self):
        targets=[target(i,original='a'*2200) for i in range(3)]+[target(4,original='b'*18000)]
        groups=list(api.translation_batches(targets))
        self.assertEqual([len(g) for g in groups],[1,1,1,1]);self.assertEqual(groups[-1][0]['original'],targets[-1]['original'])
        request,_=run(targets)
        self.assertTrue(all(c.args[2]['max_tokens']<=api.BATCH_OUTPUT_TOKEN_LIMIT for c in request.call_args_list))
        self.assertEqual(request.call_args_list[-1].args[2]['max_tokens'],api.BATCH_OUTPUT_TOKEN_LIMIT)

    def test_partial_missing_duplicate_empty_keep_only_valid_ids(self):
        targets=[target(i) for i in range(5)]
        response=reply([dict(id='3',translation='valid'),dict(id='0',translation='first'),dict(id='0',translation='second'),dict(id='1',translation=''),dict(id='2',translation=None)])
        with patch.object(api,'request_json',return_value=response) as request:
            valid,errors=api.translate_batch(config(),targets)
        self.assertEqual(valid,{'3':'valid'});self.assertEqual(set(errors),{'0','1','2','4'});self.assertEqual(request.call_count,1)
        request,events=run(targets,lambda *args:response)
        self.assertEqual(request.call_count,1)
        self.assertEqual([c['id'] for e in events if e['type']=='result' for c in e['cards']],['3'])
        self.assertEqual(sum(e.get('count',len(e.get('cards',[]))) for e in events if e['type']!='status'),5)

    def test_malformed_unknown_or_truncated_response_is_never_applied(self):
        cases=[reply([dict(id='0',translation='valid'),dict(id='alien',translation='unsafe')]),reply([None]),reply([dict(id='0',translation='valid')],finish='length'),{'choices':[]}]
        bad_json=reply([]);bad_json['choices'][0]['message']['content']='incomplete JSON';cases.append(bad_json)
        for response in cases:
            with self.subTest(response=response),patch.object(api,'request_json',return_value=response) as request,self.assertRaises(api.ApiError):
                api.translate_batch(config(),[target(0)])
            self.assertEqual(request.call_count,1)

    def test_duplicate_requested_ids_fail_before_network(self):
        with patch.object(api,'request_json') as request,self.assertRaises(api.ApiError):api.translate_batch(config(),[target(0),target(0)])
        request.assert_not_called()

    def test_fatal_error_stops_batches_without_retry(self):
        request,events=run([target(i) for i in range(45)],api.ApiError('fixture fatal',True))
        self.assertEqual(request.call_count,1);self.assertFalse([e for e in events if e['type']=='result'])
        self.assertEqual([e['count'] for e in events if e['type']=='error'],[20])

    def test_bad_batch_is_not_retried_and_next_batch_can_succeed(self):
        calls=[]
        def response(*args):
            calls.append(args)
            return reply([],finish='length') if len(calls)==1 else echoed(*args)
        request,events=run([target(i) for i in range(21)],response)
        self.assertEqual(request.call_count,2)
        self.assertEqual([c['id'] for e in events if e['type']=='result' for c in e['cards']],['20'])
        self.assertEqual(sum(e.get('count',len(e.get('cards',[]))) for e in events if e['type']!='status'),21)

    def test_reading_only_never_sent_and_partial_reading_not_double_counted(self):
        targets=[target(0,('reading','translation')),target(1,('reading',))]
        request,events=run(targets,lambda *args:reply([]))
        self.assertEqual(request.call_count,1)
        self.assertEqual([c['id'] for c in json.loads(request.call_args.args[2]['messages'][1]['content'])['cards']],['0'])
        results=[c for e in events if e['type']=='result' for c in e['cards']]
        self.assertEqual([c['reading'] for c in results],['local reading','local reading'])
        self.assertTrue(all('translation' not in c for c in results))
        self.assertEqual(sum(e.get('count',len(e.get('cards',[]))) for e in events if e['type']!='status'),2)
        request,events=run([target(2,('reading',))]);request.assert_not_called()


class CodexCliTests(unittest.TestCase):
    def test_direct_cli_sends_work_glossary_and_originals_and_maps_optional_notes(self):
        prompts = []

        class Process:
            returncode = 0

            def __init__(self, command, **options):
                self.command = command
                self.directory = options['cwd']

            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def poll(self):
                return self.returncode

            def communicate(self, prompt, timeout):
                prompts.append(prompt)
                schema = Path(self.command[self.command.index('--output-schema') + 1])
                self._check_working_directory(schema)
                fields = json.loads(schema.read_text('utf-8'))['properties']['cards']['items']['properties']
                ids = fields['id']['enum']
                if ids != ['1', '2'] or 'note' not in fields:
                    raise AssertionError('CLI schema needs temporary IDs and a note field')
                output = Path(self.command[self.command.index('--output-last-message') + 1])
                output.write_text(json.dumps({'cards': [
                    dict(id='2', translation='second', note=''),
                    dict(id='1', translation='first', note='new note'),
                ]}), 'utf-8')

            def _check_working_directory(self, schema):
                if schema.parent != self.directory:
                    raise AssertionError('Codex output schema outside temporary directory')

        cli_config = dict(config(), transport='codex', executable='codex.exe')
        with patch.object(codex_cli.subprocess, 'Popen', side_effect=Process) as invoke, \
             patch.object(codex_cli, 'process_lifetime'), patch.object(worker, 'emit') as emit:
            codex_cli.run_targets(cli_config, [dict(target(i), id=f'stored-card-{i}') for i in range(2)])
        self.assertEqual(invoke.call_count, 1)
        self.assertEqual(invoke.call_args.args[0][0], 'codex.exe')
        self.assertEqual(invoke.call_args.args[0][-1], '-')
        self.assertIn('가장 타당한 뜻을 추론해', prompts[0])
        self.assertIn('어떻게 읽었는지와 그 근거', prompts[0])
        self.assertEqual(json.loads(prompts[0].rsplit('\n\n', 1)[-1])['cards'],
                         [dict(id='1', original='original 0'), dict(id='2', original='original 1')])
        self.assertEqual(prompts[0].count('WORK_GLOSSARY'), 1)
        for private in ('DO_NOT_SEND_COMMON', 'old private text', 'private note', 'stored-card-'):
            self.assertNotIn(private, prompts[0])
        events = [call.args[0] for call in emit.call_args_list]
        cards = [c for event in events if event['type'] == 'result' for c in event['cards']]
        self.assertEqual([(c['id'], c['translation'], c.get('note')) for c in cards],
                         [('stored-card-0', 'first', 'new note'), ('stored-card-1', 'second', None)])


class GrokCliTests(unittest.TestCase):
    def test_portable_executable_can_be_found_without_path_or_installer(self):
        with TemporaryDirectory() as folder, patch.object(grok_cli.shutil, 'which', return_value=None):
            app_folder = Path(folder)
            executable = app_folder / ('grok-1.0.104-windows-x86_64.exe' if os.name == 'nt' else 'grok')
            executable.touch()
            self.assertEqual(grok_cli.find_executable(application=app_folder), str(executable.resolve()))
            self.assertEqual(grok_cli.find_executable(str(executable)), str(executable.resolve()))

    def test_headless_grok_sends_originals_and_returns_note_for_unreadable_card(self):
        prompts = []

        class Process:
            returncode = 0

            def __init__(self, command, **options):
                self.prompt_file = Path(command[command.index('--prompt-file') + 1])

            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def poll(self):
                return self.returncode

            def communicate(self, timeout):
                prompts.append(self.prompt_file.read_text('utf-8'))
                cards = dict(cards=[dict(id='2', translation='second'), dict(id='1', translation='', note='unreadable')])
                return json.dumps(dict(stopReason='end_turn', text=json.dumps(cards))), ''

        with patch.object(grok_cli.subprocess, 'Popen', side_effect=Process) as invoke, \
             patch.object(grok_cli, 'process_lifetime'), patch.object(worker, 'emit') as emit:
            grok_cli.run_targets(dict(config(), executable='grok.exe'),
                                 [dict(target(i), id=f'stored-card-{i}') for i in range(2)])
        self.assertEqual(invoke.call_count, 1)
        self.assertEqual(invoke.call_args.args[0][0], 'grok.exe')
        self.assertIn('가장 타당한 뜻을 추론해', prompts[0])
        self.assertIn('어떻게 읽었는지와 그 근거', prompts[0])
        self.assertEqual(json.loads(prompts[0].rsplit('\n\n', 2)[1])['cards'],
                         [dict(id='1', original='original 0'), dict(id='2', original='original 1')])
        self.assertEqual(prompts[0].count('WORK_GLOSSARY'), 1)
        for private in ('DO_NOT_SEND_COMMON', 'old private text', 'private note', 'stored-card-'):
            self.assertNotIn(private, prompts[0])
        events = [call.args[0] for call in emit.call_args_list]
        results = [c for event in events if event['type'] == 'result' for c in event['cards']]
        self.assertEqual([(c['id'], c.get('translation'), c.get('note')) for c in results],
                         [('stored-card-0', None, 'unreadable'), ('stored-card-1', 'second', None)])
        self.assertEqual([e['card'] for e in events if e['type'] == 'error'], ['stored-card-0'])

    def test_grok_rejects_output_with_truncated_or_foreign_ids(self):
        for cards, stop in (([dict(id='0', translation='valid')], 'max_tokens'),
                            ([dict(id='wrong', translation='wrong')], 'end_turn')):
            with self.subTest(stop=stop), self.assertRaises(api.ApiError):
                grok_cli.parse_response(json.dumps(dict(stopReason=stop, text=json.dumps({'cards': cards}))), ['0'])


class BatchApplicationTests(unittest.TestCase):
    setUp=language.LanguageTests.setUp
    add_book=language.LanguageTests.add_book
    payload=language.LanguageTests.payload
    cards=language.LanguageTests.cards
    write=language.LanguageTests.write
    seed=language.LanguageTests.seed

    def test_cli_keeps_existing_note_in_reader_and_appends_new_note_on_apply(self):
        old = self.seed()
        with closing(self.r.db()) as conn, conn:
            metadata = self.r.book_languages(conn, 'a')
            card = self.r._language_module.sync(dict(old, id='one', original='原文', note='existing private note',
                                                     translation=''), metadata)
            conn.execute('update cards set body=? where book=?', (json.dumps([card]), 'a'))
        manager = self.r.TRANSLATOR
        glossary = self.base / 'work.md'
        glossary.write_text('作品名 → 작품명', encoding='utf-8-sig')
        with patch.object(codex_cli, 'runtime', return_value={'transport': 'codex', 'name': 'Codex CLI'}), \
             patch.object(self.r, 'api_translation_settings', side_effect=AssertionError('Grok API called')), \
             patch.object(self.r, 'book_correction', return_value=glossary) as work_file, \
             patch('translation_jobs.threading.Thread') as thread:
            manager.start(dict(book='a', mode='page', page=0, engine='codex', fields=['translation'], overwrite=True))
        args = thread.call_args.kwargs['args']
        self.assertEqual(args[2]['transport'], 'codex')
        self.assertNotIn('common_corrections', args[2])
        work_file.assert_called_once_with('a','ja','ko')
        self.assertEqual(args[2]['corrections'], '作品名 → 작품명')
        self.assertEqual([target['id'] for target in args[3]], ['one'])
        event = dict(type='result', cards=[dict(id='one', translation='번역', note='새 주석', warnings=[])])
        process = types.SimpleNamespace(stdin=Mock(), stdout=io.StringIO(json.dumps(event)+'\n'), wait=lambda:0, poll=lambda:0)
        with patch('features.ai_tasks.worker.subprocess.Popen', return_value=process) as invoke:
            manager.run(*args)
        self.assertEqual(Path(invoke.call_args.args[0][-1]).name, 'codex_cli.py')
        request = json.loads(process.stdin.write.call_args.args[0])
        self.assertNotIn('note', request['targets'][0])
        self.assertEqual(self.cards()[0]['translation'], '번역')
        self.assertEqual(self.cards()[0]['note'], 'existing private note\n[번역 주석] 새 주석')

    def test_batch_success_missing_and_retranslation_use_existing_save_pipeline(self):
        old=self.seed();cards=[]
        with closing(self.r.db()) as c,c:
            metadata=self.r.book_languages(c,'a')
            for cid in ('a','b','c','d'):
                card=copy.deepcopy(old);card.update(id=cid,original='原文',translation='old b' if cid=='b' else '')
                cards.append(self.r._language_module.sync(card,metadata))
            c.execute('update cards set body=? where book=?',(json.dumps(cards),'a'))
        manager=self.r.TRANSLATOR
        with patch.object(manager.reader,'api_translation_settings') as settings,patch('translation_jobs.threading.Thread') as thread:
            settings.return_value.runtime.return_value=config()
            manager.start(dict(book='a',mode='cards',page=0,cards=['a','b','c'],engine='xai',fields=['translation'],overwrite=True))
        args=thread.call_args.kwargs['args'];self.assertEqual([t['id'] for t in args[3]],['a','b','c'])
        request,events=run(args[3],lambda *unused:reply([dict(id='b',translation='new b'),dict(id='a',translation='new a')]))
        self.assertEqual(request.call_count,1)
        process=types.SimpleNamespace(stdin=io.StringIO(),stdout=io.StringIO(''.join(json.dumps(e)+'\n' for e in events)),wait=lambda:0,poll=lambda:0)
        with patch('features.ai_tasks.worker.subprocess.Popen',return_value=process):manager.run(*args)
        saved=self.cards();self.assertEqual([c['translation'] for c in saved],['new a','old b','',''])
        for now,before in zip(saved,cards):
            for key in ('id','original','reading','note','bbox','extra'):self.assertEqual(now[key],before[key])
        self.assertEqual(manager.status()['completed'],3);self.assertEqual(len(manager.status()['errors']),1)
        proposals=manager.proposals('a');self.assertEqual(len(proposals),1)
        self.assertEqual(proposals[0]['card'],'b');self.assertEqual(proposals[0]['after'],{'translation':'new b','reading':'','note':''})
        manager.finalize('a',args[1]);self.assertEqual(self.cards()[1]['translation'],'old b')
        self.assertFalse(manager.proposals('a'))


if __name__=='__main__':unittest.main()
