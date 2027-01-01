/** pan — dependencies: boxes, regions, selection, session, viewer. */
ReaderApp.define("pan", app => {
let suppressPanClick, panCanvas, pressedOutsideBubble, updateButtons;
function shouldPanCanvas(event){
 if(event.button!==0||!app.session.book||app.regions.regionEnabled||app.boxes.boxAdjust||event.defaultPrevented||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey||window.BoxTranslations?.editing||document.querySelector('dialog[open]'))return false;
 const hit=window.BoxTranslations?.hitTarget(event.target,event.clientX,event.clientY);
 if(hit?.scope==='box'||hit?.scope==='balloon'||(!hit&&event.target.closest?.('.box[data-card]')))return false;
 const area=panCanvas.getBoundingClientRect();
 if(event.clientX<area.left||event.clientY<area.top||event.clientX>=area.left+panCanvas.clientWidth||event.clientY>=area.top+panCanvas.clientHeight)return false;
 const images=app.viewer.hasSecondPage()?[app.session.el('pic'),app.session.el('secondPage')]:[app.session.el('pic')];
 // Caption margins alone must not steal the usual fit-to-screen selection gesture.
 const enlarged=images.reduce((width,image)=>width+image.clientWidth,0)>panCanvas.clientWidth+1||images.some(image=>image.clientHeight>panCanvas.clientHeight+1);
 return enlarged&&(panCanvas.scrollWidth>panCanvas.clientWidth+1||panCanvas.scrollHeight>panCanvas.clientHeight+1);
}
return {
get suppressPanClick(){return suppressPanClick;}, set suppressPanClick(value){suppressPanClick=value;},
get panCanvas(){return panCanvas;}, set panCanvas(value){panCanvas=value;},
shouldPanCanvas,
get pressedOutsideBubble(){return pressedOutsideBubble;}, set pressedOutsideBubble(value){pressedOutsideBubble=value;},
get updateButtons(){return updateButtons;}, set updateButtons(value){updateButtons=value;},
mount(){
suppressPanClick = false;
panCanvas = app.session.el('canvas');
pressedOutsideBubble = false;
panCanvas.addEventListener('pointerdown',event=>{
 pressedOutsideBubble=event.button===0&&!app.regions.regionEnabled&&!event.target.closest('.box');
},true);
panCanvas.addEventListener('pointercancel',()=>{pressedOutsideBubble=false;});
panCanvas.addEventListener('click',event=>{
 if(pressedOutsideBubble&&event.button===0&&!suppressPanClick&&!app.regions.regionEnabled&&!event.target.closest('.box')){
  app.selection.select(null,false);
 }
 pressedOutsideBubble=false;
});
for(const type of ['click','dblclick'])panCanvas.addEventListener(type,event=>{
 if(suppressPanClick){event.preventDefault();event.stopImmediatePropagation();}
},true);
panCanvas.addEventListener('pointerdown',event=>{
 if(!shouldPanCanvas(event))return;
 const pointer=event.pointerId,sx=event.clientX,sy=event.clientY,left=panCanvas.scrollLeft,top=panCanvas.scrollTop,bid=app.session.book.book,page=app.session.book.page;
 let started=false,finished=false;
 function move(e){
  if(e.pointerId!==pointer||finished)return;
  if(app.session.book?.book!==bid||app.session.book.page!==page){finish(e);return;}
  if(!started&&Math.hypot(e.clientX-sx,e.clientY-sy)>4){
   started=true;suppressPanClick=true;pressedOutsideBubble=false;panCanvas.setPointerCapture(pointer);
   panCanvas.classList.add('panning');
  }
  if(!started)return;
  e.preventDefault();
  panCanvas.scrollLeft=left-(e.clientX-sx);
  panCanvas.scrollTop=top-(e.clientY-sy);
 }
 function finish(e){
  if(finished||(e.pointerId!==undefined&&e.pointerId!==pointer))return;
  finished=true;
  window.removeEventListener('pointermove',move);window.removeEventListener('pointerup',finish);window.removeEventListener('pointercancel',finish);window.removeEventListener('blur',finish);
  panCanvas.removeEventListener('lostpointercapture',finish);
  if(panCanvas.hasPointerCapture(pointer))panCanvas.releasePointerCapture(pointer);
  panCanvas.classList.remove('panning');
  setTimeout(()=>suppressPanClick=false,0);
 }
 panCanvas.addEventListener('lostpointercapture',finish);
 window.addEventListener('pointermove',move,{passive:false});window.addEventListener('pointerup',finish);window.addEventListener('pointercancel',finish);window.addEventListener('blur',finish);
});
app.session.el('canvas').onwheel=e=>{if(!app.session.book)return;e.preventDefault();if(e.ctrlKey)app.viewer.scale(e.deltaY<0?1.1:1/1.1);else app.viewer.advancePages(Math.sign(e.deltaY))};
app.session.el('canvas').onauxclick=e=>{if(e.button===1){e.preventDefault();if(e.ctrlKey){app.session.zoom=1;app.viewer.size()}else app.session.el('full').click()}};
app.session.el('canvas').onmousedown=e=>{if(e.button===1)e.preventDefault()};
for(const id of ['prev','next'])app.session.el(id).disabled=true;
updateButtons = ()=>{app.session.el('prev').disabled=!app.viewer.canAdvance(-1);app.session.el('next').disabled=!app.viewer.canAdvance(1)};
new MutationObserver(updateButtons).observe(app.session.el('counter'),{childList:true});
}
};
});
