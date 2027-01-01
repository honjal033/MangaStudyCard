/** aiWorkflow — dependencies: batch, cardDocument, imports, ocr, regions, selection, session, subtitleState, toolbar, translation, transport, viewer. */
ReaderApp.installers.install_ai_workflow = app => app.define('aiWorkflow', app => {
/* Shared extraction/translation setup and explicit current-page action. */
'use strict';
const style=document.createElement('style');style.textContent=`
#aiSizeDialog{width:min(460px,92vw)}
#aiSizeControls{display:grid;grid-template-columns:auto minmax(0,1fr) 4.5em;align-items:center;gap:16px 12px;border:0;padding:10px 0;margin:0}
#aiSizeControls input{min-width:0;width:100%;box-sizing:border-box;accent-color:#a5bf92}
#aiSizeControls input[type=number]{background:#171c18;color:inherit;border:1px solid #556354;border-radius:4px;padding:6px;text-align:center}
#aiSizeMessage{color:#f0b5aa}
#aiVisionPickers:not([hidden]) + #aiPageModelRow{margin-top:8px}
#aiOcrModelRow .ai-engine-types{margin:10px 0 8px}
#aiOcrModelRow .ai-engine-types label{margin:0}
#aiSubtitleFont{grid-column:2/-1;min-width:0;background:#171c18;color:inherit;border:1px solid #556354;border-radius:4px;padding:6px}
#aiWorkDialog,#apiSettingsDialog{width:min(610px,94vw)}.ai-heading{display:flex;align-items:center;justify-content:space-between;gap:12px}.ai-heading h3{margin:6px 0}.ai-heading button{padding:3px 9px;font-size:22px}.ai-inline{display:flex;align-items:center;gap:16px;flex-wrap:wrap}.ai-inline label{display:flex;align-items:center;gap:6px}#apiSettingsDialog input{width:100%;padding:8px;background:#171c18;border:1px solid #556354;color:inherit;border-radius:4px}#apiSettingsDialog label{display:block;margin:14px 0}#aiWorkDialog fieldset{margin:12px 0;padding:12px;border:1px solid #50594e}#aiWorkDialog fieldset>label{display:block;margin:7px 0}.api-note{font-size:13px;line-height:1.6;color:#b9c3b5}#apiSettingsStatus,#aiWorkError{color:#f0b5aa;min-height:1.4em}#apiKeyState{font-size:12px;color:#b9c3b5}
#aiRangeBounds input{width:6em;padding:5px;background:#171c18;color:inherit;border:1px solid #556354;border-radius:4px}
#apiKeyMode{padding:6px;color:inherit;background:#171c18;border:1px solid #556354;border-radius:4px}
#apiKeyPathState{overflow-wrap:anywhere;margin:6px 0}
.ai-engine-types{gap:6px;margin-top:12px}.ai-engine-types label{padding:6px 12px;border:1px solid #50594e;border-radius:5px;cursor:pointer}.ai-engine-types label:has(:checked){background:#303d30;border-color:#839b7c}
.ai-engine-list{margin-top:8px}.ai-engine-list label{display:flex;align-items:center;gap:8px}.ai-engine-list :is(select,input:not([type="checkbox"])){flex:1;min-width:0;width:100%;padding:6px;color:inherit;background:#171c18;border:1px solid #556354;border-radius:4px}.ai-engine-list label+label{margin-top:8px}

`;document.head.append(style);
const dialog=document.createElement('dialog');dialog.id='aiWorkDialog';dialog.className='work-dialog';dialog.innerHTML=`
<form id="aiWorkForm"><div class="ai-heading"><h3>원문 추출·번역</h3><button type="button" id="aiWorkX" aria-label="닫기">×</button></div><p id="aiWorkTarget" aria-live="polite"></p>
<fieldset id="aiTaskSelection"><legend>작업 선택</legend><div class="ai-inline"><label><input type="checkbox" id="aiDoOcr" aria-controls="aiOcrModelRow">원문 추출</label><label><input type="checkbox" id="aiDoTranslation">번역</label></div>
<div id="aiOcrModelRow" class="ai-engine-list" hidden><label>OCR 모델 <select id="aiOcrModel"><option value="ja">ja - Manga OCR</option><option value="en">en - PaddleOCR (PP-OCRv5 mobile)</option><option value="ai">AI 자동 판독 · 선택한 API / CLI</option><option value="auto" hidden>작품별 원문 언어에 맞춤</option></select></label>
 <div id="aiVisionPickers" hidden></div>
 <button id="ocrInstall" type="button">OCR 모델 설치</button>
 <label id="aiPageModelRow">자동 판독 모델 <select id="aiPageModel"></select></label>
 <label id="aiPageCustomRow" hidden>자동 판독 모델 ID <input id="aiPageCustom" type="text" maxlength="160" autocomplete="off"></label>
</div>
<p id="aiOcrLanguageHint" class="api-note" hidden>실행하면 선택한 작품의 언어를 영어 → 한국어로 설정합니다.</p>
</fieldset>
<fieldset id="aiTranslationOptions"><legend>생성 항목</legend><div id="aiGeneratedFields" class="ai-inline"><label id="aiReadingOption"><input type="checkbox" id="aiMakeReading" checked>음역 생성 · ja-ko</label><button type="button" id="readingInstall" hidden>음역 사전 설치</button><label><input type="checkbox" id="aiMakeTranslation" checked>번역 생성</label></div><p class="api-note" id="aiReadingOnlyNotice" hidden>음역은 로컬 발음 변환기로 생성하며 번역 모델이나 API 키를 사용하지 않습니다.</p><div id="aiTranslationEngineOptions"><p id="aiVisionNotice" class="api-note" hidden></p><div class="ai-inline ai-engine-types" role="group" aria-label="번역 방식">
 <label><input type="radio" name="engine" value="local" aria-controls="aiLocalEngines" checked>로컬</label>
 <label><input type="radio" name="engine" value="xai" aria-controls="aiApiEngines">API</label>
 <label><input type="radio" name="engine" value="cli" aria-controls="aiCliEngines">CLI</label>
</div>
<div id="aiLocalEngines" class="ai-engine-list"><label>로컬 모델 <select id="aiLocalModel"><option value="">설정된 로컬 모델</option></select></label></div>
<div id="aiApiEngines" class="ai-engine-list" hidden>
 <label>API 서비스 <select id="aiApiProvider"><option value="xai">Grok API (xAI)</option><option value="openai">OpenAI API (Codex)</option></select></label>
 <label id="aiApiModelRow">단순 번역 모델 <select id="aiApiModel"><option value="">Grok API</option></select></label>
 <label id="aiCustomModelRow" hidden>모델 ID <input id="aiCustomModel" type="text" maxlength="160" autocomplete="off" placeholder="사용할 모델 ID를 직접 입력하세요"></label>
 <p class="api-note" id="aiModelGuide" hidden>Luna · 선명한 인쇄물과 단순 추출<br>Terra · 일본어 세로쓰기와 말풍선 구분<br>Sol · 흐릿한 글자, 손글씨와 복잡한 문맥</p>
 <label><input type="checkbox" id="aiApiReread" checked aria-describedby="aiApiNotice">불분명한 원문 이미지 재판독</label></div>
<div id="aiCliEngines" class="ai-engine-list" hidden><label>CLI 엔진 <select id="aiCliEngine"><option value="codex">Codex CLI</option><option value="antigravity">Antigravity CLI</option><option value="gemini">Gemini CLI</option><option value="claude">Claude Code CLI</option><option value="grok">Grok Build CLI</option></select></label>
 <div id="aiGrokPathRow" hidden><label>Grok 실행 파일 <input id="aiGrokExecutable" type="text" placeholder="비워 두면 자동으로 찾기"></label></div>
 <p class="api-note" id="aiCliNotice"></p></div><p class="api-note">빈 번역은 자동 적용합니다. 기존 번역은 비교창에서 선택합니다.</p><p class="api-note" id="aiApiNotice" hidden>최대 20개 카드의 원문을 묶어 작품 교정문과 한 번에 전송합니다. 원문이 길면 나눠 처리합니다. API 사용량 요금이 발생합니다. 공통 교정은 로컬 AI 전용입니다.</p><div id="aiCorrectionBookRow" class="ai-engine-list" hidden><label>교정문을 편집할 책 <select id="aiCorrectionBook"></select></label></div><div class="ai-inline"><button type="button" id="aiEngineSettings"></button><button type="button" id="aiCommonCorrections"></button><button type="button" id="aiCorrections"></button></div></div><label><input type="checkbox" id="aiOverwrite" checked>선택한 항목의 기존 내용도 다시 작성</label></fieldset>
<fieldset id="aiScopeOptions"><legend>작업 범위</legend><label id="aiPageRow"><input type="radio" name="scope" value="page" checked>현재 페이지</label><label><input type="radio" name="scope" value="book">책 전체</label>
<label><input type="radio" name="scope" value="cardless">카드가 없는 페이지만</label>
<p id="aiCardlessHint" class="api-note" hidden>카드가 0장인 쪽에서 원문을 추출합니다. 번역을 함께 선택하면 새 카드만 번역합니다.</p>
<label><input type="radio" name="scope" value="range">페이지 구간 지정</label>
<label id="aiResumeRow" hidden><input type="radio" name="scope" value="resume"><span></span></label>
<p id="aiResumeHint" class="api-note" hidden></p>
<div id="aiRangeBounds" class="ai-inline" hidden><label>시작 쪽 <input type="number" id="aiRangeFirst" min="1" required disabled></label><label>끝 쪽 <input type="number" id="aiRangeLast" min="1" required disabled></label><small id="aiRangeHint"></small></div>
<label id="aiCardsRow"><input type="radio" name="scope" id="aiScopeCards" value="cards">선택 카드 영역</label><label id="aiEmptyRow"><input type="radio" name="scope" value="empty">빈 원문 영역 · 책 전체</label><label id="aiRegionRow" hidden><input type="radio" name="scope" value="region">방금 지정한 영역</label></fieldset>
<fieldset id="aiOcrOptions"><legend>추출 시 기존 카드 처리</legend><label><input type="radio" name="existing" value="replace" checked>기존 카드 삭제 후 새로 추출</label><label><input type="radio" name="existing" value="keep">기존 카드 유지하고 추출</label><p class="api-note">새로 추출은 대상 카드의 음역·번역·주석도 교체합니다. 실패한 카드는 유지합니다.</p></fieldset>
<p class="api-note">설정 저장은 작업을 시작하지 않습니다. 작업 범위는 저장하지 않습니다.</p>
<p id="aiWorkError" role="status"></p><div class="work-actions"><button type="button" id="aiWorkSave">설정 저장</button><button type="submit" id="aiWorkStart">번역 실행</button><button type="button" id="aiWorkCancel">취소</button></div></form>`;document.body.append(dialog);
const settings=document.createElement('dialog');settings.id='apiSettingsDialog';settings.innerHTML=`
<div class="ai-heading"><h3 id="apiSettingsTitle"></h3><button type="button" id="apiSettingsX" aria-label="닫기">×</button></div>
<p class="api-note" id="apiKeyHint"></p>
<div id="apiPathOptions" hidden>
 <div class="ai-inline">
  <label>키 저장 경로 <select id="apiKeyMode"><option value="default">기본 경로 (앱 전용)</option><option value="custom">지정 경로 (.dpapi)</option></select></label>
  <button type="button" id="apiPathApply">경로 적용</button>
 </div>
 <label id="apiKeyPathRow">키 파일 경로<input type="text" id="apiKeyPath" placeholder="파일명까지 포함한 .dpapi 전체 경로" autocomplete="off" spellcheck="false"></label>
 <p id="apiKeyPathState" class="api-note"></p>
</div>
<label id="apiKeyEntry">API 키<input id="apiKey" type="password" autocomplete="new-password"></label>
<p id="apiKeyState"></p><button type="button" id="apiDeleteKey" hidden>저장된 키 삭제</button>
<label>모델 ID · 목록 선택 또는 직접 입력<input id="apiModel" type="text" list="apiModelList" autocomplete="off"></label><datalist id="apiModelList"></datalist>
<button type="button" id="apiLoadModels">모델 목록 불러오기 · 연결 확인</button>
<p class="api-note"><span id="apiServer"></span><br>키와 모델은 자동 저장됩니다. 키 파일 경로는 ‘경로 적용’을 눌러 저장하세요. 키는 현재 Windows 계정으로 암호화해 보관하며 카드 파일에 포함하지 않습니다.</p>
<p id="apiSettingsStatus" role="status"></p><div class="work-actions"><button type="button" id="apiSettingsClose">닫기</button></div>`;document.body.append(settings);
let snapshot=null,running=false,settingsBusy=false;
let optionalOcr=false;
let activeVision=false, previousEngine=null;
let visibleEngine = '', localChoicesRequest = 0, apiChoicesRequest = 0;
const listedModel=(provider,id)=>provider!=='openai'||!/^gpt-5\.3(?:$|[-.])/i.test(id);
const openaiModels=models=>[...new Set(['gpt-6-luna','gpt-6.1-terra','gpt-6.2-sol',...models])].filter(id=>listedModel('openai',id));
const customChoice='@custom';
const visionOpenAiDefault='gpt-6.2-sol';
const visionSelected=()=>field('aiDoOcr').checked&&field('aiOcrModel').value==='ai';
// Keep the existing page_model key so previously saved OpenAI selections carry over.
const visionModel=(options,provider)=>provider==='openai'
 ? options?.page_model||visionOpenAiDefault
 : options?.vision_xai_model??(options?.provider==='xai'?options.api_model:'');
const apiProviders={
 xai:{label:'Grok API',vendor:'xAI',models:[],hint:'xAI 콘솔에서 키를 생성할 때 표시되는 실제 API 키를 입력하세요.'},
 openai:{label:'OpenAI API (Codex)',vendor:'OpenAI',models:openaiModels([]),hint:'OpenAI 플랫폼에서 발급한 API 키를 입력하세요. Codex CLI 로그인과 별개로 API 사용량에 따라 요금이 발생합니다.'}
};
const apiProvider=()=>app.session.el('aiApiProvider').value;
let settingsProvider=null;
const workForm = app.session.el('aiWorkForm');
let defaults=null, saving=false, preferenceVersion=0;
function visionEngine(options){
 return options?.vision_engine??(options?.engine==='cli'?options.cli:options?.engine==='xai'?options.provider:'');
}
function pageHint(){
 const engine=visionEngine(defaults);
 const name=field('aiCliEngine').querySelector('option[value="'+engine+'"]')?.textContent || (
  engine?(visionModel(defaults,engine)||'Grok API')+' · 유료':'AI 설정 필요');
 field('pageAiHint').textContent='기존 박스·카드 교체 · '+name;
}
async function loadPreferences(){
 if(dialog.open||saving)return;
 const version=++preferenceVersion;
 try{
  const value=await app.transport.api('ui-settings',{});
  if(version===preferenceVersion){defaults=value.ai_work_options||null;pageHint();}
 }catch(error){app.transport.message('번역 설정을 불러오지 못했습니다. '+error.message);}
}
void loadPreferences();
window.addEventListener('focus',loadPreferences);
const field=id=>app.session.el(id);
const engineOptions=field('aiTranslationEngineOptions');
const visionPickers=field('aiVisionPickers'),methods=engineOptions.querySelector('.ai-engine-types');
const localChoice=methods.querySelector('[value="local"]'),providerRow=field('aiApiProvider').closest('label'),cliRow=field('aiCliEngine').closest('label');
function placeEnginePickers(vision,engine){
 // Share the actual controls so the visible choices always match the submitted job.
 if(vision&&methods.parentElement!==visionPickers){
  visionPickers.append(methods,providerRow,cliRow,field('aiCliNotice'));
 }else if(!vision&&methods.parentElement===visionPickers){
  field('aiLocalEngines').before(methods);
  field('aiApiEngines').prepend(providerRow);
  field('aiCliEngines').prepend(cliRow);
  field('aiCliEngines').append(field('aiCliNotice'));
 }
 visionPickers.hidden=!vision;
 methods.setAttribute('aria-label',vision?'자동 판독 방식':'번역 방식');
 localChoice.closest('label').hidden=localChoice.disabled=vision;
 providerRow.hidden=vision&&engine!=='xai';
 cliRow.hidden=vision&&engine!=='cli';
}
function syncModelInput(){
 const vision=visionSelected();
 const custom=!vision&&field('aiApiModel').value===customChoice;
 field('aiApiModelRow').hidden=vision;
 field('aiCustomModelRow').hidden=!custom;
 field('aiCustomModel').disabled=!custom;
 field('aiModelGuide').hidden=!vision||apiProvider()!=='openai';
 const showPageModel=vision&&workForm.elements.engine.value==='xai';
 field('aiPageModelRow').hidden=!showPageModel;
 field('aiPageCustomRow').hidden=!showPageModel||field('aiPageModel').value!==customChoice;
}
function selectedApiModel(vision=false){
 const select=field(vision?'aiPageModel':'aiApiModel');
 if(select.dataset.provider!==apiProvider())return vision?visionModel(defaults,apiProvider()):'';
 if(select.value!==customChoice)return select.value;
 const input=field(vision?'aiPageCustom':'aiCustomModel');
 const value=input.value.trim();
 if(/^[A-Za-z0-9._:/-]{1,160}$/.test(value))return value;
 field('aiWorkError').textContent='모델 ID를 확인해 주세요. 영문, 숫자, 점, 밑줄, 콜론, 슬래시, 하이픈을 사용할 수 있습니다.';
 input.focus();
 return null;
}
function workOptions({remember=false,modelOptions={}}={}){
 const ocr=field('aiDoOcr').checked,translate=field('aiDoTranslation').checked;
 const provider=apiProvider(),engine=workForm.elements.engine.value,cli=field('aiCliEngine').value;
 const vision=visionSelected();
 const model=engine==='xai'&&!vision?(modelOptions.api_model??selectedApiModel()):defaults?.api_model||'';
 const readingModel=engine==='xai'&&vision
  ? modelOptions.api_model??selectedApiModel(true)
  : visionModel(defaults,provider);
 if(model===null||readingModel===null)return null;
 const options={
  existing:workForm.elements.existing.value,ocr,translate,
  ocr_model:ocr&&field('aiOcrModel').value!==snapshot.ocrModel?field('aiOcrModel').value:'auto',
  reading:field('aiMakeReading').disabled?(defaults?.reading??true):field('aiMakeReading').checked,
  make_translation:field('aiMakeTranslation').checked,overwrite:field('aiOverwrite').checked,reread:field('aiApiReread').checked
 };
 if(remember){
  if(!ocr&&defaults)options.ocr_model=defaults.ocr_model;
  if(vision||engine!=='xai')options.reread=defaults?.reread??options.reread;
  for(const key of ['existing','ocr','translate','reading','make_translation','overwrite']){
   if(defaults&&key in defaults)options[key]=defaults[key];
  }
  if(!defaults)Object.assign(options,{ocr:true,translate:true,reading:true,make_translation:true,overwrite:true});
 }
 const grokPath=field('aiGrokExecutable').value.trim();
 return {...options,
  engine:vision?defaults?.engine||'local':engine,
  provider:vision?defaults?.provider||provider:provider,
  cli:vision?defaults?.cli||'codex':cli,
  grok_path:vision?defaults?.grok_path||'':grokPath,
  local_model:vision?defaults?.local_model||'':field('aiLocalModel').value,
  api_model:model,
  page_model:provider==='openai'?readingModel:visionModel(defaults,'openai'),
  vision_xai_model:provider==='xai'?readingModel:visionModel(defaults,'xai'),
  vision_engine:vision?(engine==='cli'?cli:provider):visionEngine(defaults),
  vision_grok_path:vision&&engine==='cli'&&cli==='grok'?grokPath:defaults?.vision_grok_path??defaults?.grok_path??''
 };
}
async function storeWorkOptions(options){
 ++preferenceVersion;
 await app.transport.api('ui-settings',{ai_work_options:options});
 defaults=options;pageHint();
}
field('aiWorkSave').onclick=async()=>{
 if(running||saving||!snapshot)return;
 const ocr=field('aiDoOcr').checked,translate=field('aiDoTranslation').checked;
 if((!ocr&&!translate)||(translate&&!selectedFields().length)){
  field('aiWorkError').textContent='저장할 작업과 생성 항목을 선택해 주세요.';return;
 }
 const options=workOptions();
 if(!options)return;
 saving=true;sync();
 try{
  await storeWorkOptions(options);
  dialog.close();app.transport.message('원문 추출·번역 설정을 저장했습니다.');
 }catch(error){field('aiWorkError').textContent=error.message;}
 finally{saving=false;sync();}
};

async function refreshLocalChoices() {
 const request = ++localChoicesRequest;
 const select = app.session.el('aiLocalModel');
 try {
  const config = await app.transport.api('translation-settings', {});
  if (request !== localChoicesRequest) return;
  const selected = select.value || config.active_model_path;
  select.replaceChildren(new Option(config.active_model_path ? config.name : '번역 엔진 설정에서 모델 지정', ''));
  for (const model of config.models || []) {
   if (model.path !== config.active_model_path) select.add(new Option(model.name, model.path));
  }
  if (Array.from(select.options).some(option => option.value === selected)) select.value = selected;
 } catch {
  if (request === localChoicesRequest) select.replaceChildren(new Option('설정된 로컬 모델', ''));
 }
}

function showApiChoices(provider, model, preserveSelection = false) {
 if(apiProvider()!==provider)return;
 const select = app.session.el('aiApiModel');
 const saved=defaults?.provider===provider&&listedModel(provider,defaults.api_model)?defaults.api_model:'';
 const selected = preserveSelection && select.dataset.provider===provider ? select.value : saved||'';
 if(select.dataset.provider!==provider)field('aiCustomModel').value='';
 select.dataset.provider=provider;
 select.replaceChildren();
 if(listedModel(provider,model))select.add(new Option(model || apiProviders[provider].label, ''));
 const ids=new Set(apiProviders[provider].models);
 if(defaults?.provider===provider&&defaults.api_model&&listedModel(provider,defaults.api_model))ids.add(defaults.api_model);
 visionChoices(provider,model, preserveSelection);
 for (const id of ids) {
  select.add(new Option(id, id));
 }
 select.add(new Option('직접 입력…',customChoice));
 if (Array.from(select.options).some(option => option.value === selected)) select.value = selected;
 syncModelInput();
}

async function refreshApiChoices() {
 const request = ++apiChoicesRequest, provider=apiProvider();
 if(app.session.el('aiApiModel').dataset.provider!==provider)showApiChoices(provider,'');
 try {
  const config = await app.transport.api('api-translation-settings', {provider});
  if (request === apiChoicesRequest) showApiChoices(provider, config.model, true);
 } catch {
  if (request === apiChoicesRequest) showApiChoices(provider,'',true);
 }
}

const selectedFields=()=>[...(app.session.el('aiMakeReading').checked&&!app.session.el('aiMakeReading').disabled?['reading']:[]),...(app.session.el('aiMakeTranslation').checked?['translation']:[])];
const toolbar=app.session.el('aiToolsButton');toolbar.setAttribute('aria-controls',dialog.id);
function showWorkDialog(){if(!dialog.open)dialog.showModal();toolbar.setAttribute('aria-expanded',String(!snapshot?.books));}
dialog.addEventListener('close',()=>toolbar.setAttribute('aria-expanded','false'));
function sync(){
 const form=workForm,cardless=form.elements.scope.value==='cardless',range=form.elements.scope.value==='range';
 const ocrChoice=app.session.el('aiDoOcr');
 if(!ocrChoice.disabled)optionalOcr=ocrChoice.checked;
 ocrChoice.disabled=cardless;ocrChoice.checked=cardless||optionalOcr;
 const ocr=ocrChoice.checked,translation=app.session.el('aiDoTranslation').checked;
 const vision=ocr&&field('aiOcrModel').value==='ai';
 if(vision!==activeVision){
  activeVision=vision;
  const engine=visionEngine(defaults);
  if(vision){
   previousEngine={engine:form.elements.engine.value,provider:apiProvider(),cli:field('aiCliEngine').value,path:field('aiGrokExecutable').value};
   if(engine==='openai'||engine==='xai'){
    form.elements.engine.value='xai';field('aiApiProvider').value=engine;
   }else if(engine){
    form.elements.engine.value='cli';field('aiCliEngine').value=engine;
    field('aiGrokExecutable').value=defaults.vision_grok_path??defaults.grok_path;
   }
  }else if(previousEngine){
   form.elements.engine.value=previousEngine.engine;field('aiApiProvider').value=previousEngine.provider;
   field('aiCliEngine').value=previousEngine.cli;field('aiGrokExecutable').value=previousEngine.path;
  }
 }
 const englishOcr=ocr&&app.session.el('aiOcrModel').value==='en';
 const pair=englishOcr?'en-ko':vision&&cardless?'원문 자동 감지'+(snapshot?.pair?' → '+snapshot.pair.split('-')[1]:''):snapshot?.pair;
 if(snapshot)app.session.el('aiWorkTarget').textContent=snapshot.label+(pair?' · '+pair:'');
 app.session.el('aiOcrLanguageHint').hidden=!englishOcr||snapshot?.pair==='en-ko';
 const reading=app.session.el('aiMakeReading');
 const canRead=translation&&snapshot?.readingSupported&&!englishOcr;
 field('readingInstall').hidden=!canRead||!snapshot?.dictionaryMissing;
 const readingAllowed=canRead&&!snapshot?.dictionaryMissing;
 if(!readingAllowed)reading.checked=false;
 else if(reading.disabled)reading.checked=true;
 reading.disabled=!readingAllowed;
 const fields=selectedFields(),translating=fields.includes('translation');
 const resume=workForm.elements.scope.value==='resume'?snapshot?.resume:null;
 const mismatch=resume&&(ocr!==(resume.phase==='ocr')||(ocr&&!!resume.options.vision_translate!==!!(vision&&translating))||(!ocr&&!translation));
 field('aiResumeHint').hidden=!resume;
 if(resume)field('aiResumeHint').textContent=mismatch?'위에서 중단된 작업과 같은 종류를 선택하세요.':
  '현재 설정으로 미완료 페이지만 다시 요청합니다. 중단 당시 처리 중이던 쪽은 요금이 다시 발생할 수 있습니다.';
 app.session.el('aiOcrModelRow').hidden=!ocr;
 field('ocrInstall').hidden=vision;
 field('aiOcrOptions').hidden=!ocr||cardless;
 field('aiTranslationOptions').hidden=!translation&&!vision;
 field('aiTranslationOptions').querySelector('legend').textContent=translation?'생성 항목':'AI 판독 설정';
 field('aiGeneratedFields').hidden=!translation;
 field('aiOverwrite').closest('label').hidden=!translation;
 field('aiEmptyRow').hidden=!ocr||!!snapshot?.books;field('aiRegionRow').hidden=!ocr||!snapshot?.bbox;
 app.session.el('aiCardlessHint').hidden=!cardless;
 app.session.el('aiRangeBounds').hidden=!range;
 const first=app.session.el('aiRangeFirst'),last=app.session.el('aiRangeLast');
 first.disabled=last.disabled=!range;
 last.min=String(first.valueAsNumber>=1?first.valueAsNumber:1);
 if(range)app.session.el('aiRangeHint').textContent=first.validity.valid&&last.validity.rangeUnderflow
  ? '끝 쪽은 시작 쪽 이상이어야 합니다.'
  : (snapshot.books?.length>1?'각 권에 적용 · ':'')+'1~'+snapshot.pageCount+'쪽';
 if(!ocr&&['empty','region'].includes(form.elements.scope.value))form.elements.scope.value='page';
 const textTranslation=translation&&translating;
 engineOptions.hidden=!textTranslation&&!vision;
 field('aiApiReread').closest('label').hidden=!textTranslation||vision;
 field('aiCliNotice').hidden=(!textTranslation&&!vision)||form.elements.engine.value!=='cli';
 field('aiCliEngines').nextElementSibling.hidden=!textTranslation;
 field('aiCorrections').hidden=!textTranslation;
 app.session.el('aiReadingOnlyNotice').hidden=vision||translating||!fields.includes('reading');
 const engine=form.elements.engine.value;
 placeEnginePickers(vision,engine);
 field('aiVisionNotice').hidden=!vision;
 const cropped=['cards','empty','region'].includes(form.elements.scope.value);
 field('aiVisionNotice').textContent=engine==='local'?'AI 자동 판독에는 이미지 입력을 지원하는 API 또는 CLI를 선택해 주세요.':
  (cropped?'선택한 박스 이미지만 전송합니다.':'작업 범위의 페이지 이미지를 한 장씩 전송해 박스 위치와 원문을 함께 읽습니다.')+
  (['page','book','range','cardless'].includes(form.elements.scope.value)?' 카드가 없는 쪽은 대사를 판독해 작품의 원문 언어를 자동 설정합니다.':'')+
  (engine==='xai'?' API 사용 요금이 발생합니다.':' 선택한 CLI의 사용량이 차감될 수 있습니다.')+
  (textTranslation?' 판독과 번역을 한 요청에서 처리합니다.':'');
 syncModelInput();
 app.session.el('aiLocalEngines').hidden=vision||engine!=='local';
 app.session.el('aiApiEngines').hidden=engine!=='xai';
 app.session.el('aiCliEngines').hidden=engine!=='cli';
 const grok=app.session.el('aiCliEngine').value==='grok';
 app.session.el('aiGrokPathRow').hidden=!grok;
 const cliSelect=field('aiCliEngine');
 const vendor={codex:'OpenAI',grok:'xAI',antigravity:'Google',gemini:'Google',claude:'Anthropic'}[cliSelect.value];
 const cliHelp='설치된 CLI를 PATH와 기본 설치 폴더에서 자동으로 찾습니다. 처음에는 해당 CLI에서 로그인해 주세요. 데스크톱 앱만 설치한 경우 CLI 설치가 필요할 수 있습니다. Codex 외의 CLI는 실제 번역을 테스트하지 않았습니다.';
 cliSelect.title=cliHelp;
 field('aiCliNotice').textContent=cliHelp+' '+(vision?'이미지':'카드 원문')+(textTranslation?' 및 작품 고유명사 교정문':'')+'을 '+vendor+'로 전송합니다.';
 app.session.el('aiApiNotice').hidden=engine!=='xai'||!textTranslation||vision;app.session.el('aiCommonCorrections').hidden=vision||engine!=='local'||!textTranslation;
 if(engine==='xai'){
  const reread=app.session.el('aiApiReread').checked;
  app.session.el('aiApiNotice').textContent='카드 원문을 최대 20개씩 묶어 작품 교정문과 함께 '+apiProviders[apiProvider()].vendor+'로 전송합니다. API 사용량 요금이 발생합니다. 공통 교정은 로컬 AI 전용입니다.'+
   (reread?' 불분명한 카드의 박스 이미지만 추가 전송해 원문을 교정합니다. 이미지 요청은 추가 요금이 발생하며, 추정한 내용은 주석에 남깁니다.':' 번역 단계에서 이미지는 전송하지 않습니다.');
 }
 app.session.el('aiEngineSettings').hidden=engine==='cli'||(vision&&engine==='local');
 app.session.el('aiCorrectionBookRow').hidden=!(snapshot?.books?.length>1);
 app.toolbar.setSettingsAction(app.session.el('aiEngineSettings'),engine==='xai'?'API 설정':'번역 엔진 설정');
 const visible=engine==='xai'?'api-'+apiProvider():engine;
 if ((textTranslation||vision) && visibleEngine !== visible) {
  visibleEngine = visible;
  if (engine === 'local'&&!vision) void refreshLocalChoices();
  if (engine === 'xai') void refreshApiChoices();
 }
 const count=ocr?snapshot?.boxIds?.length:snapshot?.textIds?.length;app.session.el('aiScopeCards').disabled=!count;
 field('aiWorkStart').textContent=ocr?(translation?'추출·번역 실행':'추출 실행'):translation&&!translating?'음역 실행':'번역 실행';
 field('aiWorkSave').disabled=running||saving||!snapshot||(vision&&engine==='local');
 app.session.el('aiWorkStart').disabled=running||saving||!snapshot||(vision&&engine==='local')||(!ocr&&!translation)||(translation&&!fields.length)||(form.elements.scope.value==='cards'&&!count)||(range&&(!first.validity.valid||!last.validity.valid));
 if(mismatch)field('aiWorkStart').disabled=true;
}
app.toolbar.setSettingsAction(app.session.el('aiCommonCorrections'),'공통 교정');app.session.el('aiCommonCorrections').title='로컬 AI 번역에만 적용되는 공통 교정';
app.toolbar.setSettingsAction(app.session.el('aiCorrections'),'작품 교정');
const sizeButton=document.createElement('button');
sizeButton.type='button';sizeButton.id='aiSizeSettings';
field('aiCorrections').after(sizeButton);
app.toolbar.setSettingsAction(sizeButton,'자막 크기 설정');
const sizeDialog=field('aiSizeDialog'),sizeControls=field('aiSizeControls');
const subtitleFont=field('aiSubtitleFont');
subtitleFont.onchange=()=>{subtitleFont.style.fontFamily=subtitleFont.value?'"'+subtitleFont.value+'"':'inherit';};
const base=field('aiBaseSize'),minimum=field('aiMinSize'),baseBar=field('aiBaseBar'),minBar=field('aiMinBar');
function updateSizeBars(){
 baseBar.value=base.value;
 minBar.value=minimum.value;
 minimum.setCustomValidity(minimum.valueAsNumber>base.valueAsNumber?'최소 크기는 기본 크기 이하여야 합니다.':'');
}
base.oninput=minimum.oninput=updateSizeBars;
baseBar.oninput=()=>{
 base.value=baseBar.value;
 if(minimum.valueAsNumber>base.valueAsNumber)minimum.value=base.value;
 updateSizeBars();
};
minBar.oninput=()=>{
 minimum.value=Math.min(minBar.valueAsNumber,base.valueAsNumber||96);
 updateSizeBars();
};
sizeButton.onclick=async()=>{
 sizeControls.disabled=field('aiSizeSave').disabled=true;
 field('aiSizeMessage').textContent='';
 sizeDialog.showModal();
 try{
  const sizes=(await app.transport.api('ui-settings',{})).ai_subtitle_sizes;
  subtitleFont.replaceChildren(new Option('작품 글꼴 사용',''),...Array.from(field('btFont').options,o=>o.cloneNode(true)));
  subtitleFont.value=sizes?.font||'';
  subtitleFont.onchange();
  base.value=sizes?.base??Math.round(app.subtitleState.state?.style.font_size??24);
  minimum.value=sizes?.minimum??Math.min(17,base.valueAsNumber);
  updateSizeBars();
  sizeControls.disabled=field('aiSizeSave').disabled=false;
 }catch(error){field('aiSizeMessage').textContent=error.message;}
};
field('aiSizeClose').onclick=field('aiSizeCancel').onclick=()=>sizeDialog.close();
field('aiSizeForm').onsubmit=async event=>{
 event.preventDefault();
 if(sizeControls.disabled||!event.currentTarget.reportValidity())return;
 const sizes={base:base.valueAsNumber,minimum:minimum.valueAsNumber};
 if(subtitleFont.value)sizes.font=subtitleFont.value;
 sizeControls.disabled=field('aiSizeSave').disabled=true;
 try{
  await app.transport.api('ui-settings',{ai_subtitle_sizes:sizes});
  sizeDialog.close();
 }catch(error){field('aiSizeMessage').textContent=error.message;}
 finally{sizeControls.disabled=field('aiSizeSave').disabled=false;}
};
function open({ocr=false,translation=true,engine='local',mode='page',cardId=null,bbox=null}={}){
 if(app.session.book?.previewBook)return app.transport.message('자막 임시 보기에서는 AI 작업을 실행할 수 없습니다.');
 if(app.ocr.running){app.imports.host.postMessage('progress-ocr');return;}
 if(running||app.translation.translationWatchActive){app.imports.host.postMessage('progress-translation');return;}
 app.session.el('toolsDialog').close();if(!app.session.book)return app.transport.message('먼저 책을 열어 주세요.');app.regions.stopRegion();
 const entries=app.selection.visibleCardEntries().filter(n=>cardId?n.card.id===cardId:app.session.selectedCards.has(n.card.id));
 const {page}=app.session.book;
 const includeNextPage=app.viewer.hasSecondPage();
 app.session.el('aiPageRow').lastChild.textContent=includeNextPage?'현재 페이지(양쪽)':'현재 페이지';
 snapshot={book:app.session.book.book,page,pageCount:app.session.book.refs.length,includeNextPage,language_revision:app.session.book.language_revision,bbox,boxIds:entries.filter(n=>Array.isArray(n.card.bbox)).map(n=>n.card.id),textIds:entries.filter(n=>String(n.card.original||'').trim()).map(n=>n.card.id)};
 const pageLabel=includeNextPage?`${page+1}–${page+2}페이지`:`${page+1}페이지`;
 const source=app.session.book.source_language||'ja',target=app.session.book.target_language||'ko';
 snapshot.pair=source+'-'+target;
 const label=(app.session.book.title||app.session.book.series||'현재 책')+' · '+pageLabel;
 setup(label,source==='ja'&&target==='ko',ocr,translation,engine,mode,source==='en'?'en':'ja');
}

function openBooks(books){
 if(app.ocr.running){app.imports.host.postMessage('progress-ocr');return;}
 if(running||app.translation.translationWatchActive){app.imports.host.postMessage('progress-translation');return;}
 const select=app.session.el('aiCorrectionBook');
 select.replaceChildren(...books.map(book=>new Option(book.title,book.book)));
 snapshot={books:books.map(book=>book.book),pageCount:Math.min(...books.map(book=>book.page_count))};
 const pairs=new Set(books.map(book=>book.source_language+'-'+book.target_language));
 snapshot.pair=pairs.size===1?[...pairs][0]:'';
 const label=books.length===1?books[0].title:'선택한 책 '+books.length+'권';
 const models=new Set(books.map(book=>book.source_language==='en'?'en':'ja'));
 setup(label,books.some(book=>book.source_language==='ja'&&book.target_language==='ko'),false,true,'local','book',models.size===1?[...models][0]:'auto');
}

function visionChoices(provider,configuredModel,preserveSelection){
 const picker=field('aiPageModel');
 const sameProvider=picker.dataset.provider===provider;
 const selected=sameProvider&&preserveSelection?picker.value:visionModel(defaults,provider);
 if(!sameProvider||!preserveSelection)field('aiPageCustom').value='';
 picker.dataset.provider=provider;
 const ids=new Set(apiProviders[provider].models);
 if(selected&&selected!==customChoice)ids.add(selected);
 picker.replaceChildren();
 if(provider==='xai')picker.add(new Option(configuredModel||'Grok API',''));
 for(const id of ids)picker.add(new Option(id,id));
 picker.add(new Option('직접 입력…',customChoice));
 picker.value=selected;
}
function setup(label,readingSupported,ocr,translation,engine,mode,ocrModel){
 visibleEngine = '';activeVision=false;previousEngine=null;
 snapshot.readingSupported=readingSupported;
 const current=snapshot;
 if(readingSupported)app.transport.api('model-install',{}).then(state=>{
  if(snapshot!==current||!dialog.open||!state.sizes?.unidic)return;
  current.dictionaryMissing=true;
  if(field('aiMakeReading').checked)field('aiMakeTranslation').checked=true;
  sync();
 }).catch(error=>{if(snapshot===current)field('aiWorkError').textContent=error.message;});
 const form=app.session.el('aiWorkForm'),grokPath=app.session.el('aiGrokExecutable'),previousPath=grokPath.value;
 const previousProvider=apiProvider(),reread=app.session.el('aiApiReread').checked;
 form.reset();grokPath.value=previousPath;app.session.el('aiApiProvider').value=previousProvider;
 const resume=snapshot.resume=snapshot.books?null:app.session.book?.ai_resume;
 field('aiResumeRow').hidden=!resume;
 if(resume){
  const kind=resume.phase==='translation'?'번역·음역':resume.options.vision_translate?'AI 판독·번역':'원문 추출';
  field('aiResumeRow').querySelector('span').textContent='이어서 진행 · '+kind+' · '+(resume.pages[0]+1)+'쪽부터 '+resume.pages.length+'쪽 남음';
  field('aiResumeRow').querySelector('input').onchange=()=>{
   const o=resume.options;
   optionalOcr=field('aiDoOcr').checked=resume.phase==='ocr';
   field('aiDoTranslation').checked=resume.phase==='translation'||!!o.vision_translate;
   if(o.ocr_model)modelSelect.value=o.ocr_model;
   if(o.existing)form.elements.existing.value=o.existing;
   field('aiOverwrite').checked=!!o.overwrite;
   sync();
   field('aiMakeReading').checked=!field('aiMakeReading').disabled&&!!(o.vision_reading||o.fields?.includes('reading'));
   field('aiMakeTranslation').checked=!!o.vision_translate||!o.fields||o.fields.includes('translation');
   sync();
  };
 }
 app.session.el('aiApiReread').checked=reread;
 const modelSelect=app.session.el('aiOcrModel');
 modelSelect.querySelector('[value="auto"]').hidden=ocrModel!=='auto';
 modelSelect.value=ocrModel;
 app.session.el('aiPageRow').hidden=app.session.el('aiCardsRow').hidden=!!snapshot.books;
 app.session.el('aiDoOcr').disabled=false;
 const first=app.session.el('aiRangeFirst'),last=app.session.el('aiRangeLast');
 first.max=last.max=String(snapshot.pageCount);
 first.value=last.value=String((snapshot.page??0)+1);
 app.session.el('aiDoOcr').checked=ocr;app.session.el('aiDoTranslation').checked=translation;form.elements.engine.value=engine;form.elements.scope.value=mode==='card'?'cards':mode;
 snapshot.label=label;snapshot.ocrModel=ocrModel;
 if(defaults){
  const d=defaults;
  if(ocr&&translation){field('aiDoOcr').checked=d.ocr;field('aiDoTranslation').checked=d.translate;}
  if(d.ocr_model!=='auto')modelSelect.value=d.ocr_model;
  form.elements.engine.value=d.engine;form.elements.existing.value=d.existing;
  field('aiCliEngine').value=d.cli;grokPath.value=d.grok_path;
  field('aiApiProvider').value=d.provider;field('aiApiReread').checked=d.reread;
  field('aiMakeReading').disabled=false;field('aiMakeReading').checked=d.reading;
  field('aiMakeTranslation').checked=d.make_translation||!readingSupported||modelSelect.value==='en';
  field('aiOverwrite').checked=d.overwrite;
  if(d.local_model){
   const local=field('aiLocalModel');
   if(!Array.from(local.options).some(opt=>opt.value===d.local_model))local.add(new Option(d.local_model,d.local_model));
   local.value=d.local_model;
  }
 }
 showApiChoices(apiProvider(),'');
 app.session.el('aiWorkError').textContent='';sync();showWorkDialog();
}
app.ocr.startOcr=(mode='page',bbox)=>open({ocr:true,translation:false,mode,bbox});
app.translation.startTranslation=(mode='page',cardId=null)=>open({mode,cardId});
toolbar.onclick=()=>open({ocr:true,translation:true});
app.session.el('aiWorkForm').onchange=sync;app.session.el('aiWorkCancel').onclick=app.session.el('aiWorkX').onclick=()=>{if(!running)dialog.close();};dialog.oncancel=e=>{if(running)e.preventDefault();};
app.session.el('aiRangeBounds').oninput=sync;
const correctionBook=()=>snapshot?.book||app.session.el('aiCorrectionBook').value;
app.session.el('aiCommonCorrections').onclick=()=>app.imports.host.postMessage('corrections:common:'+correctionBook());
app.session.el('aiCorrections').onclick=()=>app.imports.host.postMessage('corrections:'+correctionBook());
app.session.el('aiEngineSettings').onclick=()=>app.session.el('aiWorkForm').elements.engine.value==='xai'?openSettings():app.session.el('translationSettings').onclick();
app.session.el('toolsLocalEngine').onclick=()=>app.session.el('translationSettings').click();
for(const [id,provider] of [['toolsOpenAI','openai'],['toolsGrok','xai']]){
 app.session.el(id).onclick=()=>{
  app.session.el('toolsDialog').close();
  return openSettings(provider);
 };
}
const keyMode=app.session.el('apiKeyMode'),keyPath=app.session.el('apiKeyPath');
let activeKeyPath='',activeKeySaved=false,savedApiModel='';
const customKeyPaths=new Map();
function pendingKeyPath(){
 const custom=keyMode.value==='custom';
 return !!settingsProvider&&(custom!==!!activeKeyPath||(custom&&keyPath.value.trim()!==activeKeyPath));
}
function syncKeyPath(){
 const custom=keyMode.value==='custom',pending=pendingKeyPath();
 app.session.el('apiPathOptions').hidden=!settingsProvider;
 app.session.el('apiKeyPathRow').hidden=!custom;
 app.session.el('apiPathApply').disabled=settingsBusy||!pending;
 for(const id of ['apiKey','apiDeleteKey','apiLoadModels'])app.session.el(id).disabled=settingsBusy||pending;
}
function keyState(value,resetPath=false){
 activeKeyPath=value.key_path||'';
 activeKeySaved=!!value.key_saved;
 if(activeKeyPath)customKeyPaths.set(settingsProvider,activeKeyPath);
 if(resetPath){
  keyMode.value=activeKeyPath?'custom':'default';
  keyPath.value=customKeyPaths.get(settingsProvider)||'';
 }
 app.session.el('apiKeyEntry').hidden=false;
 app.session.el('apiKeyPathState').textContent='사용 중 · '+(activeKeyPath||value.default_key_path||'앱 전용 설정 파일');
 app.session.el('apiKeyHint').textContent=activeKeyPath?'지정한 키 파일을 다른 앱과 함께 사용할 수 있습니다. 키를 교체하거나 삭제하면 이 파일을 사용하는 앱에도 적용됩니다.':apiProviders[settingsProvider].hint;
 app.session.el('apiKeyState').textContent=activeKeySaved?'키 저장됨 · 입력란을 비워 두면 기존 키 유지':'저장된 키 없음';
 app.session.el('apiDeleteKey').hidden=!activeKeySaved;
 app.session.el('apiDeleteKey').textContent=activeKeyPath?'지정한 파일의 키 삭제':'저장된 키 삭제';
 syncKeyPath();
}
function settingsControls(on){settingsBusy=on;settings.querySelectorAll('input,button,select').forEach(n=>n.disabled=on);syncKeyPath();}
let settingsQueue=Promise.resolve();
function updateApiList(provider){
 app.session.el('apiModelList').replaceChildren(...apiProviders[provider].models.map(id=>new Option(id,id)));
}
function saveSettings(extra={}){
 const provider=settingsProvider;
 if(!provider)return Promise.resolve(false);
 const key=app.session.el('apiKey');
 const changePath='key_path' in extra;
 const draft={provider,model:app.session.el('apiModel').value,api_key:extra.clear_key||changePath?'':key.value,
              ...((key.value||extra.clear_key)?{key_path:activeKeyPath}:{}),...extra};
 settingsQueue=settingsQueue.then(async()=>{
  try{
   if(provider!==settingsProvider)return false;
   if(draft.api_key&&key.value!==draft.api_key)draft.api_key='';
   if(!draft.api_key&&!draft.clear_key&&!changePath&&draft.model===savedApiModel)return true;
   if(activeKeyPath&&activeKeySaved&&(draft.api_key||draft.clear_key)){
    const action=draft.clear_key?'삭제':'교체';
    if(!window.confirm('지정한 파일의 키를 '+action+'할까요? 이 파일을 함께 쓰는 앱에도 적용됩니다.\n'+activeKeyPath)){
     key.value='';return false;
    }
   }
   const result=await app.transport.api('api-translation-configure',draft);
   if(provider!==settingsProvider)return false;
   if(draft.clear_key||changePath||key.value===draft.api_key)key.value='';
   if(draft.clear_key||changePath){apiProviders[provider].models=provider==='openai'?openaiModels([]):[];updateApiList(provider);}
   savedApiModel=result.model;
   const model=app.session.el('apiModel');
   if(model.value===draft.model)model.value=savedApiModel;
   keyState(result,changePath);
   ++apiChoicesRequest;
   showApiChoices(provider,result.model,true);
   app.session.el('apiSettingsStatus').textContent='';
   return true;
  }catch(error){
   app.session.el('apiSettingsStatus').textContent=error.message;
   return false;
  }
 });
 return settingsQueue;
}
async function openSettings(provider=apiProvider()){
 if(settings.open)return;
 const info=apiProviders[provider];
 settingsProvider=null;
 app.session.el('apiSettingsTitle').textContent=info.label+' 설정';
 app.session.el('apiKeyHint').textContent=info.hint;
 app.session.el('apiKey').placeholder=info.vendor+' API 키 입력';
 app.session.el('apiKeyEntry').hidden=true;
 for(const id of ['apiKey','apiModel'])app.session.el(id).value='';
 for(const id of ['apiSettingsStatus','apiKeyState','apiServer'])app.session.el(id).textContent='';
 app.session.el('apiDeleteKey').hidden=true;
 updateApiList(provider);
 settings.showModal();settingsControls(true);
 try{
  const result=await app.transport.api('api-translation-settings',{provider});
  settingsProvider=provider;
  app.session.el('apiModel').value=savedApiModel=result.model;
  app.session.el('apiServer').textContent=result.base_url||'';
  keyState(result,true);
 }catch(error){
  app.session.el('apiSettingsStatus').textContent=error.message;
 }finally{
  settingsControls(false);
  if(!settingsProvider)settings.querySelectorAll('input,#apiLoadModels,#apiDeleteKey').forEach(node=>node.disabled=true);
 }
}
app.session.el('apiKey').onchange=app.session.el('apiModel').onchange=()=>saveSettings();
keyMode.onchange=keyPath.oninput=syncKeyPath;
app.session.el('apiPathApply').onclick=async()=>{
 if(settingsBusy||!settingsProvider)return;
 const path=keyMode.value==='custom'?keyPath.value.trim():'';
 if(keyMode.value==='custom'&&!path){app.session.el('apiSettingsStatus').textContent='키 파일 경로를 입력해 주세요.';return;}
 settingsControls(true);
 try{
  if(await saveSettings({key_path:path}))app.session.el('apiSettingsStatus').textContent='키 경로를 적용했습니다.';
 }finally{settingsControls(false);}
};
keyPath.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();app.session.el('apiPathApply').click();}};
async function closeSettings(){
 if(settingsBusy)return;
 if(pendingKeyPath()&&!window.confirm('키 파일 경로 변경을 적용하지 않았습니다. 변경한 경로를 버리고 닫을까요?')){
  (keyMode.value==='custom'?keyPath:keyMode).focus();
  return;
 }
 settingsControls(true);
 try{
  if(!settingsProvider||await saveSettings()){
   app.session.el('apiKey').value='';
   settingsProvider=null;
   settings.close();
  }
 }finally{settingsControls(false);}
}
app.session.el('apiSettingsClose').onclick=app.session.el('apiSettingsX').onclick=closeSettings;
settings.oncancel=e=>{e.preventDefault();closeSettings();};
app.session.el('apiDeleteKey').onclick=()=>saveSettings({clear_key:true});
app.session.el('apiLoadModels').onclick=async()=>{
 if(settingsBusy||!settingsProvider)return;
 const provider=settingsProvider;
 settingsControls(true);
 try{
  if(!await saveSettings())return;
  const result=await app.transport.api('api-translation-models',{provider});
  apiProviders[provider].models=provider==='openai'?openaiModels(result.models):result.models;
  updateApiList(provider);
  showApiChoices(provider,app.session.el('apiModel').value,true);
  app.session.el('apiSettingsStatus').textContent='연결 확인 · 모델 '+result.models.length+'개';
 }catch(error){app.session.el('apiSettingsStatus').textContent=error.message;}
 finally{settingsControls(false);}
};
app.session.el('engineDialog').addEventListener('close',()=>{if(dialog.open&&workForm.elements.engine.value==='local')void refreshLocalChoices();});
// Enter while typing a path or page number must not submit a paid job.
workForm.addEventListener('keydown',event=>{
 if(event.key==='Enter'&&event.target.tagName==='INPUT')event.preventDefault();
});
workForm.onsubmit=async e=>{
 e.preventDefault();if(running)return;sync();if(app.session.el('aiWorkStart').disabled)return;
 const form=workForm,chosen=structuredClone(snapshot),ocr=app.session.el('aiDoOcr').checked,translation=app.session.el('aiDoTranslation').checked,mode=form.elements.scope.value,existing=mode==='cardless'?'keep':form.elements.existing.value,overwrite=app.session.el('aiOverwrite').checked,fields=selectedFields();
 const bounds=mode==='range'?{first_page:app.session.el('aiRangeFirst').valueAsNumber,last_page:app.session.el('aiRangeLast').valueAsNumber}:{};
 if(mode==='resume')bounds.resume_job=chosen.resume.job;
 const ocrOptions=ocr?{ocr_model:app.session.el('aiOcrModel').value}:{};
 const vision=ocrOptions.ocr_model==='ai';
 const method=form.elements.engine.value;
 const engine=method==='cli'?app.session.el('aiCliEngine').value:method==='xai'?apiProvider():method;
 const modelOptions={};
 if(vision||fields.includes('translation')){
  if(engine==='local'&&app.session.el('aiLocalModel').value)modelOptions.local_model=app.session.el('aiLocalModel').value;
  if(method==='xai'){
   const model=selectedApiModel(vision);
   if(model===null)return;
   if(model)modelOptions.api_model=model;
  }
  if(method==='xai')modelOptions.api_reread=app.session.el('aiApiReread').checked;
  if(engine==='grok')modelOptions.grok_executable=app.session.el('aiGrokExecutable').value.trim();
 }
 return runWork({chosen,ocr,translation,mode,existing,overwrite,fields,bounds,ocrOptions,method,engine,modelOptions});
};
async function runWork({chosen,ocr,translation,mode,existing,overwrite,fields,bounds,ocrOptions,method,engine,modelOptions,quick=false}){
 if(mode==='resume')mode=chosen.resume.mode==='cardless'?'cardless':'book';
 const vision=ocrOptions.ocr_model==='ai';
 const combined=vision&&translation&&fields.includes('translation');
 const byCard=quick||['cards','empty','region','cardless'].includes(mode);
 running=true;if(!quick)sync();app.session.el('aiWorkError').textContent='';
 try{
  await app.session.pending;
  if(vision||(translation&&fields.includes('translation'))){
   if(method==='xai'){
    const ready=await app.transport.api('api-translation-ready',{provider:engine,...modelOptions});
    if(!modelOptions.api_model&&ready.model)modelOptions.api_model=ready.model;
   }
   if(method==='cli')await app.transport.api('translation-cli-ready',{engine,...modelOptions});
  }
  if(!quick&&(vision||(translation&&fields.includes('translation')))){
   const options=workOptions({remember:true,modelOptions});
   if(!options)return;
   try{await storeWorkOptions(options);}
   catch(error){app.transport.message('마지막 모델 선택을 저장하지 못했습니다. '+error.message);}
  }
  if(vision){
   ocrOptions.engine=engine;
   if(combined)Object.assign(ocrOptions,{vision_translate:true,vision_reading:fields.includes('reading'),overwrite});
   if(modelOptions.api_model)ocrOptions.api_model=modelOptions.api_model;
   if(engine==='grok')ocrOptions.grok_executable=modelOptions.grok_executable;
  }
  const translationOptions={engine,fields,overwrite,...modelOptions};
  if(chosen.books){
   const modes=[...(ocr?['ocr']:[]),...(translation?['translation']:[])];
   const state=await app.transport.api('batch-start',{books:chosen.books,modes,scope:mode,...bounds,ocr_existing:existing,...ocrOptions,...(translation?translationOptions:{})});
   dialog.close();
   await app.batch.watchBatch(state);
   return;
  }
  if(quick&&(app.session.book?.book!==chosen.book||app.session.book.page!==chosen.page||app.viewer.hasSecondPage()!==chosen.includeNextPage)){
   throw Error('보는 페이지가 바뀌어 자동 판독을 취소했습니다.');
  }
  dialog.close();let ids=chosen.textIds;
  const location={book:chosen.book,page:chosen.page,...bounds};
  if(mode==='page'&&chosen.includeNextPage)location.include_next_page=true;
  if(ocr){const request={...location,mode,existing,language_revision:chosen.language_revision,...ocrOptions};if(mode==='cards')request.cards=chosen.boxIds;if(mode==='region')request.bbox=chosen.bbox;
   const state=await app.ocr.runOcr(request);
   if(combined){
    if(state?.review_required)await app.translation.showTranslationReview(state.id,[{book:chosen.book,job:state.id}]);
    return;
   }
   if(!state||state.cancelled||state.errors?.length){if(translation)app.transport.message('추출이 중단되거나 실패하여 번역을 시작하지 않았습니다.');return;}
   chosen.language_revision=state.language_revision??chosen.language_revision;
   if(byCard)ids=state.result_cards||[];
  }
  if(translation){const scope=byCard?'cards':mode;if(scope==='cards'&&!ids.length){app.transport.message(mode==='cardless'?'새로 추출한 카드가 없어 번역을 건너뛰었습니다.':'번역할 원문이 없습니다.');return;}
   await app.translation.runTranslation({...location,mode:scope,...translationOptions,auto_detect:overwrite,language_revision:chosen.language_revision,...(scope==='cards'?{cards:ids}:{})});
  }
 }catch(error){
  if(quick)app.transport.message(error.message);
  else{app.session.el('aiWorkError').textContent=error.message;showWorkDialog();}
 }
 finally{running=false;if(!quick)sync();}
}
field('pageAiRead').onclick=async()=>{
 field('boxContext').hidden=true;
 const book=app.session.book;
 if(!book||running||saving||app.translation.translationWatchActive||app.ocr.running)return;
 const chosen={book:book.book,page:book.page,language_revision:book.language_revision,includeNextPage:app.viewer.hasSecondPage()};
 running=true;
 let d;
 try{
  await app.cardDocument.checkFailedSaves(false,chosen.book);
  d=(await app.transport.api('ui-settings',{})).ai_work_options;
 }catch(error){app.transport.message(error.message);return;}
 finally{running=false;}
 const engine=visionEngine(d);
 if(!engine){
  open({ocr:true,translation:true});
  optionalOcr=true;field('aiDoOcr').checked=true;field('aiDoTranslation').checked=true;
  field('aiOcrModel').value='ai';sync();
  field('aiWorkError').textContent='현재 페이지 자동 판독에 사용할 API 또는 CLI를 선택하고 설정을 저장해 주세요.';
  return;
 }
 const method=engine==='openai'||engine==='xai'?'xai':'cli';
 const modelOptions={};
 const model=visionModel(d,engine);
 if(method==='xai'&&model)modelOptions.api_model=model;
 if(engine==='grok')modelOptions.grok_executable=d.vision_grok_path??d.grok_path;
 const fields=d.reading&&(book.source_language||'ja')==='ja'&&(book.target_language||'ko')==='ko'?['reading','translation']:['translation'];
 return runWork({chosen,ocr:true,translation:true,mode:'page',existing:'replace',overwrite:false,fields,
  bounds:{},ocrOptions:{ocr_model:'ai'},method,engine,modelOptions,quick:true});
};
window.ApiTranslationSettings={open:openSettings};
function dictionaryInstalled(){
 if(snapshot?.dictionaryMissing&&dialog.open){
  snapshot.dictionaryMissing=false;
  sync();
 }
}
return {openBooks,openSettings,apiProviders,listedModel,loadPreferences,dictionaryInstalled};
});
