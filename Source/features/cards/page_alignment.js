/** pageAlignment — dependencies: bookmarks, cardDocument, cardRender, session, sync, transport, viewer. */
ReaderApp.define("pageAlignment", app => {
 const el = id => app.session.el(id);
 let draft = null;

 function preview() {
  const page = el('alignmentPages').selectedIndex;
  const {refs, sources, slots, captions, book, newImages} = draft;
  const source = slots[page], image = el('alignmentImage');
  el('alignmentFilename').textContent = refs[page] || '연결할 이미지 없음';
  image.hidden = page >= refs.length;
  if (image.hidden) image.removeAttribute('src');
  else image.src = (newImages ? '/alignment-image/' : '/image/') + encodeURIComponent(book) + '/' + page;
  el('alignmentSource').textContent = source == null ? '빈 자막 페이지' : '원래 ' + (source + 1) + '쪽 · ' + sources[source];
  el('alignmentCaptions').replaceChildren(...(captions[source] || []).map(text => {
   const item = document.createElement('li'); item.textContent = text; return item;
  }));
  el('alignmentEarlier').disabled = page <= 0;
  el('alignmentLater').disabled = page >= slots.length - 1;
  const count = el('alignmentCount').valueAsNumber;
  const validCount = Number.isInteger(count) && count >= 1 && count <= Math.max(refs.length, sources.length);
  el('alignmentInsert').disabled = !validCount;
  el('alignmentDelete').disabled = !validCount || page + count > slots.length;
 }

 function removedCards() {
  const retained = new Set(draft.slots.slice(0, draft.refs.length));
  return Object.entries(draft.captions).reduce((sum, [page, cards]) =>
   sum + (retained.has(Number(page)) ? 0 : cards.length), 0);
 }

 function matchByName() {
  const {refs, sources, slots, undo} = draft;
  const byName = new Map(sources.map((name, i) => [name, i]));
  const matched = refs.map(name => {
   const index = byName.get(name);
   byName.delete(name);
   return index ?? null;
  });
  // Never drop orphaned subtitles just because a file was renamed or removed.
  undo.push({slots:slots.slice(), page:el('alignmentPages').selectedIndex});
  draft.slots = matched.concat([...byName.values()]);
  render(byName.size ? refs.length : Math.max(0, matched.findIndex((slot,i) => slot !== i)));
 }

 function render(page) {
  const {refs, slots, captions, occupied, undo} = draft;
  const options = document.createDocumentFragment();
  for (const [index, source] of slots.entries()) {
   const target = index < refs.length ? (index + 1) + '쪽' : '이미지 없음';
   const label = source == null ? '빈 쪽' : '원래 ' + (source + 1) + '쪽 · 자막 ' + (captions[source]?.length || 0) + '개';
   options.append(new Option(target + '  ←  ' + label, String(index)));
  }
  const list = el('alignmentPages');
  list.replaceChildren(options);
  list.selectedIndex = Math.max(0, Math.min(page, slots.length - 1));
  preview();
  const overflow = slots.slice(refs.length).filter(i => occupied.has(i)).length;
  const changed = draft.newImages || refs.some((_, i) => slots[i] !== i);
  const deleted = removedCards();
  el('alignmentStatus').textContent = overflow ? '이미지와 연결되지 않은 자막이 ' + overflow + '쪽 있습니다. 앞으로 옮기거나 필요 없는 쪽을 삭제해 주세요.'
   : deleted ? '저장하면 자막 ' + deleted + '개가 삭제됩니다.'
   : changed ? '저장하면 이 배치로 적용됩니다.' : '';
  el('alignmentSave').disabled = !changed || !!overflow;
  el('alignmentUndo').disabled = !undo.length;
 }

 function edit(action) {
  const page = el('alignmentPages').selectedIndex, count = el('alignmentCount').valueAsNumber;
  const {slots, undo, refs} = draft;
  undo.push({slots:slots.slice(), page});
  let next = page;
  if (action === 'insert') draft.slots = slots.slice(0,page).concat(Array(count).fill(null), slots.slice(page));
  else if (action === 'delete') slots.splice(page, count);
  else {
   next += action === 'earlier' ? -1 : 1;
   [slots[page], slots[next]] = [slots[next], slots[page]];
  }
  while (draft.slots.length < refs.length) draft.slots.push(null);
  while (draft.slots.length > refs.length && draft.slots.at(-1) === null) draft.slots.pop();
  render(next);
 }

 async function open(page, book = app.session.book?.book, reopen = null) {
  if (!book || el('pageAlignmentDialog').open) return;
  const dialog = el('pageAlignmentDialog'), state = {book, reopen, undo:[], saving:false};
  draft = state;
  el('boxContext').hidden = true;
  el('alignmentPages').replaceChildren();
  el('alignmentImage').hidden = true;
  el('alignmentImage').removeAttribute('src');
  el('alignmentFilename').textContent = el('alignmentSource').textContent = '';
  el('alignmentCaptions').replaceChildren();
  el('alignmentInfo').hidden = el('alignmentMatch').hidden = el('alignmentRetry').hidden = true;
  el('alignmentSave').textContent = reopen ? '저장하고 열기' : '저장';
  el('alignmentControls').disabled = el('alignmentSave').disabled = true;
  el('alignmentStatus').textContent = '페이지를 불러오는 중…';
  dialog.showModal();
  try {
   await app.session.pending;
   await window.BoxTranslations?.flush();
   const data = await app.transport.api('subtitle-page-layout', {book});
   if (draft !== state || !dialog.open) return;
   const {refs, sources} = data;
   const firstChange = refs.findIndex((ref,i) => ref !== sources[i]);
   const newImages = refs.length !== sources.length || firstChange >= 0;
   const slots = Array.from({length:Math.max(refs.length,sources.length)}, (_,i) => i < sources.length ? i : null);
   Object.assign(state, data, {slots, newImages, occupied:new Set(data.occupied)});
   if (newImages) {
    const names = new Set(sources);
    const match = names.size === sources.length && new Set(refs).size === refs.length && refs.some(name => names.has(name));
    const first = firstChange >= 0 ? firstChange : refs.length;
    el('alignmentInfo').textContent = '이미지 ' + refs.length + '쪽 · 자막 ' + sources.length + '쪽. ' + (first + 1) +
      '쪽부터 다릅니다. ' + (match ? '파일명으로 맞춘 뒤 미리보기를 확인하세요.' : '이미지와 자막을 대조해 배치를 조정하세요.');
    el('alignmentInfo').hidden = false;
    el('alignmentMatch').hidden = !match;
   }
   el('alignmentCount').value = 1;
   el('alignmentCount').max = Math.max(refs.length,sources.length);
   el('alignmentControls').disabled = false;
   render(page ?? (firstChange >= 0 ? firstChange : Math.min(refs.length,sources.length)));
   el('alignmentPages').focus();
  } catch (error) {
   if (draft === state) {
    el('alignmentStatus').textContent = error.message;
    el('alignmentRetry').hidden = !reopen;
   }
  }
 }

 async function save() {
  if (!draft || el('alignmentSave').disabled) return;
  const {book, refs, slots, revision, reopen, newImages} = draft;
  const deleted = removedCards();
  if (deleted && !window.confirm('자막 ' + deleted + '개를 삭제하고 이 배치를 저장할까요?')) return;
  draft.saving = true;
  el('alignmentControls').disabled = el('alignmentClose').disabled = el('alignmentSave').disabled = true;
  try {
   await app.transport.api('subtitle-page-layout', {book, revision, layout:slots.slice(0, refs.length)});
  } catch (error) {
   draft.saving = false;
   el('alignmentControls').disabled = el('alignmentClose').disabled = el('alignmentSave').disabled = false;
   el('alignmentStatus').textContent = error.message;
   return;
  }
  el('alignmentClose').disabled = false;
  el('pageAlignmentDialog').close();
  app.sync.readerUpdates.postMessage({changed:true});
  try {
   if (reopen) { await reopen(); return; }
   const updated = await app.transport.api('load', {book});
   if (app.session.book?.book !== book) return;
   if (newImages) {
    app.session.book = updated;
    app.viewer.show();
    return;
   }
   app.cardDocument.replaceCards(updated);
   app.session.active = app.session.selectionAnchor = null;
   app.session.selectedCards.clear();
   app.cardRender.render();
   await window.BoxTranslations?.reload();
  } catch (error) { app.transport.message('배치를 저장했습니다. 화면 갱신 실패 · ' + error.message); }
 }

 async function deletePage() {
  el('boxContext').hidden=true;
  const current=app.session.book, page=app.bookmarks.bookmarkPage;
  if(!current?.folderSource||current.refs.length<2||!current.refs[page])return;
  const {book,refs}=current;
  let saved=false;
  try {
   await app.session.pending;
   await window.BoxTranslations?.flush();
   const data=await app.transport.api('subtitle-page-layout',{book});
   if(app.session.book!==current)return;
   if([data.refs,data.sources].some(list=>list.length!==refs.length||list.some((name,i)=>name!==refs[i])))
    throw Error('페이지 목록이 변경됐습니다. 자막 페이지 편집에서 먼저 맞춰 주세요.');
   const count=data.captions[page]?.length||0;
   if(!window.confirm((page+1)+'쪽 · '+refs[page]+'\n\n이 페이지와 자막 카드 '+count+'개를 삭제할까요?\n이미지는 작품 폴더 안의 .mscd-trash로 이동하고 뒤쪽 자막은 자동으로 당겨집니다.\n삭제한 카드는 되돌릴 수 없습니다.'))return;
   await app.transport.api('subtitle-page-layout',{book,revision:data.revision,deletePage:page});
   saved=true;
   app.sync.readerUpdates.postMessage({changed:true});
   const updated=await app.transport.api('load',{book});
   if(app.session.book!==current)return;
   updated.page=Math.min(current.page,updated.refs.length-1);
   for(const [offset,id] of ['pic','secondPage'].entries()){
    if(refs[current.page+offset]!==updated.refs[updated.page+offset])el(id).removeAttribute('src');
   }
   app.session.book=updated;
   app.viewer.show();
   await window.BoxTranslations?.reload();
   app.transport.message((page+1)+'쪽 삭제 완료 · 자막 카드 '+count+'개 삭제');
  } catch(error){app.transport.message((saved?'삭제 완료 · 화면 갱신 실패 · ':'')+error.message);}
 }

 return {open, mount() {
  el('deleteComicPage').onclick=deletePage;
  const dialog = el('pageAlignmentDialog');
  el('openPageAlignment').onclick = () => open(app.bookmarks.bookmarkPage);
  el('shiftOpenAlignment').onclick = () => {
   const page = el('shiftStart').valueAsNumber - 1;
   el('shiftDialog').close();
   open(Number.isInteger(page) ? page : app.session.book.page);
  };
  el('alignmentPages').onchange = el('alignmentCount').oninput = preview;
  el('alignmentMatch').onclick = matchByName;
  el('alignmentRetry').onclick = async () => {
   const {reopen} = draft;
   dialog.close();
   try { await reopen(); } catch (error) { app.transport.message(error.message); }
  };
  for (const action of ['Insert','Delete','Earlier','Later']) {
   el('alignment' + action).onclick = () => edit(action.toLowerCase());
  }
  el('alignmentUndo').onclick = () => {
   const old = draft.undo.pop(); draft.slots = old.slots; render(old.page);
  };
  el('alignmentSave').onclick = save;
  el('alignmentClose').onclick = () => dialog.close();
  dialog.oncancel = event => { if (draft?.saving) event.preventDefault(); };
  dialog.onclose = () => { if (!dialog.open) draft = null; };
 }};
});
