/** bookmarks — dependencies: imports, library, session, transport, viewer. */
ReaderApp.define("bookmarks", app => {
let bookmarkPage;
async function showBookmarks(){
 app.session.el('boxContext').hidden=true;
 const dialog=app.session.el('bookmarksDialog'),rows=app.session.el('bookmarkRows');
 if(!dialog.open)dialog.showModal();
 try{
  const items=await app.transport.api('bookmarks',{});
  rows.replaceChildren();
  if(!items.length)rows.textContent='저장한 책갈피가 없습니다.';
  for(const item of items){
   const row=document.createElement('div'),open=document.createElement('button'),remove=document.createElement('button');
   open.textContent=item.title+' · '+(item.page+1)+'페이지';remove.textContent='삭제';
   open.onclick=async()=>{
    try{
     if(app.session.libraryWindow){app.imports.host.postMessage('load:'+item.book+'@'+item.page);dialog.close();return;}
     await app.session.pending;const target=await app.transport.api('load',{book:item.book,bookmark_page:item.page});
     app.session.book=target;dialog.close();app.viewer.show();
    }catch(error){alert(error.message);}
   };
   remove.onclick=async()=>{try{await app.transport.api('bookmark-remove',item);await showBookmarks();}catch(error){alert(error.message);}};
   row.append(open,remove);rows.append(row);
  }
 }catch(error){rows.textContent=error.message;}
}

async function prepareBookmark(){
 const form=app.session.el('bookmarkForm'),select=app.session.el('bookmarkBook'),number=app.session.el('bookmarkNumber');
 try{
  const selectedRow=app.session.librarySelected.size===1&&!app.session.el('libraryDialog').hidden?
   app.session.el('libraryList').querySelector('.library-selected[data-library-book]'):null;
  let selected;
  if(selectedRow&&selectedRow.dataset.kind!=='folder')[selected]=await app.library.selectedBookIds();
  const entries=await app.transport.api('library',{});
  if(!entries.length){app.session.el('bookmarkRows').textContent='작품을 먼저 추가해 주세요.';return;}
  select.replaceChildren(...entries.map(entry=>new Option(entry.title,entry.book)));
  select.value=(entries.find(entry=>entry.book===(selected||app.session.book?.book))||entries[0]).book;
  select.onchange=()=>{
   const entry=entries.find(item=>item.book===select.value);
   number.max=entry.total_pages;
   number.value=entry.book===app.session.book?.book?app.session.book.page+1:entry.page;
  };
  select.onchange();form.hidden=false;number.focus();number.select();
 }catch(error){alert(error.message);}
}
return {
get bookmarkPage(){return bookmarkPage;}, set bookmarkPage(value){bookmarkPage=value;},
showBookmarks,
prepareBookmark,
mount(){
bookmarkPage = 0;
app.session.el('bookmarkList').onclick=app.session.el('libraryBookmarks').onclick=showBookmarks;
app.session.el('newBookmark').onclick=prepareBookmark;
app.session.el('refreshLibrary').onclick=app.library.refreshLibrary;
app.session.el('bookmarksDialog').addEventListener('close',()=>app.session.el('bookmarkForm').hidden=true);
app.session.el('bookmarkForm').onsubmit=async event=>{
 event.preventDefault();
 try{
  const id=app.session.el('bookmarkBook').value;
  await app.session.pending;
  await app.transport.api('bookmark-add',{book:id,page:app.session.el('bookmarkNumber').valueAsNumber-1,...(id===app.session.book?.book?{view:app.viewer.currentView()}:{})});
  app.session.el('bookmarkForm').hidden=true;await showBookmarks();
 }catch(error){alert(error.message);}
};
app.session.el('closeBookmarks').onclick=()=>app.session.el('bookmarksDialog').close();
app.session.el('bookmarkAdd').onclick=async()=>{
 if(!app.session.book){await showBookmarks();await prepareBookmark();return;}
 app.session.el('boxContext').hidden=true;
 try{const args={book:app.session.book.book,page:bookmarkPage,view:app.viewer.currentView()};await app.session.pending;await app.transport.api('bookmark-add',args);app.transport.message((bookmarkPage+1)+'페이지 책갈피 저장');}catch(error){alert(error.message);}
};
}
};
});
