/** spread_settings — explicit reader dependencies: session, viewer. */
ReaderApp.installers.install_spread_settings = app => {
/* Dedicated page-view settings; the existing viewer owns navigation and persistence. */
(()=>{
'use strict';
const style=document.createElement('style');style.textContent=`
#spreadOptions{width:min(510px,94vw);max-height:90vh;overflow:hidden;padding:20px;border-radius:9px;box-shadow:0 12px 48px #0008}
#spreadOptions[open]{display:flex;flex-direction:column}.spread-body{overflow:auto;min-height:0}.spread-heading,.spread-footer{flex-shrink:0}
#spreadOptions::backdrop{background:#0005}
.spread-heading{display:flex;align-items:center;justify-content:space-between;gap:12px}.spread-heading h3{margin:0;font-size:19px}.spread-heading button{padding:2px 9px;font-size:24px}
#spreadOptions h4{font-size:13px;color:#bac7b4;margin:18px 0 8px}.spread-choices{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.spread-choices button{display:flex;align-items:center;justify-content:center;gap:11px;padding:12px 8px;min-height:60px;background:#242b26;border-color:#4b584c}
.spread-choices button[aria-pressed="true"]{background:#354b59;border-color:#8baecc;color:#f1f8ff;box-shadow:inset 0 0 0 1px #8baecc}.spread-choices button:hover{background:#3a4b40}
.spread-modes{grid-template-columns:repeat(3,minmax(0,1fr));gap:6px}.spread-modes button{height:60px;padding:8px 6px;gap:7px;font-size:13px;min-width:0}.spread-modes button>span:last-child{white-space:nowrap}
.spread-cover-icon{display:inline-flex;flex-direction:column;align-items:center;gap:2px;flex-shrink:0}.spread-cover-icon>span{display:flex;gap:2px}.spread-cover-icon i{font-style:normal;display:grid;place-items:center;border:1px solid currentColor;border-radius:2px;width:18px;height:23px;font-size:10px}.spread-cover-icon .spread-cover-first{width:13px;height:15px;font-size:9px}
.spread-mini{display:inline-flex;align-items:center;gap:3px}.spread-mini i{font-style:normal;border:1px solid currentColor;border-radius:2px;width:21px;height:29px;display:grid;place-items:center;font-size:12px}
#spreadPreview{display:flex;align-items:stretch;justify-content:center;gap:4px;min-height:115px;margin-top:14px;padding:14px;background:#141a16;border:1px solid #475145;border-radius:6px}
.spread-preview-page{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:6px;min-width:0;flex:0 1 160px;padding:10px 12px;border:1px solid #657c63;border-radius:4px;background:#2a362c}
.spread-preview-page strong{font-size:25px;line-height:1.1;font-variant-numeric:tabular-nums}.spread-preview-page small{font-size:11px;color:#becbb7;max-width:100%;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.spread-preview-page:first-child{border-color:#9fbd8d}#spreadPreviewCaption,#spreadPairDescription{font-size:12px;line-height:1.6;color:#bac7b4;margin:7px 0 0}
#spreadOptions .spread-pair-controls{display:flex;gap:8px;margin-top:10px}.spread-pair-controls button{flex:1;padding:7px 9px;font-size:13px}
#spreadOptions #pairDivider{border:0;border-top:1px solid #4b584c;margin:16px 0 0}.spread-footer{margin-top:18px;padding-top:13px;border-top:1px solid #4b584c}.spread-footer small{display:block;font-size:11px;line-height:1.5;color:#aeb9a8}
`;document.head.append(style);
function sync(){
 if(!app.session.book)return;
 app.session.el('spreadDirectionGroup').hidden=app.session.el('spreadPairGroup').hidden=!app.viewer.spreadView;
 const pages=app.viewer.hasSecondPage()?[app.session.book.page,app.session.book.page+1]:[app.session.book.page];
 if(app.viewer.spreadView&&app.viewer.reverseSpread)pages.reverse();
 app.session.el('spreadPreview').replaceChildren(...pages.map(page=>{
  const item=document.createElement('div');item.className='spread-preview-page';item.dataset.page=page;
  const number=document.createElement('strong');number.textContent=String(page+1);
  const name=document.createElement('small');name.textContent=app.session.book.refs[page]?.split(/[\\/]/).pop()||'';name.title=name.textContent;
  item.append(number,name);return item;
 }));
 app.session.el('spreadPreviewCaption').textContent=(app.viewer.hasSecondPage()?(app.viewer.reverseSpread?'오른쪽에서 왼쪽으로 읽기':'왼쪽에서 오른쪽으로 읽기'):'현재 한 페이지만 표시')+' · '+(app.session.book.page+1)+(app.viewer.hasSecondPage()?'–'+(app.session.book.page+2):'')+' / '+app.session.book.refs.length;
 app.session.el('spreadPairDescription').textContent=(app.viewer.pairOffset===1?'첫 페이지 단독 · 2–3, 4–5…':'1–2, 3–4, 5–6…')+' · 아래 버튼으로 한 페이지씩 짝을 옮깁니다.';
}
let snapshot=null;
function begin(){
 if(snapshot||!app.session.book)return;
 snapshot={book:app.session.book,page:app.session.book.page,zoom:app.session.zoom,...app.viewer.currentView()};
}
function finish(commit){
 const before=snapshot;snapshot=null;
 if(!before||app.session.book!==before.book)return;
 if(commit){app.viewer.rememberView(before.reverseSpread!==app.viewer.reverseSpread);return;}
 app.session.book.page=before.page;app.session.zoom=before.zoom;
 for(const key of ['spreadView','reverseSpread','pairOffset'])app.viewer[key]=before[key];
 app.viewer.show();app.viewer.size();
}
const dialog=app.session.el('spreadOptions');
app.session.el('spreadConfirm').onclick=app.session.el('spreadCloseX').onclick=()=>{finish(true);dialog.close();};
app.session.el('spreadClose').onclick=()=>{finish(false);dialog.close();};
dialog.addEventListener('cancel',event=>{event.preventDefault();finish(false);dialog.close();});
dialog.addEventListener('close',()=>{if(!dialog.open)finish(true);});
window.SpreadSettings={sync,begin,get previewing(){return !!snapshot;}};sync();
})();

};
