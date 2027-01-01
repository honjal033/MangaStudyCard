from support import SOURCE, create_test_app
from app.assets import render_shell, script_bundle
import pathlib,tempfile,subprocess,threading,json,re,sys
from http.server import HTTPServer,BaseHTTPRequestHandler
ROOT=SOURCE
def scenario(name):
    return (ROOT/'tests/ui/scenarios'/(name+'.html')).read_text('utf-8')
base=dict(field='translation',direction='horizontal-tb',text_align='center',horizontal_short_adjustments=True,layout='expand',font_size=24,font='Source Han Sans KR',opacity=.75,white_background=False,background_color='#ffffff',outline_width=20,outline_match_background=False,letter_spacing=0,word_spacing_vertical=-.25,line_spacing=1.25,width_scale=1,height_scale=1)
import box_translation_settings as display_settings
base.update(display_settings.LAYOUT_RULE_DEFAULTS)
setup='''<script>
window.hostMessages=[];window.fixtureHistory={undo_count:2,redo_count:0,undo_limit:5};window.chrome={webview:{postMessage(value){hostMessages.push(value);},addEventListener(){}}};window.testErrors=[];window.addEventListener('error',e=>testErrors.push(e.message));window.addEventListener('unhandledrejection',e=>testErrors.push(String(e.reason)));
window.fixtureArrangement=ARRANGEMENT;window.fixtureBase=BASE;window.fixtureState={style:structuredClone(fixtureBase),mode:'all',cards:{},card_styles:{},opacities:{},directions:{},has_custom:false,custom_base:true};window.requests=[];window.fixtureUI={undo_history_limit:5,box_color_palette:[],shortcut_bindings:{}};
window.fetch=async(url,options)=>{const route=url.slice(1),args=JSON.parse(options?.body||'{}');requests.push({route,args});let result={};
if(route==='box-translation-settings'){const s=fixtureState,a=args.action;if(a==='edit_positions')for(const p of args.positions)s.card_styles[p.card]={...s.card_styles[p.card],offset_x:p.offset_x,offset_y:p.offset_y};
if(a==='card_style')s.card_styles[args.card]={...args.style};
if(a==='edit_text'){
 window.fixtureTextCards??=structuredClone(book.cards);
 if(window.fixtureTextDelay)await new Promise(resolve=>setTimeout(resolve,window.fixtureTextDelay));
 const cards=fixtureTextCards[args.page],card=cards?.find(c=>c.id===args.card);
 if(!card||card[args.field]!==args.expected_source)return new Response(JSON.stringify({error:'카드 내용이 변경되었습니다.'}),{status:400});
 card[args.field]=args.text;s.card_styles[args.card]={...s.card_styles[args.card],manual_layout:{field:args.field,source:args.text,text:args.layout_text}};
 s.edited_card={page:args.page,card:structuredClone(card)};
}else delete s.edited_card;

if(a==='mode')s.mode=args.mode;
if(a==='reset'){s.mode='all';s.custom_base=true;s.has_custom=false;s.cards={};}
if(a==='visibility'){
 if(s.mode!=='custom'&&s.has_custom&&!args.confirm_reset)return new Response(JSON.stringify({needs_confirmation:true,state:s}),{status:200});
 if(s.mode!=='custom'){s.custom_base=s.mode==='all';s.cards={};}
 s.mode='custom';s.has_custom=true;
 for(const id of args.cards){delete s.cards[id];if(args.visible!==s.custom_base)s.cards[id]=args.visible;}
}if(a==='edit_styles'){const ids=args.scope==='book'?Object.values(book.cards).flat().map(c=>c.id):args.scope==='pages'?args.pages.flatMap(p=>book.cards[p].map(c=>c.id)):args.cards;for(const id of ids){s.card_styles[id]=args.reset?{...fixtureBase}:args.reset_layout?{...s.card_styles[id],...fixtureArrangement}:{...s.card_styles[id],...args.patch};if(args.reset_layout){for(const key of ['manual_layout','offset_x','offset_y'])delete s.card_styles[id][key];delete s.directions[id];}}}if(a==='style')s.style={...s.style,...args.style};result=s;}
else if(route==='undo-edit'||route==='redo-edit'){const undo=route==='undo-edit';fixtureHistory.undo_count+=undo?-1:1;fixtureHistory.redo_count+=undo?1:-1;result={display:true,...fixtureHistory};}
else if(route==='library-folder')result={path:'shelf',root:'shelf',parent:'',images:0,entries:[{path:'fixture',name:'Book.cbz',kind:'book',favorite:false}]};else if(route==='manga-folders')result=args.folders||[];else if(route==='library-resolve')result=args.paths;else if(route==='language-codes')result=LANGUAGE_CODES;else if(route==='ui-settings'){Object.assign(fixtureUI,args);result=fixtureUI;}else if(route==='library-view')result={entries:[{book:'fixture',series:'Test',volume:'1',title:'Test_1',source:'fixture',page:1,total_pages:3,translated:0,last_read:0}],categories:[{id:'ungrouped',kind:'ungrouped',name:'',books:['fixture']}],order:fixtureUI.library_order||{}};else if(route==='library')result=[{book:'fixture',series:'Test',volume:'1',title:'Test_1',source:'fixture',page:1,total_pages:3,translated:0,last_read:0}];else if(route==='library-categories')result=[{id:'ungrouped',kind:'ungrouped',name:'',books:['fixture']}];else if(route==='volume-list')result=[];else if(route==='batch-status')result={total:0};else if(route==='scan-manga')result={added:0,errors:[]};return new Response(JSON.stringify(result),{status:200,headers:{'Content-Type':'application/json'}});};
Element.prototype.setPointerCapture=function(id){this._capture=id;};Element.prototype.hasPointerCapture=function(id){return this._capture===id;};Element.prototype.releasePointerCapture=function(){this._capture=null;};
</script>'''.replace('BASE',json.dumps(base)).replace('ARRANGEMENT',json.dumps(display_settings.ARRANGEMENT_DEFAULTS))
tests=scenario('startup')

