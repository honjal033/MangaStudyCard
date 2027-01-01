/** Local recovery and usage dialogs. Opening these never contacts an AI provider. */
ReaderApp.define('records',app=>{
 const el=id=>app.session.el(id);
 const fmt=n=>n.toLocaleString('ko-KR');
 const money=n=>n>0&&n<0.000001?'< $0.000001':'$'+n.toFixed(6);
 const size=n=>n>=1048576?(n/1048576).toFixed(2)+' MB':Math.ceil(n/1024)+' KB';
 const providers={openai:'OpenAI API',xai:'Grok API',codex:'Codex CLI',grok:'Grok CLI',gemini:'Gemini CLI',claude:'Claude Code',antigravity:'Antigravity'};
 function box(title,body){
  const dialog=document.createElement('dialog');
  dialog.className='recordsDialog';
  dialog.setAttribute('aria-label',title);
  dialog.innerHTML='<header><h3></h3><button aria-label="닫기">×</button></header>'+body+'<p role="status"></p>';
  dialog.querySelector('h3').textContent=title;
  dialog.querySelector('header button').onclick=()=>dialog.close();
  dialog.onclose=()=>dialog.remove();
  document.body.append(dialog);
  el('toolsDialog').close();
  dialog.showModal();
  return dialog;
 }
 function row(title,description){
  const entry=document.createElement('section');
  entry.innerHTML='<div><strong></strong><small></small></div>';
  entry.querySelector('strong').textContent=title;
  entry.querySelector('small').textContent=description;
  return entry;
 }
 async function refresh(dialog,path,args,render){
  if(dialog.ariaBusy==='true')return;
  const status=dialog.querySelector('[role=status]');
  status.textContent='불러오는 중…';
  dialog.ariaBusy='true';
  try{
   const result=await app.transport.api(path,args);
   status.textContent='';
   render(result,status);
  }catch(error){status.textContent=error.message;return false;}
  finally{dialog.ariaBusy='false';}
  return true;
 }
 function recovery(){
  const dialog=box('자막 복구 설정',`
   <p>작품별로 덮어쓰기 직전 자막을 한 개씩 압축해 7일간 보관합니다. 용량을 넘으면 오래된 복구본부터 삭제합니다.</p>
   <form><label>최대 용량 <input id="recoveryLimit" type="number" min="0" max="4096" required disabled> MB</label><button disabled>저장</button></form>
   <small>0으로 저장하면 복구본을 모두 삭제하고 보관을 중지합니다. 한도보다 큰 파일은 보관하지 않습니다.</small>
   <h4></h4><div class="recordsList"></div>
   <small>복구본은 작품 옆에 새 파일로 저장됩니다. 자막 파일 열기에서 선택하거나 뷰어로 끌어놓으세요.</small>`);
  const input=dialog.querySelector('input'),form=dialog.querySelector('form');
  let current;
  function load(args){
   return refresh(dialog,'subtitle-recovery',args,(data,status)=>{
    current=data;
    input.value=data.limit;
    input.disabled=form.querySelector('button').disabled=false;
    dialog.querySelector('h4').textContent='복구본 '+data.files.length+'개 · '+size(data.used)+' / '+data.limit+' MB';
    dialog.querySelector('.recordsList').replaceChildren(...data.files.map(file=>{
     const item=row(file.name,new Date(file.time).toLocaleString('ko-KR')+' · '+size(file.size));
     const button=document.createElement('button');
     button.textContent='복사본 복구';
     button.onclick=()=>load({restore:file.token});
     item.append(button);return item;
    }));
    if(data.restored)status.textContent='복구한 파일 · '+data.restored;
    else if('limit' in args)status.textContent='복구 용량을 저장했습니다.';
   });
  }
  form.onsubmit=async e=>{
   e.preventDefault();
   if(!current||dialog.ariaBusy==='true')return;
   const limit=input.valueAsNumber;
   let used=current.used,removed=0;
   for(const f of [...current.files].reverse()){
    if(used<=limit*1048576)break;
    used-=f.size;removed++;
   }
   if(removed&&!confirm('용량을 변경하면 오래된 복구본 '+removed+'개가 삭제됩니다. 계속할까요?')){
    input.value=current.limit;return;
   }
   input.disabled=form.querySelector('button').disabled=true;
   try{if(!await load({limit}))input.value=current.limit;}
   finally{input.disabled=form.querySelector('button').disabled=false;}
  };
  load({});
 }
 function usage(){
  const dialog=box('AI 사용량 · 비용',`
   <div class="recordsTotals"></div><div class="recordsList"></div>
   <small>이 앱에서 사용량이나 금액을 받은 응답만 누적합니다. 추정액은 기본 단가 기준이며 CLI 표시 비용과 실제 결제액은 다를 수 있습니다. 별도 조회 요청은 보내지 않습니다.</small>
   <button id="resetUsage">집계 초기화</button>`);
  function load(args){
   refresh(dialog,'ai-usage',args,({rows})=>{
    const sum=kind=>rows.filter(r=>r.kind===kind).reduce((n,r)=>n+r.usd,0);
    const total=k=>rows.reduce((n,r)=>n+r[k],0);
    const totals=dialog.querySelector('.recordsTotals');
    totals.textContent=rows.length?'응답 '+fmt(total('calls'))+'건 · 입력 '+fmt(total('incoming'))+' / 출력 '+fmt(total('outgoing'))+' 토큰':'아직 집계된 응답이 없습니다.';
    for(const [kind,label] of [['reported','응답 제공액'],['estimated','추정액']]){
     if(rows.some(r=>r.kind===kind))totals.append(row(label,money(sum(kind))));
    }
    dialog.querySelector('.recordsList').replaceChildren(...rows.map(r=>{
     const title=(providers[r.engine]||r.engine)+(r.model==='CLI'?'':' · '+r.model);
     const tokens=r.metered?'입력 '+fmt(r.incoming)+' / 출력 '+fmt(r.outgoing)+' 토큰':'토큰 미제공';
     const item=row(title,fmt(r.calls)+'건 · '+tokens);
     const cost=document.createElement('span');
     cost.textContent=r.kind==='unknown'?'금액 미확인':(r.kind==='estimated'?'추정 ':'응답 ')+money(r.usd);
     item.append(cost);return item;
    }));
    dialog.querySelector('#resetUsage').disabled=!rows.length;
   });
  }
  dialog.querySelector('#resetUsage').onclick=()=>{if(confirm('이 앱에 기록된 사용량과 비용 합계를 지울까요?'))load({reset:true});};
  load({});
 }
 return {mount(){el('openRecovery').onclick=recovery;el('openUsage').onclick=usage;}};
});
