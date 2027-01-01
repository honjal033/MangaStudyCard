/** librarySelection — dependencies: session. */
ReaderApp.define("librarySelection", app => {
function selectLibraryBook(id,event){
 const ids=[...app.session.el('libraryList').querySelectorAll('[data-library-book]')].filter(n=>n.getClientRects().length).map(n=>n.dataset.libraryBook);
 const additive=event.ctrlKey||event.metaKey;
 if(event.shiftKey&&ids.includes(app.session.librarySelectionAnchor)&&ids.includes(id)){
  if(!additive)app.session.librarySelected.clear();
  const start=ids.indexOf(app.session.librarySelectionAnchor),end=ids.indexOf(id);
  ids.slice(Math.min(start,end),Math.max(start,end)+1).forEach(key=>app.session.librarySelected.add(key));
 }else{
  if(!additive)app.session.librarySelected.clear();
  if(additive&&app.session.librarySelected.has(id))app.session.librarySelected.delete(id);else app.session.librarySelected.add(id);
  app.session.librarySelectionAnchor=id;
 }
 paintLibrarySelection();
}

function paintLibrarySelection(){document.querySelectorAll('[data-library-book]').forEach(n=>n.classList.toggle('library-selected',app.session.librarySelected.has(n.dataset.libraryBook)));}
return {
selectLibraryBook,
paintLibrarySelection,
mount(){
app.session.el('libraryList').addEventListener('pointerdown',event=>{
 if(event.button!==0||event.target.closest('.library-star,.library-expand'))return;
 const panel=app.session.el('libraryDialog'),sx=event.clientX,sy=event.clientY,scroll=panel.scrollTop;
 const base=new Set(event.ctrlKey||event.metaKey||event.shiftKey?app.session.librarySelected:[]);
 let x=sx,y=sy,started=false,rect,frame;
 function update(){
  const bounds=panel.getBoundingClientRect();
  if(y<bounds.top+35)panel.scrollTop-=12;if(y>bounds.bottom-35)panel.scrollTop+=12;
  const ay=sy-(panel.scrollTop-scroll),left=Math.min(sx,x),right=Math.max(sx,x),top=Math.min(ay,y),bottom=Math.max(ay,y);
  Object.assign(rect.style,{left:left+'px',top:Math.max(top,bounds.top)+'px',width:(right-left)+'px',height:Math.max(0,Math.min(bottom,bounds.bottom)-Math.max(top,bounds.top))+'px'});
  app.session.librarySelected.clear();for(const id of base)app.session.librarySelected.add(id);
  for(const node of app.session.el('libraryList').querySelectorAll('[data-library-book]')){const r=node.getBoundingClientRect();if(r.width&&r.height&&r.right>=left&&r.left<=right&&r.bottom>=top&&r.top<=bottom)app.session.librarySelected.add(node.dataset.libraryBook);}
  paintLibrarySelection();frame=requestAnimationFrame(update);
 }
 function move(e){x=e.clientX;y=e.clientY;if(!started&&Math.hypot(x-sx,y-sy)>5){started=true;app.session.librarySuppressClick=true;rect=document.createElement('div');rect.className='card-selection';document.body.append(rect);update();}if(started)e.preventDefault();}
 function end(){cancelAnimationFrame(frame);rect?.remove();window.removeEventListener('pointermove',move);window.removeEventListener('pointerup',end);window.removeEventListener('pointercancel',end);setTimeout(()=>app.session.librarySuppressClick=false,0);}
 window.addEventListener('pointermove',move);window.addEventListener('pointerup',end);window.addEventListener('pointercancel',end);
});
}
};
});
