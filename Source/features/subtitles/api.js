/** subtitlePublic — dependencies: arrangement, colorMode, hover, inlineEditor, restoreSubtitle, session, subtitleContext, subtitleEditor, subtitleLayout, subtitleRender, subtitleState. */
ReaderApp.define("subtitlePublic", app => {
let observer;

return {
get observer(){return observer;}, set observer(value){observer=value;},
mount(){
observer = new ResizeObserver(app.subtitleRender.layout);
for(const id of ['boxes','secondBoxes'])observer.observe(app.session.el(id));
window.BoxTranslations = {refresh: app.subtitleRender.refresh,layout: app.subtitleRender.layout,menu: app.subtitleContext.menu,cardMenu: app.restoreSubtitle.cardMenu,hitTarget: app.hover.hitTarget,cardEditorOpened: app.arrangement.cardEditorOpened,startEdit: app.subtitleEditor.startEdit,endEdit: app.subtitleEditor.endEdit,selectionChanged:app.subtitleEditor.paintEdit,get pickingColor(){return app.colorMode.colorPicking;},get editing(){return app.subtitleEditor.editing||!!app.inlineEditor.inlineSession;},async flush(){app.subtitleState.flushAutoSave();await app.inlineEditor.saveInline();return app.subtitleState.operations;},reload:async()=>{await app.subtitleState.fetchState(true);if(app.subtitleEditor.editing)app.subtitleEditor.syncLocal();app.subtitleRender.layout();},fontsChanged(){app.subtitleLayout.layoutCache.clear();app.subtitleRender.layout();}};
document.fonts.addEventListener('loadingdone',()=>window.BoxTranslations.fontsChanged());
window.BoxTranslations.refresh();
}
};
});
