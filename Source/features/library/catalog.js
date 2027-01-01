/** library — dependencies: imports, librarySelection, pageAlignment, panel, session, sources, transport, viewer. */
ReaderApp.define('library', app => {
 const el=id=>app.session.el(id);
 let root, favorites=false, version=0, pending=null, menuEntry=null, activation=0;
 let recentSnapshot=null;
 function directory(path,origin,container){
  return {path,origin,container,children:new Map(),data:null,snapshot:'',request:0};
 }

 function hideLibrary(){
  ++activation;
  ++version;el('libraryDialog').hidden=true;el('libraryMenu').hidden=true;
  document.body.classList.remove('library-home');
  if(app.panel.preferredPanelWidth!==null)app.panel.setPanelWidth(app.panel.preferredPanelWidth);
 }
 function navigate(nextPath,showFavorites=false,origin=null){
  ++activation;
  ++version;favorites=showFavorites;root=directory(nextPath,origin,el('libraryList'));
  app.session.librarySelected.clear();app.session.librarySelectionAnchor=null;
  el('libraryImportStatus').textContent='';el('libraryList').replaceChildren();
  return showLibrary();
 }
 function selectedRows(){
  return [...el('libraryList').querySelectorAll('[data-library-book]')].filter(row=>app.session.librarySelected.has(row.dataset.libraryBook));
 }
 async function selectedBookIds(){
  const rows=selectedRows();
  if(!rows.length)return [];
  const source=row=>row.dataset.source||row.dataset.libraryBook;
  return app.transport.api('library-resolve',{paths:[...new Set(rows.map(source))],folders:[...new Set(rows.filter(row=>row.dataset.kind==='folder').map(source))],direct_image_folders:true});
 }
 async function openBook(source){
  ++activation;
  await app.session.pending;
  const result=app.session.libraryWindow
   ? (await app.transport.api('library-resolve',{paths:[source],offer_alignment:true}))[0]
   : await app.transport.api('open',{source,offer_alignment:true});
  if(result.alignment_book){
   await app.pageAlignment.open(null,result.alignment_book,()=>openBook(source));
  }else if(app.session.libraryWindow)app.imports.host.postMessage('load:'+result);
  else{app.session.book=result;app.viewer.show();}
 }
 function report(error){el('libraryImportStatus').textContent=error.message;}
 function drawRecent(entries){
  const snapshot=JSON.stringify(entries);
  if(snapshot===recentSnapshot)return;
  recentSnapshot=snapshot;
  const list=el('recentReadingList');
  list.replaceChildren(...entries.map(entry=>{
   const row=document.createElement('li');
   const button=document.createElement('button'),title=document.createElement('span'),page=document.createElement('small');
   button.type='button';button.title=entry.source;
   title.textContent=entry.title;page.textContent=entry.page+' / '+entry.total_pages+'쪽';
   button.append(title,page);button.onclick=e=>{if(e.detail<2)openBook(entry.source).catch(report);};
   row.append(button);return row;
  }));
  list.hidden=!entries.length;el('recentReadingEmpty').hidden=entries.length>0;
  el('recentReading').hidden=false;
 }
 function reconcileSelection(){
  const visible=new Set([...el('libraryList').querySelectorAll('[data-library-book]')].map(button=>button.dataset.libraryBook));
  for(const key of app.session.librarySelected)if(!visible.has(key))app.session.librarySelected.delete(key);
  if(!visible.has(app.session.librarySelectionAnchor))app.session.librarySelectionAnchor=null;
  app.librarySelection.paintLibrarySelection();
 }
 function toggleFolder(parent,entry,item,button,expand,listing){
  const child=parent.children.get(entry.path);
  button.setAttribute('aria-expanded',String(!child));
  expand.setAttribute('aria-expanded',String(!child));
  if(child){
   parent.children.delete(entry.path);child.container.remove();reconcileSelection();return;
  }
  const container=document.createElement('div');container.className='library-children';
  container.setAttribute('role','group');container.setAttribute('aria-label',entry.name);
  container.textContent='불러오는 중…';item.append(container);
  const branch=directory(entry.path,parent===root&&favorites?entry.path:parent.origin,container);
  parent.children.set(entry.path,branch);
  if(!listing)return readBranch(branch,false,version);
  draw(branch,listing);branch.snapshot=JSON.stringify(listing);
 }
 async function toggleFavorite(entry){
  try{
   await app.transport.api('library-favorite',{path:entry.path,kind:entry.kind,enabled:!entry.favorite});
   await refreshLibrary();
  }catch(error){report(error);}
 }
 function contextMenu(event,entry){
  event.preventDefault();
  const key=entry.path;
  if(!app.session.librarySelected.has(key))app.librarySelection.selectLibraryBook(key,{});
  menuEntry=entry;
  el('toggleFavorite').textContent=entry.favorite?'즐겨찾기 해제':'즐겨찾기에 추가';
  el('renameLibraryBook').hidden=event.currentTarget.dataset.kind==='folder'||app.session.librarySelected.size!==1;
  const menu=el('libraryMenu');menu.hidden=false;
  menu.style.left=Math.max(0,Math.min(event.clientX,innerWidth-menu.offsetWidth))+'px';
  menu.style.top=Math.max(0,Math.min(event.clientY,innerHeight-menu.offsetHeight))+'px';
 }
 function itemRow(entry,branch){
  const item=document.createElement('div'),isFolder=entry.kind==='folder',key=entry.path;
  const line=document.createElement('div'),button=document.createElement('button'),name=document.createElement('span'),type=document.createElement('small');
  line.className='library-file-row';button.className='library-file';button.type='button';
  button.dataset.libraryBook=key;button.dataset.source=entry.path;button.dataset.kind=entry.kind;button.title=entry.path;
  name.textContent=entry.name;
  type.textContent=isFolder?'폴더':entry.kind==='pages'?entry.images+'쪽':entry.name.includes('.')?entry.name.split('.').pop().toUpperCase():'만화';
  button.append(name,type);
  let expand;
  const describeFolder=listing=>{
   button.dataset.kind=listing.images?'pages':'folder';
   type.textContent=listing.images?listing.images+'쪽':'폴더';
  };
  const inspect=()=>branch.children.get(entry.path)?.data || app.transport.api('library-folder',{
   path:entry.path,favorite_root:branch===root&&favorites?entry.path:branch.origin
  });
  async function activate(){
   const intent=++activation;
   if(!isFolder)return openBook(entry.path);
   // Inspect only the activated folder. Sibling volumes may live on a slow drive.
   const listing=await inspect();
   if(intent!==activation||!button.isConnected||el('libraryDialog').hidden)return;
   if(listing.error||!listing.path)throw Error(listing.error||'이 폴더를 열 수 없습니다.');
   describeFolder(listing);
   if(listing.images)return openBook(entry.path);
   return toggleFolder(branch,entry,item,button,expand,listing);
  }
  if(isFolder){
   expand=document.createElement('button');expand.type='button';expand.className='library-expand';
   expand.setAttribute('aria-label',entry.name+' 하위 폴더 펼치기 또는 접기');
   expand.title='하위 폴더 펼치기 또는 접기';
   const expanded=String(branch.children.has(entry.path));
   button.setAttribute('aria-expanded',expanded);expand.setAttribute('aria-expanded',expanded);
   expand.onclick=()=>{++activation;toggleFolder(branch,entry,item,button,expand);};
   line.append(expand);
   if(branch.children.get(entry.path)?.data)describeFolder(branch.children.get(entry.path).data);
  }
  const plain=e=>!e.ctrlKey&&!e.shiftKey&&!e.metaKey;
  button.onclick=e=>{
   if(app.session.librarySuppressClick)return;
   if(!plain(e))++activation;
   app.librarySelection.selectLibraryBook(key,e);
   if((isFolder||entry.kind==='pages')&&plain(e)&&e.detail<2)activate().catch(report);
  };
  button.ondblclick=e=>{if(entry.kind==='book'&&plain(e))activate().catch(report);};
  button.onkeydown=e=>{
   if(e.key==='Enter'&&plain(e)){e.preventDefault();if(!e.repeat){app.librarySelection.selectLibraryBook(key,e);activate().catch(report);}}
  };
  button.oncontextmenu=async e=>{
   contextMenu(e,entry);
   if(!isFolder)return;
   try{
    const listing=await inspect();
    if(!button.isConnected||!listing.path||listing.error)return;
    describeFolder(listing);
    if(menuEntry===entry&&!el('libraryMenu').hidden)el('renameLibraryBook').hidden=!listing.images||app.session.librarySelected.size!==1;
   }catch(error){if(menuEntry===entry&&!el('libraryMenu').hidden)report(error);}
  };
  const star=document.createElement('button');star.className='library-star';star.textContent=entry.favorite?'★':'☆';
  star.title=entry.favorite?'즐겨찾기 해제':'즐겨찾기에 추가';star.setAttribute('aria-label',entry.name+' · '+star.title);
  star.setAttribute('aria-pressed',String(entry.favorite));star.onclick=()=>toggleFavorite(entry);
  line.append(button,star);item.append(line);
  if(isFolder&&branch.children.has(entry.path))item.append(branch.children.get(entry.path).container);
  return item;
 }
 function draw(branch,result){
  branch.data=result;
  if(branch===root){
   root.path=result.path;
   el('libraryFolders').setAttribute('aria-pressed',String(!favorites));
   el('libraryFavorites').setAttribute('aria-pressed',String(favorites));
  }
  const folders=new Set(result.entries.filter(item=>item.kind==='folder').map(item=>item.path));
  for(const key of branch.children.keys())if(!folders.has(key))branch.children.delete(key);
  const entries=branch===root&&result.volume?[result.volume,...result.entries]:result.entries;
  branch.container.replaceChildren(...entries.map(entry=>itemRow(entry,branch)));
  if(!entries.length)branch.container.textContent=result.error|| (branch===root&&favorites?'저장한 즐겨찾기가 없습니다.':branch!==root||result.path?'하위 폴더나 작품이 없습니다.':'폴더 설정에서 만화가 있는 폴더를 선택하세요.');
  reconcileSelection();
 }
 async function readBranch(branch,background,token){
  const request=++branch.request;
  const current=()=>token===version&&request===branch.request&&branch.container.isConnected&&!el('libraryDialog').hidden;
  try{
   const {recent,...result}=await app.transport.api('library-folder',{path:branch.path,favorites:branch===root&&favorites,favorite_root:branch.origin,include_recent:branch===root,stamp:background?branch.data?.stamp:null});
   if(!current())return;
   if(recent)drawRecent(recent);
   if(result.unchanged)return;
   // A removed sync root can make the server return the list of roots.
   if(branch!==root&&!result.path){result.entries=[];result.error='이 폴더를 열 수 없습니다.';}
   const content=JSON.stringify(result);
   if(content!==branch.snapshot){draw(branch,result);branch.snapshot=content;}
  }catch(error){
   if(!current())return;
   if(branch===root)report(error);
   else if(!branch.data)branch.container.textContent=error.message;
  }
 }
 async function refreshBranch(branch,background,token){
  await readBranch(branch,background,token);
  if(token!==version||!branch.container.isConnected||el('libraryDialog').hidden)return;
  await Promise.all([...branch.children.values()].map(child=>refreshBranch(child,background,token)));
 }
 function readFolder(background=false){
  const token=++version;
  const request=(async()=>{
   try{
    await app.session.pending;
    if(token!==version)return;
    await refreshBranch(root,background,token);
   }catch(error){if(token===version)report(error);}
  })();
  pending=request;
  request.finally(()=>{if(pending===request){pending=null;el('refreshLibrary').removeAttribute('aria-busy');}});
  return request;
 }
 function refreshLibrary(){
  el('libraryMenu').hidden=true;
  if(pending)return pending;
  el('refreshLibrary').setAttribute('aria-busy','true');
  return readFolder();
 }
 function showLibrary(){
  document.body.classList.add('library-home');el('libraryDialog').hidden=false;el('libraryMenu').hidden=true;
  el('closeLibrary').hidden=!app.session.book;
  return readFolder();
 }
 async function editBook(entry){
  const [id]=await app.transport.api('library-resolve',{paths:[entry.path]});
  const books=await app.transport.api('library',{}),book=books.find(b=>b.book===id);
  const form=el('renameForm');
  for(const key of ['series','volume','source'])form.elements[key].value=book[key];
  for(const lang of ['ja','en','ko'])form.elements['author_'+lang].value=book.author?.[lang]||'';
  el('renameError').textContent='';el('renameDialog').showModal();
  form.onsubmit=async e=>{
   e.preventDefault();el('saveRename').disabled=true;
   try{
    const args=Object.fromEntries(new FormData(form));
    const author=Object.fromEntries(['ja','en','ko'].map(lang=>[lang,args['author_'+lang]]));
    const updated=await app.transport.api('rename-book',{book:id,series:args.series,volume:args.volume,source:args.source,author});
    if(app.session.book?.book===id){Object.assign(app.session.book,updated);app.viewer.updateReaderHeading();}
    el('renameDialog').close();await refreshLibrary();
   }catch(error){el('renameError').textContent=error.message;}
   finally{el('saveRename').disabled=false;}
  };
 }
 function mount(){
  root=directory(null,null,el('libraryList'));
  el('libraryFolders').onclick=()=>navigate(null);
  el('libraryFavorites').onclick=()=>navigate('',true);
  el('libraryFolderSettings').onclick=()=>app.sources.open().catch(report);
  el('toggleFavorite').onclick=()=>{el('libraryMenu').hidden=true;if(menuEntry)toggleFavorite(menuEntry);};
  el('renameLibraryBook').onclick=()=>{el('libraryMenu').hidden=true;if(menuEntry)editBook(menuEntry).catch(report);};
  el('cancelRename').onclick=()=>el('renameDialog').close();
  document.addEventListener('pointerdown',event=>{if(!event.target.closest('#libraryMenu'))el('libraryMenu').hidden=true;});
  setInterval(()=>{
   if(!pending&&!document.hidden&&!el('libraryDialog').hidden&&el('libraryMenu').hidden&&!document.querySelector('dialog[open]'))readFolder(true);
  },2500);
 }
 return {hideLibrary,showLibrary,refreshLibrary,navigate,selectedBookIds,openBook,mount};
});
