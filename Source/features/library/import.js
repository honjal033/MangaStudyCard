/** imports — dependencies: cardFiles, library, session, transport, viewer. */
ReaderApp.define('imports', app => {
 const el=id=>app.session.el(id);
 let host,folderPickTarget=null,picking=false,dropReply=null,openQueue=Promise.resolve();
 function report(error){
  if(el('libraryDialog').hidden)app.transport.message(error.message);
  else el('libraryImportStatus').textContent=error.message;
 }
 function openBook(){
  if(picking)return;
  el('toolsDialog').close();picking=true;
  try{host.postMessage('open-native:');}catch(error){picking=false;report(error);}
 }
 async function openSource(source){
  if(['aiWorkDialog','ocrSetupDialog','translationSetupDialog','translationDialog','reviewDialog'].some(id=>el(id)?.open))return;
  if(el('editor').open){app.transport.message('카드 편집을 마친 뒤 책을 열어 주세요.');return;}
  await app.library.openBook(source);
 }
 async function pickedSource(source,parentForFile=false){
  const picked=await app.transport.api('library-pick',{path:source,parent_for_file:parentForFile});
  if(picked.folder&&!picked.has_images)await app.library.navigate(picked.path);
  else await openSource(picked.path);
 }
 function enqueue(action){openQueue=openQueue.then(action).catch(report);return openQueue;}
 function mount(){
  host=window.chrome.webview;
  el('findSourceFolder').onclick=()=>{
   folderPickTarget=el('renameForm').elements.source;host.postMessage('pick-folder:'+folderPickTarget.value);
  };
  host.addEventListener('message',event=>{
   const data=event.data;
   if(data.pickedFolder){if(folderPickTarget?.isConnected)folderPickTarget.value=data.pickedFolder;folderPickTarget=null;return;}
   if(dropReply&&(data.source||data.error)){
    const reply=dropReply;dropReply=null;data.error?reply.reject(Error(data.error)):reply.resolve(data.source);return;
   }
   if(data.sourceCancelled){picking=false;return;}
   if(data.error){picking=false;report(Error(data.error));return;}
   if(data.source){
    const browse=picking&&!el('libraryDialog').hidden;picking=false;
    enqueue(()=>browse?pickedSource(data.source):openSource(data.source));
   }
  });
  for(const type of ['dragenter','dragover','drop'])document.addEventListener(type,event=>{
   if(!Array.from(event.dataTransfer.types).includes('Files'))return;
   event.preventDefault();event.stopPropagation();event.dataTransfer.dropEffect='copy';
   if(type!=='drop')return;
   const files=Array.from(event.dataTransfer.files),browse=!el('libraryDialog').hidden;
   const book=app.session.book?.book;
   const entries=Array.from(event.dataTransfer.items,item=>item.webkitGetAsEntry?.());
   const subtitle=files.some((file,index)=>!entries[index]?.isDirectory&&/\.mscd$/i.test(file.name));
   if(subtitle&&(browse||!book)){report(Error('먼저 만화를 열고 뷰어에 자막 카드 파일을 끌어 놓으세요.'));return;}
   if(subtitle&&files.length!==1){report(Error('적용할 자막 카드 파일 하나를 끌어 놓으세요.'));return;}
   if(!browse&&files.length!==1){app.transport.message('한 번에 책 하나를 끌어 놓으세요.');return;}
   enqueue(async()=>{
    for(const file of files){
     const source=await new Promise((resolve,reject)=>{
      dropReply={resolve,reject};
      try{host.postMessageWithAdditionalObjects('drop',[file]);}catch(error){dropReply=null;reject(error);}
     });
     if(subtitle)await app.cardFiles.applyCardFile({action:'open',book,path:source});
     else if(browse)await pickedSource(source,files.length>1);
     else await openSource(source);
    }
   });
  },true);
  host.postMessage('ready');
 }
 return {mount,openSource,openBook,get host(){return host;},set folderPickTarget(input){folderPickTarget=input;},
  get openQueue(){return openQueue;},get nativeOpenForLibrary(){return picking;}};
});
