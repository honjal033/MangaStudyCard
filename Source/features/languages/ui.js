/** card_languages — explicit reader dependencies: cardDocument, cardEditor, cardRender, session, sync, toolbar, transport. */
ReaderApp.installers.install_card_languages = app => {
/* The file chooses a language pair; the app separately owns its enabled language list. */
(()=>{
'use strict';
const knownNames={ja:'일본어',ko:'한국어',en:'영어',zh:'중국어',es:'스페인어',fr:'프랑스어',de:'독일어',pt:'포르투갈어',it:'이탈리아어',ru:'러시아어',vi:'베트남어',th:'태국어',id:'인도네시아어',ar:'아랍어'};
const defaults=[{code:'ja',name:'일본어',source:true,target:false},{code:'ko',name:'한국어',source:false,target:true}];
let preferences=structuredClone(defaults),codeCatalog=null;
async function loadCodes(){if(!codeCatalog){const value=await app.transport.api('language-codes',{});if(!value.names||!value.aliases)throw Error('내장 언어 코드 목록을 불러오지 못했습니다.');codeCatalog=value;}const list=app.session.el('languageCodeChoices');if(!list.children.length)for(const code of Object.keys(codeCatalog.names).sort()){const option=document.createElement('option');option.value=code;option.label=code+' - '+codeCatalog.names[code];list.append(option);}}
const sorted=items=>[...items].sort((a,b)=>a.code.localeCompare(b.code,'en'));
const caption=code=>code+' - '+(preferences.find(v=>v.code===code)?.name||knownNames[code]||code);
const allowed=(code,role)=>preferences.some(v=>v.code===code&&v[role]);
const metaKeys=['source_language','target_language','language_catalog','language_revision'];
const pair=()=>({source_language:app.session.book?.source_language||'ja',target_language:app.session.book?.target_language||'ko'});
const style=document.createElement('style');style.textContent=`
#cardLanguagesDialog,#languageListDialog{width:min(650px,94vw);max-height:88vh;box-sizing:border-box;padding:22px;color:#e3e6df;background:#242b24;border:1px solid #606a5d;border-radius:9px;overflow:auto}
#cardLanguagesDialog h3,#languageListDialog h3{margin:0}#cardLanguagesDialog p,#languageListDialog p{font-size:13px;line-height:1.6;color:#bbc5b7}
.language-heading,.language-footer,.language-source-heading,.language-target-row{display:flex;align-items:center;gap:12px;justify-content:space-between}
.language-heading button{padding:3px 10px;font-size:24px}.language-footer{justify-content:flex-end;margin-top:18px}
.language-pickers{display:grid;grid-template-columns:1fr 1fr;gap:14px}.language-pickers label{display:grid;gap:6px;font-size:13px}
.language-pickers select,#languageAddForm input[type=text],#sourceSearch{width:100%;box-sizing:border-box;padding:8px;background:#171d18;color:inherit;border:1px solid #596653;border-radius:4px}
#sourceSearch{margin-top:12px}#currentBookSource option{padding:3px 6px}
#languageCopyLabel{display:flex;gap:7px;align-items:center;margin:14px 0;font-size:13px}
.current-source{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-top:16px}.current-source label{font-size:14px}.current-source select{flex:1;min-width:130px;padding:8px;background:#171d18;color:inherit;border:1px solid #596653;border-radius:4px}
#languageStored{margin-top:20px;border-top:1px solid #4b5747}.language-source{padding:14px 0;border-bottom:1px solid #4b5747}
.language-source-heading strong{font-size:14px}.language-source-heading>div{flex:1}.language-source small{display:block;color:#b3bdae;font-size:12px;margin-top:4px}
.language-target-row{padding:9px 0 0 18px}.language-target-row>span{flex:1}.language-target-row button,.language-source-heading button{padding:5px 8px;font-size:12px}
#cardLanguagesDialog button[data-delete]{color:#efb5af}#languageError,#languageListStatus{min-height:1.4em}#languageError,[data-error=true]{color:#ffb4a8!important}
.language-manage-actions{display:flex;align-items:center;gap:8px}.language-manage-actions button{white-space:nowrap}#languageListButton{margin:0}#languageCodeError{min-height:1.4em;font-size:12px;color:#ffb4a8;margin:6px 0 0}#languageListRows{width:100%;border-collapse:collapse;margin:16px 0}#languageListRows th,#languageListRows td{padding:9px 6px;border-bottom:1px solid #4b5747;text-align:center;font-size:13px}#languageListRows th:first-child,#languageListRows td:first-child{text-align:left}#languageListRows input{accent-color:#9ebd86;width:16px;height:16px}#languageListRows button{padding:4px 8px;font-size:12px}
#languageAddForm{padding-top:8px;border-top:1px solid #4b5747}#languageAddForm h4{font-size:14px;margin:8px 0 12px}.language-add-fields{display:grid;grid-template-columns:110px 1fr;gap:12px}.language-add-fields label{font-size:12px;display:grid;gap:5px}.language-add-actions{display:flex;align-items:center;gap:16px;margin-top:12px}.language-add-actions label{font-size:13px}.language-add-actions button{margin-left:auto}
`;document.head.append(style);
const dialog=document.createElement('dialog');dialog.id='cardLanguagesDialog';dialog.setAttribute('aria-labelledby','languageTitle');
dialog.innerHTML=`<div class="language-heading"><h3 id="languageTitle">카드 언어 관리</h3><button id="languageCloseX" type="button" aria-label="닫기">×</button></div>
<p id="languageBook"></p><form id="languageForm"><div class="language-pickers"><label>원문 언어<select id="languageSource" required></select></label><label>번역 언어<select id="languageTarget" required></select></label></div>
<label id="languageCopyLabel"><input id="languageCopy" type="checkbox" checked>새 원문 언어에 현재 원문 복사</label><div class="language-manage-actions"><button id="languageApply" type="submit">선택한 언어로 전환</button><button id="languageListButton" type="button" aria-haspopup="dialog" aria-controls="languageListDialog"></button></div></form><p id="languageSelectionHint"></p>
<p>언어 선택은 현재 카드 파일 전체에 적용합니다. 다른 언어의 자료는 보관하고 선택한 언어의 내용만 표시합니다. 일본어 한글 음역은 ja-ko에 저장합니다.</p>
<div id="languageStored"></div><p id="languageError" role="status"></p><div class="language-footer"><button id="languageClose" type="button">닫기</button></div>`;
document.body.append(dialog);
const listDialog=document.createElement('dialog');listDialog.id='languageListDialog';listDialog.setAttribute('aria-labelledby','languageListTitle');
listDialog.innerHTML=`<div class="language-heading"><h3 id="languageListTitle">사용 언어 설정</h3><button id="languageListCloseX" type="button" aria-label="닫기">×</button></div>
<input type="search" id="sourceSearch" aria-label="바꿀 언어 검색" aria-controls="currentBookSource" placeholder="바꿀 언어 검색 · 영어, English, en" autocomplete="off">
<div class="current-source"><label for="storedBookSource">원문 언어 교체</label><select id="storedBookSource"></select><span aria-hidden="true">→</span><select id="currentBookSource" aria-label="바꿀 원문 언어"></select><button type="button" id="applyBookSource">전체 교체</button></div>
<p id="currentSourceHint" role="status"></p>
<div id="languageOptions">
<p>‘코드 - 이름’을 눌러 언어를 바꾸세요. 원문·번역 체크는 유지됩니다. 이 목록은 프로그램 전체에 즉시 저장되며 작품의 카드 내용은 바뀌지 않습니다.</p>
<table id="languageListRows"><thead><tr><th scope="col">코드 - 이름</th><th scope="col">원문</th><th scope="col">번역</th><th scope="col">목록</th></tr></thead><tbody></tbody></table>
<form id="languageAddForm" novalidate><h4>언어 추가</h4><div class="language-add-fields"><label>코드<input id="languageAddCode" type="text" placeholder="예: en" list="languageCodeChoices" aria-describedby="languageCodeError" maxlength="16" autocomplete="off"></label><label>이름<input id="languageAddName" type="text" placeholder="코드를 입력하면 자동 표시" readonly autocomplete="off"></label></div><datalist id="languageCodeChoices"></datalist><p id="languageCodeError" role="status"></p><div class="language-add-actions"><label><input id="languageAddSource" type="checkbox">원문</label><label><input id="languageAddTarget" type="checkbox">번역</label><button type="submit" id="languageAdd">추가</button></div></form>
<p>목록에서 제거해도 카드에 저장된 원문·음역·번역·주석은 보존합니다.</p></div><p id="languageListStatus" role="status"></p><button id="languageListRetry" type="button" hidden>저장 다시 시도</button><div class="language-footer"><button id="languageListClose" type="button">닫기</button></div>`;
document.body.append(listDialog);
const menu=document.createElement('button');menu.id='cardLanguagesButton';menu.type='button';menu.setAttribute('aria-haspopup','dialog');menu.setAttribute('aria-controls',dialog.id);app.toolbar.setSettingsAction(menu,'카드 언어 관리');app.session.el('cardFieldSettings').after(menu);
app.toolbar.setSettingsAction(app.session.el('languageListButton'),'사용 언어 설정');
let current=null,busy=false,listLoading=false,listFailed=false,listQueue=Promise.resolve(),listVersion=0;
function picker(select,role,value){
 const choices=sorted(preferences.filter(item=>item[role]));select.replaceChildren();
 if(!choices.some(item=>item.code===value)){const empty=document.createElement('option');empty.value='';empty.textContent=choices.length?'언어 선택':'사용 언어를 추가하세요';empty.disabled=true;select.append(empty);}
 for(const item of choices){const option=document.createElement('option');option.value=item.code;option.textContent=caption(item.code);select.append(option);}
 select.value=choices.some(item=>item.code===value)?value:'';
}
function selectionState(){app.session.el('languageApply').disabled=busy||!app.session.el('languageSource').value||!app.session.el('languageTarget').value;}
function sync(){
 const p=pair();menu.hidden=!app.session.book;app.session.el('cardFieldSettings').querySelector('summary').textContent='카드 내용 표시 · '+p.source_language+'-'+p.target_language;
 const form=app.session.el('editor').querySelector('form'),labels={original:caption(p.source_language)+' 원문',reading:'음역 · '+p.source_language+'-'+p.target_language+(p.source_language==='ja'&&p.target_language==='ko'?' · 한글 발음':''),translation:caption(p.target_language)+' 번역',note:caption(p.target_language)+' 주석'};
 for(const [key,label] of Object.entries(labels)){const node=form.elements[key].parentElement.firstChild;if(node?.nodeType===Node.TEXT_NODE)node.textContent=label;}
}
function adopt(updated){for(const key of metaKeys)if(key in updated)app.session.book[key]=updated[key];}
async function flush(){if(app.session.editing&&app.session.el('editor').open)app.cardEditor.saveEditingCard(false);await app.session.pending;await window.BoxTranslations?.flush();}
async function reload(bid){if(app.session.book?.book!==bid)return;const fresh=await app.transport.api('load',{book:bid});if(app.session.book?.book!==bid)return;app.cardDocument.replaceCards(fresh);app.cardRender.render();await window.BoxTranslations?.reload();}
function controls(disabled){dialog.querySelectorAll('button,input,select').forEach(n=>n.disabled=disabled);if(!disabled)selectionState();}
function draw(data){
 current=data;picker(app.session.el('languageSource'),'source',data.source_language);picker(app.session.el('languageTarget'),'target',data.target_language);
 app.session.el('languageSelectionHint').textContent=allowed(data.source_language,'source')&&allowed(data.target_language,'target')?'':'현재 파일은 '+caption(data.source_language)+' 원문 / '+caption(data.target_language)+' 번역입니다. 목록에서 빠진 언어는 사용 언어 설정에서 다시 추가할 수 있습니다.';
 app.session.el('languageStored').replaceChildren();
 for(const src of Object.keys(data.language_catalog).sort()){
  const targets=[...data.language_catalog[src]].sort(),stat=data.counts?.[src]||{original:0,targets:{}};
  const section=document.createElement('section');section.className='language-source';const heading=document.createElement('div');heading.className='language-source-heading';
  const title=document.createElement('div'),strong=document.createElement('strong'),small=document.createElement('small');strong.textContent=caption(src)+' 원문';small.textContent='원문 '+stat.original+'개';title.append(strong,small);
  const rename=document.createElement('button');rename.type='button';rename.textContent='원문 언어 교체';rename.dataset.rename=src;rename.onclick=()=>openList(src);
  const remove=document.createElement('button');remove.type='button';remove.textContent='원문 묶음 삭제';remove.dataset.delete='source';remove.dataset.source=src;remove.title='이 원문과 연결된 음역·모든 번역·주석을 삭제합니다.';remove.onclick=()=>erase(src,null);heading.append(title,rename,remove);section.append(heading);
  for(const dst of targets){
   const count=stat.targets?.[dst]||{reading:0,translation:0,note:0},row=document.createElement('div');row.className='language-target-row';
   const label=document.createElement('span');label.textContent=caption(dst)+(src===data.source_language&&dst===data.target_language?' · 현재 표시':'');const note=document.createElement('small');note.textContent='음역 '+(count.reading||0)+' · 번역 '+count.translation+' · 주석 '+count.note+'개';label.append(note);
   const show=document.createElement('button');show.type='button';show.textContent='표시';show.hidden=(src===data.source_language&&dst===data.target_language)||!allowed(src,'source')||!allowed(dst,'target');show.dataset.source=src;show.dataset.target=dst;show.onclick=()=>change({source_language:src,target_language:dst});
   const del=document.createElement('button');del.type='button';del.textContent='언어쌍 삭제';del.dataset.delete='target';del.dataset.source=src;del.dataset.target=dst;del.onclick=()=>erase(src,dst);row.append(label,show,del);section.append(row);
  }
  app.session.el('languageStored').append(section);
 }
 selectionState();
}
async function change(args){
 if(busy||!app.session.book)return;
 if((!args.action||args.action==='select')&&(!allowed(args.source_language,'source')||!allowed(args.target_language,'target'))){app.session.el('languageError').textContent='사용 언어 설정에서 원문·번역 용도를 먼저 체크해 주세요.';return;}
 busy=true;controls(true);app.session.el('languageError').textContent='';const bid=app.session.book.book;
 try{await flush();const result=await app.transport.api('card-languages',{book:bid,action:'select',language_revision:current?.language_revision??app.session.book.language_revision,...args});await reload(bid);draw(result);app.sync.readerUpdates.postMessage({changed:true});return true;}
 catch(error){app.session.el('languageError').textContent=error.message;}
 finally{busy=false;controls(false);}
}
async function erase(src,dst){
 const stat=current.counts?.[src]||{},count=dst?stat.targets?.[dst]:stat;
 const label=dst?caption(src)+' 원문의 '+caption(dst)+' 음역·번역·주석':caption(src)+' 원문·음역·모든 번역·주석';
 const amount=dst?(count?.reading||0)+(count?.translation||0)+(count?.note||0):(stat.original||0)+Object.values(stat.targets||{}).reduce((n,c)=>n+(c.reading||0)+c.translation+c.note,0);
 if(amount&&!confirm(label+'을 이 카드 파일 전체에서 삭제할까요?\n다른 언어와 카드 위치·박스는 유지됩니다. 삭제한 언어 자료는 되돌릴 수 없습니다.'))return;
 await change({action:dst?'delete_target':'delete_source',source_language:src,...(dst?{target_language:dst}:{})});
}
async function readPreferences(){const result=await app.transport.api('ui-settings',{});preferences=sorted(result.card_language_options||structuredClone(defaults));sync();}
async function open(){
 if(!app.session.book)return app.transport.message('책을 먼저 열어 주세요.');if(busy)return;
 if(app.session.editing){app.cardEditor.closeAndSaveEditor();await app.session.pending;}await window.BoxTranslations?.flush();
 const bid=app.session.book.book;app.session.el('languageBook').textContent=(app.session.book.title||app.session.book.series||'현재 책')+' · 카드 파일 전체';app.session.el('languageError').textContent='';app.session.el('languageStored').replaceChildren();current=null;app.session.el('languageCopy').checked=true;
 if(!dialog.open)dialog.showModal();controls(true);
 try{await app.session.pending;const [result]=await Promise.all([app.transport.api('card-languages',{book:bid,action:'get'}),readPreferences()]);if(app.session.book?.book===bid)draw(result);}
 catch(error){app.session.el('languageError').textContent=error.message;}
 finally{controls(false);}
}
function close(){if(!busy)dialog.close();}
app.session.el('languageClose').onclick=app.session.el('languageCloseX').onclick=close;dialog.oncancel=e=>{e.preventDefault();close();};
app.session.el('languageForm').onsubmit=async e=>{e.preventDefault();await change({source_language:app.session.el('languageSource').value,target_language:app.session.el('languageTarget').value,copy_original:app.session.el('languageCopy').checked});};
app.session.el('languageSource').onchange=app.session.el('languageTarget').onchange=selectionState;menu.onclick=open;
function listStatus(text,error=false){app.session.el('languageListStatus').textContent=text;app.session.el('languageListStatus').dataset.error=String(error);}
const storedSource=app.session.el('storedBookSource'),bookSource=app.session.el('currentBookSource'),applySource=app.session.el('applyBookSource'),sourceHint=app.session.el('currentSourceHint');
function sourceState(){
 const code=bookSource.value,active=storedSource.value;
 applySource.disabled=listLoading||busy||!current||!active||!code||code===active;
 sourceHint.dataset.error='false';
 sourceHint.textContent=!current?'작품을 먼저 열어 주세요.':!code
  ?(bookSource.options.length?'검색 결과에서 바꿀 언어를 선택하세요.':'일치하는 언어가 없습니다. 이름이나 코드를 확인하세요.'):code===active
  ?'이 작품에서 언어가 잘못 지정된 원문을 선택하고 오른쪽에서 올바른 언어를 고르세요.'
  :'이 작품의 '+caption(active)+' 원문 '+(current.counts?.[active]?.original||0)+'개를 '+bookSource.selectedOptions[0].textContent+'로 교체합니다. 원문·번역·주석은 그대로 옮기고 기존 언어 항목은 없어집니다.'+(code==='en'?' 영어 음역은 비웁니다.':'');
}
const sourceSearch=app.session.el('sourceSearch');
const englishNames=new Intl.DisplayNames(['en'],{type:'language',fallback:'none'});
let sourceIndex=[],initialCode='';
function filterSources(){
 const query=sourceSearch.value.trim().toLowerCase();
 const alias=codeCatalog?.aliases[query];
 const matches=sourceIndex.filter(item=>item.code===alias||item.key.includes(query));
 const exact=matches.find(item=>item.code===alias||item.code===query||item.name===query||item.english===query);
 bookSource.size=query&&matches.length>1?Math.min(5,matches.length):1;
 bookSource.replaceChildren(...matches.map(item=>new Option(item.label,item.code)));
 bookSource.value=query?(exact?.code||(matches.length===1?matches[0].code:'')):initialCode;
 sourceState();
}
sourceSearch.oninput=filterSources;
sourceSearch.onkeydown=event=>{
 if(event.isComposing)return;
 if(event.key==='ArrowDown'||event.key==='Enter'){
  event.preventDefault();
  if(bookSource.options.length)bookSource.focus();
 }
};
function sourceChoices(from){
 const names=codeCatalog?.names||knownNames;
 storedSource.replaceChildren(...Object.keys(current?.language_catalog||{}).map(code=>new Option(caption(code),code)));
 storedSource.value=from||current?.source_language||'';
 const codes=new Set(['ja','en',...preferences.filter(p=>p.source).map(p=>p.code),...Object.keys(current?.language_catalog||{}),...Object.keys(names).sort()]);
 sourceIndex=[...codes].map(code=>{
  const name=names[code]||knownNames[code]||code,label=code+' - '+name;
  const english=/^[a-z]{2,3}$/.test(code)?(englishNames.of(code)||'').toLowerCase():'';
  return {code,label,name:name.toLowerCase(),english,key:label.toLowerCase()+' '+english};
 });
 initialCode=from==='ja'?'en':storedSource.value;
 sourceSearch.value='';filterSources();
}
storedSource.onchange=bookSource.onchange=sourceState;
applySource.onclick=async()=>{
 if(applySource.disabled||listLoading||!current)return;
 const source=bookSource.value,from=storedSource.value,target=current.target_language,bid=app.session.book?.book;
 if(!bid||!from||!source||source===from)return;
 listLoading=true;listDialog.querySelectorAll('select,input,button').forEach(node=>node.disabled=true);
 try{
  await listQueue;
  if(listFailed)throw Error('사용 언어 목록을 먼저 저장해 주세요.');
  const next=structuredClone(preferences);
  for(const [code,role] of [[source,'source'],[target,'target']]){
   let item=next.find(p=>p.code===code);
   if(!item){item={code,name:codeCatalog.names[code],source:false,target:false};next.push(item);}
   item[role]=true;
  }
  if(next.length>64)throw Error('사용 언어는 64개까지 등록할 수 있습니다. 목록에서 사용하지 않는 언어를 제거해 주세요.');
  if(bid!==app.session.book?.book)throw Error('작품이 변경되었습니다. 다시 열어 주세요.');
  await app.cardDocument.checkFailedSaves(false,bid);
  if(!await change({action:'rename_source',from_source:from,source_language:source,target_language:target}))throw Error(app.session.el('languageError').textContent||'원문 언어를 교체하지 못했습니다.');
  sourceChoices();sync();
  if(!allowed(source,'source')||!allowed(target,'target')){
   preferences=sorted(next);drawList();await savePreferences();
   if(listFailed)throw Error('원문 언어는 교체했지만 사용 언어 목록을 저장하지 못했습니다.');
  }
  const summary='이 작품의 원문 언어를 '+from+' → '+source+'로 교체했습니다.';
  if(app.session.el('languageOptions').hidden){
   listDialog.close();app.session.el('languageSelectionHint').textContent=summary;
  }else listStatus(summary);
 }catch(error){sourceHint.dataset.error='true';sourceHint.textContent=error.message;}
 finally{
  listLoading=false;listDialog.querySelectorAll('select,input,button').forEach(node=>node.disabled=false);
  if(sourceHint.dataset.error!=='true')sourceState();
 }
};
function drawList(){
 const body=app.session.el('languageListRows').querySelector('tbody');body.replaceChildren();
 for(const item of sorted(preferences)){
  const row=document.createElement('tr');row.dataset.code=item.code;const name=document.createElement('td');row.append(name);
  const picker=document.createElement('select'),names=codeCatalog?.names||knownNames;
  picker.setAttribute('aria-label',caption(item.code)+' 코드 변경');
  picker.style.width='100%';picker.style.minWidth='0';picker.style.maxWidth='16em';
  const codes=new Set([item.code,'en','ja','ko',...Object.keys(names).sort()]);
  for(const code of codes){
   if(code!==item.code&&preferences.some(p=>p.code===code))continue;
   picker.add(new Option(code+' - '+(names[code]||code),code));
  }
  picker.onchange=()=>{
   const code=picker.value;
   if(code===item.code||!names[code])return;
   item.code=code;item.name=names[code];drawList();return savePreferences();
  };
  name.append(picker);
  for(const [role,label] of [['source','원문'],['target','번역']]){const cell=document.createElement('td'),input=document.createElement('input');input.type='checkbox';input.checked=item[role];input.dataset.role=role;input.setAttribute('aria-label',caption(item.code)+' '+label+'에 사용');input.onchange=()=>{item[role]=input.checked;savePreferences();};cell.append(input);row.append(cell);}
  const cell=document.createElement('td'),remove=document.createElement('button');remove.type='button';remove.textContent='제거';remove.title='선택 목록에서 제거 · 카드 내용은 보존';remove.onclick=()=>{preferences=preferences.filter(v=>v.code!==item.code);drawList();return savePreferences();};cell.append(remove);row.append(cell);body.append(row);
 }
 if(!preferences.length){const row=document.createElement('tr'),cell=document.createElement('td');cell.colSpan=4;cell.textContent='사용할 언어를 아래에서 추가하세요.';row.append(cell);body.append(row);}
}
function savePreferences(){
 const version=++listVersion,snapshot=structuredClone(sorted(preferences));listStatus('저장 중');app.session.el('languageListRetry').hidden=true;
 listQueue=listQueue.then(async()=>{try{await app.transport.api('ui-settings',{card_language_options:snapshot});if(version===listVersion){listFailed=false;listStatus('저장됨');sync();if(current)draw(current);}}
 catch(error){if(version===listVersion){listFailed=true;listStatus('저장 실패 · '+error.message,true);app.session.el('languageListRetry').hidden=false;}}});return listQueue;
}
async function openList(from){
 if(listLoading)return;
 app.session.el('languageOptions').hidden=!!from;
 app.session.el('languageListTitle').textContent=from?'이 작품의 원문 언어 교체':'사용 언어 설정';
 listLoading=true;if(!listDialog.open)listDialog.showModal();listDialog.querySelectorAll('input,button,select').forEach(n=>n.disabled=true);listStatus('불러오는 중');
 try{await listQueue;await Promise.all([readPreferences(),loadCodes()]);listFailed=false;drawList();sourceChoices(from);listDialog.scrollTop=0;listStatus('');app.session.el('languageListRetry').hidden=true;}
 catch(error){listStatus(error.message,true);}
 finally{listLoading=false;listDialog.querySelectorAll('input,button,select').forEach(n=>n.disabled=false);app.session.el('languageAdd').disabled=!codeCatalog;sourceState();}
}
async function closeList(){if(listLoading)return;await listQueue;if(listFailed)return;listDialog.close();if(current)draw(current);}
app.session.el('languageListButton').onclick=()=>openList();app.session.el('languageListCloseX').onclick=app.session.el('languageListClose').onclick=closeList;listDialog.oncancel=e=>{e.preventDefault();closeList();};app.session.el('languageListRetry').onclick=savePreferences;
function enteredCode(showError=false){
 const input=app.session.el('languageAddCode'),value=input.value.trim().toLowerCase(),code=codeCatalog?.aliases[value];
 app.session.el('languageAddName').value=code?codeCatalog.names[code]:'';
 const invalid=!!value&&!code;input.setAttribute('aria-invalid',String(invalid));
 app.session.el('languageCodeError').textContent=(invalid&&(showError||value.length>=2))||showError&&!code?'존재하지 않는 언어 코드입니다. 내장 코드 목록에서 선택해 주세요.':'';
 return code;
}
app.session.el('languageAddCode').oninput=()=>{app.session.el('languageAddCode').value=app.session.el('languageAddCode').value.toLowerCase();enteredCode();};
app.session.el('languageAddForm').onsubmit=async e=>{
 e.preventDefault();const code=enteredCode(true),source=app.session.el('languageAddSource').checked,target=app.session.el('languageAddTarget').checked;
 if(!code){listStatus(app.session.el('languageCodeError').textContent,true);return;}
 if(!source&&!target){listStatus('원문·번역 중 사용할 항목을 체크해 주세요.',true);return;}
 if(preferences.some(v=>v.code===code)){listStatus('이미 추가한 코드입니다. 목록에서 용도를 변경하세요.',true);return;}
 preferences.push({code,name:codeCatalog.names[code],source,target});preferences=sorted(preferences);drawList();await savePreferences();if(!listFailed){app.session.el('languageAddForm').reset();enteredCode();}
};
// Bank/merge helpers follow; language-list preferences never edit card contents.
function bank(card){
 const data=structuredClone(card.language_data||{}),p=pair(),shared=Object.hasOwn(data[p.source_language]||{},'reading'),explicitKo=Object.hasOwn(data[p.source_language]?.translations?.ko||{},'reading');
 for(const entry of Object.values(data))if(Object.hasOwn(entry,'reading')){const target=(entry.translations??={}).ko??={};if(!Object.hasOwn(target,'reading'))target.reading=entry.reading;delete entry.reading;}
 const entry=data[p.source_language]??={};entry.original=card.original||'';const dst=(entry.translations??={})[p.target_language]??={};for(const k of ['translation','note'])dst[k]=card[k]||'';
 if(!(shared&&(!Object.hasOwn(card,'reading')||(p.target_language!=='ko'&&explicitKo))))(entry.translations[shared?'ko':p.target_language]??={}).reading=card.reading||'';return data;
}
function merge(items,merged){
 if(!items.some(c=>c.language_data))return;
 const banks=items.map(bank),result={};const join=(entries,k)=>entries.map(e=>(e?.[k]||'').trim()).filter(Boolean).join(k==='note'?'\n':' ');
 for(const source of new Set(banks.flatMap(d=>Object.keys(d)))){
  const entries=banks.map(d=>d[source]).filter(Boolean),entry={...structuredClone(entries[0]),original:join(entries,'original'),translations:{}};
  if(entries.some(e=>e.original_ocr))entry.original_ocr=join(entries,'original_ocr');
  for(const target of new Set(entries.flatMap(e=>Object.keys(e.translations||{})))){const texts=entries.map(e=>e.translations?.[target]).filter(Boolean);entry.translations[target]={...structuredClone(texts[0]),reading:join(texts,'reading'),translation:join(texts,'translation'),note:join(texts,'note')};}
  result[source]=entry;
 }
 merged.language_data=result;
}
function hasContent(card){return Object.values(bank(card)).some(entry=>entry.original?.trim()||Object.values(entry.translations||{}).some(t=>t.reading?.trim()||t.translation?.trim()||t.note?.trim()));}
window.CardLanguages={open,sync,adopt,merge,hasContent};sync();
})();

};
