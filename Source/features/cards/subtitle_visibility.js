/** restoreSubtitle — dependencies: session, subtitleRender, subtitleState, toolbar. */
ReaderApp.define("restoreSubtitle", app => {
let cardShowBalloon, restoreBalloonIds, restoreBalloonBook;
function cardMenu(ids){
  if(ids){restoreBalloonIds=[...ids];restoreBalloonBook=app.session.book?.book;}
  const available=app.subtitleState.state&&app.subtitleState.loadedBook===app.session.book?.book&&restoreBalloonBook===app.session.book?.book;
  const hidden=available?restoreBalloonIds.filter(id=>app.subtitleRender.currentCard(id)&&!app.subtitleState.visible(app.subtitleState.state,id)):[];
  cardShowBalloon.hidden=!hidden.length;
  app.toolbar.setToolbarIcon(cardShowBalloon,'showBalloon','자막 다시 표시',hidden.length>1?'숨겨진 자막 '+hidden.length+'개 다시 표시':'숨겨진 자막 다시 표시');
 }
return {
get cardShowBalloon(){return cardShowBalloon;}, set cardShowBalloon(value){cardShowBalloon=value;},
get restoreBalloonIds(){return restoreBalloonIds;}, set restoreBalloonIds(value){restoreBalloonIds=value;},
get restoreBalloonBook(){return restoreBalloonBook;}, set restoreBalloonBook(value){restoreBalloonBook=value;},
cardMenu,
mount(){
cardShowBalloon = document.createElement('button');
cardShowBalloon.id='cardShowBalloon';
cardShowBalloon.type='button';
cardShowBalloon.hidden=true;
cardShowBalloon.setAttribute('role','menuitem');
app.session.el('contextEdit').after(cardShowBalloon);
restoreBalloonIds = [];
restoreBalloonBook = null;
cardShowBalloon.onclick=async()=>{
  if(restoreBalloonBook!==app.session.book?.book||!app.subtitleState.state)return;
  const ids=restoreBalloonIds.filter(id=>app.subtitleRender.currentCard(id)&&!app.subtitleState.visible(app.subtitleState.state,id));
  app.session.el('cardContext').hidden=true;if(!ids.length)return;
  await app.subtitleState.mutate({action:'visibility',cards:ids,visible:true});
 };
}
};
});
