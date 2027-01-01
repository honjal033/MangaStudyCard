/** pageShift — dependencies: bookmarks, boxMenu, boxes, cardDocument, cardMenu, cardRender, regions, selection, session, sync, transport, viewer. */
ReaderApp.define("pageShift", app => {
function openPageShift(page){
 if(!app.session.book)return;
 app.session.el('boxContext').hidden=app.session.el('cardContext').hidden=true;
 app.session.el('shiftScope').value='one';
 for(const id of ['shiftStart','shiftEnd']){app.session.el(id).value=page+1;app.session.el(id).max=app.session.book.refs.length;}
 app.session.el('shiftSign').value='1';app.session.el('shiftCount').value=1;
 previewShift();app.session.el('shiftDialog').showModal();
}

function shiftValues(){
 const start=app.session.el('shiftStart').valueAsNumber-1,scope=app.session.el('shiftScope').value;
 return {book:app.session.book.book,start,end:scope==='one'?start:scope==='tail'?app.session.book.refs.length-1:app.session.el('shiftEnd').valueAsNumber-1,delta:app.session.el('shiftCount').valueAsNumber*Number(app.session.el('shiftSign').value)};
}

function previewShift(){
 const {start,end,delta}=shiftValues(),total=app.session.book.refs.length;
 app.session.el('shiftEndLabel').hidden=app.session.el('shiftScope').value!=='range';
 const pages=Object.keys(app.session.book.cards).map(Number).filter(i=>i>=start&&i<=end&&app.session.book.cards[i].length).sort((a,b)=>a-b);
 const valid=Number.isInteger(start)&&Number.isInteger(end)&&start>=0&&end<total&&end>=start&&Number.isInteger(delta)&&delta!==0&&pages.length&&pages.every(i=>i+delta>=0&&i+delta<total);
 app.session.el('shiftApply').disabled=!valid;
 const collisions=pages.filter(i=>(i+delta<start||i+delta>end)&&app.session.book.cards[i+delta]?.length);
 app.session.el('shiftPreview').textContent=valid?pages.slice(0,5).map(i=>(i+1)+'쪽 → '+(i+delta+1)+'쪽').join(', ')+(pages.length>5?' 외 '+(pages.length-5)+'쪽':'')+(collisions.length?' · 기존 카드 뒤에 추가됩니다.':''):'옮길 카드와 책의 페이지 범위를 확인해 주세요.';
}

function position(node,b){['left','top','width','height'].forEach((v,i)=>node.style[v]=(100*b[i])+'%')}
return {
openPageShift,
shiftValues,
previewShift,
position,
mount(){
app.session.el('cardShift').onclick=()=>openPageShift(app.viewer.hasSecondPage()&&(app.session.book.cards[app.session.book.page+1]||[]).some(c=>c.id===app.session.contextCard)?app.session.book.page+1:app.session.book.page);
app.session.el('shiftForm').oninput=previewShift;
app.session.el('shiftClose').onclick=()=>app.session.el('shiftDialog').close();
app.session.el('shiftForm').onsubmit=async event=>{
 event.preventDefault();if(app.session.el('shiftApply').disabled)return;
 const args=shiftValues();app.session.el('shiftApply').disabled=true;
 try{await app.session.pending;await app.transport.api('shift-card-pages',args);const updated=await app.transport.api('load',{book:args.book});if(app.session.book?.book===args.book){app.cardDocument.replaceCards(updated);app.session.selectedCards.clear();app.session.active=null;app.cardRender.render();}app.session.el('shiftDialog').close();app.sync.readerUpdates.postMessage({changed:true});}
 catch(error){previewShift();app.session.el('shiftPreview').textContent=error.message;}
};
app.session.el('canvas').addEventListener('contextmenu',event=>{
 const box=event.target.closest('.box[data-card]');
 if(app.session.selectedCards.size){
  const chosen=app.selection.visibleCardEntries().filter(item=>app.session.selectedCards.has(item.card.id));
  const target=chosen.find(item=>item.card.id===box?.dataset.card)||chosen[0];
  if(target){if(app.session.selectionKind==='balloon'||app.session.selectionKind==='box')app.boxMenu.openBoxContext(event,target.card.id,app.session.selectionKind,chosen.map(n=>n.card.id));else app.cardMenu.openCardContext(event,target.card.id,target.page);return;}
 }
 app.boxMenu.openBoxContext(event,box?.dataset.card||null);
},true);
app.session.el('boxMove').onclick=()=>{
 app.session.el('boxContext').hidden=true;app.regions.stopRegion();if(!app.session.book||!(app.session.book.cards[app.bookmarks.bookmarkPage]||[]).some(c=>c.id===app.boxes.boxTarget&&c.bbox))return;
 app.boxes.boxAdjust={id:app.boxes.boxTarget,mode:'both'};app.boxes.setPointerMode('↔ 이동 · 크기 조정');app.cardRender.render();app.transport.message('박스 안쪽은 이동, 모서리는 크기 조정입니다. 바깥 클릭 또는 Enter로 조정을 마칩니다.');
};
app.session.el('boxNew').onclick=()=>{
 app.session.el('boxContext').hidden=true;
 app.regions.startNewCardRegion(app.bookmarks.bookmarkPage);
};
document.addEventListener('pointerdown',e=>{
 if(!e.target.closest('#boxContext'))app.session.el('boxContext').hidden=true;
 if(app.boxes.boxAdjust&&!e.target.closest('.box.adjusting,#boxContext')){
  app.boxes.stopBoxAdjust();app.transport.message('');
 }
});
window.addEventListener('blur',()=>{app.session.el('boxContext').hidden=true;app.boxes.stopBoxAdjust();});
}
};
});
