"""Language round trips, bulk removal, concurrency and routing, with isolated files/DBs."""
from support import SOURCE, create_test_app
import copy
import json
import threading
import unittest
import urllib.request
from contextlib import closing
from http.server import HTTPServer
from unittest.mock import patch
import test_sidecar_storage as sidecar
import translation_worker

class LanguageTests(unittest.TestCase):
    setUp=sidecar.SidecarTests.setUp
    add_book=sidecar.SidecarTests.add_book
    payload=sidecar.SidecarTests.payload
    cards=sidecar.SidecarTests.cards
    write=sidecar.SidecarTests.write

    def seed(self):
        data=self.payload('KO');c=data['pages'][0]['cards'][0]
        c.update(bbox=[10,20,30,40],iw=100,ih=100)
        self.sidecar=self.source/'01.mscd';self.write(self.sidecar,data)
        self.r.prepare_book('a');return copy.deepcopy(c)
    def switch(self,source='ja',target='en',**args):
        with closing(self.r.db()) as c,c:
            return self.r._language_module.change(c,'a',dict(source_language=source,target_language=target,**args))
    def update(self,**fields):
        with closing(self.r.db()) as c,c:
            previous=self.cards();cards=copy.deepcopy(previous);cards[0].update(fields)
            cards=[self.r._language_module.sync(card,self.r.book_languages(c,'a')) for card in cards]
            self.r.remember_edit(c,'a',0,previous,cards)
            c.execute('update cards set body=? where book=?',(json.dumps(cards),'a'))
    def endpoint(self):
        server=HTTPServer(('127.0.0.1',0),self.r.Handler)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.server_close);self.addCleanup(server.shutdown)
        def call(route,**args):
            req=urllib.request.Request(f'http://127.0.0.1:{server.server_port}/'+route,data=json.dumps(dict(book='a',**args)).encode(),headers={'X-Reader':self.r.TOKEN})
            try:
                with urllib.request.urlopen(req) as result:return result.status,json.load(result)
            except urllib.error.HTTPError as e:return e.code,e.read().decode()
        return call
    def test_language_options_default_sort_persistence_and_removal(self):
        self.seed();self.switch();self.update(translation='English');before=self.cards();call=self.endpoint()
        status,result=call('ui-settings');self.assertEqual(status,200)
        defaults=result['card_language_options']
        self.assertEqual(defaults,[dict(code='ja',name='일본어',source=True,target=False),dict(code='ko',name='한국어',source=False,target=True)])
        with closing(self.r.db()) as c:self.assertIsNone(c.execute("select value from ui_settings where key='card_language_options'").fetchone())
        options=list(reversed(defaults))+[dict(code='en',name=' 영어 ',source=True,target=True)]
        status,result=call('ui-settings',card_language_options=options);self.assertEqual(status,200)
        expected=[dict(code='en',name='영어',source=True,target=True)]+defaults
        self.assertEqual(result['card_language_options'],expected)
        self.assertEqual(call('ui-settings')[1]['card_language_options'],expected)
        self.assertEqual(self.cards(),before)
        status,result=call('ui-settings',card_language_options=[]);self.assertEqual(status,200)
        self.assertEqual(result['card_language_options'],[]);self.assertEqual(call('ui-settings')[1]['card_language_options'],[])
        self.assertEqual(self.cards(),before)
    def test_language_options_invalid_are_atomic(self):
        call=self.endpoint();valid=[dict(code='ja',name='일본어',source=True,target=False)]
        self.assertEqual(call('ui-settings',card_language_options=valid)[0],200)
        invalid=[None,{},[None],valid*2,[dict(valid[0],code='zz')],[dict(valid[0],name='')],[dict(valid[0],source=1)],[dict(valid[0],target='yes')]]
        for value in invalid:
            with self.subTest(value=value):
                self.assertEqual(call('ui-settings',card_language_options=value)[0],400)
                self.assertEqual(call('ui-settings')[1]['card_language_options'],valid)
    def test_embedded_codes_autonames_aliases_and_rejection(self):
        self.seed();before=self.cards();call=self.endpoint()
        status,catalog=call('language-codes');self.assertEqual(status,200)
        self.assertGreater(len(catalog['names']),450);self.assertEqual(catalog['names']['ko'],'한국어')
        status,result=call('ui-settings',card_language_options=[dict(code='ENG',name='wrong name',source=True,target=False)])
        self.assertEqual(status,200);self.assertEqual(result['card_language_options'],[dict(code='en',name='영어',source=True,target=False)])
        for code in ('zz','zzz','e!n','jp','qaa','und'):
            self.assertEqual(call('ui-settings',card_language_options=[dict(code=code,name='fake',source=True,target=True)])[0],400)
            status,error=call('card-languages',action='select',source_language=code,target_language='ko',language_revision=0)
            self.assertEqual(status,400)
        self.assertEqual(self.cards(),before)
        duplicate=[dict(code=code,name='English',source=True,target=False) for code in ('en','eng')]
        self.assertEqual(call('ui-settings',card_language_options=duplicate)[0],400)
    def test_existing_pair_reading_wins_over_old_shared_reading(self):
        m=self.r._language_module;meta=dict(source_language='ja',target_language='en')
        card=dict(id='old',original='source',reading='shared',language_data={'ja':{'reading':'shared','translations':{'ko':{'reading':'specific'}}}})
        result=m.sync(card,meta,legacy=True)
        self.assertEqual(result['language_data']['ja']['translations']['ko']['reading'],'specific')
        self.assertEqual(result['reading'],'')
        card.pop('reading');card['language_data']['ja']['translations'].clear()
        self.assertEqual(m.sync(card,meta,legacy=True)['language_data']['ja']['translations']['ko']['reading'],'shared')
    def test_legacy_shared_reading_migrates_to_ja_ko_and_saves(self):
        self.seed();self.switch()
        with closing(self.r.db()) as c,c:
            cards=self.cards();card=cards[0];card['reading']='legacy hangul'
            card['language_data']['ja']['reading']='legacy hangul'
            card['language_data']['ja']['translations']['ko'].pop('reading',None)
            c.execute('update cards set body=?',(json.dumps(cards),))
        self.r.export_book('a');self.r._prepared_books.clear();self.r.prepare_book('a')
        card=self.cards()[0];self.assertEqual(card['reading'],'');self.assertNotIn('reading',card['language_data']['ja'])
        self.assertEqual(card['language_data']['ja']['translations']['ko']['reading'],'legacy hangul')
        self.r.export_book('a');stored=json.loads(self.sidecar.read_text('utf-8'))['pages'][0]['cards'][0]
        self.assertEqual(stored['language_data']['ja']['translations']['ko']['reading'],'legacy hangul')
        self.switch(target='ko');self.assertEqual(self.cards()[0]['reading'],'legacy hangul')
        self.switch(target='en');self.update(reading='roman reading');self.switch(target='ko')
        self.assertEqual(self.cards()[0]['reading'],'legacy hangul')
        self.switch(target='en');self.assertEqual(self.cards()[0]['reading'],'roman reading')
    def test_pair_reading_deletion_counts_and_no_resurrection(self):
        self.seed();self.switch();self.update(translation='English')
        with closing(self.r.db()) as c:
            counts=self.r._language_module.counts(c,'a')['counts']['ja']
            self.assertNotIn('reading',counts);self.assertEqual(counts['targets']['ko']['reading'],1);self.assertEqual(counts['targets']['en']['reading'],0)
        self.switch('ja','ko',action='delete_target');self.assertNotIn('ko',self.cards()[0]['language_data']['ja']['translations'])
        self.switch(target='ko');self.assertEqual(self.cards()[0]['reading'],'')
    def test_ja_en_translation_does_not_generate_hangul(self):
        self.seed();self.switch()
        engine=self.r.TRANSLATOR
        with patch.object(engine,'settings',return_value={'name':'fake'}),patch.object(engine,'resolve_config',side_effect=lambda c:c),patch('translation_jobs.threading.Thread') as thread:
            engine.start(dict(book='a',page=0,mode='book',overwrite=True))
            config,targets=thread.call_args.kwargs['args'][2:]
        self.assertEqual(targets[0]['before'],{'translation':''})
        with patch.object(translation_worker,'reading_with_issues',side_effect=AssertionError('Hangul must be ja-ko only')),patch.object(translation_worker,'translate',return_value=[{'translation':'English'}]):
            target=dict(targets[0],before={'translation':'','reading':''})
            result=translation_worker.process_target(None,config,target);self.assertNotIn('reading',result)
    def test_dataset_retained_ja_ko_without_exporting_or_training(self):
        from build_translation_dataset import ja_ko_text
        self.seed();self.switch();self.update(original='latest source',translation='English')
        self.assertEqual(ja_ko_text(self.cards()[0],{'source_language':'ja','target_language':'en'}),('latest source','KO'))
        self.switch('en','es',copy_original=False)
        self.assertEqual(ja_ko_text(self.cards()[0],{'source_language':'en','target_language':'es'}),('latest source','KO'))
    def test_invalid_language_change_is_atomic(self):
        self.seed();before=self.cards()
        with self.assertRaises(ValueError):self.switch('EN','ko')
        self.assertEqual(self.cards(),before)
    def test_rename_source_all_cards_existing_empty_english_and_history(self):
        self.seed()
        self.update(original='HELLO!',original_ocr='raw',translation='revised')
        self.switch('en','ko',copy_original=False)
        self.switch('ja','ko')
        before=self.cards()[0]
        call=self.endpoint()
        _,meta=call('card-languages',action='get')
        status,result=call('card-languages',action='rename_source',from_source='ja',
                           source_language='en',language_revision=meta['language_revision'])
        self.assertEqual(status,200,result)
        self.assertEqual(result['language_catalog'],{'en':['ko']})
        self.assertEqual(result['source_language'],'en')
        self.assertEqual(result['target_language'],'ko')
        self.assertEqual(result['counts']['en']['targets']['ko'],dict(translation=1,note=1,reading=0))
        new=self.cards()[0]
        for field in ('id','original','original_ocr','translation','note','bbox','extra'):
            self.assertEqual(new[field],before[field])
        self.assertEqual(new['reading'],'')
        self.assertNotIn('ja',new['language_data'])
        saved=json.loads(self.sidecar.read_text('utf-8'))
        self.assertEqual(saved['language_catalog'],{'en':['ko']})
        self.assertEqual(saved['pages'][0]['cards'][0],new)
        self.assertEqual(call('save',page=0,mode='right',cards=[],language_revision=meta['language_revision'])[0],400)
        self.assertEqual(call('undo-edit')[0],200)
        self.assertEqual(self.cards()[0]['translation'],'KO')
        self.assertEqual(call('redo-edit')[0],200)
        self.assertEqual(self.cards()[0]['translation'],'revised')
        self.assertNotIn('ja',self.cards()[0]['language_data'])
        self.r._prepared_books.clear();self.r.prepare_book('a')
        self.assertEqual(self.cards()[0]['reading'],'')
        self.assertEqual(self.cards()[0]['original'],'HELLO!')

    def test_rename_source_uses_inactive_source_and_preserves_other_banks_and_nested_cards(self):
        old=self.seed()
        self.update(mergedCards=[dict(old,id='child')],source_language='ja')
        self.switch('ja','fr');self.update(translation='French',note='French note')
        self.switch('de','ko');self.update(original='German',translation='other')
        self.switch('en','ko',copy_original=False)
        result=self.switch('en','ko',action='rename_source',from_source='ja')
        self.assertEqual(set(result['language_catalog']),{'en','de'})
        new=self.cards()[0]
        self.assertEqual(new['source_language'],'en')
        self.assertEqual(new['original'],old['original'])
        self.assertEqual(new['language_data']['de']['original'],'German')
        self.assertEqual(new['language_data']['en']['translations']['fr']['note'],'French note')
        self.assertEqual(new['language_data']['en']['translations']['fr']['translation'],'French')
        child=new['mergedCards'][0]
        self.assertNotIn('ja',child['language_data'])
        self.assertEqual((child['original'],child['translation'],child['note'],child['reading']),('source','KO','keep',''))

    def test_rename_source_conflict_rolls_back_entire_volume(self):
        self.seed();self.switch('en','ko');self.switch('ja','ko')
        with closing(self.r.db()) as c,c:
            conflicting=copy.deepcopy(self.cards()[0]);conflicting['id']='other'
            conflicting['language_data']['en']['original']='different text'
            c.execute('insert into cards values(?,?,?)',('a',1,json.dumps([conflicting])))
            before=c.execute('select page,body from cards order by page').fetchall()
            meta=self.r.book_languages(c,'a')
        with self.assertRaisesRegex(ValueError,'2페이지'):
            self.switch('en','ko',action='rename_source',from_source='ja')
        with closing(self.r.db()) as c:
            self.assertEqual(c.execute('select page,body from cards order by page').fetchall(),before)
            self.assertEqual(self.r.book_languages(c,'a'),meta)
        self.proposal('queued','ja','ko',{'translation':'KO'},{'translation':'new'})
        with self.assertRaisesRegex(ValueError,'번역안'):
            self.switch('en','ko',action='rename_source',from_source='ja')
    def test_target_switch_and_source_shared_with_saved_roundtrip(self):
        original=self.seed();self.switch()
        card=self.cards()[0];self.assertEqual(card['translation'],'');self.assertEqual(card['note'],'')
        self.assertEqual(card['reading'],'');self.assertEqual(card['language_data']['ja']['translations']['ko']['reading'],original['reading']);self.assertEqual(card['language_data']['ja']['translations']['ko']['translation'],'KO')
        self.update(translation='English',note='English note',original='updated source')
        self.switch(target='ko');card=self.cards()[0]
        self.assertEqual((card['original'],card['reading'],card['translation'],card['note']),('updated source','reading','KO','keep'))
        self.switch();self.r.export_book('a');saved=json.loads(self.sidecar.read_text('utf-8'))
        self.assertEqual(saved['source_language'],'ja');self.assertEqual(saved['target_language'],'en')
        self.assertEqual(saved['language_catalog'],{'ja':['ko','en']})
        (self.base/'Second').mkdir();self.add_book('b',self.base/'Second')
        with closing(self.r.db()) as c,c:self.r.import_study_card(c,saved,'b')
        self.assertEqual(self.cards('b'),self.cards())
        for field in ('id','bbox','iw','ih','extra'):self.assertEqual(self.cards()[0][field],original[field])
    def test_source_switch_hides_restores_and_copy_is_optional(self):
        original=self.seed();self.switch('en','ko',copy_original=True)
        card=self.cards()[0];self.assertEqual(card['original'],'source')
        for field in ('reading','translation','note'):self.assertEqual(card[field],'')
        self.update(original='English source',reading='custom pronunciation',translation='EN KO',note='EN note')
        self.switch('ja','ko');card=self.cards()[0]
        for field in ('original','reading','translation','note'):self.assertEqual(card[field],original[field])
        self.switch('en','ko',copy_original=True);self.assertEqual(self.cards()[0]['original'],'English source')
        self.switch('fr','de',copy_original=False);self.assertTrue(all(not self.cards()[0][field] for field in ('original','reading','translation','note')))
    def test_delete_target_source_and_history_do_not_resurrect(self):
        original=self.seed();self.update(translation='KO edit')
        self.switch();self.update(translation='English',note='EN note')
        self.switch('en','ko',copy_original=True);self.update(translation='EN KO')
        self.switch('ja','en');self.switch('ja','ko',action='delete_target')
        card=self.cards()[0];self.assertEqual(card['translation'],'English');self.assertNotIn('ko',card['language_data']['ja']['translations'])
        with closing(self.r.db()) as c,c:
            self.r.apply_edit_history(c,'a')
            text=' '.join(str(row) for row in c.execute('select previous,edited from edit_history union all select previous,edited from redo_history'))
            self.assertNotIn('KO edit',text)
        self.assertNotIn('ko',self.cards()[0]['language_data']['ja']['translations'])
        self.switch('en','ko');self.switch('ja','en',action='delete_source')
        card=self.cards()[0];self.assertNotIn('ja',card['language_data']);self.assertEqual(card['translation'],'EN KO')
        self.assertEqual(card['bbox'],original['bbox'])
        self.switch('en','ko',action='delete_source');self.assertTrue(all(not self.cards()[0][f] for f in ('original','reading','translation','note')))
    def test_undo_preserves_inactive_languages(self):
        self.seed();self.update(translation='KO revised');self.switch();self.update(translation='English')
        self.switch(target='ko')
        with closing(self.r.db()) as c,c:self.r.apply_edit_history(c,'a')
        self.assertEqual(self.cards()[0]['translation'],'KO');self.assertEqual(self.cards()[0]['language_data']['ja']['translations']['en']['translation'],'English')
        with closing(self.r.db()) as c,c:self.r.apply_edit_history(c,'a',redo=True)
        self.assertEqual(self.cards()[0]['translation'],'KO revised')
    def test_old_snapshot_missing_fields_can_undo_after_switch(self):
        self.seed()
        with closing(self.r.db()) as c,c:
            before=self.cards();before[0].pop('note');after=copy.deepcopy(before);after[0]['translation']='next'
            c.execute('update cards set body=?',(json.dumps(after),));self.r.remember_edit(c,'a',0,before,after)
        self.switch();self.switch(target='ko')
        with closing(self.r.db()) as c,c:self.r.apply_edit_history(c,'a')
        self.assertEqual(self.cards()[0]['translation'],'KO')
    def proposal(self,pid,source,target,before,after):
        with closing(self.r.db()) as c,c:
            c.execute('insert into translation_proposals values(?,?,?,?,?,?,?,?,?,?)',(pid,'job','a',0,'unchanged-id','source',json.dumps(before),json.dumps(after),'pending','test'))
            c.execute('insert into translation_proposal_languages values(?,?,?)',(pid,source,target))
    def test_pending_proposal_stays_with_its_language(self):
        self.seed();self.switch();self.proposal('english','ja','en',{'translation':''},{'translation':'English'})
        self.switch(target='ko');self.assertFalse(self.r.TRANSLATOR.proposals('a'))
        result=self.r.TRANSLATOR.finalize('a','job');self.assertEqual(result['applied'],1)
        self.assertEqual(self.cards()[0]['translation'],'KO');self.switch();self.assertEqual(self.cards()[0]['translation'],'English')
        self.proposal('english2','ja','en',{'translation':'English'},{'translation':'English revised'})
        self.switch(target='ko');self.r.TRANSLATOR.review(dict(book='a',ids=['english2'],action='approve'))
        self.assertEqual(self.cards()[0]['translation'],'KO');self.switch();self.assertEqual(self.cards()[0]['translation'],'English revised')
    def test_api_revision_busy_guards_delete_and_export(self):
        self.seed();call=self.endpoint();status,old=call('card-languages',action='get');self.assertEqual(status,200)
        status,result=call('card-languages',action='select',source_language='ja',target_language='en',language_revision=old['language_revision']);self.assertEqual(status,200)
        saved=self.cards()
        status,error=call('save',page=0,mode='right',cards=[],language_revision=old['language_revision']);self.assertEqual(status,400);self.assertEqual(saved,self.cards())
        with patch.object(self.r.TRANSLATOR,'status',return_value={'running':True,'book':'a'}):
            status,_=call('card-languages',action='delete_source',source_language='ja');self.assertEqual(status,400)
        self.proposal('queued','ja','en',{'translation':''},{'translation':'English'})
        status,result=call('card-languages',action='delete_target',source_language='ja',target_language='en');self.assertEqual(status,200)
        with closing(self.r.db()) as c:
            self.assertFalse(c.execute('select * from translation_proposals').fetchall());self.assertFalse(c.execute('select * from translation_proposal_languages').fetchall())
        saved=json.loads(self.sidecar.read_text('utf-8'));self.assertNotIn('en',saved['pages'][0]['cards'][0]['language_data']['ja']['translations'])
        self.assertEqual(saved['target_language'],'ko')
    def test_merged_archive_and_manual_layout_cleanup(self):
        original=self.seed()
        with closing(self.r.db()) as c,c:
            cards=self.cards();cards[0]['mergedCards']=[copy.deepcopy(original)]
            c.execute('update cards set body=?',(json.dumps(cards),))
        self.switch();self.switch('ja','ko',action='delete_target')
        child=self.cards()[0]['mergedCards'][0];self.assertNotIn('ko',child['language_data']['ja']['translations']);self.assertNotEqual(child['translation'],'KO')
        custom={'manual_layout':{'field':'translation','source':'KO','text':'K\nO'}}
        self.assertEqual(self.r._box_module.discard_stale_layout(custom,self.cards()[0]),{})
    def test_translation_engine_pair_corrections_and_no_nonjapanese_reading(self):
        self.seed();self.switch('en','es',copy_original=True)
        root=self.r.correction_root('en','es');root.mkdir(parents=True);(root/'common.md').write_text('en-es common','utf-8')
        
        with closing(self.r.db()) as c,c:correction=self.r.correction_storage().path(c,'a','en','es')
        correction.write_text('en-es work','utf-8')
        engine=self.r.TRANSLATOR
        with patch.object(engine,'settings',return_value={'name':'fake','lora':'ja-ko adapter'}),patch.object(engine,'resolve_config',side_effect=lambda c:c),patch('translation_jobs.threading.Thread') as thread:
            # reader loads the worker with importlib, so patch its own thread module too.
            state=engine.start(dict(book='a',page=0,mode='book',overwrite=True))
            config,targets=thread.call_args.kwargs['args'][2:]
        self.assertTrue(state['running']);self.assertEqual(config['lora'],'');self.assertEqual(config['common_corrections'],'en-es common');self.assertEqual(config['corrections'],'en-es work')
        self.assertEqual(targets[0]['before'],{'translation':''})
        with patch.object(translation_worker,'reading_with_issues',side_effect=AssertionError('Wrong reading engine')),patch.object(translation_worker,'translate',return_value=[{'translation':'Hola'}]):
            result=translation_worker.process_target(None,config,targets[0]);self.assertEqual(result['translation'],'Hola');self.assertNotIn('reading',result)
        prompt=translation_worker.translation_instructions(config);self.assertIn('English (en) into Spanish (es)',prompt);self.assertNotIn('한국어 완역',prompt)

if __name__=='__main__':unittest.main()
