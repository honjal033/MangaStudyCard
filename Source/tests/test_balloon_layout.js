const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const source=fs.readFileSync(path.join(__dirname,'../features/subtitles/layout.js'),'utf8');
const measure=text=>Array.from(text).reduce((n,ch)=>n+(/\s/.test(ch)?6:/[\p{P}\p{S}]/u.test(ch)?8:24),0);
const context={document:{createElement(){return {getContext(){return {font:'',measureText(text){return {width:measure(text)};}};}};}}};
context.ReaderApp={define(name,create){this[name]=create(this);}};
vm.createContext(context);vm.runInContext(source,context);
const layout=context.ReaderApp.subtitleLayout;
for(const name of Object.keys(layout))if(name==='initializePolicies')layout[name]();
context.layout=layout;
const current=context.layout,style={direction:'horizontal-tb',font_size:24,font:'Source Han Sans KR',line_spacing:1.25,letter_spacing:0,word_spacing_vertical:-.25};
const metrics={measure,lineHeight:30,ratio:1};
assert.equal(current.finishHorizontal('가나다라\n마바사아',metrics),'가나다라\n마바사아','no generic 4/4 ban');
assert.equal(current.finishHorizontal('너희는\n누구냐.',{...metrics,ratio:4}),'너희는 누구냐.','3/3 merge');
assert.equal(current.finishHorizontal('마침\n위로',{...metrics,ratio:3}),'마침 위로','2/2 merge');
assert.equal(current.finishHorizontal('너희는\n누구냐.',metrics),'너희는\n누구냐.','3/3 skipped when merging harms box ratio');
assert.equal(current.finishHorizontal('마침\n위로',metrics),'마침\n위로','2/2 skipped when merging harms box ratio');
const shaped='가나다\n라마바\n사아자차\n카타파';
assert.equal(current.finishHorizontal(shaped,{...metrics,ratio:3}),shaped,'merge skipped when it damages diamond shape');
assert.equal(current.finishHorizontal('너희는\n누구냐.',{...metrics,ratio:4},false),'너희는\n누구냐.','one option disables short merge');
const paired='높은 놈은\n대개 높은\n곳에 있는\n법이지.';
assert.equal(current.finishHorizontal(paired,metrics,false),paired,'same option disables repeated pair lift');
const phrase='높은 놈은 대개 높은 곳에 있는 법이지.';
const arranged=current.arrangeText(phrase,style,'translation',1);
assert.equal(arranged,'높은 놈은\n대개 높은 곳에\n있는 법이지.','lift lower two-character unit; retain diamond and order');
assert.equal(current.finishHorizontal('높은 놈은\n대개 높은\n곳에 있는\n법이지.',{...metrics,ratio:.35}),'높은 놈은\n대개 높은\n곳에 있는\n법이지.','narrow shape takes priority over lowest-priority lift');
assert.equal(current.arrangeText(phrase,{...style,horizontal_short_adjustments:false},'translation',1),paired,'disabled layout retains base arrangement');
assert.equal(current.arrangeText(phrase,style,'translation',1),arranged,'toggle-specific cache prevents stale disabled layout');
for(const phrase of ['선생 님','박 씨','몇 개','새 책'])assert.deepEqual(Array.from(current.wordUnits(phrase)),[phrase]);
for(const direction of ['horizontal-tb','vertical-rl','vertical-lr']){
 const manual={...style,direction,manual_layout:{field:'translation',source:'너희는 누구냐.',text:'너\n희는 누구냐.'}};
 assert.equal(current.arrangeText('너희는 누구냐.',manual,'translation',1),'너\n희는 누구냐.','explicit cursor breaks override automatic layout');
 const legacy={...style,direction,manual_layout:{field:'translation',source:'너희는 누구냐.',breaks:[1]}};
 assert.equal(current.arrangeText('너희는 누구냐.',legacy,'translation',1),'너희는\n누구냐.','legacy manual layout preserved');
}
const taperedPhrase='가나다 라마바 사아자 차카타 파하가 나다라 마바사 아자차 카타파 하가나 다라마 바사아 자차카';
for(const direction of ['vertical-lr','vertical-rl'])for(const text_align of ['left','center','right']){
 const text=current.arrangeText(taperedPhrase,{...style,direction,text_align},'translation',1);
 assert.equal(text.replace(/\n/g,' '),taperedPhrase);const lengths=text.split('\n').map(current.visibleLength);
 if(direction==='vertical-rl')lengths.reverse();
 if(text_align!=='center')assert(lengths.length>2&&new Set(lengths).size>1&&lengths.every((n,i)=>!i||(text_align==='left'?n<=lengths[i-1]:n>=lengths[i-1])));
}
console.log('PASS: corrected horizontal rules, no generic 4/4 ban, lowest-priority [2 2] lift, 3/3 merge, shared binding, manual and vertical layouts');
console.log(arranged);

