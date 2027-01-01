/** transport — dependencies: session. */
ReaderApp.define("transport", app => {
function reportClientError(message){fetch('/diagnostics',{method:'POST',headers:{'Content-Type':'application/json','X-Reader':app.token},body:JSON.stringify({action:'client-error',message:String(message).slice(0,6000)})}).catch(()=>{});}

async function confirmUpgrade(info,run){
 const dialog=document.createElement('dialog');
 dialog.id='subtitleUpgrade';
 dialog.setAttribute('aria-labelledby','subtitleUpgradeTitle');
 dialog.innerHTML=`<h3 id="subtitleUpgradeTitle">자막 형식 변환</h3>
 <strong></strong><p class="upgradeFile"></p><p class="upgradeVersion"></p>
 <p class="upgradeTarget"></p><p role="status">최신 형식으로 변환해 저장한 뒤 작품을 엽니다.</p>
 <progress hidden aria-label="자막 변환 진행 중"></progress>
 <div><button autofocus>확인</button><button>취소</button></div>`;
 dialog.querySelector('strong').textContent=info.book;
 dialog.querySelector('.upgradeFile').textContent=info.file;
 dialog.querySelector('.upgradeVersion').textContent='버전 '+info.version+' → '+info.latest;
 dialog.querySelector('.upgradeTarget').textContent='저장 위치 · '+info.target;
 const status=dialog.querySelector('[role=status]'),[ok,cancel]=dialog.querySelectorAll('button');
 document.body.append(dialog);
 let timer;
 try{
  dialog.showModal();
  const accepted=await new Promise(resolve=>{
   const initial=status.textContent;
   let warning=false;
   function showWarning(active){
    warning=active;
    status.textContent=active?'변환하지 않으면 일부 자막 기능이 정상적으로 작동하지 않을 수 있습니다. 변환과 작품 열기를 취소할까요?':initial;
    status.classList.toggle('upgradeWarning',active);
    ok.textContent=active?'계속 변환':'확인';
    cancel.textContent=active?'변환 취소':'취소';
    ok.focus();
   }
   // Esc backs out of the warning. Only an explicit second click cancels opening.
   dialog.oncancel=e=>{e.preventDefault();showWarning(!warning);};
   dialog.onclose=()=>resolve(false);
   cancel.onclick=()=>warning?resolve(false):showWarning(true);
   ok.onclick=()=>resolve(true);
  });
  if(!accepted)throw Error('자막 형식 변환을 취소했습니다.');
  dialog.oncancel=e=>e.preventDefault();
  status.classList.remove('upgradeWarning');
  ok.parentElement.hidden=true;
  dialog.querySelector('progress').hidden=false;
  const start=performance.now();
  const tick=()=>{status.textContent='자막 변환 및 저장 중… '+Math.floor((performance.now()-start)/1000)+'초 경과';};
  tick();timer=setInterval(tick,1000);
  return await run(info.token);
 }finally{
  clearInterval(timer);
  dialog.close();dialog.remove();
 }
}

async function chooseSubtitle(info){
 const dialog=document.createElement('dialog');
 dialog.id='subtitleChoice';
 dialog.setAttribute('aria-labelledby','subtitleChoiceTitle');
 dialog.innerHTML=`<h3 id="subtitleChoiceTitle">자막 파일 선택</h3><p></p>
  <div></div><footer><button>취소</button></footer>`;
 dialog.querySelector('p').textContent=info.book+' · '+(info.stale?'선택한 파일을 찾을 수 없거나 자막 목록이 변경되어 새로고침했습니다. ':'')+
  (info.files.length?'사용할 자막을 선택하세요.':'남은 자막 파일이 없습니다.');
 const list=dialog.querySelector('div');
 for(const file of info.files){
  const button=document.createElement('button'),where=document.createElement('span');
  where.textContent=file.inside?'압축 안':'압축 밖';
  button.append(where,document.createTextNode(file.name));
  if(file.modified||file.error){
   const detail=document.createElement('small');
   detail.textContent=file.error||[file.pair,'카드 '+file.count+'개','수정 '+file.modified].join(' · ');
   button.append(detail);
  }
  button.onclick=()=>dialog.close(file.token);
  list.append(button);
 }
 document.body.append(dialog);
 try{
  dialog.querySelector('footer button').onclick=()=>dialog.close();
  await new Promise(resolve=>{dialog.onclose=resolve;dialog.showModal();});
  if(!dialog.returnValue)throw Error('자막 파일 선택을 취소했습니다.');
  return dialog.returnValue;
 }finally{dialog.remove();}
}

async function request(path,data,approval,choice){
 const headers={'Content-Type':'application/json','X-Reader':app.token};
 if(path==='open'||path==='load'){
  headers['X-Subtitle-Preview']='1';
  if(data.bookmark_page!==undefined)data={...data,offer_alignment:true};
 }
 if(approval)headers['X-Subtitle-Upgrade']=approval;
 if(choice)headers['X-Subtitle-Choice']=choice;
 const response=await fetch('/'+path,{method:'POST',headers,body:JSON.stringify(data)});
 if(!response.ok)throw Error(await response.text());
 const value=await response.json();
 if(value?.subtitle_choice&&['open','load','card-file-auto','subtitle-preview'].includes(path)){
  return request(path,data,choice?undefined:approval,await chooseSubtitle(value.subtitle_choice));
 }
 if(value?.preview_available&&value.alignment_book){
  const preview=window.confirm('이미지와 자막의 페이지 목록이 다릅니다. 순서대로 임시 표시하면 자막 위치가 어긋날 수 있습니다. 원본은 변경되지 않습니다.\n\n확인 · 읽기 전용으로 열기\n취소 · 페이지 배치 조정');
  if(preview)return request('subtitle-preview',{book:value.alignment_book,bookmark_page:data.bookmark_page},undefined,choice);
  if(data.bookmark_page!==undefined)throw Error('목록에서 작품을 열어 자막 페이지 배치를 조정해 주세요.');
 }
 if(value?.subtitle_upgrade&&['open','load','card-file-link','card-file-auto'].includes(path)){
  if(approval)throw Error('확인 중 자막 파일이 변경되었습니다. 다시 열어 주세요.');
  return confirmUpgrade(value.subtitle_upgrade,token=>request(path,data,token,choice));
 }
 if(data.book===app.session.book?.book&&Number.isInteger(value?.undo_count)){
  if(app.session.book){
   app.session.book.undo_count=value.undo_count;
   app.session.book.undo_limit=value.undo_limit;
   app.session.book.redo_count=value.redo_count??0;
  }
  window.ReaderUndo?.update(value.undo_count,value.undo_limit,value.redo_count??0);
 }
 return value;
}

// Send only committed display preferences to sibling windows, never form drafts or keys.
const sharedKeys=['hide_header','hide_footer','hide_tooltip_description','hide_tooltip_keys','shortcut_bindings'];
const settingsChannel=new BroadcastChannel('msc-ui-settings');
const listeners=new Set();
settingsChannel.onmessage=({data})=>{for(const apply of listeners)apply(data);};
let settingsRead=null;
async function api(path,data){
 const preview=app.session.book;
 if(preview?.previewBook&&data.book===preview.book){
  if(path==='box-translation-settings'&&!data.action)return structuredClone(preview.previewStyle);
  if(path==='reading-touch'||(path==='save'&&!data.cards))return {};
  if(path==='volume-list')return request(path,{...data,book:preview.previewBook});
  if(path==='load')return structuredClone(preview);
  throw Error('자막 임시 보기에서는 편집할 수 없습니다. 작품을 다시 열어 페이지 배치를 조정해 주세요.');
 }
 if(path!=='ui-settings')return request(path,data);
 if(Object.keys(data).length){
  settingsRead=null;
  const result=await request(path,data);
  settingsRead=null;
  const keys=sharedKeys.filter(key=>Object.hasOwn(data,key)&&Object.hasOwn(result,key));
  if(keys.length)settingsChannel.postMessage(Object.fromEntries(keys.map(key=>[key,result[key]])));
  return result;
 }
 // Multiple controls need the same settings on open. A later edit must start a fresh read.
 const pending=settingsRead??=request(path,data);
 try{return structuredClone(await pending);}
 finally{if(settingsRead===pending)settingsRead=null;}
}

function message(s){app.session.el('status').textContent=s}
return {
reportClientError,
onSettingsChanged(apply){listeners.add(apply);},
api,
message,
mount(){
window.addEventListener('error',e=>reportClientError(e.error?.stack||e.message));
window.addEventListener('unhandledrejection',e=>reportClientError(e.reason?.stack||e.reason));
for(const [id,action] of [['openDiagnosticLogs','open'],['exportDiagnosticLogs','export']])app.session.el(id).onclick=async()=>{const button=app.session.el(id);button.disabled=true;try{const result=await api('diagnostics',{action});if(action==='export')alert('진단 로그 ZIP을 만들었습니다. 열린 폴더에서 선택된 파일을 개발자에게 보내 주세요.\n'+result.path);}catch(error){alert('진단 로그 처리 실패: '+error.message);}finally{button.disabled=false;}};
}
};
});
