/** colorMode — dependencies: . */
ReaderApp.define("colorMode", app => {
let colorPicking, colorPickHandler, colorPickEvents;

return {
get colorPicking(){return colorPicking;}, set colorPicking(value){colorPicking=value;},
get colorPickHandler(){return colorPickHandler;}, set colorPickHandler(value){colorPickHandler=value;},
get colorPickEvents(){return colorPickEvents;}, set colorPickEvents(value){colorPickEvents=value;},
mount(){
colorPicking = false;
colorPickHandler = null;
colorPickEvents = ['pointerdown','pointerup','pointermove','pointerover','pointerout','pointerenter','pointerleave','pointercancel','mousedown','mouseup','mousemove','mouseover','mouseout','mouseenter','mouseleave','click','dblclick','auxclick','contextmenu','wheel','keydown','keyup','keypress','dragstart','dragover','drop'];
for(const type of colorPickEvents)window.addEventListener(type,event=>{
  if(!colorPicking)return;
  if(event.cancelable)event.preventDefault();event.stopImmediatePropagation();
  colorPickHandler?.(event);
 },{capture:true,passive:false});
}
};
});
