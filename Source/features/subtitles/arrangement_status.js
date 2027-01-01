/** arrangement — dependencies: session, subtitleEditor, subtitleLayout, subtitleRender, subtitleState, transport. */
ReaderApp.define("arrangement", app => {
let layoutStatusCard;
function arrangementIsCustom(card){
  const style=app.subtitleEditor.effectiveStyle(card),korean=app.subtitleLayout.hasLanguageRules(style.arrangement_language);
  const ignored=new Set(['layout_bind_single','layout_avoid_orphans',...(!korean?['horizontal_short_adjustments','layout_box_ratio','horizontal_diamond','horizontal_merge_short','horizontal_lift_pairs','vertical_taper','vertical_short_start']:[])]);
  return app.subtitleLayout.validManual(style.manual_layout,card[app.subtitleState.state.style.field||'translation']||'',app.subtitleState.state.style.field||'translation')||!!style.offset_x||!!style.offset_y||Object.entries(app.subtitleLayout.defaultArrangement).some(([key,value])=>!ignored.has(key)&&(style[key]??value)!==value);
 }

function syncCardArrangement(){
  const row=app.session.el('cardArrangement'),card=app.subtitleRender.currentCard(layoutStatusCard);if(!row)return;
  const ready=app.subtitleState.state&&app.subtitleState.loadedBook===app.session.book?.book&&card;row.hidden=!card;
  const custom=ready&&arrangementIsCustom(card);app.session.el('cardArrangementState').textContent=ready?(custom?'사용자 정의':'기본'):'불러오는 중…';row.dataset.custom=String(!!custom);app.session.el('cardArrangementReset').hidden=!custom;
 }

function cardEditorOpened(card){layoutStatusCard=card.id;syncCardArrangement();app.subtitleState.fetchState().then(syncCardArrangement).catch(e=>app.transport.message(e.message));}
return {
get layoutStatusCard(){return layoutStatusCard;}, set layoutStatusCard(value){layoutStatusCard=value;},
arrangementIsCustom,
syncCardArrangement,
cardEditorOpened,
mount(){
layoutStatusCard = null;
app.session.el('cardArrangementReset').onclick=async()=>{
  const id=layoutStatusCard,bid=app.session.book?.book;if(!id)return;
  const result=await app.subtitleState.mutate({action:'edit_styles',scope:'cards',cards:[id],reset_layout:true});
  if(result&&app.session.book?.book===bid){if(app.subtitleEditor.editing&&app.subtitleEditor.editChosen.has(id))app.subtitleEditor.syncLocal();syncCardArrangement();}
 };
}
};
});
