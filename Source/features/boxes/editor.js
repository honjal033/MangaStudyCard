/** boxes — dependencies: cardDocument, cardEditor, pageShift, regions, selection, session, transport. */
ReaderApp.define("boxes", app => {
let pointerModeText, pointerX, pointerY, pointerInside, boxAdjust, boxTarget, boxDragCleanup;
function paintPointerMode(){
 const badge=app.session.el('pointerMode');badge.hidden=!pointerModeText||!pointerInside;
 if(badge.hidden)return;
 badge.textContent=pointerModeText;
 const width=badge.offsetWidth,height=badge.offsetHeight;
 badge.style.left=Math.max(4,Math.min(pointerX+18,innerWidth-width-4))+'px';
 badge.style.top=Math.max(4,Math.min(pointerY+22,innerHeight-height-4))+'px';
}

function setPointerMode(text){pointerModeText=text;paintPointerMode();}

function stopBoxAdjust(){
 if(boxAdjust)setPointerMode('');
 if(boxDragCleanup)boxDragCleanup();
 boxAdjust=null;
 document.querySelectorAll('.box.adjusting').forEach(n=>{n.classList.remove('adjusting','moving');n.querySelectorAll('.resize-handle').forEach(h=>h.remove());});
}

function adjustedBox(original,dx,dy,mode,corner,iw,ih){
 let [x,y,w,h]=original;
 if(mode==='move')return [Math.max(0,Math.min(iw-w,x+dx)),Math.max(0,Math.min(ih-h,y+dy)),w,h];
 let right=x+w,bottom=y+h;
 if(corner.includes('w'))x=Math.max(0,Math.min(right-3,x+dx));else right=Math.max(x+3,Math.min(iw,right+dx));
 if(corner.includes('n'))y=Math.max(0,Math.min(bottom-3,y+dy));else bottom=Math.max(y+3,Math.min(ih,bottom+dy));
 return [x,y,right-x,bottom-y];
}

function setupBox(box,c,page=app.session.book.page){
 box.ondblclick=e=>{e.preventDefault();e.stopPropagation();app.regions.stopRegion();app.selection.select(c.id,true);app.cardEditor.edit(c);};

 if(boxAdjust?.id===c.id){
  box.classList.add('adjusting');
  box.classList.add('moving');
  for(const corner of ['nw','ne','sw','se']){const h=document.createElement('span');h.className='resize-handle '+corner;h.dataset.corner=corner;box.append(h);}
 }
 box.onpointerdown=e=>{
  if(e.button!==0||boxAdjust?.id!==c.id)return;
  const corner=e.target.dataset.corner;
  
  e.preventDefault();e.stopPropagation();
  const mode=corner?'resize':'move',original=[...c.bbox],bounds=box.parentElement.getBoundingClientRect(),sx=e.clientX,sy=e.clientY;
  let next=original;
  box.setPointerCapture(e.pointerId);
  const move=ev=>{next=adjustedBox(original,(ev.clientX-sx)*c.iw/bounds.width,(ev.clientY-sy)*c.ih/bounds.height,mode,corner,c.iw,c.ih);app.pageShift.position(box,[next[0]/c.iw,next[1]/c.ih,next[2]/c.iw,next[3]/c.ih]);window.BoxTranslations?.layout();};
  const cleanup=()=>{box.removeEventListener('pointermove',move);box.removeEventListener('pointerup',finish);box.removeEventListener('pointercancel',cancel);if(box.hasPointerCapture(e.pointerId))box.releasePointerCapture(e.pointerId);app.pageShift.position(box,[original[0]/c.iw,original[1]/c.ih,original[2]/c.iw,original[3]/c.ih]);boxDragCleanup=null;};
  const finish=ev=>{ev.stopPropagation();move(ev);cleanup();c.bbox=next.map(Math.round);app.pageShift.position(box,[c.bbox[0]/c.iw,c.bbox[1]/c.ih,c.bbox[2]/c.iw,c.bbox[3]/c.ih]);app.cardDocument.save(page);app.transport.message('박스 영역을 저장했습니다.');};
  const cancel=()=>{cleanup();stopBoxAdjust();};
  boxDragCleanup=cleanup;box.addEventListener('pointermove',move);box.addEventListener('pointerup',finish);box.addEventListener('pointercancel',cancel);
 };
}
return {
get pointerModeText(){return pointerModeText;}, set pointerModeText(value){pointerModeText=value;},
get pointerX(){return pointerX;}, set pointerX(value){pointerX=value;},
get pointerY(){return pointerY;}, set pointerY(value){pointerY=value;},
get pointerInside(){return pointerInside;}, set pointerInside(value){pointerInside=value;},
paintPointerMode,
setPointerMode,
get boxAdjust(){return boxAdjust;}, set boxAdjust(value){boxAdjust=value;},
get boxTarget(){return boxTarget;}, set boxTarget(value){boxTarget=value;},
get boxDragCleanup(){return boxDragCleanup;}, set boxDragCleanup(value){boxDragCleanup=value;},
stopBoxAdjust,
adjustedBox,
setupBox,
mount(){
pointerModeText = '';
pointerX = 0;
pointerY = 0;
pointerInside = false;
window.addEventListener('pointermove',e=>{pointerX=e.clientX;pointerY=e.clientY;pointerInside=true;paintPointerMode();});
window.addEventListener('pointerdown',e=>{pointerX=e.clientX;pointerY=e.clientY;pointerInside=true;paintPointerMode();});
document.documentElement.addEventListener('pointerleave',()=>{pointerInside=false;paintPointerMode();});
window.addEventListener('blur',()=>{pointerInside=false;paintPointerMode();});
boxAdjust = null;
boxTarget = null;
boxDragCleanup = null;
}
};
});
