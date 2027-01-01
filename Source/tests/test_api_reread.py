"""Synthetic pages and simulated API replies only. Never use a real service or book."""
from support import SOURCE
import base64
import io
import json
import tempfile
import types
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from PIL import Image, PngImagePlugin
from features.translation.providers import local, openai_api, xai, reread
from features.translation.providers.remote import RemoteError
from test_api_batches import config, target, reply
from test_openai_api import completed
import test_card_languages as language


def page_bytes():
    page = Image.new('RGB',(200,200),'red')
    page.paste('blue',(20,40,80,120))
    page.paste('green',(100,60,180,140))
    output = io.BytesIO()
    info = PngImagePlugin.PngInfo()
    info.add_text('comment','PRIVATE_METADATA')
    page.save(output,'PNG',pnginfo=info)
    return output.getvalue()


def card(index, bbox=(10,20,30,40), ref='1.png', fields=('translation',)):
    return dict(target(index,fields),region=dict(ref=ref,bbox=list(bbox),iw=100,ih=100))


def first(cid, flag=True):
    return dict(id=str(cid),translation='draft '+str(cid),needs_image=flag,note='ocr issue' if flag else '')


def second(cid, uncertain=False):
    return dict(id=str(cid),translation='final '+str(cid),original='new:'+str(cid),uncertain=uncertain,
                note='unclear text, reason' if uncertain else '')


def read_url(url):
    head, data = url.split(',',1)
    if head != 'data:image/png;base64':
        raise AssertionError('not inline PNG')
    return Image.open(io.BytesIO(base64.b64decode(data,validate=True)))


class ImageRequestTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name)
        (self.folder/'1.png').write_bytes(page_bytes())
        self.cfg=dict(config(),api_reread=True,image_source=str(self.folder))
        offline=patch('urllib.request.build_opener',side_effect=AssertionError('real API request'))
        offline.start()
        self.addCleanup(offline.stop)

    def test_both_wire_formats_only_send_unclear_regions_in_one_extra_request(self):
        group=[card(1),card(2),card(3,(50,30,40,40))]
        for provider,wrap in ((openai_api,completed),(xai,reply)):
            oa=provider is openai_api
            cfg=dict(self.cfg,model=provider.DEFAULT_MODEL)
            responses=[wrap([first(3),first(1,False),first(2)]),wrap([second(3,True),second(2)])]
            with self.subTest(provider=provider.__name__),patch.object(local,'emit'), \
                 patch.object(provider,'request_json',side_effect=responses) as send, \
                 patch.object(reread,'image_bytes',wraps=reread.image_bytes) as read:
                answers,errors=provider.translate_batch(cfg,group)
                self.assertEqual(errors,{})
                self.assertEqual(answers['1'],dict(translation='draft 1'))
                self.assertEqual(answers['2'],dict(original='new...2',translation='final 2',image_read=True))
                self.assertNotIn('original',answers['3'])
                self.assertEqual(answers['3']['note'],'unclear text, reason')
                self.assertEqual(answers['3']['translation'],'final 3')
                read.assert_called_once()
                self.assertEqual(send.call_count,2)
                screen,vision=[call.args[2] for call in send.call_args_list]
                for body in (screen,vision):
                    wire=json.dumps(body)
                    for private in ('private note','old private text','DO_NOT_SEND_COMMON','1.png',self.folder.name,'bbox','PRIVATE_METADATA','draft 2'):
                        self.assertNotIn(private,wire)
                    self.assertEqual(wire.count('WORK_GLOSSARY'),1)
                self.assertNotIn('data:image',json.dumps(screen))
                schema=lambda body:(body['text']['format'] if oa else body['response_format']['json_schema'])['schema']['properties']['cards']['items']
                self.assertEqual(set(schema(screen)['required']),{'id','translation','needs_image','note'})
                self.assertEqual(set(schema(vision)['required']),{'id','translation','original','uncertain','note'})
                self.assertEqual(schema(vision)['properties']['id']['enum'],['2','3'])
                parts=vision['input'][0]['content'] if oa else vision['messages'][1]['content']
                self.assertEqual(len(parts),4)
                for pos,expected in ((0,(0,0,255)),(2,(0,128,0))):
                    item=json.loads(parts[pos]['text'])['cards'][0]
                    self.assertEqual(item,dict(id=str(2+pos//2),original='original '+str(2+pos//2)))
                    image=parts[pos+1]
                    self.assertEqual(image['type'],'input_image' if oa else 'image_url')
                    crop=read_url(image['image_url'] if oa else image['image_url']['url'])
                    self.assertEqual(crop.size, (60,80) if pos==0 else (80,80))
                    self.assertEqual(crop.getcolors(), [(crop.width*crop.height,expected)])
                    self.assertNotIn('comment',crop.info)

    def test_clear_cards_no_file_access_and_opt_out_uses_original_schema(self):
        for enabled in (False,True):
            response=first(1,False) if enabled else dict(id='1',translation='draft 1')
            with patch.object(reread,'image_bytes') as read,patch.object(local,'emit') as emit, \
                 patch.object(xai,'request_json',return_value=reply([response])) as send:
                xai.run_targets(dict(self.cfg,api_reread=enabled),[card(1)])
                read.assert_not_called()
                send.assert_called_once()
                self.assertEqual('needs_image' in json.dumps(send.call_args.args[2]),enabled)
                self.assertEqual(emit.call_args.args[0]['cards'][0]['translation'],'draft 1')

    def test_folder_image_and_archives_all_use_saved_coordinates(self):
        for ext in ('zip','cbz','epub'):
            path=self.folder/('vol.'+ext)
            with zipfile.ZipFile(path,'w') as z:
                z.writestr('OPS/pages/1.png',page_bytes())
            crop=read_url(reread.selected_images(str(path),[card(1,ref='OPS/pages/1.png')])['1'])
            self.assertEqual(crop.size,(60,80))
        tiny=read_url(reread.selected_images(str(self.folder/'1.png'),[card(1,(10,20,3,3))])['1'])
        self.assertEqual(tiny.size,(32,32))
        self.assertEqual(tiny.getpixel((0,0)),(255,255,255))
        self.assertEqual(tiny.getpixel((16,16)),(0,0,255))

    def test_absent_and_invalid_boxes_never_send_a_whole_page(self):
        group=[target(0),card(1,(0,0,100,100)),card(2,(-1,20,30,40)),card(3,ref='missing.png'),
               card(4,(0,0,0,0)),card(5,(0,1,80,900)),card(6,ref='../1.png')]
        with patch.object(xai,'request_json',return_value=reply([first(t['id']) for t in group])) as send:
            answers,errors=xai.translate_batch(self.cfg,group)
        send.assert_called_once()
        self.assertEqual(len(answers),len(group))
        self.assertFalse(errors)
        for fields in answers.values():
            self.assertNotIn('original',fields)
            self.assertIn('박스 이미지',fields['note'])

    def test_incomplete_duplicate_or_forged_flags_cannot_select_images(self):
        for cards in ([first(1),first('outside')],[first(1),first(1)],[dict(first(1),needs_image='yes')],[]):
            with self.subTest(cards=cards),patch.object(reread,'image_bytes') as read, \
                 patch.object(openai_api,'request_json',return_value=completed(cards)) as send,patch.object(local,'emit') as emit:
                openai_api.run_targets(self.cfg,[card(1)])
                send.assert_called_once()
                read.assert_not_called()
                self.assertEqual(emit.call_args.args[0]['type'],'error')

    def test_failed_image_pass_never_retries_or_applies_drafts(self):
        for failure in (reply([],finish='length'),reply([second(1),second(2)]),reply([]),
                        reply([second(1),second(1)]),reply([dict(second(1),original='?!')]),
                        reply([dict(second(1),translation='')]),reply([dict(second(1,True),note='')]),
                        RemoteError('quota',True)):
            with self.subTest(failure=failure),patch.object(local,'emit') as emit, \
                 patch.object(xai,'request_json',side_effect=[reply([first(1),first(2,False)]),failure]) as send:
                xai.run_targets(self.cfg,[card(1),card(2)])
                self.assertEqual(send.call_count,2)
                events=[c.args[0] for c in emit.call_args_list]
                self.assertEqual([c['id'] for e in events if e['type']=='result' for c in e['cards']],['2'])
                self.assertEqual([e['card'] for e in events if e['type']=='error'],['1'])

    def test_fatal_vision_failure_stops_next_text_batch(self):
        group=[card(i) for i in range(21)]
        screen=reply([first(i,i==0) for i in range(20)])
        with patch.object(xai,'request_json',side_effect=[screen,RemoteError('quota',True)]) as send,patch.object(local,'emit'):
            xai.run_targets(self.cfg,group)
        self.assertEqual(send.call_count,2)

    def test_local_reading_uses_confirmed_original_only(self):
        responses=[reply([first(1),first(2)]),reply([second(1),second(2,True)])]
        with patch.object(xai,'request_json',side_effect=responses),patch.object(local,'emit'), \
             patch('features.translation.reading.reading_with_issues',return_value=('reading',[])) as reading:
            xai.run_targets(self.cfg,[card(i,fields=('translation','reading')) for i in (1,2)])
        self.assertEqual([c.args[0] for c in reading.call_args_list],['new...1','original 2'])


class ImageJobTests(unittest.TestCase):
    setUp=language.LanguageTests.setUp
    add_book=language.LanguageTests.add_book
    payload=language.LanguageTests.payload
    cards=language.LanguageTests.cards
    write=language.LanguageTests.write
    seed=language.LanguageTests.seed
    update=language.LanguageTests.update
    switch=language.LanguageTests.switch

    def prepare(self,engine='openai',**fields):
        self.r.CONFIG=self.base/'config'
        self.r.api_translation_settings(engine).configure(dict(api_key='sk-temporary'))
        (self.source/'1.png').write_bytes(page_bytes())
        self.seed()
        if fields:self.update(**fields)
        return self.cards()[0]

    def run_job(self,engine='openai',result=None,before_reply=None,enabled=True,additional=()):
        manager=self.r.TRANSLATOR
        with patch('translation_jobs.threading.Thread') as launch:
            state=manager.start(dict(book='a',page=0,mode='book',engine=engine,api_reread=enabled,
                                     overwrite=True,fields=['translation']))
        args=launch.call_args.kwargs['args']
        self.assertTrue(state['running'])
        provider,wrap=(openai_api,completed) if engine=='openai' else (xai,reply)
        cid='unchanged-id'
        response=[wrap([first(cid),*additional]),wrap([result if result is not None else second(cid)])] if enabled else [
            wrap([dict(id=cid,translation='plain text')])]
        proc=types.SimpleNamespace(wait=lambda:0,poll=lambda:0)
        data=io.StringIO()
        proc.stdin=types.SimpleNamespace(write=data.write,close=lambda:None)
        def stdout():
            request=json.loads(data.getvalue())
            self.sent=request
            with patch.object(provider,'request_json',side_effect=response) as send,patch.object(local,'emit') as emit:
                provider.run_targets(request['config'],request['targets'])
            self.requests=send.call_count
            if before_reply:before_reply()
            for c in emit.call_args_list:
                yield json.dumps(c.args[0])+'\n'
        proc.stdout=stdout()
        with patch('features.ai_tasks.worker.subprocess.Popen',return_value=proc),patch('urllib.request.build_opener',side_effect=AssertionError('real API')):
            manager.run(*args)
        return manager.status()

    def test_new_translation_auto_corrects_and_undo_restores_existing_card(self):
        original=self.prepare(translation='',original_ocr='raw unchanged')
        state=self.run_job()
        self.assertEqual(state['errors'],[])
        self.assertFalse(state['review_required'])
        self.assertEqual(self.requests,2)
        self.assertEqual(state['completed'],1)
        target=self.sent['targets'][0]
        self.assertEqual(target['region']['ref'],'1.png')
        self.assertNotIn('note',target)
        self.assertNotIn('original_ocr',target)
        new=self.cards()[0]
        self.assertEqual(new['reading'],'')
        for field in ('original_ocr','note','bbox','id','extra'):
            self.assertEqual(new[field],original[field])
        self.assertEqual(new['original'],'new...unchanged-id')
        self.assertEqual(new['translation'],'final unchanged-id')
        raw=self.sidecar.read_text('utf-8')
        for part in ('data:image','sk-temporary','image_source','image_read'):
            self.assertNotIn(part,raw)
        self.assertEqual(json.loads(raw)['pages'][0]['cards'][0]['original'],new['original'])
        with self.r.closing(self.r.db()) as conn,conn:
            self.r.apply_edit_history(conn,'a')
        restored=self.cards()[0]
        for key in ('original','translation','note','original_ocr'):
            self.assertEqual(restored[key],original[key])

    def test_grok_comparison_close_keeps_original_and_approval_updates_both(self):
        original=self.prepare('xai')
        manager=self.r.TRANSLATOR
        state=self.run_job('xai')
        self.assertFalse(state['errors'])
        self.assertTrue(state['review_required'])
        proposal=manager.proposals('a')[0]
        self.assertEqual(proposal['before']['original'],original['original'])
        self.assertEqual(proposal['after']['original'],'new...unchanged-id')
        self.assertEqual(self.cards()[0],original)
        manager.finalize('a',state['id'])
        self.assertEqual(self.cards()[0],original)
        self.run_job('xai')
        pid=manager.proposals('a')[0]['id']
        self.assertEqual(manager.review(dict(action='approve',book='a',ids=[pid]))['applied'],1)
        new=self.cards()[0]
        self.assertEqual((new['original'],new['original_ocr'],new['translation']),('new...unchanged-id',original['original'],'final unchanged-id'))

    def test_mixed_page_undo_only_reverts_image_correction(self):
        old=self.prepare(translation='')
        other=dict(old,id='clear',original='clear source',order=3,bbox=[50,30,40,40])
        with self.r.closing(self.r.db()) as conn,conn:
            conn.execute("update cards set body=? where book='a' and page=0",(json.dumps([old,other]),))
        state=self.run_job(additional=[first('clear',False)])
        self.assertFalse(state['errors'])
        self.assertEqual(self.cards()[1]['translation'],'draft clear')
        with self.r.closing(self.r.db()) as conn,conn:
            self.r.apply_edit_history(conn,'a')
        corrected,ordinary=self.cards()
        self.assertEqual((corrected['original'],corrected['translation']),(old['original'],''))
        self.assertEqual(ordinary['translation'],'draft clear')

    def test_uncertain_preserves_original_and_overwrite_keeps_only_fresh_note(self):
        old=self.prepare(translation='')
        for n in range(2):
            state=self.run_job(result=second('unchanged-id',True))
            self.assertFalse(state['errors'])
            if n:
                pid=self.r.TRANSLATOR.proposals('a')[0]['id']
                self.r.TRANSLATOR.review(dict(book='a',ids=[pid],action='approve'))
            new=self.cards()[0]
            self.assertEqual(new['original'],old['original'])
            self.assertEqual(new['note'],('' if n else 'keep\n')+'[재판독 추정] unclear text, reason')
            self.assertEqual(new['translation'],'final unchanged-id')

    def test_unreadable_keeps_existing_text_and_supplies_only_a_note(self):
        old=self.prepare(translation='')
        state=self.run_job(result=dict(second('unchanged-id',True),translation=''))
        self.assertEqual(len(state['errors']),1)
        self.assertEqual(state['completed'],1)
        new=self.cards()[0]
        self.assertEqual((new['original'],new['translation']),(old['original'],''))
        self.assertEqual(new['note'],'keep\n[판독 불가] unclear text, reason')

    def test_moved_box_conflict_is_protected_on_auto_apply_and_recovery(self):
        old=self.prepare(translation='')
        state=self.run_job(before_reply=lambda:self.update(bbox=[20,20,30,40]))
        self.assertTrue(state['errors'])
        self.r.TRANSLATOR.finalize('a',state['id'])
        new=self.cards()[0]
        self.assertEqual((new['original'],new['translation'],new['bbox']),(old['original'],'',[20,20,30,40]))

    def test_text_only_excludes_page_data(self):
        self.prepare(translation='')
        state=self.run_job(enabled=False)
        self.assertFalse(state['errors'])
        self.assertEqual(self.requests,1)
        self.assertNotIn('image_source',self.sent['config'])
        self.assertNotIn('region',self.sent['targets'][0])
        self.assertEqual(self.cards()[0]['translation'],'plain text')


if __name__=='__main__':
    unittest.main()
