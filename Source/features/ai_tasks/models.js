/** Downloads are explicit. Installing never replaces an active model preference. */
ReaderApp.define('models',app=>{
 const el=id=>app.session.el(id);
 const labels={unidic:'ja-ko · 일본어 음역 사전 (UniDic Lite)',dna:'DNA 3.0 9B · Q4_K_M (추천)',ja:'ja · Manga OCR',en:'en · PaddleOCR'};
 const hints={
  unidic:'일본어 한자와 문장의 발음을 한글로 표시합니다. PyPI에서 약 47 MB를 받으며 설치 시 약 350 MB의 여유 공간이 필요합니다. 번역과 OCR만 사용할 때는 필요하지 않습니다.',
  dna:'로컬 번역 · GGUF 약 5.78 GB, llama.cpp CPU 실행기 포함. 디스크 여유 7 GB, 시스템 RAM 16 GB 권장. GPU는 선택 사항이며 GPU용 실행기를 별도로 지정할 수 있습니다.',
  ja:'일본어 세로쓰기·말풍선 판독 · 모델 약 444 MB. 첫 설치 시 OCR 라이브러리, 공용 검출기와 CPU 실행 환경을 함께 받습니다. 여유 공간 3 GB, RAM 8 GB 이상 권장.',
  en:'영어 말풍선 판독 · 모델 약 23 MB. 첫 설치 시 OCR 라이브러리, 공용 검출기와 CPU 실행 환경을 함께 받습니다. 여유 공간 3 GB, RAM 8 GB 이상 권장.'
 };
 const size=n=>n>=1e9?(n/1e9).toFixed(2)+' GB':Math.ceil(n/1e6)+' MB';
 function open(initial,origin){
  const d=document.createElement('dialog');
  d.className='work-dialog';
  d.innerHTML='<h3>모델 설치</h3><label>모델 <select style="flex:1;min-width:0"></select></label><p class="work-description"></p><progress style="width:100%" hidden></progress><p role="status" aria-live="polite"></p><div class="work-actions"><button type="button" disabled>설치</button><button type="button">닫기</button></div>';
  const select=d.querySelector('select'),desc=d.querySelector('p'),bar=d.querySelector('progress'),status=d.querySelector('[role=status]');
  const [action,close]=d.querySelectorAll('button');
  for(const [k,label] of Object.entries(labels)){
   const opt=new Option(label,k);opt.title=hints[k];select.add(opt);
  }
  select.value=initial;
  if(origin!=='settings')for(const opt of [...select.options]){
   if(origin==='ocr'?!['ja','en'].includes(opt.value):opt.value!==initial)opt.remove();
  }
  let state,timer,busy=false;
  function render(){
   const id=select.value;
   select.title=hints[id];
   desc.textContent=hints[id];
   if(!state)return;
   const n=state.sizes[id];
   const shared=state.shared?.[id];
   const use=!n&&(id==='dna'||origin==='ocr');
   action.textContent=n?'설치 · '+size(n):use?'선택':'설치됨';
   action.disabled=busy||state.running||(!n&&!use);
   select.disabled=busy||state.running;
   bar.hidden=!state.running;
   bar.max=state.total||1;bar.value=state.downloaded||0;
   status.textContent=state.running?state.message+' · '+Math.floor(100*bar.value/bar.max)+'%':
     state.model===id&&state.message?state.message:n?'설치를 누르면 배포처에서 다운로드합니다.':'설치됨';
   if(id==='dna'&&!state.running){
    if(state.dna_error){
     action.textContent='경로 확인 필요';action.disabled=true;status.textContent=state.dna_error;
    }else if(state.external_dna||state.dna_active){
     desc.textContent='기존 DNA 모델을 사용합니다. 모델 파일은 다시 받지 않습니다.';
     status.textContent=(state.model===id&&state.message?state.message+' · ':'')+state.dna;
     if(n)action.textContent='실행기만 설치 · '+size(n);
     if(state.dna_active){action.disabled=true;action.textContent='사용 중';}
    }
   }
   if(shared&&!state.running){
    action.textContent=n?'연결 확인 필요':use?'선택':'공유 중';
    action.disabled=busy||!!n||!use;
    status.textContent=(n?'공유 파일을 확인해 주세요. ':'개발자용과 공유 중 · ')+shared;
   }
  }
  async function refresh(install=false){
   if(busy)return;
   busy=true;action.disabled=true;select.disabled=true;
   try{
    state=await app.transport.api('model-install',install?{action:'install',model:select.value}:{});
    if(!d.open)return;
    if(state.sizes.unidic===0)app.aiWorkflow.dictionaryInstalled();
    if(state.running){if([...select.options].some(o=>o.value===state.model))select.value=state.model;timer=setTimeout(()=>refresh(),600);}
    busy=false;render();
   }catch(error){busy=false;render();select.disabled=false;status.textContent=error.message;}
  }
  select.onchange=render;
  close.onclick=()=>d.close();
  action.onclick=async()=>{
   const model=select.value;
   if(state.sizes[model])return refresh(true);
   if(model==='dna'){
    if(!el('engineDialog').open)await el('translationSettings').onclick();
    if(!el('engineDialog').open)return;
    const form=el('engineForm').elements;
    form.namedItem('name').value='DNA 3.0 9B · Q4_K_M';form.executable.value=state.server;
    form.model_folder.value=state.folder;form.model.value=state.dna;form.lora.value='';
    el('refreshTranslationModels').click();
   }else if(origin==='ocr'){
    el('aiOcrModel').value=model;
    el('aiOcrModel').dispatchEvent(new Event('change',{bubbles:true}));
   }
   d.close();
  };
  d.onclose=()=>{clearTimeout(timer);d.remove();};
  document.body.append(d);d.showModal();render();refresh();
 }
 return {mount(){
  el('toolsModels').onclick=()=>{el('toolsDialog').close();open('dna','settings');};
  el('readingInstall').onclick=()=>open('unidic','reading');
  el('engineInstall').title=hints.dna;
  el('engineInstall').onclick=()=>open('dna','engine');
  el('ocrInstall').onclick=()=>open(el('aiOcrModel').value==='en'?'en':'ja','ocr');
  for(const o of el('aiOcrModel').options)if(hints[o.value])o.title=hints[o.value];
 }};
});
