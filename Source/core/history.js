/** history — dependencies: cardRender, session, transport, viewer. */
ReaderApp.define("history", app => {
let historyBusy, undoBadge, undoOptions, undoSaveTimer;
async function applyHistoryStep(redo=false){
 if(!app.session.book||historyBusy)return;
 const bid=app.session.book.book,verb=redo?'다시 실행했습니다.':'되돌렸습니다.';
 historyBusy=true;app.session.el('undoEdit').disabled=app.session.el('redoEdit').disabled=true;
 try{
  await app.session.pending;await window.BoxTranslations?.flush();
  const result=await app.transport.api(redo?'redo-edit':'undo-edit',{book:bid});
  if(app.session.book?.book===bid){
   if(result.display){await window.BoxTranslations.reload();app.transport.message('자막 편집을 '+verb);return;}
   app.session.book.cards[result.page]=result.cards;
   await window.BoxTranslations.reload();
   if(result.page!==app.session.book.page&&!(app.viewer.hasSecondPage()&&result.page===app.session.book.page+1))app.viewer.turn(result.page);
   else app.cardRender.render();
   app.transport.message((result.page+1)+'페이지의 카드 편집을 '+verb);
  }
 }catch(error){app.transport.message(error.message);}
 finally{historyBusy=false;app.session.el('undoEdit').disabled=app.session.el('redoEdit').disabled=false;}
}

function undoHint(limit){window.ReaderUndo.update(undefined,limit);}

async function saveUndoLimit(){clearTimeout(undoSaveTimer);const input=app.session.el('undoHistoryLimit');if(!input.value||!input.checkValidity())return;try{const result=await app.transport.api('ui-settings',{book:app.session.book?.book,undo_history_limit:Number(input.value)});undoHint(result.undo_history_limit);app.session.el('undoSettingsStatus').textContent='저장됨';}catch(error){app.session.el('undoSettingsStatus').textContent=error.message;}}
return {
get historyBusy(){return historyBusy;}, set historyBusy(value){historyBusy=value;},
applyHistoryStep,
get undoBadge(){return undoBadge;}, set undoBadge(value){undoBadge=value;},
get undoOptions(){return undoOptions;}, set undoOptions(value){undoOptions=value;},
get undoSaveTimer(){return undoSaveTimer;}, set undoSaveTimer(value){undoSaveTimer=value;},
undoHint,
saveUndoLimit,
mount(){
historyBusy = false;
app.session.el('undoEdit').onclick=()=>applyHistoryStep(false);
app.session.el('redoEdit').onclick=()=>applyHistoryStep(true);
undoBadge = document.createElement('span');
undoBadge.id='undoCountBadge';
undoBadge.setAttribute('aria-hidden','true');
undoBadge.textContent='5';
app.session.el('undoEdit').append(undoBadge);
window.ReaderUndo={update(count,limit,redo){if(Number.isInteger(redo)){app.session.el('redoEdit').dataset.redoCount=redo;app.session.el('redoEdit').hidden=redo<=0;}const button=app.session.el('undoEdit');if(Number.isInteger(limit))button.dataset.undoLimit=limit;if(Number.isInteger(count))button.dataset.undoCount=Math.max(0,Math.min(99,count));undoBadge.textContent=String(button.dataset.undoCount??5);button.title='되돌릴 수 있는 편집 '+(button.dataset.undoCount??5)+'회 · 한도 '+(button.dataset.undoLimit||5)+'회 · 우클릭: 기억할 횟수 설정';window.ReaderShortcuts?.refreshHints();}};
undoOptions = document.createElement('dialog');
undoOptions.className='bt-panel';
undoOptions.id='undoOptions';
undoOptions.innerHTML='<h3>되돌리기 설정<button type="button" aria-label="닫기" title="닫기">×</button></h3><label>기억할 횟수<input id="undoHistoryLimit" type="number" min="1" max="99" step="1" value="5"></label><p>기본 5회 · 최대 99회 · 변경 즉시 저장</p><p id="undoSettingsStatus" role="status"></p>';
document.body.append(undoOptions);
undoSaveTimer = 0;
app.session.el('undoEdit').oncontextmenu=async e=>{e.preventDefault();e.stopPropagation();const settings=await app.transport.api('ui-settings',{book:app.session.book?.book});app.session.el('undoHistoryLimit').value=settings.undo_history_limit??5;undoHint(app.session.el('undoHistoryLimit').value);if(!undoOptions.open)undoOptions.show();const r=e.currentTarget?.getBoundingClientRect()||app.session.el('undoEdit').getBoundingClientRect();undoOptions.style.left=Math.max(4,Math.min(r.left,innerWidth-undoOptions.offsetWidth-4))+'px';undoOptions.style.top=r.bottom+4+'px';};
app.session.el('undoHistoryLimit').oninput=()=>{clearTimeout(undoSaveTimer);undoSaveTimer=setTimeout(saveUndoLimit,180);};
app.session.el('undoHistoryLimit').onchange=saveUndoLimit;
undoOptions.querySelector('button').onclick=()=>{saveUndoLimit();undoOptions.close();};
undoOptions.onkeydown=e=>{e.stopPropagation();if(e.key==='Escape'){e.preventDefault();saveUndoLimit();undoOptions.close();}};
app.transport.api('ui-settings',{}).then(s=>undoHint(s.undo_history_limit??5)).catch(()=>{});
}
};
});
