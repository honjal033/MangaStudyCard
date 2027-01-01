/** subtitleEditor — dependencies: boxMenu, boxes, colorMode, hover, inlineEditor, regions, selection, session, subtitleLayout, subtitleOptions, subtitleRender, subtitleState, subtitleUI, toolbar, transport, viewer. */
ReaderApp.define("subtitleEditor", app => {
let dismissClick=false;
let localCard, localBook, localDraft, localLines, selectedLine, editing, editPage, editPointer, editAnchor, editBusy, editChosen, positionPreview, editLayer, placement, balloonEdit, localControls;
function baseStyle(card){
 const {style,directions}=app.subtitleState.state;
 const fitted=card.translation_font_size;
 const configured=Number.isInteger(card.translation_font_min)&&card.translation_font_min>=8&&card.translation_font_min<=96;
 const size=(style.field||'translation')==='translation'&&Number.isFinite(fitted)&&fitted>0
  ?(configured?Math.min(96,Math.max(card.translation_font_min,fitted)):Math.min(style.font_size,Math.max(17,fitted)))
  :style.font_size;
 const font=(style.field||'translation')==='translation'&&card.translation_font||style.font;
 return {...style,font,font_size:size,direction:directions?.[card.id]||style.direction};
}
function effectiveStyle(c){return app.subtitleLayout.forLanguage({...baseStyle(c),...app.subtitleState.state.card_styles?.[c.id],...(app.subtitleOptions.balloonEditor.open&&localBook===app.session.book?.book&&localCard===c.id?localDraft:{}),...positionPreview.get(c.id)},app.session.book,c);}

function localSource(){const card=app.subtitleRender.currentCard(localCard),field=app.subtitleState.state?.style.field||'translation';return {card,field,content:card?.[field]||''};}

function editorStyle(){const {card}=localSource();return card?app.subtitleLayout.forLanguage({...baseStyle(card),...localDraft},app.session.book,card):null;}

function editItems(){return [...app.session.el('canvas').querySelectorAll('.box-translation-text')].map(text=>({id:text.closest('.box').dataset.card,text,box:text.closest('.box'),rect:app.hover.textBounds(text)}));}

function scopedArgs(){
  if(app.session.el('btApplyBook').checked)return {scope:'book'};
  if(app.session.el('btApplyPage').checked){
   const page=app.session.book.page;
   return {scope:'pages',pages:app.viewer.hasSecondPage()?[page,page+1]:[page]};
  }
  return {scope:'cards',cards:[...editChosen]};
 }

function scopeUI(){
  const all=app.session.el('btApplyBook').checked,page=app.session.el('btApplyPage').checked;
  app.session.el('btLocalShortAdjustmentsRow').hidden=app.subtitleOptions.localDirection.value!=='horizontal-tb'||!app.subtitleLayout.hasLanguageRules(editorStyle()?.arrangement_language);
  const pageLabel=app.viewer.hasSecondPage()?'현재 페이지(양쪽)':'현재 페이지';
  for(const id of ['btApplyPage','btRulesPage'])app.session.el(id).nextSibling.textContent=pageLabel;
  app.session.el('btEditSelection').textContent=(all?'책 전체':page?pageLabel:`선택 ${editChosen.size}개`)+' · 글자 클릭: 내용 편집 / 드래그: 이동 / 배경 클릭: 종료';
  app.session.el('btManualPlacement').hidden=all||page||editChosen.size!==1;
  for(const input of app.subtitleOptions.balloonEditor.querySelectorAll('.bt-property-body input,.bt-property-body select'))input.disabled=!editChosen.size&&!all&&!page;
  app.session.el('btLocalReset').hidden=!editChosen.size&&!all&&!page;app.subtitleOptions.updateRulesAccess();
  for(const [select,buttons] of [[app.subtitleOptions.localDirection,app.subtitleOptions.localDirectionButtons],[app.subtitleOptions.localAlignment,app.subtitleOptions.localAlignmentButtons]])for(const button of buttons.children){button.hidden=select.disabled;button.setAttribute('aria-pressed',String(button.dataset.value===select.value));if(select===app.subtitleOptions.localAlignment)app.subtitleUI.alignmentIcon(button,button.dataset.value,button.getAttribute('aria-label'),app.subtitleOptions.localDirection.value);}
 }

function previewLocal(){
  const {card,field,content}=localSource();if(!card)return;
  const style=editorStyle(),box=editItems().find(n=>n.id===localCard)?.box;
  localLines=(box?.querySelector('.box-translation-text')?.textContent??app.subtitleLayout.arrangeText(content,style,field,box?box.clientWidth/Math.max(1,box.clientHeight):1)).split('\n');selectedLine=Math.min(selectedLine,localLines.length-1);
  app.session.el('btArrangementMode').textContent=app.subtitleLayout.validManual(style.manual_layout,content,field)?'수동 배치':'자동 배치';
  const list=app.session.el('btLinePreview');list.replaceChildren();list.style.fontFamily='"'+style.font+'",sans-serif';
  localLines.forEach((line,index)=>{const b=document.createElement('button');b.type='button';b.textContent=line||' ';b.setAttribute('aria-pressed',String(index===selectedLine));b.onclick=()=>{selectedLine=index;previewLocal();};list.append(b);});
  app.session.el('btWordUp').hidden=selectedLine===0;app.session.el('btWordDown').hidden=selectedLine===localLines.length-1&&app.subtitleLayout.wordUnits(localLines[selectedLine]||'').length<2;
  app.session.el('btAutoLayout').hidden=!app.subtitleLayout.validManual(style.manual_layout,content,field);
 }

function syncLocal(id=localCard){
  localCard=id;localDraft={...app.subtitleState.state?.card_styles?.[id]};const v=editorStyle();
  if(v)for(const [name,[key,scale]] of Object.entries(localControls)){const input=app.session.el(name);if(scale==='bool')input.checked=key==='horizontal_short_adjustments'?v[key]!==false:v[key];else input.value=typeof scale==='number'?Math.round(v[key]/scale*100)/100:v[key]??(key==='background_color'?'#ffffff':'');}
  previewLocal();scopeUI();paintEdit();app.subtitleOptions.syncRules();
 }

async function saveStyle(patch,reset=false){
  if(!editing||localBook!==app.session.book?.book)return;
  const args=scopedArgs(),bid=localBook;app.session.el('btLocalStatus').textContent='저장 중…';
  const result=await app.subtitleState.mutate({action:'edit_styles',...args,...(reset?{reset:true}:{patch})});
  if(editing&&localBook===bid){syncLocal();app.session.el('btLocalStatus').textContent=result?'저장됨':'저장하지 못했습니다.';app.subtitleRender.layout();}return result;
 }

async function saveManual(manual){
  if(editChosen.size!==1||app.session.el('btApplyPage').checked||app.session.el('btApplyBook').checked)return;
  await app.subtitleState.operations;const style={...app.subtitleState.state.card_styles?.[localCard]};if(manual)style.manual_layout=manual;else delete style.manual_layout;
  const result=await app.subtitleState.mutate({action:'card_style',card:localCard,style});if(editing){syncLocal();app.subtitleRender.layout();app.session.el('btLocalStatus').textContent=result?'저장됨':'저장하지 못했습니다.';}
 }

function shiftLocal(direction){const moved=app.subtitleLayout.moveLineUnit(localLines,selectedLine,direction,editorStyle()?.arrangement_language);if(!moved)return;const {field,content}=localSource();let count=0;selectedLine=moved.index;saveManual({field,source:content,text:moved.lines.join('\n')});}

function paintEdit(){
  editLayer.replaceChildren();if(!editing&&app.session.selectionKind!=='balloon')return;const chosen=editing?editChosen:app.session.selectedCards;const clip=app.session.el('canvas').getBoundingClientRect();
  if(editing){const preview=editPointer?.kind==='marquee'&&editPointer.moved;app.selection.paintLinkedCardSelection(editChosen,'balloon',localCard,!!preview);if(preview)app.hover.clearHover();}
  function ring(r,marquee=false){const l=Math.max(clip.left,r.left),t=Math.max(clip.top,r.top),right=Math.min(clip.right,r.right),bottom=Math.min(clip.bottom,r.bottom);if(right<=l||bottom<=t)return;const n=document.createElement('div');n.className=marquee?'bt-edit-marquee':'bt-edit-ring';n.style.cssText=`left:${l}px;top:${t}px;width:${right-l}px;height:${bottom-t}px`;editLayer.append(n);}
  for(const item of editItems())if(chosen.has(item.id))ring(item.rect);
  if(editPointer?.kind==='marquee'&&editPointer.moved)ring(editPointer.rect,true);
 }

function panelPosition(){const c=app.session.el('canvas').getBoundingClientRect();app.subtitleOptions.balloonEditor.style.left=Math.max(4,Math.min(innerWidth-app.subtitleOptions.balloonEditor.offsetWidth-4,c.right+8))+'px';app.subtitleOptions.balloonEditor.style.top=Math.max(4,Math.min(innerHeight-app.subtitleOptions.balloonEditor.offsetHeight-4,c.top+8))+'px';}

async function startEdit(ids){
  await app.subtitleState.operations;await app.subtitleState.fetchState();if(!app.session.book||!app.subtitleState.state)return;
  app.regions.stopRegion();app.boxes.stopBoxAdjust();app.session.el('boxContext').hidden=true;app.session.el('cardContext').hidden=true;if(app.subtitleUI.dialog.open)app.subtitleUI.dialog.close();
  const available=new Set(editItems().map(n=>n.id));editChosen.clear();for(const id of ids)if(available.has(id))editChosen.add(id);if(!editChosen.size){app.transport.message('표시된 자막을 선택해 주세요.');return;}
  app.session.selectedCards.clear();app.session.active=null;app.selection.paintSelection();editing=true;localBook=app.session.book.book;editPage=app.session.book.page;editAnchor=[...editChosen][0];
  app.session.el('canvas').classList.add('bt-editing');app.session.el('btApplyPage').checked=false;app.session.el('btApplyBook').checked=false;app.session.el('btLocalStatus').textContent='';syncLocal(editAnchor);
  if(!app.subtitleOptions.balloonEditor.open)app.subtitleOptions.balloonEditor.show();panelPosition();paintEdit();
 }

function endEdit(){if(!editing)return;app.subtitleState.flushAutoSave();app.inlineEditor.finishInline();if(app.subtitleOptions.rulesPanel.open&&app.subtitleOptions.rulesTarget==='local')app.subtitleOptions.rulesPanel.close();cancelPointer();editing=false;editChosen.clear();app.session.el('canvas').classList.remove('bt-editing');editLayer.replaceChildren();if(app.subtitleOptions.balloonEditor.open)app.subtitleOptions.balloonEditor.close();localCard=null;app.selection.paintSelection();app.subtitleRender.layout();}

function cancelPointer(){if(!editPointer)return;const pointer=editPointer;editPointer=null;if(app.session.el('canvas').hasPointerCapture(pointer.id))app.session.el('canvas').releasePointerCapture(pointer.id);positionPreview.clear();app.subtitleRender.layout();paintEdit();}

function choose(id,e){
  if(e.shiftKey&&editAnchor){const ids=app.selection.visibleCardEntries().map(n=>n.card.id).filter(cid=>editItems().some(n=>n.id===cid)),a=ids.indexOf(editAnchor),b=ids.indexOf(id);if(!e.ctrlKey&&!e.metaKey)editChosen.clear();for(const cid of ids.slice(Math.min(a<0?b:a,b),Math.max(a,b)+1))editChosen.add(cid);}
  else if(e.ctrlKey||e.metaKey){if(editChosen.has(id))editChosen.delete(id);else editChosen.add(id);editAnchor=id;}
  else if(!editChosen.has(id)){editChosen.clear();editChosen.add(id);editAnchor=id;}
  syncLocal(editChosen.has(id)?id:[...editChosen][0]||null);
 }
return {
get localCard(){return localCard;}, set localCard(value){localCard=value;},
get localBook(){return localBook;}, set localBook(value){localBook=value;},
get localDraft(){return localDraft;}, set localDraft(value){localDraft=value;},
get localLines(){return localLines;}, set localLines(value){localLines=value;},
get selectedLine(){return selectedLine;}, set selectedLine(value){selectedLine=value;},
get editing(){return editing;}, set editing(value){editing=value;},
get editPage(){return editPage;}, set editPage(value){editPage=value;},
get editPointer(){return editPointer;}, set editPointer(value){editPointer=value;},
get editAnchor(){return editAnchor;}, set editAnchor(value){editAnchor=value;},
get editBusy(){return editBusy;}, set editBusy(value){editBusy=value;},
get editChosen(){return editChosen;}, set editChosen(value){editChosen=value;},
get positionPreview(){return positionPreview;}, set positionPreview(value){positionPreview=value;},
get editLayer(){return editLayer;}, set editLayer(value){editLayer=value;},
get placement(){return placement;}, set placement(value){placement=value;},
get balloonEdit(){return balloonEdit;}, set balloonEdit(value){balloonEdit=value;},
effectiveStyle,
localSource,
editorStyle,
editItems,
scopedArgs,
scopeUI,
previewLocal,
get localControls(){return localControls;}, set localControls(value){localControls=value;},
syncLocal,
saveStyle,
saveManual,
shiftLocal,
paintEdit,
panelPosition,
startEdit,
endEdit,
cancelPointer,
choose,
mount(){
localCard = null;
localBook = null;
localDraft = {};
localLines = [];
selectedLine = 0;
editing = false;
editPage = null;
editPointer = null;
editAnchor = null;
editBusy = false;
editChosen = new Set();
positionPreview = new Map();
editLayer = document.createElement('div');
editLayer.id='btEditLayer';
editLayer.setAttribute('aria-hidden','true');
document.body.append(editLayer);
placement = app.session.el('btPlacement');
balloonEdit = document.createElement('button');
balloonEdit.id='btBalloonEdit';
app.subtitleUI.toggle.after(balloonEdit);
app.toolbar.setToolbarIcon(balloonEdit,'edit','자막 편집','자막 편집 · 클릭: 글자·줄바꿈 편집 · 드래그: 위치 이동 · 글꼴과 배열 조절');
app.toolbar.setToolbarIcon(app.session.el('boxMove'),'moveBox','박스 이동 및 크기 조정','박스 안쪽을 드래그해 이동하고 모서리를 드래그해 크기 조정');
for(const id of ['btApplyPage','btApplyBook'])app.session.el(id).onchange=()=>{if(app.session.el(id).checked)app.session.el(id==='btApplyPage'?'btApplyBook':'btApplyPage').checked=false;scopeUI();app.subtitleOptions.syncRules();};
localControls = {btLocalShortAdjustments:['horizontal_short_adjustments','bool'],btLocalDirection:['direction'],btLocalTextAlign:['text_align'],btLocalFont:['font'],btLocalSize:['font_size',1],btLocalLine:['line_spacing',1],btLocalOutline:['outline_width',1],btLocalOutlineMatch:['outline_match_background','bool'],btLocalWhite:['white_background','bool'],btLocalColor:['background_color'],btLocalOpacity:['opacity',.01],btLocalWidth:['width_scale',.01],btLocalHeight:['height_scale',.01]};
for(const [id,[key,scale]] of Object.entries(localControls))app.session.el(id).onchange=()=>{
  const input=app.session.el(id);if(!input.checkValidity()||(input.type==='number'&&!input.value)){input.reportValidity();return;}
  const patch={[key]:scale==='bool'?input.checked:typeof scale==='number'?Number(input.value)*scale:input.value};if(key==='background_color')patch.white_background=true;saveStyle(patch);
 };
app.session.el('btLocalWhiteColor').onclick=()=>{app.session.el('btLocalColor').value='#ffffff';saveStyle({background_color:'#ffffff',white_background:true});};
for(const button of placement.querySelectorAll('[data-dimension]'))button.onclick=()=>{const input=app.session.el(button.dataset.dimension);if(input.disabled)return;input.value=Math.max(25,Math.min(400,Number(input.value)+Number(button.dataset.step)));input.dispatchEvent(new Event('change'));};
app.session.el('btWordUp').onclick=()=>shiftLocal(-1);
app.session.el('btWordDown').onclick=()=>shiftLocal(1);
app.session.el('btAutoLayout').onclick=()=>saveManual(null);
app.session.el('btLocalReset').onclick=()=>saveStyle(null,true);
balloonEdit.onclick=()=>startEdit(app.subtitleUI.contextBalloonIds.length?[...app.subtitleUI.contextBalloonIds]:[app.boxes.boxTarget]);
app.session.el('btBalloonClose').onclick=endEdit;
app.subtitleOptions.balloonEditor.addEventListener('close',()=>{if(!app.subtitleOptions.balloonEditor.open)endEdit();});
app.subtitleOptions.balloonEditor.addEventListener('keydown',e=>e.stopPropagation());
app.subtitleOptions.balloonEditor.addEventListener('cancel',e=>{e.preventDefault();endEdit();});
window.addEventListener('dblclick',async e=>{
  if(editing||app.colorMode.colorPicking||e.button!==0||!e.target.closest?.('#canvas'))return;
  const hit=app.hover.hitTarget(e.target,e.clientX,e.clientY);
  if(hit?.scope!=='balloon'||!hit.text)return;
  e.preventDefault();e.stopImmediatePropagation();
  const caret=app.inlineEditor.caretAt(hit.text,e.clientX,e.clientY);
  await startEdit([hit.card]);
  await app.inlineEditor.startInline(hit.card,caret);
},true);
window.addEventListener('pointerdown',e=>{
  if(app.colorMode.colorPicking||!editing||e.button!==0||!e.target.closest?.('#canvas'))return;
  e.preventDefault();e.stopImmediatePropagation();
  const hit=app.hover.hitTarget(e.target,e.clientX,e.clientY),base=new Set(editChosen);const canvas=app.session.el('canvas');
  if(editBusy&&hit?.scope!=='background')return;
  const caret=hit?.text?app.inlineEditor.caretAt(hit.text,e.clientX,e.clientY):0;
  if(hit?.scope==='balloon'){choose(hit.card,e);if(!editChosen.has(hit.card))return;}
  const items=editItems();editPointer={id:e.pointerId,card:hit?.card,caret,textClick:hit?.scope==='balloon'&&!e.ctrlKey&&!e.metaKey&&!e.shiftKey,kind:hit?.scope==='balloon'?'move':'marquee',background:hit?.scope==='background',sx:e.clientX,sy:e.clientY,scrollX:canvas.scrollLeft,scrollY:canvas.scrollTop,base,add:e.ctrlKey||e.metaKey||e.shiftKey,moved:false,items:items.filter(n=>editChosen.has(n.id)).map(n=>({id:n.id,width:n.box.parentElement.clientWidth,height:n.box.parentElement.clientHeight,x:(app.subtitleState.state.card_styles?.[n.id]?.offset_x||0)+(app.subtitleLayout.autoPositions.get(n.id)?.x||0)/n.box.parentElement.clientWidth,y:(app.subtitleState.state.card_styles?.[n.id]?.offset_y||0)+(app.subtitleLayout.autoPositions.get(n.id)?.y||0)/n.box.parentElement.clientHeight}))};
  canvas.setPointerCapture(e.pointerId);paintEdit();
 },true);
window.addEventListener('pointermove',e=>{
  const p=editPointer;if(!p||p.id!==e.pointerId)return;e.preventDefault();e.stopImmediatePropagation();
  const canvas=app.session.el('canvas'),dx=e.clientX-p.sx+canvas.scrollLeft-p.scrollX,dy=e.clientY-p.sy+canvas.scrollTop-p.scrollY;
  if(!p.moved&&Math.hypot(dx,dy)<4)return;p.moved=true;
  if(p.kind==='move'){for(const item of p.items)positionPreview.set(item.id,{offset_x:Math.max(-10,Math.min(10,item.x+dx/item.width)),offset_y:Math.max(-10,Math.min(10,item.y+dy/item.height))});app.subtitleRender.layout();}
  else{p.rect={left:Math.min(p.sx,e.clientX),right:Math.max(p.sx,e.clientX),top:Math.min(p.sy,e.clientY),bottom:Math.max(p.sy,e.clientY)};editChosen.clear();if(p.add)for(const id of p.base)editChosen.add(id);for(const item of editItems()){const r=item.rect;if(r.left<p.rect.right&&r.right>p.rect.left&&r.top<p.rect.bottom&&r.bottom>p.rect.top)editChosen.add(item.id);}scopeUI();paintEdit();}
 },{capture:true,passive:false});
window.addEventListener('pointerup',async e=>{
  const p=editPointer;if(!p||p.id!==e.pointerId)return;e.preventDefault();e.stopImmediatePropagation();editPointer=null;const canvas=app.session.el('canvas');if(canvas.hasPointerCapture(e.pointerId))canvas.releasePointerCapture(e.pointerId);
  if(p.background&&!p.moved){
   // Keep the selection until pending property edits capture their save scope.
   dismissClick=true;endEdit();setTimeout(()=>{dismissClick=false;},0);return;
  }
  if(p.kind==='move'&&p.moved){editBusy=true;app.session.el('btLocalStatus').textContent='위치 저장 중…';const positions=[...positionPreview].map(([card,value])=>({card,...value}));const result=await app.subtitleState.mutate({action:'edit_positions',positions});positionPreview.clear();editBusy=false;if(editing){syncLocal();app.session.el('btLocalStatus').textContent=result?'위치 저장됨':'위치를 저장하지 못했습니다.';}app.subtitleRender.layout();}
  else if(editChosen.size){editAnchor=[...editChosen][0];syncLocal(editChosen.has(localCard)?localCard:editAnchor);}else syncLocal(null);paintEdit();if(p.kind==='move'&&!p.moved&&p.textClick&&editChosen.size===1)await app.inlineEditor.startInline(p.card,p.caret);
 },true);
window.addEventListener('pointercancel',cancelPointer);
window.addEventListener('blur',cancelPointer);
for(const type of ['click','dblclick'])window.addEventListener(type,e=>{if((editing||dismissClick)&&e.target.closest?.('#canvas')){e.preventDefault();e.stopImmediatePropagation();}},true);
window.addEventListener('contextmenu',e=>{if(editing&&(e.target.closest?.('#canvas')||e.target.closest?.('#btBalloonEditor')||e.target===app.inlineEditor.inlineSession?.input)){e.preventDefault();e.stopImmediatePropagation();const ids=[...editChosen],target=app.selection.visibleCardEntries().find(n=>ids.includes(n.card.id));endEdit();if(target){app.session.selectionKind='balloon';for(const id of ids)app.session.selectedCards.add(id);app.session.active=target.card.id;app.selection.paintSelection();app.boxMenu.openBoxContext(e,target.card.id,'balloon',ids);}}},true);
window.addEventListener('keydown',async e=>{if(app.colorMode.colorPicking||e.target.closest?.('#btRulesDialog')||e.target===app.inlineEditor.inlineSession?.input)return;if(editing&&!e.target.closest?.('input,textarea,select,[contenteditable=true]')&&['Delete','Backspace'].includes(e.key)){e.preventDefault();e.stopImmediatePropagation();if(editBusy)return;const ids=[...editChosen],bid=app.session.book.book;editBusy=true;app.subtitleState.flushAutoSave();await app.subtitleState.operations;if(app.session.book?.book===bid){for(const id of ids)app.session.selectedCards.add(id);editChosen.clear();localCard=null;app.selection.deleteSelectedCards();scopeUI();paintEdit();}editBusy=false;return;}if(editing&&!e.target.closest?.('input,textarea,select,[contenteditable=true]')&&window.ReaderShortcuts?.handleEditHistory(e))return;if(editing&&e.key==='Escape'){e.preventDefault();e.stopImmediatePropagation();endEdit();}},true);
window.addEventListener('wheel',e=>{if(!editing||!e.target.closest?.('#canvas'))return;e.preventDefault();e.stopImmediatePropagation();if(e.ctrlKey)app.viewer.scale(e.deltaY<0?1.1:1/1.1);else app.session.el('canvas').scrollBy(e.shiftKey?e.deltaY:e.deltaX,e.shiftKey?0:e.deltaY);paintEdit();},{capture:true,passive:false});
document.addEventListener('scroll',paintEdit,true);
window.addEventListener('resize',()=>{if(editing)panelPosition();paintEdit();});
app.subtitleOptions.balloonEditor.querySelector('h3').onpointerdown=e=>{
  if(e.button!==0||e.target.closest('button'))return;e.preventDefault();const heading=e.currentTarget,r=app.subtitleOptions.balloonEditor.getBoundingClientRect(),sx=e.clientX,sy=e.clientY;heading.setPointerCapture(e.pointerId);
  heading.onpointermove=ev=>{app.subtitleOptions.balloonEditor.style.left=Math.max(0,Math.min(innerWidth-r.width,r.left+ev.clientX-sx))+'px';app.subtitleOptions.balloonEditor.style.top=Math.max(0,Math.min(innerHeight-40,r.top+ev.clientY-sy))+'px';};
  const done=()=>{heading.onpointermove=null;heading.onpointerup=null;heading.onpointercancel=null;};heading.onpointerup=done;heading.onpointercancel=done;
 };
}
};
});
