/** ocr — dependencies: cardDocument, cardRender, imports, selection, session, transport. */
ReaderApp.define("ocr", app => {
let ocrSetupRequest, running=false;
function selectedOcrEntries(){
 return app.selection.visibleCardEntries().filter(({card})=>app.session.selectedCards.has(card.id)&&Array.isArray(card.bbox)&&card.bbox.length===4);
}

function emptyOcrCards(){return Object.values(app.session.book?.cards||{}).flat().filter(card=>!String(card.original||'').trim()&&Array.isArray(card.bbox)&&card.bbox.length===4);}

function updateOcrSetup(){
 const mode=app.session.el('ocrSetupForm').elements.ocrScope.value,replace=app.session.el('ocrSetupForm').elements.ocrExisting.value==='replace';
 const area=mode==='cards'?'선택한 카드':mode==='empty'?'책 전체의 원문이 빈 카드':mode==='region'?'지정 영역의 카드':mode==='book'?'책 전체의 카드':'현재 페이지의 카드';
 app.session.el('ocrSetupDescription').textContent=replace
  ? area+'를 새 카드로 교체합니다. 기존 음역·번역·주석과 개별 표시 설정도 지웁니다. 추출 실패 시 기존 카드는 유지합니다.'
  : (mode==='cards'||mode==='empty')?'해당 카드의 원문만 갱신하고 음역·번역·주석·영역을 유지합니다.'
  : mode==='region'?'기존 카드는 그대로 두고 지정 영역에서 추출한 새 카드를 추가합니다.'
  :'기존 카드를 유지하고 새로 찾은 영역의 카드만 추가합니다. 기존 박스와 겹치는 결과는 건너뜁니다.';
 app.session.el('ocrSetupStart').disabled=(mode==='cards'&&!ocrSetupRequest?.cards.length)||(mode==='empty'&&!ocrSetupRequest?.emptyCount);
 app.session.el('ocrSetupError').textContent=mode==='empty'&&!ocrSetupRequest?.emptyCount?'원문이 비어 있는 카드 영역이 없습니다.':'';
}

function startOcr(mode='page',bbox){
 if(running){app.imports.host.postMessage('progress-ocr');return;}
 app.session.el('toolsDialog').close();
 if(!app.session.book){app.transport.message('먼저 책을 열어 주세요.');return;}
 const targets=selectedOcrEntries().map(({card})=>card.id);
 ocrSetupRequest={book:app.session.book.book,page:app.session.book.page,cards:targets,bbox,emptyCount:emptyOcrCards().length};
 app.session.el('ocrSetupForm').reset();app.session.el('ocrSelected').disabled=!targets.length;
 app.session.el('ocrRegionChoice').hidden=!bbox;
 app.session.el('ocrSetupForm').elements.ocrScope.value=mode==='cards'&&!targets.length?'page':mode;
 app.session.el('ocrSetupTarget').textContent=(app.session.book.title||app.session.book.series||'현재 책')+' · '+(app.session.book.page+1)+'페이지 · 선택 영역 '+targets.length+'개 · 빈 원문 영역 '+ocrSetupRequest.emptyCount+'개';
 updateOcrSetup();if(!app.session.el('ocrSetupDialog').open)app.session.el('ocrSetupDialog').showModal();
}

async function runOcr(request) {
    if(running)return null;
    running=true;
    const targetBook=request.book;
    try {
        await app.session.pending;
        let state = await app.transport.api('ocr-start',request);
        const job=state.id;
        if(state.running||state.errors.length)app.imports.host.postMessage('progress-ocr');
        while (state.running) {
            await new Promise(resolve=>setTimeout(resolve,800));
            state = await app.transport.api('ocr-status',{});
            if(state.id!==job)throw Error('추출 작업이 변경되어 후속 처리를 중단했습니다.');
        }
        app.transport.message(state.errors[0]?.message||state.message);
        if(app.session.book?.book!==targetBook)return state;
        const refreshed = await app.transport.api('load',{book:targetBook});
        if (app.session.book?.book === targetBook) {
            app.cardDocument.replaceCards(refreshed);
            app.cardRender.render();await window.BoxTranslations?.reload();
            const history=await app.transport.api('ui-settings',{book:targetBook});
            if(app.session.book?.book===targetBook)window.ReaderUndo?.update(history.undo_count,history.undo_limit,history.redo_count);
        }
        return state;
    } catch(error) {app.transport.message(error.message);return null;}
    finally {running=false;}
}
return {
get running(){return running;},
selectedOcrEntries,
get ocrSetupRequest(){return ocrSetupRequest;}, set ocrSetupRequest(value){ocrSetupRequest=value;},
emptyOcrCards,
updateOcrSetup,
get startOcr(){return startOcr;}, set startOcr(value){startOcr=value;},
runOcr,
mount(){
ocrSetupRequest = null;
app.session.el('ocrSetupForm').onchange=updateOcrSetup;
app.session.el('ocrSetupCancel').onclick=()=>app.session.el('ocrSetupDialog').close();
app.session.el('ocrSetupDialog').addEventListener('close',()=>{if(!app.session.el('ocrSetupDialog').open)ocrSetupRequest=null;});
app.session.el('ocrSetupForm').onsubmit=event=>{
 event.preventDefault();if(!ocrSetupRequest||app.session.el('ocrSetupStart').disabled)return;
 const form=event.currentTarget,request={...ocrSetupRequest,mode:form.elements.ocrScope.value,existing:form.elements.ocrExisting.value};
 delete request.emptyCount;if(request.mode!=='cards')delete request.cards;if(request.mode!=='region')delete request.bbox;
 app.session.el('ocrSetupDialog').close();runOcr(request);
};
}
};
});
