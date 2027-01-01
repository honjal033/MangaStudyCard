/** palette — dependencies: eyedropper, session, subtitleEditor, toolbar, transport. */
ReaderApp.define("palette", app => {
let recentColors, paletteSaves, fixedColors, palettes;
function renderPalettes(){
  for(const {root,input} of palettes){root.replaceChildren();
   for(const [name,colors] of [['기본 팔레트',fixedColors],['최근 선택한 색',recentColors]]){
    if(!colors.length)continue;const row=document.createElement('div');row.className='bt-swatches';row.setAttribute('role','group');row.setAttribute('aria-label',name);
    for(const color of colors){const button=document.createElement('button');button.type='button';button.className='bt-color-swatch';button.style.backgroundColor=color;button.title=name+' · '+color;button.setAttribute('aria-label',button.title);button.dataset.color=color;button.onclick=()=>{if(input.disabled)return;input.value=color;input.dispatchEvent(new Event('change'));};row.append(button);}
    root.append(row);
   }
  }
 }

function rememberColor(color){
  color=color.toLowerCase();if(color==='#ffffff'||!/^#[0-9a-f]{6}$/.test(color))return;
  recentColors=[color,...recentColors.filter(c=>c!==color)].slice(0,8);renderPalettes();
  const colors=[...recentColors];paletteSaves=paletteSaves.catch(()=>{}).then(()=>app.transport.api('ui-settings',{box_color_palette:colors})).catch(e=>app.transport.message('팔레트 저장 실패 · '+e.message));
 }

function addColorTools(inputId,pickerId,local){
  const input=app.session.el(inputId),controls=input.closest('.bt-color-controls');const picker=document.createElement('button');picker.type='button';picker.id=pickerId;
  app.toolbar.setToolbarIcon(picker,'eyedropper','스포이드','화면에서 색을 골라 카드 박스 색으로 적용 · Esc: 취소');controls.append(picker);
  const root=document.createElement('div');root.className='bt-color-palette';root.id=inputId+'Palette';input.closest('label').after(root);palettes.push({root,input});
  picker.onclick=()=>{if(input.disabled)return;const scope=local?app.subtitleEditor.scopedArgs():null;return app.eyedropper.chooseBoxColor(scope,app.session.book?.book,local);};
  input.addEventListener('change',()=>rememberColor(input.value));
 }
return {
get recentColors(){return recentColors;}, set recentColors(value){recentColors=value;},
get paletteSaves(){return paletteSaves;}, set paletteSaves(value){paletteSaves=value;},
get fixedColors(){return fixedColors;}, set fixedColors(value){fixedColors=value;},
get palettes(){return palettes;}, set palettes(value){palettes=value;},
renderPalettes,
rememberColor,
addColorTools,
mount(){
recentColors = [];
paletteSaves = Promise.resolve();
fixedColors = ['#f4eedc','#e8ddc7','#c8c8c8','#888888','#222222','#f3cccc','#d2e6ce','#cddfee'];
palettes = [];
}
};
});
