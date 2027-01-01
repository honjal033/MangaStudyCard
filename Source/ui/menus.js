/** menus — dependencies: session. */
ReaderApp.define("menus", app => {
function compactMenuSeparators(menu){
 let hasItem=false,pendingSeparator=null;
 for(const item of menu.children){
  if(item.tagName==='HR'){
   item.hidden=false;
   const available=item.getClientRects().length>0;
   item.hidden=true;
   if(available&&hasItem&&!pendingSeparator)pendingSeparator=item;
   continue;
  }
  if(!item.getClientRects().length||getComputedStyle(item).visibility==='hidden')continue;
  if(pendingSeparator){pendingSeparator.hidden=false;pendingSeparator=null;}
  hasItem=true;
 }
}

function singleLine(value){return (value||'').replace(/[\r\n]+/g,' ').trim();}

function positionTools(menuId='toolsDialog',buttonId='toolsButton'){
 const menu=app.session.el(menuId),anchor=app.session.el(buttonId).getBoundingClientRect();
 menu.style.left=Math.max(4,Math.min(anchor.right-menu.offsetWidth,innerWidth-menu.offsetWidth-4))+'px';
 menu.style.top=Math.max(4,Math.min(anchor.bottom+5,innerHeight-menu.offsetHeight-4))+'px';
}
return {
compactMenuSeparators,
singleLine,
positionTools,
mount(){
for(const [menuId,buttonId] of [['toolsDialog','toolsButton']]){
 const menu=app.session.el(menuId),button=app.session.el(buttonId);
 button.onclick=()=>{
  if(menu.open){menu.close();return;}
  menu.showModal();compactMenuSeparators(menu);positionTools(menuId,buttonId);button.setAttribute('aria-expanded','true');
 };
 menu.addEventListener('close',()=>button.setAttribute('aria-expanded','false'));
 menu.addEventListener('toggle',()=>{if(menu.open)positionTools(menuId,buttonId);},true);
 menu.addEventListener('click',event=>{
  const r=menu.getBoundingClientRect();
  if(event.target===menu&&(event.clientX<r.left||event.clientX>r.right||event.clientY<r.top||event.clientY>r.bottom))menu.close();
 });
 menu.addEventListener('keydown',event=>{
  if(!['ArrowDown','ArrowUp','Home','End'].includes(event.key))return;
  event.preventDefault();event.stopPropagation();
  const items=[...menu.querySelectorAll('button,input,summary')].filter(item=>!item.disabled&&item.getClientRects().length),i=items.indexOf(document.activeElement);
  items[event.key==='Home'?0:event.key==='End'?items.length-1:(i+(event.key==='ArrowUp'?-1:1)+items.length)%items.length]?.focus();
 });
 window.addEventListener('resize',()=>{if(menu.open)positionTools(menuId,buttonId);});
}
}
};
});
