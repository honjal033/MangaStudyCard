const wait=ms=>new Promise(r=>setTimeout(r,ms));
const assert=(v,m)=>{if(!v)throw Error(m);};
(async()=>{
 await wait(100);hideLibrary();
 const original={id:'a',original:'source',reading:'reading',translation:'KO',note:'KO note',bbox:[90,100,250,220],iw:1000,ih:1400};
 book={book:'fixture',title:'Languages',series:'Test',volume:'1',refs:['1.svg','2.svg'],page:0,mode:'right',view:{spreadView:true,reverseSpread:false,pairOffset:0},cards:{0:[structuredClone(original)],1:[{...structuredClone(original),id:'b'}]},source_language:'ja',target_language:'ko',language_catalog:{ja:['ko']},language_revision:1};
 let saved=structuredClone(book),deletes=0;
 const originalFetch=window.fetch;
 const metadata=()=>({source_language:saved.source_language,target_language:saved.target_language,language_catalog:saved.language_catalog,language_revision:saved.language_revision});
 function bank(c){const d=structuredClone(c.language_data||{}),entry=d[saved.source_language]??={};entry.original=c.original||'';(entry.translations??={})[saved.target_language]={reading:c.reading||'',translation:c.translation||'',note:c.note||''};return d;}
 function counts(){const stats={};for(const c of Object.values(saved.cards).flat())for(const [src,e] of Object.entries(bank(c))){const stat=stats[src]??={original:0,targets:{}};stat.original+=!!e.original;for(const [dst,t] of Object.entries(e.translations||{})){const n=stat.targets[dst]??={reading:0,translation:0,note:0};n.reading+=!!t.reading;n.translation+=!!t.translation;n.note+=!!t.note;}}return {...metadata(),counts:stats};}
 window.fetch=async(url,options)=>{
  const args=JSON.parse(options?.body||'{}');let result;
  if(url==='/load')result=structuredClone(saved);
  else if(url==='/save'){
   if(args.cards){assert(args.language_revision===saved.language_revision,'save uses active revision');saved.cards[args.card_page]=structuredClone(args.cards);}
   result={};
  }else if(url==='/card-languages'){
   if(args.action!=='get'){
    assert(args.language_revision===saved.language_revision,'switch uses current revision');
    let src=args.source_language,dst=args.target_language;const all=Object.values(saved.cards).flat(),banks=all.map(bank);
    if(args.action==='rename_source'){
     const from=args.from_source;
     saved.language_catalog[src]=saved.language_catalog[from];delete saved.language_catalog[from];
     for(const data of banks){
      data[src]=data[from];delete data[from];
      if(src==='en')for(const text of Object.values(data[src].translations))text.reading='';
     }
    }
    if(args.action==='delete_target'){deletes++;saved.language_catalog[src]=saved.language_catalog[src].filter(t=>t!==dst);for(const d of banks)delete d[src]?.translations?.[dst];src=saved.source_language;dst=saved.language_catalog[src]?.includes(saved.target_language)?saved.target_language:saved.language_catalog[src]?.[0]||'ko';}
    if(args.action==='delete_source'){deletes++;delete saved.language_catalog[src];for(const d of banks)delete d[src];src=Object.keys(saved.language_catalog)[0]||src;dst=saved.language_catalog[src]?.[0]||'ko';}
    for(let i=0;i<all.length;i++){const c=all[i],d=banks[i];if(args.action==='select'&&!d[src]&&args.copy_original)d[src]={original:c.original,reading:'',translations:{}};const entry=d[src]||{},target=entry.translations?.[dst]||{};Object.assign(c,{language_data:d,original:entry.original||'',reading:target.reading||'',translation:target.translation||'',note:target.note||''});}
    if(!(saved.language_catalog[src]??=[]).includes(dst))saved.language_catalog[src].push(dst);
    Object.assign(saved,{source_language:src,target_language:dst,language_revision:saved.language_revision+1});
   }result=counts();
  }else return originalFetch(url,options);
  requests.push({route:url.slice(1),args});return new Response(JSON.stringify(result),{status:200});
 };
 show();await Promise.all([el('pic'),el('secondPage')].map(n=>n.decode()));size();await BoxTranslations.reload();await wait(80);
 assert(!el('cardLanguagesButton').hidden,'language manager in card settings');
 await el('cardLanguagesButton').onclick();assert(el('cardLanguagesDialog').open,'manager opens');
 const applyRect=el('languageApply').getBoundingClientRect(),settingsRect=el('languageListButton').getBoundingClientRect();assert(Math.abs(applyRect.top-settingsRect.top)<2&&settingsRect.left>applyRect.right,'language settings and switch are side by side');
 const rect=el('cardLanguagesDialog').getBoundingClientRect();assert(rect.width<innerWidth&&rect.height<innerHeight,'language dialog fits viewport');
 assert(el('languageStored').textContent.includes('원문 2'),'whole-file counts include both pages');
 assert(el('languageStored').querySelector('.language-target-row small').textContent.includes('음역 2'),'reading count belongs to language pair');
 assert(!el('editorSourceLanguage')&&!el('editorTargetLanguage')&&!el('editorLanguageManage')&&!el('editorLanguages'),'card editor has no language settings controls');
 assert(!document.querySelector('[data-source-preset]'),'no automatic English preset');
 const values=id=>[...el(id).options].map(n=>n.value).filter(Boolean).join(',');
 assert(values('languageSource')==='ja'&&values('languageTarget')==='ko','only Japanese source and Korean target by default');
 assert(el('languageSource').selectedOptions[0].textContent==='ja - 일본어','code before language name');
 for(const id of ['cardLanguagesButton','languageListButton','boxTranslationSettings','btRulesSettings']){
  const button=el(id);assert(button.firstElementChild?.classList.contains('settings-action-icon')&&!button.textContent.includes('…'),'leading gear without ellipsis: '+id);
 }
 const openList=()=>el('languageListButton').onclick();
 const closeList=()=>el('languageListClose').onclick();
 const add=async(code,name,source,target)=>{el('languageAddCode').value=code;el('languageAddName').value=name;el('languageAddSource').checked=source;el('languageAddTarget').checked=target;await el('languageAddForm').onsubmit({preventDefault(){}});};
 const role=(code,kind)=>document.querySelector('#languageListRows tr[data-code="'+code+'"] input[data-role="'+kind+'"]');
 const choose=async(src,dst)=>{el('languageSource').value=src;el('languageTarget').value=dst;await el('languageForm').onsubmit({preventDefault(){}});};
 await openList();assert(el('languageListDialog').open,'separate role settings opens');
 const replaceCode=async(from,to)=>{const picker=role(from,'source').closest('tr').querySelector('select');picker.value=to;await picker.onchange();};
 const unchangedBook=JSON.stringify(saved);
 await replaceCode('ja','en');await closeList();await openList();
 assert(!role('ja','source')&&role('en','source').checked&&!role('en','target').checked&&role('ko','target').checked&&JSON.stringify(saved)===unchangedBook,'replace preference code and retain roles without editing book');
 await replaceCode('en','ja');
 assert(el('languageCodeChoices').children.length>450,'embedded code choices available offline');
 for(const [code,name] of [['ja','일본어'],['ko','한국어'],['en','영어'],['ENG','영어']]){el('languageAddCode').value=code;el('languageAddCode').oninput();assert(el('languageAddName').value===name,'code auto-fills language: '+code);}
 const requestCount=requests.length;await add('zz','fake',true,true);assert(el('languageCodeError').textContent.includes('존재하지 않는')&&el('languageAddName').value===''&&requests.length===requestCount,'invalid code refused before save');
 await add('e!n','fake',true,true);assert(requests.length===requestCount,'invalid punctuation is not silently stripped');
 let before=JSON.stringify(saved),requestsBefore=requests.length;
 await add('en','영어',false,true);
 assert([...document.querySelectorAll('#languageListRows tbody tr')].map(n=>n.dataset.code).join(',')==='en,ja,ko','code-sorted selected languages');
 assert(JSON.stringify(saved)===before&&requests.slice(requestsBefore).every(r=>r.route==='ui-settings'),'role preferences never edit card contents');
 await closeList();assert(values('languageSource')==='ja'&&values('languageTarget')==='en,ko','target-only language not available as source');
 await openList();role('en','source').click();await closeList();assert(values('languageSource')==='en,ja','both role checks work independently');
 await choose('ja','en');
 assert(book.target_language==='en'&&!book.cards[0][0].translation&&book.cards[0][0].reading===''&&book.cards[0][0].language_data.ja.translations.ko.reading==='reading','target switch hides and preserves ja-ko reading');
 assert(book.cards[1][0].language_data.ja.translations.ko.translation==='KO','inactive translation retained on second page');
 assert(!document.querySelector('.card-row[data-field="translation"]'),'empty target translation rows hidden');
 assert([...document.querySelectorAll('[data-select="btField"]')].at(-1).textContent==='en','subtitle language glyph follows target');
 el('languageClose').click();edit(book.cards[0][0],0);
 assert(el('editor').querySelector('textarea[name="translation"]').parentElement.textContent.includes('en - 영어'),'editor labels code-name');
 el('editor').querySelector('form').elements.translation.value='English';el('editor').querySelector('form').elements.note.value='English note';
 closeAndSaveEditor();await pending;await el('cardLanguagesButton').onclick();assert(!el('editor').open&&el('cardLanguagesDialog').open,'top card settings opens unified manager after closing editor');
 assert(saved.cards[0][0].translation==='English','editor input saved before opening manager');
 await choose('ja','ko');assert(book.cards[0][0].reading==='reading'&&book.cards[0][0].translation==='KO','return to Korean retained');
 await choose('ja','en');assert(book.cards[0][0].translation==='English'&&book.cards[0][0].note==='English note','return to English retained');
 await choose('en','ko');assert(book.cards[0][0].original==='source'&&!book.cards[0][0].reading&&!book.cards[0][0].translation,'new source copies original only');
 el('languageClose').click();edit(book.cards[0][0],0);el('editor').querySelector('form').elements.original.value='English source';
 closeAndSaveEditor();await pending;await el('cardLanguagesButton').onclick();await choose('ja','en');
 before=JSON.stringify(saved);await openList();await document.querySelector('#languageListRows tr[data-code="en"] button').onclick();await closeList();
 assert(JSON.stringify(saved)===before&&book.target_language==='en','removing registered language preserves file language and text banks');
 assert(el('languageTarget').value===''&&el('languageApply').disabled&&el('languageSelectionHint').textContent.includes('en - 영어'),'removed active choice has hint, no silent fallback');
 await openList();await add('en','영어',true,true);await add('en','duplicate',true,false);
 assert(el('languageListStatus').textContent.includes('이미 추가'),'duplicate blocked');
 await closeList();assert(el('languageTarget').value==='en','re-add restores current choice');
 await choose('ja','ko');
 window.confirm=()=>false;await el('languageStored').querySelector('[data-delete="target"][data-source="ja"][data-target="en"]').onclick();assert(!deletes,'cancel deletion preserves language');
 window.confirm=()=>true;await el('languageStored').querySelector('[data-delete="target"][data-source="ja"][data-target="en"]').onclick();assert(deletes===1&&!book.cards[0][0].language_data.ja.translations.en,'target removed across file');
 assert(book.cards[0][0].translation==='KO'&&book.cards[0][0].language_data.en.original==='English source','deletion preserves other languages');
 await el('languageStored').querySelector('[data-delete="source"][data-source="en"]').onclick();assert(deletes===2&&!book.cards[0][0].language_data.en,'source branch bulk deletion');
 await openList();before=JSON.stringify(saved);
 let failSettings=true;const goodFetch=window.fetch;
 window.fetch=(url,options)=>url==='/ui-settings'&&JSON.parse(options?.body||'{}').card_language_options&&failSettings?Promise.resolve(new Response('test save failed',{status:500})):goodFetch(url,options);
 role('ja','target').click();await closeList();assert(el('languageListDialog').open&&!el('languageListRetry').hidden,'save failure keeps changes and dialog');
 failSettings=false;await el('languageListRetry').onclick();await closeList();assert(!el('languageListDialog').open,'retry persists before close');window.fetch=goodFetch;
 await openList();for(const row of [...document.querySelectorAll('#languageListRows tbody tr')])await row.querySelector('button').onclick();await closeList();
 assert(!values('languageSource')&&!values('languageTarget')&&JSON.stringify(saved)===before,'empty selection list does not remove stored cards');
 await openList();
 const switchSource=async code=>{el('currentBookSource').value=code;el('currentBookSource').onchange();await el('applyBookSource').onclick();};
 const originalJa=structuredClone(book.cards[0][0]);
 assert(el('currentBookSource').value==='ja'&&el('applyBookSource').disabled,'current file is shown even before enabling a language');
 await switchSource('en');
 assert(book.source_language==='en'&&book.target_language==='ko'&&role('en','source').checked&&role('ko','target').checked,'direct English choice registers missing options and selects en-ko');
 assert(book.cards[0][0].original===originalJa.original&&book.cards[0][0].id===originalJa.id,'existing text is relabeled');
 assert(!book.language_catalog.ja&&Object.values(book.cards).flat().every(c=>!c.language_data.ja&&c.language_data.en.original&&c.reading===''),'rename across both pages without an empty source');
 for(const key of ['translation','note'])assert(book.cards[0][0][key]===originalJa[key],'source replacement preserves '+key);
 assert(el('storedBookSource').value==='en'&&el('applyBookSource').disabled,'source refreshed after replacement');
 await closeList();
 assert(!el('languageStored').querySelector('[data-rename=ja]'),'retired language disappears from stored cards');
 await el('languageStored').querySelector('[data-rename=en]').onclick();
 assert(el('languageOptions').hidden&&!el('languageAddForm').getClientRects().length,'replacement has no add-language form');
 await switchSource('ja');
 assert(!el('languageListDialog').open&&el('cardLanguagesDialog').open,'return to updated card settings');
 await el('languageStored').querySelector('[data-rename=ja]').onclick();
 assert(el('storedBookSource').value==='ja'&&el('currentBookSource').value==='en'&&!el('applyBookSource').disabled,'Japanese row offers direct English replacement');
 assert(el('currentSourceHint').textContent.includes('2개')&&el('currentSourceHint').textContent.includes('음역'),'scope and reading reset visible');
 const search=value=>{el('sourceSearch').value=value;el('sourceSearch').dispatchEvent(new Event('input'));};
 const prior=JSON.stringify(saved);
 for(const query of ['영어','English','EN','eng']){
  search(query);assert(el('currentBookSource').value==='en'&&!el('applyBookSource').disabled,'destination search '+query);
 }
 search('없는언어');assert(el('applyBookSource').disabled&&!el('currentBookSource').options.length,'no stale selection on empty result');
 search('일본어');assert(el('currentBookSource').value==='ja'&&el('applyBookSource').disabled,'same source disabled');
 search('');assert(el('currentBookSource').options.length>450&&el('currentBookSource').value==='en'&&JSON.stringify(saved)===prior,'clear restores list without saving');
 await closeList();
 for(const key of ['id','original','translation','note'])assert(book.cards[0][0][key]===originalJa[key],'source replacement preserves '+key);
 el('languageCloseX').click();assert(!el('cardLanguagesDialog').open,'top-right X closes manager');
 const a={...structuredClone(original),language_data:{ja:{original:'source',reading:'reading',translations:{ko:{translation:'KO',note:'KO note'},en:{translation:'First',note:'one'}}}}};
 const b={...structuredClone(a),id:'b',language_data:{ja:{original:'source',reading:'reading',translations:{ko:{translation:'KO',note:'KO note'},en:{translation:'Second',note:'two'}}}}};
 const merged=mergeCardData([a,b]);assert(merged.language_data.ja.translations.en.translation==='First Second'&&merged.language_data.ja.translations.en.note==='one\ntwo','merge preserves inactive languages too');assert(!Object.hasOwn(merged.language_data.ja,'reading')&&merged.language_data.ja.translations.ko.reading==='reading reading','merged legacy readings become ja-ko');
 assert(!requests.some(r=>['translation-start','ocr-start'].includes(r.route)),'language editing never starts AI');
 assert(!testErrors.length,testErrors.join('; '));document.body.innerHTML='<pre id="test-result">PASS: language manager counts/switch/delete/cancel, source isolation, role checklist persistence, leading gear, editor autosave and toolbar manager, card/subtitle labels, two-page retention and multilingual merge</pre>';
})().catch(error=>{document.body.innerHTML='<pre id="test-result"></pre>';el('test-result').textContent='FAIL: '+error.stack+'\n'+testErrors.join('\n');});
