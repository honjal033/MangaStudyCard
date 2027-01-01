/** subtitleExamples — dependencies: . */
ReaderApp.define("subtitleExamples", () => {
const ns='http://www.w3.org/2000/svg';
function node(parent,tag,attrs={},text){const el=document.createElementNS(ns,tag);for(const [key,value] of Object.entries(attrs))el.setAttribute(key,value);if(text!==undefined)el.textContent=text;parent.append(el);return el;}
function words(svg,x,y,lines,kind=''){lines.forEach((line,i)=>node(svg,'text',{x,y:y+i*20,'text-anchor':'middle',class:'example-words '+kind},line));}
function bars(svg,x,y,widths){widths.forEach((width,i)=>node(svg,'rect',{x:x-width/2,y:y+i*13,width,height:5,rx:2,class:'example-line'}));}
function create(key,label){
 const svg=document.createElementNS(ns,'svg');svg.classList.add('bt-rule-example');svg.setAttribute('viewBox','0 0 324 150');svg.setAttribute('role','img');svg.setAttribute('aria-label',label+' · 배열 예시');
 node(svg,'title',{},label+' · 배열 예시');
 const left=key==='layout_box_ratio'?'세로로 긴 박스':'적용 전',right=key==='layout_box_ratio'?'가로로 긴 박스':'적용 후';
 for(const [x,title] of [[0,left],[184,right]]){node(svg,'rect',{x:x+1,y:25,width:138,height:121,rx:6,class:'example-frame'});node(svg,'text',{x:x+70,y:16,'text-anchor':'middle',class:'example-caption'},title);}
 if(key!=='layout_box_ratio')node(svg,'path',{d:'M150 84h23m-6-6 6 6-6 6',class:'example-arrow'});
 if(key==='layout_box_ratio'){
  node(svg,'rect',{x:46,y:37,width:48,height:96,rx:3,class:'example-box'});bars(svg,70,48,[30,32,28,32,30,26]);
  node(svg,'rect',{x:198,y:61,width:112,height:48,rx:3,class:'example-box'});bars(svg,254,74,[88,82]);
 }else if(key==='horizontal_diamond'){
  bars(svg,70,49,[48,48,48,48,54]);bars(svg,254,49,[28,54,82,54,28]);
 }else if(key==='layout_avoid_overlap'){
  for(const [x,y,label,kind] of [[11,52,'자막 A','overlap'],[56,70,'자막 B','overlap'],[192,42,'자막 A','clear'],[240,100,'자막 B','clear']]){
   node(svg,'rect',{x,y,width:65,height:32,rx:4,class:'example-subtitle '+kind});node(svg,'text',{x:x+32.5,y:y+21,'text-anchor':'middle',class:'example-words'},label);
  }
 }else if(key==='horizontal_lift_pairs'){
  words(svg,70,76,['높은 놈은','대개 높은']);words(svg,254,76,['높은 놈은 대개','높은']);
 }else if(key==='common'){
  words(svg,70,48,['다섯','개']);words(svg,254,58,['다섯 개']);
  words(svg,70,106,['안','돼요']);words(svg,254,116,['안 돼요']);
 }else if(key==='horizontal_merge_short'){
  words(svg,70,48,['하늘','바다']);words(svg,254,58,['하늘 바다']);
  words(svg,70,106,['고양이','강아지']);words(svg,254,116,['고양이 강아지']);
 }else{
  words(svg,70,66,['하늘','바다']);words(svg,254,76,['하늘 바다']);
  node(svg,'text',{x:162,y:136,'text-anchor':'middle',class:'example-note'},'상위 규칙과 충돌하거나 겹치면 생략');
 }
 return svg;
}
return {create};
});
