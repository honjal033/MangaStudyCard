/** hover — dependencies: boxes, colorMode, session, subtitleEditor. */
ReaderApp.define("hover", app => {
let hoverLayer, hoverPoint, hoverFrame, containsPoint;
function textBounds(text){const range=document.createRange();range.selectNodeContents(text);return range.getBoundingClientRect();}

function hitTarget(target,x,y){
  if(!target?.closest?.('#canvas'))return null;
  const box=target.closest('.box[data-card]');
  if(!box)return {scope:'background',card:null,box:null,text:null};
  if(target.closest('.resize-handle'))return {scope:'box',card:box.dataset.card,box,text:null};
  const text=target.closest('.box-translation-text');
  if(text&&containsPoint(textBounds(text),x,y))return {scope:'balloon',card:box.dataset.card,box,text};
  if(containsPoint(box.getBoundingClientRect(),x,y))return {scope:'box',card:box.dataset.card,box,text:null};
  return {scope:'background',card:null,box:null,text:null};
 }

function clearHover(){hoverLayer.replaceChildren();for(const node of app.session.el('cardPanel').querySelectorAll('.linked-hover'))node.classList.remove('linked-hover');delete app.session.el('canvas').dataset.pointerScope;}

function addHoverRing(rect,clip,color,dashed=false){
  const left=Math.max(0,clip.left,rect.left),top=Math.max(0,clip.top,rect.top),right=Math.min(innerWidth,clip.right,rect.right),bottom=Math.min(innerHeight,clip.bottom,rect.bottom);
  if(right-left<1||bottom-top<1)return;
  const ring=document.createElement('div');ring.className='bt-hover-ring';ring.style.cssText='left:'+left+'px;top:'+top+'px;width:'+(right-left)+'px;height:'+(bottom-top)+'px;--guide-color:'+color+';border-style:'+(dashed?'dashed':'solid');hoverLayer.append(ring);
 }

function paintHover(){
  hoverFrame=0;clearHover();if(app.colorMode.colorPicking||!hoverPoint||!app.session.book||window.ReaderMarquee?.active||document.querySelector('dialog[open]:not(#btBalloonEditor)')||!app.session.el('boxContext').hidden||!app.session.el('cardContext').hidden)return;
  if(typeof app.boxes.pointerModeText!=='undefined'&&app.boxes.pointerModeText)return;
  const {x,y}=hoverPoint,target=document.elementFromPoint(x,y);if(!target)return;
  const card=target.closest('.card[data-card]');
  if(card){
   const host=card.closest('aside,#cardPanel')||card.parentElement;
   addHoverRing(card.getBoundingClientRect(),host.getBoundingClientRect(),'#ffd36b');
   for(const box of app.session.el('canvas').querySelectorAll('.box[data-card]'))if(box.dataset.card===card.dataset.card)addHoverRing(box.getBoundingClientRect(),app.session.el('canvas').getBoundingClientRect(),'#ffd36b');
   return;
  }
  const hit=hitTarget(target,x,y);if(!hit)return;
  const colors={balloon:'#d9a3ff',box:'#5ed9f4',background:'#e5ba6b'},color=colors[hit.scope];
  app.session.el('canvas').dataset.pointerScope=hit.scope;
  if(hit.box){
   const linked=[...app.session.el('cardPanel').querySelectorAll('.card')].find(node=>node.dataset.card===hit.card);
   if(linked){linked.classList.add('linked-hover');if(!linked.hidden)addHoverRing(linked.getBoundingClientRect(),app.session.el('cardPanel').getBoundingClientRect(),color);}
   const clip=app.session.el('canvas').getBoundingClientRect();
   if(hit.text||!app.subtitleEditor.editing)addHoverRing(hit.box.getBoundingClientRect(),clip,colors.box);
   if(hit.text)addHoverRing(textBounds(hit.text),clip,color);
  }
 }

function scheduleHover(){if(!hoverFrame)hoverFrame=requestAnimationFrame(paintHover);}
return {
get hoverLayer(){return hoverLayer;}, set hoverLayer(value){hoverLayer=value;},
get hoverPoint(){return hoverPoint;}, set hoverPoint(value){hoverPoint=value;},
get hoverFrame(){return hoverFrame;}, set hoverFrame(value){hoverFrame=value;},
get containsPoint(){return containsPoint;}, set containsPoint(value){containsPoint=value;},
textBounds,
hitTarget,
clearHover,
addHoverRing,
paintHover,
scheduleHover,
mount(){
hoverLayer = document.createElement('div');
hoverLayer.id='btHoverLayer';
hoverLayer.setAttribute('aria-hidden','true');
document.body.append(hoverLayer);
hoverPoint = null;
hoverFrame = 0;
containsPoint = (r,x,y)=>x>=r.left&&x<=r.right&&y>=r.top&&y<=r.bottom;
document.addEventListener('pointermove',e=>{if(app.colorMode.colorPicking)return;hoverPoint={x:e.clientX,y:e.clientY};scheduleHover();},{passive:true});
document.addEventListener('pointerdown',()=>{clearHover();scheduleHover();},{passive:true});
}
};
});
