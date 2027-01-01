/** toolbar — dependencies: session. */
ReaderApp.define("toolbar", app => {
let toolbarArtwork;
function setSettingsAction(button,label){
 const icon=document.createElementNS('http://www.w3.org/2000/svg','svg');icon.setAttribute('viewBox','0 0 24 24');icon.setAttribute('fill','none');icon.setAttribute('stroke','currentColor');icon.setAttribute('stroke-width','1.7');icon.setAttribute('stroke-linecap','round');icon.setAttribute('stroke-linejoin','round');icon.setAttribute('aria-hidden','true');icon.classList.add('settings-action-icon');icon.innerHTML=toolbarArtwork.settings;
 const text=document.createElement('span');text.textContent=label;button.replaceChildren(icon,text);button.classList.add('settings-action');button.setAttribute('aria-label',label);if(!button.title)button.title=label+' 창 열기';
}

function setToolbarIcon(button,icon,label,tip){
 button.classList.add('toolbar-icon');
 button.innerHTML='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">'+toolbarArtwork[icon]+'</svg>';
 button.setAttribute('aria-label',label);
 if(tip)button.title=tip;
}

function syncFullscreenIcon(){
 const active=Boolean(document.fullscreenElement);
 setToolbarIcon(app.session.el('full'),active?'exitFull':'full',active?'전체 화면 종료':'전체 화면',active?'전체 화면 종료 · Esc / F11':'전체 화면 전환 · Esc / F11');
 app.session.el('full').setAttribute('aria-pressed',String(active));
}
return {
get toolbarArtwork(){return toolbarArtwork;}, set toolbarArtwork(value){toolbarArtwork=value;},
setSettingsAction,
setToolbarIcon,
syncFullscreenIcon,
mount(){
toolbarArtwork = {
 aiRead:'<path d="M3 8V5a2 2 0 0 1 2-2h3m8 0h3a2 2 0 0 1 2 2v3m0 8v3a2 2 0 0 1-2 2h-3m-8 0H5a2 2 0 0 1-2-2v-3M6.5 16l3-8 3 8M8 13h3m5-5v8"/>',
 aiTools:'<rect x="5" y="5" width="14" height="14" rx="3"/><path d="M9 2v3M15 2v3M9 19v3M15 19v3M2 9h3M2 15h3M19 9h3M19 15h3M8 15l2-6 2 6M9 13h2M15 9v6"/>',

 pageView:'<path d="M12 5C9 3 5 3 2 4v15c3-1 7-1 10 1 3-2 7-2 10-1V4c-3-1-7-1-10 1Zm0 0v15M5 7h4M5 11h4M15 7h4M15 11h4"/>',
 refresh:'<path d="M20 7a9 9 0 1 0 1 9M20 3v5h-5"/>',
 textCursor:'<path d="M4 5h10M9 5v14M6 19h6M16 3h4m-2 0v18m-2 0h4"/>',
 eyedropper:'<path d="m13 8-9 9-.9 3.9L7 20l9-9"/><path d="m12 6 6 6"/><path fill="currentColor" d="m14 7 4-4a2.8 2.8 0 0 1 4 4l-4 4z"/>',
 moveBox:'<path d="M12 3v18M3 12h18M8.5 6.5 12 3l3.5 3.5M8.5 17.5 12 21l3.5-3.5M6.5 8.5 3 12l3.5 3.5M17.5 8.5 21 12l-3.5 3.5"/>',
 showBalloon:'<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/>',
 hideBalloon:'<path d="M11.5 8.1C5.4 7.5 2 14 2 14s3.5 6 9.5 6 9.5-6 9.5-6l-1.2-1.8"/><circle cx="10.8" cy="14" r="2.7"/><g class="visibility-off-badge" stroke-width="1.6"><circle cx="17.8" cy="6.2" r="5.2"/><path d="m14.12 9.88 7.36-7.36"/></g>',
 merge:'<rect x="2" y="2" width="7" height="6" rx="1"/><rect x="15" y="2" width="7" height="6" rx="1"/><path d="M5.5 8v2L12 14l6.5-4V8M12 14v3m-3-3 3 3 3-3"/><rect x="6" y="17" width="12" height="5" rx="1"/>',
 edit:'<path d="m15 4 5 5M4 20l5-1L21 7a2 2 0 0 0-4-4L5 15z"/>',
 redo:'<path stroke-width="2.3" d="m15 3 6 6-6 6M21 9H11a7 7 0 0 0-7 7v3"/>',
 undo:'<path stroke-width="2.3" d="m9 3-6 6 6 6M3 9h10a7 7 0 0 1 7 7v3"/>',
 library:'<rect x="3" y="4" width="5" height="16" rx="1"/><path d="M3 8h5M3 16h5M11 4v16M15 5l4-1 3 15-4 1z"/>',
 settings:'<path d="m9.5 3-.7 2.2-2 .9-2.1-.6-2.5 4.3 1.6 1.6v2.3l-1.6 1.6 2.5 4.3 2.1-.6 2 .9.7 2.1h5l.7-2.1 2-.9 2.1.6 2.5-4.3-1.6-1.6v-2.3l1.6-1.6-2.5-4.3-2.1.6-2-.9L14.5 3z"/><circle cx="12" cy="12.5" r="3"/>',
 subtitles:'<path d="M5 4h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H9l-5 3v-3a2 2 0 0 1-2-2V7a3 3 0 0 1 3-3Z"/><path d="M6 9h12M6 13h8"/>',
 subtitleSettings:'<path d="M4 4h16v13H9l-5 4Z"/><path d="M7 8h10M7 13h10M10 6v4M14 11v4"/>',
 prevPage:'<path d="m15 5-7 7 7 7"/>',
 nextPage:'<path d="m9 5 7 7-7 7"/>',
 prevVolume:'<path d="M9 3h10a2 2 0 0 1 2 2v15H10a3 3 0 0 1-3-3v-2M9 3a2 2 0 0 0-2 2v3M10 3v5M10 17h11M6 9l-4 3 4 3M2 12h10"/>',
 nextVolume:'<path d="M15 3H5a2 2 0 0 0-2 2v15h11a3 3 0 0 0 3-3v-2M15 3a2 2 0 0 1 2 2v3M6 3v14M3 17h11M18 9l4 3-4 3M12 12h10"/>',
 full:'<path d="M8 3H3v5M16 3h5v5M21 16v5h-5M8 21H3v-5"/>',
 exitFull:'<path d="M3 8h5V3M16 3v5h5M21 16h-5v5M8 21v-5H3"/>',
 restoreHeader:'<rect x="3" y="4" width="18" height="16" rx="1"/><path d="M3 9h18M8 6.5h.01M12 6.5h.01M16 6.5h.01"/>'
};
setSettingsAction(app.session.el('libraryText'),'텍스트 내보내기');
for(const [id,icon,label,tip] of [
 ['undoEdit','undo','편집 되돌리기','최근 편집 되돌리기 · 우클릭: 기억할 횟수 설정'],
 ['redoEdit','redo','편집 다시 실행','되돌린 편집 다시 실행'],
 ['library','library','만화 목록','만화 목록 열기 · 작품 찾아보기'],
 ['refreshLibrary','refresh','목록 새로고침','현재 폴더의 내용 다시 읽기'],
 ['aiToolsButton','aiTools','AI 도구','원문 추출·번역 작업창 열기 · 생성 항목과 번역 방식 선택'],
 ['toolsButton','settings','설정','앱 설정 · 도구와 단축키 안내'],
 ['prevVolume','prevVolume','이전 권','이전 권 열기'],
 ['prev','prevPage','이전 페이지','이전 페이지 · ← / PageUp'],
 ['next','nextPage','다음 페이지','다음 페이지 · → / PageDown'],
 ['nextVolume','nextVolume','다음 권','다음 권 열기'],
 ['volumeTransitionPrev','prevVolume','이전 권','이전 권으로 이동'],
 ['volumeTransitionNext','nextVolume','다음 권','다음 권으로 이동'],
 ['pageViewButton','pageView','페이지 보기 설정','한 페이지·두 페이지 보기, 읽기 방향과 짝 조정을 미리보며 설정'],
 ['full','full','전체 화면','전체 화면 전환 · Esc / F11'],
 ['restoreHeader','restoreHeader','상단 도구줄 표시','숨긴 상단 도구줄 다시 표시']
])setToolbarIcon(app.session.el(id),icon,label,tip);
document.addEventListener('fullscreenchange',syncFullscreenIcon);
},
bindHints(){
app.session.el('shortcutHelp').onclick=()=>{app.session.el('toolsDialog').close();app.session.el('shortcutDialog').showModal();};
app.session.el('closeShortcuts').onclick=()=>app.session.el('shortcutDialog').close();
for(const [ids,title] of [
 [['full'],'전체 화면 전환 · Esc / F11'],
 [['prev'],'이전 페이지 · ← / PageUp'],
 [['next'],'다음 페이지 · → / PageDown'],
 [['fit','contextFit'],'화면 맞춤 · 1 / 9'],
 [['minus'],'축소 · − / Ctrl+휠 아래'],
 [['plus'],'확대 · + / = / Ctrl+휠 위'],
 [['contextDelete'],'선택 카드 삭제 · Delete'],
 [['closeEditor'],'저장하고 닫기 · Enter (주석 제외)']
])for(const id of ids)app.session.el(id).title=title;
app.session.el('contextFit').onclick=()=>{app.session.el('boxContext').hidden=true;app.session.el('fit').click();};
}
};
});
