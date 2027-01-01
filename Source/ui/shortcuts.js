/** keyboard_shortcuts — explicit reader dependencies: bookmarks, boxes, chrome, imports, library, regions, selection, session, transport, viewer. */
ReaderApp.installers.install_keyboard_shortcuts = app => {
/* Physical key names keep reader shortcuts usable with the Korean IME selected. */
window.ShortcutKeys = (() => {
 const aliases={Space:'Space',Equal:'=',Minus:'-',BracketLeft:'[',BracketRight:']',Backquote:'`',Slash:'/',Backslash:'\\',Comma:',',Period:'.',Semicolon:';',Quote:"'"};
 function fromEvent(e){
  if(e.metaKey||['Control','Shift','Alt','Meta','AltGraph','Dead','Unidentified'].includes(e.key))return null;
  let key=e.code;
  if(/^Key[A-Z]$/.test(key))key=key.slice(3);
  else if(/^Digit\d$/.test(key))key=key.slice(5);
  else key=aliases[key]||key||e.key;
  return [...(e.ctrlKey?['Ctrl']:[]),...(e.altKey?['Alt']:[]),...(e.shiftKey?['Shift']:[]),key].join('+');
 }
 const names={ArrowLeft:'←',ArrowRight:'→',ArrowUp:'↑',ArrowDown:'↓',Escape:'Esc',Backquote:'`',NumpadAdd:'Num +',NumpadSubtract:'Num −',NumpadMultiply:'Num *',NumpadEnter:'Num Enter',MouseBack:'마우스 뒤로',MouseForward:'마우스 앞으로'};
 function label(key){return key.split('+').map(part=>names[part]||part.replace(/^Numpad(\d)$/,'Num $1')).join('+').replace('Shift+=','+');}
 function conflict(bindings,key,except){return Object.keys(bindings).find(id=>id!==except&&bindings[id].includes(key));}
 function keycaps(host,key){
  host.setAttribute('aria-label',label(key));key.split('+').forEach((part,index)=>{if(index){const plus=document.createElement('span');plus.className='key-plus';plus.textContent='+';host.append(plus);}const cap=document.createElement('kbd');cap.className='shortcut-keycap';cap.textContent=names[part]||part.replace(/^Numpad(\d)$/,'Num $1');host.append(cap);});
 }
 return {fromEvent,label,conflict,keycaps};
})();

window.ReaderShortcuts = (() => {
 const actions=[];
 const add=(id,group,label,keys,run,options={})=>actions.push({id,group,label,keys,run,...options});
 const click=id=>()=>{const node=app.session.el(id);if(node&&!node.disabled&&!node.hidden)return node.click();};
 const zoomTo=value=>()=>{app.session.zoom=value;app.viewer.size();};
 const jump=delta=>()=>app.viewer.turn(app.session.book.page+delta);
 function doublePage(reverse){app.viewer.spreadView=true;app.viewer.reverseSpread=reverse;app.viewer.pairOffset=app.session.book.page%2;app.viewer.show();}
 function singleStep(delta){const p=Math.max(0,Math.min(app.session.book.refs.length-1,app.session.book.page+delta));if(app.viewer.spreadView)app.viewer.pairOffset=p%2;app.viewer.turn(p);}
 async function closeBook(){
  await app.session.pending;app.regions.stopRegion();app.boxes.stopBoxAdjust();app.session.book=null;app.session.active=null;app.session.selectedCards.clear();
  for(const id of ['right','boxes','secondBoxes'])app.session.el(id).replaceChildren();
  for(const id of ['sheet','secondSheet','secondPage'])app.session.el(id).hidden=true;
  app.session.el('pic').removeAttribute('src');app.session.el('secondPage').removeAttribute('src');app.session.el('empty').hidden=false;
  app.session.el('title').textContent='책 열기';app.session.el('counter').textContent='0 / 0';app.session.el('pageFilename').textContent='';app.session.el('pageFilename').removeAttribute('title');
  window.BoxTranslations?.refresh();await app.library.showLibrary();
 }
 add('open','파일','파일·작품 열기',['F2','Ctrl+O'],()=>app.imports.openBook(),{global:true});
 add('folder','파일','폴더 열기',['F'],()=>app.imports.openBook(true),{global:true});
 add('close','파일','읽는 책 닫기',['F4'],closeBook);
 add('exit','파일','프로그램 종료',['Escape','X','Ctrl+W'],()=>app.lifecycle.requestClose(),{global:true});
 add('settings','설정','환경설정',['F5'],click('toolsButton'),{global:true,buttons:['toolsButton']});
 add('shortcuts','설정','단축키 설정·안내',['F1'],()=>open(),{global:true,buttons:['shortcutHelp']});
 add('pages','이동','전체 페이지 목록',['Enter'],app.viewer.showPages);
 add('next','이동','다음 페이지',['PageDown','ArrowDown','ArrowRight','Space','Numpad0'],()=>app.viewer.advancePages(1),{repeat:true,buttons:['next']});
 add('prev','이동','이전 페이지',['PageUp','ArrowUp','ArrowLeft','Backspace','Shift+Space'],()=>app.viewer.advancePages(-1),{repeat:true,buttons:['prev']});
 add('first','이동','첫 페이지',['Home'],()=>app.viewer.turn(0));
 add('last','이동','마지막 페이지',['End'],()=>app.viewer.turn(app.session.book.refs.length-1));
 add('next10','이동','10페이지 뒤로',['Ctrl+PageDown'],jump(10),{repeat:true});
 add('prev10','이동','10페이지 앞으로',['Ctrl+PageUp'],jump(-10),{repeat:true});
 add('next100','이동','100페이지 뒤로',['Ctrl+Shift+ArrowRight'],jump(100),{repeat:true});
 add('prev100','이동','100페이지 앞으로',['Ctrl+Shift+ArrowLeft'],jump(-100),{repeat:true});
 add('nextSingle','이동','한 페이지씩 다음으로',['Shift+PageDown'],()=>singleStep(1),{repeat:true});
 add('prevSingle','이동','한 페이지씩 이전으로',['Shift+PageUp'],()=>singleStep(-1),{repeat:true});
 add('nextVolume','이동','다음 권',[']'],click('nextVolume'),{buttons:['nextVolume']});
 add('prevVolume','이동','이전 권',['['],click('prevVolume'),{buttons:['prevVolume']});
 add('fit','보기','화면 맞춤',['1','9'],zoomTo('fit'),{buttons:['fit','contextFit']});
 add('width','보기','너비 맞춤',['8'],zoomTo('width'));
 add('actual','보기','원본 크기 100%',['0','NumpadMultiply','Shift+8'],zoomTo(1));
 add('fitLarge','보기','큰 그림만 화면 맞춤',['Z'],()=>{app.session.zoom=app.session.zoom==='fit-small'?'fit':'fit-small';app.viewer.size();});
 add('doubleForward','보기','두 장 보기 · 왼쪽부터',['7'],()=>doublePage(false));
 add('doubleReverse','보기','두 장 보기 · 오른쪽부터',['6'],()=>doublePage(true));
 add('swap','보기','두 장 보기 방향 전환',['2'],()=>{if(app.viewer.spreadView){app.viewer.reverseSpread=!app.viewer.reverseSpread;app.viewer.show();}});
 add('single','보기','한 장 보기',[],()=>{app.viewer.spreadView=false;app.viewer.show();});
 add('zoomIn','확대·스크롤','확대',['Shift+=','=','NumpadAdd'],()=>app.viewer.scale(1.25),{repeat:true,buttons:['plus']});
 add('zoomOut','확대·스크롤','축소',['-','NumpadSubtract'],()=>app.viewer.scale(.8),{repeat:true,buttons:['minus']});
 add('zoomIn1','확대·스크롤','1% 확대',['Ctrl+Shift+=','Ctrl+=','Ctrl+NumpadAdd'],()=>zoomPercent(1),{repeat:true});
 add('zoomOut1','확대·스크롤','1% 축소',['Ctrl+-','Ctrl+NumpadSubtract'],()=>zoomPercent(-1),{repeat:true});
 for(const [n,label,x,y] of [[7,'왼쪽 맨 위',0,0],[9,'오른쪽 맨 위',1,0],[1,'왼쪽 맨 아래',0,1],[3,'오른쪽 맨 아래',1,1],[5,'가운데',.5,.5],[4,'왼쪽',-.25,null],[6,'오른쪽',.25,null],[8,'위쪽',null,-.25],[2,'아래쪽',null,.25]]){
  add('pan'+n,'확대·스크롤','확대 화면 '+label,['Numpad'+n],()=>pan(n,x,y),{repeat:true});
 }
 add('fullscreen','보기','전체 화면',['Alt+Enter','N','F11'],click('full'),{buttons:['full']});
 add('header','보기','상단 도구줄 표시 전환',['`'],()=>{app.session.el('showHeader').checked=!app.session.el('showHeader').checked;app.chrome.saveBars();});
 add('footer','보기','하단 표시줄 표시 전환',['Shift+`'],()=>{app.session.el('showFooter').checked=!app.session.el('showFooter').checked;app.chrome.saveBars();});
 add('bookmark','책갈피','현재 페이지 책갈피 추가',['B'],()=>{app.bookmarks.bookmarkPage=app.session.book.page;app.session.el('bookmarkAdd').click();},{buttons:['bookmarkAdd']});
 add('bookmarks','책갈피','책갈피 목록·편집',['F3'],app.bookmarks.showBookmarks,{global:true,buttons:['bookmarkList']});
 add('recentBookmark','책갈피','최근 책갈피 열기',['Ctrl+B'],async()=>{
  const items=await app.transport.api('bookmarks',{});if(!items.length){app.transport.message('저장한 책갈피가 없습니다.');return;}
  const item=items[0];await app.session.pending;app.session.book=await app.transport.api('load',{book:item.book,bookmark_page:item.page});app.session.book.page=item.page;app.viewer.show();
 },{global:true});
 add('undo','학습기','카드 편집 되돌리기',['Ctrl+Z'],click('undoEdit'),{buttons:['undoEdit']});
 add('redo','학습기','편집 다시 실행',['Ctrl+Shift+Z','Ctrl+Y'],click('redoEdit'),{buttons:['redoEdit']});
 add('deleteCards','학습기','선택 카드 삭제',['Delete','Backspace'],app.selection.deleteSelectedCards,{context:'cards',buttons:['contextDelete']});
 add('subtitles','학습기','자막 표시 전환',[],click('boxTranslationToolbarToggle'),{buttons:['boxTranslationToolbarToggle']});
 add('subtitleSettings','학습기','카드 설정',[],click('bubbleToolsButton'),{buttons:['bubbleToolsButton']});
 add('library','학습기','만화 목록',[],click('library'),{global:true,buttons:['library']});
 function zoomPercent(delta){const pic=app.session.el('pic');if(pic.naturalWidth){app.session.zoom=Math.max(.05,Math.min(8,pic.clientWidth/pic.naturalWidth+delta/100));app.viewer.size();}}
 function pan(n,x,y){const c=app.session.el('canvas');if([1,3,5,7,9].includes(n))c.scrollTo((c.scrollWidth-c.clientWidth)*x,(c.scrollHeight-c.clientHeight)*y);else c.scrollBy((x||0)*c.clientWidth,(y||0)*c.clientHeight);}
 const mouseDefaults={MouseBack:'prev',MouseForward:'next'};
 const keyboardKeys=keys=>keys.filter(key=>typeof key==='string'&&!Object.hasOwn(mouseDefaults,key));
 function keysFor(action,overrides={}){
  const keys=Array.isArray(overrides[action.id])?overrides[action.id]:action.keys;
  const mouseKeys=Object.entries(mouseDefaults)
   .filter(([button,id])=>(Array.isArray(overrides[button])?overrides[button][0]:id)===action.id)
   .map(([button])=>button);
  return [...keyboardKeys(keys),...mouseKeys];
 }
 const readBindings=overrides=>Object.fromEntries(actions.map(action=>[action.id,keysFor(action,overrides??{})]));
 function changedBindings(){
  const overrides={};
  for(const action of actions){
   const keys=keyboardKeys(draft[action.id]);
   if(JSON.stringify(keys)!==JSON.stringify(action.keys))overrides[action.id]=keys;
  }
  // Save mouse ownership separately so existing keyboard overrides still receive mouse defaults.
  for(const [button,defaultAction] of Object.entries(mouseDefaults)){
   const owner=actions.find(action=>draft[action.id].includes(button));
   if(owner?.id!==defaultAction)overrides[button]=owner?[owner.id]:[];
  }
  return overrides;
 }
 let bindings=readBindings(),draft=null,waiting=null,collision=null,saving=false,edited=false;
 const dialog=app.session.el('shortcutDialog'),list=app.session.el('shortcutRows'),search=app.session.el('shortcutSearch'),status=app.session.el('shortcutStatus');
 function refreshHints(){
  for(const action of actions)for(const id of action.buttons||[]){
   const button=app.session.el(id);if(!button)continue;
   const keys=bindings[action.id].slice(0,3).map(ShortcutKeys.label).join(' / ');
   const detail=button.dataset.volumeLabel;
   const description=action.id==='undo'?'편집 되돌리기 · '+(app.session.el('undoEdit').dataset.undoCount??0)+'회 가능 / 한도 '+(app.session.el('undoEdit').dataset.undoLimit||5)+'회':action.id==='subtitles'?'자막':action.label+(detail?' · '+detail:'');
   const mouse=action.id==='subtitles'?[['left','표시 전환']]:action.id==='undo'&&id==='undoEdit'?[['left','되돌리기'],['right','기억할 횟수 설정']]:[];
   button.dataset.tooltipMouse=JSON.stringify(mouse);button.dataset.tooltipDescription=description;button.dataset.tooltipKeys=JSON.stringify(bindings[action.id]);button.title=description+mouse.map(([side,label])=>'\n'+(side==='left'?'좌클릭':'우클릭')+': '+label).join('')+(keys?'\n'+keys:'');
  }
  refreshTip();
 }
 const tooltip=document.createElement('div');tooltip.id='readerTooltip';tooltip.hidden=true;tooltip.setAttribute('role','tooltip');document.body.append(tooltip);
 let tipTarget=null,tipTimer=0,tipTitle='';
 let hideDescription=false,hideKeys=false;
 const tipControls=[['hideTooltipDescription','hide_tooltip_description'],['hideTooltipKeys','hide_tooltip_keys']];
 for(const [id,key] of tipControls){
  const control=app.session.el(id);
  control.onchange=async()=>{
   const next=control.checked;
   control.disabled=true;
   try{
    const saved=await app.transport.api('ui-settings',{[key]:next});
    applySettings({[key]:saved[key]??next});
   }catch(error){
    control.checked=key==='hide_tooltip_keys'?hideKeys:hideDescription;
    app.transport.message('도움말 설정 저장 실패 · '+error.message);
   }finally{control.disabled=false;}
  };
 }
 function clearTip(){clearTimeout(tipTimer);tooltip.hidden=true;if(tipTarget){if(tipTitle&&!tipTarget.hasAttribute('title'))tipTarget.title=tipTitle;tipTarget.removeAttribute('aria-describedby');}tipTarget=null;tipTitle='';}
 function paintTip(){
  if(!tipTarget||!tipTarget.isConnected)return clearTip();tooltip.replaceChildren();
  const description=document.createElement('div');description.className='tooltip-description';description.textContent=tipTarget.dataset.tooltipDescription||tipTitle;if(!hideDescription)tooltip.append(description);
  let mouse=[];try{mouse=JSON.parse(tipTarget.dataset.tooltipMouse||'[]');}catch{}
  if(mouse.length&&!hideDescription){const rows=document.createElement('div');rows.className='tooltip-mouse-actions';
   for(const [side,label] of mouse){const row=document.createElement('div');row.className='tooltip-mouse-action';row.dataset.button=side;row.setAttribute('aria-label',(side==='left'?'좌클릭':'우클릭')+': '+label);const icon=document.createElement('span');icon.className='tooltip-mouse-icon';icon.setAttribute('aria-hidden','true');icon.innerHTML='<svg viewBox="0 0 24 32" fill="none" stroke="currentColor" stroke-width="1.5"><path class="tooltip-mouse-pressed" d="'+(side==='left'?'M12 2h-1a7 7 0 0 0-7 7v4h8Z':'M12 2h1a7 7 0 0 1 7 7v4h-8Z')+'"/><rect x="4" y="2" width="16" height="27" rx="7"/><path d="M4 13h16M12 2v11"/></svg>';const description=document.createElement('span');description.textContent=label;row.append(icon,description);rows.append(row);}tooltip.append(rows);
  }
  let keys=[];try{keys=JSON.parse(tipTarget.dataset.tooltipKeys||'[]');}catch{}
  if(keys.length&&!hideKeys){const row=document.createElement('div');row.className='tooltip-shortcuts';row.setAttribute('aria-label','단축키');

   keys.forEach((key,index)=>{if(index){const separator=document.createElement('span');separator.className='key-alternative';separator.textContent='/';row.append(separator);}const chord=document.createElement('span');chord.className='key-chord';ShortcutKeys.keycaps(chord,key);row.append(chord);});tooltip.append(row);
  }
  if(!tooltip.childElementCount){tooltip.hidden=true;return;}
  tooltip.hidden=false;const rect=tipTarget.getBoundingClientRect(),box=tooltip.getBoundingClientRect();tooltip.style.left=Math.max(5,Math.min(innerWidth-box.width-5,rect.left+rect.width/2-box.width/2))+'px';tooltip.style.top=(rect.bottom+box.height+10<innerHeight?rect.bottom+7:Math.max(5,rect.top-box.height-7))+'px';
 }
 function queueTip(target){
  if(target===tipTarget)return;clearTip();if(!target||(!target.title&&!target.dataset.tooltipDescription))return;
  tipTarget=target;tipTitle=target.title;target.removeAttribute('title');target.setAttribute('aria-describedby','readerTooltip');tipTimer=setTimeout(paintTip,400);
 }
 document.addEventListener('pointerover',event=>queueTip(event.target.closest?.('button,input,select,[role="button"]')),{passive:true});
 document.addEventListener('pointerout',event=>{if(tipTarget&&tipTarget.contains(event.target)&&!tipTarget.contains(event.relatedTarget))clearTip();},{passive:true});
 document.addEventListener('focusin',event=>queueTip(event.target.closest?.('button,input,select,[role="button"]')));
 document.addEventListener('focusout',event=>{if(tipTarget?.contains(event.target))clearTip();});
 document.addEventListener('pointerdown',clearTip,true);document.addEventListener('scroll',clearTip,true);window.addEventListener('blur',clearTip);
 function refreshTip(){if(tipTarget){tipTitle=tipTarget.title||tipTitle;tipTarget.removeAttribute('title');if(!tooltip.hidden)paintTip();}}

 function render(){
  list.replaceChildren();const query=search.value.trim().toLowerCase();let group='';
  for(const a of actions){
   const keys=draft[a.id];if(query&&!(a.label+' '+a.group+' '+keys.map(ShortcutKeys.label).join(' ')).toLowerCase().includes(query))continue;
   if(group!==a.group){group=a.group;const h=document.createElement('h4');h.textContent=group;list.append(h);}
   const row=document.createElement('div');row.className='shortcut-row';
   const label=document.createElement('span');label.textContent=a.label;row.append(label);
   const chips=document.createElement('div');chips.className='shortcut-keys';
   for(const key of keys){const b=document.createElement('button');b.type='button';b.className='shortcut-chord';ShortcutKeys.keycaps(b,key);const remove=document.createElement('span');remove.className='key-remove';remove.textContent='×';remove.setAttribute('aria-hidden','true');b.append(remove);b.title=a.label+'에서 이 키 해제';b.onclick=()=>{draft[a.id]=draft[a.id].filter(k=>k!==key);edited=true;render();};chips.append(b);}
   if(!keys.length){const empty=document.createElement('small');empty.textContent='미지정';chips.append(empty);}
   const assign=document.createElement('button');assign.textContent='지정';assign.onclick=()=>{waiting=a.id;collision=null;app.session.el('shortcutCaptureArea').hidden=false;app.session.el('shortcutCaptureLabel').textContent=a.label+' · 키 또는 마우스 옆 버튼을 누르세요';app.session.el('shortcutCapture').value='';app.session.el('shortcutReplace').hidden=true;status.textContent='';app.session.el('shortcutCapture').focus();};
   const reset=document.createElement('button');reset.textContent='기본값';reset.title='이 기능의 기본 단축키 복원';reset.onclick=()=>{const keys=keysFor(a);for(const key of keys){const other=ShortcutKeys.conflict(draft,key,a.id);if(other){status.textContent=ShortcutKeys.label(key)+' 입력을 '+actions.find(x=>x.id===other).label+'에서 먼저 해제해 주세요.';return;}}draft[a.id]=keys;edited=true;render();};
   row.append(chips,assign,reset);list.append(row);
  }
 }
 function cancelCapture(){waiting=null;collision=null;app.session.el('shortcutCaptureArea').hidden=true;app.session.el('shortcutReplace').hidden=true;}
 function assignKey(key,from){
  const keys=draft[waiting];
  if(!keys.includes(key)){
   if(!Object.hasOwn(mouseDefaults,key)&&keyboardKeys(keys).length>=16){status.textContent='한 기능에 지정할 수 있는 키보드 키는 16개까지입니다.';return;}
   keys.push(key);
  }
  if(from)draft[from]=draft[from].filter(k=>k!==key);
  edited=true;cancelCapture();status.textContent='저장을 누르면 적용됩니다.';render();
 }
 function captureKey(key){
  if(!key)return;
  app.session.el('shortcutCapture').value=ShortcutKeys.label(key);
  const other=ShortcutKeys.conflict(draft,key,waiting);
  if(!other){assignKey(key);return;}
  collision={key,other};
  status.textContent=ShortcutKeys.label(key)+' 입력은 ‘'+actions.find(a=>a.id===other).label+'’에서 사용 중입니다.';
  app.session.el('shortcutReplace').hidden=false;
 }
 app.session.el('shortcutCapture').onkeydown=e=>{
  e.preventDefault();e.stopPropagation();if(waiting&&!e.isComposing)captureKey(ShortcutKeys.fromEvent(e));
 };
 app.session.el('shortcutCaptureCancel').onclick=cancelCapture;
 app.session.el('shortcutReplace').onclick=()=>{if(waiting&&collision)assignKey(collision.key,collision.other);};
 search.oninput=render;
 app.session.el('shortcutDefaults').onclick=()=>{draft=readBindings();edited=true;cancelCapture();render();status.textContent='기본 단축키로 복원했습니다. 저장을 눌러 적용하세요.';};
 app.session.el('closeShortcuts').onclick=()=>dialog.close();dialog.addEventListener('close',cancelCapture);
 app.session.el('shortcutSave').onclick=async()=>{
  if(saving)return;saving=true;app.session.el('shortcutSave').disabled=true;status.textContent='저장 중…';
  const overrides=changedBindings();
  try{const result=await app.transport.api('ui-settings',{shortcut_bindings:overrides});if(!Object.hasOwn(result,'shortcut_bindings'))throw Error('앱을 다시 열어 새 단축키 설정을 적용해 주세요.');
   bindings=readBindings(result.shortcut_bindings);refreshHints();dialog.close();app.transport.message('단축키 설정을 저장했습니다.');
  }catch(error){status.textContent=error.message;}finally{saving=false;app.session.el('shortcutSave').disabled=false;}
 };
 function applySettings(settings){
  if('hide_tooltip_description' in settings)app.session.el('hideTooltipDescription').checked=hideDescription=settings.hide_tooltip_description===true;
  if('hide_tooltip_keys' in settings)app.session.el('hideTooltipKeys').checked=hideKeys=settings.hide_tooltip_keys===true;
  if('shortcut_bindings' in settings){
   bindings=readBindings(settings.shortcut_bindings);
   if(dialog.open&&!edited&&!waiting){draft=structuredClone(bindings);render();}
  }
  refreshHints();
 }
 async function load(){applySettings(await app.transport.api('ui-settings',{}));}
 async function open(){await ready;app.session.el('toolsDialog').close();draft=structuredClone(bindings);edited=false;search.value='';status.textContent='';cancelCapture();render();if(!dialog.open)dialog.showModal();search.focus();}
 app.transport.onSettingsChanged(applySettings);
 app.session.el('shortcutHelp').onclick=open;
 function handleEditHistory(e){
  if(e.defaultPrevented||e.isComposing||e.keyCode===229)return false;
  const key=ShortcutKeys.fromEvent(e),action=actions.find(a=>['undo','redo'].includes(a.id)&&bindings[a.id].includes(key));if(!action)return false;
  e.preventDefault();e.stopImmediatePropagation();if(!e.repeat)Promise.resolve().then(action.run).catch(error=>app.transport.message(error.message));return true;
 }
 function handle(e){
  if(e.defaultPrevented||e.isComposing||e.keyCode===229)return;
  if(e.target.closest?.('input,textarea,select,[contenteditable="true"]')||document.querySelector('dialog[open]'))return;
  if(e.key==='Escape'&&(app.boxes.boxAdjust||!app.session.el('boxContext').hidden||!app.session.el('cardContext').hidden||!app.session.el('libraryMenu').hidden)){
   e.preventDefault();app.boxes.stopBoxAdjust();app.regions.stopRegion();for(const id of ['boxContext','cardContext','libraryMenu'])app.session.el(id).hidden=true;return;
  }
  if(e.key==='Enter'&&app.boxes.boxAdjust){e.preventDefault();if(!e.repeat){app.boxes.stopBoxAdjust();app.transport.message('영역 조정을 마쳤습니다.');}return;}
  runBinding(e,ShortcutKeys.fromEvent(e));
 }
 function runBinding(e,key){
  if(['boxContext','cardContext','libraryMenu'].some(id=>!app.session.el(id).hidden))return;
  const action=actions.find(a=>a.context==='cards'&&app.session.selectedCards.size&&bindings[a.id].includes(key))||actions.find(a=>a.context!=='cards'&&bindings[a.id].includes(key));if(!action)return;
  const inReader=app.session.book&&app.session.el('libraryDialog').hidden;
  if(!action.global&&!inReader)return;
  if(action.context==='cards'&&!app.session.selectedCards.size&&!app.session.active)return;
  e.preventDefault();if(e.repeat&&!action.repeat)return;
  Promise.resolve().then(action.run).catch(error=>app.transport.message(error.message));
 }
 function handleMouseButton(event){
  const key=event.button===3?'MouseBack':event.button===4?'MouseForward':null;
  if(!key||event.defaultPrevented)return;
  // Chromium uses mouseup for browser history. Dispatch shortcuts only on auxclick.
  event.preventDefault();
  if(event.type!=='auxclick')return;
  if(dialog.open&&waiting){captureKey(key);return;}
  if(!document.querySelector('dialog[open]'))runBinding(event,key);
 }
 document.onkeydown=handle;
 document.addEventListener('mouseup',handleMouseButton);
 document.addEventListener('auxclick',handleMouseButton);
 app.session.el('canvas').onwheel=e=>{
  if(!app.session.book)return;e.preventDefault();if(!e.deltaY&&!e.deltaX)return;
  if(e.ctrlKey){app.viewer.scale(e.deltaY<0?1.1:1/1.1);return;}
  const c=app.session.el('canvas');
  if(c.scrollHeight>c.clientHeight+1||c.scrollWidth>c.clientWidth+1){
   const horizontal=e.shiftKey||c.scrollHeight<=c.clientHeight+1,delta=horizontal?(e.deltaY||e.deltaX):e.deltaY;
   const position=horizontal?c.scrollLeft:c.scrollTop,limit=horizontal?c.scrollWidth-c.clientWidth:c.scrollHeight-c.clientHeight;
   const atEdge=delta<0?position<=1:position>=limit-1;
   if(delta&&atEdge&&app.viewer.atBookBoundary(Math.sign(delta)))app.viewer.advancePages(Math.sign(delta));
   else c.scrollBy(horizontal?(e.deltaY||e.deltaX):e.deltaX,horizontal?0:e.deltaY);
  }else app.viewer.advancePages(Math.sign(e.deltaY||e.deltaX));
 };
 document.addEventListener('fullscreenchange',refreshHints);
 const ready=load().catch(error=>app.transport.message('단축키 설정 불러오기 실패 · '+error.message));
 return {open,refreshHints,handle,handleEditHistory};
})();

};
