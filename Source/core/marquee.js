/** canvas_selection — explicit reader dependencies: boxes, pan, regions, selection, session. */
ReaderApp.installers.install_canvas_selection = app => {
/* Select visible balloon ink first, and keep that selection type for highlighting and menus. */
window.ReaderMarquee = (() => {
 let selecting=false;
 const overlaps=(a,b)=>a.right>b.left&&a.left<b.right&&a.bottom>b.top&&a.top<b.bottom;
 function pick(rect,items){
  const text=items.filter(item=>item.text.some(r=>overlaps(rect,r)));
  return (text.length?text:items.filter(item=>overlaps(rect,item.box))).map(item=>item.id);
 }
 const canvas=app.session.el('canvas');
 canvas.addEventListener('pointerdown',event=>{
  if(event.button!==0||!app.session.book||app.regions.regionEnabled||app.boxes.boxAdjust||event.defaultPrevented||document.querySelector('dialog[open]'))return;
  const area=canvas.getBoundingClientRect();
  if(event.clientX>=area.left+canvas.clientWidth||event.clientY>=area.top+canvas.clientHeight)return;
  if(app.pan.shouldPanCanvas(event))return; // A zoomed image owns plain left-drag; modifiers still select.
  if(!canvas.querySelector('.box[data-card]'))return;
  event.preventDefault();
  const bid=app.session.book.book,page=app.session.book.page,pointer=event.pointerId,sx=event.clientX,sy=event.clientY,sl=canvas.scrollLeft,st=canvas.scrollTop;
  const original=new Set(app.session.selectedCards),oldActive=app.session.active,oldAnchor=app.session.selectionAnchor,oldKind=app.session.selectionKind;
  const base=new Set(event.ctrlKey||event.metaKey||event.shiftKey?app.session.selectedCards:[]);
  let x=sx,y=sy,started=false,frame=0,rectangle=null;
  function update(){
   if(!started)return;
   if(app.session.book?.book!==bid||app.session.book.page!==page){finish(null,true);return;}
   const r=canvas.getBoundingClientRect(),right=r.left+canvas.clientWidth,bottom=r.top+canvas.clientHeight;
   if(x<r.left+24)canvas.scrollLeft-=10;else if(x>right-24)canvas.scrollLeft+=10;
   if(y<r.top+24)canvas.scrollTop-=10;else if(y>bottom-24)canvas.scrollTop+=10;
   const ax=sx-(canvas.scrollLeft-sl),ay=sy-(canvas.scrollTop-st);
   const bounds={left:Math.max(r.left,Math.min(ax,x)),right:Math.min(right,Math.max(ax,x)),top:Math.max(r.top,Math.min(ay,y)),bottom:Math.min(bottom,Math.max(ay,y))};
   Object.assign(rectangle.style,{left:bounds.left+'px',top:bounds.top+'px',width:Math.max(0,bounds.right-bounds.left)+'px',height:Math.max(0,bounds.bottom-bounds.top)+'px'});
   const items=[...canvas.querySelectorAll('.box[data-card]')].map(box=>{
    const text=box.querySelector('.box-translation-text');let ink=[];
    if(text&&text.getClientRects().length){const range=document.createRange();range.selectNodeContents(text);ink=[...range.getClientRects()].filter(b=>b.width>0&&b.height>0);}
    return {id:box.dataset.card,box:box.getBoundingClientRect(),text:ink};
   });
   const hits=pick(bounds,items),textHit=items.some(item=>item.text.some(ink=>overlaps(bounds,ink)));
   rectangle.style.borderColor=textHit?'#d9a3ff':'#5ed9f4';
   app.session.selectionKind=textHit?'balloon':hits.length?'box':oldKind;
   app.session.selectedCards.clear();if(oldKind===app.session.selectionKind)for(const id of base)app.session.selectedCards.add(id);for(const id of hits)app.session.selectedCards.add(id);
   app.session.active=[...app.session.selectedCards].at(-1)||null;
   if(!base.size)app.session.selectionAnchor=hits[0]||null;
   app.selection.paintSelection();frame=requestAnimationFrame(update);
  }
  function move(e){
   if(e.pointerId!==pointer)return;x=e.clientX;y=e.clientY;
   if(!started&&Math.hypot(x-sx,y-sy)>5){
    started=selecting=true;app.pan.suppressPanClick=true;app.pan.pressedOutsideBubble=false;canvas.setPointerCapture(pointer);
    canvas.classList.add('selecting-regions');rectangle=document.createElement('div');rectangle.className='region-selection';document.body.append(rectangle);
    app.session.el('btHoverLayer')?.replaceChildren();update();
   }
   if(started)e.preventDefault();
  }
  function finish(e,cancel=false){
   if(e?.pointerId!==undefined&&e.pointerId!==pointer)return;
   cancelAnimationFrame(frame);
   if(started&&!cancel&&e){x=e.clientX;y=e.clientY;update();}
   cancelAnimationFrame(frame);rectangle?.remove();
   for(const [type,handler] of [['pointermove',move],['pointerup',finish],['pointercancel',cancelPointer],['blur',cancelPointer],['keydown',cancelKey]])window.removeEventListener(type,handler,true);
   if(canvas.hasPointerCapture(pointer))canvas.releasePointerCapture(pointer);
   canvas.classList.remove('selecting-regions');selecting=false;
   if(started&&app.session.book?.book===bid&&app.session.book.page===page){
    if(cancel){app.session.selectedCards.clear();for(const id of original)app.session.selectedCards.add(id);app.session.active=oldActive;app.session.selectionAnchor=oldAnchor;app.session.selectionKind=oldKind;}
    app.selection.paintSelection();
   }
   if(started)setTimeout(()=>app.pan.suppressPanClick=false,0);
  }
  function cancelPointer(e){finish(e,true);}
  function cancelKey(e){if(e.key==='Escape'){e.preventDefault();e.stopImmediatePropagation();finish(null,true);}}
  for(const [type,handler] of [['pointermove',move],['pointerup',finish],['pointercancel',cancelPointer],['blur',cancelPointer],['keydown',cancelKey]])window.addEventListener(type,handler,{capture:true,passive:false});
 },true);
 return {pick,get active(){return selecting;}};
})();

};
