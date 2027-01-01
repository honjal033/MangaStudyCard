/** regions — dependencies: boxes, cardDocument, cardEditor, cardRender, ocr, pageShift, selection, session, transport, viewer. */
ReaderApp.define("regions", app => {
let regionEnabled, regionStart, regionArea, regionCard, regionNewCard, regionLayer, regionPage, regionBook, regionPointer;
let regionAction=null;
function startAction(page, label, action) {
    if(!app.session.book)return false;
    const second=page!==app.session.book.page;
    const image=app.session.el(second?'secondPage':'pic');
    if((second&&(page!==app.session.book.page+1||!app.viewer.hasSecondPage()))||!image.complete||!image.naturalWidth){
        app.transport.message('해당 페이지 이미지를 불러온 뒤 영역을 지정해 주세요.');return false;
    }
    window.BoxTranslations?.endEdit();stopRegion();
    regionAction=action;regionPage=page;regionBook=app.session.book.book;
    regionLayer=app.session.el(second?'secondBoxes':'boxes');
    app.boxes.setPointerMode(label);
    regionEnabled=true;regionLayer.classList.add('ocr-select');
    return true;
}
function startCardRegion(id) {
    const entry=app.selection.visibleCardEntries().find(item=>item.card.id===id);if(!entry)return;
    if(!startAction(entry.page,'▣ 박스 영역 지정',null))return;
    app.selection.select(id,false);regionCard=id;
    app.transport.message('이 카드에 연결할 영역을 드래그하세요. 우클릭 또는 Esc로 취소합니다.');
}

function startNewCardRegion(page) {
    if(!startAction(page,'＋ 새 박스',null))return;
    regionNewCard=true;
    app.transport.message('새 카드의 박스 영역을 드래그하세요. 우클릭 또는 Esc로 취소합니다.');
}

function stopRegion() {
    app.boxes.setPointerMode('');
    app.boxes.stopBoxAdjust();
    if(regionPointer!==null&&regionLayer?.hasPointerCapture(regionPointer))regionLayer.releasePointerCapture(regionPointer);
    regionLayer=null;regionPage=null;regionBook=null;regionPointer=null;
    regionEnabled = false;
    regionAction = null;
    regionCard = null;
    regionNewCard = false;
    regionStart = null;
    regionArea?.remove();
    regionArea = null;
    for(const id of ['boxes','secondBoxes'])app.session.el(id).classList.remove('ocr-select');
}

function cancelRegionInput(event) {
    if (!regionEnabled || event.target.closest?.('dialog[open]')) return;
    if (event.type === 'keydown' && event.key !== 'Escape') return;
    event.preventDefault();
    event.stopImmediatePropagation();
    stopRegion();
    app.transport.message('영역 지정을 취소했습니다.');
}

function regionPoint(event) {
    const rect = (regionLayer||app.session.el('boxes')).getBoundingClientRect();
    return [Math.min(1,Math.max(0,(event.clientX-rect.left)/rect.width)),
            Math.min(1,Math.max(0,(event.clientY-rect.top)/rect.height))];
}

function regionRectangle(point) {
    return [Math.min(regionStart[0],point[0]),Math.min(regionStart[1],point[1]),
            Math.abs(point[0]-regionStart[0]),Math.abs(point[1]-regionStart[1])];
}

function startRegionOcr() {
    app.session.el('toolsDialog').close();
    if (!app.session.book || !app.session.el('pic').naturalWidth) return;
    if (regionEnabled) {stopRegion();return;}
    regionEnabled = true;
    app.session.el('boxes').classList.add('ocr-select');
    app.boxes.setPointerMode('▣ 원문 추출 영역');
    app.transport.message('원문 영역을 사각형으로 드래그하세요. 우클릭 또는 Esc로 취소합니다.');
}
return {
get regionEnabled(){return regionEnabled;}, set regionEnabled(value){regionEnabled=value;},
get regionStart(){return regionStart;}, set regionStart(value){regionStart=value;},
get regionArea(){return regionArea;}, set regionArea(value){regionArea=value;},
get regionCard(){return regionCard;}, set regionCard(value){regionCard=value;},
get regionNewCard(){return regionNewCard;}, set regionNewCard(value){regionNewCard=value;},
get regionLayer(){return regionLayer;}, set regionLayer(value){regionLayer=value;},
get regionPage(){return regionPage;}, set regionPage(value){regionPage=value;},
get regionBook(){return regionBook;}, set regionBook(value){regionBook=value;},
get regionPointer(){return regionPointer;}, set regionPointer(value){regionPointer=value;},
startCardRegion,
startNewCardRegion,
startAction,
stopRegion,
regionPoint,
regionRectangle,
startRegionOcr,
mount(){
regionEnabled = false;
regionStart = null;
regionArea = null;
regionCard = null;
regionNewCard = false;
regionLayer = null;
regionPage = null;
regionBook = null;
regionPointer = null;
// The card menu can still have keyboard focus when drawing starts.
window.addEventListener('keydown', cancelRegionInput, true);
window.addEventListener('contextmenu', cancelRegionInput, true);
for(const layer of [app.session.el('boxes'),app.session.el('secondBoxes')]){
layer.onpointerdown = event => {
    if (!regionEnabled || event.button !== 0 || layer!==(regionLayer||app.session.el('boxes')) || regionStart) return;
    event.preventDefault();
    regionLayer=layer;regionPointer=event.pointerId;regionPage??=app.session.book.page;regionBook??=app.session.book.book;
    layer.setPointerCapture(event.pointerId);
    regionStart = regionPoint(event);
    regionArea = document.createElement('div');
    regionArea.className = 'ocr-area';
    layer.append(regionArea);
};
layer.onpointermove = event => {
    if (regionStart&&regionLayer===layer&&event.pointerId===regionPointer) app.pageShift.position(regionArea,regionRectangle(regionPoint(event)));
};
layer.onpointercancel = event=>{if(regionLayer===layer&&event.pointerId===regionPointer)stopRegion();};
layer.onpointerup = event => {
    if (event.button!==0||!regionStart||regionLayer!==layer||event.pointerId!==regionPointer) return;
    const rect = regionRectangle(regionPoint(event));
    const second=layer===app.session.el('secondBoxes');
    const page=regionPage,bid=regionBook,image=app.session.el(second?'secondPage':'pic');
    const bbox = rect.map((value,index)=>Math.round(value*(index%2?image.naturalHeight:image.naturalWidth)));
    const targetCard = regionCard, createCard = regionNewCard,action=regionAction;
    stopRegion();
    if(app.session.book?.book!==bid||page!==app.session.book.page+(second?1:0)||(second&&!app.viewer.hasSecondPage()))return;
    if (bbox[2]<3 || bbox[3]<3) {app.transport.message('영역을 조금 더 크게 지정해 주세요.');return;}
    if(action)return action({bbox,iw:image.naturalWidth,ih:image.naturalHeight});
    if (createCard) {
        // The spread's reading position stays on its first page, even when editing the second.
        const cards=app.cardDocument.cards(page);
        const order=Math.max(-1,...cards.map(c=>c.order??c.rank??0))+1;
        const card={id:crypto.randomUUID(),order,rank:order,side:'right',original:'',reading:'',translation:'',note:'',bbox,iw:image.naturalWidth,ih:image.naturalHeight};
        cards.push(card);
        app.cardRender.render();
        app.selection.select(card.id,false);
        app.cardDocument.save(page);
        app.cardEditor.edit(card,page);
        app.transport.message('새 박스와 카드를 만들었습니다.');return;
    }
    if (targetCard) {
        const card=(app.session.book.cards[page]||[]).find(c=>c.id===targetCard);
        if(!card)return;
        Object.assign(card,{bbox,iw:image.naturalWidth,ih:image.naturalHeight});
        app.selection.select(card.id,false);app.cardRender.render();app.cardDocument.save(page);
        app.transport.message('박스 영역을 지정했습니다.');
        return;
    }
    app.ocr.startOcr('region',bbox);
};
}
}
};
});
