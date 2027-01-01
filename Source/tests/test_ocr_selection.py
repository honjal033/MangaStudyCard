"""Selected-region OCR checks; temporary cards and a fake engine only."""
from support import SOURCE, create_test_app
import io
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from PIL import Image
from ocr_jobs import OcrJobs
from ocr_worker import extract_selected_region
from features.ocr import ai

class SelectedOcrTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.exports=[];self.history=[]
        self.db=lambda:sqlite3.connect(self.root/'test.sqlite')
        self.reader=SimpleNamespace(db=self.db,closing=closing,APP=self.root,ROOT=self.root,DATA=self.root,
            book_languages=lambda conn,book:dict(source_language='ja'),
            export_book=lambda book:self.exports.append(book),
            remember_edit=lambda conn,book,page,old,new:self.history.append((book,page,old,json.loads(json.dumps(new)))))
        with closing(self.db()) as conn,conn:
            conn.executescript('create table books(id text,source text,refs text); create table cards(book text,page integer,body text,primary key(book,page)); create table ocr_completed(book text,page integer,primary key(book,page));')
            conn.execute('insert into books values(?,?,?)',('book','source',json.dumps(['a.png','b.png'])))
            for page,ids in [(0,['a','other']),(1,['b'])]:
                cards=[dict(id=cid,original='old '+cid,reading='발음',translation='번역',note='메모',bbox=[10,20,30,40],iw=100,ih=200,order=i,extra={'keep':True}) for i,cid in enumerate(ids)]
                conn.execute('insert into cards values(?,?,?)',('book',page,json.dumps(cards)))
                conn.execute('insert into ocr_completed values(?,?)',('book',page))
        self.jobs=OcrJobs(self.reader)
    def start(self,ids=None):
        with patch('ocr_jobs.threading.Thread') as thread:
            state=self.jobs.start(dict(book='book',page=0,mode='cards',cards=['b','a','a'] if ids is None else ids))
            return state,thread.call_args.kwargs['args'][1]
    def get(self,page=0):
        with closing(self.db()) as conn:return json.loads(conn.execute('select body from cards where book=? and page=?',('book',page)).fetchone()[0])
    def update(self,page,cards):
        with closing(self.db()) as conn,conn:conn.execute('update cards set body=? where book=? and page=?',(json.dumps(cards),'book',page))
    def event(self,task,text='source:changed'):
        return dict(type='page',page=task['page'],card=task['card'],width=200,height=400,cards=[dict(text=text,bbox=task['bbox'])])
    def test_multiselection_updates_only_source_and_preserves_ids(self):
        before=[self.get(0),self.get(1)];state,request=self.start()
        self.assertEqual(state['total'],2);self.assertEqual(state['skipped'],0)
        self.assertEqual([p['card'] for p in request['pages']],['a','b'])
        for task in request['pages']:self.jobs.commit('book',request,self.event(task))
        for page,index in [(0,0),(1,0)]:
            card=self.get(page)[index];old=before[page][index]
            self.assertEqual(card['original'],'source...changed');self.assertEqual(card['original_ocr'],'source:changed')
            for key in old:
                if key!='original':self.assertEqual(card[key],old[key])
        self.assertEqual(self.get(0)[1],before[0][1]);self.assertEqual(len(self.history),2)
        self.assertEqual(len(self.get(0))+len(self.get(1)),3)
    def test_result_ids_follow_successful_replacement_and_cancel(self):
        _,request=self.start_mode('cards',cards=['a'])
        event=self.event(request['pages'][0])
        proc=SimpleNamespace(stdin=io.StringIO(),stdout=io.StringIO(json.dumps(event)+'\n'),poll=lambda:0,wait=lambda:0,terminate=lambda:None)
        with patch('features.ai_tasks.worker.subprocess.Popen',return_value=proc):self.jobs.run('book',request)
        result=self.jobs.status();new_id=self.get(0)[0]['id']
        self.assertNotEqual(new_id,'a');self.assertEqual(result['result_cards'],[new_id]);self.assertFalse(result['cancelled'])
        self.jobs.cancel();self.assertTrue(self.jobs.status()['cancelled'])

    def test_missing_or_invalid_cards_do_not_start(self):
        for ids in ([],['missing'],['a','missing'],[None]):
            with self.assertRaises(ValueError):self.start(ids)
        cards=self.get();cards[0]['bbox']=[float('nan'),0,10,10];self.update(0,cards)
        with self.assertRaises(ValueError):self.start(['a'])
        self.assertFalse(self.jobs.status()['running']);self.assertFalse(self.exports)
    def test_stale_results_do_not_overwrite_or_resurrect(self):
        _,request=self.start();task=request['pages'][0]
        old=self.get();changed=json.loads(json.dumps(old));changed[0]['original']='user edit';self.update(0,changed)
        with self.assertRaises(ValueError):self.jobs.commit('book',request,self.event(task))
        self.assertEqual(self.get(),changed)
        self.update(0,old[1:])
        with self.assertRaises(ValueError):self.jobs.commit('book',request,self.event(task))
        self.assertEqual(self.get(),old[1:]);self.assertFalse(self.exports)
    def test_translation_edits_preserved_and_empty_ocr_does_not_erase(self):
        _,request=self.start();task=request['pages'][0]
        cards=self.get();cards[0]['translation']='manual edit';self.update(0,cards)
        for text in ('', '!! ... ?'):
            with self.assertRaises(ValueError):self.jobs.commit('book',request,self.event(task,text))
            self.assertEqual(self.get(),cards)
        self.jobs.commit('book',request,self.event(task,'new source'))
        self.assertEqual(self.get()[0]['translation'],'manual edit')
    def test_saved_coordinates_scale_to_source_image(self):
        image=Image.new('RGB',(200,400));crops=[]
        def engine(crop):crops.append(crop.size);return ' text '
        self.assertEqual(extract_selected_region(engine,image,dict(bbox=[10,20,30,40],iw=100,ih=200)),'text')
        self.assertEqual(crops,[(60,80)])
    def test_failed_card_does_not_abort_other_selected_cards(self):
        _,request=self.start();cards=self.get();cards[0]['bbox'][0]+=1;self.update(0,cards)
        events=[self.event(task) for task in request['pages']]
        proc=SimpleNamespace(stdin=io.StringIO(),stdout=io.StringIO(''.join(json.dumps(e)+'\n' for e in events)),poll=lambda:0,wait=lambda:0,terminate=lambda:None)
        with patch('features.ai_tasks.worker.subprocess.Popen',return_value=proc):self.jobs.run('book',request)
        state=self.jobs.status();self.assertFalse(state['running']);self.assertEqual(state['completed'],2);self.assertEqual(len(state['errors']),1)
        self.assertEqual(self.get()[0]['original'],'old a');self.assertEqual(self.get(1)[0]['original'],'source...changed')

    def start_mode(self,mode,existing='replace',**args):
        with patch('ocr_jobs.threading.Thread') as thread:
            state=self.jobs.start(dict(book='book',page=0,mode=mode,existing=existing,**args))
            request=thread.call_args.kwargs['args'][1] if thread.called else None
            return state,request
    def test_vision_coordinates_and_invalid_response(self):
        image=Image.new('RGB',(800,1200))
        row=dict(text='line 1\nline 2',left=100,top=200,right=350,bottom=500)
        result=ai.extract(image,{},'page',None,lambda page:dict(cards=[row]))
        self.assertEqual(result,[dict(text='line 1 line 2',bbox=[80,240,200,360])])
        for bad in [dict(row,right=1001),dict(row,text=''),dict(row,top=600)]:
            with self.assertRaises(ValueError):
                ai.extract(image,{},'page',None,lambda page:dict(cards=[row,bad]))

    def test_automatic_boxes_skip_sound_effects_only(self):
        prompt,schema=ai.instructions(False)
        self.assertIn('효과음',prompt)
        self.assertIn('kind',schema['properties']['cards']['items']['required'])
        self.assertNotIn('kind',ai.instructions(True)[1]['properties']['cards']['items']['required'])
        image=Image.new('RGB',(500,800))
        effect=dict(kind='sound_effect',text='ドン',left=20,top=30,right=120,bottom=80)
        dialogue=dict(effect,kind='dialogue',text='ドンって聞こえた？',top=100,bottom=300)
        narration=dict(effect,kind='narration',text='翌朝',top=400,bottom=460)
        for mode in ('page','range','book','cardless'):
            result=ai.extract(image,{},mode,None,lambda _:dict(cards=[effect,dialogue,narration]))
            self.assertEqual([item['text'] for item in result],[dialogue['text'],narration['text']])
        meta={}
        self.assertEqual(ai.extract(image,{},'page',None,lambda _:dict(cards=[effect],source_language='ja'),meta),[])
        self.assertEqual(meta,{})
        manual=ai.extract(image,{},'region',[10,10,60,50],lambda _:dict(cards=[dict(text='ドン')]))
        self.assertEqual(manual[0]['text'],'ドン')

    def test_standalone_numbers_only_skipped_in_automatic_boxes(self):
        image=Image.new('RGB',(500,800))
        def row(text):
            return dict(kind='narration',text=text,left=10,top=10,right=200,bottom=200)
        numbers=[row(s) for s in ('7','123','０３',' 1 2\n3 ')]
        for mode in ('page','range','book','cardless'):
            meta={}
            self.assertEqual(ai.extract(image,{},mode,None,lambda _:dict(cards=numbers,source_language='ja'),meta),[])
            self.assertEqual(meta,{})
            kept=ai.extract(image,{},mode,None,lambda _:dict(cards=numbers+[row('3分'),row('12시야')]))
            self.assertEqual([c['text'] for c in kept],['3分','12시야'])
        manual=ai.extract(image,{},'region',[10,10,60,50],lambda _:dict(cards=[dict(text='123')]))
        self.assertEqual(manual[0]['text'],'123')

    def test_vision_only_sends_crop_and_no_card_text(self):
        from features.translation.providers import openai_api,xai
        import base64
        task=dict(bbox=[10,20,30,40],iw=100,ih=200,original='PRIVATE',note='NOTE')
        for engine,module in [('openai',openai_api),('xai',xai)]:
            with patch.object(module,'send_request',return_value=dict(cards=[dict(text='hello')])) as call:
                with ai.session(dict(transport=engine),True) as send:
                    result=ai.extract(Image.new('RGB',(200,400)),task,'cards',None,send)
            self.assertEqual(result,[dict(text='hello',bbox=task['bbox'])])
            call.assert_called_once()
            payload=call.call_args.args
            self.assertNotIn('PRIVATE',str(payload));self.assertNotIn('NOTE',str(payload))
            data=base64.b64decode(payload[2][0][1].split(',')[1])
            self.assertEqual(Image.open(io.BytesIO(data)).size,(60,80))

    def test_vision_selected_engine(self):
        self.reader.TRANSLATOR=SimpleNamespace(cli_config=lambda args:dict(transport=args['engine']))
        with self.assertRaises(ValueError):self.start_mode('page',ocr_model='ai',engine='local')
        _,request=self.start_mode('page',ocr_model='ai',engine='codex')
        self.assertEqual(request['vision'],{'transport':'codex'})
        self.assertFalse(request['detect_source'])
        self.update(0,[])
        for mode in ['cardless','book','page']:
            self.jobs=OcrJobs(self.reader)
            _,request=self.start_mode(mode,ocr_model='ai',engine='codex')
            self.assertTrue(request['detect_source'])
        self.jobs=OcrJobs(self.reader)
        _,request=self.start_mode('region',bbox=[0,0,40,40],ocr_model='ai',engine='codex')
        self.assertFalse(request['detect_source'])

    def test_cardless_vision_language(self):
        from contextlib import nullcontext
        from features.ocr import worker
        app=create_test_app()
        app.DATA=self.root/'data';app.EXPORT=self.root/'export'
        app.initialize_reader()
        folder=self.root/'comic'
        folder.mkdir()
        refs=['1.png','2.png','3.png']
        for ref in refs:
            Image.new('RGB',(100,200)).save(folder/ref)
        with closing(app.db()) as conn,conn:
            conn.execute('insert into books values(?,?,?,?,?)',('comic',str(folder),json.dumps(refs),0,'split'))
        jobs=OcrJobs(app)
        with patch('features.ocr.ai.configuration',return_value={'transport':'codex'}),patch('threading.Thread') as thread:
            jobs.start(dict(book='comic',page=0,mode='cardless',ocr_model='ai',engine='codex',vision_translate=True))
            request=thread.call_args.kwargs['args'][1]
        events=[]
        languages=iter(['ja','en','eng'])
        def send(image):
            return dict(source_language=next(languages),cards=[dict(text='Hello',translation='안녕',note='',left=10,top=10,right=800,bottom=900)])
        with patch.object(ai,'session',return_value=nullcontext(send)) as session,patch.object(worker,'emit',side_effect=events.append):
            worker.vision_pages(request)
        session.assert_called_once_with({'transport':'codex'},False,True,request['vision_translation'])
        for event in events:
            if event['type']=='language':jobs.select_source('comic',request,event)
            if event['type']=='page':jobs.commit('comic',request,event)
        with closing(app.db()) as conn:
            meta=app.book_languages(conn,'comic')
            self.assertEqual((meta['source_language'],meta['target_language']),('en','ko'))
            self.assertEqual(jobs.status()['language_revision'],meta['language_revision'])
            data=json.loads(app.card_storage().path(conn,'comic').read_bytes())
        self.assertEqual(data['source_language'],'en')
        self.assertEqual([app._language_module.bank(p['cards'][0],data)['en']['original'] for p in data['pages']],['Hello']*3)
        self.assertEqual([p['cards'][0]['translation'] for p in data['pages']],['안녕']*3)
        self.assertIsNone(ai.dominant_source([dict(source_language='en'),dict(source_language='ja')]))

    def test_batch_vision_keeps_model_for_each_book(self):
        from features.ai_tasks.jobs import BatchJobs
        requests=[]
        engine=SimpleNamespace(start=lambda request: requests.append(request) or dict(running=False))
        for choice in [dict(engine='openai',api_model='gpt-6.1-terra'),dict(engine='grok',grok_executable='portable.exe')]:
            requests.clear()
            jobs=BatchJobs(engine,engine)
            jobs.run(['ocr'],[('a','A'),('b','B')],translation_options=choice,ocr_model='ai')
            self.assertEqual([r['book'] for r in requests],['a','b'])
            for request in requests:
                self.assertEqual(request['ocr_model'],'ai')
                self.assertEqual({k:request[k] for k in choice},choice)

    def test_batch_combined_vision_has_one_stage_per_book(self):
        from features.ai_tasks.jobs import BatchJobs
        ocr = SimpleNamespace(status=lambda: dict(running=False))
        translator = SimpleNamespace(status=ocr.status)
        jobs = BatchJobs(ocr,translator)
        with patch('features.ai_tasks.jobs.threading.Thread') as thread:
            state=jobs.start(['ocr','translation'],[('a','A'),('b','B')],fields=['translation'],
                             translation_options=dict(engine='openai',api_model='gpt-6.1-terra'),ocr_model='ai')
        self.assertEqual((state['modes'],state['total']),(['ocr'],2))
        options=thread.call_args.kwargs['args'][4]
        self.assertTrue(options['vision_translate'])
        self.assertEqual(options['api_model'],'gpt-6.1-terra')

    def test_vision_cli_uses_one_image_without_translation(self):
        from features.translation.providers import codex_cli,grok_cli
        for engine,module in [('codex',codex_cli),('grok',grok_cli)]:
            with patch.object(module.subprocess,'Popen') as launch,patch.object(module,'process_lifetime'):
                process=launch.return_value.__enter__.return_value
                process.returncode=0
                def respond(*args,**kwargs):
                    cmd=launch.call_args.args[0]
                    with Image.open(cmd[cmd.index('--image')+1]) as image:
                        self.assertEqual(image.size,(30,40))
                    result=json.dumps(dict(cards=[dict(text='HELLO')]))
                    if engine=='codex':
                        schema=json.loads(Path(cmd[cmd.index('--output-schema')+1]).read_text('utf8'))
                        self.assertEqual(schema['properties']['cards']['items']['required'],['text'])
                        Path(cmd[cmd.index('--output-last-message')+1]).write_text(result,'utf8')
                    return json.dumps(dict(stopReason='end_turn',text=result)),''
                process.communicate.side_effect=respond
                with ai.session(dict(transport=engine,executable=engine),True) as send:
                    cards=ai.extract(Image.new('RGB',(200,300)),{},'region',[5,5,30,40],send)
                self.assertEqual(cards,[dict(text='HELLO',bbox=[5,5,30,40])])
                launch.assert_called_once()
                self.assertFalse(Path(launch.call_args.kwargs['cwd']).exists())

    def test_ocr_model_follows_source_language_and_accepts_an_override(self):
        self.reader.book_languages=lambda conn,book:dict(source_language='en')
        _,request=self.start_mode('page')
        self.assertEqual(request['ocr_model'],'en')
        self.jobs=OcrJobs(self.reader)
        _,request=self.start_mode('cards',cards=['a'],ocr_model='ja')
        self.assertEqual(request['ocr_model'],'ja')
        self.jobs=OcrJobs(self.reader)
        with self.assertRaisesRegex(ValueError,'OCR 모델'):
            self.start_mode('page',ocr_model='missing')
    def test_replace_page_changes_only_target_after_success(self):
        before0,before1=self.get(0),self.get(1)
        state,request=self.start_mode('page')
        self.assertEqual(state['total'],1);self.assertEqual(self.get(0),before0)
        event=dict(page=0,width=100,height=200,cards=[dict(text='new source',bbox=[1,2,30,40])])
        self.jobs.commit('book',request,event)
        cards=self.get(0);self.assertEqual(len(cards),1);self.assertNotIn(cards[0]['id'],['a','other'])
        self.assertEqual(cards[0]['reading'],'');self.assertEqual(cards[0]['translation'],'');self.assertEqual(cards[0]['note'],'')
        self.assertEqual(self.get(1),before1);self.assertEqual(self.history[0][2],before0)
    def test_current_spread_extracts_both_visible_pages(self):
        with closing(self.db()) as conn,conn:
            conn.execute('update books set refs=?',(json.dumps(['a.png','b.png','c.png']),))
        state,request=self.start_mode('page',include_next_page=True)
        self.assertEqual(state['total'],2)
        self.assertEqual([(task['page'],task['ref']) for task in request['pages']],[(0,'a.png'),(1,'b.png')])
    def test_keep_page_retains_originals_and_skips_existing_regions(self):
        before=self.get(0);_,request=self.start_mode('page','keep')
        event=dict(page=0,width=100,height=200,cards=[dict(text='overlap',bbox=[10,20,30,40]),dict(text='new source',bbox=[65,100,20,30])])
        self.jobs.commit('book',request,event)
        cards=self.get(0);self.assertEqual(cards[:2],before);self.assertEqual(len(cards),3);self.assertEqual(cards[-1]['original'],'new source')
    def test_replace_failure_and_concurrent_edits_preserve_cards(self):
        before=self.get(0);_,request=self.start_mode('page')
        with self.assertRaises(ValueError):self.jobs.commit('book',request,dict(page=0,width=100,height=200,cards=[]))
        self.assertEqual(self.get(0),before)
        before[0]['note']='user edit';self.update(0,before)
        with self.assertRaises(ValueError):self.jobs.commit('book',request,dict(page=0,width=100,height=200,cards=[dict(text='new',bbox=[1,2,30,40])]))
        self.assertEqual(self.get(0),before);self.assertFalse(self.exports)
    def test_selected_replace_preserves_other_cards_and_order(self):
        before=self.get(0);_,request=self.start_mode('cards',cards=['a'])
        self.jobs.commit('book',request,self.event(request['pages'][0]))
        cards=self.get(0);self.assertEqual(cards[1],before[1]);self.assertEqual(cards[0]['order'],before[0]['order'])
        self.assertNotEqual(cards[0]['id'],'a');self.assertEqual(cards[0]['bbox'],before[0]['bbox']);self.assertEqual(cards[0]['translation'],'')
    def test_empty_scope_finds_only_blank_cards_with_boxes_across_book(self):
        cards=self.get(0);cards[1]['original']='  ';cards.append(dict(id='text-only',original=''));self.update(0,cards)
        next_cards=self.get(1);next_cards[0]['original']='';self.update(1,next_cards)
        state,request=self.start_mode('empty','keep')
        self.assertEqual(state['total'],2);self.assertEqual(request['mode'],'cards')
        self.assertEqual([p['card'] for p in request['pages']],['other','b'])
        for task in request['pages']:self.jobs.commit('book',request,self.event(task))
        self.assertEqual(self.get(0)[0],cards[0]);self.assertEqual(self.get(0)[-1],cards[-1]);self.assertEqual(self.get(1)[0]['translation'],'번역')
    def test_empty_scope_no_targets_never_launches_model(self):
        state,request=self.start_mode('empty');self.assertFalse(state['running']);self.assertEqual(state['total'],0);self.assertIsNone(request)

    def test_cardless_pages_include_missing_and_empty_rows_and_recheck_at_commit(self):
        cards=self.get(0)
        cards[0]['original']=''
        self.update(0,cards)
        state,request=self.start_mode('cardless')
        self.assertIsNone(request);self.assertEqual(state['skipped'],2)
        self.update(1,[])
        with closing(self.db()) as conn,conn:
            conn.execute('update books set refs=?',(json.dumps(['a','b','c']),))
        state,request=self.start_mode('cardless')
        self.assertEqual([task['page'] for task in request['pages']],[1,2])
        self.assertEqual((state['total'],state['skipped']),(2,1))
        event=dict(page=1,width=100,height=200,cards=[dict(text='new',bbox=[1,2,30,40])])
        self.update(1,[dict(id='manual',original='user')])
        self.assertEqual(self.jobs.commit('book',request,event),[])
        self.assertEqual(self.get(1),[dict(id='manual',original='user')])
        ids=self.jobs.commit('book',request,dict(event,page=2))
        self.assertEqual(ids,[self.get(2)[0]['id']]);self.assertEqual(self.get(0),cards)

    def test_range_uses_inclusive_page_numbers(self):
        with closing(self.db()) as conn,conn:
            conn.execute('update books set refs=?',(json.dumps(['a','b','c','d']),))
        for first,last in ((0,2),(3,2),(1,5),(True,2),('1',2)):
            with self.assertRaises(ValueError):self.start_mode('range',first_page=first,last_page=last)
        _,request=self.start_mode('range',first_page=2,last_page=3,include_next_page=True)
        self.assertEqual([task['page'] for task in request['pages']],[1,2])
    def test_resume_only_unfinished_ocr_pages(self):
        from features.ai_tasks import resume
        state,_=self.start_mode('book')
        resume.complete(self.jobs.reader,state['id'],{0})
        self.jobs.state['running']=False
        _,request=self.start_mode('book',resume_job=state['id'])
        self.assertEqual([item['page'] for item in request['pages']],[1])
    def test_book_replace_captures_all_pages_and_region_stays_scoped(self):
        state,request=self.start_mode('book');self.assertEqual([p['page'] for p in request['pages']],[0,1]);self.assertEqual(state['total'],2)
        self.jobs.state['running']=False
        cards=self.get(0);cards[1]['bbox']=[70,130,20,40];self.update(0,cards)
        _,request=self.start_mode('region',bbox=[0,0,50,80])
        self.jobs.commit('book',request,dict(page=0,width=100,height=200,cards=[dict(text='new',bbox=[0,0,50,80])]))
        saved=self.get(0);self.assertIn(cards[1],saved);self.assertNotIn(cards[0],saved)

