/** eyedropper — dependencies: colorMode, hover, palette, session, subtitleEditor, subtitleRender, subtitleState, subtitleUI, transport. */
ReaderApp.define("eyedropper", app => {
function samplePageColor(){
  return new Promise(resolve=>{
   const overlay=document.createElement('div');overlay.className='bt-color-sampling';overlay.tabIndex=-1;overlay.setAttribute('aria-label','만화 이미지에서 색 선택 · Esc로 취소');document.body.append(overlay);overlay.focus({preventScroll:true});
   document.body.classList.add('bt-page-color-picking');
   let finished=false;
   const previousMessage=app.session.el('status').textContent;app.transport.message('스포이드 · 만화 이미지의 색을 클릭하세요. Esc 또는 우클릭으로 취소합니다.');
   function finish(color){if(finished)return;finished=true;app.colorMode.colorPickHandler=null;overlay.remove();window.removeEventListener('blur',cancel);app.transport.message(previousMessage);resolve(color);}
   function cancel(){finish(null);}
   window.addEventListener('blur',cancel,{once:true});
   app.colorMode.colorPickHandler=e=>{
    if(e.type==='contextmenu'||e.type==='pointercancel'||(e.type==='keydown'&&e.key==='Escape')){cancel();return;}
    if(e.type!=='click'||e.button!==0)return;const clip=app.session.el('canvas').getBoundingClientRect();if(!app.hover.containsPoint(clip,e.clientX,e.clientY))return;
    const image=[app.session.el('pic'),app.session.el('secondPage')].find(img=>img.getClientRects().length&&img.complete&&img.naturalWidth&&app.hover.containsPoint(img.getBoundingClientRect(),e.clientX,e.clientY));if(!image)return;
    try{const rect=image.getBoundingClientRect(),x=Math.min(image.naturalWidth-1,Math.floor((e.clientX-rect.left)/rect.width*image.naturalWidth)),y=Math.min(image.naturalHeight-1,Math.floor((e.clientY-rect.top)/rect.height*image.naturalHeight));
     const canvas=document.createElement('canvas');canvas.width=canvas.height=1;const ctx=canvas.getContext('2d',{willReadFrequently:true});ctx.drawImage(image,x,y,1,1,0,0,1,1);const pixel=ctx.getImageData(0,0,1,1).data;finish('#'+[...pixel].slice(0,3).map(v=>v.toString(16).padStart(2,'0')).join(''));
    }catch(error){finish(null);app.transport.message('색을 읽지 못했습니다. 색상 팔레트에서 선택해 주세요.');}
   };
  });
 }

async function pickColor(pageOnly=false){
  app.session.el('cardContext').hidden=true;app.session.el('boxContext').hidden=true;if(app.subtitleUI.bubbleMenu.open)app.subtitleUI.bubbleMenu.close();
  try{
   // open() must run in the same user-activation turn, before any awaited saves.
   if(!pageOnly&&typeof window.EyeDropper==='function'){
    try{return (await new window.EyeDropper().open()).sRGBHex;}
    catch(error){if(error.name==='AbortError')return null;}
   }
   return await samplePageColor();
  }finally{app.colorMode.colorPickHandler=null;}
 }

async function chooseBoxColor(scope,bid,local=false,pageOnly=false){
  if(app.colorMode.colorPicking)return; app.colorMode.colorPicking=true;app.hover.hoverPoint=null;app.hover.clearHover();
  try{
   const color=await pickColor(pageOnly);if(!color||!/^#[0-9a-f]{6}$/i.test(color)||bid!==app.session.book?.book)return;
   app.subtitleState.flushAutoSave();const patch={background_color:color.toLowerCase(),white_background:true};
   const result=await app.subtitleState.mutate(scope?{action:'edit_styles',...scope,patch}:{action:'style',style:patch});
   if(result){app.palette.rememberColor(color);if(local&&app.subtitleEditor.editing&&app.subtitleEditor.localBook===bid)app.subtitleEditor.syncLocal();app.subtitleRender.layout();}
  }finally{app.colorMode.colorPicking=false;app.colorMode.colorPickHandler=null;document.body.classList.remove('bt-page-color-picking');app.hover.clearHover();}
 }
return {
samplePageColor,
pickColor,
chooseBoxColor,
mount(){
app.palette.addColorTools('btBackgroundColor','btGlobalEyedropper',false);
app.palette.addColorTools('btLocalColor','btLocalEyedropper',true);
app.palette.renderPalettes();
app.transport.api('ui-settings',{}).then(settings=>{app.palette.recentColors=Array.isArray(settings.box_color_palette)?settings.box_color_palette.filter(c=>/^#[0-9a-f]{6}$/i.test(c)).slice(0,8):[];app.palette.renderPalettes();}).catch(()=>{});
}
};
});
