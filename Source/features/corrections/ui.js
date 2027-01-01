/** correctionUI — dependencies: imports, session, toolbar, translation. */
ReaderApp.define("correctionUI", app => {

return {
mount(){
app.toolbar.setSettingsAction(app.session.el('commonCorrectionsButton'),'공통 교정');
app.toolbar.setSettingsAction(app.session.el('correctionsButton'),'작품 교정');
app.session.el('commonCorrectionsButton').onclick=()=>{const bid=app.translation.translationSetupRequest?.book||app.session.book?.book;if(bid)app.imports.host.postMessage('corrections:common:'+bid);};
app.session.el('correctionsButton').onclick=()=>{const bid=app.translation.translationSetupRequest?.book||app.session.book?.book;if(bid)app.imports.host.postMessage('corrections:'+bid);};
}
};
});