if '--startup' in sys.argv:
    tests=scenario('startup')

if '--layout' in sys.argv:
    tests=scenario('layout')

if '--visibility' in sys.argv:
    tests=scenario('visibility')


if '--requested' in sys.argv:
    tests=scenario('requested')


if '--optional-rules' in sys.argv:
    tests=scenario('optional-rules')


if '--links' in sys.argv:
    tests=scenario('links')


if '--group-links' in sys.argv:
    tests=scenario('group-links')


if '--page-seam' in sys.argv:
    tests=scenario('page-seam')

if '--arrangement-help' in sys.argv:
    tests=scenario('arrangement-help')

if '--inline-text' in sys.argv:
    tests=scenario('inline-text')

if '--editing-tools' in sys.argv:
    tests=scenario('editing-tools')


if '--rule-four' in sys.argv:
    tests=scenario('rule-four')


if '--panel' in sys.argv:
    tests=scenario('panel')


if '--lazy-library' in sys.argv:
    tests=scenario('lazy-library')


if '--pan' in sys.argv:
    tests=scenario('pan')

if '--selected-tools' in sys.argv:
    tests=scenario('selected-tools')

if '--comparison-close' in sys.argv:
    tests=scenario('comparison-close')

if '--card-files' in sys.argv or '--spread-settings' in sys.argv or '--library-import' in sys.argv or '--lifecycle' in sys.argv:
    setup=setup.replace('window.hostMessages=[];',"window.hostCallbacks=[];window.hostMessages=[];").replace('addEventListener(){}','addEventListener(type,callback){hostCallbacks.push(callback);}')
if '--card-files' in sys.argv:
    tests=scenario('card-files')

if '--library-import' in sys.argv:
    tests=scenario('library-import')

if '--lifecycle' in sys.argv:
    native=(ROOT/'app/native/ReaderWindow.cs').read_text('utf-8')
    script=re.search(r'CloseRequestScript = (".*?");',native).group(1)
    setup+='<script>window.nativeCloseScript='+script+';</script>'
    tests=scenario('lifecycle')
if '--dialog-actions' in sys.argv:
    tests=scenario('dialog-actions')
if '--volume-transition' in sys.argv:
    tests=scenario('volume-transition')
if '--page-alignment' in sys.argv:
    tests=scenario('page-alignment')
if '--direct-card' in sys.argv:
    tests=scenario('direct-card')

