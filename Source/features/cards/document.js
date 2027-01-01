/** cardDocument — dependencies: session, transport, viewer. */
ReaderApp.define("cardDocument", app => {
const failedPages=new Map();
function savePage(data){
 const key=JSON.stringify([data.book,data.card_page,data.language_revision]);
 const saving=app.session.pending.then(()=>app.transport.api('save',data));
 app.session.pending=saving.then(()=>{failedPages.delete(key);},error=>{
  failedPages.set(key,{data,error});
  app.transport.message('저장 실패 · '+error.message);
 });
 return saving;
}
function save(cardPage=app.session.book.page){
 const book=app.session.book;
 if(book.previewBook){app.transport.message('자막 임시 보기에서는 변경 사항이 저장되지 않습니다.');return Promise.resolve();}
 return savePage(structuredClone({book:book.book,page:book.page,card_page:cardPage,mode:book.mode,language_revision:book.language_revision,cards:book.cards[cardPage]||[]}));
}
async function checkFailedSaves(retry,book){
 await app.session.pending;
 for(const {data,error} of failedPages.values()){
  if(book&&data.book!==book)continue;
  if(!retry)throw error;
  await savePage(data);
 }
}
function failedDrafts(){
 return Array.from(failedPages.values(),({data})=>{
  const cards=data.cards.map(card=>app.session.fields.map(field=>card[field]).filter(Boolean).join('\n'));
  return [String(data.card_page+1)+'쪽',...cards].join('\n\n');
 });
}
function replaceCards(updated){
 const refs=app.session.book.refs;
 if(updated.refs && refs && (refs.length!==updated.refs.length || refs.some((ref,i)=>ref!==updated.refs[i]))){
  // A reconnected subtitle can also move the current image and its page number.
  app.session.book=updated;
  app.viewer.show();
 }
 app.session.book.cards=updated.cards;
 if('ai_resume' in updated)app.session.book.ai_resume=updated.ai_resume;
 window.CardLanguages?.adopt(updated);
}

function cards(page=app.session.book.page){return app.session.book.cards[page]??=[]}
return {
save,
checkFailedSaves,
failedDrafts,
replaceCards,
cards
};
});
