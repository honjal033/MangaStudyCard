/** textExport — dependencies: library, session, transport. */
ReaderApp.define("textExport", app => {
let textBookIds;

return {
get textBookIds(){return textBookIds;}, set textBookIds(value){textBookIds=value;},
mount(){
textBookIds = [];
app.session.el('libraryText').onclick=async()=>{
 app.session.el('libraryMenu').hidden=true;
 try{textBookIds=await app.library.selectedBookIds();}catch(error){app.session.el('libraryImportStatus').textContent=error.message;return;}
 if(!textBookIds.length)return;
 app.session.el('textStatus').textContent=textBookIds.length+'권 · 선택한 항목을 TXT 파일 하나에 저장합니다.';
 app.session.el('textDialog').showModal();
};
app.session.el('cancelText').onclick=()=>app.session.el('textDialog').close();
app.session.el('saveText').onclick=async()=>{
 const fields=[...app.session.el('textDialog').querySelectorAll('input:checked')].map(input=>input.value);
 if(!fields.length){app.session.el('textStatus').textContent='내보낼 항목을 선택해 주세요.';return;}
 const saveButton=app.session.el('saveText');
 try{
  saveButton.disabled=true;
  const name='translation.txt';
  const handle=window.showSaveFilePicker ? await window.showSaveFilePicker({suggestedName:name,types:[{description:'텍스트 파일',accept:{'text/plain':['.txt']}}]}) : null;
  await app.session.pending;
  const content=await app.transport.api('export-text',{books:textBookIds,fields});
  const blob=new Blob(['\uFEFF',content],{type:'text/plain;charset=utf-8'});
  if(handle){
   const writer=await handle.createWritable();
   await writer.write(blob);await writer.close();
  }else{
   const url=URL.createObjectURL(blob),link=document.createElement('a');
   link.href=url;link.download=name;link.click();setTimeout(()=>URL.revokeObjectURL(url),60000);
  }
  app.session.el('textDialog').close();
 }catch(error){if(error.name!=='AbortError')app.session.el('textStatus').textContent=error.message;}
 finally{saveButton.disabled=false;}
};
}
};
});