html=render_shell(ROOT, '__TOKEN__').replace('<html lang="ko">','<html lang="ko">'+setup).replace('</html>',tests+'</html>')
if '--corrections' in sys.argv:
    mock=r"""<script>
window.hostMessages=[];window.fixtureRequests=[];window.failSave=false;window.testErrors=[];
window.chrome={webview:{postMessage:value=>hostMessages.push(value)}};
window.addEventListener('error',event=>testErrors.push(event.message));
window.fetch=async(url,options)=>{const args=JSON.parse(options?.body||'{}');fixtureRequests.push({url,args});if(url==='/save-corrections'&&failSave)return new Response('write failed',{status:500});return new Response(JSON.stringify({text:'original MD',path:'fixture/glossary_ja_ko.md',code:'fixture-code',pair:['ja','ko'],exists:true}));};
</script>"""
    scenario=r"""<script>
const wait=ms=>new Promise(r=>setTimeout(r,ms)),assert=(v,m)=>{if(!v)throw Error(m);};
(async()=>{
 await wait(60);const area=document.getElementById('correctionsText'),x=document.getElementById('closeCorrections'),cancel=document.getElementById('cancelCorrections'),save=document.getElementById('saveCorrections');
 assert(area.value==='original MD'&&!area.disabled,'loads initial MD');
 assert(cancel.getBoundingClientRect().left>save.getBoundingClientRect().right,'cancel at right edge');
 assert(x.getBoundingClientRect().left>innerWidth-90&&x.getBoundingClientRect().top<60,'top-right X');
 const large=area.getBoundingClientRect().height;document.body.style.height='500px';await wait(30);assert(area.getBoundingClientRect().height<large,'text area follows native window height');
 area.value='changed MD';x.click();await wait(40);
 assert(hostMessages.at(-1)==='editor-close'&&fixtureRequests.at(-1).args.text==='changed MD','X saves then closes');
 assert(fixtureRequests.at(-1).args.previous_text==='original MD','save includes conflict baseline');
 assert(fixtureRequests.at(-1).args.code==='fixture-code','save preserves correction owner identity');
 closing=false;controls();area.value='cancelled change';const count=fixtureRequests.length;cancel.click();assert(fixtureRequests.length===count&&hostMessages.at(-1)==='editor-close','cancel does not save draft');
 area.value='native X change';await closeWithSave();assert(fixtureRequests.at(-1).args.text==='native X change'&&hostMessages.at(-1)==='editor-close','native window close uses same save');
 closing=false;controls();failSave=true;area.value='keep failed edit';await closeWithSave();
 assert(hostMessages.at(-1)==='editor-close-failed'&&!closing&&!area.disabled&&area.value==='keep failed edit','failed save keeps editor and contents');
 failSave=false;await closeWithSave();assert(hostMessages.at(-1)==='editor-close','retry can save and close');
 assert(fixtureRequests.every(r=>['/corrections','/save-corrections'].includes(r.url)),'corrections never touches card undo APIs');
 assert(!testErrors.length,testErrors.join('; '));document.body.innerHTML='<pre id="test-result">PASS: corrections resize layout, top-right X autosave, right-edge cancel, native close, failure/retry and isolation from card undo</pre>';
})().catch(error=>{document.body.innerHTML='<pre id="test-result"></pre>';document.getElementById('test-result').textContent='FAIL: '+error.stack;});
</script>"""
    html=(ROOT/'features/corrections/editor.html').read_text('utf-8').replace('<script>',mock+'<script>',1).replace('</html>',scenario+'</html>')

if '--card-region' in sys.argv:
    html=render_shell(ROOT, '__TOKEN__').replace('<script>',setup+'<script>',1).replace('</html>','<script src="/test_card_region_ui.js"></script></html>')

if '--box-eyedropper' in sys.argv:
    html=render_shell(ROOT, '__TOKEN__').replace('<script>',setup+'<script>',1).replace('</html>','<script src="/test_box_eyedropper_ui.js"></script></html>')

if '--languages' in sys.argv:
    html=render_shell(ROOT, '__TOKEN__').replace('<script>',setup+'<script>',1).replace('</html>','<script src="/test_card_languages_ui.js"></script></html>')

if '--spread-settings' in sys.argv:
    html=render_shell(ROOT, '__TOKEN__').replace('<script>',setup+'<script>',1).replace('</html>','<script src="/test_spread_settings_ui.js"></script></html>')

html=html.replace('LANGUAGE_CODES',json.dumps(json.loads((ROOT/'features/languages/language_codes.json').read_text('utf-8')),ensure_ascii=False))

if '--api-workflow' in sys.argv or '--selected-tools' in sys.argv:
    html=render_shell(ROOT, '__TOKEN__').replace('<script>',setup+'<script>',1).replace('</html>','<script src="/test_api_workflow_ui.js"></script></html>')