class OptionalLibrariesTests(unittest.TestCase):
    def test_configured_dna_skips_duplicate_and_only_offers_missing_engine(self):
        from features.ai_tasks import model_install as install
        catalog = next(item for item in install.FILES if item['group'] == 'dna')
        with tempfile.TemporaryDirectory() as temp, patch.dict(catalog, size=3):
            root = Path(temp)
            model = root / Path(install.DNA).name
            server = root / 'llama-server.exe'
            model.write_bytes(b'abc')
            server.touch()
            config = dict(model=str(model), executable=str(server), model_folder=str(root))
            installer = install.Installer(root, lambda: config)
            state = installer.status()
            self.assertTrue(state['external_dna'] and state['dna_active'])
            self.assertEqual((state['sizes']['dna'], state['server'], state['dna']), (0, str(server), str(model)))
            with patch.object(install.threading, 'Thread') as worker:
                installer.start('dna')
                worker.assert_not_called()
                server.unlink()
                self.assertGreater(installer.status()['sizes']['dna'], 0)
                installer.start('dna')
                self.assertEqual([i['group'] for i in worker.call_args.kwargs['args'][0]], ['engine'])
            model.write_bytes(b'a')
            self.assertFalse(installer.status().get('external_dna'))

    def test_compact_install_and_relocate(self):
        from features.ai_tasks.model_install import FILES, Installer, target, dictionary_dir
        from features.translation.jobs import TranslationJobs
        from core.worker_runtime import WorkerRuntime
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve() / 'old'
            system = base / 'System'
            system.mkdir(parents=True)
            (system/'App.zip').touch()
            models = base/'Models'
            paths = WorkerRuntime(system)
            for item in FILES:
                self.assertTrue(target(system,item).is_relative_to(models))
            self.assertEqual(paths.ocr_folder('ja'), models/'OCR/ja')
            self.assertEqual(paths.ocr_folder('en'), models/'OCR/en')
            self.assertEqual(paths.ocr_environment()['XDG_CACHE_HOME'], str(models/'OCR/shared'))
            self.assertEqual(paths.ocr, models/'OCR/Runtime')
            self.assertEqual(dictionary_dir(system), models/'Dictionaries/unidic_lite')
            self.assertFalse(models.exists())
            state = Installer(system).status()
            for key in ('server','dna'):
                path = Path(state[key])
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
            def jobs(root):
                return TranslationJobs(SimpleNamespace(APP=root, CONFIG=root/'Configs'))
            job = jobs(system)
            config = job.settings()
            self.assertEqual(config['model'], state['dna'])
            self.assertEqual(config['executable'], state['server'])
            self.assertEqual(Path(config['model_folder']),models/'Translation')
            job.configure(config)
            self.assertNotIn(str(base), job.config_path.read_text('utf8'))
            moved = base.rename(base.parent/'new')
            settings = jobs(moved/'System').settings()
            self.assertTrue(Path(settings['executable']).is_file())
            self.assertTrue(Path(settings['model']).is_file())


    def test_language_packs_share_libraries_and_skip_them_for_translation(self):
        from features.ai_tasks.model_install import needed
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def groups(model):
                return {i['group'] for i in needed(root, model)}
            self.assertEqual(groups('en'), {'en', 'shared', 'runtime', 'libraries'})
            self.assertEqual(groups('dna'), {'dna', 'engine'})
            self.assertEqual(groups('unidic'), {'unidic'})
            for folder in ('Libraries', 'Optional'):
                mark = root / 'Runtime/OCR' / folder / '.complete'
                mark.parent.mkdir(parents=True)
                mark.touch()
            self.assertEqual(groups('ja'), {'ja', 'shared'})
            self.assertEqual(groups('en'), {'en', 'shared'})

    def test_library_group_not_published_on_failed_download(self):
        from features.ai_tasks.model_install import Installer
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            installer = Installer(root)
            items = [dict(group='libraries', path='one.whl'), dict(group='libraries', path='two.whl')]
            with patch.object(installer, 'download', side_effect=['first', ValueError('invalid')]), \
                    patch('features.ai_tasks.model_install.extract_library') as extract:
                installer.run(items, 'en')
                extract.assert_called_once()
            self.assertFalse((root/'Runtime/OCR/Libraries').exists())
            self.assertIn('invalid', installer.status()['message'])


if __name__=='__main__':unittest.main()
