/** subtitleContext — dependencies: boxColor, boxes, cardEditor, inlineEditor, selection, session, subtitleRender, subtitleState, subtitleUI, toolbar, transport. */
ReaderApp.define("subtitleContext", app => {
let resetMenu, resetBook, closeReset, globalControls, mergeButton;
function menu(id,kind,ids,point){
  const scope=kind||(id?'box':'background');app.subtitleUI.contextBalloonIds=scope==='balloon'?[...new Set(ids?.length?ids:[id])].filter(cid=>app.subtitleRender.currentCard(cid)):[];
  mergeButton.hidden=scope!=='balloon'||!app.cardEditor.canMergeCards(app.subtitleUI.contextBalloonIds);
  app.boxColor.boxColorBook=app.session.book?.book;app.boxColor.boxColorIds=scope==='box'?[...new Set(ids?.length?ids:[id])].filter(cid=>app.subtitleRender.currentCard(cid)?.bbox):[];
  app.boxColor.boxEyedropper.hidden=!app.boxColor.boxColorIds.length||!app.subtitleState.state||app.subtitleState.loadedBook!==app.boxColor.boxColorBook;
  app.session.el('boxContext').classList.remove('bt-balloon-only');app.session.el('boxContext').dataset.scope=scope;
  app.subtitleUI.directionMenu.hidden=!id||!app.subtitleState.state||app.subtitleState.loadedBook!==app.session.book?.book;
  if(!app.subtitleUI.directionMenu.hidden){const current=app.subtitleState.state.directions?.[id]||'default';for(const b of app.subtitleUI.directionMenu.children)b.textContent=(b.dataset.direction===current?'✓ ':'　')+b.dataset.label;}
  app.subtitleUI.toggle.hidden=!id||!app.subtitleState.state||app.subtitleState.loadedBook!==app.session.book?.book||(scope==='box'&&app.subtitleState.visible(app.subtitleState.state,id));
  app.inlineEditor.inlineCaret=0;
  if(point&&scope==='balloon'){
   const text=document.querySelector('.box[data-card="'+CSS.escape(id||'')+'"] .box-translation-text');
   const caret=document.caretRangeFromPoint?.(point.x,point.y);
   if(text&&caret&&text.contains(caret.startContainer)){const prefix=document.createRange();prefix.selectNodeContents(text);prefix.setEnd(caret.startContainer,caret.startOffset);app.inlineEditor.inlineCaret=prefix.toString().length;}
  }
  if(!app.subtitleUI.toggle.hidden){const off=app.subtitleUI.contextBalloonIds.length?app.subtitleUI.contextBalloonIds.some(cid=>app.subtitleState.visible(app.subtitleState.state,cid)):app.subtitleState.visible(app.subtitleState.state,id);app.subtitleUI.toggle.dataset.visible=String(!off);app.toolbar.setToolbarIcon(app.subtitleUI.toggle,off?'hideBalloon':'showBalloon',off?'자막 숨기기':'자막 표시',(app.subtitleUI.contextBalloonIds.length>1?'선택한 자막 '+app.subtitleUI.contextBalloonIds.length+'개':'자막')+(off?' 숨기기 · 카드 내용은 유지':' 표시'));}
 }

function positionPanel(){const canvas=app.session.el('canvas').getBoundingClientRect();app.subtitleUI.dialog.style.left=Math.max(4,Math.min(innerWidth-app.subtitleUI.dialog.offsetWidth-8,canvas.right-app.subtitleUI.dialog.offsetWidth-12))+'px';app.subtitleUI.dialog.style.top=Math.max(8,Math.min(innerHeight-app.subtitleUI.dialog.offsetHeight-8,canvas.top+12))+'px';}
return {
menu,
positionPanel,
get resetMenu(){return resetMenu;}, set resetMenu(value){resetMenu=value;},
get resetBook(){return resetBook;}, set resetBook(value){resetBook=value;},
get closeReset(){return closeReset;}, set closeReset(value){closeReset=value;},
get globalControls(){return globalControls;}, set globalControls(value){globalControls=value;},
mount(){
app.subtitleUI.toggle.onclick=async()=>{const ids=app.subtitleUI.contextBalloonIds.length?[...app.subtitleUI.contextBalloonIds]:[app.boxes.boxTarget],show=app.subtitleUI.toggle.dataset.visible==='true';app.session.el('boxContext').hidden=true;if(!ids[0])return;const result=await app.subtitleState.mutate({action:'visibility',cards:ids,visible:show});if(result&&!show){for(const id of ids)app.session.selectedCards.delete(id);if(!app.session.selectedCards.has(app.session.active))app.session.active=null;app.selection.paintSelection();}};
mergeButton=document.createElement('button');
mergeButton.id='mergeSubtitles';mergeButton.type='button';mergeButton.hidden=true;mergeButton.setAttribute('role','menuitem');
app.toolbar.setToolbarIcon(mergeButton,'merge','자막 합치기','선택한 자막과 연결된 카드를 하나로 합치기');
app.session.el('boxContext').append(mergeButton);
mergeButton.onclick=async()=>{
 const book=app.session.book,ids=[...app.subtitleUI.contextBalloonIds];
 app.session.el('boxContext').hidden=true;
 try{await window.BoxTranslations?.flush();if(app.session.book===book)await app.cardEditor.mergeCards(ids,'balloon');}
 catch(error){app.transport.message(error.message);}
};
app.subtitleUI.settingsButton.onclick=async()=>{app.session.el('toolsDialog').close();try{await app.subtitleState.fetchState(true);app.subtitleState.status('');if(!app.subtitleUI.dialog.open)app.subtitleUI.dialog.show();positionPanel();}catch(e){app.transport.message(e.message);}};
window.addEventListener('resize',()=>{if(app.subtitleUI.dialog.open)positionPanel();});
app.session.el('btMode').onchange=()=>app.subtitleState.mutate({action:'mode',mode:app.session.el('btMode').value});
resetMenu = document.createElement('dialog');
resetMenu.id='btCustomResetMenu';
resetMenu.className='action-menu';
resetMenu.setAttribute('aria-label','사용자 정의 초기화');
resetMenu.style.cssText='position:fixed;inset:auto;margin:0;width:150px;min-width:150px;';
document.body.append(resetMenu);
resetMenu.append(app.session.el('btReset'));
app.session.el('btReset').textContent='초기화';
resetBook = null;
closeReset = ()=>{if(resetMenu.open)resetMenu.close();};
for(const target of document.querySelectorAll('[data-bt-mode="custom"],[data-select="btMode"][data-value="custom"]'))target.addEventListener('contextmenu',async event=>{
  event.preventDefault();event.stopPropagation();
  await app.subtitleState.operations;await app.subtitleState.fetchState(true);if(!app.session.book||!app.subtitleState.state?.has_custom)return;
  resetBook=app.session.book.book;resetMenu.showModal();
  resetMenu.style.left=Math.max(4,Math.min(event.clientX,innerWidth-resetMenu.offsetWidth-4))+'px';
  resetMenu.style.top=Math.max(4,Math.min(event.clientY,innerHeight-resetMenu.offsetHeight-4))+'px';
 });
resetMenu.addEventListener('click',event=>{if(event.target===resetMenu)closeReset();});
resetMenu.addEventListener('keydown',event=>event.stopPropagation());
app.session.el('btReset').onclick=()=>{closeReset();if(app.session.book?.book!==resetBook)return;if(confirm('현재 작품의 사용자 정의 표시 설정을 초기화하고 모든 자막을 표시할까요?'))app.subtitleState.mutate({action:'reset'});};
globalControls = {btShortAdjustments:['horizontal_short_adjustments','bool'],btField:['field'],btDirection:['direction'],btTextAlign:['text_align'],btLayout:['layout'],btFontSize:['font_size',1],btFont:['font'],btOutline:['outline_width',1],btLetterSpacing:['letter_spacing',1],btWordSpacing:['word_spacing_vertical',1],btLineSpacing:['line_spacing',1],btWhiteBackground:['white_background','bool'],btBackgroundColor:['background_color'],btBackgroundOpacity:['opacity',.01]};
for(const [id,[key,factor]] of Object.entries(globalControls))app.session.el(id).onchange=()=>{const input=app.session.el(id);if(!input.checkValidity()||(input.type==='number'&&!input.value)){input.reportValidity();return;}const style={[key]:factor==='bool'?input.checked:typeof factor==='number'?Number(input.value)*factor:input.value};if(key==='background_color')style.white_background=true;app.subtitleState.mutate({action:'style',style});};
app.session.el('btWhiteColor').onclick=()=>{app.session.el('btBackgroundColor').value='#ffffff';app.session.el('btBackgroundColor').dispatchEvent(new Event('change'));};
for(const id of Object.keys(globalControls)){const input=app.session.el(id);if(['number','range','color'].includes(input.type))input.addEventListener('input',()=>{app.subtitleState.autoSaveInputs.add(input);clearTimeout(app.subtitleState.autoSaveTimer);app.subtitleState.autoSaveTimer=setTimeout(app.subtitleState.flushAutoSave,180);});input.addEventListener('change',()=>app.subtitleState.autoSaveInputs.delete(input));}
app.session.el('btBackgroundOpacity').oninput=()=>{app.session.el('btBackgroundOpacityValue').textContent=app.session.el('btBackgroundOpacity').value+'%';if(app.subtitleState.state){app.subtitleState.state.style={...app.subtitleState.state.style,opacity:Number(app.session.el('btBackgroundOpacity').value)/100};app.subtitleRender.layout();}};
app.session.el('btOutline').oninput=()=>{app.session.el('btOutlineValue').textContent=app.session.el('btOutline').value+' px';if(app.subtitleState.state){app.subtitleState.state.style={...app.subtitleState.state.style,outline_width:Number(app.session.el('btOutline').value)};app.subtitleRender.layout();}};
app.session.el('btClose').onclick=()=>{app.subtitleState.flushAutoSave();app.subtitleUI.dialog.close();};
app.subtitleUI.dialog.addEventListener('keydown',e=>{e.stopPropagation();if(e.key==='Escape'){e.preventDefault();app.subtitleUI.dialog.close();}});
}
};
});
