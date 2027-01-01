/** boxMenu — dependencies: bookmarks, boxes, cardApi, menus, regions, selection, session, viewer. */
ReaderApp.define("boxMenu", app => {
function openBoxContext(e,id=null,kind=null,ids=null){
 const pointed=window.BoxTranslations?.hitTarget(e.target,e.clientX,e.clientY);
 if(!kind&&pointed)id=pointed.card;
 kind=kind||pointed?.scope||(id?'box':'background');
 const targetEntry=id?app.selection.visibleCardEntries().find(n=>n.card.id===id):null;
 app.bookmarks.bookmarkPage=targetEntry?.page??(app.session.book?app.session.book.page+(app.viewer.hasSecondPage()&&e.target.closest('#secondSheet')?1:0):0);
 app.session.el('bookmarkAdd').disabled=false;
 app.session.el('bookmarkAdd').textContent='책갈피 추가';
 app.session.el('bookmarkAdd').title=(app.bookmarks.bookmarkPage+1)+'페이지';
 e.preventDefault();e.stopPropagation();app.regions.stopRegion();app.boxes.boxTarget=id;
 if(id&&!ids?.length)app.selection.select(id,true,false,kind);
 window.BoxTranslations?.menu(id,kind,ids,{x:e.clientX,y:e.clientY});
 const image=app.session.el(app.session.book&&app.bookmarks.bookmarkPage!==app.session.book.page?'secondPage':'pic');
 const available=app.session.book&&image.complete&&image.naturalWidth;
 app.session.el('boxMove').disabled=!available||!targetEntry?.card.bbox;
 app.session.el('boxNew').disabled=!available;
 const pageAi=app.session.el('pageAiRead');
 pageAi.hidden=kind!=='background';
 pageAi.disabled=!available;
 const remove=app.session.el('deleteComicPage'),page=app.bookmarks.bookmarkPage;
 const book=app.session.book, ambiguous=app.viewer.hasSecondPage()&&!e.target?.closest('#sheet,#secondSheet');
 remove.hidden=kind!=='background'||!book;
 const reason=!book?.folderSource?'압축 파일·EPUB 내부의 이미지는 개별 삭제할 수 없습니다. 이미지 폴더에서만 지원합니다.':
  book.refs.length<2?'마지막 한 페이지는 삭제할 수 없습니다.':ambiguous?'삭제할 페이지 위에서 우클릭하세요.':'';
 remove.disabled=!!reason;
 remove.textContent=ambiguous?'이 페이지 삭제':'이 페이지 삭제 ('+(page+1)+'쪽)';
 remove.title=reason||book.refs[page];
 app.session.el('pageAiLabel').textContent=app.viewer.hasSecondPage()?'현재 페이지(양쪽) AI 자동 판독·번역':'현재 페이지 AI 자동 판독·번역';
 const read=app.session.el('boxApiRead');
 read.hidden=kind!=='box'||!available||!targetEntry?.card.bbox||ids?.length>1;
 read.onclick=read.hidden?null:()=>app.cardApi.readCard(targetEntry.card,targetEntry.page);
 if(!read.hidden)app.cardApi.prepareMenu();
 app.session.el('cardContext').hidden=true;const menu=app.session.el('boxContext');menu.hidden=false;
 app.menus.compactMenuSeparators(menu);
 const r=menu.getBoundingClientRect();menu.style.left=Math.max(0,Math.min(e.clientX,innerWidth-r.width-4))+'px';menu.style.top=Math.max(0,Math.min(e.clientY,innerHeight-r.height-4))+'px';
 [...menu.querySelectorAll('button:not(:disabled)')].find(button=>button.getClientRects().length)?.focus({preventScroll:true});
}
return {
openBoxContext
};
});
