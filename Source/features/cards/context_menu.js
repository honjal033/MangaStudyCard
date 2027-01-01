/** cardMenu — dependencies: cardApi, cardDocument, cardEditor, menus, pageShift, panel, regions, selection, session, toolbar, translation, viewer. */
ReaderApp.define("cardMenu", app => {
let menuCardPage;
function activateMenuPage(){
 if(!app.session.book||menuCardPage===null||app.session.book.page===menuCardPage)return;
 const ids=[...app.session.selectedCards];
 app.viewer.turn(menuCardPage);
 for(const id of ids)if(app.cardDocument.cards().some(card=>card.id===id))app.session.selectedCards.add(id);
 app.session.active=app.session.contextCard;app.selection.paintSelection();
}

function openCardContext(event,id=null,page=app.session.book?.page){
 const chosen=app.session.selectionKind==='card'?app.selection.visibleCardEntries().filter(item=>app.session.selectedCards.has(item.card.id)):[];
 if(app.session.selectionKind!=='card'){app.session.selectedCards.clear();app.session.active=null;app.session.selectionKind='card';app.selection.paintSelection();}
 if(chosen.length){const target=chosen.find(item=>item.card.id===id)||chosen[0];id=target.card.id;page=target.page;}
 menuCardPage=page;
 app.session.el('cardShift').onclick=()=>app.pageShift.openPageShift(page);
 event.preventDefault();event.stopPropagation();
 if(id&&!app.session.selectedCards.has(id))app.selection.select(id,false);
 app.session.contextCard=id;
 app.session.el('boxContext').hidden=true;
 const menu=app.session.el('cardContext');menu.dataset.origin=event.target.closest('#canvas')?'canvas':'cards';menu.hidden=false;
 if(menu.dataset.origin==='canvas')app.toolbar.setToolbarIcon(app.session.el('contextEdit'),'edit','자막 편집','선택한 자막 편집 · 위치 이동과 서식 조절');else{app.session.el('contextEdit').classList.remove('toolbar-icon');app.session.el('contextEdit').textContent='편집';app.session.el('contextEdit').setAttribute('aria-label','카드 편집');app.session.el('contextEdit').title='카드 내용 편집';}
 app.session.el('contextAddCard').disabled=!app.session.book;
 for(const key of ['contextEdit','contextRegion','contextTranslate','contextDelete'])app.session.el(key).disabled=!id;
 const selectedEntries=app.selection.visibleCardEntries().filter(item=>app.session.selectedCards.has(item.card.id));
 const direct=app.session.el('contextApiRead'),entry=selectedEntries.find(item=>item.card.id===id);
 direct.hidden=direct.disabled=!entry||selectedEntries.length!==1||menu.dataset.origin==='canvas';
 if(!direct.hidden){
  direct.textContent=entry.card.bbox?'박스 AI 판독·번역':'영역 지정 후 AI 판독·번역';
  direct.onclick=()=>app.cardApi.readCard(entry.card,entry.page);
  app.cardApi.prepareMenu(entry.page);
 }
 window.BoxTranslations?.cardMenu(selectedEntries.map(item=>item.card.id));
 app.session.el('mergeCards').disabled=!id||!app.cardEditor.canMergeCards(selectedEntries.map(item=>item.card.id));
 app.session.el('contextDelete').querySelector('span').textContent=id&&app.session.selectedCards.size>1?'선택 삭제 ('+app.session.selectedCards.size+')':'삭제';
 app.menus.compactMenuSeparators(menu);
 const r=menu.getBoundingClientRect();
 menu.style.left=Math.max(0,Math.min(event.clientX,innerWidth-r.width-4))+'px';
 menu.style.top=Math.max(0,Math.min(event.clientY,innerHeight-r.height-4))+'px';
 app.session.el(id?'contextEdit':'contextAddCard').focus({preventScroll:true});
}
return {
get menuCardPage(){return menuCardPage;}, set menuCardPage(value){menuCardPage=value;},
activateMenuPage,
openCardContext,
initializeState(){
menuCardPage = null;
app.session.el('cardPanel').oncontextmenu=event=>openCardContext(event);
},
bindMenu(){
app.session.el('contextEdit').onclick=()=>{
 app.session.el('cardContext').hidden=true;
 if(app.session.el('cardContext').dataset.origin==='canvas'){window.BoxTranslations.startEdit([...app.session.selectedCards]);return;}
 const card=app.session.book?.cards[menuCardPage]?.find(item=>item.id===app.session.contextCard);
 if(card)app.cardEditor.edit(card,menuCardPage);
};
app.session.el('contextRegion').onclick=()=>{app.session.el('cardContext').hidden=true;app.regions.startCardRegion(app.session.contextCard);};
app.session.el('contextTranslate').onclick=()=>{app.session.el('cardContext').hidden=true;if(app.session.selectedCards.size)app.translation.startTranslation('cards');};
app.session.el('contextDelete').onclick=()=>{app.session.el('cardContext').hidden=true;app.selection.deleteSelectedCards();};
app.session.el('cardContext').onkeydown=e=>{
 if(!['Escape','ArrowDown','ArrowUp','Home','End','Delete'].includes(e.key))return;
 e.preventDefault();e.stopPropagation();
 if(e.key==='Escape'){app.session.el('cardContext').hidden=true;return;}
 if(e.key==='Delete'){app.session.el('contextDelete').click();return;}
 const items=[...app.session.el('cardContext').querySelectorAll('button:not(:disabled)')];
 const i=items.indexOf(document.activeElement);
 const next=e.key==='Home'?0:e.key==='End'?items.length-1:(i+(e.key==='ArrowUp'?-1:1)+items.length)%items.length;
 items[next].focus();
};
window.addEventListener('blur',()=>app.session.el('cardContext').hidden=true);
window.addEventListener('resize',()=>app.session.el('cardContext').hidden=true);
app.panel.cardPanel.addEventListener('wheel',()=>app.session.el('cardContext').hidden=true);
app.session.el('mergeCards').onclick=()=>{
 app.session.el('cardContext').hidden=true;
 return app.cardEditor.mergeCards([...app.session.selectedCards]);
};
document.addEventListener('pointerdown',e=>{if(!e.target.closest('#cardContext'))app.session.el('cardContext').hidden=true;});
}
};
});
