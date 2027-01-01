/** subtitleUI — dependencies: boxes, cardFiles, hover, session, subtitleState, toolbar, transport. */
ReaderApp.define("subtitleUI", app => {
let toolbarToggle, dialog, fieldLabel, settingsButton, quick, summary, heading, management, fontInput, fontControls, preferences, preferencesButton, panelPreferences, bubbleMenu, bubbleButton, cardFields, backgroundTools, backgroundItem, opacityFlyout, arrow, flyoutTimer, fileButton, contextBalloonIds, toggle, directionMenu;
function directionIcon(button,direction,label){
  const horizontal=direction==='horizontal-tb',mirror=direction==='vertical-lr';
  const path=horizontal?'<path d="M3 5h26m-4-3 4 3-4 3M3 13h25M3 21h17"/>':'<g'+(mirror?' transform="translate(32 0) scale(-1 1)"':'')+'><path d="M29 4H3m4-3L3 4l4 3M5 10v12m-2-3 2 3 2-3M16 10v12M27 10v12"/></g>';
  button.innerHTML='<svg viewBox="0 0 32 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+path+'</svg>';button.classList.add('bt-direction-icon');button.title=label;button.setAttribute('aria-label',label);
 }

function alignmentIcon(button,alignment,label,direction='horizontal-tb'){
  const vertical=direction!=='horizontal-tb',short=alignment==='left'?[4,19]:alignment==='right'?[13,28]:[8.5,23.5];
  let artwork;
  if(vertical){const heights=alignment==='left'?[18,13,7]:alignment==='right'?[7,13,18]:[10,18,10];artwork='<path d="'+heights.map((height,index)=>'M'+(8+index*8)+' '+(12-height/2)+'v'+height).join('')+'"/>';}
  else artwork='<path d="M4 3h24M'+short[0]+' 9H'+short[1]+'M4 15h24M'+short[0]+' 21H'+short[1]+'"/>';
  button.innerHTML='<svg viewBox="0 0 32 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true">'+artwork+'</svg>';button.classList.add('bt-direction-icon');button.dataset.orientation=vertical?'vertical':'horizontal';button.title=vertical?({left:'왼쪽 열을 길게 · 오른쪽으로 갈수록 짧게',center:'가운데 정렬 · 박스 비율에 맞춘 세로 배열',right:'오른쪽 열을 길게 · 왼쪽으로 갈수록 짧게'}[alignment]):label;button.setAttribute('aria-label',label);
 }

function closeOpacityFlyout(){opacityFlyout.hidden=true;}

function openOpacityFlyout(){
  clearTimeout(flyoutTimer);if(!app.session.el('btWhiteBackground').checked)return;
  opacityFlyout.hidden=false;
 }
return {
get toolbarToggle(){return toolbarToggle;}, set toolbarToggle(value){toolbarToggle=value;},
get dialog(){return dialog;}, set dialog(value){dialog=value;},
get fieldLabel(){return fieldLabel;}, set fieldLabel(value){fieldLabel=value;},
get settingsButton(){return settingsButton;}, set settingsButton(value){settingsButton=value;},
get quick(){return quick;}, set quick(value){quick=value;},
get summary(){return summary;}, set summary(value){summary=value;},
directionIcon,
alignmentIcon,
get heading(){return heading;}, set heading(value){heading=value;},
get management(){return management;}, set management(value){management=value;},
get fontInput(){return fontInput;}, set fontInput(value){fontInput=value;},
get fontControls(){return fontControls;}, set fontControls(value){fontControls=value;},
get preferences(){return preferences;}, set preferences(value){preferences=value;},
get preferencesButton(){return preferencesButton;}, set preferencesButton(value){preferencesButton=value;},
get panelPreferences(){return panelPreferences;}, set panelPreferences(value){panelPreferences=value;},
get bubbleMenu(){return bubbleMenu;}, set bubbleMenu(value){bubbleMenu=value;},
get bubbleButton(){return bubbleButton;}, set bubbleButton(value){bubbleButton=value;},
get cardFields(){return cardFields;}, set cardFields(value){cardFields=value;},
get backgroundTools(){return backgroundTools;}, set backgroundTools(value){backgroundTools=value;},
get backgroundItem(){return backgroundItem;}, set backgroundItem(value){backgroundItem=value;},
get opacityFlyout(){return opacityFlyout;}, set opacityFlyout(value){opacityFlyout=value;},
get arrow(){return arrow;}, set arrow(value){arrow=value;},
get flyoutTimer(){return flyoutTimer;}, set flyoutTimer(value){flyoutTimer=value;},
closeOpacityFlyout,
openOpacityFlyout,
get fileButton(){return fileButton;}, set fileButton(value){fileButton=value;},
get contextBalloonIds(){return contextBalloonIds;}, set contextBalloonIds(value){contextBalloonIds=value;},
get toggle(){return toggle;}, set toggle(value){toggle=value;},
get directionMenu(){return directionMenu;}, set directionMenu(value){directionMenu=value;},
mount(){
document.addEventListener('contextmenu',app.hover.clearHover,true);
document.addEventListener('scroll',app.hover.scheduleHover,true);
window.addEventListener('resize',app.hover.scheduleHover);
document.documentElement.addEventListener('pointerleave',()=>{app.hover.hoverPoint=null;app.hover.clearHover();});
window.addEventListener('blur',()=>{app.hover.hoverPoint=null;app.hover.clearHover();});
toolbarToggle = document.createElement('button');
toolbarToggle.id='boxTranslationToolbarToggle';
toolbarToggle.type='button';
toolbarToggle.hidden=true;
app.toolbar.setToolbarIcon(toolbarToggle,'subtitles','자막 표시','자막 표시 전환');
toolbarToggle.setAttribute('aria-pressed','true');
app.session.el('toolsButton').before(toolbarToggle);
toolbarToggle.onclick=async()=>{
  try{await app.subtitleState.operations;await app.subtitleState.fetchState();if(!app.session.book||!app.subtitleState.state)return;
   const bid=app.session.book.book;
   if(app.subtitleState.state.mode==='none')await app.subtitleState.mutate({action:'mode',mode:app.subtitleState.previousModes.get(bid)||(app.subtitleState.state.has_custom?'custom':'all')});
   else{app.subtitleState.previousModes.set(bid,app.subtitleState.state.mode);await app.subtitleState.mutate({action:'mode',mode:'none'});}
  }catch(e){app.transport.message(e.message);}
 };
dialog = document.createElement('dialog');
dialog.id='boxTranslationDialog';
dialog.className='bt-panel';
dialog.innerHTML=`<h3>자막 표시</h3>
 <label>현재 작품 표시<select id="btMode"><option value="all">모두 보기</option><option value="custom">사용자 정의</option><option value="none">모두 숨기기</option></select></label>
 <button id="btReset" type="button">사용자 정의 초기화 · 모두 보기</button><hr>
 <label>읽기 방향<select id="btDirection"><option value="vertical-rl">우상단 시작 · 세로</option><option value="vertical-lr">좌상단 시작 · 세로</option><option value="horizontal-tb">좌상단 시작 · 가로</option></select></label>
 <label>정렬<select id="btTextAlign"><option value="left">왼쪽 정렬</option><option value="center">가운데 정렬</option><option value="right">오른쪽 정렬</option></select></label>
 <label id="btShortAdjustmentsRow">한국어 가로 배열 규칙<input id="btShortAdjustments" type="checkbox" title="가로 전용 · 짧은 줄 합치기와 [2 2] 반복 조정 · 상위 규칙과 충돌하거나 자막이 겹치면 생략"></label>
 <label>좁은 박스 처리<select id="btLayout"><option value="expand">자동 확장 · 페이지 안에서</option><option value="inside">박스 안에 맞춤</option></select></label>
 <label>글자 크기<input id="btFontSize" type="number" min="8" max="96" step="1" title="페이지 너비 1000px 기준. 화면 확대·축소에 따라 함께 변합니다."></label>
 <label>글꼴<select id="btFont"><option value="Source Han Sans KR">본고딕 (내장 · 기본)</option><option value="Malgun Gothic">맑은 고딕</option><option value="Noto Sans KR">Noto Sans KR</option><option value="Batang">바탕</option></select></label>
 <label>자간 (em)<input id="btLetterSpacing" type="number" min="-0.1" max="1" step="0.05" title="글자 사이 간격 · 0은 기본"></label>
 <label>세로 띄어쓰기 (em)<input id="btWordSpacing" type="number" min="-0.4" max="1" step="0.05" title="기본 공백에 더할 간격 · 음수는 좁게"></label>
 <label>줄 간격 (배)<input id="btLineSpacing" type="number" min="1" max="3" step="0.05" title="세로쓰기에서는 열 사이 간격"></label>
 <label>카드 박스 색<input id="btWhiteBackground" type="checkbox"></label>
 <label id="btColorLabel">색상<span class="bt-color-controls"><input id="btBackgroundColor" type="color" value="#ffffff" title="카드 박스 색 선택"><button type="button" id="btWhiteColor" class="bt-white-swatch" title="흰색으로 설정" aria-label="흰색으로 설정"></button></span></label>
 <label id="btBackgroundOpacityLabel">불투명도<input id="btBackgroundOpacity" type="range" min="0" max="100" step="1"><output id="btBackgroundOpacityValue"></output></label>
 <label>흰색 외곽선 두께<input id="btOutline" type="range" min="0" max="60" step="0.5" title="0은 외곽선 없음"><output id="btOutlineValue"></output></label>
 <p>글자 모양은 공통으로 저장됩니다. 개별 박스는 우클릭으로 켜고 끕니다. 자동 확장은 주변 그림을 덮을 수 있습니다.</p>
 <p id="btCardPath" style="overflow-wrap:anywhere;font-size:13px;color:#b0bdad"></p><div class="display-actions"><button id="btImport">카드 파일 열기</button><button id="btExport">다른 이름으로 저장</button><button id="btAutomatic" hidden>자동 연결로 되돌리기</button><button id="btClose">닫기</button></div><p id="boxTranslationStatus" role="status"></p>`;
document.body.append(dialog);
fieldLabel = document.createElement('label');
fieldLabel.innerHTML='표시 언어<select id="btField"><option value="original">원문</option><option value="reading">音 · 음역</option><option value="translation">번역</option></select>';
app.session.el('btDirection').closest('label').before(fieldLabel);
settingsButton = document.createElement('button');
settingsButton.id='boxTranslationSettings';
settingsButton.textContent='자막 표시 설정';
app.session.el('toolsDialog').prepend(settingsButton);
quick = document.createElement('details');
quick.id='btQuick';
summary = document.createElement('summary');
summary.textContent='자막';
quick.append(summary);
settingsButton.before(quick);
quick.append(settingsButton);
settingsButton.textContent='빠른 조절 패널';
for(const [value,label] of [['all','모두 보기'],['custom','사용자 정의'],['none','모두 숨기기']]){
  const button=document.createElement('button');button.dataset.btMode=value;button.dataset.label=label;button.textContent=label;
  button.onclick=()=>{app.session.el('toolsDialog').close();app.subtitleState.mutate({action:'mode',mode:value});};quick.insertBefore(button,settingsButton);
 }
quick.onmouseenter=()=>{quick.open=true;};
quick.onmouseleave=()=>{if(!quick.contains(document.activeElement))quick.open=false;};
for(const [id,labels] of [['btMode',['모두 보기','사용자 정의','모두 숨김']],['btField',['日','音','韓']],['btDirection',['','','']],['btTextAlign',['','','']],['btLayout',['자동 확장','박스 안에']]]){
  const select=app.session.el(id),group=document.createElement('span');group.className='bt-segments';group.setAttribute('role','group');group.setAttribute('aria-label',select.parentElement.firstChild.textContent.trim());
  [...select.options].forEach((option,index)=>{const button=document.createElement('button');button.type='button';button.textContent=labels[index];button.title=option.textContent;button.dataset.select=id;button.dataset.value=option.value;
   if(id==='btDirection')directionIcon(button,option.value,option.textContent);if(id==='btTextAlign')alignmentIcon(button,option.value,option.textContent);button.setAttribute('aria-label',option.textContent);
   button.onclick=()=>{select.value=option.value;select.dispatchEvent(new Event('change'));};group.append(button);});select.hidden=true;select.after(group);
 }
heading = dialog.querySelector('h3');
heading.textContent='자막';
heading.append(app.session.el('btClose'));
app.session.el('btClose').textContent='×';
app.session.el('btClose').title='설정 패널 닫기';
app.session.el('btClose').setAttribute('aria-label','설정 패널 닫기');
management = document.createElement('details');
management.className='bt-management';
management.innerHTML='<summary>설정 관리</summary>';
dialog.querySelector('.display-actions').before(management);
management.append(app.session.el('btCardPath'),dialog.querySelector('.display-actions'));
dialog.querySelector('p').textContent='변경 즉시 반영 · 자동 저장';
fontInput = app.session.el('btFontSize');
fontControls = document.createElement('span');
fontControls.className='bt-font-controls';
fontInput.before(fontControls);
fontControls.append(fontInput);
for(const [step,label] of [[-1,'−'],[1,'+']]){const b=document.createElement('button');b.textContent=label;b.type='button';b.title='글자 크기 '+(step<0?'줄이기':'늘리기');b.onclick=()=>{fontInput.value=Math.max(8,Math.min(96,Number(fontInput.value)+step));fontInput.dispatchEvent(new Event('change'));};step<0?fontControls.prepend(b):fontControls.append(b);}
preferences = document.createElement('dialog');
preferences.id='boxTranslationPreferences';
preferences.className='bt-panel bt-preferences';
preferences.innerHTML='<h3>자막 표시 환경 설정<button type="button" id="btPreferencesClose" aria-label="환경 설정 닫기">×</button></h3><p>공통 기본값 · 변경 즉시 저장</p><p id="btPreferencesStatus" role="status"></p>';
document.body.append(preferences);
for(const id of ['btFont','btLayout','btLetterSpacing','btWordSpacing','btLineSpacing','btOutline'])preferences.insertBefore(app.session.el(id).closest('label'),app.session.el('btPreferencesStatus'));
management.querySelector('summary').textContent='카드 파일';
preferences.insertBefore(management,app.session.el('btPreferencesStatus'));
for(const hr of dialog.querySelectorAll('hr'))hr.remove();
preferencesButton = document.createElement('button');
preferencesButton.textContent='기본 표시 설정';
quick.append(preferencesButton);
preferencesButton.onclick=async()=>{app.session.el('toolsDialog').close();try{await app.subtitleState.fetchState(true);await app.cardFiles.showCardPath();app.subtitleState.status('');if(!preferences.open)preferences.showModal();}catch(e){app.transport.message(e.message);}};
panelPreferences = document.createElement('button');
panelPreferences.textContent='⚙';
panelPreferences.title='글꼴·기본 배치·외곽선·설정 파일';
panelPreferences.setAttribute('aria-label','기본 표시 환경 설정');
panelPreferences.onclick=()=>preferencesButton.click();
heading.insertBefore(panelPreferences,app.session.el('btClose'));
app.session.el('btPreferencesClose').onclick=()=>{app.subtitleState.flushAutoSave();preferences.close();};
preferences.addEventListener('keydown',e=>e.stopPropagation());
bubbleMenu = document.createElement('dialog');
bubbleMenu.id='bubbleToolsMenu';
bubbleMenu.setAttribute('aria-label','카드 설정');
document.body.append(bubbleMenu);
bubbleButton = document.createElement('button');
bubbleButton.id='bubbleToolsButton';
app.toolbar.setToolbarIcon(bubbleButton,'subtitleSettings','카드 설정','카드 설정 · 표시 언어, 기본 서식과 박스 색');
bubbleButton.setAttribute('aria-haspopup','dialog');
bubbleButton.setAttribute('aria-expanded','false');
toolbarToggle.before(bubbleButton);
quick.open=true;
quick.onmouseenter=null;
quick.onmouseleave=null;
summary.hidden=true;
bubbleMenu.append(quick);
cardFields = app.session.el('cardFieldSettings');
cardFields.hidden=false;
bubbleMenu.prepend(cardFields);
backgroundTools = document.createElement('div');
backgroundTools.className='bt-background-tools';
backgroundItem = app.session.el('btWhiteBackground').closest('label');
backgroundTools.append(backgroundItem);
quick.after(backgroundTools);
opacityFlyout = document.createElement('div');
opacityFlyout.id='btOpacityFlyout';
opacityFlyout.hidden=true;
opacityFlyout.append(app.session.el('btColorLabel'),app.session.el('btBackgroundOpacity').closest('label'));
backgroundTools.append(opacityFlyout);
arrow = document.createElement('span');
arrow.textContent='▾';
arrow.className='bt-submenu-arrow';
backgroundItem.append(arrow);
backgroundTools.onpointerenter=openOpacityFlyout;
backgroundTools.onpointerleave=()=>{clearTimeout(flyoutTimer);closeOpacityFlyout();};
backgroundItem.onfocusin=openOpacityFlyout;
app.session.el('btWhiteBackground').addEventListener('change',()=>{if(app.session.el('btWhiteBackground').checked)openOpacityFlyout();else closeOpacityFlyout();});
bubbleMenu.addEventListener('close',closeOpacityFlyout);
app.toolbar.setSettingsAction(settingsButton,'표시 · 언어 · 읽기 방향');
app.toolbar.setSettingsAction(preferencesButton,'글꼴 · 간격 · 외곽선');
fileButton = document.createElement('button');
app.toolbar.setSettingsAction(fileButton,'카드 파일 · 연결 / 다른 이름으로 저장');
quick.append(fileButton);
fileButton.onclick=async()=>{bubbleMenu.close();await preferencesButton.onclick();management.open=true;await app.cardFiles.showCardPath();management.scrollIntoView({block:'nearest'});};
bubbleMenu.addEventListener('click',e=>{if(e.target.closest('button')&&!e.target.closest('.bt-background-tools'))bubbleMenu.close();},true);
bubbleMenu.addEventListener('click',e=>{if(e.target===bubbleMenu){const r=bubbleMenu.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)bubbleMenu.close();}});
bubbleMenu.addEventListener('keydown',e=>e.stopPropagation());
bubbleMenu.addEventListener('close',()=>bubbleButton.setAttribute('aria-expanded','false'));
bubbleButton.onclick=async(event)=>{try{await app.subtitleState.fetchState(true);if(bubbleMenu.open){bubbleMenu.close();return;}bubbleMenu.showModal();bubbleButton.setAttribute('aria-expanded','true');const r=(event?.currentTarget||bubbleButton).getBoundingClientRect();bubbleMenu.style.left=Math.max(4,Math.min(r.left,innerWidth-bubbleMenu.offsetWidth-4))+'px';bubbleMenu.style.top=Math.max(4,Math.min(r.bottom+4,innerHeight-bubbleMenu.offsetHeight-4))+'px';}catch(e){app.transport.message(e.message);}};
toolbarToggle.oncontextmenu=e=>{e.preventDefault();e.stopPropagation();};
for(const [title,ids] of [['글꼴',['btFont']],['간격',['btLetterSpacing','btWordSpacing','btLineSpacing']],['외곽선',['btOutline']],['영역 배치',['btLayout']]]){
  const section=document.createElement('fieldset'),legend=document.createElement('legend');legend.textContent=title;section.append(legend);if(title==='영역 배치')section.hidden=true;preferences.insertBefore(section,management);for(const id of ids)section.append(app.session.el(id).closest('label'));
 }
contextBalloonIds = [];
toggle = document.createElement('button');
toggle.id='boxTranslationToggle';
app.session.el('boxContext').prepend(toggle);
directionMenu = document.createElement('div');
directionMenu.className='bt-card-directions';
toggle.after(directionMenu);
for(const [direction,label] of [['default','공통 읽기 방향 따르기'],['vertical-rl','우측 시작 · 세로'],['vertical-lr','좌측 시작 · 세로'],['horizontal-tb','왼쪽 → 오른쪽 · 가로']]){
  const button=document.createElement('button');button.dataset.direction=direction;button.dataset.label=label;button.textContent=label;
  button.onclick=()=>{const id=app.boxes.boxTarget;app.session.el('boxContext').hidden=true;if(id)app.subtitleState.mutate({action:'direction',card:id,direction});};directionMenu.append(button);
 }
}
};
});