# Test scenarios must run after the bindings, just as they ran after the old inline script.
bundle_url,bundle_body=script_bundle(ROOT)
bundle_tag=f'<script src="{bundle_url}"></script>'
html=html.replace(bundle_tag, bundle_tag+'<script src="/tests/browser_bindings.js"></script>')
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_GET(self):
        if self.path=='/':data=html.encode();kind='text/html; charset=utf-8'
        elif self.path==bundle_url:data,kind=bundle_body,'text/javascript; charset=utf-8'
        elif self.path.startswith(('/image/','/alignment-image/')):
            width=900 if self.path.startswith('/image/layout/') and self.path.endswith('?ref=3.svg') else 1000
            data=f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="1400"><rect width="1000" height="1400" fill="white"/></svg>'.encode()
            kind='image/svg+xml'
        else:
            path=ROOT/self.path.lstrip('/')
            if not path.exists() and self.path.startswith('/test_'):path=ROOT/'tests'/self.path.lstrip('/')
            if not path.is_file():self.send_error(404);return
            data=path.read_bytes();kind='text/css' if path.suffix=='.css' else 'application/javascript' if path.suffix=='.js' else 'application/octet-stream'
        self.send_response(200);self.send_header('Content-Type',kind);self.end_headers();self.wfile.write(data)
server=HTTPServer(('127.0.0.1',0),Handler);threading.Thread(target=server.serve_forever,daemon=True).start()
try:
    with tempfile.TemporaryDirectory(prefix='msc_ui_') as tmp:

        import time,urllib.request
        # Use a real browser clock: virtual-time dump-dom can stop before rAF/autosave completes.
        browser=subprocess.Popen([r'C:\Program Files\Google\Chrome\Application\chrome.exe','--headless=new','--no-first-run','--disable-gpu','--disable-background-networking','--no-default-browser-check','--remote-debugging-port=0','--user-data-dir='+tmp,'--window-size=1600,1000','about:blank'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            portfile=pathlib.Path(tmp)/'DevToolsActivePort'
            deadline=time.monotonic()+15
            while not portfile.exists() and time.monotonic()<deadline:time.sleep(.1)
            port=int(portfile.read_text().splitlines()[0])
            runner=r"""
const [port,url]=process.argv.slice(1);
const pages=await(await fetch('http://127.0.0.1:'+port+'/json/list')).json();
const ws=new WebSocket(pages.find(p=>p.type==='page').webSocketDebuggerUrl);
await new Promise((resolve,reject)=>{ws.onopen=resolve;ws.onerror=reject;});
let sequence=0;const pending=new Map();
ws.onmessage=e=>{const msg=JSON.parse(e.data),entry=pending.get(msg.id);if(entry){pending.delete(msg.id);clearTimeout(entry.timer);msg.error?entry.reject(Error(JSON.stringify(msg.error))):entry.resolve(msg.result);}};
function call(method,params={}){return new Promise((resolve,reject)=>{const id=++sequence,timer=setTimeout(()=>{pending.delete(id);reject(Error('CDP timeout: '+method));},5000);pending.set(id,{resolve,reject,timer});ws.send(JSON.stringify({id,method,params}));});}
try{
 await call('Page.enable');await call('Runtime.enable');await call('Page.navigate',{url});
 let outcome=null;const deadline=Date.now()+30000;
 while(Date.now()<deadline){const value=await call('Runtime.evaluate',{expression:"document.getElementById('test-result')?.textContent",returnByValue:true});if(value.result?.value){outcome=value.result.value;break;}await new Promise(r=>setTimeout(r,100));}
 if(!outcome){const errors=await call('Runtime.evaluate',{expression:"JSON.stringify({errors:window.testErrors,ready:document.readyState})",returnByValue:true});outcome='NO RENDERED TEST RESULT: '+errors.result?.value;}
 if(process.env.MSC_UI_SCREENSHOT&&outcome?.startsWith('PASS')){
  const bounds=await call('Runtime.evaluate',{expression:"(()=>{if(window.testScreenshotClip)return window.testScreenshotClip;const r=document.getElementById('btRulesDialog').getBoundingClientRect();return {x:r.x,y:r.y,width:r.width,height:r.height,scale:1};})()",returnByValue:true});
  const shot=await call('Page.captureScreenshot',{format:'png',clip:bounds.result.value});
  (await import('node:fs')).writeFileSync(process.env.MSC_UI_SCREENSHOT,Buffer.from(shot.data,'base64'));
 }
 process.stdout.write(outcome);
}finally{await call('Browser.close').catch(()=>{});ws.close();}
"""
            result=subprocess.run(['node','--input-type=module','-e',runner,str(port),f'http://127.0.0.1:{server.server_port}/'],capture_output=True,text=True,encoding='utf-8',timeout=45)
            print(result.stdout or result.stderr)
            if result.returncode or not result.stdout.startswith('PASS'):raise SystemExit(1)
        finally:
            try:browser.wait(timeout=8)
            except subprocess.TimeoutExpired:browser.terminate();browser.wait(timeout=5)

finally:server.shutdown();server.server_close()
