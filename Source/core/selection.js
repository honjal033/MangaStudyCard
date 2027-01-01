/** selection — dependencies: cardDocument, cardRender, panel, session, viewer. */
ReaderApp.define("selection", app => {
let previewHost;
function linkedNode(target){return target?.closest?.('.card[data-card],.box[data-card]');}

function previewLink(node){
 for(const old of previewHost.querySelectorAll('.link-preview'))old.classList.remove('link-preview');
 if(!node)return;
 const id=CSS.escape(node.dataset.card);
 for(const match of previewHost.querySelectorAll('[data-card="'+id+'"]'))match.classList.add('link-preview');
}

function paintLinkedCardSelection(ids=app.session.selectedCards,kind=app.session.selectionKind,primary=app.session.active,preview=window.ReaderMarquee?.active===true){
 const linked=kind!=='card';
 for(const card of app.session.el('cardPanel').querySelectorAll('.card[data-card]')){
  const chosen=ids.has(card.dataset.card);
  card.classList.toggle('active',!preview&&(linked?chosen:card.dataset.card===primary));
  card.classList.toggle('selected',!linked&&chosen);
  card.classList.toggle('linked-selected',linked&&chosen&&!preview);
  card.classList.toggle('linked-preview',linked&&chosen&&preview);
  card.style.setProperty('--linked-selection-color',kind==='box'?'#5ed9f4':'#d9a3ff');
 }
}

const selectionNames={box:'박스',card:'카드',balloon:'자막'};
function paintSelectionStatus(){
 const count=app.session.selectedCards.size,kind=app.session.selectionKind;
 const status=app.session.el('selectionStatus');
 if(!count){
  if(status.hidden)return;
  status.hidden=true;
  status.textContent='';
  delete document.body.dataset.selectionKind;
  return;
 }
 const label=selectionNames[kind]+' 선택 중 · '+count+'개';
 if(status.textContent===label)return;
 document.body.dataset.selectionKind=kind;
 status.textContent=label;
 status.title='만화 화면을 우클릭하면 선택한 '+selectionNames[kind]+' 메뉴가 열립니다.';
 status.hidden=false;
}

function paintSelection(){
 const valid=new Set(app.session.book?[...app.cardDocument.cards(),...(app.viewer.hasSecondPage()?app.session.book.cards[app.session.book.page+1]||[]:[])].map(c=>c.id):[]);
 for(const id of app.session.selectedCards)if(!valid.has(id))app.session.selectedCards.delete(id);
 paintSelectionStatus();
 document.querySelectorAll('[data-card]').forEach(e=>{
   const sameKind=app.session.selectionKind==='card'?e.classList.contains('card'):app.session.selectionKind==='box'?e.classList.contains('box'):false;
   e.classList.toggle('active',(e.classList.contains('card')||sameKind)&&e.dataset.card===app.session.active);
   e.classList.toggle('selected',sameKind&&app.session.selectedCards.has(e.dataset.card));
 });
 paintLinkedCardSelection();
 window.BoxTranslations?.selectionChanged();
}

function select(id,scroll,add=false,kind='card'){
 if(kind!==app.session.selectionKind)add=false;app.session.selectionKind=kind;
 app.session.selectionAnchor=id;app.session.active=id;
 if(!add)app.session.selectedCards.clear();
 if(id){if(add&&app.session.selectedCards.has(id))app.session.selectedCards.delete(id);else app.session.selectedCards.add(id);}
 if(id&&!app.session.selectedCards.has(id))app.session.active=[...app.session.selectedCards].at(-1)||null;
 paintSelection();
 if(!app.session.selectedCards.has(id))return;
 ensureActiveCardVisible(id);
}

function ensureActiveCardVisible(id){
 const card=[...app.panel.cardPanel.querySelectorAll('.card')].find(node=>node.dataset.card===id);if(!card)return;
 if(app.panel.panelHidden)return;
 const bounds=card.getBoundingClientRect(),top=app.panel.cardPanel.getBoundingClientRect().top+app.panel.cardPanel.clientTop,bottom=top+app.panel.cardPanel.clientHeight;
 if(bounds.top>=top&&bounds.bottom<=bottom)return;
 if(bounds.height>app.panel.cardPanel.clientHeight||bounds.top<top)app.panel.cardPanel.scrollTop+=bounds.top-top;
 else app.panel.cardPanel.scrollTop+=bounds.bottom-bottom;
}

function visibleCardEntries(){
 if(!app.session.book)return [];
 return (app.viewer.hasSecondPage()?[app.session.book.page,app.session.book.page+1]:[app.session.book.page]).flatMap(page=>[...(app.session.book.cards[page]||[])].sort((a,b)=>(a.order??a.rank??0)-(b.order??b.rank??0)).map(card=>({card,page})));
}

function selectPointerCard(id,scroll,event){
 const kind=event.target.closest('#canvas')?(window.BoxTranslations?.hitTarget(event.target,event.clientX,event.clientY)?.scope==='balloon'?'balloon':'box'):'card';
 if(kind!==app.session.selectionKind){app.session.selectedCards.clear();app.session.selectionAnchor=null;}
 app.session.selectionKind=kind;
 if(!event.shiftKey){select(id,scroll,event.ctrlKey||event.metaKey,kind);return;}
 const available=kind==='balloon'?new Set([...app.session.el('canvas').querySelectorAll('.box-translation-text')].map(n=>n.closest('.box').dataset.card)):null;
 const ordered=visibleCardEntries().map(item=>item.card.id).filter(id=>!available||available.has(id)),end=ordered.indexOf(id);
 if(end<0)return;
 let start=ordered.indexOf(app.session.selectionAnchor);if(start<0){start=end;app.session.selectionAnchor=id;}
 if(!event.ctrlKey&&!event.metaKey)app.session.selectedCards.clear();
 for(const key of ordered.slice(Math.min(start,end),Math.max(start,end)+1))app.session.selectedCards.add(key);
 app.session.active=id;paintSelection();
 ensureActiveCardVisible(id);
}

function deleteSelectedCards(){
 if(!app.session.book||!app.session.selectedCards.size)return;
 const pages=app.viewer.hasSecondPage()?[app.session.book.page,app.session.book.page+1]:[app.session.book.page];
 for(const page of pages){
  const previous=app.session.book.cards[page]||[];
  const remaining=previous.filter(card=>!app.session.selectedCards.has(card.id));
  if(remaining.length===previous.length)continue;
  app.session.book.cards[page]=remaining;
  app.cardDocument.save(page);
 }
 if(app.session.selectedCards.has(app.session.active))app.session.active=null;
 app.session.selectedCards.clear();
 app.cardRender.render();
}
return {
get previewHost(){return previewHost;}, set previewHost(value){previewHost=value;},
linkedNode,
previewLink,
paintLinkedCardSelection,
paintSelection,
select,
ensureActiveCardVisible,
visibleCardEntries,
selectPointerCard,
deleteSelectedCards,
mount(){
previewHost = document.querySelector('main');
previewHost.addEventListener('pointerover',event=>{
 const node=linkedNode(event.target);
 if(node&&node!==linkedNode(event.relatedTarget))previewLink(null);
});
previewHost.addEventListener('pointerout',event=>{
 const node=linkedNode(event.target);
 if(node&&node!==linkedNode(event.relatedTarget))previewLink(null);
});
}
};
});
