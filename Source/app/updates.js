/** GitHub updates only run when explicitly checked or enabled. */
ReaderApp.define('updates',app=>{
 const api=(action,extra={})=>app.transport.api('updates',{action,...extra});
 let state={},dialog,timer,applyWhenReady=false,requestId=0;
 function show(value){
  state=value;
  clearTimeout(timer);
  const busy=['checking','downloading'].includes(state.phase);
  if(dialog){
   const el=s=>dialog.querySelector(s);
   el('output').textContent='현재 '+state.current+(state.latest?'   /   최신 '+state.latest:'');
   el('input').checked=!!state.automatic;
   el('input').disabled=!!state.dev||busy;
   el('[data-check]').disabled=busy;
   el('[data-apply]').disabled=state.dev||!['available','ready'].includes(state.phase);
   el('[data-apply]').textContent=state.phase==='ready'?'적용 후 재시작':'업데이트 적용';
   el('[data-note]').textContent=state.dev?'개발용은 버전만 확인합니다. 업데이트는 배포용에서 적용하세요.':'적용하면 작업을 저장하고 앱을 다시 시작합니다. 개인 설정, 자막, 설치한 모델은 유지됩니다.';
   el('[role=status]').textContent=state.phase==='checking'?'GitHub 확인 중…':state.message||'';
  }
  if(busy)timer=setTimeout(()=>request('status'),800);
  if(state.phase==='error')applyWhenReady=false;
  if(state.phase==='ready'&&applyWhenReady){
   applyWhenReady=false;
   app.lifecycle.requestClose(false,true);
  }
 }
 async function request(action,extra){
  const id=++requestId;
  clearTimeout(timer);
  try{
   const result=await api(action,extra);
   if(id===requestId)show(result);
  }catch(error){
   if(id!==requestId)return;
   if(action==='setting')show(state);
   else applyWhenReady=false;
   if(dialog)dialog.querySelector('[role=status]').textContent=error.message;
  }
 }
 function open(){
  app.session.el('toolsDialog').close();
  const d=dialog=document.createElement('dialog');
  d.className='work-dialog';
  d.setAttribute('aria-label','업데이트');
  d.innerHTML='<h3>업데이트</h3><output></output><p class="work-description" data-note></p>'+
   '<label><input type="checkbox">시작할 때 새 버전을 받아 정상 종료 시 자동 적용 (변경 즉시 저장)</label>'+
   '<p class="work-description">GitHub 공개 릴리스에서 베타 버전도 확인합니다.</p>'+
   '<p role="status" aria-live="polite"></p><div class="work-actions"><button data-check>다시 확인</button><button data-apply disabled>업데이트 적용</button><button data-close>닫기</button></div>';
  d.querySelector('[data-check]').onclick=()=>request('check');
  d.querySelector('[data-close]').onclick=()=>d.close();
  d.querySelector('input').onchange=e=>{
   e.target.disabled=true;
   d.querySelector('[data-check]').disabled=d.querySelector('[data-apply]').disabled=true;
   return request('setting',{enabled:e.target.checked});
  };
  d.querySelector('[data-apply]').onclick=()=>{
   if(state.phase==='ready'){app.lifecycle.requestClose(false,true);return;}
   applyWhenReady=true;request('download');
  };
  d.querySelector('input').disabled=true;
  d.onclose=()=>{if(dialog===d){applyWhenReady=false;dialog=null;}d.remove();};
  document.body.append(d);d.showModal();
  request(state.phase==='ready'?'status':'check');
 }
 async function closeAction(manual){
  if(!manual&&!(state.automatic&&state.ready))return 'close';
  try{
   const result=await api('apply');
   return 'close-update:'+result.ready+':'+(manual?'restart':'exit');
  }catch(error){
   if(!manual)return 'close';
   if(dialog)dialog.querySelector('[role=status]').textContent=error.message;
   app.imports.host.postMessage('close-failed');
   return null;
  }
 }
 return {closeAction,mount(){
  app.session.el('openUpdates').onclick=open;
  request('startup');
 }};
});
