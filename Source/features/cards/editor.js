/** cardEditor — dependencies: cardApi, cardDocument, cardRender, menus, selection, session, translation. */
ReaderApp.define("cardEditor", app => {
let editingPage, cardAutosaveTimer, cardEditor, editorBackdropPressed, editorForm;
function edit(c,page=app.session.book.page){
 if(app.session.book.previewBook)return app.transport.message('자막 임시 보기에서는 카드를 편집할 수 없습니다.');
 editingPage=page;app.session.editing=c;app.session.el('deleteEditing').hidden=false;
 app.session.fields.forEach(k=>editorForm.elements[k].value=k==='note'?(c[k]||''):app.menus.singleLine(c[k]));
 syncTranslateButton();app.session.el('editorTranslationError').hidden=true;
 app.cardApi.prepareEditor(c);
 window.BoxTranslations?.cardEditorOpened(c);window.CardLanguages?.sync();
 cardEditor.showModal();editorForm.elements.original.focus();editorForm.elements.original.select();
}

function syncTranslateButton(){
 app.session.el('translateEditing').disabled=!editorForm.elements.original.value.trim();
}

async function translateEditingCard(){
 if(!editorForm.elements.original.value.trim())return;
 return withSavedCard(card=>app.translation.startTranslation('card',card.id));
}

async function withSavedCard(action){
 const card=app.session.editing;
 if(!card||editorForm.inert)return;
 const errorLine=app.session.el('editorTranslationError');
 errorLine.hidden=true;
 // Keep the saved text and the text handed to translation identical during the page save.
 editorForm.inert=true;
 try{
  await saveEditingCard(false);
 }catch(error){
  errorLine.textContent='카드를 저장할 수 없습니다. '+error.message;
  errorLine.hidden=false;
  return;
 }finally{editorForm.inert=false;}
 if(!cardEditor.open||app.session.editing!==card)return;
 app.session.editing=null;
 cardEditor.close();
 return action(card,editingPage);
}

function saveEditingCard(close=true){
 clearTimeout(cardAutosaveTimer);
 if(!app.session.editing||!app.session.book)return;
 const form=app.session.el('editor').querySelector('form');
 app.session.fields.forEach(k=>app.session.editing[k]=k==='note'?form.elements[k].value.trim():app.menus.singleLine(form.elements[k].value));
 const list=app.session.book.cards[editingPage]??=[];
 if(!list.includes(app.session.editing))list.push(app.session.editing);
 app.session.active=app.session.editing.id;if(close)app.session.editing=null;app.cardRender.render();return app.cardDocument.save(editingPage);
}

function closeAndSaveEditor(){saveEditingCard();app.session.el('editor').close();}

function outsideEditor(event){
 const bounds=cardEditor.getBoundingClientRect();
 return event.target===cardEditor&&(event.clientX<bounds.left||event.clientX>=bounds.right||event.clientY<bounds.top||event.clientY>=bounds.bottom);
}

function mergeCardData(items){
 const ordered=[...items].sort((a,b)=>(a.order??a.rank??0)-(b.order??b.rank??0));
 const merged=structuredClone(ordered[0]);
 for(const key of app.session.fields)merged[key]=ordered.map(c=>key==='note'?(c[key]||'').trim():app.menus.singleLine(c[key])).filter(Boolean).join(key==='note'?'\n':' ');
 const regions=ordered.filter(c=>c.bbox&&c.iw&&c.ih);
 if(regions.length){
   const iw=regions[0].iw,ih=regions[0].ih;
   const boxes=regions.map(c=>[c.bbox[0]/c.iw,c.bbox[1]/c.ih,(c.bbox[0]+c.bbox[2])/c.iw,(c.bbox[1]+c.bbox[3])/c.ih]);
   const x=Math.min(...boxes.map(b=>b[0])),y=Math.min(...boxes.map(b=>b[1]));
   merged.bbox=[Math.round(x*iw),Math.round(y*ih),Math.round((Math.max(...boxes.map(b=>b[2]))-x)*iw),Math.round((Math.max(...boxes.map(b=>b[3]))-y)*ih)];merged.iw=iw;merged.ih=ih;
 }
 window.CardLanguages?.merge(ordered,merged);
 merged.mergedCards=ordered;
 return merged;
}
function mergeEntries(ids){
 const selected=new Set(ids);
 const entries=app.selection.visibleCardEntries().filter(item=>selected.has(item.card.id));
 return entries.length>=2&&new Set(entries.map(item=>item.page)).size===1?entries:[];
}

function canMergeCards(ids){return mergeEntries(ids).length>=2;}

function mergeCards(ids,kind='card'){
 const entries=mergeEntries(ids);if(!entries.length)return;
 const page=entries[0].page,merged=mergeCardData(entries.map(item=>item.card));
 const selected=new Set(entries.map(item=>item.card.id));
 app.session.book.cards[page]=(app.session.book.cards[page]||[]).filter(card=>!selected.has(card.id)).concat(merged);
 app.selection.select(merged.id,false,false,kind);app.cardRender.render();
 return app.cardDocument.save(page);
}
return {
get editingPage(){return editingPage;}, set editingPage(value){editingPage=value;},
edit,
get cardAutosaveTimer(){return cardAutosaveTimer;}, set cardAutosaveTimer(value){cardAutosaveTimer=value;},
saveEditingCard,
withSavedCard,
closeAndSaveEditor,
get cardEditor(){return cardEditor;}, set cardEditor(value){cardEditor=value;},
get editorBackdropPressed(){return editorBackdropPressed;}, set editorBackdropPressed(value){editorBackdropPressed=value;},
outsideEditor,
get editorForm(){return editorForm;}, set editorForm(value){editorForm=value;},
mergeCardData,
canMergeCards,
mergeCards,
initializeState(){
editingPage = null;
},
bindEditor(){
cardAutosaveTimer = 0;
app.session.el('closeEditor').onclick=closeAndSaveEditor;
cardEditor = app.session.el('editor');
editorBackdropPressed = false;
cardEditor.addEventListener('pointerdown',event=>{
 editorBackdropPressed=event.button===0&&outsideEditor(event);
});
cardEditor.addEventListener('pointercancel',()=>{editorBackdropPressed=false;});
cardEditor.addEventListener('click',event=>{
 const dismiss=editorBackdropPressed&&event.button===0&&outsideEditor(event);
 editorBackdropPressed=false;
 if(dismiss){event.stopPropagation();closeAndSaveEditor();}
});
app.session.el('editor').oncancel=event=>{event.preventDefault();closeAndSaveEditor();};
// A queued close can arrive after the same dialog has reopened for another card.
cardEditor.onclose=()=>{if(!cardEditor.open)saveEditingCard();};
app.session.el('deleteEditing').onclick=()=>{
 if(!app.session.editing||!app.session.book)return;
 const form=app.session.el('editor').querySelector('form');
 const hasContent=app.session.fields.some(k=>form.elements[k].value.trim()||(app.session.editing[k]||'').trim())||window.CardLanguages?.hasContent(app.session.editing);
 if(hasContent&&!confirm('내용이 있는 카드입니다. 삭제할까요?'))return;
 const id=app.session.editing.id;app.session.editing=null;
 app.session.book.cards[editingPage]=(app.session.book.cards[editingPage]||[]).filter(c=>c.id!==id);
 app.session.selectedCards.delete(id);if(app.session.active===id)app.session.active=null;
 app.session.el('editor').close();app.cardRender.render();return app.cardDocument.save(editingPage);
};
editorForm = app.session.el('editor').querySelector('form');
app.session.el('translateEditing').onclick=translateEditingCard;
editorForm.elements.original.addEventListener('input',syncTranslateButton);
editorForm.addEventListener('input',event=>{clearTimeout(cardAutosaveTimer);if(event.isComposing)return;cardAutosaveTimer=setTimeout(()=>saveEditingCard(false),180);});
editorForm.addEventListener('compositionstart',()=>clearTimeout(cardAutosaveTimer));
editorForm.addEventListener('compositionend',()=>{clearTimeout(cardAutosaveTimer);cardAutosaveTimer=setTimeout(()=>saveEditingCard(false),180);});
for(const field of ['original','reading','translation']){
 const input=editorForm.elements[field];
 input.addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.isComposing&&e.keyCode!==229){e.preventDefault();editorForm.requestSubmit();}});
 input.addEventListener('input',()=>{if(/[\r\n]/.test(input.value))input.value=app.menus.singleLine(input.value);});
}
}
};
});
