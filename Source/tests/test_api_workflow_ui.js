const wait=ms=>new Promise(r=>setTimeout(r,ms)),assert=(v,m)=>{if(!v)throw Error(m);};
(async()=>{
 await wait(100);hideLibrary();book={book:'fixture',title:'Fixture',page:0,refs:['1.svg','2.svg'],language_revision:3,cards:{0:[{id:'a',original:'source',bbox:[10,10,100,100],iw:1000,ih:1400},{id:'b',original:'',bbox:[200,10,100,100],iw:1000,ih:1400}],1:[]}};
 show();await el('pic').decode();size();await wait(30);selectedCards.clear();selectedCards.add('a');selectedCards.add('b');
 const calls=[],oldFetch=window.fetch;let savedKey=false,failSave=false,cliReady=false;const cliChecks=[];
 const openai={key_saved:false,model:'gpt-5.3-codex',provider:'openai',base_url:'https://api.openai.com/v1'};
 window.fetch=async(url,options)=>{
  if(url==='/translation-settings')return Response.json({name:'DNA 9B',active_model_path:'/models/dna.gguf',models:[{name:'dna.gguf',path:'/models/dna.gguf'},{name:'other.gguf',path:'/models/other.gguf'}]});
  if(url==='/translation-cli-ready'){
   const args=JSON.parse(options.body);cliChecks.push(args);
   if(args.engine==='grok'&&!args.grok_executable)return new Response('Grok Build 실행 파일이 없습니다.',{status:400});
   return cliReady?Response.json({ready:true}):new Response('Codex 로그인 필요',{status:400});
  }
  const args=JSON.parse(options?.body||'{}');if(!url.startsWith('/api-translation-'))return oldFetch(url,options);calls.push({url,args});
  if(args.provider==='openai'){
   if(url==='/api-translation-ready'&&!openai.key_saved)return new Response('OpenAI API 키를 입력해 주세요.',{status:400});
   if(url==='/api-translation-configure'){
    if('key_path' in args&&args.key_path!==(openai.key_path||'')){openai.key_path=args.key_path;openai.key_saved=!!args.key_path;}
    if(args.api_key)openai.key_saved=true;
    if(args.clear_key)openai.key_saved=false;
    if(args.model)openai.model=args.model;
   }
   if(url==='/api-translation-models')return Response.json({models:['gpt-5.3-codex','gpt-5.2-codex']});
   return Response.json(openai);
  }
  if(url==='/api-translation-ready'&&!savedKey)return new Response('API 키를 입력해 주세요.',{status:400});if(url==='/api-translation-configure'){if(failSave)return new Response('save failed',{status:500});if(args.api_key)savedKey=true;if(args.clear_key)savedKey=false;}return new Response(JSON.stringify(url==='/api-translation-models'?{models:['grok-4.3','grok-4.7']}:{model:args.model||'grok-4.3',key_saved:savedKey,ready:true}));
 };
 const sequence=[];let ocrResult={errors:[],result_cards:['new-a','new-b'],cancelled:false};
 const realRunOcr=runOcr; runOcr=async request=>{sequence.push(['ocr',structuredClone(request)]);await wait(5);return ocrResult;};runTranslation=async request=>{sequence.push(['translate',structuredClone(request)]);};
 const form=el('aiWorkForm'),submit=()=>form.onsubmit({preventDefault(){}});
 const reading=el('aiMakeReading');
 function chooseOcrModel(model){el('aiOcrModel').value=model;el('aiOcrModel').dispatchEvent(new Event('change',{bubbles:true}));}
 function chooseProvider(provider){el('aiApiProvider').value=provider;el('aiApiProvider').dispatchEvent(new Event('change',{bubbles:true}));}
 const openApi=()=>{el('aiToolsButton').click();el('aiDoOcr').checked=false;form.elements.engine.value='xai';form.onchange();};
 el('aiToolsButton').click();assert(el('aiWorkDialog').open&&el('aiDoOcr').checked&&el('aiDoTranslation').checked,'unified defaults both checked');
 assert(!calls.length&&!sequence.length,'opening does not call provider or start work');
 assert(!el('aiOcrModelRow').hidden&&el('aiOcrModel').value==='ja','legacy book defaults to Japanese OCR');
 const expandedHeight=el('aiTaskSelection').offsetHeight;
 el('aiDoOcr').click();
 assert(!el('aiOcrModel').getClientRects().length&&el('aiTaskSelection').offsetHeight<expandedHeight,'turning off OCR collapses task choices');
 el('aiDoOcr').click();
 assert(el('aiTaskSelection').offsetHeight===expandedHeight,'turning OCR back on restores the model row');
 assert(el('aiMakeReading').checked&&el('aiMakeTranslation').checked,'both generation fields selected by default');
 chooseOcrModel('en');el('aiReadingOption').click();
 assert(el('aiWorkTarget').textContent.endsWith('en-ko')&&!el('aiOcrLanguageHint').hidden&&book.language_revision===3,'English OCR previews en-ko without changing the book');
 assert(reading.disabled&&!reading.checked&&reading.getClientRects().length,'English OCR keeps reading visible and unselectable');
 el('aiMakeTranslation').click();assert(el('aiWorkStart').disabled,'English OCR cannot start a reading-only job');
 chooseOcrModel('ja');assert(!reading.disabled&&reading.checked&&!el('aiWorkStart').disabled,'Japanese OCR restores ja-ko reading');
 assert(el('aiWorkTarget').textContent.endsWith('ja-ko')&&el('aiOcrLanguageHint').hidden,'restoring OCR model restores the book pair');
 reading.click();el('aiMakeTranslation').click();
 assert(!reading.checked&&!reading.disabled,'unrelated changes preserve manually unchecked reading');
 chooseOcrModel('en');el('aiDoOcr').click();assert(!reading.disabled&&reading.checked,'translation without OCR follows the book language');
 el('aiDoOcr').click();chooseOcrModel('ja');
 assert(!el('aiCommonCorrections').hidden,'common corrections available for local model');
 await wait(20);
 assert(!el('aiLocalEngines').hidden&&el('aiApiEngines').hidden&&el('aiCliEngines').hidden,'only local engine list is shown');
 assert(el('aiLocalModel').options[0].text==='DNA 9B'&&el('aiLocalModel').options[1].value==='/models/other.gguf','local list loads available models');
 form.elements.engine.value='xai';form.onchange();assert(el('aiCommonCorrections').hidden&&!el('aiCorrections').hidden,'API hides local-only common corrections but retains work corrections');
 form.elements.engine.value='local';form.onchange();assert(!el('aiCommonCorrections').hidden,'switching back to local restores common correction entry');
 assert(!el('aiToolsDialog')&&!el('ocrToolsBranch')&&!el('translationToolsBranch')&&!el('apiTranslationBranch'),'intermediate and duplicate menus removed');assert(el('aiToolsButton').getAttribute('aria-controls')==='aiWorkDialog'&&el('aiToolsButton').getAttribute('aria-expanded')==='true','toolbar targets opened work dialog');
 el('aiWorkCancel').click();assert(!el('aiWorkDialog').open&&!sequence.length,'cancel does nothing');
 el('aiToolsButton').click();chooseOcrModel('en');ocrResult.language_revision=4;await submit();
 assert(sequence[0][1].ocr_model==='en'&&sequence[0][1].language_revision===3&&sequence[1][1].language_revision===4&&sequence[1][1].fields.join(',')==='translation','translation follows the new English OCR revision');
 sequence.length=0;delete ocrResult.language_revision;
 book.source_language='en';startOcr('region',[10,20,50,60]);
 assert(el('aiOcrModel').value==='en','English source selects PaddleOCR');
 el('aiOcrModel').value='ja';await submit();
 assert(sequence[0][1].ocr_model==='ja'&&sequence[0][1].mode==='region','manual OCR choice reaches region worker');
 sequence.length=0;delete book.source_language;
 el('aiToolsButton').click();el('aiDoOcr').click();el('aiDoTranslation').click();assert(el('aiWorkStart').disabled,'no operations selected');el('aiDoOcr').click();await submit();assert(sequence.length===1&&sequence[0][0]==='ocr','extract only');sequence.length=0;
 el('aiToolsButton').click();form.elements.scope.value='cards';form.onchange();await submit();assert(sequence.map(n=>n[0]).join(',')==='ocr,translate','extract completes before translation');assert(sequence[0][1].cards.join(',')==='a,b'&&sequence[1][1].cards.join(',')==='new-a,new-b','replacement cards get translated using new IDs');sequence.length=0;
 startTranslation('cards');assert(!el('aiDoOcr').checked&&el('aiDoTranslation').checked,'card translation opens unified window');await submit();assert(sequence.length===1&&sequence[0][1].cards.join(',')==='a','translate only with source');sequence.length=0;
 for(const result of [null,{cancelled:true,errors:[]},{cancelled:false,errors:[{message:'error'}]}]){ocrResult=result;el('aiToolsButton').click();await submit();assert(sequence.length===1&&sequence[0][0]==='ocr','failed/cancelled extraction never starts translation');sequence.length=0;}
 openApi();assert(form.elements.engine.value==='xai'&&!el('aiDoOcr').checked,'work dialog selects Grok translation');assert(el('aiCommonCorrections').hidden&&el('aiApiNotice').textContent.includes('로컬 AI 전용'),'Grok selection shows correct correction scope');await submit();assert(el('aiWorkDialog').open&&!sequence.length&&el('aiWorkError').textContent.includes('키'),'missing key blocks work before extraction');
 await el('aiEngineSettings').onclick();assert(el('apiSettingsDialog').open&&el('apiKey').type==='password'&&el('apiKey').value==='','masked key entry without returning saved secret');
 el('apiKey').value='fake-test-key';await el('apiKey').onchange();assert(savedKey&&el('apiKey').value==='','key saved and input cleared');
 el('apiModel').value='grok-4.7';await el('apiModel').onchange();assert(calls.at(-1).args.api_key==='','changing model does not replace saved key');
 await el('apiLoadModels').onclick();assert(el('apiModelList').children.length===2,'explicit models request');
 await el('apiSettingsX').onclick();assert(!el('apiSettingsDialog').open,'X saves and closes settings');
 assert(!el('aiApiEngines').hidden&&el('aiLocalEngines').hidden&&el('aiCliEngines').hidden,'only the API list is shown');
 const reread=el('aiApiReread');
 assert(reread.checked&&reread.getClientRects().length&&el('aiApiNotice').textContent.includes('박스 이미지')&&el('aiApiNotice').textContent.includes('추가 요금'),'API image reading is disclosed and on by default');
 reread.click();assert(el('aiApiNotice').textContent.includes('이미지는 전송하지 않습니다.'),'API can be restricted to text');
 el('aiApiModel').value='grok-4.3';
 await submit();assert(sequence.length===1&&sequence[0][0]==='translate'&&sequence[0][1].engine==='xai'&&sequence[0][1].api_model==='grok-4.3'&&sequence[0][1].api_reread===false,'selected API model and text-only choice reach the translation request');sequence.length=0;
 openApi();el('aiDoOcr').click();chooseOcrModel('en');chooseProvider('openai');
 const models=el('aiApiModel');
 assert(!reread.checked,'respect the text-only choice across dialog and provider changes');reread.click();
 assert(!models.textContent.includes('grok-'),'changing provider immediately clears previous models');
 await wait(20);
 assert(models.value==='gpt-6-luna'&&!models.textContent.includes('5.3')&&el('aiApiNotice').textContent.includes('OpenAI')&&el('aiApiProvider').getClientRects().length,'legacy default excluded from OpenAI choices');
 assert(!calls.some(c=>c.args.provider==='openai'&&c.url!=='/api-translation-settings'),'selecting OpenAI only reads local settings');
 await submit();assert(el('aiWorkDialog').open&&!sequence.length&&el('aiWorkError').textContent.includes('OpenAI'),'Grok key cannot start OpenAI OCR or translation');
 await el('aiEngineSettings').onclick();
 assert(el('apiSettingsTitle').textContent.includes('Codex')&&el('apiServer').textContent===openai.base_url&&el('apiDeleteKey').hidden&&el('apiModelList').children[0].value==='gpt-6-luna','OpenAI Luna available before discovery');
 el('apiKey').value='sk-fixture';await el('apiLoadModels').onclick();
 assert(openai.key_saved&&el('apiKey').value===''&&el('apiModelList').children.length===4&&!models.textContent.includes('5.3'),'model discovery excludes 5.3');
 await el('apiSettingsClose').onclick();
 chooseProvider('xai');await wait(20);
 assert(models.textContent.includes('grok-4.7')&&!models.textContent.includes('codex'),'Grok models stay separate');
 chooseProvider('openai');await wait(20);models.value='gpt-5.2-codex';
 ocrResult={errors:[],result_cards:[],cancelled:false,language_revision:4};await submit();
 assert(sequence.map(item=>item[0]).join(',')==='ocr,translate'&&sequence[1][1].engine==='openai'&&sequence[1][1].api_model==='gpt-5.2-codex'&&sequence[1][1].fields.join(',')==='translation','English OCR chains to the selected OpenAI API model');
 assert(sequence[1][1].api_reread===true&&!('api_reread' in sequence[0][1]),'image pass only reaches the API translation request');
 assert(calls.at(-1).args.provider==='openai'&&calls.at(-1).args.api_model==='gpt-5.2-codex'&&!cliChecks.length,'OpenAI API preflight is independent of CLI');
 sequence.length=0;openApi();assert(el('aiApiProvider').value==='openai','same provider when reopening this session');chooseProvider('xai');el('aiWorkCancel').click();
 startTranslation();form.elements.engine.value='local';form.onchange();await wait(20);el('aiLocalModel').value='/models/other.gguf';
 await submit();assert(sequence[0][1].local_model==='/models/other.gguf','local model selection reaches the translation request');sequence.length=0;
 el('aiToolsButton').click();form.elements.engine.value='cli';form.onchange();
 assert(!el('aiCliEngines').hidden&&el('aiLocalEngines').hidden&&el('aiApiEngines').hidden&&el('aiCliEngine').value==='codex','CLI opens the Codex list');
 assert(!reread.getClientRects().length,'CLI does not present API image transfer');
 assert(!el('aiCorrections').hidden&&el('aiCommonCorrections').hidden&&el('aiCliNotice').textContent.includes('고유명사 교정문'),'CLI shows work glossary and card-original scope');
 el('aiCorrections').click();assert(hostMessages.at(-1)==='corrections:fixture','CLI opens current work glossary');
 assert(!cliChecks.length&&!sequence.length,'switching to CLI makes no connection or model request');
 await submit();assert(cliChecks.length===1&&!sequence.length&&el('aiWorkError').textContent.includes('로그인'),'missing Codex login blocks extraction');
 cliReady=true;ocrResult={errors:[],result_cards:[],cancelled:false};await submit();
 assert(cliChecks.length===2&&sequence[1][1].engine==='codex','successful CLI check runs selected Codex translation');sequence.length=0;
 startTranslation();form.elements.engine.value='cli';el('aiCliEngine').value='grok';form.onchange();
 assert(!el('aiGrokPathRow').hidden&&el('aiCliNotice').textContent.includes('xAI'),'Grok exposes optional portable executable path');
 await submit();assert(!sequence.length&&el('aiWorkError').textContent.includes('실행 파일'),'missing Grok install leaves the work dialog open');
 el('aiGrokExecutable').value='C:/portable/grok.exe';await submit();
 assert(cliChecks.at(-1).grok_executable==='C:/portable/grok.exe'&&sequence[0][1].engine==='grok'&&sequence[0][1].grok_executable==='C:/portable/grok.exe','portable Grok is chosen for preflight and actual translation');sequence.length=0;
 await ApiTranslationSettings.open('xai');failSave=true;el('apiKey').value='keep-failed-key';await el('apiSettingsX').onclick();assert(el('apiSettingsDialog').open&&el('apiKey').value==='keep-failed-key','save failure retains dialog and key');failSave=false;await el('apiSettingsX').onclick();
 // Field choices reach the request and never require an API key for reading alone.
 savedKey=false;calls.length=0;sequence.length=0;openApi();el('aiMakeTranslation').click();
 assert(el('aiTranslationEngineOptions').hidden&&!el('aiReadingOnlyNotice').hidden,'reading-only hides unused engine settings');
 await submit();assert(sequence.length===1&&sequence[0][1].fields.join(',')==='reading'&&!calls.some(n=>n.url==='/api-translation-ready'),'reading-only runs without API readiness/key request');sequence.length=0;
 startTranslation();el('aiMakeReading').click();await submit();assert(sequence[0][1].fields.join(',')==='translation','translation-only excludes reading');sequence.length=0;
 startTranslation();el('aiMakeReading').click();el('aiMakeTranslation').click();assert(el('aiWorkStart').disabled,'must choose at least one generation field');el('aiWorkX').click();
 ocrResult={errors:[],result_cards:['new-a','new-b'],cancelled:false};el('aiToolsButton').click();chooseOcrModel('ja');form.elements.scope.value='cards';el('aiMakeTranslation').click();await submit();assert(sequence.map(n=>n[0]).join(',')==='ocr,translate'&&sequence[1][1].fields.join(',')==='reading'&&sequence[1][1].cards.join(',')==='new-a,new-b','extraction chains into chosen reading on new cards');sequence.length=0;
 book.target_language='en';startTranslation();assert(reading.getClientRects().length&&reading.disabled&&!reading.checked,'unsupported target language disables reading');await submit();assert(sequence[0][1].fields.join(',')==='translation','other language request contains translation only');book.target_language='ko';sequence.length=0;
 el('aiToolsButton').click();chooseOcrModel('en');await submit();
 assert(sequence[0][1].ocr_model==='en'&&sequence[1][1].fields.join(',')==='translation','English OCR omits reading from the following translation');sequence.length=0;
 const chooseScope=value=>form.querySelector('input[name=scope][value="'+value+'"]').click();
 book.ai_resume={job:'unfinished',pages:[0],phase:'translation',options:{fields:['translation'],overwrite:false}};
 el('aiToolsButton').click();chooseScope('resume');
 assert(!el('aiDoOcr').checked&&el('aiDoTranslation').checked&&!el('aiResumeHint').hidden,'resume selects the interrupted phase');
 await submit();assert(sequence.length===1&&sequence[0][1].resume_job==='unfinished'&&sequence[0][1].mode==='book','explicit resume only');
 sequence.length=0;delete book.ai_resume;
 startOcr('page');form.elements.engine.value='local';chooseOcrModel('ai');
 assert(el('aiWorkStart').disabled&&!el('aiVisionNotice').hidden,'AI OCR requires a vision-capable service');
 chooseScope('cardless');
 assert(el('aiWorkTarget').textContent.includes('원문 자동 감지 → ko'),'cardless AI previews detection while keeping target');
 chooseScope('page');
 el('aiVisionPickers').querySelector('[value=xai]').click();chooseProvider('openai');await wait(30);
 const visionModels=el('aiPageModel');
 assert(el('aiCorrections').nextElementSibling===el('aiSizeSettings'),'subtitle settings beside work corrections');
 await el('aiSizeSettings').onclick();
 assert(el('aiSizeDialog').open&&el('aiMinSize').value==='17','separate subtitle sizing dialog');
 assert(el('aiSubtitleFont').options.length===el('btFont').options.length+1,'subtitle fonts and follow-book choice');
 el('aiSubtitleFont').value='Batang';el('aiSubtitleFont').onchange();
 el('aiBaseBar').value='26';el('aiBaseBar').oninput();
 el('aiMinSize').value='19';el('aiMinSize').oninput();
 assert(el('aiBaseSize').value==='26'&&el('aiMinBar').value==='19','size inputs and sliders stay in sync');
 el('aiSizeSave').click();await wait(30);
 assert(!el('aiSizeDialog').open&&el('aiWorkDialog').open&&!sequence.length,'saving sizes leaves AI setup open and starts no work');
 await el('aiSizeSettings').onclick();
 assert(el('aiBaseSize').value==='26'&&el('aiMinSize').value==='19'&&el('aiSubtitleFont').value==='Batang','reopen saved AI sizes and font');
 el('aiSizeCancel').click();
 const fixedControls=()=>{
  const tasks=el('aiTaskSelection'),options=el('aiTranslationOptions');
  return tasks.contains(el('aiOcrModel'))&&el('aiOcrModel').closest('label').nextElementSibling===el('aiVisionPickers')&&
   tasks.contains(visionModels)&&tasks.contains(el('aiApiProvider'))&&tasks.contains(el('aiCliEngine'))&&
   tasks.contains(form.querySelector('[name=engine][value=cli]'))&&!el('aiLocalEngines').getClientRects().length&&
   el('aiOcrModel').getBoundingClientRect().top>el('aiDoOcr').getBoundingClientRect().bottom&&
   options.contains(el('aiEngineSettings'))&&options.contains(el('aiSizeSettings'))&&
   tasks.nextElementSibling===options&&options.nextElementSibling===el('aiScopeOptions');
 };
 assert(fixedControls()&&!el('aiOverwrite').getClientRects().length&&!el('aiMakeTranslation').getClientRects().length,'OCR-only service settings follow task choices');
 assert(visionModels.getClientRects().length&&!models.getClientRects().length&&!reread.getClientRects().length&&!el('aiDoTranslation').checked,'OCR-only model choice without translation options');
 visionModels.value='gpt-6.1-terra';openai.key_saved=true;await submit();
 assert(sequence.length===1&&sequence[0][0]==='ocr'&&sequence[0][1].ocr_model==='ai'&&sequence[0][1].engine==='openai'&&sequence[0][1].api_model==='gpt-6.1-terra','AI OCR only uses selected API model');sequence.length=0;
 el('aiToolsButton').click();chooseOcrModel('ai');el('aiVisionPickers').querySelector('[value=cli]').click();el('aiCliEngine').value='codex';form.onchange();cliReady=true;
 assert(fixedControls()&&el('aiCliEngine').getClientRects().length&&!visionModels.getClientRects().length&&!el('aiApiProvider').getClientRects().length,'CLI below OCR replaces API fields');
 await submit();
 assert(sequence.length===1&&sequence[0][1].engine==='codex'&&sequence[0][1].vision_translate,'same CLI for both phases');sequence.length=0;
 for(const engine of ['antigravity','gemini','claude']){
  el('aiToolsButton').click();chooseOcrModel('ai');el('aiVisionPickers').querySelector('[value=cli]').click();
  el('aiCliEngine').value=engine;form.onchange();await submit();
  assert(sequence.length===1&&sequence[0][1].engine===engine&&sequence[0][1].vision_translate,engine+' AI OCR and translation');
  sequence.length=0;
 }
 // The work dialog captures the visible spread, including single cover and end pages.
 book.refs=['1.svg','2.svg','3.svg','4.svg'];pairOffset=1;
 for(const [page,spread,reverse,label,paired] of [
  [1,true,true,'2–3페이지',true],[1,true,false,'2–3페이지',true],
  [0,true,true,'1페이지',false],[3,true,true,'4페이지',false],[1,false,true,'2페이지',false]
 ]){
  book.page=page;spreadView=spread;reverseSpread=reverse;show();el('aiToolsButton').click();chooseOcrModel('ja');
  chooseOcrModel('ja');
  assert(['aiTranslationEngineOptions','aiApiProvider','aiCliEngine'].every(id=>el('aiTranslationOptions').contains(el(id))),'non-vision engine controls return to translation options');
  assert(el('aiWorkTarget').textContent.includes(' · '+label+' · '),'dialog shows visible pages '+label);
  await submit();
  assert(sequence.map(n=>n[0]).join(',')==='ocr,translate','both steps share the page scope');
  assert(sequence.every(([,request])=>request.mode==='page'&&request.page===page&&!!request.include_next_page===paired),'worker scope matches '+label);
  sequence.length=0;
 }
 // A second-page editor targets its own card even when another card is selected.
 startTranslation();
 chooseScope('cardless');
 assert(el('aiDoOcr').checked&&el('aiDoOcr').disabled&&!el('aiOcrOptions').getClientRects().length&&!sequence.length,'cardless scope requires extraction without starting work');
 await submit();assert(sequence[0][1].mode==='cardless'&&sequence[0][1].existing==='keep'&&sequence[1][1].mode==='cards'&&sequence[1][1].cards.join(',')==='new-a,new-b','only new OCR IDs reach translation');sequence.length=0;
 startTranslation();chooseScope('cardless');ocrResult={errors:[],result_cards:[]};await submit();
 assert(sequence.length===1&&sequence[0][0]==='ocr','zero new cards never starts translation');sequence.length=0;
 startTranslation();chooseScope('cardless');chooseScope('range');assert(!el('aiDoOcr').checked&&!el('aiDoOcr').disabled,'return to translation only');
 const bounds=(start,end)=>{el('aiRangeFirst').value=start;el('aiRangeLast').value=end;el('aiRangeLast').dispatchEvent(new Event('input',{bubbles:true}));};
 for(const pair of [[0,2],[2,1],[1,5],['',2],[1,2.5]]){bounds(...pair);assert(el('aiWorkStart').disabled,'invalid range blocked '+pair);}
 bounds(2,4);await submit();assert(sequence.length===1&&sequence[0][0]==='translate'&&sequence[0][1].mode==='range'&&sequence[0][1].first_page===2&&sequence[0][1].last_page===4&&!sequence[0][1].include_next_page,'explicit range without spread expansion');sequence.length=0;
 book.cards[1]=[{id:'edited',original:'',note:'keep'}];
 book.page=0;spreadView=true;pairOffset=0;show();selectedCards.add('a');
 document.querySelector('.card[data-card="edited"]').dispatchEvent(new MouseEvent('dblclick',{bubbles:true}));
 const translateButton=el('translateEditing'),sourceInput=el('editor').querySelector('[name=original]');
 assert(translateButton.disabled,'empty card cannot start translation');
 sourceInput.value='edited source';sourceInput.dispatchEvent(new Event('input',{bubbles:true}));
 assert(!translateButton.disabled,'typing the original enables translation immediately');
 const editorFetch=window.fetch;let rejectSave=true,savedCardPage=null;
 window.fetch=async(url,options)=>{
  if(url!=='/save')return editorFetch(url,options);
  savedCardPage=JSON.parse(options.body);
  return rejectSave?new Response('save failed',{status:500}):Response.json({});
 };
 await translateButton.onclick();
 assert(el('editor').open&&!el('aiWorkDialog').open&&!el('editorTranslationError').hidden&&sourceInput.value==='edited source','failed save leaves the edit available for retry');
 rejectSave=false;await translateButton.onclick();window.fetch=editorFetch;
 assert(savedCardPage.card_page===1&&savedCardPage.cards[0].original==='edited source','latest edited source saved to its own page');
 assert(!el('editor').open&&el('aiWorkDialog').open&&form.elements.scope.value==='cards'&&!el('aiDoOcr').checked&&el('aiDoTranslation').checked&&!sequence.length,'editor opens translation setup and waits for confirmation');
 await submit();
 assert(sequence.length===1&&sequence[0][1].cards.join(',')==='edited','only the edited card reaches translation');
 sequence.length=0;
 // The standalone list can configure book jobs without loading a book into the viewer.
 const viewerBook=book,oldWatch=watchBatch,fieldFetch=window.fetch,batchRequests=[];
 await showLibrary();book=null;librarySelected.clear();librarySelected.add('fixture');watchBatch=async()=>{};
 const bookInfo=[{book:'fixture',title:'First',source_language:'ja',target_language:'ko',page_count:12}];
 window.fetch=async(url,options)=>{
  if(url==='/batch-options')return Response.json(bookInfo);
  if(url==='/batch-start'){batchRequests.push(JSON.parse(options.body));return Response.json({running:true});}
  return fieldFetch(url,options);
 };
 await configureBatch();assert(el('aiWorkDialog').open&&!el('aiScopeOptions').hidden&&form.elements.scope.value==='book'&&el('aiPageRow').hidden&&el('aiMakeReading').checked&&el('aiMakeTranslation').checked,'list offers whole-book, cardless and range scopes');
 el('aiMakeTranslation').click();el('aiMakeReading').click();assert(el('aiWorkStart').disabled,'empty batch output selection blocked');
 el('aiMakeReading').click();await submit();assert(batchRequests[0].fields.join(',')==='reading'&&batchRequests[0].books.join(',')==='fixture','reading-only batch without provider');
 await configureBatch();form.elements.engine.value='local';form.onchange();await wait(20);el('aiLocalModel').value='/models/other.gguf';el('aiOverwrite').click();await submit();
 assert(batchRequests.at(-1).local_model==='/models/other.gguf'&&batchRequests.at(-1).overwrite===false,'batch uses selected local model and empty-fields policy');
 await configureBatch();form.elements.engine.value='xai';chooseProvider('xai');await wait(20);el('aiApiModel').value='grok-4.7';
 await submit();assert(el('aiWorkDialog').open&&batchRequests.length===2,'API readiness failure prevents batch start');
 savedKey=true;await submit();assert(batchRequests.at(-1).engine==='xai'&&batchRequests.at(-1).api_model==='grok-4.7','batch uses selected API model');
 await configureBatch();form.elements.engine.value='xai';chooseProvider('openai');await wait(20);
 await submit();assert(batchRequests.at(-1).engine==='openai'&&batchRequests.at(-1).api_model==='gpt-6-luna','list passes visible Luna instead of a hidden default');
 assert(batchRequests.at(-1).api_reread===true,'list passes the image reading choice');
 await configureBatch();form.elements.engine.value='xai';form.onchange();await el('aiEngineSettings').onclick();
 await el('apiDeleteKey').onclick();await el('apiSettingsClose').onclick();
 assert(!openai.key_saved&&savedKey&&[...models.options].map(o=>o.value).join(',')==='gpt-6-luna,gpt-6.1-terra,gpt-6.2-sol,@custom','clear account models but retain presets and manual entry');
 openai.key_path='E:/fixture/Configs/OpenAI/openai.dpapi';openai.key_saved=true;
 await el('aiEngineSettings').onclick();
 assert(el('apiKeyMode').value==='custom'&&el('apiKeyPath').value===openai.key_path&&el('apiKeyPathState').textContent.includes(openai.key_path),'custom OpenAI key file is identified');
 assert(el('apiKey').getClientRects().length&&!el('apiDeleteKey').hidden,'shared key replacement and deletion are available');
 const realConfirm=window.confirm;let confirmed=[];
 window.confirm=msg=>{confirmed.push(msg);return false;};
 await el('apiDeleteKey').onclick();
 assert(openai.key_saved&&confirmed.at(-1).includes(openai.key_path),'cancel shared file deletion');
 window.confirm=msg=>{confirmed.push(msg);return true;};
 el('apiKey').value='sk-overwrite-fixture';await el('apiKey').onchange();
 assert(calls.at(-1).args.key_path===openai.key_path&&confirmed.at(-1).includes('교체')&&!el('apiKey').value,'confirm shared replacement and clear the key field');
 await el('apiDeleteKey').onclick();assert(!openai.key_saved&&confirmed.at(-1).includes('삭제'),'confirm deleting only the selected file');
 window.confirm=realConfirm;
 el('apiKeyMode').value='default';el('apiKeyMode').onchange();
 assert(el('apiKey').disabled&&!el('apiPathApply').disabled,'key actions wait for a path switch');
 await el('apiPathApply').onclick();
 assert(openai.key_path===''&&!el('apiKey').disabled&&el('apiKeyPathRow').hidden,'app default key location');
 el('apiKeyMode').value='custom';el('apiKeyMode').onchange();el('apiKeyPath').value='E:/fixture/another.dpapi';el('apiKeyPath').oninput();
 await el('apiPathApply').onclick();
 assert(openai.key_path==='E:/fixture/another.dpapi'&&calls.at(-1).args.api_key===''&&!calls.at(-1).args.clear_key,'path change alone never transfers a key');
 await el('apiSettingsClose').onclick();
 chooseProvider('xai');await el('aiEngineSettings').onclick();
 assert(el('apiKey').getClientRects().length&&!el('apiDeleteKey').hidden&&!el('apiPathOptions').hidden&&!el('apiKeyPath').value,'Grok has independent key file controls');
 await el('apiSettingsClose').onclick();
 chooseProvider('xai');await wait(20);assert(models.textContent.includes('grok-4.7'),'Grok model options survive OpenAI deletion');el('aiWorkCancel').click();
 bookInfo.push({book:'second',title:'Second',source_language:'en',target_language:'ko',page_count:4});
 const second=document.createElement('button');second.dataset.libraryBook='second';el('libraryList').append(second);librarySelected.add('second');
 await configureBatch();el('aiCorrectionBook').value='second';el('aiCorrections').click();
 assert(hostMessages.at(-1)==='corrections:second','work corrections open for chosen book');
 form.elements.engine.value='cli';el('aiCliEngine').value='grok';el('aiGrokExecutable').value='C:/fixture/grok.exe';form.onchange();
 assert(!el('aiCorrectionBookRow').hidden,'CLI keeps book selection for corrections');
 el('aiCorrections').click();assert(hostMessages.at(-1)==='corrections:second','Grok CLI opens selected book glossary');
 el('aiDoOcr').click();form.elements.existing.value='keep';await submit();
 const batch=batchRequests.at(-1);
 assert(batch.ocr_model==='auto'&&batch.fields.includes('reading'),'mixed books retain reading for eligible books with automatic OCR');
 assert(batch.books.join(',')==='fixture,second'&&batch.engine==='grok'&&batch.grok_executable==='C:/fixture/grok.exe'&&batch.modes.join(',')==='ocr,translation'&&batch.ocr_existing==='keep','multi-book extraction then translation uses selected CLI');
 await configureBatch();chooseScope('range');bounds(3,5);assert(el('aiWorkStart').disabled&&el('aiRangeLast').max==='4','shared range bound uses shortest volume');bounds(3,4);await submit();
 assert(batchRequests.at(-1).scope==='range'&&batchRequests.at(-1).first_page===3&&batchRequests.at(-1).last_page===4,'batch forwards inclusive bounds');
 await configureBatch();chooseScope('cardless');assert(!el('aiOcrModelRow').hidden,'cardless OCR offers model selection');chooseOcrModel('en');
 assert(el('aiWorkTarget').textContent.endsWith('en-ko'),'forced English model previews en-ko for every selected volume');
 assert(reading.disabled&&!reading.checked,'English OCR disables reading for every selected book');await submit();
 assert(batchRequests.at(-1).ocr_model==='en'&&batchRequests.at(-1).fields.join(',')==='translation','forced English OCR excludes reading from the batch');
 assert(batchRequests.at(-1).scope==='cardless'&&batchRequests.at(-1).modes.join(',')==='ocr,translation','list can extract and translate only cardless pages');
 bookInfo.splice(0,1);librarySelected.delete('fixture');await configureBatch();
 assert(reading.getClientRects().length&&reading.disabled&&!reading.checked,'non-Japanese books only offer translation');
 form.elements.engine.value='cli';el('aiCliEngine').value='codex';form.onchange();await submit();assert(batchRequests.at(-1).engine==='codex'&&batchRequests.at(-1).fields.join(',')==='translation','Codex and supported fields reach batch dispatch');
 watchBatch=oldWatch;window.fetch=fieldFetch;book=viewerBook;hideLibrary();
 startOcr('region',[20,30,40,50]);assert(!el('aiRegionRow').hidden&&form.elements.scope.value==='region','region extraction uses shared setup');el('aiWorkX').click();
 openApi();chooseProvider('openai');await wait(30);
 models.value='gpt-6-luna';reread.checked=false;el('aiOverwrite').checked=false;
 const jobsBefore=sequence.length,checksBefore=calls.filter(c=>c.url==='/api-translation-ready').length;
 await el('aiWorkSave').onclick();
 assert(!el('aiWorkDialog').open&&sequence.length===jobsBefore&&calls.filter(c=>c.url==='/api-translation-ready').length===checksBefore,'saving preferences never starts a job or preflight');
 startTranslation();await wait(30);
 assert(form.elements.engine.value==='xai'&&el('aiApiProvider').value==='openai'&&models.value==='gpt-6-luna'&&!reread.checked&&!el('aiOverwrite').checked,'saved Luna options restored for translation');
 models.value='@custom';form.onchange();
 const manual=el('aiCustomModel');
 assert(manual.getClientRects().length&&!manual.disabled,'manual model ID is visible');
 manual.value='bad id';await submit();await el('aiWorkSave').onclick();
 assert(el('aiWorkDialog').open&&el('aiWorkError').textContent.includes('ID')&&sequence.length===jobsBefore,'invalid ID blocks both save and execution');
 manual.value='  fixture/custom-model:1  ';await el('aiWorkSave').onclick();
 startTranslation();await wait(30);
 assert(models.value==='fixture/custom-model:1'&&el('aiCustomModelRow').hidden,'manual ID restored as an option');
 openai.key_saved=true;models.value='gpt-6-luna';await submit();
 assert(sequence.at(-1)[1].api_model==='gpt-6-luna','chosen model reaches translation');
 await ReaderApp.aiWorkflow.loadPreferences();startTranslation();await wait(30);
 assert(models.value==='gpt-6-luna','last run model persists without clicking save');el('aiWorkCancel').click();
 el('aiToolsButton').click();el('aiDoOcr').checked=true;chooseOcrModel('ai');
 form.elements.engine.value='xai';chooseProvider('openai');await wait(30);
 assert(fixedControls()&&visionModels.getClientRects().length&&visionModels.getBoundingClientRect().top>=el('aiOcrModel').getBoundingClientRect().bottom,'vision model directly below OCR model');
 visionModels.value='gpt-6.2-sol';await el('aiWorkSave').onclick();
 book.page=0;spreadView=true;pairOffset=0;reverseSpread=true;
 ocrResult={errors:[],result_cards:['fresh1','fresh2'],cancelled:false};
 sequence.length=0;await el('pageAiRead').onclick();
 assert(sequence.length===1&&sequence[0][1].vision_translate&&sequence[0][1].include_next_page&&sequence[0][1].existing==='replace'&&sequence[0][1].ocr_model==='ai','quick page replaces visible spread');
 assert(sequence[0][1].api_model==='gpt-6.2-sol','Sol default for OCR and translation of replacement IDs only');
 startTranslation();await wait(30);assert(!visionModels.getClientRects().length,'translation only hides vision model');
 el('aiDoOcr').checked=true;chooseOcrModel('ai');await wait(30);visionModels.value='gpt-6.1-terra';await el('aiWorkSave').onclick();
 el('aiToolsButton').click();el('aiDoOcr').checked=true;chooseOcrModel('ai');await wait(30);
 assert(visionModels.value==='gpt-6.1-terra','global vision model restored in the work dialog');
 sequence.length=0;await submit();
 assert(sequence.length===1&&sequence[0][1].vision_translate&&sequence[0][1].api_model==='gpt-6.1-terra','work dialog sends one request with the global vision model');
 startTranslation();await wait(30);assert(models.value==='gpt-6-luna','automatic reading leaves the text model intact');el('aiWorkCancel').click();
 spreadView=false;sequence.length=0;await el('pageAiRead').onclick();
 assert(sequence.length===1&&sequence[0][1].vision_translate&&!sequence[0][1].include_next_page&&sequence.every(([,args])=>args.api_model==='gpt-6.1-terra'),'saved shortcut model for single page');
 ocrResult={errors:[{message:'failed'}]};sequence.length=0;await el('pageAiRead').onclick();
 assert(sequence.length===1&&sequence[0][0]==='ocr','no translation after failed replacement');
 translationWatchActive=true;el('aiToolsButton').click();assert(!el('aiWorkDialog').open&&hostMessages.at(-1)==='progress-translation','toolbar returns to existing work progress');translationWatchActive=false;
 runOcr=realRunOcr;
 const job={id:'vision',running:true,completed:0,total:1,errors:[]};
 const previousFetch=window.fetch;
 window.fetch=async(url,options)=>{
  if(url==='/ocr-start')return new Response(JSON.stringify(job));
  if(url==='/ocr-status')return new Response(JSON.stringify({...job,running:false,completed:1,message:'완료'}));
  if(url==='/load')return Response.json(book);return previousFetch(url,options);
 };
 const extraction=runOcr({book:book.book,page:0,mode:'page',ocr_model:'ai',engine:'openai'});
 await wait(60);
 assert(ReaderApp.ocr.running&&hostMessages.at(-1)==='progress-ocr'&&!document.querySelector('dialog:modal'),'AI OCR uses separate progress window');
 turn(1);
 assert(book.page===1,'can turn pages during extraction');
 el('aiToolsButton').click();
 assert(hostMessages.at(-1)==='progress-ocr','reopen extraction progress');
 await extraction;
 assert(book.page===1&&!ReaderApp.ocr.running,'completion keeps the new reading page');
 for(const [id,provider] of [['toolsOpenAI','openai'],['toolsGrok','xai']]){
  el('toolsButton').click();
  await el(id).onclick();
  assert(!el('toolsDialog').open&&el('apiSettingsDialog').open&&calls.at(-1).args.provider===provider,'settings shortcut '+provider);
  await el('apiSettingsClose').onclick();
 }
 el('toolsButton').click();el('toolsLocalEngine').click();await wait(50);
 assert(el('engineDialog').open&&!el('toolsDialog').open,'local model settings shortcut');
 el('closeEngine').click();
 assert(!testErrors.length,testErrors.join('; '));document.body.innerHTML='<pre id="test-result">PASS: unified task checkboxes, scopes/new card IDs, extract then translate, cancel/failure stop, Grok shortcut/key/model settings, secret input clearing and save failure</pre>';
})().catch(error=>{document.body.innerHTML='<pre id="test-result"></pre>';el('test-result').textContent='FAIL: '+error.stack+'\n'+testErrors.join('\n');});
