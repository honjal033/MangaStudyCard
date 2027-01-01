/** Native X and keyboard exit share one save-and-close boundary. */
ReaderApp.define("lifecycle", app => {
let closing=null;
let dialog;
function requestClose(retry=false,update=false){
 if(closing)return closing;
 if(dialog.open){app.imports.host.postMessage('close-failed');return;}
 closing=Promise.resolve().then(async()=>{
  let cardError;
  try{await app.cardEditor.saveEditingCard(false);}catch(error){cardError=error;}
  await window.BoxTranslations?.flush();
  if(cardError)throw cardError;
  await app.cardDocument.checkFailedSaves(retry);
  await app.subtitleState.checkFailedSaves(retry);
  const action=await app.updates.closeAction(update);
  if(action)app.imports.host.postMessage(action);
 }).catch(error=>{
  app.session.el('closeSaveReason').textContent=error.message;
  const draft=[...app.cardDocument.failedDrafts(),...app.subtitleState.failedDrafts()].join('\n\n');
  app.session.el('closeDraftLabel').hidden=!draft;
  app.session.el('closeDraftText').value=draft;
  app.transport.message('종료 전 저장 실패 · '+error.message);
  app.transport.reportClientError('Close failed: '+error.message);
  app.imports.host.postMessage('close-failed');
  dialog.showModal();
 }).finally(()=>{closing=null;});
 return closing;
}
function mount(){
 dialog=app.session.el('closeSaveDialog');
 app.session.el('retryCloseSave').onclick=()=>{dialog.close();return requestClose(true);};
 app.session.el('exitWithoutSaving').onclick=()=>{dialog.close();app.imports.host.postMessage('close');};
 app.session.el('continueEditing').onclick=()=>dialog.close();
}
return {requestClose,mount};
});
