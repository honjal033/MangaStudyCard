/** sources — dependencies: imports, library, session, transport. */
ReaderApp.define("sources", app => {
function addMangaFolderRow(path=''){
 const row=document.createElement('div');row.style.cssText='display:flex;gap:6px;margin:8px 0';
 const input=document.createElement('input');input.value=path;input.placeholder='폴더 경로';input.style.cssText='flex:1;min-width:0';input.ariaLabel='동기화 폴더 경로';
 const browse=document.createElement('button');browse.textContent='찾아보기';
 browse.onclick=()=>{app.imports.folderPickTarget=input;app.imports.host.postMessage('pick-folder:'+input.value);};
 const remove=document.createElement('button');remove.textContent='제거';remove.onclick=()=>row.remove();
 row.append(input,browse,remove);app.session.el('mangaFoldersList').append(row);
}
return {
addMangaFolderRow,
async open(){
 const paths=await app.transport.api('manga-folders',{});
 app.session.el('mangaFoldersList').replaceChildren();
 (paths.length?paths:['']).forEach(addMangaFolderRow);
 app.session.el('mangaFoldersStatus').textContent='';
 if(!app.session.el('mangaFoldersDialog').open)app.session.el('mangaFoldersDialog').showModal();
},
mount(){
app.session.el('addMangaFolder').onclick=()=>addMangaFolderRow();
app.session.el('closeMangaFolders').onclick=()=>app.session.el('mangaFoldersDialog').close();
app.session.el('saveMangaFolders').onclick=async()=>{
 try{
  const folders=[...app.session.el('mangaFoldersList').querySelectorAll('input')].map(input=>input.value.trim()).filter(Boolean);
  await app.transport.api('manga-folders',{folders});app.session.el('mangaFoldersDialog').close();
  await app.library.navigate(null);
 }catch(error){app.session.el('mangaFoldersStatus').textContent=error.message;}
};
}
};
});