assert.deepEqual(Array.from(current.wordUnits('몇 개 님')),['몇 개 님'],'Korean binding remains fixed');
assert.deepEqual(Array.from(current.wordUnits('몇 개 님',false)),['몇','개','님'],'basic language mode skips Korean binding');
assert.equal(current.finishHorizontal('마침\n위로',{...metrics,ratio:3},{horizontal_merge_short:false}),'마침\n위로','merge switch independent');
assert.equal(current.finishHorizontal(paired,metrics,{horizontal_lift_pairs:false}),paired,'repeat switch independent');
assert.equal(current.arrangeText(phrase,{...style,layout_box_ratio:false},'translation',.1),current.arrangeText(phrase,{...style,layout_box_ratio:false},'translation',6),'ratio disabled uses stable square target');
for(const direction of ['horizontal-tb','vertical-rl','vertical-lr'])for(const key of ['layout_bind_single','layout_avoid_orphans','layout_box_ratio','horizontal_diamond','horizontal_merge_short','horizontal_lift_pairs','vertical_taper','vertical_short_start']){
 const output=current.arrangeText('선생 님 몇 개 새 책 너희는 누구냐.',{...style,direction,[key]:false},'translation',1);
 assert.equal(output.replace(/\s/g,''),'선생님몇개새책너희는누구냐.','switch preserves characters and order: '+key);
}
const rect=(left,top,width=80,height=70)=>({left,top,width,height,right:left+width,bottom:top+height});
const items=Array.from({length:20},(_,i)=>({id:String(i),enabled:true,rect:rect(10+(i%3)*5,10+(i%4)*5),center:{x:500,y:500}}));
const solved=current.resolveSubtitleCollisions(items),boxes=[...solved.values()].map(n=>n.rect);
for(let i=0;i<boxes.length;i++)for(let j=i+1;j<boxes.length;j++)assert(!(boxes[i].left<boxes[j].right&&boxes[i].right>boxes[j].left&&boxes[i].top<boxes[j].bottom&&boxes[i].bottom>boxes[j].top),'no subtitle overlap');
assert.deepEqual([...current.resolveSubtitleCollisions(items)], [...solved],'stable deterministic positions');
const pinned=current.resolveSubtitleCollisions([{...items[0],enabled:false},...items.slice(1)]);assert.equal(pinned.get('0').x,0);assert.equal(pinned.get('0').y,0);
const edge=current.resolveSubtitleCollisions(items.slice(0,2).map(item=>({...item,rect:rect(0,160)})),6,rect(0,0,90,210));
assert.equal(edge.get('0').rect.bottom,210);
assert(edge.get('1').rect.bottom<=edge.get('0').rect.top-6,'overlapping caption moves inward above the footer');
console.log('PASS: independent layout policies, text preservation, deterministic overlap separation and fixed editing targets');

assert.equal(current.finishHorizontal(paired,{...metrics,acceptRows:()=>false}),paired,'rule 4 is skipped when its candidate overlaps another subtitle');
assert.equal(current.finishHorizontal(paired,{...metrics,acceptRows:()=>true}),current.finishHorizontal(paired,metrics),'safe rule 4 is preserved');
assert.equal(current.finishHorizontal('너희는\n누구냐.',{...metrics,ratio:4,acceptRows:()=>false}),'너희는\n누구냐.','merged short rows also respect collision veto');
console.log('PASS: fixed shared binding and rule-4-only collision veto');
