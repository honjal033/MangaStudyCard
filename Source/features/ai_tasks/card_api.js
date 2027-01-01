/** cardApi — dependencies: aiWorkflow, cardDocument, cardEditor, imports, regions, selection, session, toolbar, translation, transport, viewer. */
ReaderApp.define('cardApi', app => {
 'use strict';
 const el=id=>app.session.el(id),api=(path,data)=>app.transport.api(path,data);
 let scheduled=false,defaultsRequest=null,latest=null,settingsVersion=0,savedReading=true,dictionaryReady=true;
 const providers=()=>app.aiWorkflow.apiProviders;
 const cli=value=>['codex','grok','antigravity','gemini','claude'].includes(value?.provider);
 const ready=value=>cli(value)||value?.key_saved;
 const title=value=>cli(value)?value.model:providers()[value?.provider]?.vendor+' · '+value?.model;
 function showDefaults(value){
  latest=value;
  const text=ready(value)?title(value)+(cli(value)?'':' · 유료'):'AI 설정 필요';
  el('cardApiModel').textContent=text;
  el('boxApiRead').title=el('contextApiRead').title=text+' · 박스 AI 판독·번역';
 }
 function readDefaults(){
  if(!defaultsRequest)defaultsRequest=api('api-translation-defaults',{}).then(value=>{
   if(cli(value)||providers()[value.provider])showDefaults(value);
   return value;
  }).finally(()=>{defaultsRequest=null;});
  return defaultsRequest;
 }
 function location(page){
  const book=app.session.book;
  if(!book)return null;
  return {book:book.book,page,ref:book.refs[page],language_revision:book.language_revision};
 }
 function matches(where){
  const book=app.session.book;
  return where&&book?.book===where.book&&book.refs[where.page]===where.ref&&book.language_revision===where.language_revision&&
         (where.page===book.page||(app.viewer.hasSecondPage()&&where.page===book.page+1));
 }
 function prepareMenu(){
  void readDefaults().catch(()=>showDefaults(null));
 }
 function prepareEditor(card){
  const read=el('cardApiRead');
  read.title=card.bbox?'박스 판독·번역 · 선택한 AI로 박스 이미지를 읽고 번역합니다.':'영역 지정 후 판독·번역 · 이미지에서 읽을 부분을 드래그하세요.';
  read.setAttribute('aria-label',card.bbox?'박스 AI 판독·번역':'영역 지정 후 AI 판독·번역');
  void readDefaults().catch(()=>showDefaults(null));
 }
 function supportsReading(){
  const book=app.session.book;
  return dictionaryReady&&(book?.source_language||'ja')==='ja'&&(book?.target_language||'ko')==='ko';
 }
 function setupBusy(active){
  for(const id of ['cardApiProvider','cardApiSave','cardApiCredentials','cardApiDefaultModel'])el(id).disabled=active;
  el('cardApiReading').disabled=active||!supportsReading();
 }
 async function setupProvider(){
  const provider=el('cardApiProvider').value,version=++settingsVersion;
  setupBusy(true);el('cardApiError').textContent='';
  const input=el('cardApiDefaultModel');input.value='';el('cardApiKeyState').textContent='';
  try{
   const value=await api('api-translation-settings',{provider});
   if(version!==settingsVersion)return;
   input.value=input.defaultValue=latest?.provider===provider?latest.model:value.model;
   const models=new Set([value.model,...providers()[provider].models].filter(id=>app.aiWorkflow.listedModel(provider,id)));
   el('cardApiModels').replaceChildren(...[...models].map(id=>new Option(id,id)));
   el('cardApiKeyState').textContent=value.key_saved?'API 키 저장됨':'API 설정에서 키를 등록하세요.';
  }catch(error){el('cardApiError').textContent=error.message;}
  finally{if(version===settingsVersion)setupBusy(false);}
 }
 async function openSetup(){
  el('boxContext').hidden=true;
  const dialog=el('cardApiDefaults');
  if(dialog.open)return;
  dialog.showModal();setupBusy(true);
  el('cardApiError').textContent='';
  const version=++settingsVersion;
  try{
   const value=await readDefaults();
   if(version!==settingsVersion||!dialog.open)return;
   if(cli(value)){
    dialog.close();
    el('aiToolsButton').click();
    return;
   }
   el('cardApiProvider').value=value.provider;
   dictionaryReady=value.reading_available!==false;
   el('cardApiReading').title=dictionaryReady?'':'설정 → 모델 설치에서 일본어 음역 사전을 설치해 주세요.';
   savedReading=value.make_reading!==false;
   el('cardApiReading').checked=supportsReading()&&savedReading;
   await setupProvider();
  }catch(error){el('cardApiError').textContent=error.message;setupBusy(false);}
 }
 async function saveSetup(event){
  event.preventDefault();
  if(el('cardApiSave').disabled)return;
  const provider=el('cardApiProvider').value,input=el('cardApiDefaultModel');
  setupBusy(true);el('cardApiCancel').disabled=true;
  try{
   if(input.value.trim()!==input.defaultValue){
    await api('api-translation-configure',{provider,model:input.value.trim()});
   }
   const make_reading=supportsReading()?el('cardApiReading').checked:savedReading;
   const result=await api('api-translation-defaults',{provider,make_reading,model:input.value.trim()});
   await app.aiWorkflow.loadPreferences();
   showDefaults(result);
   el('aiApiProvider').value=provider;
   el('cardApiDefaults').close();
  }catch(error){el('cardApiError').textContent=error.message;}
  finally{setupBusy(false);el('cardApiCancel').disabled=false;}
 }
 async function execute(where,preferred,card,region){
  try{await app.cardDocument.checkFailedSaves(false,where.book);}
  catch(error){app.transport.message('저장되지 않은 카드가 있어 판독을 취소했습니다. '+error.message);return;}
  if(!matches(where)){app.transport.message('페이지 또는 언어가 변경되어 판독을 취소했습니다.');return;}
  if(app.translation.translationWatchActive){app.imports.host.postMessage('progress-translation');return;}
  const request={...where,...region,mode:'api_region',engine:preferred.provider,api_model:preferred.model};
  if(card){request.card=card.id;request.expected_box=card.expected_box;}
  const state=await app.translation.runTranslation(request);
  if(!state||state.cancelled||state.review_required||!matches(where))return;
  const id=state.result_card||card?.id;
  const saved=app.session.book.cards[where.page]?.find(item=>item.id===id);
  if(!saved)return;
  app.selection.select(id,false);
 }
 async function start(where,card=null,editor=false){
  if(scheduled||!matches(where))return;
  if(app.translation.translationWatchActive){app.imports.host.postMessage('progress-translation');return;}
  const selected=card?{id:card.id,expected_box:card.bbox?{bbox:[...card.bbox],iw:card.iw,ih:card.ih}:null}:null;
  scheduled=true;el('boxContext').hidden=el('cardContext').hidden=true;
  try{
   const shown=latest;
   const preferred=await readDefaults();
   if(!matches(where)||(editor&&(!el('editor').open||app.session.editing!==card)))return;
   if(!ready(preferred)){await openSetup();return;}
   if(ready(shown)&&title(shown)!==title(preferred)){
    throw Error('기본 모델이 '+title(preferred)+'로 바뀌었습니다. 확인 후 다시 실행해 주세요.');
   }
   const run=()=>{
    if(!matches(where))return;
    if(selected?.expected_box)return execute(where,preferred,selected,null);
    if(app.regions.startAction(where.page,'▣ AI 판독·번역',region=>execute(where,preferred,selected,region))){
     app.transport.message(title(preferred)+' · 드래그한 영역만 전송합니다.'+(cli(preferred)?'':' 사용 요금이 발생합니다.')+' 우클릭 또는 Esc로 취소합니다.');
    }
   };
   if(editor)await app.cardEditor.withSavedCard(run);else await run();
  }catch(error){
   if(editor&&el('editor').open){el('editorTranslationError').hidden=false;el('editorTranslationError').textContent=error.message;}
   else app.transport.message(error.message);
  }finally{scheduled=false;}
 }
 function mount(){
  app.toolbar.setToolbarIcon(el('boxApiRead'),'aiTools','박스 AI 판독·번역','박스 AI 판독·번역');
  app.toolbar.setToolbarIcon(el('cardApiRead'),'aiRead','박스 AI 판독·번역','박스 판독·번역');
  app.toolbar.setToolbarIcon(el('translateEditing'),'aiTools','원문 AI 번역','이 카드의 원문을 저장하고 번역 작업창을 엽니다.');
  const selector=el('cardApiProvider');
  for(const [value,info] of Object.entries(providers()))selector.add(new Option(info.label,value));
  app.toolbar.setSettingsAction(el('cardApiSettings'),'기본 설정');
  app.toolbar.setSettingsAction(el('cardApiCredentials'),'API 설정');
  el('cardApiSettings').onclick=el('boxApiSettings').onclick=openSetup;
  el('cardApiRead').onclick=()=>start(location(app.cardEditor.editingPage),app.session.editing,true);
  el('cardApiCancel').onclick=()=>el('cardApiDefaults').close();
  el('cardApiDefaults').oncancel=event=>{if(el('cardApiCancel').disabled)event.preventDefault();};
  el('cardApiForm').onsubmit=saveSetup;
  selector.onchange=setupProvider;
  el('cardApiCredentials').onclick=async()=>{
   el('apiSettingsDialog').addEventListener('close',()=>{if(el('cardApiDefaults').open)void setupProvider();},{once:true});
   await app.aiWorkflow.openSettings(selector.value);
  };
 }
 return {mount,prepareEditor,prepareMenu,openSetup,readCard:(card,page)=>start(location(page),card)};
});
