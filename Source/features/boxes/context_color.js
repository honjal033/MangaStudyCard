/** boxColor — dependencies: eyedropper, session, subtitleRender, toolbar. */
ReaderApp.define("boxColor", app => {
let boxColorIds, boxColorBook, boxEyedropper;

return {
get boxColorIds(){return boxColorIds;}, set boxColorIds(value){boxColorIds=value;},
get boxColorBook(){return boxColorBook;}, set boxColorBook(value){boxColorBook=value;},
get boxEyedropper(){return boxEyedropper;}, set boxEyedropper(value){boxEyedropper=value;},
mount(){
boxColorIds = [];
boxColorBook = null;
boxEyedropper = document.createElement('button');
boxEyedropper.id='boxEyedropper';
boxEyedropper.type='button';
boxEyedropper.hidden=true;
boxEyedropper.setAttribute('role','menuitem');
app.toolbar.setToolbarIcon(boxEyedropper,'eyedropper','박스 색 스포이드','페이지에서 원하는 색을 왼쪽 클릭해 선택한 박스에 바로 적용 · Esc 또는 우클릭으로 취소');
app.session.el('boxMove').after(boxEyedropper);
boxEyedropper.onclick=()=>{if(boxColorBook!==app.session.book?.book)return;const ids=boxColorIds.filter(id=>app.subtitleRender.currentCard(id)?.bbox);if(!ids.length)return;return app.eyedropper.chooseBoxColor({scope:'cards',cards:ids},boxColorBook,false,true);};
}
};
});
