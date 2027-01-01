/** cardFiles — dependencies: cardDocument, cardRender, imports, inlineEditor, regions, session, subtitleState, sync, transport. */
ReaderApp.define("cardFiles", app => {
async function showCardPath(){
  const bid=app.session.book?.book;app.session.el('btImport').disabled=!bid;app.session.el('btExport').disabled=!bid;
  if(!bid){app.session.el('btCardPath').textContent='만화를 연 뒤 카드 파일을 연결할 수 있습니다.';app.session.el('btAutomatic').hidden=true;return null;}
  const result=await app.transport.api('card-file-info',{book:bid});
  const label=result.manual?'직접 연결':result.edit_copy?'편집본':result.exists?'자동 연결':'기본 저장 위치';
  const destination=result.save_path&&result.save_path!==result.path?' · 편집 시 저장 위치 · '+result.save_path:'';
  app.session.el('btCardPath').textContent=label+' · '+result.path+destination;
  const reset=app.session.el('btAutomatic');
  reset.hidden=!(result.manual||result.edit_copy||result.chosen);
  reset.textContent=result.chosen&&!result.manual?'자막 다시 선택':'자동 연결로 되돌리기';
  return result;
 }

async function pickCardFile(action){
  try{if(!app.session.book)return;app.subtitleState.flushAutoSave();await app.inlineEditor.saveInline();await app.subtitleState.operations;await app.session.pending;const info=await showCardPath();
   app.imports.host.postMessage('card-pick:'+JSON.stringify({action,book:app.session.book.book,path:info.save_path||info.path}));
  }catch(e){app.subtitleState.status(e.message);}
 }
async function applyCardFile(file){
  const current=()=>file.book===app.session.book?.book;
  const opening=file.action==='open';
  if(!current())throw Error('열려 있는 작품이 변경되었습니다. 카드 파일을 다시 선택해 주세요.');
  if(opening&&app.session.el('editor').open)throw Error('카드 편집을 마친 뒤 자막 카드 파일을 적용해 주세요.');
  await window.BoxTranslations.flush();
  await app.cardDocument.checkFailedSaves(false,file.book);
  await app.subtitleState.checkFailedSaves(false,file.book);
  if(!current())throw Error('열려 있는 작품이 변경되었습니다. 카드 파일을 다시 선택해 주세요.');
  await app.transport.api(opening?'card-file-link':'card-file-save-as',{book:file.book,path:file.path});
  app.sync.readerUpdates.postMessage({changed:true});app.subtitleState.updates.postMessage({all:true});
  if(!current())return;
  let message='저장하고 연결했습니다.';
  if(opening){
   window.BoxTranslations.endEdit();app.regions.stopRegion();
   const updated=await app.transport.api('load',{book:file.book});
   if(!current())return;
   app.cardDocument.replaceCards(updated);
   app.session.selectedCards.clear();app.session.active=app.session.selectionAnchor=null;
   app.cardRender.render();
   const count=Object.values(updated.cards).reduce((total,cards)=>total+cards.length,0);
   message=count?'자막 카드 '+count+'개를 적용했습니다.':'자막 파일을 연결했습니다. 이 파일에 저장된 카드는 0개입니다.';
  }
  await app.subtitleState.fetchState(true);
  if(!current())return;
  await showCardPath();
  if(current()){app.subtitleState.status(message);app.transport.message(message);}
 }
return {
showCardPath,
pickCardFile,
applyCardFile,
mount(){
app.session.el('btExport').onclick=()=>pickCardFile('save_as');
app.session.el('btImport').onclick=()=>pickCardFile('open');
app.session.el('btAutomatic').onclick=async()=>{try{
  if(!app.session.book)return;app.subtitleState.flushAutoSave();await app.inlineEditor.saveInline();await app.subtitleState.operations;await app.session.pending;
  await app.transport.api('card-file-auto',{book:app.session.book.book});await app.sync.refreshReaderCards();await app.subtitleState.fetchState(true);await showCardPath();
  app.sync.readerUpdates.postMessage({changed:true});app.subtitleState.updates.postMessage({all:true});app.subtitleState.status('자막 자동 연결로 돌아왔습니다.');
 }catch(e){app.subtitleState.status(e.message);}};
app.imports.host.addEventListener('message',async event=>{
  const file=event.data.cardFile;if(!file)return;
  try{await applyCardFile(file);}catch(e){app.subtitleState.status(e.message);}
 });
app.subtitleState.updates.onmessage=()=>app.subtitleState.fetchState(true).catch(e=>app.transport.message(e.message));
}
};
});
