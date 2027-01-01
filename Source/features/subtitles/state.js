/** subtitleState — dependencies: arrangement, cardRender, restoreSubtitle, session, subtitleEditor, subtitleLayout, subtitleOptions, subtitleRender, subtitleUI, transport. */
ReaderApp.define("subtitleState", app => {
const failedSaves=new Map();
let state, loadedBook, loading, frame, revision, operations, updates, previousModes, autoSaveTimer, autoSaveInputs, visible;
function flushAutoSave(){clearTimeout(autoSaveTimer);for(const input of autoSaveInputs){input.dispatchEvent(new Event('change'));}autoSaveInputs.clear();}

function status(text){app.session.el('boxTranslationStatus').textContent=text;app.session.el('btPreferencesStatus').textContent=text;}

function sync(){app.subtitleUI.toolbarToggle.hidden=!app.session.book||!state;if(!state)return;app.subtitleUI.toolbarToggle.setAttribute('aria-label',state.mode==='none'?'자막 표시 꺼짐':'자막 표시 켜짐');app.subtitleUI.toolbarToggle.setAttribute('aria-pressed',String(state.mode!=='none'));app.subtitleUI.toolbarToggle.title=(state.mode==='none'?'자막 표시':'자막 숨기기');window.ReaderShortcuts?.refreshHints();app.session.el('btMode').value=state.mode;app.session.el('btMode').closest('label').hidden=!app.session.book;app.session.el('btReset').hidden=!app.session.book||!state.has_custom;
  app.session.el('btLetterSpacing').value=state.style.letter_spacing??0;app.session.el('btWordSpacing').value=state.style.word_spacing_vertical??-0.25;app.session.el('btLineSpacing').value=state.style.line_spacing??1.25;
  app.session.el('btBackgroundColor').value=state.style.background_color||'#ffffff';
  app.session.el('btWhiteBackground').checked=state.style.white_background===true;app.session.el('btBackgroundOpacity').value=Math.round((state.style.opacity??0.75)*100);app.session.el('btBackgroundOpacityValue').textContent=app.session.el('btBackgroundOpacity').value+'%';app.session.el('btBackgroundOpacityLabel').hidden=!app.session.el('btWhiteBackground').checked;if(!app.session.el('btWhiteBackground').checked)app.subtitleUI.closeOpacityFlyout();
  app.session.el('btField').value=state.style.field||'translation';
  app.session.el('btShortAdjustments').checked=state.style.horizontal_short_adjustments!==false;app.session.el('btShortAdjustmentsRow').hidden=state.style.direction!=='horizontal-tb'||!app.subtitleLayout.hasLanguageRules(app.subtitleLayout.displayLanguage(app.session.book,state.style.field));
  app.session.el('btTextAlign').value=state.style.text_align||'center';app.session.el('btDirection').value=state.style.direction;app.session.el('btLayout').value=state.style.layout;app.session.el('btFontSize').value=state.style.font_size;app.session.el('btFont').value=state.style.font;app.session.el('btOutline').value=state.style.outline_width??20;app.session.el('btOutlineValue').textContent=app.session.el('btOutline').value+' px';
  for(const button of document.querySelectorAll('.bt-panel [data-select]')){button.setAttribute('aria-pressed',String(app.session.el(button.dataset.select).value===button.dataset.value));if(button.dataset.select==='btTextAlign')app.subtitleUI.alignmentIcon(button,button.dataset.value,button.getAttribute('aria-label'),state.style.direction);}
  for(const button of app.subtitleUI.dialog.querySelectorAll('[data-select="btField"]')){
   const field=button.dataset.value,label=typeof app.cardRender.cardFieldLabel==='function'?app.cardRender.cardFieldLabel(field,app.session.book||{}):({original:'日',reading:'音',translation:'韓'}[field]);
   button.textContent=label;button.title=({original:'원문',reading:'음역',translation:'번역'}[field]);button.setAttribute('aria-label',button.title);
  }
  app.restoreSubtitle.cardMenu();app.subtitleOptions.updateRulesAccess();app.subtitleOptions.syncRules();app.arrangement.syncCardArrangement();
  for(const button of app.subtitleUI.quick.querySelectorAll('[data-bt-mode]')){button.hidden=!app.session.book;button.textContent=(state.mode===button.dataset.btMode?'✓ ':'　')+button.dataset.label;}

 }

async function fetchState(force=false){
  if(app.session.book?.display_warning){app.transport.message(app.session.book.display_warning);delete app.session.book.display_warning;}
  const bid=app.session.book?.book||null;
  if(!force&&state&&loadedBook===bid)return state;
  if(!force&&loading&&loadedBook===bid)return loading;
  loadedBook=bid;state=null;const version=++revision;
  loading=app.transport.api('box-translation-settings',{book:bid}).then(value=>{if(version===revision&&(app.session.book?.book||null)===bid){state=value;sync();app.subtitleRender.layout();}return value;}).finally(()=>{if(version===revision)loading=null;});
  return loading;
 }

function mutate(request,applied){
  if(app.session.book?.previewBook){
   app.transport.message('자막 임시 보기에서는 자막을 수정할 수 없습니다.');
   return Promise.resolve(null);
  }
  const bid=app.session.book?.book||null;
  operations=operations.then(async()=>{
  await app.session.pending;
  const args={book:bid,...(typeof request==='function'?request():request)};
  // A successful style change cannot resolve an unsaved text edit on another card.
  const key=JSON.stringify(args.action==='edit_text'?[args.book,args.card,args.field,args.language_revision]:[args.book]);
  try{let value=await app.transport.api('box-translation-settings',args);
   if(value.needs_confirmation){
    const baseline=value.state?.mode==='none'?'모두 숨기기':'모두 보기';
    if(!confirm('기존 사용자 정의 표시 설정을 지울까요?\n\n확인하면 ‘'+baseline+'’ 상태를 기준으로 이번 변경을 적용하고 새 사용자 정의로 저장합니다.\n취소하면 기존 설정을 유지합니다.'))return;
    value=await app.transport.api('box-translation-settings',{...args,confirm_reset:true});
   }
   failedSaves.delete(key);applied?.(value);
   if((app.session.book?.book||null)===args.book){++revision;loading=null;state=value;loadedBook=args.book;if(value.edited_card){const saved=value.edited_card,card=app.session.book.cards[saved.page]?.find(c=>c.id===saved.card.id);if(card){Object.assign(card,saved.card);app.cardRender.refreshCard(card);}}sync();app.subtitleRender.layout();}updates.postMessage({book:args.book});if(args.action==='toggle')app.transport.message('사용자 정의 · 자막 표시를 저장했습니다.');status('저장했습니다.');return value;
  }catch(error){failedSaves.set(key,{args,applied,error});sync();status(error.message);app.transport.message(error.message);return null;}
  });return operations;
 }
async function checkFailedSaves(retry,book){
 for(const [key,failed] of failedSaves){
  if(book&&failed.args.book!==book&&failed.args.book!==null)continue;
  if(retry)await mutate(failed.args,failed.applied);
  const remaining=failedSaves.get(key);
  if(remaining)throw remaining.error;
 }
}
return {
checkFailedSaves,
failedDrafts(){return Array.from(failedSaves.values()).filter(({args})=>args.action==='edit_text').map(({args})=>args.layout_text);},
get state(){return state;}, set state(value){state=value;},
get loadedBook(){return loadedBook;}, set loadedBook(value){loadedBook=value;},
get loading(){return loading;}, set loading(value){loading=value;},
get frame(){return frame;}, set frame(value){frame=value;},
get revision(){return revision;}, set revision(value){revision=value;},
get operations(){return operations;}, set operations(value){operations=value;},
get updates(){return updates;}, set updates(value){updates=value;},
get previousModes(){return previousModes;}, set previousModes(value){previousModes=value;},
get autoSaveTimer(){return autoSaveTimer;}, set autoSaveTimer(value){autoSaveTimer=value;},
get autoSaveInputs(){return autoSaveInputs;}, set autoSaveInputs(value){autoSaveInputs=value;},
flushAutoSave,
get visible(){return visible;}, set visible(value){visible=value;},
status,
sync,
fetchState,
mutate,
initializeState(){
state = null;
loadedBook = null;
loading = null;
frame = 0;
revision = 0;
operations = Promise.resolve();
updates = new BroadcastChannel('msc-box-display');
previousModes = new Map();
},
bindAutoSave(){
autoSaveTimer = 0;
autoSaveInputs = new Set();
for(const id of Object.keys(app.subtitleEditor.localControls)){const input=app.session.el(id);if(['number','range','color'].includes(input.type))input.addEventListener('input',()=>{autoSaveInputs.add(input);clearTimeout(autoSaveTimer);autoSaveTimer=setTimeout(flushAutoSave,180);});input.addEventListener('change',()=>autoSaveInputs.delete(input));}
visible = (s,id)=>s.mode==='all'||(s.mode==='custom'&&(Object.hasOwn(s.cards,id)?s.cards[id]:s.custom_base));
}
};
});
