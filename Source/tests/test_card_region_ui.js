const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms)),assert=(value,message)=>{if(!value)throw Error(message);};
(async()=>{
 await wait(100);hideLibrary();
 const card=(id,boxed=true)=>({id,original:'원문 '+id,reading:'음역',translation:'번역',note:'주석',...(boxed?{bbox:[100,100,200,200],iw:1000,ih:1400}:{})});
 book={book:'fixture',title:'Regions',series:'Test',volume:'1',refs:['1.svg','2.svg'],page:0,view:{spreadView:true,reverseSpread:false,pairOffset:0},cards:{0:[card('a'),card('empty',false)],1:[card('b')]}};
 show();await Promise.all([el('pic'),el('secondPage')].map(image=>image.decode()));size();await BoxTranslations.reload();await wait(80);
 const original=structuredClone(book.cards);
 function open(id){select(id,false);const node=document.querySelector('.card[data-card="'+id+'"]');node.dispatchEvent(new MouseEvent('contextmenu',{bubbles:true,cancelable:true}));assert(el('contextRegion').getClientRects().length&&!el('contextRegion').disabled,'region action visible');el('contextRegion').click();}
 function pointer(type,layer,fx,fy){const r=layer.getBoundingClientRect();layer.dispatchEvent(new PointerEvent(type,{bubbles:true,cancelable:true,pointerId:7,button:0,clientX:r.left+r.width*fx,clientY:r.top+r.height*fy}));}
 function draw(layer){pointer('pointerdown',layer,.2,.25);pointer('pointermove',layer,.55,.5);pointer('pointerup',layer,.55,.5);}
 const close=(a,b)=>a.length===b.length&&a.every((x,i)=>Math.abs(x-b[i])<=1);
 const content=c=>JSON.stringify([c.id,c.original,c.reading,c.translation,c.note]);
 assert(el('contextRegion').textContent==='박스 영역 지정'&&el('contextRegion').title,'clear menu name and tooltip');
 open('b');assert(regionCard==='b'&&regionLayer===el('secondBoxes')&&book.page===0&&hasSecondPage(),'second-page target without changing spread');
 assert(getComputedStyle(el('secondBoxes')).pointerEvents==='auto'&&getComputedStyle(el('secondBoxes')).cursor==='crosshair','second-page drawing layer receives input');
 pointer('pointerdown',el('boxes'),.1,.1);assert(!regionStart,'other page cannot assign wrong image coordinates');
 draw(el('secondBoxes'));await pending;await wait(50);
 assert(close(book.cards[1][0].bbox,[200,350,350,350])&&book.cards[1][0].iw===1000&&book.cards[1][0].ih===1400,'second-page coordinates saved');
 assert(book.page===0&&hasSecondPage()&&JSON.stringify(book.cards[0])===JSON.stringify(original[0]),'first page and spread preserved');
 assert(content(book.cards[1][0])===content(original[1][0]),'existing text and ID preserved');
 assert(requests.filter(r=>r.route==='save').at(-1).args.card_page===1,'save addresses second page');
 assert(!regionEnabled&&!el('secondBoxes').classList.contains('ocr-select')&&getComputedStyle(el('secondBoxes')).pointerEvents==='none','finish clears drawing mode');
 open('empty');draw(el('boxes'));await pending;assert(close(book.cards[0][1].bbox,[200,350,350,350]),'card without box gains one');
 assert(content(book.cards[0][1])===content(original[0][1])&&book.cards[0].length===2,'drawing never creates a duplicate card');
 open('a');draw(el('boxes'));await pending;assert(close(book.cards[0][0].bbox,[200,350,350,350]),'existing first-page box can be replaced');
 const before=JSON.stringify(book.cards),saves=requests.filter(r=>r.route==='save').length;
 const rightClick=node=>node.dispatchEvent(new MouseEvent('contextmenu',{button:2,bubbles:true,cancelable:true}));
 const escape=node=>node.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true,cancelable:true}));
 open('a');escape(el('contextRegion'));
 assert(!regionEnabled&&el('pointerMode').hidden,'Escape exits even when focus is on the originating card menu');
 open('b');rightClick(el('cardPanel'));
 assert(!regionEnabled&&el('cardContext').hidden&&el('boxContext').hidden,'right click outside the drawing layer cancels without opening a menu');
 open('b');pointer('pointerdown',el('secondBoxes'),.2,.2);pointer('pointermove',el('secondBoxes'),.6,.6);
 el('secondBoxes').dispatchEvent(new PointerEvent('pointerup',{pointerId:7,button:2,bubbles:true,cancelable:true}));
 assert(regionEnabled&&regionArea,'secondary release before contextmenu does not commit the drag');
 rightClick(el('secondBoxes'));pointer('pointerup',el('secondBoxes'),.6,.6);
 assert(!regionEnabled&&!regionArea&&!el('secondBoxes').hasPointerCapture(7)&&el('boxContext').hidden&&el('cardContext').hidden,'right click discards the captured drag');
 assert(JSON.stringify(book.cards)===before&&selectedCards.has('b'),'cancel preserves the box and selection');
 rightClick(el('cardPanel'));assert(!el('cardContext').hidden,'next right click opens the normal menu');escape(el('cardContext'));
 el('boxNew').click();rightClick(el('canvas'));assert(!regionEnabled&&!regionNewCard&&el('boxContext').hidden&&el('cardContext').hidden,'cancel new box');
 startRegionOcr();escape(el('canvas'));assert(!regionEnabled&&!el('aiWorkDialog').open,'cancel OCR region before drawing');
 open('a');pointer('pointerdown',el('boxes'),.3,.3);pointer('pointermove',el('boxes'),.7,.7);el('canvas').dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true,cancelable:true}));
 assert(!regionEnabled&&!regionArea&&JSON.stringify(book.cards)===before&&!el('boxes').hasPointerCapture(7),'Escape cancels preview and releases capture');
 open('b');pointer('pointerdown',el('secondBoxes'),.3,.3);pointer('pointercancel',el('secondBoxes'),.5,.5);assert(!regionEnabled&&JSON.stringify(book.cards)===before,'pointer cancellation preserves box');
 open('a');pointer('pointerdown',el('boxes'),.1,.1);pointer('pointerup',el('boxes'),.1001,.1001);await pending;
 assert(JSON.stringify(book.cards)===before&&requests.filter(r=>r.route==='save').length===saves,'too-small region does not modify or save');
 // Use an offset spread and different image sizes to distinguish the clicked page from the reading position.
 book={...book,book:'manual',refs:['cover.svg','1.svg','2.svg'],page:1,view:{spreadView:true,reverseSpread:true,pairOffset:1},
       cards:{1:[{...card('first'),order:20}],2:[{...card('second'),rank:4}]}};
 show();el('secondPage').src='data:image/svg+xml,'+encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" width="800" height="1200"></svg>');
 await Promise.all([el('pic'),el('secondPage')].map(image=>image.decode()));zoom=.45;size();await pending;
 for(const mode of ['fit','fit-small','width',.45]){
  zoom=mode;size();
  const [a,b]=['pic','secondPage'].map(id=>el(id).getBoundingClientRect());
  assert(a.top===b.top&&a.bottom===b.bottom,'different resolutions share both edges at '+mode);
  assert(Math.abs(a.width-a.height*1000/1400)<.1&&Math.abs(b.width-b.height*800/1200)<.1,'each page keeps its own aspect at '+mode);
  if(mode==='fit'||mode==='fit-small')assert(a.width+b.width<=el('canvas').clientWidth+1&&a.height<=el('canvas').clientHeight+1,'entire spread fits');
  if(mode==='width')assert(Math.abs(a.width+b.width-el('canvas').clientWidth)<1,'spread fills available width');
 }
 function newBox(second){
  select(null,false);
  const image=el(second?'secondPage':'pic'),bounds=image.getBoundingClientRect();
  image.dispatchEvent(new MouseEvent('contextmenu',{bubbles:true,cancelable:true,button:2,clientX:bounds.left+bounds.width*.8,clientY:bounds.top+bounds.height*.8}));
  assert(el('boxNew').getClientRects().length&&!el('boxNew').disabled,'new box action available');
  el('boxNew').click();
  assert(book.page===1&&hasSecondPage()&&regionLayer===el(second?'secondBoxes':'boxes')&&regionNewCard,'start new box on clicked page without turning');
 }
 const editorClosed=()=>new Promise(resolve=>el('editor').addEventListener('close',resolve,{once:true}));
 const firstPage=JSON.stringify(book.cards[1]),start=requests.length;
 newBox(true);pointer('pointerdown',el('secondBoxes'),.2,.25);escape(el('canvas'));
 assert(!regionEnabled&&!el('editor').open&&book.cards[2].length===1,'cancel new second-page box');
 newBox(true);draw(el('boxes'));assert(!regionStart&&!el('editor').open,'ignore drag on other page');
 draw(el('secondBoxes'));await pending;
 const added=book.cards[2][1];
 assert(added&&added.order===5&&added.iw===800&&added.ih===1200&&close(added.bbox,[160,300,280,300]),'use second-page coordinates and order');
 assert(el('editor').open&&editingPage===2&&editing.id===added.id&&selectedCards.has(added.id),'edit newly created second-page card');
 assert(el('secondBoxes').querySelector('[data-card="'+added.id+'"]')&&!el('boxes').querySelector('[data-card="'+added.id+'"]'),'draw on correct layer');
 editorForm.elements.original.value='second-page edit';editorForm.elements.original.dispatchEvent(new Event('input',{bubbles:true}));
 await wait(230);await pending;const confirmed=editorClosed();el('confirmEditing').click();await confirmed;await pending;
 const writes=requests.slice(start).filter(r=>r.route==='save');
 assert(writes.length>=3&&writes.every(r=>r.args.card_page===2&&r.args.page===1)&&writes.at(-1).args.cards.at(-1).original==='second-page edit','creation, autosave and confirmation target the second page');
 assert(JSON.stringify(book.cards[1])===firstPage&&book.cards[2].length===2&&book.page===1&&hasSecondPage()&&reverseSpread&&pairOffset===1&&zoom===.45,'keep other page, reading direction, pair and zoom');
 assert(!requests.slice(start).some(r=>r.route==='reading-touch'),'no reading position change');
 reverseSpread=false;updateSpread();await el('secondPage').decode();size();
 newBox(false);draw(el('boxes'));await pending;
 assert(editingPage===1&&editing.order===21&&close(editing.bbox,[200,350,350,350])&&book.cards[2].length===2,'first page also keeps spread in the other reading direction');
 const closed=editorClosed();el('closeEditor').click();await closed;await pending;
 assert(book.page===1&&hasSecondPage()&&!reverseSpread&&requests.filter(r=>r.route==='save').at(-1).args.card_page===1,'keep spread after closing editor');
 book={...book,book:'empty-spread',cards:{},page:0,view:{spreadView:true,reverseSpread:false,pairOffset:0}};
 show();await Promise.all([el('pic'),el('secondPage')].map(image=>image.decode()));size();
 select(null,false);rightClick(el('secondPage'));el('boxNew').click();draw(el('secondBoxes'));await pending;
 assert(book.page===0&&hasSecondPage()&&editingPage===1&&editing.order===0&&book.cards[1].length===1&&!book.cards[0].length,'first card on a previously empty second page');
 const deleted=editorClosed();el('deleteEditing').click();
 assert(!el('editor').open&&!book.cards[1].length,'delete blank card on second page');
 rightClick(el('pic'));el('boxNew').click();draw(el('boxes'));
 await deleted;await pending;
 assert(el('editor').open&&editing===book.cards[0][0]&&editingPage===0,'a delayed close must not clear the new editor on the other page');
 const done=editorClosed();el('deleteEditing').click();await done;await pending;
 spreadView=false;show();await el('pic').decode();size();
 rightClick(el('pic'));el('boxNew').click();draw(el('boxes'));await pending;
 assert(el('editor').open&&editingPage===0&&book.cards[0].length===1&&!hasSecondPage(),'single-page new box still opens the card editor');
 el('closeEditor').click();await pending;
 assert(!requests.some(r=>['ocr-start','translation-start','api-translation-start'].includes(r.route)),'region assignment starts no AI jobs');
 assert(!testErrors.length,testErrors.join('; '));document.body.innerHTML='<pre id="test-result">PASS: card context region entry, new/replaced box, first/second page coordinates, unchanged spread/content, autosave, wrong-page exclusion, Escape/pointer cancel and tiny-drag preservation</pre>';
})().catch(error=>{document.body.innerHTML='<pre id="test-result"></pre>';el('test-result').textContent='FAIL: '+error.stack+'\n'+testErrors.join('\n');});
