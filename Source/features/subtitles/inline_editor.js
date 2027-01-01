/** inlineEditor — dependencies: hover, session, subtitleEditor, subtitleRender, subtitleState. */
ReaderApp.define("inlineEditor", app => {
let inlineSession, inlineCaret, inlineTimer, inlineSaving=Promise.resolve();
// A visual newline can replace a source space or split a word. Keep that distinction
// while typing so Enter changes only the subtitle layout, never the card's wording.
function sourceParts(source,display){
  const parts=[];let at=0;
  for(let i=0;i<display.length;i++){
    const start=at;
    while(at<source.length&&/\s/u.test(source[at]))at++;
    if(!/\s/u.test(display[i]))at++;
    parts.push(source.slice(start,at));
  }
  if(parts.length)parts[parts.length-1]+=source.slice(at);
  return parts;
}
function readInput(session){
  const old=session.value,value=session.input.value;if(old===value)return;
  let start=0,end=0;
  while(start<old.length&&start<value.length&&old[start]===value[start])start++;
  while(end<old.length-start&&end<value.length-start&&old[old.length-1-end]===value[value.length-1-end])end++;
  const inserted=value.slice(start,value.length-end).split('').map(c=>c==='\n'?' ':c);
  session.parts.splice(start,old.length-start-end,...inserted);session.value=value;
}
function changed(session){
  placeInline();clearTimeout(inlineTimer);
  if(!session.composing)inlineTimer=setTimeout(()=>saveInline(session),180);
}
function placeInline(){
  const session=inlineSession;if(!session)return;
  const box=document.querySelector('.box[data-card="'+CSS.escape(session.card)+'"]');
  if(!box){finishInline();return;}
  session.box=box;box.classList.add('bt-inline-editing');
  const text=box.querySelector('.box-translation-text'),input=session.input,br=box.getBoundingClientRect();
  if(text){
    const r=app.hover.textBounds(text),computed=getComputedStyle(text);
    session.anchor={x:r.left+r.width/2-br.left,y:r.top+r.height/2-br.top};
    for(const key of ['fontFamily','fontSize','fontWeight','lineHeight','letterSpacing','wordSpacing','textAlign','writingMode'])input.style[key]=computed[key];
  }
  // Keep an empty textarea available until the user leaves the edit mode.
  const computed=getComputedStyle(input),anchor=session.anchor||{x:br.width/2,y:br.height/2};
  const lines=input.value.split('\n'),vertical=computed.writingMode!=='horizontal-tb',font=parseFloat(computed.fontSize)||24;
  const ctx=document.createElement('canvas').getContext('2d');ctx.font=computed.font;
  const longest=Math.max(font,...lines.map(line=>vertical?Array.from(line).length*font:ctx.measureText(line).width));
  const across=Math.max(1,lines.length)*(parseFloat(computed.lineHeight)||font*1.25);
  const w=Math.max(40,(vertical?across:longest)+12),h=Math.max(38,(vertical?longest:across)+12);
  Object.assign(input.style,{left:(br.left+anchor.x-w/2)+'px',top:(br.top+anchor.y-h/2)+'px',width:w+'px',height:h+'px'});
}
function saveInline(session=inlineSession){
  clearTimeout(inlineTimer);
  if(!session||session.composing)return inlineSaving;
  readInput(session);
  // Keep the exact original for conflict checks, even on legacy multiline cards.
  const value=session.value,source=session.parts.join('').replace(/\r\n?|\n/g,' ');
  if(value===session.queued)return inlineSaving;
  session.queued=value;
  inlineSaving=app.subtitleState.mutate(()=>({action:'edit_text',book:session.book,page:session.page,card:session.card,field:session.field,expected_source:session.source,text:source,layout_text:value,language_revision:session.languageRevision}),()=>{
    session.source=source;session.saved=value;
  }).then(result=>{
    if(!result){if(session.queued===value)session.queued=session.saved;return null;}
    if(app.subtitleEditor.editing&&app.subtitleEditor.localBook===session.book&&app.subtitleEditor.localCard===session.card)app.subtitleEditor.syncLocal();
    return result;
  });
  return inlineSaving;
}
function finishInline(){
  const session=inlineSession;if(!session)return inlineSaving;
  session.composing=false;const saving=saveInline(session);inlineSession=null;
  session.input.remove();session.box.classList.remove('bt-inline-editing');app.subtitleRender.layout();return saving;
}

function caretAt(text,x,y){
  const previous=text.style.pointerEvents;
  try{
    text.style.pointerEvents='auto';
    const caret=document.caretRangeFromPoint?.(x,y);
    if(!caret||!text.contains(caret.startContainer))return 0;
    const prefix=document.createRange();
    prefix.selectNodeContents(text);prefix.setEnd(caret.startContainer,caret.startOffset);
    return prefix.toString().length;
  }finally{text.style.pointerEvents=previous;}
}
async function startInline(id,caret=0){
  await finishInline();await app.subtitleState.operations;
  if(!app.subtitleEditor.editing||!app.subtitleEditor.editChosen.has(id)||app.subtitleEditor.localBook!==app.session.book?.book)return;
  const card=app.subtitleRender.currentCard(id),text=document.querySelector('.box[data-card="'+CSS.escape(id||'')+'"] .box-translation-text');if(!card||!text)return;
  const input=document.createElement('textarea');input.id='btInlineText';input.setAttribute('aria-label','자막 글자·줄바꿈 편집');input.spellcheck=false;input.wrap='off';input.value=text.textContent;
  const field=app.subtitleState.state.style.field||'translation',source=card[field]||'';
  const page=Object.keys(app.session.book.cards).find(page=>app.session.book.cards[page].some(c=>c.id===id));
  const session=inlineSession={book:app.session.book.book,page:Number(page),card:id,field,source,languageRevision:app.session.book.language_revision??0,parts:sourceParts(source,input.value),value:input.value,saved:input.value,queued:input.value,input,box:text.closest('.box'),composing:false};
  document.body.append(input);placeInline();input.focus({preventScroll:true});input.setSelectionRange(Math.min(caret,input.value.length),Math.min(caret,input.value.length));
  function lineBreak(){
    let a=input.selectionStart,b=input.selectionEnd;
    if(a===b&&input.value[b]===' ')b++;else if(a===b&&input.value[a-1]===' ')a--;
    const separator=/\S/u.test(input.value.slice(a,b))?'':session.parts.slice(a,b).join('');
    session.parts.splice(a,b-a,separator);input.setRangeText('\n',a,b,'end');session.value=input.value;changed(session);
  }
  input.onkeydown=e=>{
    e.stopPropagation();if(e.isComposing||session.composing||e.keyCode===229)return;
    if(e.key==='Escape'){e.preventDefault();finishInline();return;}
    if(e.key==='Enter'){e.preventDefault();lineBreak();return;}
    // Joining a visual line restores its original separator. Other deletion is native text editing.
    if(!['Backspace','Delete'].includes(e.key)||e.ctrlKey||e.metaKey||e.altKey)return;
    const caret=input.selectionStart;if(caret!==input.selectionEnd)return;
    const at=e.key==='Backspace'?caret-1:caret;
    if(input.value[at]!=='\n')return;
    e.preventDefault();const separator=session.parts[at];
    session.parts.splice(at,1,...separator.split(''));input.setRangeText(separator,at,at+1,'end');session.value=input.value;changed(session);
  };
  input.addEventListener('beforeinput',e=>{if(!e.isComposing&&['insertLineBreak','insertParagraph'].includes(e.inputType)){e.preventDefault();lineBreak();}});
  input.addEventListener('input',e=>{readInput(session);if(e.isComposing)session.composing=true;changed(session);});
  input.addEventListener('compositionstart',()=>{session.composing=true;clearTimeout(inlineTimer);});
  input.addEventListener('compositionend',()=>{session.composing=false;readInput(session);changed(session);});
}
return {
get inlineSession(){return inlineSession;}, set inlineSession(value){inlineSession=value;},
get inlineCaret(){return inlineCaret;}, set inlineCaret(value){inlineCaret=value;},
get inlineTimer(){return inlineTimer;}, set inlineTimer(value){inlineTimer=value;},
placeInline,
saveInline,
finishInline,
caretAt,
startInline,
mount(){
inlineSession = null;
inlineCaret = 0;
inlineTimer = 0;
window.addEventListener('pointerdown',e=>{if(inlineSession&&e.target!==inlineSession.input)finishInline();},true);
window.addEventListener('contextmenu',e=>{if(inlineSession){e.preventDefault();e.stopImmediatePropagation();finishInline();}},true);
window.addEventListener('keydown',e=>{if(inlineSession&&e.target===inlineSession.input)e.stopPropagation();},false);
window.addEventListener('resize',placeInline);
document.addEventListener('scroll',placeInline,true);
}
};
});
