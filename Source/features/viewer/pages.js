/** viewer — dependencies: cardRender, library, pageAlignment, pan, regions, session, transport. */
ReaderApp.define("viewer", app => {
let reverseSpread, spreadView, pairOffset, volumeListBook, displayedBook;
let volumeListTask, volumeNeighbors={}, boundaryRequest=false, volumeOpening=false;
function hasSecondPage(){return spreadView&&app.session.book&&app.session.book.page%2===pairOffset&&app.session.book.page+1<app.session.book.refs.length;}

function atBookBoundary(direction){
 if(!app.session.book)return false;
 return direction<0?app.session.book.page===0:app.session.book.page+(hasSecondPage()?2:1)>=app.session.book.refs.length;
}
function canAdvance(direction){
 return !!app.session.book&&(!atBookBoundary(direction)||Object.values(volumeNeighbors).some(Boolean));
}
function advancePages(direction){
 if(!app.session.book||!direction||volumeOpening||document.querySelector('dialog[open]'))return;
 let next=app.session.book.page+direction;
 if(spreadView){
  if(direction>0&&hasSecondPage())next++;
  if(direction<0&&next>0&&next%2!==pairOffset)next--;
 }
 if(next<0||next>=app.session.book.refs.length){requestBoundaryVolume(direction);return;}
 turn(next);
}

function updateReaderHeading(){
 if(!app.session.book)return;
 const name=[app.session.book.series||app.session.book.title,app.session.book.volume].filter(Boolean).join('_');
 app.session.el('title').textContent=(app.session.book.previewBook?'[자막 임시 보기 · 읽기 전용] ':'')+name+'_';
 const {page,refs}=app.session.book;
 const visible=hasSecondPage()?[page,page+1]:[page];
 if(reverseSpread)visible.reverse();
 const pages=visible.map(index=>refs[index].split(/[\\/]/).pop()).join(' · ');
 const filename=app.session.el('pageFilename');
 filename.textContent=pages;
 filename.title=visible.length===1?refs[page]:pages;
 app.session.el('counter').textContent=visible.map(index=>index+1).join('–')+' / '+refs.length;
 document.querySelector('.reader-heading').title=name+'_'+pages;
}

function pageImageUrl(index){
 const {book,refs}=app.session.book;
 if(app.session.book.previewBook)return '/alignment-image/'+encodeURIComponent(app.session.book.previewBook)+'/'+index;
 // A deletion can put a different image at the same book and page number.
 return '/image/'+book+'/'+index+'?ref='+encodeURIComponent(refs[index]);
}

function updateSpread(){
 updateReaderHeading();
 const second=app.session.el('secondPage');
 second.hidden=app.session.el('secondSheet').hidden=!hasSecondPage();
 if(!second.hidden){
  second.src=pageImageUrl(app.session.book.page+1);
 }else second.removeAttribute('src');
 app.session.el('spreadToggle').textContent=spreadView?'1페이지 보기':'2페이지 보기';
 syncPageViewOptions();

 app.session.el('pageSpread').classList.toggle('reverse',spreadView&&reverseSpread);

}

function shiftPair(direction){
 if(!app.session.book)return;
 pairOffset=1-pairOffset;
 const target=Math.max(0,Math.min(app.session.book.refs.length-1,app.session.book.page+direction));
 if(target===app.session.book.page)show();else turn(target);
}

function setPairOffset(offset){
 if(!app.session.book||!spreadView)return;
 pairOffset=offset===1?1:0;
 // Keep the currently read page within the new pair, except for the standalone cover.
 if(app.session.book.page>0&&app.session.book.page%2!==pairOffset)app.session.book.page--;
 show();
}

function syncPageViewOptions(){
 const mode=!spreadView?'single':pairOffset===1?'spread-cover':'spread';
 for(const button of app.session.el('spreadOptions').querySelectorAll('[data-page-view]'))button.setAttribute('aria-pressed',String(button.dataset.pageView===mode));
 for(const button of app.session.el('spreadOptions').querySelectorAll('[data-direction]'))button.setAttribute('aria-pressed',String((button.dataset.direction==='reverse')===reverseSpread));
 app.session.el('pairDivider').hidden=app.session.el('pairMinus').hidden=app.session.el('pairPlus').hidden=!spreadView;
 window.SpreadSettings?.sync();
}

function openSpreadOptions(event){
 event?.preventDefault();if(!app.session.book)return;
 const dialog=app.session.el('spreadOptions');syncPageViewOptions();
 if(!dialog.open){window.SpreadSettings?.begin();dialog.showModal();}
 app.session.el('pageViewButton').setAttribute('aria-expanded','true');
}

function updateVolumeButtons(id){
 if(volumeListBook===id)return volumeListTask;
 volumeListBook=id;volumeNeighbors={};
 const controls=[[app.session.el('prevVolume'),-1],[app.session.el('nextVolume'),1]];
 for(const [button] of controls){button.hidden=true;button.onclick=null;}
 app.pan.updateButtons?.();
 volumeListTask=(async()=>{
  try{
   const volumes=await app.transport.api('volume-list',{book:id});
   if(app.session.book?.book!==id||volumeListBook!==id)return;
   volumes.sort((a,b)=>a.volume.localeCompare(b.volume,'ko',{numeric:true}));
   const index=volumes.findIndex(item=>item.book===id);if(index<0)return;
   for(const [button,offset] of controls){
    const neighbor=volumes[index+offset];if(!neighbor)continue;
    volumeNeighbors[offset]=neighbor;
    button.hidden=false;button.dataset.volumeLabel=neighbor.volume;button.title=(offset<0?'이전 권 열기':'다음 권 열기')+' · '+neighbor.volume;
    button.onclick=()=>openVolume(app.session.book,neighbor,offset,false);
   }
   window.ReaderShortcuts?.refreshHints();
  }catch(error){if(volumeListBook===id){volumeListBook=null;app.transport.message(error.message);}}
  finally{app.pan.updateButtons?.();}
 })();
 return volumeListTask;
}

async function openVolume(source,neighbor,direction,fromBoundary){
 if(volumeOpening||app.session.book!==source)return;
 volumeOpening=true;
 try{
  await app.session.pending;await window.BoxTranslations?.flush();
  if(app.session.book!==source)return;
  const next=await app.transport.api(neighbor.source?'open':'load',{...(neighbor.source?{source:neighbor.source}:{book:neighbor.book}),volume_direction:direction,volume_boundary:fromBoundary,offer_alignment:true});
  if(app.session.book!==source)return;
  if(next.alignment_book){
   await app.pageAlignment.open(null,next.alignment_book,()=>openVolume(source,neighbor,direction,fromBoundary));
   return;
  }
  app.session.book=next;show();
 }catch(error){app.transport.message(error.message);}
 finally{volumeOpening=false;}
}

async function requestBoundaryVolume(direction){
 if(boundaryRequest||volumeOpening||!atBookBoundary(direction)||document.querySelector('dialog[open]'))return;
 boundaryRequest=true;
 const source=app.session.book,page=source.page;
 try{
  await updateVolumeButtons(source.book);
  if(app.session.book!==source||source.page!==page||!atBookBoundary(direction)||document.querySelector('dialog[open]'))return;
  const targets={...volumeNeighbors};
  if(!Object.values(targets).some(Boolean)){app.transport.message('이동할 권이 없습니다.');return;}
  const dialog=app.session.el('volumeTransition');
  const preferredStep=targets[direction]?direction:-direction;
  for(const [id,step,label] of [['volumeTransitionPrev',-1,'이전 권'],['volumeTransitionNext',1,'다음 권']]){
   const button=app.session.el(id),neighbor=targets[step];button.hidden=!neighbor;button.classList.toggle('preferred-volume',step===preferredStep);
   button.title=neighbor?label+' · '+neighbor.volume:label;
  }
  dialog.returnValue='';
  const answer=new Promise(resolve=>dialog.addEventListener('close',()=>resolve(dialog.returnValue),{once:true}));
  dialog.showModal();
  app.session.el(preferredStep<0?'volumeTransitionPrev':'volumeTransitionNext').focus();
  const choice=await answer,step=choice==='previous'?-1:choice==='next'?1:0;
  if(targets[step]&&app.session.book===source&&source.page===page)await openVolume(source,targets[step],step,true);
 }finally{boundaryRequest=false;}
}

function currentView(){return {spreadView,reverseSpread,pairOffset};}

function rememberView(saveDirection=false){
 if(window.SpreadSettings?.previewing)return;
 app.session.book.view=currentView();
 const data={book:app.session.book.book,page:app.session.book.page,view:currentView()};
 if(saveDirection)data.save_direction=true;
 app.session.pending=app.session.pending.then(()=>app.transport.api('reading-touch',data)).catch(e=>app.transport.message(e.message));
}

function show(){
 window.ReaderUndo?.update(app.session.book.undo_count??0,app.session.book.undo_limit,app.session.book.redo_count??0);
 if(displayedBook!==app.session.book){
  const view=app.session.book.view||{};
  spreadView=view.spreadView!==false;reverseSpread=view.reverseSpread!==false;pairOffset=view.pairOffset===0?0:1;
  for(const item of app.session.el('spreadOptions').querySelectorAll('[data-direction]'))
   item.setAttribute('aria-pressed',String((item.dataset.direction==='reverse')===reverseSpread));
  displayedBook=app.session.book;
 }
 updateVolumeButtons(app.session.book.book);rememberView();app.regions.stopRegion();app.library.hideLibrary();app.session.active=null;app.session.selectionAnchor=null;app.session.selectedCards.clear();app.transport.message('');app.session.el('empty').hidden=true;app.session.el('sheet').hidden=false;app.session.el('pic').src=pageImageUrl(app.session.book.page);app.session.book.mode='right';updateSpread();app.session.el('canvas').scrollTo(0,0);app.cardRender.render()}

function drawPageList() {
    const list = app.session.el('pageList');
    list.replaceChildren();
    const query = app.session.el('pageSearch').value.trim().toLocaleLowerCase();
    const fragment = document.createDocumentFragment();
    app.session.book.refs.forEach((ref, index) => {
        if (query && !ref.toLocaleLowerCase().includes(query)) return;
        const button = document.createElement('button');
        button.textContent = (index + 1) + ' · ' + ref;
        button.style.cssText = 'display:block;width:100%;text-align:left;margin-bottom:4px;overflow-wrap:anywhere';
        button.dataset.page = index;
        if (index === app.session.book.page) {
            button.setAttribute('aria-current', 'page');
            button.style.borderColor = '#b1df83';
        }
        button.onclick = () => {app.session.el('pageDialog').close();turn(index);};
        fragment.append(button);
    });
    list.append(fragment);
    if (!list.children.length) list.textContent = '일치하는 페이지가 없습니다.';
}

function showPages() {
    if (!app.session.book || app.session.el('pageDialog').open) return;
    app.session.el('pageSearch').value = '';
    drawPageList();
    app.session.el('pageDialog').showModal();
    const current = app.session.el('pageList').querySelector('[aria-current="page"]');
    current?.focus();
    current?.scrollIntoView({block:'center'});
}

function turn(n){if(!app.session.book)return;const p=Math.max(0,Math.min(app.session.book.refs.length-1,n));if(p===app.session.book.page)return;app.session.book.page=p;show()}

function size(){
 const canvas=app.session.el('canvas'), images=hasSecondPage()?[app.session.el('pic'),app.session.el('secondPage')]:[app.session.el('pic')];
 if(!app.session.book||images.some(img=>!img.naturalWidth||!img.naturalHeight))return;
 // Both pages share a display height. Numeric zoom is relative to the first page, even in reverse order.
 const aspect=img=>img.naturalWidth/img.naturalHeight;
 const widthFit=canvas.clientWidth/images.reduce((sum,img)=>sum+aspect(img),0);
 const zoom=app.session.zoom;
 let height;
 if(zoom==='fit'||zoom==='fit-small'){
  height=Math.min(widthFit,canvas.clientHeight);
  if(zoom==='fit-small')height=Math.min(height,...images.map(img=>img.naturalHeight));
 }else height=zoom==='width'?widthFit:images[0].naturalHeight*zoom;
 height=Math.max(1,height);
 for(const img of images){
  img.style.height=height+'px';
  img.style.width=Math.max(1,height*aspect(img))+'px';
 }
 window.BoxTranslations?.layout();
}

function scale(f){if(app.session.book&&app.session.el('pic').naturalWidth){app.session.zoom=Math.max(.05,Math.min(8,app.session.el('pic').clientWidth/app.session.el('pic').naturalWidth*f));size()}}
return {
get reverseSpread(){return reverseSpread;}, set reverseSpread(value){reverseSpread=value;},
get spreadView(){return spreadView;}, set spreadView(value){spreadView=value;},
get pairOffset(){return pairOffset;}, set pairOffset(value){pairOffset=value;},
hasSecondPage,
atBookBoundary,
canAdvance,
advancePages,
updateReaderHeading,
updateSpread,
shiftPair,
setPairOffset,
syncPageViewOptions,
openSpreadOptions,
get volumeListBook(){return volumeListBook;}, set volumeListBook(value){volumeListBook=value;},
updateVolumeButtons,
get displayedBook(){return displayedBook;}, set displayedBook(value){displayedBook=value;},
currentView,
rememberView,
show,
drawPageList,
showPages,
turn,
size,
scale,
mount(){
reverseSpread = true;
spreadView = true;
pairOffset = 1;
app.session.el('spreadToggle').onclick=()=>{if(app.session.book){spreadView=!spreadView;show();}};
app.session.el('pageViewButton').onclick=app.session.el('pageViewButton').oncontextmenu=openSpreadOptions;
app.session.el('spreadToggle').oncontextmenu=openSpreadOptions;
app.session.el('spreadOptions').addEventListener('close',()=>app.session.el('pageViewButton').setAttribute('aria-expanded','false'));
for(const button of app.session.el('spreadOptions').querySelectorAll('[data-page-view]'))button.onclick=()=>{
 if(!app.session.book)return;
 const mode=button.dataset.pageView;
 spreadView=mode!=='single';
 if(spreadView)setPairOffset(mode==='spread-cover'?1:0);else show();
};
app.session.el('spreadOptions').onclick=event=>{
 const menu=event.currentTarget,rect=menu.getBoundingClientRect();
 if(event.target===menu&&(event.clientX<rect.left||event.clientX>=rect.right||event.clientY<rect.top||event.clientY>=rect.bottom))menu.close();
};
for(const option of app.session.el('spreadOptions').querySelectorAll('[data-direction]')){
 option.onclick=()=>{
  reverseSpread=option.dataset.direction==='reverse';
  updateReaderHeading();
  rememberView(true);
  app.session.el('pageSpread').classList.toggle('reverse',spreadView&&reverseSpread);
  syncPageViewOptions();
 };
}
app.session.el('pairMinus').onclick=()=>shiftPair(-1);
app.session.el('pairPlus').onclick=()=>shiftPair(1);
app.session.el('secondPage').onload=size;
volumeListBook = null;
displayedBook = null;
app.session.el('pageSearch').oninput = drawPageList;
app.session.el('closePages').onclick = () => app.session.el('pageDialog').close();
app.session.el('pageDialog').onkeydown = event => {
    event.stopPropagation();
    if (event.key === 'Enter' && event.target === app.session.el('pageSearch')) {
        event.preventDefault();
        app.session.el('pageList').querySelector('button')?.click();
    }
    if (!['ArrowDown','ArrowUp'].includes(event.key)) return;
    event.preventDefault();
    const buttons = [...app.session.el('pageList').querySelectorAll('button')];
    const current = buttons.indexOf(document.activeElement);
    const next = current < 0 ? 0 : Math.max(0,Math.min(buttons.length-1,current+(event.key==='ArrowDown'?1:-1)));
    buttons[next]?.focus();
};
}
};
});
