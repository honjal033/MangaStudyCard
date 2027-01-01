/** cardReorder — dependencies: cardDocument, cardEditor, cardMenu, cardRender, imports, panel, selection, session, transport, viewer. */
ReaderApp.define("cardReorder", app => {
let cardList, canvasResizeFrame;
function moveSelectedCards(list,ids,beforeId){
 const moving=new Set(ids),ordered=[...list].sort((a,b)=>(a.order??a.rank??0)-(b.order??b.rank??0));
 const group=ordered.filter(c=>moving.has(c.id)),remaining=ordered.filter(c=>!moving.has(c.id));
 const index=remaining.findIndex(c=>c.id===beforeId);
 remaining.splice(index<0?remaining.length:index,0,...group);
 remaining.forEach((c,i)=>{c.order=c.rank=i;c.side='right'});
 return remaining;
}

function beginCardMove(event,c,card,page=app.session.book.page){
 const pageIds=new Set((app.session.book.cards[page]||[]).map(item=>item.id));
 if(event.button!==0)return;
 event.preventDefault();event.stopPropagation();
 const sx=event.clientX,sy=event.clientY,original=card.getBoundingClientRect();
 let x=sx,y=sy,started=false,preview,gap,frame,beforeId=null,moving=[];
 function animateGap(target){
  if(gap.nextElementSibling===target||(target===null&&gap===cardList.lastElementChild))return;
  const nodes=[...cardList.querySelectorAll('.card:not(.card-in-transit)')].filter(n=>pageIds.has(n.dataset.card));
  const previous=new Map(nodes.map(n=>[n,n.getBoundingClientRect().top]));
  nodes.forEach(n=>n.getAnimations().forEach(a=>a.cancel()));
  cardList.insertBefore(gap,target);
  for(const n of nodes){const delta=previous.get(n)-n.getBoundingClientRect().top;if(Math.abs(delta)>1)n.animate([{transform:'translateY('+delta+'px)'},{transform:'translateY(0)'}],{duration:160,easing:'ease-out'});}
 }
 function update(){
  const bounds=app.panel.cardPanel.getBoundingClientRect();
  if(y<bounds.top+48)app.panel.cardPanel.scrollTop-=Math.min(18,(bounds.top+48-y)/3);
  if(y>bounds.bottom-48)app.panel.cardPanel.scrollTop+=Math.min(18,(y-bounds.bottom+48)/3);
  preview.style.left=(original.left+x-sx)+'px';preview.style.top=(original.top+y-sy)+'px';
  const top=cardList.getBoundingClientRect().top;
  const nodes=[...cardList.querySelectorAll('.card:not(.card-in-transit)')].filter(n=>pageIds.has(n.dataset.card));
  const target=nodes.find(n=>y<top+n.offsetTop+n.offsetHeight/2)||null;
  beforeId=target?.dataset.card||null;animateGap(target||(page===app.session.book.page?cardList.querySelectorAll('.page-label')[1]:null)||null);
  frame=requestAnimationFrame(update);
 }
 function move(e){
  x=e.clientX;y=e.clientY;
  if(!started&&Math.hypot(x-sx,y-sy)>4){
   started=true;app.session.suppressCardClick=true;
   if(!app.session.selectedCards.has(c.id))app.selection.select(c.id,false);
   app.session.drag=[...app.session.selectedCards].filter(id=>pageIds.has(id));
   moving=[...cardList.querySelectorAll('.card')].filter(n=>app.session.drag.includes(n.dataset.card));
   preview=card.cloneNode(true);preview.classList.add('card-drag-preview');preview.removeAttribute('data-card');
   Object.assign(preview.style,{width:original.width+'px',height:original.height+'px',margin:'0'});
   if(moving.length>1){const count=document.createElement('span');count.className='drag-count';count.textContent=moving.length+'개 카드';preview.append(count);}
   document.body.append(preview);
   gap=document.createElement('div');gap.className='card-drop-space';gap.style.height=original.height+'px';
   cardList.insertBefore(gap,moving[0]);
   moving.forEach(n=>n.classList.add('card-in-transit'));
   document.body.classList.add('moving-cards');update();
  }
  if(started)e.preventDefault();
 }
 function finish(e){
  const bounds=app.panel.cardPanel.getBoundingClientRect();
  const commit=started&&e.type==='pointerup'&&x>=bounds.left&&x<=bounds.right&&y>=bounds.top&&y<=bounds.bottom;
  cancelAnimationFrame(frame);preview?.remove();gap?.remove();moving.forEach(n=>n.classList.remove('card-in-transit'));
  cardList.querySelectorAll('.card').forEach(n=>n.getAnimations().forEach(a=>a.cancel()));
  document.body.classList.remove('moving-cards');
  window.removeEventListener('pointermove',move);window.removeEventListener('pointerup',finish);window.removeEventListener('pointercancel',finish);window.removeEventListener('blur',finish);window.removeEventListener('keydown',cancel);
  if(commit){app.session.book.cards[page]=moveSelectedCards(app.session.book.cards[page],app.session.drag,beforeId);app.cardRender.render();app.cardDocument.save(page);}
  app.session.drag=null;setTimeout(()=>app.session.suppressCardClick=false,0);
 }
 function cancel(e){if(e.key==='Escape'){e.preventDefault();e.stopImmediatePropagation();finish(e);}}
 window.addEventListener('pointermove',move);window.addEventListener('pointerup',finish);window.addEventListener('pointercancel',finish);window.addEventListener('blur',finish);window.addEventListener('keydown',cancel);
}
return {
get cardList(){return cardList;}, set cardList(value){cardList=value;},
moveSelectedCards,
beginCardMove,
get canvasResizeFrame(){return canvasResizeFrame;}, set canvasResizeFrame(value){canvasResizeFrame=value;},
mount(){
cardList = app.session.el('right');
for(const surface of [app.session.el('canvas'),app.session.el('cardPanel')])surface.addEventListener('dblclick',event=>{
 if(event.ctrlKey||event.metaKey||event.shiftKey){event.preventDefault();event.stopImmediatePropagation();}
},true);
cardList.addEventListener('pointerdown',event=>{
 if(event.button!==0||event.target.closest('button,summary,.card-settings')||!app.session.book)return;
 const startX=event.clientX,startY=event.clientY,startScroll=app.panel.cardPanel.scrollTop;
 const base=new Set(app.session.selectionKind==='card'&&(event.ctrlKey||event.metaKey||event.shiftKey)?app.session.selectedCards:[]);
 let x=startX,y=startY,started=false,frame,rectangle;
 function update(){
   if(!started)return;
   const bounds=app.panel.cardPanel.getBoundingClientRect();
   if(y<bounds.top+35)app.panel.cardPanel.scrollTop-=12;
   if(y>bounds.bottom-35)app.panel.cardPanel.scrollTop+=12;
   const anchorY=startY-(app.panel.cardPanel.scrollTop-startScroll);
   const left=Math.min(startX,x),right=Math.max(startX,x),top=Math.min(anchorY,y),bottom=Math.max(anchorY,y);
   Object.assign(rectangle.style,{left:left+'px',top:Math.max(top,bounds.top)+'px',width:(right-left)+'px',height:Math.max(0,Math.min(bottom,bounds.bottom)-Math.max(top,bounds.top))+'px'});
   app.session.selectionKind='card';app.session.selectedCards.clear();for(const id of base)app.session.selectedCards.add(id);
   for(const node of cardList.querySelectorAll('.card')){
     const r=node.getBoundingClientRect();
     if(r.right>=left&&r.left<=right&&r.bottom>=top&&r.top<=bottom)app.session.selectedCards.add(node.dataset.card);
   }
   app.session.active=[...app.session.selectedCards].at(-1)||null;app.selection.paintSelection();
   frame=requestAnimationFrame(update);
 }
 function move(e){
   x=e.clientX;y=e.clientY;
   if(!started&&Math.hypot(x-startX,y-startY)>5){
     started=true;app.session.suppressCardClick=true;
     rectangle=document.createElement('div');rectangle.className='card-selection';document.body.append(rectangle);
     cardList.setPointerCapture(event.pointerId);update();
   }
   if(started)e.preventDefault();
 }
 function finish(){
   cancelAnimationFrame(frame);rectangle?.remove();
   window.removeEventListener('pointermove',move);window.removeEventListener('pointerup',finish);window.removeEventListener('pointercancel',finish);
   if(cardList.hasPointerCapture(event.pointerId))cardList.releasePointerCapture(event.pointerId);
   setTimeout(()=>app.session.suppressCardClick=false,0);
 }
 window.addEventListener('pointermove',move);window.addEventListener('pointerup',finish);window.addEventListener('pointercancel',finish);
});
app.session.el('editor').querySelector('form').onsubmit=e=>{e.preventDefault();app.cardEditor.closeAndSaveEditor();};
app.session.el('contextAddCard').onclick=()=>{
    app.cardMenu.activateMenuPage();
    app.session.el('cardContext').hidden=true;
    if(!app.session.book){app.transport.message('먼저 책을 열어 주세요.');return}
    const order=Math.max(-1,...app.cardDocument.cards().map(c=>c.order??0))+1;
    app.cardEditor.edit({id:crypto.randomUUID(),side:'right',rank:order,order,original:'',reading:'',translation:'',note:''});
};
app.session.el('library').onclick=async()=>{await app.session.pending;app.imports.host.postMessage('library');};
app.session.el('closeLibrary').onclick=()=>{if(app.session.book)app.viewer.show();};
app.session.el('prev').onclick=()=>app.viewer.advancePages(-1);
app.session.el('next').onclick=()=>app.viewer.advancePages(1);
app.session.el('minus').onclick=()=>app.viewer.scale(.8);
app.session.el('plus').onclick=()=>app.viewer.scale(1.25);
app.session.el('fit').onclick=()=>{app.session.zoom='fit';app.viewer.size()};
app.session.el('full').onclick=()=>document.fullscreenElement?document.exitFullscreen():document.documentElement.requestFullscreen();
app.session.el('pic').onload=app.viewer.size;
app.session.el('pic').onerror=()=>app.transport.message('이미지를 열 수 없습니다. 원본 경로를 확인하세요.');
canvasResizeFrame = 0;
new ResizeObserver(()=>{if(!canvasResizeFrame)canvasResizeFrame=requestAnimationFrame(()=>{canvasResizeFrame=0;app.viewer.size();});}).observe(app.session.el('canvas'));
}
};
});
