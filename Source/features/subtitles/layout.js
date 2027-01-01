/** subtitleLayout — dependencies: . */
ReaderApp.define("subtitleLayout", app => {
let layoutCache, defaultArrangement, autoPositions, bindNext, visibleLength, horizontalRules, verticalRules;
function resolveSubtitleCollisions(items,gap=6,bounds=null){
  function constrain(rect){
   if(!bounds)return rect;
   const left=Math.max(bounds.left,Math.min(rect.left,bounds.right-rect.width));
   const top=Math.max(bounds.top,Math.min(rect.top,bounds.bottom-rect.height));
   return {...rect,left,top,right:left+rect.width,bottom:top+rect.height};
  }
  const placed=[],result=new Map(),intersects=(r,o)=>r.left<o.right+gap-.01&&r.right>o.left-gap+.01&&r.top<o.bottom+gap-.01&&r.bottom>o.top-gap+.01;
  const ordered=[...items.filter(n=>!n.enabled),...items.filter(n=>n.enabled)];
  for(const item of ordered){
   const original=item.rect;let box=constrain({...original});
   if(item.enabled&&placed.some(other=>intersects(box,other))){
    const candidates=[];
    for(const other of placed){
     for(const left of [other.left-gap-original.width,other.right+gap])candidates.push(constrain({...box,left,right:left+original.width}));
     for(const top of [other.top-gap-original.height,other.bottom+gap])candidates.push(constrain({...box,top,bottom:top+original.height}));
    }
    const score=r=>{const x=r.left-original.left,y=r.top-original.top;return x*x+y*y;};
    const outward=r=>(r.left-original.left)*(original.left+original.width/2-item.center.x)+(r.top-original.top)*(original.top+original.height/2-item.center.y);
    candidates.sort((a,b)=>score(a)-score(b)||outward(b)-outward(a));
    box=candidates.find(candidate=>placed.every(other=>!intersects(candidate,other)))||box;
   }
   placed.push(box);result.set(item.id,{x:box.left-original.left,y:box.top-original.top,rect:box});
  }
  return result;
 }

// Existing arrangement preferences belong to the Korean profile. Other languages
// keep basic alignment until a separate language policy is implemented.
const languageProfiles={ko:{label:'ko · 한국어',customRules:true}};
function displayLanguage(metadata={},field='translation',card={}){
  const key=field==='original'?'source_language':'target_language';
  return String(card?.[key]||metadata?.[key]||(field==='original'?'ja':'ko')).toLowerCase().split('-')[0];
}
function hasLanguageRules(language){return languageProfiles[language]?.customRules===true;}
function forLanguage(style,metadata={},card={}){
  return {...style,arrangement_language:displayLanguage(metadata,style.field||'translation',card)};
}

function wordUnits(content,bindSingles=true){
  const words=content.trim().split(/\s+/).filter(Boolean),blocked=new Set();if(!bindSingles)return words;
  words.forEach((word,i)=>{const clean=word.replace(/[\p{P}\p{S}]/gu,'');if(Array.from(clean).length!==1)return;
   if((bindNext.has(clean)||i===0)&&i+1<words.length)blocked.add(i+1);else if(i>0)blocked.add(i);
  });
  const units=[];words.forEach((word,i)=>{if(i&&blocked.has(i))units[units.length-1]+=' '+word;else units.push(word);});return units;
 }

function validManual(manual,content,field){
  if(!manual||manual.field!==field||manual.source!==content)return false;
  if(typeof manual.text==='string')return manual.text.length<=content.length*2+1000&&manual.text.replace(/\s/gu,'')===content.replace(/\s/gu,'');
  if(!Array.isArray(manual.breaks))return false;
  let count=0;const allowed=new Set(wordUnits(content).slice(0,-1).map(unit=>count+=unit.split(/\s+/).length));
  return manual.breaks.every(n=>allowed.has(n));
 }

function moveLineUnit(lines,index,direction,language='ko'){
  if(index<0||index>=lines.length)return null;
  const copy=[...lines],units=wordUnits(copy[index],hasLanguageRules(language));if(!units.length)return null;
  let nextIndex=index;
  if(direction<0){if(index===0)return null;copy[index-1]+=' '+units.shift();copy[index]=units.join(' ');nextIndex=index-1;}
  else{if(index===copy.length-1&&units.length<2)return null;const word=units.pop();copy[index]=units.join(' ');if(index+1<copy.length)copy[index+1]=word+' '+copy[index+1];else copy.push(word);nextIndex=index+1;}
  if(!copy[index]){copy.splice(index,1);if(nextIndex>index)nextIndex--;}
  return {lines:copy,index:nextIndex};
 }

// Long descriptions need a linear pass instead of the short dialogue shape search.
function wrapDescription(content,measure,ratio,lineHeight,separator=' '){
  const width=Math.sqrt(measure(content.replace(/\s+/gu,' '))*lineHeight*Math.max(.1,ratio));
  const lines=[];
  for(const paragraph of content.split(/\r\n?|\n/)){
   let line='';
   const units=separator?wordUnits(paragraph):Array.from(paragraph);
   for(const unit of units){
    const next=line?line+separator+unit:unit;
    if(line&&measure(next)>width){lines.push(line);line=unit;}
    else line=next;
   }
   lines.push(line);
  }
  return lines.join('\n');
}
function isDescription(content,style){
  return style.direction==='horizontal-tb'&&hasLanguageRules(style.arrangement_language||'ko')&&content.trim().split(/\s+/u).length>80;
}
function arrangeText(content,style,field,ratio){
  if(isDescription(content,style)){
   const manual=validManual(style.manual_layout,content,field)?style.manual_layout:null;
   const ctx=document.createElement('canvas').getContext('2d');
   ctx.font='500 '+style.font_size+'px "'+style.font+'",sans-serif';
   const measure=line=>ctx.measureText(line).width+Math.max(0,Array.from(line).length-1)*style.font_size*(style.letter_spacing??0);
   const source=manual?arrangeManual(content,manual):content;
   return wrapDescription(source,measure,ratio*(style.width_scale??1)/(style.height_scale??1),style.font_size*(style.line_spacing??1.25));
  }
  if(validManual(style.manual_layout,content,field)){
   return arrangeManual(content,style.manual_layout);
  }
  if(!hasLanguageRules(style.arrangement_language||'ko'))return content;
  const horizontal=style.direction==='horizontal-tb',scaledRatio=horizontal&&style.layout_box_ratio===false?1:ratio*(style.width_scale??1)/(style.height_scale??1);
  const args=[content,'500 '+style.font_size+'px "'+style.font+'",sans-serif',horizontal?scaledRatio:1/scaledRatio,style.font_size*(style.line_spacing??1.25),style.font_size*(style.letter_spacing??0)];
  return horizontal?horizontalLines(...args,style):verticalColumns(...args,{fontSize:style.font_size,wordSpacing:style.word_spacing_vertical??-.25,direction:style.direction,textAlign:style.text_align||'center',layout_bind_single:style.layout_bind_single,layout_avoid_orphans:style.layout_avoid_orphans,vertical_taper:style.vertical_taper,vertical_short_start:style.vertical_short_start});
 }

function arrangeManual(content,manual){
  if(typeof manual.text==='string')return manual.text;
  const words=content.trim().split(/\s+/),lines=[];let at=0;for(const end of [...manual.breaks,words.length]){lines.push(words.slice(at,end).join(' '));at=end;}return lines.join('\n');
}
function horizontalWordPairs(lines){
  const paired=line=>{const words=wordUnits(line);return words.length===2&&words.every(w=>!w.includes(' ')&&visibleLength(w)===2);};
  return lines.reduce((n,line,i)=>n+(i&&paired(lines[i-1])&&paired(line)?1:0),0);
 }

function layoutOptions(value={}){
  const s=typeof value==='boolean'?{horizontal_short_adjustments:value}:value;
  return Object.fromEntries(['layout_bind_single','layout_avoid_orphans','horizontal_diamond','horizontal_short_adjustments','horizontal_merge_short','horizontal_lift_pairs','vertical_taper','vertical_short_start'].map(key=>[key,['layout_bind_single','layout_avoid_orphans'].includes(key)||s[key]!==false]));
 }

function finishHorizontal(content,metrics,options=true){
  const flags=layoutOptions(options);if(!flags.horizontal_short_adjustments)return content;
  const policy=flags.horizontal_diamond?horizontalRules:{weights:rows=>Array(rows).fill(1),allows:()=>true};
  let lines=content.split('\n');
  const shapeOK=rows=>{const widths=[];return rows.every((line,i)=>{const width=metrics.measure(line),ok=policy.allows(widths,width,i,rows.length);widths.push(width);return ok;});};
  const profileError=rows=>{const widths=rows.map(metrics.measure),weights=policy.weights(rows.length),unit=widths.reduce((a,b)=>a+b,0)/weights.reduce((a,b)=>a+b,0);return widths.reduce((sum,width,i)=>sum+Math.pow((width-unit*weights[i])/unit,2),0)/rows.length;};
  const ratioError=rows=>Math.abs(Math.log(Math.max(.01,Math.max(...rows.map(metrics.measure))/(rows.length*metrics.lineHeight))/Math.max(.1,metrics.ratio)));
  // Both optional corrections are lowest priority. Check the original layout's ratio budget
  // for every candidate so successive corrections cannot accumulate shape degradation.
  const originalRatio=ratioError(lines);
  const permitted=rows=>shapeOK(rows)&&(rows.length===1||rows.every(row=>visibleLength(row)!==1))&&ratioError(rows)<=originalRatio+.45&&(!metrics.acceptRows||metrics.acceptRows(rows));
  for(let i=0;flags.horizontal_merge_short&&i+1<lines.length;i++){
   const n=visibleLength(lines[i]);if(![2,3].includes(n)||visibleLength(lines[i+1])!==n)continue;
   const merged=[...lines];merged.splice(i,2,lines[i].trimEnd()+' '+lines[i+1].trimStart());
   if(permitted(merged)){lines=merged;i=Math.max(-1,i-1);}
  }
  // Lift the first two-character word of the lower [2 2] row only if prior rules permit it.
  for(let pass=0;flags.horizontal_lift_pairs&&pass<lines.length;pass++){
   const oldPairs=horizontalWordPairs(lines);if(!oldPairs)break;
   const candidates=[];
   for(let i=0;i+1<lines.length;i++){
    if(!horizontalWordPairs(lines.slice(i,i+2)))continue;
    const words=wordUnits(lines[i+1]),moved=[...lines];moved[i]+=' '+words[0];moved[i+1]=words[1];
    const options=[moved];if(i+2<lines.length){const joined=[...moved];joined.splice(i+1,2,moved[i+1]+' '+moved[i+2]);options.push(joined);}
    for(const rows of options)if(permitted(rows)&&horizontalWordPairs(rows)<oldPairs)candidates.push(rows);
   }
   if(!candidates.length)break;candidates.sort((a,b)=>horizontalWordPairs(a)-horizontalWordPairs(b)||(profileError(a)+.65*ratioError(a))-(profileError(b)+.65*ratioError(b)));lines=candidates[0];
  }
  return lines.join('\n');
 }

function horizontalLines(content,font,ratio,lineHeight,spacing,options=true){
  const flags=layoutOptions(options),rules={...horizontalRules,...flags,name:'horizontal-'+JSON.stringify(flags),finish:(text,metrics)=>finishHorizontal(text,metrics,flags)};
  if(!flags.horizontal_diamond){rules.weights=rows=>Array(rows).fill(1);rules.allows=()=>true;}
  return buildLines(content,font,ratio,lineHeight,spacing,rules);
 }

function verticalRulesFor(metrics){
  if(metrics.vertical_taper===false||!['left','right'].includes(metrics.textAlign))return metrics.vertical_short_start===false?{...verticalRules,name:'vertical-balanced',lineWeight:()=>1,allows:()=>true}:verticalRules;
  // Column order follows the reading direction, but the long edge is always the chosen physical side.
  const growing=(metrics.textAlign==='left')===(metrics.direction==='vertical-rl');
  return {
   name:'vertical-'+(growing?'growing':'shrinking'),ratioWeight:1.4,
   weights:rows=>Array.from({length:rows},(_,i)=>rows===1?1:.4+.6*(growing?i:rows-1-i)/(rows-1)),
   lineWeight:()=>1,
   allows:(widths,width)=>!widths.length||(growing?width>=widths.at(-1)-.01:width<=widths.at(-1)+.01),
   secondary:()=>0,finish:text=>text
  };
 }

function verticalColumns(content,font,ratio,lineHeight,spacing,metrics){return buildLines(content,font,ratio,lineHeight,spacing,{...verticalRulesFor(metrics),...layoutOptions(metrics)},metrics);}

function buildLines(content,font,ratio,lineHeight,spacing,rules,vertical=null){
  const key=JSON.stringify([rules.name,content,font,Number(ratio.toFixed(4)),lineHeight,spacing,vertical]);
  if(layoutCache.has(key))return layoutCache.get(key);
  let words=wordUnits(content,rules.layout_bind_single!==false),separator=' ';
  if(vertical&&words.length===1&&!/\s/u.test(content.trim())){
   // Unspaced original text can form columns too. Keep punctuation with its neighbor.
   words=[];separator='';let prefix='';
   const glyphs=typeof Intl.Segmenter==='function'?[...new Intl.Segmenter(undefined,{granularity:'grapheme'}).segment(content.trim())].map(n=>n.segment):Array.from(content.trim());
   for(const glyph of glyphs){if(/^[「『（【〈《〔([{]$/u.test(glyph)){prefix+=glyph;continue;}if(!prefix&&words.length&&/^[、。，．！？!?…」』）】〉》〕)\]}]$/u.test(glyph))words[words.length-1]+=glyph;else{words.push(prefix+glyph);prefix='';}}
   if(prefix){if(words.length)words[words.length-1]+=prefix;else words.push(prefix);}
  }
  if(words.length<2)return words.join(separator);
  const ctx=document.createElement('canvas').getContext('2d');ctx.font=font;
  const measure=t=>(vertical?Array.from(t).reduce((n,ch)=>n+vertical.fontSize*(ch===' '?Math.max(.05,.5+vertical.wordSpacing):1),0):ctx.measureText(t).width)+Math.max(0,Array.from(t).length-1)*spacing;
  if(words.length>80)return wrapDescription(content,measure,ratio,lineHeight,separator);
  const segments=Array.from({length:words.length},()=>[]);
  for(let a=0;a<words.length;a++)for(let b=a+1;b<=words.length;b++){
   const text=words.slice(a,b).join(separator);segments[a][b]={text,width:measure(text),orphan:Array.from(text.replace(/[\s\p{P}\p{S}]/gu,'')).length===1};
  }
  const total=measure(words.join(separator));let best=content,bestScore=Infinity;
  for(let rows=1;rows<=Math.min(12,words.length);rows++){
   const weights=rules.weights(rows);
   const unit=total/weights.reduce((a,b)=>a+b,0);
   let states=[{at:0,lines:[],widths:[],cost:0}];
   for(let row=0;row<rows;row++){
    const next=new Map();
    for(const state of states){
     const start=row===rows-1?words.length:state.at+1;
     for(let end=start;end<=words.length-(rows-row-1);end++){
      const seg=segments[state.at]?.[end];if(!seg||(rows>1&&seg.orphan))continue;
      const prev=state.widths.at(-1),width=seg.width;
      let cost=state.cost+rules.lineWeight(row)*Math.pow((width-unit*weights[row])/unit,2);
      if(!rules.allows(state.widths,width,row,rows))continue;
      const candidate={at:end,lines:[...state.lines,seg.text],widths:[...state.widths,width],cost};
      const bucket=next.get(end)||[];bucket.push(candidate);bucket.sort((a,b)=>a.cost-b.cost);next.set(end,bucket.slice(0,8));
     }
    }
    states=[...next.values()].flat();
   }
   for(const state of states){
    if(state.at!==words.length)continue;
    const actual=Math.max(...state.widths)/(rows*lineHeight);
    const score=state.cost/rows+rules.ratioWeight*Math.abs(Math.log(Math.max(.01,actual)/Math.max(.1,ratio)))+rules.secondary(state.lines);
    if(score<bestScore){bestScore=score;best=state.lines.join('\n');}
   }
  }
  if(layoutCache.size>=256)layoutCache.delete(layoutCache.keys().next().value);
  best=rules.finish(best,{measure,lineHeight,ratio});layoutCache.set(key,best);return best;
 }
return {
get layoutCache(){return layoutCache;}, set layoutCache(value){layoutCache=value;},
get defaultArrangement(){return defaultArrangement;}, set defaultArrangement(value){defaultArrangement=value;},
get autoPositions(){return autoPositions;}, set autoPositions(value){autoPositions=value;},
resolveSubtitleCollisions,
languageProfiles,
displayLanguage,
hasLanguageRules,
forLanguage,
get bindNext(){return bindNext;}, set bindNext(value){bindNext=value;},
wordUnits,
validManual,
moveLineUnit,
arrangeText,
get visibleLength(){return visibleLength;}, set visibleLength(value){visibleLength=value;},
horizontalWordPairs,
layoutOptions,
finishHorizontal,
get horizontalRules(){return horizontalRules;}, set horizontalRules(value){horizontalRules=value;},
get verticalRules(){return verticalRules;}, set verticalRules(value){verticalRules=value;},
horizontalLines,
verticalRulesFor,
verticalColumns,
buildLines,isDescription,
initializePolicies(){
layoutCache = new Map();
defaultArrangement = {direction:'horizontal-tb',text_align:'center',horizontal_short_adjustments:true,layout_bind_single:true,layout_avoid_orphans:true,layout_box_ratio:true,layout_avoid_overlap:true,horizontal_diamond:true,horizontal_merge_short:true,horizontal_lift_pairs:true,vertical_taper:true,vertical_short_start:true,width_scale:1,height_scale:1,letter_spacing:0,word_spacing_vertical:-.25,line_spacing:1.25};
autoPositions = new Map();
bindNext = new Set(['첫','새','헌','각','온','한','두','세','네','몇','이','그','저','안','못']);
visibleLength = line=>Array.from(line.replace(/[\s\p{P}\p{S}]/gu,'')).length;
horizontalRules = {
  name:'horizontal',ratioWeight:.65,
  weights:rows=>Array.from({length:rows},(_,i)=>rows<3?1:.55+.45*Math.sin(Math.PI*i/(rows-1))),
  lineWeight:()=>1,
  allows(widths,width,row,rows){const prev=widths.at(-1);if(prev===undefined)return true;return !(rows>=3&&row<=Math.floor((rows-1)/2)&&width<prev-.01)&&!(rows>=3&&row>Math.ceil((rows-1)/2)&&width>prev+.01);},
  // A small preference cannot override word binding, orphan prevention or the diamond constraints.
  secondary:()=>0,
  finish:finishHorizontal
 };
verticalRules = {
  name:'vertical',ratioWeight:1.4,weights:rows=>Array(rows).fill(1),lineWeight:row=>row===0?.2:1,
  allows:(widths,width,row)=>row===0||width>=widths[0]-.01,
  secondary:()=>0,finish:text=>text
 };
}
};
});
