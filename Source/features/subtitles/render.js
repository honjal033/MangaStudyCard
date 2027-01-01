/** subtitleRender — dependencies: arrangement, hover, inlineEditor, selection, session, subtitleEditor, subtitleLayout, subtitleOptions, subtitleState, subtitleUI, transport. */
ReaderApp.define("subtitleRender", app => {
function currentCard(id){for(const page of [app.session.book?.page,app.session.book?.page+1]){const c=app.session.book?.cards[page]?.find(c=>c.id===id);if(c)return c;}return null;}

function positionSubtitles(){
  const canvas=app.session.el('canvas'),texts=[...canvas.querySelectorAll('.box-translation-text')];
  // Use scrollable content coordinates so zoomed subtitles stay with their pages during panning.
  const viewport=canvas.getBoundingClientRect();
  const left=viewport.left+canvas.clientLeft-canvas.scrollLeft,top=viewport.top+canvas.clientTop-canvas.scrollTop;
  const bounds={left:left+3,top:top+3,right:left+canvas.scrollWidth-3,bottom:top+canvas.scrollHeight-3};
  const items=texts.map(text=>{const box=text.closest('.box'),card=currentCard(box.dataset.card),style=app.subtitleEditor.effectiveStyle(card),image=box.parentElement.parentElement.querySelector('img'),page=image.getBoundingClientRect(),r=app.hover.textBounds(text),pad=Math.max(2,(style.outline_width??20)*parseFloat(text.style.fontSize)/style.font_size/2);return {id:card.id,text,box,enabled:style.layout_avoid_overlap!==false&&!(app.subtitleEditor.editPointer?.kind==='move'&&app.subtitleEditor.editPointer.moved&&app.subtitleEditor.editChosen.has(card.id)),center:{x:page.left+page.width/2,y:page.top+page.height/2},rect:{left:r.left-pad,right:r.right+pad,top:r.top-pad,bottom:r.bottom+pad,width:r.width+2*pad,height:r.height+2*pad}};});
  // A single oversized manual line cannot be brought into view by translation alone.
  for(const item of items){
   const rect=item.rect;
   const scale=Math.min(1,(bounds.right-bounds.left)/rect.width,(bounds.bottom-bounds.top)/rect.height);
   if(scale<=0||scale>=1)continue;
   for(const node of [item.text,item.box.querySelector('.box-translation-outline')]){
    if(node)node.style.transform='scale('+scale+')';
   }
   const ink=app.hover.textBounds(item.text),pad=Number(item.text.dataset.outlineInset)*scale;
   item.rect={left:ink.left-pad,top:ink.top-pad,right:ink.right+pad,bottom:ink.bottom+pad,width:ink.width+2*pad,height:ink.height+2*pad};
  }
  const positions=app.subtitleLayout.resolveSubtitleCollisions(items,6,bounds);app.subtitleLayout.autoPositions.clear();
  for(const item of items){const delta=positions.get(item.id);app.subtitleLayout.autoPositions.set(item.id,delta);for(const text of [item.text,item.box.querySelector('.box-translation-outline')])if(text){text.style.left=(parseFloat(text.style.left)+delta.x)+'px';text.style.top=(parseFloat(text.style.top)+delta.y)+'px';}}
  // Subtitle overflow is paint only: never add page padding or move/resize the images.

 }

function subtitleBounds(text){const r=app.hover.textBounds(text),pad=Number(text.dataset.outlineInset)||2;return {left:r.left-pad,right:r.right+pad,top:r.top-pad,bottom:r.bottom+pad};}

function subtitleOverlap(a,b,gap=6){return a.left<b.right+gap-.01&&a.right>b.left-gap+.01&&a.top<b.bottom+gap-.01&&a.bottom>b.top-gap+.01;}

function placeSubtitleText(text,box,style){
  text.style.left='0px';text.style.top='0px';
  const ink=app.hover.textBounds(text),rect=text.getBoundingClientRect(),bw=box.clientWidth,bh=box.clientHeight,layer=box.parentElement;
  if(ink.width>0&&ink.height>0){const anchor=style.text_align==='left'?0:style.text_align==='right'?bw-ink.width:(bw-ink.width)/2;
   text.style.left=(anchor-(ink.left-rect.left)+(style.offset_x||0)*layer.clientWidth)+'px';
   text.style.top=(bh/2-(ink.top-rect.top)-ink.height/2+(style.offset_y||0)*layer.clientHeight)+'px';}
 }

function applyHorizontalCorrections(){
  // First paint every subtitle using its base arrangement. Check each proposed rule-4
  // change against both pages before accepting it, rather than moving the changed text.
  const texts=[...app.session.el('canvas').querySelectorAll('.box-translation-text')];
  for(const text of texts){
   const box=text.closest('.box'),card=currentCard(box.dataset.card),style=app.subtitleEditor.effectiveStyle(card),field=app.subtitleState.state.style.field||'translation';
   if(text.dataset.description||!app.subtitleLayout.hasLanguageRules(style.arrangement_language)||style.direction!=='horizontal-tb'||style.horizontal_short_adjustments===false||app.subtitleLayout.validManual(style.manual_layout,card[field]||'',field))continue;
   const ctx=document.createElement('canvas').getContext('2d');ctx.font='500 '+style.font_size+'px "'+style.font+'",sans-serif';
   const measure=line=>ctx.measureText(line).width+Math.max(0,Array.from(line).length-1)*style.font_size*(style.letter_spacing??0);
   const ratio=style.layout_box_ratio===false?1:box.clientWidth/Math.max(1,box.clientHeight)*(style.width_scale??1)/(style.height_scale??1);
   const acceptRows=rows=>{
    const previous=text.textContent;text.textContent=rows.join('\n');placeSubtitleText(text,box,style);
    const candidate=subtitleBounds(text),blocked=texts.some(other=>other!==text&&subtitleOverlap(candidate,subtitleBounds(other)));
    text.textContent=previous;placeSubtitleText(text,box,style);if(blocked)text.dataset.ruleFourSkipped='overlap';return !blocked;
   };
   text.textContent=app.subtitleLayout.finishHorizontal(text.textContent,{measure,lineHeight:style.font_size*(style.line_spacing??1.25),ratio,acceptRows},style);placeSubtitleText(text,box,style);
   const outline=box.querySelector('.box-translation-outline');if(outline){outline.textContent=text.textContent;outline.style.left=text.style.left;outline.style.top=text.style.top;}
  }
 }

function draw(){
  app.subtitleState.frame=0;if(!app.session.book||!app.subtitleState.state||app.subtitleState.loadedBook!==app.session.book.book)return;
  for(const box of document.querySelectorAll('#boxes>.box,#secondBoxes>.box')){
   box.querySelector('.box-translation-text')?.remove();box.querySelector('.box-translation-outline')?.remove();box.querySelector('.box-translation-background')?.remove();
   const c=currentCard(box.dataset.card),field=app.subtitleState.state.style.field||'translation',content=c?.[field];if(!content?.trim()||!app.subtitleState.visible(app.subtitleState.state,c.id))continue;
   const layer=box.parentElement,pw=layer.clientWidth,ph=layer.clientHeight;if(!pw||!ph)continue;
   const x=box.offsetLeft,y=box.offsetTop,bw=box.clientWidth,bh=box.clientHeight;if(bw<1||bh<1)continue;
   const style=app.subtitleEditor.effectiveStyle(c),vertical=style.direction!=='horizontal-tb';
   if(style.white_background){const background=document.createElement('span');background.className='box-translation-background';background.style.backgroundColor=style.background_color||'#ffffff';background.style.opacity=String(style.opacity);box.append(background);}
   const text=document.createElement('span');text.className='box-translation-text';text.textContent=content;
   text.style.writingMode=style.direction;text.style.overflowWrap=vertical?'anywhere':'normal';text.style.wordBreak='keep-all';text.style.hyphens='none';text.style.wordSpacing=vertical?(style.word_spacing_vertical??-0.25)+'em':'normal';text.style.letterSpacing=(style.letter_spacing??0)+'em';text.style.lineHeight=String(style.line_spacing??1.25);text.style.fontFamily='"'+style.font+'",sans-serif';text.style.backgroundColor='transparent';
   const font=Math.max(1,style.font_size*pw/1000),stroke=(style.outline_width??20)*font/style.font_size;
   text.style.fontSize=font+'px';text.style.webkitTextStroke=stroke+'px '+(style.outline_match_background?(style.background_color||'#ffffff'):'#ffffff');text.style.padding=Math.max(3,Math.ceil(stroke+1))+'px';text.style.whiteSpace='pre';
   // Intrinsic size gives every line the width of the longest line (vertical: tallest column).
   // A narrow source box must not collapse the line area or force overflowing lines to the start.
   text.style.width='max-content';text.style.height='max-content';text.style.textAlign=vertical?'center':(style.text_align||'center');
   text.style.left='0px';text.style.top='0px';
   text.textContent=app.subtitleLayout.arrangeText(content,{...style,horizontal_short_adjustments:false},field,bw/bh);text.dataset.outlineInset=String(Math.max(2,stroke/2));box.append(text);
   text.dataset.arrangementLanguage=style.arrangement_language;
   const basic=!app.subtitleLayout.hasLanguageRules(style.arrangement_language)&&!app.subtitleLayout.validManual(style.manual_layout,content,field);
   if(basic){
    text.dataset.arrangement='basic';text.style.whiteSpace='pre-wrap';text.style.wordBreak='normal';text.style.overflowWrap='anywhere';
    if(vertical){text.style.height=Math.max(1,bh*(style.height_scale??1))+'px';text.style.minHeight=(font+2*Math.max(3,Math.ceil(stroke+1)))+'px';}
    else{text.style.width=Math.max(1,bw*(style.width_scale??1))+'px';text.style.minWidth=(font+2*Math.max(3,Math.ceil(stroke+1)))+'px';}
   }else text.dataset.arrangement=app.subtitleLayout.validManual(style.manual_layout,content,field)?'manual':style.arrangement_language;
   if(app.subtitleLayout.isDescription(content,style)){
    text.dataset.description='true';
    const minimum=Number.isInteger(c.translation_font_min)&&c.translation_font_min>=8&&c.translation_font_min<=96?c.translation_font_min:17;
    const floor=field==='translation'&&c.translation_font_size?Math.min(1,minimum/style.font_size):0;
    const scale=Math.max(floor,Math.min(1,bw/text.offsetWidth,bh/text.offsetHeight));
    text.style.fontSize=font*scale+'px';
    text.style.webkitTextStrokeWidth=stroke*scale+'px';
    text.dataset.outlineInset=String(Math.max(2,stroke*scale/2));
   }
   placeSubtitleText(text,box,style);
   // Draw every outline behind every glyph, avoiding per-glyph stroke overlap.
   if((style.outline_width??20)>0){
    const outline=text.cloneNode(true);outline.classList.add('box-translation-outline');outline.classList.remove('box-translation-text');outline.setAttribute('aria-hidden','true');outline.removeAttribute('title');outline.style.color='transparent';outline.style.webkitTextFillColor='transparent';box.insertBefore(outline,text);
   }
   text.style.webkitTextStroke='0px transparent';


  }
  applyHorizontalCorrections();positionSubtitles();if(app.subtitleEditor.editing)app.subtitleEditor.previewLocal();
 }

function layout(){if(!app.subtitleState.frame)app.subtitleState.frame=requestAnimationFrame(()=>{draw();if(app.inlineEditor.inlineSession)app.inlineEditor.placeInline();app.hover.scheduleHover();app.subtitleEditor.paintEdit();});}

function refresh(){app.arrangement.syncCardArrangement();if(app.subtitleOptions.rulesPanel.open&&app.subtitleOptions.rulesBook!==(app.session.book?.book||null))app.subtitleOptions.rulesPanel.close();if(app.inlineEditor.inlineSession&&(app.session.book?.book!==app.inlineEditor.inlineSession.book||!app.selection.visibleCardEntries().some(n=>n.card.id===app.inlineEditor.inlineSession.card)))app.inlineEditor.finishInline();if(app.subtitleEditor.editing&&(app.session.book?.book!==app.subtitleEditor.localBook||app.session.book?.page!==app.subtitleEditor.editPage))app.subtitleEditor.endEdit();app.subtitleUI.toolbarToggle.hidden=!app.session.book;if((app.session.book?.book||null)!==app.subtitleState.loadedBook||!app.subtitleState.state)app.subtitleState.fetchState().catch(e=>app.transport.message('자막 표시 설정 · '+e.message));else layout();}
return {
currentCard,
positionSubtitles,
subtitleBounds,
subtitleOverlap,
placeSubtitleText,
applyHorizontalCorrections,
draw,
layout,
refresh
};
});
