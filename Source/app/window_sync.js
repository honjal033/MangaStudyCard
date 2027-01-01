/** sync — dependencies: batch, boxes, cardDocument, cardRender, imports, library, pageAlignment, pan, regions, selection, session, translation, transport, viewer. */
ReaderApp.define("sync", app => {
let readerUpdates, refreshingCards, batchRefreshBusy, lastBatchStamp;
function canRefreshCards(){
 return !app.session.el('editor').open&&!app.regions.regionEnabled&&!app.boxes.boxAdjust&&!app.session.drag&&!window.ReaderMarquee?.active&&!window.BoxTranslations?.editing&&!app.pan.panCanvas.classList.contains('panning');
}
async function refreshReaderCards(){
 if(!app.session.book||app.session.book.previewBook||refreshingCards||!canRefreshCards())return;
 refreshingCards=true;
 const id=app.session.book.book;
 try{
  await app.session.pending;
  const updated=await app.transport.api('load',{book:id});
  if(app.session.book?.book===id&&canRefreshCards()){
   app.cardDocument.replaceCards(updated);app.cardRender.render();
  }
 }catch(error){app.transport.message(error.message);}
 finally{refreshingCards=false;}
}
async function openLibraryTarget(id,page){
 await app.session.pending;
 const target=await app.transport.api('load',{book:id,offer_alignment:true,...(page!==undefined?{bookmark_page:Number(page)}:{})});
 if(target.alignment_book){
  await app.pageAlignment.open(null,target.alignment_book,()=>openLibraryTarget(id,page));
  return;
 }
 app.session.book=target;app.viewer.show();
}
return {
get readerUpdates(){return readerUpdates;}, set readerUpdates(value){readerUpdates=value;},
get refreshingCards(){return refreshingCards;}, set refreshingCards(value){refreshingCards=value;},
refreshReaderCards,
get batchRefreshBusy(){return batchRefreshBusy;}, set batchRefreshBusy(value){batchRefreshBusy=value;},
get lastBatchStamp(){return lastBatchStamp;}, set lastBatchStamp(value){lastBatchStamp=value;},
mount(){
readerUpdates = new BroadcastChannel('manga-reader-updates');
refreshingCards = false;
readerUpdates.onmessage=event=>{
 if(app.session.book&&event.data.deleted?.includes(app.session.book.book)){
  app.session.editing=null;app.session.el('editor').close();app.selection.select(null,false);app.session.book=null;
  for(const id of ['right','boxes'])app.session.el(id).replaceChildren();
  app.session.el('sheet').hidden=true;app.session.el('empty').hidden=false;app.session.el('title').textContent='책 열기';app.session.el('counter').textContent='0 / 0';app.session.el('pageFilename').textContent='';app.library.showLibrary();
 }else refreshReaderCards();
};
if(!app.session.libraryWindow)window.addEventListener('focus',refreshReaderCards);
batchRefreshBusy = false;
lastBatchStamp = '';
setInterval(async()=>{
 if(document.hidden||batchRefreshBusy)return;
 batchRefreshBusy=true;
 try{
  const state=await app.transport.api('batch-status',{});
  app.session.el('batchResume').hidden=!state.total;
  app.session.el('batchResume').textContent=state.running?'작업 진행 중 · '+state.completed+'/'+state.total+' · 진행 상황 열기':'작업 완료 · 결과 확인';
  if(state.total&&!state.running&&app.translation.lastBatchReview!==state.id&&!app.session.batchPolling&&document.hasFocus()&&!document.querySelector('dialog[open]')){
   const jobs=await app.batch.pendingBatchReviews(state);
   if(jobs.length)await app.batch.watchBatch(state);
   else app.translation.lastBatchReview=state.id;
  }
  const stamp=JSON.stringify([state.id,state.running,state.completed,state.message]);
  if(stamp!==lastBatchStamp){lastBatchStamp=stamp;if(state.total>0)await refreshReaderCards();}
 }catch{}finally{batchRefreshBusy=false;}
},2000);
app.imports.host.addEventListener('message',async event=>{
 try{
  if(event.data.loadBook){
    if(document.querySelector('dialog[open]')){app.transport.message('열려 있는 작업 창을 마친 뒤 목록에서 책을 선택해 주세요.');return;}
    const [id,page]=event.data.loadBook.split('@');
    await openLibraryTarget(id,page);
  }
  if(event.data.refreshLibrary){
    app.viewer.volumeListBook=null;if(app.session.book)app.viewer.updateVolumeButtons(app.session.book.book);
    await app.session.pending;
    if(app.session.book){
      try{
        const book=app.session.book;
        const updated=await app.transport.api('load',{book:book.book});
        if(app.session.book!==book)return;
        for(const key of ['title','series','volume','source'])app.session.book[key]=updated[key];
        if(canRefreshCards()){app.cardDocument.replaceCards(updated);app.cardRender.render();}
        app.viewer.updateReaderHeading();
      }catch{
        app.session.editing=null;app.session.el('editor').close();app.selection.select(null,false);app.session.book=null;
        for(const id of ['right','boxes'])app.session.el(id).replaceChildren();
        app.session.el('sheet').hidden=true;app.session.el('empty').hidden=false;app.session.el('title').textContent='책 열기';
        app.session.el('counter').textContent='0 / 0';app.session.el('pageFilename').textContent='';app.library.showLibrary();
      }
    }else app.library.showLibrary();
  }
 }catch(error){app.transport.message(error.message);}
});
if(app.session.libraryWindow){document.body.classList.add('library-window');window.addEventListener('focus',()=>{if(!document.querySelector('dialog[open]'))app.library.showLibrary();});}
app.library.showLibrary();
}
};
});
