/** cardRender — dependencies: boxes, cardDocument, cardEditor, cardMenu, cardReorder, menus, pageShift, panel, selection, session, viewer. */
ReaderApp.define("cardRender", app => {
function cardFieldLabel(field, metadata={}){
 if(field==='reading')return '音';
 if(field==='note')return '주';
 const code=String(metadata[field==='original'?'source_language':'target_language']||(field==='original'?'ja':'ko')).trim().toLowerCase();
 return {ja:'日',ko:'韓'}[code]||code;
}

function cardContent(c){
 const content=document.createElement('div');content.className='card-content';
 ['original','reading','translation','note'].forEach(k=>{
     if(!c[k])return;
     const row=document.createElement('div');row.className='card-row';row.dataset.field=k;
     row.hidden=!document.querySelector('[data-card-field='+k+']').checked;
     const label=document.createElement('small'),value=document.createElement('div');
     label.textContent=cardFieldLabel(k,{...app.session.book,...c});
     label.title={original:'원문',reading:'음역',translation:'번역',note:'주석'}[k];
     value.textContent=k==='note'?c[k]:app.menus.singleLine(c[k]);row.append(label,value);content.append(row);
 });
 return content;
}

function refreshCard(card){
 for(const node of document.querySelectorAll('.card[data-card="'+CSS.escape(card.id)+'"]'))node.querySelector('.card-content')?.replaceWith(cardContent(card));
 for(const box of document.querySelectorAll('.box[data-card="'+CSS.escape(card.id)+'"]'))box.ariaLabel=card.original||'자막 선택';
}

function render(){window.CardLanguages?.sync();app.session.el('secondBoxes').replaceChildren();app.session.el('right').replaceChildren();app.session.el('boxes').replaceChildren();
 function pageLabel(page){const head=document.createElement('div');head.className='page-label';head.dataset.page=page;const label=document.createElement('button');label.className='page-number';label.onclick=()=>app.pageShift.openPageShift(page);label.title='카드 페이지 조정';label.textContent=(page+1)+'페이지';head.append(label);app.session.el('right').append(head);if(page===app.session.book.page)app.panel.syncCardPanel();}

 pageLabel(app.session.book.page);
 const list=app.cardDocument.cards();for(const c of [...list].sort((a,b)=>(a.order??a.rank??0)-(b.order??b.rank??0))){
 const side='right';if(c.bbox&&c.iw&&c.ih){const box=document.createElement('button');box.className='box';box.dataset.card=c.id;box.ariaLabel=c.original||'자막 선택';const [x,y,w,h]=c.bbox;app.pageShift.position(box,[x/c.iw,y/c.ih,w/c.iw,h/c.ih]);box.onclick=event=>app.selection.selectPointerCard(c.id,true,event);app.boxes.setupBox(box,c);app.session.el('boxes').append(box);}

 const card=document.createElement('article');
 card.className='card';card.dataset.card=c.id;card.dataset.page=app.session.book.page;card.onclick=event=>{if(app.session.suppressCardClick||event.target.closest('button,summary,.card-settings'))return;app.selection.selectPointerCard(c.id,false,event)};
 card.oncontextmenu=event=>app.cardMenu.openCardContext(event,c.id);
 card.ondblclick=event=>{
     if(event.target.closest('button,summary,.card-settings'))return;
     event.preventDefault();app.selection.select(c.id,false);app.cardEditor.edit(c);
 };
 const handle=document.createElement('button');
 handle.className='grip';handle.textContent='≡';handle.title='카드 순서 이동';
 handle.draggable=false;handle.onpointerdown=e=>app.cardReorder.beginCardMove(e,c,card);
 const content=cardContent(c);
 card.append(handle,content);app.session.el(side).append(card)}

 if(app.viewer.hasSecondPage()){
  const page=app.session.book.page+1;
  pageLabel(page);
  for(const c of [...(app.session.book.cards[page]||[])].sort((a,b)=>(a.order??a.rank??0)-(b.order??b.rank??0))){
   const card=document.createElement('article');card.className='card';card.dataset.card=c.id;card.dataset.page=page;
   card.onclick=event=>{if(!app.session.suppressCardClick&&!event.target.closest('button'))app.selection.selectPointerCard(c.id,false,event);};
   const handle=document.createElement('button');handle.className='grip';handle.textContent='≡';handle.title='카드 순서 이동';
   handle.onpointerdown=event=>app.cardReorder.beginCardMove(event,c,card,page);
   card.append(handle,cardContent(c));
   if(c.bbox&&c.iw>0&&c.ih>0){
    const box=document.createElement('button');
    box.className='box';box.ariaLabel=c.original||'자막 선택';
    const [x,y,w,h]=c.bbox;
    app.pageShift.position(box,[x/c.iw,y/c.ih,w/c.iw,h/c.ih]);
    box.dataset.card=c.id;box.onclick=event=>app.selection.selectPointerCard(c.id,true,event);
    box.ondblclick=()=>{app.cardEditor.edit(c,page);};
    app.boxes.setupBox(box,c,page);
    box.ondblclick=()=>{app.cardEditor.edit(c,page);};
    app.session.el('secondBoxes').append(box);
   }
   card.oncontextmenu=e=>app.cardMenu.openCardContext(e,c.id,page);
   card.ondblclick=()=>{app.cardEditor.edit(c,page);};
   app.session.el('right').append(card);
  }
 }
 app.selection.paintSelection();requestAnimationFrame(app.viewer.size);window.BoxTranslations?.refresh()}
return {
cardFieldLabel,
cardContent,
refreshCard,
render
};
});
