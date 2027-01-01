/** subtitleOptions — dependencies: session, subtitleEditor, subtitleExamples, subtitleLayout, subtitleState, subtitleUI, toolbar. */
ReaderApp.define("subtitleOptions", app => {
let balloonEditor, localDirection, localDirectionButtons, localAlignment, localAlignmentButtons, ruleDefinitions, rulesPanel, rulesTarget, rulesBook;
function updateRulesAccess(){
  for(const [target,prefix] of [['global','bt'],['local','btLocal']]){
   const language=app.subtitleLayout.displayLanguage(app.session.book,app.subtitleState.state?.style.field,target==='local'?app.subtitleEditor.localSource().card:{});
   const available=app.subtitleLayout.hasLanguageRules(language)&&(target==='global'?app.subtitleState.state?.style.direction==='horizontal-tb':app.subtitleEditor.editing&&app.subtitleEditor.editorStyle()?.direction==='horizontal-tb'&&(app.subtitleEditor.editChosen.size||app.session.el('btApplyPage').checked||app.session.el('btApplyBook').checked));
   app.session.el(prefix+'RulesSettings').hidden=!available;
   for(const suffix of ['TextAlign','Direction','ShortAdjustments'])app.session.el(prefix+suffix).closest('label').title=available?'우클릭: 한국어 가로 배열 설정':'';
  }
 }

function syncRules(){
  if(!rulesPanel.open||!app.subtitleState.state)return;
  if(rulesBook!==(app.session.book?.book||null)||(rulesTarget==='local'&&!app.subtitleEditor.editing)){rulesPanel.close();return;}
  const local=rulesTarget==='local',style=local?app.subtitleEditor.editorStyle():app.subtitleState.state.style;if(!style)return;if(style.direction!=='horizontal-tb'||!app.subtitleLayout.hasLanguageRules(style.arrangement_language||app.subtitleLayout.displayLanguage(app.session.book,style.field))){rulesPanel.close();return;}
  const scope=local?app.subtitleEditor.scopedArgs():null;
  const cards=local?Object.entries(app.session.book.cards).flatMap(([page,cards])=>scope.scope==='book'||scope.scope==='pages'&&scope.pages.includes(Number(page))?cards:scope.scope==='cards'?cards.filter(c=>scope.cards.includes(c.id)):[]):[];
  const styles=cards.length?cards.map(c=>({...app.subtitleState.state.style,direction:app.subtitleState.state.directions?.[c.id]||app.subtitleState.state.style.direction,...app.subtitleState.state.card_styles?.[c.id]})):[style];
  const horizontal=styles.some(v=>v.direction==='horizontal-tb'),vertical=styles.some(v=>v.direction!=='horizontal-tb');
  for(const section of rulesPanel.querySelectorAll('[data-rule-group]'))section.hidden=section.dataset.ruleGroup==='horizontal'?!horizontal:section.dataset.ruleGroup==='vertical'?!vertical:false;
  for(const [category,key] of ruleDefinitions){const input=app.session.el('btRule_'+key),values=styles.map(v=>v[key]!==false);input.checked=style[key]!==false;input.indeterminate=values.some(v=>v!==values[0]);input.closest('label').hidden=category==='horizontal-low'&&!styles.some(v=>v.horizontal_short_adjustments!==false);}
  app.session.el('btRulesScopes').hidden=!local;app.session.el('btRulesPage').checked=app.session.el('btApplyPage').checked;app.session.el('btRulesBook').checked=app.session.el('btApplyBook').checked;
  app.session.el('btRulesScope').textContent=local?(scope.scope==='book'?'책 전체':scope.scope==='pages'?app.session.el('btRulesPage').labels[0].textContent:`선택한 자막 ${app.subtitleEditor.editChosen.size}개`)+' · 서식에만 적용':'공통 기본값 · 개별 자막 설정이 있으면 개별값 우선';
  app.session.el('btRulesList').hidden=local&&!cards.length;updateRulesAccess();
 }

function positionRules(){
  const owner=rulesTarget==='local'?balloonEditor:app.subtitleUI.dialog,r=owner.getBoundingClientRect(),w=rulesPanel.offsetWidth,h=rulesPanel.offsetHeight;
  const x=r.right+w+8<innerWidth?r.right+8:r.left-w-8>=4?r.left-w-8:innerWidth-w-8;
  rulesPanel.style.left=Math.max(4,x)+'px';rulesPanel.style.top=Math.max(4,Math.min(innerHeight-h-8,r.top||30))+'px';
 }

async function openRules(target){
  app.subtitleState.flushAutoSave();await app.subtitleState.operations;await app.subtitleState.fetchState();if(target==='local'&&!app.subtitleEditor.editing)return;
  const style=target==='local'?app.subtitleEditor.editorStyle():app.subtitleState.state?.style;if(style?.direction!=='horizontal-tb'||!app.subtitleLayout.hasLanguageRules(style.arrangement_language||app.subtitleLayout.displayLanguage(app.session.book,style.field)))return;
  rulesTarget=target;rulesBook=app.session.book?.book||null;if(!rulesPanel.open)rulesPanel.show();syncRules();positionRules();app.session.el('btRulesStatus').textContent='변경 즉시 반영 · 자동 저장';
 }
return {
get balloonEditor(){return balloonEditor;}, set balloonEditor(value){balloonEditor=value;},
get localDirection(){return localDirection;}, set localDirection(value){localDirection=value;},
get localDirectionButtons(){return localDirectionButtons;}, set localDirectionButtons(value){localDirectionButtons=value;},
get localAlignment(){return localAlignment;}, set localAlignment(value){localAlignment=value;},
get localAlignmentButtons(){return localAlignmentButtons;}, set localAlignmentButtons(value){localAlignmentButtons=value;},
get ruleDefinitions(){return ruleDefinitions;}, set ruleDefinitions(value){ruleDefinitions=value;},
get rulesPanel(){return rulesPanel;}, set rulesPanel(value){rulesPanel=value;},
get rulesTarget(){return rulesTarget;}, set rulesTarget(value){rulesTarget=value;},
get rulesBook(){return rulesBook;}, set rulesBook(value){rulesBook=value;},
updateRulesAccess,
syncRules,
positionRules,
openRules,
mount(){
balloonEditor = document.createElement('dialog');
balloonEditor.id='btBalloonEditor';
balloonEditor.className='bt-panel bt-balloon-properties';
balloonEditor.innerHTML=`<h3 title="드래그해서 편집창 이동">자막 편집<button type="button" id="btBalloonClose" title="편집 종료" aria-label="편집 종료">×</button></h3>
 <div class="bt-property-body">
 <label>읽기 방향<select id="btLocalDirection"><option value="horizontal-tb">왼쪽 → 오른쪽 · 가로</option><option value="vertical-rl">우측 시작 · 세로</option><option value="vertical-lr">좌측 시작 · 세로</option></select></label>
 <label>정렬<select id="btLocalTextAlign"><option value="left">왼쪽 정렬</option><option value="center">가운데 정렬</option><option value="right">오른쪽 정렬</option></select></label>
 <label id="btLocalShortAdjustmentsRow">한국어 가로 배열 규칙<input id="btLocalShortAdjustments" type="checkbox" title="가로 전용 · 짧은 줄 합치기와 [2 2] 반복 조정 · 상위 규칙과 충돌하거나 자막이 겹치면 생략"></label>
 <label>글꼴<select id="btLocalFont"></select></label>
 <label>글자 크기<input id="btLocalSize" type="number" min="8" max="96" step="1"></label>
 <label>줄 간격<input id="btLocalLine" type="number" min="1" max="3" step="0.05"></label>
 <label>외곽선 두께<input id="btLocalOutline" type="number" min="0" max="60" step="0.5"></label>
 <label>윤곽선을 박스 색과 맞추기<input id="btLocalOutlineMatch" type="checkbox" title="박스 색을 바꾸면 글자 윤곽선도 같은 색으로 변경"></label>
 <label>카드 박스 색<input id="btLocalWhite" type="checkbox" title="카드 박스 색 표시"></label>
 <label>색상<span class="bt-color-controls"><input id="btLocalColor" type="color" value="#ffffff" title="카드 박스 색 선택"><button type="button" id="btLocalWhiteColor" class="bt-white-swatch" title="흰색으로 설정" aria-label="흰색으로 설정"></button></span></label>
 <label>불투명도<input id="btLocalOpacity" type="range" min="0" max="100" title="카드 박스 색 불투명도"></label>
 <fieldset id="btPlacement"><legend>배치</legend>
 <label>폭<span class="bt-dimension"><button type="button" data-dimension="btLocalWidth" data-step="-10">−</button><input id="btLocalWidth" type="number" min="25" max="400" step="1" aria-label="자막 영역 폭 백분율"><span>%</span><button type="button" data-dimension="btLocalWidth" data-step="10">＋</button></span></label>
 <label>높이<span class="bt-dimension"><button type="button" data-dimension="btLocalHeight" data-step="-10">−</button><input id="btLocalHeight" type="number" min="25" max="400" step="1" aria-label="자막 영역 높이 백분율"><span>%</span><button type="button" data-dimension="btLocalHeight" data-step="10">＋</button></span></label>
 <details id="btManualPlacement"><summary>줄 배치</summary><p id="btArrangementMode"></p><div id="btLinePreview" aria-label="줄 배치 미리보기"></div><div class="bt-line-actions"><button type="button" id="btWordUp">첫 단어를 윗줄로</button><button type="button" id="btWordDown">끝 단어를 아랫줄로</button><button type="button" id="btAutoLayout">자동 배열로</button></div></details></fieldset></div>
 <footer class="bt-edit-footer"><div class="bt-edit-scopes"><label><input id="btApplyPage" type="checkbox">현재 페이지</label><label><input id="btApplyBook" type="checkbox">책 전체</label><button type="button" id="btLocalReset" title="적용 범위의 기본 서식과 카드 중심 위치로 초기화">초기화</button></div><p id="btEditSelection"></p><p id="btLocalStatus" role="status"></p></footer>`;
document.body.append(balloonEditor);
app.session.el('btLocalFont').innerHTML=app.session.el('btFont').innerHTML;
localDirection = app.session.el('btLocalDirection');
localDirectionButtons = document.createElement('span');
localDirectionButtons.className='bt-segments';
localDirectionButtons.setAttribute('role','group');
localDirectionButtons.setAttribute('aria-label','읽기 시작 방향');
for(const option of localDirection.options){const button=document.createElement('button');button.type='button';button.dataset.select='btLocalDirection';button.dataset.value=option.value;app.subtitleUI.directionIcon(button,option.value,option.textContent);button.onclick=()=>{if(localDirection.disabled)return;localDirection.value=option.value;localDirection.dispatchEvent(new Event('change'));};localDirectionButtons.append(button);}
localDirection.hidden=true;
localDirection.after(localDirectionButtons);
localAlignment = app.session.el('btLocalTextAlign');
localAlignmentButtons = document.createElement('span');
localAlignmentButtons.className='bt-segments';
localAlignmentButtons.setAttribute('role','group');
localAlignmentButtons.setAttribute('aria-label','정렬');
for(const option of localAlignment.options){const button=document.createElement('button');button.type='button';button.dataset.select='btLocalTextAlign';button.dataset.value=option.value;app.subtitleUI.alignmentIcon(button,option.value,option.textContent);button.onclick=()=>{if(localAlignment.disabled)return;localAlignment.value=option.value;localAlignment.dispatchEvent(new Event('change'));};localAlignmentButtons.append(button);}
localAlignment.hidden=true;
localAlignment.after(localAlignmentButtons);
ruleDefinitions = [
  ['common','layout_avoid_overlap','겹치는 자막 바깥으로 배치','추가 배열 보정으로 생기는 겹침은 그 보정을 생략합니다. 보정 전부터 겹치는 자막은 가까운 빈 곳으로 옮기며 이미지 밖도 허용합니다.'],
  ['common','layout_box_ratio','박스 비율 참고','박스가 길면 자막도 길게 배열합니다. 끄면 정사각형 비율을 기준으로 배열합니다. 글자 크기는 줄이지 않습니다.'],
  ['horizontal','horizontal_diamond','가로 마름모 배열','위아래보다 가운데 줄이 넓도록 배분합니다. 가로 읽기에만 적용합니다.'],
  ['horizontal','horizontal_short_adjustments','한국어 가로 배열 규칙 사용','짧은 줄 합치기와 반복 배열 조정입니다. 공통 규칙과 기본 배열을 우선하며, 적용 후 다른 자막과 겹치면 그 보정만 생략합니다.'],
  ['horizontal-low','horizontal_merge_short','짧은 줄 합치기 · 최하위','[2] / [2] → [2 2], [3] / [3] → [3 3]. 공백과 문장부호는 글자 수에서 제외합니다. 일반적인 4/4 금지 규칙은 없습니다.'],
  ['horizontal-low','horizontal_lift_pairs','[2 2] 반복 배열 조정 · 최하위','[2 2] / [2 2]가 이어지면 아래 첫 단어를 위로 올립니다. 남은 짧은 줄은 필요할 때 다음 줄과 잇습니다.'],
 ];
rulesPanel = document.createElement('dialog');
rulesPanel.id='btRulesDialog';
rulesPanel.className='bt-panel bt-rules-panel';
rulesPanel.innerHTML='<h3>ko · 한국어 배열 설정<button type="button" id="btRulesClose" aria-label="정렬 세부 설정 닫기">×</button></h3><p id="btRulesScope"></p><div class="bt-rule-scroll"><div class="bt-rule-priority"><p><strong>한국어 공통 규칙 · 최우선 / 고정</strong></p><p>수동 줄바꿈 우선 · 단어와 읽는 순서 보존 · 한 글자 앞뒤 붙이기와 외톨이 줄 방지. 한국어의 모든 읽기 방향에 공통으로 적용합니다.</p><p>기본 배열은 읽기 방향에 맞춥니다. 아래 추가 보정은 한국어 가로 읽기에만 적용합니다.</p></div><div id="btRulesList"></div></div><footer><div id="btRulesScopes" class="bt-edit-scopes"><label><input type="checkbox" id="btRulesPage">현재 페이지</label><label><input type="checkbox" id="btRulesBook">책 전체</label></div><p id="btRulesStatus" role="status">변경 즉시 반영 · 자동 저장</p></footer>';
document.body.append(rulesPanel);rulesPanel.querySelector('.bt-rule-priority').append(app.subtitleExamples.create('common','한국어 단어 묶기 예시'));
rulesTarget = 'global';
rulesBook = null;
for(const [group,title] of [['common','기본 배치'],['horizontal','가로 배열']]){
  const section=document.createElement('fieldset');section.dataset.ruleGroup=group;
  const legend=document.createElement('legend');legend.textContent=title;section.append(legend);
  for(const [category,key,label,description] of ruleDefinitions.filter(row=>row[0].startsWith(group))){
   const row=document.createElement('label');row.className='bt-rule-row';row.dataset.ruleKey=key;row.dataset.ruleCategory=category;
   const check=document.createElement('input');check.type='checkbox';check.id='btRule_'+key;check.dataset.rule=key;
   const body=document.createElement('span'),name=document.createElement('strong'),help=document.createElement('small');name.textContent=label;help.textContent=description;body.append(name,help,app.subtitleExamples.create(key,label));row.append(check,body);section.append(row);
   check.onchange=async()=>{const patch={[key]:check.checked};app.session.el('btRulesStatus').textContent='저장 중…';const result=rulesTarget==='local'?await app.subtitleEditor.saveStyle(patch):await app.subtitleState.mutate({action:'style',style:patch});syncRules();app.session.el('btRulesStatus').textContent=result?'저장됨':'저장하지 못했습니다.';};
  }
  app.session.el('btRulesList').append(section);
 }
app.session.el('btRulesClose').onclick=()=>rulesPanel.close();
for(const [rule,original] of [['btRulesPage','btApplyPage'],['btRulesBook','btApplyBook']])app.session.el(rule).onchange=()=>{app.session.el(original).checked=app.session.el(rule).checked;app.session.el(original).dispatchEvent(new Event('change'));syncRules();};
rulesPanel.addEventListener('keydown',e=>{e.stopPropagation();if(e.key==='Escape'){e.preventDefault();rulesPanel.close();}});
rulesPanel.addEventListener('contextmenu',e=>{e.preventDefault();e.stopPropagation();});
window.addEventListener('resize',()=>{if(rulesPanel.open)positionRules();});
for(const [target,prefix] of [['global','bt'],['local','btLocal']]){
  for(const suffix of ['TextAlign','Direction','ShortAdjustments']){const row=app.session.el(prefix+suffix).closest('label');row.dataset.btRulesTarget=target;row.title='우클릭: 정렬 세부 설정';}
  const button=document.createElement('button');button.type='button';button.id=prefix+'RulesSettings';button.className='bt-rules-settings';app.toolbar.setSettingsAction(button,'배열 설정');button.title='한국어 가로 배열 · 기본 배치와 추가 보정 세부 설정';button.onclick=()=>openRules(target);
  if(target==='local')balloonEditor.querySelector('.bt-property-body').append(button);else app.subtitleUI.dialog.querySelector('p').before(button);
 }
window.addEventListener('contextmenu',e=>{const target=e.target.closest?.('[data-bt-rules-target]');if(!target)return;e.preventDefault();e.stopImmediatePropagation();openRules(target.dataset.btRulesTarget);},true);
}
};
});
