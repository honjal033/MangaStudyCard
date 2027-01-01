/** chrome — dependencies: panel, session, transport, viewer. */
ReaderApp.define("chrome", app => {
let barsEdited, barsBeforeFullscreen;
function setBars(header,footer){
 document.body.classList.toggle('hide-header',!header);document.body.classList.toggle('hide-footer',!footer);
 app.session.el('showHeader').checked=header;app.session.el('showFooter').checked=footer;
 requestAnimationFrame(()=>{if(app.session.book)app.viewer.size();});
}

const persisted={header:true,footer:true};
let pending=Promise.resolve(),revision=0;
function displaySavedBars(){
 if(document.fullscreenElement)barsBeforeFullscreen={...persisted};
 else setBars(persisted.header,persisted.footer);
}
function receiveBars(settings){
 if('hide_header' in settings)persisted.header=!settings.hide_header;
 if('hide_footer' in settings)persisted.footer=!settings.hide_footer;
}
function saveBars(){
 const header=app.session.el('showHeader').checked,footer=app.session.el('showFooter').checked;
 setBars(header,footer);
 if(document.fullscreenElement)return;
 barsEdited=true;
 const edit=++revision;
 // Keep rapid shortcut toggles in order and restore the last successful write on failure.
 pending=pending.then(async()=>{
  const changes={};
  if(header!==persisted.header)changes.hide_header=!header;
  if(footer!==persisted.footer)changes.hide_footer=!footer;
  if(!Object.keys(changes).length)return;
  try{
   const result=await app.transport.api('ui-settings',changes);
   receiveBars({...changes,...result});
  }catch(error){
   if(edit===revision)displaySavedBars();
   app.transport.message('화면 설정 저장 실패 · '+error.message);
  }
 });
 return pending;
}
return {
get barsEdited(){return barsEdited;}, set barsEdited(value){barsEdited=value;},
get barsBeforeFullscreen(){return barsBeforeFullscreen;}, set barsBeforeFullscreen(value){barsBeforeFullscreen=value;},
setBars,
saveBars,
mount(){
barsEdited = false;
barsBeforeFullscreen = null;
document.addEventListener('fullscreenchange',()=>{
 if(document.fullscreenElement){
  if(!barsBeforeFullscreen)barsBeforeFullscreen={header:app.session.el('showHeader').checked,footer:app.session.el('showFooter').checked};
  setBars(false,false);
 }else if(barsBeforeFullscreen){
  const previous=barsBeforeFullscreen;barsBeforeFullscreen=null;
  setBars(previous.header,previous.footer);
 }
});
app.session.el('showHeader').onchange=saveBars;
app.session.el('showFooter').onchange=saveBars;
app.session.el('restoreHeader').onclick=()=>{app.session.el('showHeader').checked=true;saveBars();};
app.transport.onSettingsChanged(settings=>{
 if(!('hide_header' in settings||'hide_footer' in settings))return;
 barsEdited=true;receiveBars(settings);displaySavedBars();
});
if(!app.session.libraryWindow)app.transport.api('ui-settings',{}).then(settings=>{
 if(!barsEdited){
  receiveBars(settings);displaySavedBars();
 }
 if(!app.panel.panelWidthEdited){
  if(Number.isFinite(settings.card_panel_width)){app.panel.preferredPanelWidth=settings.card_panel_width;app.panel.setPanelWidth(app.panel.preferredPanelWidth);}
  app.panel.setPanelHidden(settings.card_panel_hidden===true,false);
 }
}).catch(error=>app.transport.message('카드 영역 너비 불러오기 실패: '+error.message));
}
};
});
