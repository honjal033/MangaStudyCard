/** chrome — dependencies: panel, session, transport, viewer. */
ReaderApp.define("chrome", app => {
let barsEdited, barsBeforeFullscreen;
function setBars(header,footer){
 document.body.classList.toggle('hide-header',!header);document.body.classList.toggle('hide-footer',!footer);
 app.session.el('showHeader').checked=header;app.session.el('showFooter').checked=footer;
 requestAnimationFrame(()=>{if(app.session.book)app.viewer.size();});
}

function saveBars(){
 barsEdited=true;setBars(app.session.el('showHeader').checked,app.session.el('showFooter').checked);
 if(document.fullscreenElement)return;
 app.transport.api('ui-settings',{hide_header:!app.session.el('showHeader').checked,hide_footer:!app.session.el('showFooter').checked}).catch(error=>app.transport.message(error.message));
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
if(!app.session.libraryWindow)app.transport.api('ui-settings',{}).then(settings=>{
 if(!barsEdited){
  if(document.fullscreenElement){barsBeforeFullscreen={header:!settings.hide_header,footer:!settings.hide_footer};setBars(false,false);}
  else setBars(!settings.hide_header,!settings.hide_footer);
 }
 if(!app.panel.panelWidthEdited){
  if(Number.isFinite(settings.card_panel_width)){app.panel.preferredPanelWidth=settings.card_panel_width;app.panel.setPanelWidth(app.panel.preferredPanelWidth);}
  app.panel.setPanelHidden(settings.card_panel_hidden===true,false);
 }
}).catch(error=>app.transport.message('카드 영역 너비 불러오기 실패: '+error.message));
}
};
});
