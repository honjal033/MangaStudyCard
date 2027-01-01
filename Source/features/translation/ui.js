/** translation — dependencies: cardDocument, cardRender, imports, regions, selection, session, sync, transport. */
ReaderApp.define("translation", app => {
let translationWatchActive, translationBook, reviewJob, reviewBooks, lastBatchReview, translationSetupRequest;
let reviewFinished=Promise.resolve();
function startTranslation(mode='page',cardId=null) {
 app.session.el('toolsDialog').close();
 if(translationWatchActive){app.imports.host.postMessage('progress-translation');return;}
 app.regions.stopRegion();
 const targets=cardId?[cardId]:app.selection.visibleCardEntries().filter(({card})=>app.session.selectedCards.has(card.id)&&String(card.original||'').trim()).map(({card})=>card.id);
 translationSetupRequest=app.session.book?{book:app.session.book.book,page:app.session.book.page,cards:targets,language_revision:app.session.book.language_revision}:null;
 app.session.el('translationSetupForm').reset();app.session.el('translationScopeFields').disabled=!app.session.book;app.session.el('translateSelected').disabled=!app.session.book||!targets.length;
 app.session.el('translationSetupForm').elements.translationScope.value=(mode==='card'||mode==='cards')&&targets.length?'cards':mode==='book'?'book':'page';
 app.session.el('translationSetupStart').disabled=!app.session.book;app.session.el('translationOverwrite').disabled=!app.session.book;app.session.el('correctionsButton').hidden=!app.session.book;app.session.el('commonCorrectionsButton').hidden=!app.session.book;
 app.session.el('translationSetupTarget').textContent=app.session.book?(app.session.book.title||app.session.book.series||'현재 책')+' · '+(app.session.book.page+1)+'페이지 · 선택 카드 '+targets.length+'개 · '+(app.session.book.source_language||'ja')+'-'+(app.session.book.target_language||'ko'):'번역할 책을 먼저 열어 주세요.';
 app.session.el('translationSetupError').textContent='';if(!app.session.el('translationSetupDialog').open)app.session.el('translationSetupDialog').showModal();
}

async function runTranslation(request) {
    translationWatchActive=true;
    translationBook = request.book;
    let comparisonJob=null;
    app.session.el('translationDone').textContent='닫기';
    app.session.el('translationDone').onclick=()=>{app.session.el('translationDialog').close();};
    app.session.el('translationDone').hidden = false;
    app.session.el('translationDone').textContent='접기 · 작업 계속';
    app.session.el('translationStop').hidden = false;
    app.session.el('translationStop').disabled = false;
    app.session.el('translationErrors').textContent = '';
    app.session.el('translationMessage').textContent = '준비 중';
    app.session.el('translationProgress').removeAttribute('value');
    try {
        await app.session.pending;
        let state = await app.transport.api('translation-start',request);
        comparisonJob=state.id;
        if(state.running||state.total||state.errors.length)app.imports.host.postMessage('progress-translation');
        while (true) {
            app.session.el('translationMessage').textContent = state.message + ' · ' + state.completed + '/' + state.total;
            app.session.el('translationProgress').max = Math.max(1,state.total);
            app.session.el('translationProgress').value = state.completed;
            app.session.el('translationErrors').textContent = state.errors.map(e=>(e.page===undefined?'':(e.page+1)+'페이지 · ')+e.message).join(String.fromCharCode(10));
            if (!state.running) break;
            await new Promise(resolve=>setTimeout(resolve,800));
            state = await app.transport.api('translation-status',{});
        }
        if(app.session.book?.book===translationBook){const updated=await app.transport.api('load',{book:translationBook});if(app.session.book?.book===translationBook){app.cardDocument.replaceCards(updated);app.cardRender.render();}}
        if(state.review_required){app.session.el('translationDialog').close();await showTranslationReview(comparisonJob,[{book:translationBook,job:comparisonJob}]);}
        else if(!state.errors.length){app.session.el('translationDialog').close();app.transport.message(state.message);}
        return state;
    } catch(error) {app.transport.message(error.message);}
    finally {translationWatchActive=false;app.session.el('translationStop').hidden=true;app.session.el('translationDone').hidden=false;app.session.el('translationDone').textContent='닫기';}
}

async function showTranslationReview(jobId=null, books=null) {
    const dialog=app.session.el('reviewDialog');
    if(dialog.open)return;
    // A dialog's close event is queued. Finish its job before reusing the same dialog.
    await reviewFinished;
    reviewJob=typeof jobId==='string'?jobId:null;
    app.session.el('toolsDialog').close();
    const targets=books?[...books]:[{book:app.session.book?.book,job:reviewJob}];
    if(!targets[0]?.book)return;
    reviewBooks=targets;
    await app.session.pending;
    const container = app.session.el('reviewItems');
    try {
        const items=[];
        for(const target of targets){
            const proposals=await app.transport.api('translation-proposals',{book:target.book});
            if(reviewBooks!==targets)return;
            items.push(...proposals.filter(item=>!target.job||item.job===target.job).map(item=>({...item,book:target.book})));
        }
        if(!items.length)return;
        container.replaceChildren();
        app.session.el('reviewMessage').textContent='';
        for(const item of items) {
            const section=document.createElement('section');section.className='proposal';
            const label=document.createElement('label');
            const checkbox=document.createElement('input');checkbox.type='checkbox';checkbox.checked=true;checkbox.value=item.id;checkbox.dataset.proposalBook=item.book;
            label.append(checkbox,document.createTextNode((item.page+1)+'페이지 · '+item.engine));
            section.append(label);
            if(!('original' in item.after)){
                const original=document.createElement('p');original.textContent=app.cardRender.cardFieldLabel('original',item)+' '+item.original;section.append(original);
            }
            const comparison=document.createElement('div');comparison.className='translation-comparison';
            const kind='translation' in item.after?'번역':'reading' in item.after?'음역':'주석';
            for(const [key,action] of [['before','discard'],['after','approve']]){
                const column=document.createElement('div');column.className='comparison-column';
                const heading=document.createElement('h4');heading.textContent=(key==='before'?'기존 ':'새 ')+kind;column.append(heading);
                for(const field of ['original','reading','translation','note']){
                    if(!(field in item.after))continue;
                    const row=document.createElement('p');const name=app.cardRender.cardFieldLabel(field,item);
                    row.textContent=name+' '+(item[key][field]||'(비어 있음)');column.append(row);
                }
                const choose=document.createElement('button');choose.textContent=key==='before'?'기존 유지':'original' in item.after?'교정 원문과 새 번역 사용':'새 '+kind+' 사용';
                choose.onclick=()=>reviewTranslations(action,[item.id]);column.append(choose);comparison.append(column);
            }
            section.append(comparison);
            container.append(section);
        }
        dialog.showModal();
        reviewFinished=new Promise(resolve=>dialog.addEventListener('close',()=>resolve(finalizeComparison()),{once:true}));
    }catch(error){app.transport.message(error.message);}
}

async function reviewTranslations(action, selectedIds) {
    const dialog=app.session.el('reviewDialog'),container=app.session.el('reviewItems');
    if(!dialog.open||app.session.el('approveTranslations').disabled)return;
    const selected=[...container.querySelectorAll('input')].filter(n=>selectedIds?selectedIds.includes(n.value):n.checked);
    const message=app.session.el('reviewMessage');
    if(!selected.length){message.textContent='처리할 번역안을 선택해 주세요.';return;}
    const controls=dialog.querySelectorAll('button,input');
    controls.forEach(node=>node.disabled=true);
    message.textContent='';
    try{
        const result={applied:0,conflicts:[]};
        for(const book of new Set(selected.map(n=>n.dataset.proposalBook))){
            const rows=selected.filter(n=>n.dataset.proposalBook===book);
            const part=await app.transport.api('translation-review',{book,ids:rows.map(n=>n.value),action});
            result.applied+=part.applied;result.conflicts.push(...part.conflicts);
            for(const row of rows)if(!part.conflicts.includes(row.value))row.closest('.proposal').remove();
        }
        const summary=result.conflicts.length
            ? result.conflicts.length+'개 카드는 생성 이후 원문이나 번역이 수정되어 적용하지 않았습니다.'
            : action==='approve'?result.applied+'개 카드에 적용했습니다.':'선택한 번역안을 버렸습니다.';
        // Closing finalizes unchecked proposals and refreshes the reader once.
        const finishSelection=action==='approve'&&!selectedIds;
        if(!result.conflicts.length&&(finishSelection||!container.querySelector('.proposal'))){
            dialog.close();
            app.transport.message(summary);
            return;
        }
        message.textContent=summary;
        app.sync.readerUpdates.postMessage({changed:true});
        await app.sync.refreshReaderCards();
    }catch(error){message.textContent=error.message;}
    finally{controls.forEach(node=>node.disabled=false);}
}

async function finalizeComparison(){
 const targets=reviewBooks?[...reviewBooks]:[];
 reviewBooks=null;
 reviewJob=null;
 try{
  for(const target of targets)await app.transport.api('translation-finalize',target);
 }catch(error){app.transport.message('남은 번역안 정리를 완료하지 못했습니다. 기존 번역은 유지하며, 다음에 해당 작품을 열 때 다시 정리합니다. '+error.message);}
 app.sync.readerUpdates.postMessage({changed:true});
 await app.sync.refreshReaderCards();
}

function populateLoras(config){
    const select=app.session.el('loraSelect');
    select.replaceChildren(new Option('기본 모델만 사용',''));
    for(const item of config.lora_options||[])select.add(new Option(item.name,item.path));
    select.value=config.lora||'';
    if(config.lora && !select.value)app.session.el('engineMessage').textContent='저장된 LoRA를 찾을 수 없습니다. 사용할 항목을 다시 선택해 주세요.';
}
return {
get translationWatchActive(){return translationWatchActive;}, set translationWatchActive(value){translationWatchActive=value;},
get translationBook(){return translationBook;}, set translationBook(value){translationBook=value;},
get reviewJob(){return reviewJob;}, set reviewJob(value){reviewJob=value;},
get reviewBooks(){return reviewBooks;}, set reviewBooks(value){reviewBooks=value;},
get lastBatchReview(){return lastBatchReview;}, set lastBatchReview(value){lastBatchReview=value;},
get translationSetupRequest(){return translationSetupRequest;}, set translationSetupRequest(value){translationSetupRequest=value;},
get startTranslation(){return startTranslation;}, set startTranslation(value){startTranslation=value;},
runTranslation,
showTranslationReview,
reviewTranslations,
finalizeComparison,
populateLoras,
mount(){
translationWatchActive = false;
translationBook = null;
reviewJob = null;
reviewBooks = null;
lastBatchReview = null;
translationSetupRequest = null;
app.session.el('translationSetupCancel').onclick=()=>app.session.el('translationSetupDialog').close();
app.session.el('translationSetupDialog').addEventListener('close',()=>{if(!app.session.el('translationSetupDialog').open)translationSetupRequest=null;});
app.session.el('translationSetupForm').onsubmit=event=>{
 event.preventDefault();if(!translationSetupRequest)return;
 const mode=event.currentTarget.elements.translationScope.value;
 if(mode==='cards'&&!translationSetupRequest.cards.length){app.session.el('translationSetupError').textContent='번역할 카드를 선택해 주세요.';return;}
 const request={...translationSetupRequest,mode,overwrite:app.session.el('translationOverwrite').checked,auto_detect:app.session.el('translationOverwrite').checked};
 if(mode!=='cards')delete request.cards;
 app.session.el('translationSetupDialog').close();runTranslation(request);
};
app.session.el('translationStop').onclick=async()=>{
    app.session.el('translationStop').disabled=true;
    try{await app.transport.api('translation-cancel',{});}
    catch(error){app.session.el('translationMessage').textContent=error.message;app.session.el('translationStop').disabled=false;}
};
app.session.el('translationDialog').oncancel=event=>{
    if(app.session.el('translationDone').hidden)event.preventDefault();
};
app.session.el('approveTranslations').onclick=()=>reviewTranslations('approve');
app.session.el('discardTranslations').onclick=()=>reviewTranslations('discard');
app.session.el('reviewDialog').oncancel=event=>{if(app.session.el('approveTranslations').disabled)event.preventDefault();};
app.session.el('closeReview').onclick=()=>app.session.el('reviewDialog').close();
const engineForm = app.session.el('engineForm');
const modelSelect = app.session.el('translationModelSelect');
const refreshModels = app.session.el('refreshTranslationModels');

function populateModels(models, selectedPath) {
    modelSelect.replaceChildren(new Option(models.length ? '모델 선택' : '폴더에 GGUF 모델 없음', ''));
    for (const model of models) {
        const option = new Option(model.name, model.path);
        if (model.executable) option.dataset.executable = model.executable;
        modelSelect.add(option);
    }
    if (models.some(model => model.path === selectedPath)) modelSelect.value = selectedPath;
}

refreshModels.onclick = async () => {
    const folder = engineForm.elements.model_folder.value;
    const message = app.session.el('engineMessage');
    refreshModels.disabled = true;
    populateModels([], '');
    try {
        const config = await app.transport.api('translation-settings', {model_folder: folder});
        if (!engineForm.closest('dialog').open || engineForm.elements.model_folder.value !== folder) return;
        const model = engineForm.elements.model.value;
        populateModels(config.models, model === config.model ? config.active_model_path : model);
        message.textContent = '';
    } catch (error) {
        message.textContent = error.message;
    } finally {
        refreshModels.disabled = false;
    }
};
engineForm.elements.model_folder.oninput = () => populateModels([], '');
engineForm.elements.model.oninput = () => { modelSelect.value = ''; };
modelSelect.onchange = () => {
    if (!modelSelect.value) return;
    const option = modelSelect.selectedOptions[0];
    engineForm.elements.model.value = modelSelect.value;
    engineForm.elements.name.value = option.text.split(/[\\/]/).pop().replace(/\.gguf$/i, '');
    if (option.dataset.executable) engineForm.elements.executable.value = option.dataset.executable;
    engineForm.elements.lora.value = '';
};
app.session.el('refreshLoras').onclick=async()=>{
    try{const selected=app.session.el('loraSelect').value;const config=await app.transport.api('translation-settings',{});config.lora=selected;app.session.el('engineMessage').textContent='';populateLoras(config);}
    catch(error){app.session.el('engineMessage').textContent=error.message;}
};
app.session.el('translationSettings').onclick=async()=>{
    app.session.el('toolsDialog').close();
    try{
        const config=await app.transport.api('translation-settings',{});
        app.session.el('engineConfigPath').textContent=config.config_path||'Configs/translation-engine.json';
        for(const key of ['name','executable','model','model_folder'])engineForm.elements[key].value=config[key];
        engineForm.elements.batch_size.value = Number(config.batch_size) === 4 ? '4' : '1';
        app.session.el('engineMessage').textContent='';
        populateModels(config.models, config.active_model_path);
        populateLoras(config);
        app.session.el('engineDialog').showModal();
    }catch(error){app.transport.message(error.message);}
};
app.session.el('engineForm').onsubmit=async event=>{
    event.preventDefault();
    const config=Object.fromEntries(new FormData(event.target).entries());
    try{await app.transport.api('translation-configure',config);app.session.el('engineDialog').close();}
    catch(error){app.session.el('engineMessage').textContent=error.message;}
};
app.session.el('closeEngine').onclick=()=>app.session.el('engineDialog').close();
}
};
});
