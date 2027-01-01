/** batch — dependencies: aiWorkflow, imports, library, session, sync, translation, transport. */
ReaderApp.define("batch", app => {
function showBatchScreen(running){
 app.session.el('batchHeading').textContent=running?'작업 진행 상황':'작업 결과';
 app.session.el('batchClose').textContent=running?'접기 · 작업 계속':'닫기';
 app.session.el('batchRunningHelp').hidden=!running;app.session.el('batchStop').hidden=!running;
}

async function pendingBatchReviews(state){
 const jobs=[];
 for(const target of state.review_jobs||[]){
  const items=await app.transport.api('translation-proposals',{book:target.book});
  if(items.some(item=>item.job===target.job))jobs.push(target);
 }
 return jobs;
}

async function watchBatch(state){
 if(state?.running){app.session.el('batchDialog').close();app.imports.host.postMessage('progress-batch');}
 else if(!app.session.el('batchDialog').open)app.session.el('batchDialog').showModal();
 if(app.session.batchPolling)return;app.session.batchPolling=true;
 try{
  do{
   state=state||await app.transport.api('batch-status',{});
   showBatchScreen(state.running);
   app.session.el('batchMessage').textContent=state.message+' · '+state.completed+'/'+state.total+'건';
   app.session.el('batchProgress').max=Math.max(1,state.total);app.session.el('batchProgress').value=state.completed;
   app.session.el('batchErrors').textContent=state.errors.join('\n');app.session.el('batchStop').disabled=!state.running;
   app.session.el('batchSelection').textContent='작업 대상 '+state.books+'권';
   if(!state.running){
    app.sync.readerUpdates.postMessage({changed:true});await app.sync.refreshReaderCards();
    const jobs=await pendingBatchReviews(state);
    app.session.el('batchReview').hidden=!jobs.length;
    app.session.el('batchReview').onclick=()=>app.translation.showTranslationReview(null,jobs);
    if(jobs.length&&app.translation.lastBatchReview!==state.id){app.translation.lastBatchReview=state.id;await app.translation.showTranslationReview(null,jobs);}
    break;
   }
   if(!app.session.el('batchDialog').open)break;
   await new Promise(r=>setTimeout(r,700));state=null;
  }while(true);
 }catch(error){app.session.el('batchMessage').textContent=error.message;}
 finally{app.session.batchPolling=false;}
}

async function configureBatch(){
 app.session.el('libraryMenu').hidden=true;
 if(app.session.batchStarting)return;
 app.session.batchStarting=true;
 try{
  const state=await app.transport.api('batch-status',{});
  if(state.running){await watchBatch(state);return;}
   const ids=await app.library.selectedBookIds();if(!ids.length)return;
  const books=await app.transport.api('batch-options',{books:ids});
  app.aiWorkflow.openBooks(books);
 }catch(error){app.session.el('libraryImportStatus').textContent=error.message;}
 finally{app.session.batchStarting=false;}
}
return {
showBatchScreen,
pendingBatchReviews,
watchBatch,
configureBatch,
initializeState(){
app.session.el('batchResume').onclick=async()=>{try{await watchBatch(await app.transport.api('batch-status',{}));}catch(error){app.transport.message(error.message);}};
},
bindActions(){
app.session.el('batchTranslate').onclick=configureBatch;
app.session.el('batchStop').onclick=async()=>{try{app.session.el('batchStop').disabled=true;await app.transport.api('batch-cancel',{});}catch(e){app.session.el('batchMessage').textContent=e.message;}};
app.session.el('batchClose').onclick=()=>{app.session.el('batchDialog').close();app.library.showLibrary();};
}
};
});
