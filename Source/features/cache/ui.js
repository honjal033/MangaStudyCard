/** Only the native host has access to the active WebView2 profile. */
ReaderApp.define('viewerCache', app => {
 const settings = data => app.transport.api('ui-settings', data || {});
 const format = bytes => (bytes / 1048576).toFixed(1) + ' MB';
 let dialog, nextId = 0;
 const requests = new Map();
 function request(action, limit = 0) {
  const id = ++nextId;
  return new Promise((resolve, reject) => {
   const timer = setTimeout(() => {
    requests.delete(id);
    reject(Error('캐시 응답이 없습니다. 뷰어를 다시 실행해 주세요.'));
   }, 30000);
   requests.set(id, result => {
    clearTimeout(timer);
    requests.delete(id);
    if (result.error) reject(Error(result.error));
    else resolve(result);
   });
   app.imports.host.postMessage('cache:' + action + ':' + id + ':' + limit);
  });
 }
 async function check() {
  if (dialog) return;
  try {
   const {cache_limit_mb: limit} = await settings();
   if (limit > 0 && !dialog) await request('check', limit);
  } catch (error) { app.transport.reportClientError('자동 캐시 정리 · ' + error.message); }
 }
 function open() {
  app.session.el('toolsDialog').close();
  if (dialog) return;
  const d = dialog = document.createElement('dialog');
  d.className = 'work-dialog';
  d.setAttribute('aria-label','캐시 관리');
  d.innerHTML = `<h3>캐시 관리</h3>
   <strong>현재 사용량 <output>계산 중…</output></strong>
   <p class="work-description" data-detail></p>
   <fieldset><legend>자동 정리</legend>
   <label>정리 기준 <input type="number" min="0" max="2147483647" step="1" required style="width:8em"> MB</label>
   <p class="work-description">시작할 때와 이후 한 시간마다 확인합니다. 두 캐시의 합계가 기준을 넘으면 비웁니다. <span data-default></span>0을 입력하면 자동 정리를 끕니다.</p></fieldset>
   <p class="work-description">목록, 책갈피, 자막, 개인 설정과 모델은 유지됩니다.</p>
   <p role="status" aria-live="polite"></p>
   <div class="work-actions"><button data-save>저장</button><button data-clear>캐시 비우기</button><button data-close>닫기</button></div>`;
  const el = selector => d.querySelector(selector);
  const field = el('input'), save = el('[data-save]'), clear = el('[data-clear]'), status = el('[role=status]');
  let loaded = false, persisted;
  async function run(action) {
   if (action === 'check' && !field.reportValidity()) return;
   field.disabled = save.disabled = clear.disabled = true;
   status.textContent = action === 'clear' ? '캐시를 비우는 중…' : '';
   let saved = false;
   try {
    if (action !== 'clear') {
     const data = await settings(action === 'check' ? {cache_limit_mb:field.valueAsNumber} : {});
     if (!Number.isInteger(data.cache_limit_mb)) throw Error('캐시 설정을 불러오지 못했습니다.');
     field.value = persisted = data.cache_limit_mb;
     if (data.cache_default_mb != null) el('[data-default]').textContent = '기본값은 ' + data.cache_default_mb + ' MB입니다. ';
     loaded = true;
     saved = action === 'check';
    }
    const result = await request(action, action === 'check' ? field.valueAsNumber : 0);
    const total = result.disk + result.code;
    el('output').textContent = format(total);
    el('[data-detail]').textContent = '일반 캐시 ' + format(result.disk) + '　·　코드 캐시 ' + format(result.code);
    status.textContent = (saved ? '설정을 저장했습니다. ' : '') + (result.cleared ?
     '캐시를 비웠습니다. 실행 중에는 일부 파일이 다시 생길 수 있습니다.' : '');
   } catch (error) {
    if (action === 'check' && !saved) field.value = persisted;
    else {
     el('output').textContent = '확인 불가';
     el('[data-detail]').textContent = '';
    }
    status.textContent = (saved ? '설정을 저장했습니다. ' : '') + error.message;
   } finally {
    field.disabled = save.disabled = clear.disabled = !loaded;
   }
  }
  save.onclick = () => run('check');
  clear.onclick = () => run('clear');
  el('[data-close]').onclick = () => d.close();
  d.onclose = () => { dialog = null; d.remove(); };
  document.body.append(d);
  d.showModal();
  run('status');
 }
 return {mount() {
  app.session.el('openCacheSettings').onclick = open;
  app.imports.host.addEventListener('message', event => {
   const result = event.data?.viewerCache;
   if (result) requests.get(result.id)?.(result);
  });
  if (!app.session.libraryWindow) {
   check();
   setInterval(check, 3600000);
  }
 }};
});
