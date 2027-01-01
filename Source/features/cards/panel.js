/** panel — dependencies: selection, session, transport. */
ReaderApp.define("panel", app => {
let divider, cardPanel, panelToggle, scrollCanvas, scrollThumb, dividerGesture, dividerScrollFrame, dividerObserver, MIN_CARD_PANEL_WIDTH, CARD_PANEL_HIDE_THRESHOLD, panelWidth, preferredPanelWidth, panelWidthEdited, panelWidthSaveTimer, panelHidden, resizingPanel, panelResizeStart, panelScrollTop;
function dividerScrollMetrics(){
 const height=Math.min(divider.clientHeight,scrollCanvas.clientHeight),maximum=Math.max(0,scrollCanvas.scrollHeight-scrollCanvas.clientHeight);
 const thumbHeight=Math.min(height,Math.max(28,height*scrollCanvas.clientHeight/Math.max(1,scrollCanvas.scrollHeight)));
 return {height,maximum,thumbHeight,travel:Math.max(0,height-thumbHeight)};
}

function syncDividerScroll(){
 const m=dividerScrollMetrics();scrollThumb.hidden=m.maximum<=1||m.height<=0;
 scrollThumb.style.height=m.thumbHeight+'px';scrollThumb.style.transform='translateY('+(m.maximum?scrollCanvas.scrollTop/m.maximum*m.travel:0)+'px)';
 scrollThumb.setAttribute('aria-valuemax',String(Math.round(m.maximum)));scrollThumb.setAttribute('aria-valuenow',String(Math.round(scrollCanvas.scrollTop)));
}

function scheduleDividerScroll(){if(!dividerScrollFrame)dividerScrollFrame=requestAnimationFrame(()=>{dividerScrollFrame=0;syncDividerScroll();});}

function savePanelWidth(){
 if(app.session.libraryWindow)return;
 panelWidthEdited=true;
 if(!panelHidden)preferredPanelWidth=panelWidth??cardPanel.getBoundingClientRect().width;
 const settings={card_panel_hidden:panelHidden};
 if(Number.isFinite(preferredPanelWidth))settings.card_panel_width=preferredPanelWidth;
 clearTimeout(panelWidthSaveTimer);
 panelWidthSaveTimer=setTimeout(()=>app.transport.api('ui-settings',settings).catch(error=>app.transport.message('카드 창 설정 저장 실패: '+error.message)),150);
}

function syncCardPanel(){
 cardPanel.hidden=panelHidden;
 const toggle=panelToggle,head=app.session.el('right').querySelector('.page-label');
 toggle.classList.toggle('panel-restore',panelHidden);toggle.hidden=!panelHidden&&!head;
 if(panelHidden){if(toggle.parentElement!==document.querySelector('main'))document.querySelector('main').append(toggle);}
 else if(head&&toggle.parentElement!==head)head.prepend(toggle);
 toggle.setAttribute('aria-expanded',String(!panelHidden));
 toggle.setAttribute('aria-label',panelHidden?'카드 창 펼치기':'카드 창 접기');
 toggle.title=panelHidden?'카드 창 펼치기 · 이전 너비로 복원':'카드 창을 오른쪽으로 접기';
 toggle.innerHTML='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="2.5" y="4" width="19" height="16" rx="2"/><path d="M15 4v16"/><path stroke-width="2" d="'+(panelHidden?'m10 8-4 4 4 4M6 12h7':'m8 8 4 4-4 4M4 12h8')+'"/></svg>';
 scheduleDividerScroll();
 divider.setAttribute('aria-valuemin','0');
 divider.setAttribute('aria-valuenow',String(panelHidden?0:(panelWidth??Math.round(cardPanel.getBoundingClientRect().width))));
 divider.setAttribute('aria-valuetext',panelHidden?'카드 창 숨김':divider.getAttribute('aria-valuenow')+'px');
}

function setPanelHidden(hidden,persist=true){
 if(hidden!==panelHidden){
  if(hidden){
   panelScrollTop=cardPanel.scrollTop;
   if(!resizingPanel)preferredPanelWidth=panelWidth??cardPanel.getBoundingClientRect().width;
   app.session.el('cardContext').hidden=true;
   if(cardPanel.contains(document.activeElement))panelToggle.focus({preventScroll:true});
  }
  panelHidden=hidden;
  if(!hidden)setPanelWidth(preferredPanelWidth??330);
  syncCardPanel();
  if(!hidden){cardPanel.scrollTop=panelScrollTop;requestAnimationFrame(()=>{if(app.session.active)app.selection.ensureActiveCardVisible(app.session.active);});}
 }
 if(persist)savePanelWidth();
}

function setPanelWidth(width){
 const available=document.querySelector('main').clientWidth||innerWidth;
 const maximum=Math.max(MIN_CARD_PANEL_WIDTH,available-160);
 panelWidth=Math.round(Math.min(maximum,Math.max(MIN_CARD_PANEL_WIDTH,width)));
 cardPanel.style.width=panelWidth+'px';
 divider.setAttribute('aria-valuemax',String(maximum));
 syncCardPanel();
}

function finishPanelResize(event){
 const gesture=dividerGesture;if(!gesture||gesture.pointer!==event.pointerId)return;
 dividerGesture=null;
 if(gesture.mode==='resize'){
  if(event.type==='pointercancel'){
   preferredPanelWidth=panelResizeStart.width;setPanelWidth(preferredPanelWidth);
   setPanelHidden(panelResizeStart.hidden,false);cardPanel.scrollTop=panelResizeStart.scroll;
  }
  resizingPanel=false;panelResizeStart=null;savePanelWidth();
 }else if(event.type==='pointercancel')scrollCanvas.scrollTop=gesture.top;
 else if(!gesture.mode&&!gesture.onThumb&&event.type==='pointerup'){
  const thumb=scrollThumb.getBoundingClientRect();
  if(!scrollThumb.hidden)scrollCanvas.scrollTop+=(event.clientY<thumb.top?-1:event.clientY>thumb.bottom?1:0)*scrollCanvas.clientHeight*.9;
 }
 document.body.classList.remove('resizing','scrolling-canvas');
 if(divider.hasPointerCapture(event.pointerId))divider.releasePointerCapture(event.pointerId);
 scheduleDividerScroll();
}
return {
get divider(){return divider;}, set divider(value){divider=value;},
get cardPanel(){return cardPanel;}, set cardPanel(value){cardPanel=value;},
get panelToggle(){return panelToggle;}, set panelToggle(value){panelToggle=value;},
get scrollCanvas(){return scrollCanvas;}, set scrollCanvas(value){scrollCanvas=value;},
get scrollThumb(){return scrollThumb;}, set scrollThumb(value){scrollThumb=value;},
get dividerGesture(){return dividerGesture;}, set dividerGesture(value){dividerGesture=value;},
get dividerScrollFrame(){return dividerScrollFrame;}, set dividerScrollFrame(value){dividerScrollFrame=value;},
dividerScrollMetrics,
syncDividerScroll,
scheduleDividerScroll,
get dividerObserver(){return dividerObserver;}, set dividerObserver(value){dividerObserver=value;},
get MIN_CARD_PANEL_WIDTH(){return MIN_CARD_PANEL_WIDTH;}, set MIN_CARD_PANEL_WIDTH(value){MIN_CARD_PANEL_WIDTH=value;},
get CARD_PANEL_HIDE_THRESHOLD(){return CARD_PANEL_HIDE_THRESHOLD;}, set CARD_PANEL_HIDE_THRESHOLD(value){CARD_PANEL_HIDE_THRESHOLD=value;},
get panelWidth(){return panelWidth;}, set panelWidth(value){panelWidth=value;},
get preferredPanelWidth(){return preferredPanelWidth;}, set preferredPanelWidth(value){preferredPanelWidth=value;},
get panelWidthEdited(){return panelWidthEdited;}, set panelWidthEdited(value){panelWidthEdited=value;},
get panelWidthSaveTimer(){return panelWidthSaveTimer;}, set panelWidthSaveTimer(value){panelWidthSaveTimer=value;},
get panelHidden(){return panelHidden;}, set panelHidden(value){panelHidden=value;},
get resizingPanel(){return resizingPanel;}, set resizingPanel(value){resizingPanel=value;},
get panelResizeStart(){return panelResizeStart;}, set panelResizeStart(value){panelResizeStart=value;},
get panelScrollTop(){return panelScrollTop;}, set panelScrollTop(value){panelScrollTop=value;},
savePanelWidth,
syncCardPanel,
setPanelHidden,
setPanelWidth,
finishPanelResize,
mount(){
document.querySelectorAll('[data-card-field]').forEach(toggle => {
    toggle.addEventListener('change', () => {
        document.querySelectorAll('.card [data-field="' + toggle.dataset.cardField + '"]').forEach(element => {
            element.hidden = !toggle.checked;
        });
    });
});
divider = app.session.el('cardDivider');
cardPanel = app.session.el('cardPanel');
panelToggle = app.session.el('cardPanelToggle');
scrollCanvas = app.session.el('canvas');
scrollThumb = app.session.el('canvasScrollThumb');
dividerGesture = null;
dividerScrollFrame = 0;
scrollCanvas.addEventListener('scroll',scheduleDividerScroll,{passive:true});
dividerObserver = new ResizeObserver(scheduleDividerScroll);
dividerObserver.observe(scrollCanvas);
dividerObserver.observe(app.session.el('pageSpread'));
divider.addEventListener('wheel',event=>{
 event.preventDefault();event.stopPropagation();
 scrollCanvas.scrollTop+=event.deltaY*(event.deltaMode===1?32:event.deltaMode===2?scrollCanvas.clientHeight:1);
},{passive:false});
scrollThumb.onkeydown=event=>{
 const steps={ArrowUp:-40,ArrowDown:40,PageUp:-scrollCanvas.clientHeight*.9,PageDown:scrollCanvas.clientHeight*.9,Home:-Infinity,End:Infinity};
 if(!(event.key in steps))return;event.preventDefault();event.stopPropagation();
 scrollCanvas.scrollTop=event.key==='Home'?0:event.key==='End'?scrollCanvas.scrollHeight:scrollCanvas.scrollTop+steps[event.key];
};
MIN_CARD_PANEL_WIDTH = 160;
CARD_PANEL_HIDE_THRESHOLD = 120;
panelWidth = null;
preferredPanelWidth = null;
panelWidthEdited = false;
panelHidden = false;
resizingPanel = false;
panelResizeStart = null;
panelScrollTop = 0;
panelToggle.onclick=event=>{event.stopPropagation();setPanelHidden(!panelHidden);panelToggle.focus({preventScroll:true});};
syncCardPanel();
},
bindResize(){
divider.onpointerdown=event=>{
 if(event.button!==0||dividerGesture)return;
 event.preventDefault();event.stopPropagation();
 dividerGesture={pointer:event.pointerId,x:event.clientX,y:event.clientY,top:scrollCanvas.scrollTop,mode:null,
  onThumb:event.target===scrollThumb,metrics:dividerScrollMetrics(),
  panel:{hidden:panelHidden,width:preferredPanelWidth??cardPanel.getBoundingClientRect().width,actualWidth:panelHidden?0:cardPanel.getBoundingClientRect().width,scroll:cardPanel.scrollTop}};
 divider.setPointerCapture(event.pointerId);
};
divider.onpointermove=event=>{
 const gesture=dividerGesture;if(!gesture||gesture.pointer!==event.pointerId||!divider.hasPointerCapture(event.pointerId))return;
 const dx=event.clientX-gesture.x,dy=event.clientY-gesture.y;
 if(!gesture.mode){
  if(Math.max(Math.abs(dx),Math.abs(dy))<4)return;
  gesture.mode=Math.abs(dx)>Math.abs(dy)?'resize':'scroll';
  if(gesture.mode==='resize'){
   panelWidthEdited=true;resizingPanel=true;panelResizeStart=gesture.panel;preferredPanelWidth=panelResizeStart.width;document.body.classList.add('resizing');
  }else document.body.classList.add('scrolling-canvas');
 }
 if(gesture.mode==='scroll'){
  const m=gesture.metrics;scrollCanvas.scrollTop=gesture.top+dy*m.maximum/Math.max(1,m.travel);return;
 }
 const width=gesture.panel.actualWidth-dx;
 if(width<CARD_PANEL_HIDE_THRESHOLD)setPanelHidden(true,false);
 else if(!panelHidden||width>=MIN_CARD_PANEL_WIDTH){setPanelHidden(false,false);setPanelWidth(width);}
};
divider.onpointerup=finishPanelResize;
divider.onpointercancel=finishPanelResize;
divider.onlostpointercapture=finishPanelResize;
window.addEventListener('blur',()=>{if(dividerGesture)finishPanelResize({type:'pointercancel',pointerId:dividerGesture.pointer});});
divider.onkeydown=event=>{
 if(event.target!==divider||!['ArrowLeft','ArrowRight','Home','End','Enter',' '].includes(event.key))return;
 event.preventDefault();event.stopPropagation();
 const width=panelWidth??cardPanel.getBoundingClientRect().width;
 if(['Enter',' '].includes(event.key))setPanelHidden(!panelHidden);
 else if(event.key==='Home'||event.key==='ArrowRight'&&(panelHidden||width<=MIN_CARD_PANEL_WIDTH))setPanelHidden(true);
 else if(panelHidden&&event.key==='ArrowLeft')setPanelHidden(false);
 else{setPanelHidden(false,false);setPanelWidth(event.key==='End'?innerWidth:width+(event.key==='ArrowLeft'?20:-20));savePanelWidth();}
};
window.addEventListener('resize',()=>{if(preferredPanelWidth!==null)setPanelWidth(preferredPanelWidth);});
}
};
});
