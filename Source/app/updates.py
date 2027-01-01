"""GitHub portable release discovery, verified staging and post-exit replacement."""
import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import zipfile

CURRENT = 'v0.1.2'
REPO = 'honjal033/MangaStudyCard'
API = f'https://api.github.com/repos/{REPO}/releases?per_page=100'
TAG = re.compile(r'v(\d+)\.(\d+)\.(\d+)(?:-beta\.(\d+))?')
ROOT_FILES = {'MangaStudyCard.exe', 'Microsoft.Web.WebView2.Core.dll',
              'Microsoft.Web.WebView2.WinForms.dll', 'WebView2Loader.dll',
              'LICENSE.txt', '시작 안내.txt', '진단 로그 폴더 열기.cmd'}
REQUIRED = {'MangaStudyCard.exe', 'Runtime/python.exe', 'Runtime/python312.dll',
            'Runtime/python312.zip', 'Runtime/python312._pth', 'Source/reader.py',
            'Source/app/updates.py', 'Source/reader.html', 'WebView2Loader.dll'}


PACKED_EXE = '망가스튜디오.exe'
PACKED_REQUIRED = {PACKED_EXE, 'System/App.zip', 'System/Runtime/python.exe',
                   'System/Runtime/python312.dll', 'System/Runtime/python312._pth',
                   'System/Runtime/python312.zip', 'System/Microsoft.Web.WebView2.Core.dll',
                   'System/Microsoft.Web.WebView2.WinForms.dll', 'System/WebView2Loader.dll'}


def version(tag):
    match = TAG.fullmatch(tag)
    if not match:
        return ()
    major, minor, patch, beta = match.groups()
    return (int(major), int(minor), int(patch), beta is None, int(beta or 0))


def latest(releases):
    choices = []
    for release in releases:
        tag = release.get('tag_name', '')
        if release.get('draft') or not version(tag):
            continue
        name = f'MangaStudyCard-{tag[1:]}-windows-x64-portable.zip'
        for asset in release.get('assets', []):
            if asset.get('name') == name and asset.get('state') == 'uploaded':
                choices.append((tag, asset))
    if not choices:
        raise ValueError('배포된 Windows 포터블 파일이 없습니다.')
    tag, asset = max(choices, key=lambda item: version(item[0]))
    digest = asset.get('digest') or ''
    if not re.fullmatch('sha256:[a-f0-9]{64}', digest) or not 0 < asset['size'] <= 2**31:
        raise ValueError('GitHub에서 파일 검증 정보를 확인할 수 없습니다.')
    return dict(tag=tag, digest=digest[7:], size=asset['size'],
                url=f"https://github.com/{REPO}/releases/download/{tag}/{asset['name']}")


def development(root):
    return any((root / marker).exists() for marker in ('Source/build-reader.ps1', '.git', 'Source/tests', 'AGENTS.md'))


def managed(name):
    if name in ROOT_FILES or name == 'OCR/Models/en_PP-OCRv5_mobile_rec/LICENSE.txt':
        return True
    parts = name.split('/')
    if name.startswith('Source/'):
        return not name.startswith(('Source/tests/', 'Source/tools/'))
    if name.startswith('Runtime/'):
        if len(parts) == 2:
            return name.endswith(('.dll','.exe','.zip','.pyd','._pth','.cat','.py','.txt'))
        if name.startswith('Runtime/Lib/site-packages/') and len(parts)>4:
            return parts[3] in ('PIL','fugashi','fugashi.libs') or parts[3].startswith(('pillow-','fugashi-'))
    return False


def installation_root(root):
    # The compact layout keeps the launcher one level above the private runtime.
    return root.parent if (root/'App.zip').is_file() else root


def validate(archive, digest, root, output=None):
    with archive.open('rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != digest:
            raise ValueError('업데이트 파일의 SHA-256이 일치하지 않습니다.')
    packed = (root / 'System/App.zip').is_file()
    seen = set()
    total = 0
    with zipfile.ZipFile(archive) as z:
        for entry in z.infolist():
            if entry.is_dir():
                continue
            name = entry.filename.removeprefix('MangaStudyCard/')
            total += entry.file_size
            allowed = managed(name)
            if packed:
                sub = name.removeprefix('System/')
                allowed = name == PACKED_EXE or (sub != name and
                    (sub == 'App.zip' or (not sub.startswith('Source/') and managed(sub))))
            if (name == entry.filename or not allowed or name.casefold() in seen
                    or total > 2**31 or any(not p or p.endswith((' ','.')) or ':' in p or '\\' in p
                                           or Path(p).is_reserved() for p in name.split('/'))
                    or (root/name).resolve() != root.resolve()/name):
                raise ValueError('허용되지 않은 업데이트 파일 경로입니다.')
            seen.add(name.casefold())
            if output is not None:
                path = output / name
                path.parent.mkdir(parents=True, exist_ok=True)
                with z.open(entry) as src, path.open('xb') as dest:
                    shutil.copyfileobj(src, dest)
        if not all(name.casefold() in seen for name in (PACKED_REQUIRED if packed else REQUIRED)):
            raise ValueError('필수 실행 파일이 없는 배포본입니다.')


def replace_files(root, fresh, backup):
    changed = []
    try:
        for source in sorted(fresh.rglob('*')):
            if not source.is_file():
                continue
            rel = source.relative_to(fresh)
            target = root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.is_file() and target.stat().st_size == source.stat().st_size:
                with target.open('rb') as a, source.open('rb') as b:
                    if hashlib.file_digest(a, 'sha256').digest() == hashlib.file_digest(b, 'sha256').digest():
                        continue
            saved = backup / rel if target.exists() else None
            if saved:
                saved.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(target, saved)
            source.replace(target)
            changed.append((target, saved))
    except Exception:
        for target, saved in reversed(changed):
            if saved:
                saved.replace(target)
            else:
                target.unlink(missing_ok=True)
        raise


def apply(root, digest):
    if development(root) or not re.fullmatch('[0-9a-f]{64}', digest):
        raise ValueError('개발용 소스에는 업데이트를 적용하지 않습니다.')
    folder = root / 'Temp/Updates'
    archive = folder / 'portable.zip'
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        fresh = Path(tmp)
        destination = installation_root(root)
        validate(archive, digest, destination, fresh)
        backup = folder/'previous'
        if backup.exists():
            if backup.resolve() != folder.resolve()/'previous':
                raise ValueError('백업 폴더를 확인하세요.')
            shutil.rmtree(backup)
        replace_files(destination, fresh, backup)
    archive.unlink(missing_ok=True)


def fetch(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers={
        'User-Agent':'MangaStudyCard/'+CURRENT,'Accept':'application/vnd.github+json' if url==API else '*/*'
    }), timeout=45)


class Updates:
    def __init__(self, root, config):
        self.root = root
        self.setting = config/'update-settings.json'
        self.lock = threading.RLock()
        self.release = None
        self.folder = root/'Temp/Updates'
        self.dev = development(root)
        self.state = dict(current=CURRENT, dev=self.dev, automatic=False, phase='idle', message='', latest='')
        if not self.dev and self.setting.is_file():
            try:
                self.state['automatic'] = json.loads(self.setting.read_text('utf-8')).get('automatic') is True
            except (OSError, ValueError, AttributeError):
                pass

    def clear_runners(self):
        # Each post-exit process uses a copy of Python so it can replace the original.
        if self.dev or not self.folder.is_dir() or self.folder.resolve()!=self.root.resolve()/'Temp/Updates':
            return
        for path in self.folder.glob('runner-*'):
            if (re.fullmatch(r'runner-[0-9a-f]{32}',path.name) and path.resolve()==path
                    and (path/'python312._pth').is_file() and (path/'python.exe').is_file()
                    and time.time()-path.stat().st_mtime > 60):
                shutil.rmtree(path,ignore_errors=True)

    def request(self, action, enabled=False):
        if action=='startup':
            self.clear_runners()
        with self.lock:
            if action=='setting' and not self.dev and enabled != self.state['automatic']:
                self.setting.parent.mkdir(parents=True,exist_ok=True)
                tmp=self.setting.with_suffix('.tmp')
                tmp.write_text(json.dumps(dict(automatic=enabled)), 'utf-8')
                tmp.replace(self.setting)
                self.state['automatic']=enabled
            if action=='startup' and self.state['automatic'] and self.state['phase']=='idle':
                action='auto'
            if action in ('check','auto','download') and self.state['phase'] not in ('checking','downloading'):
                download=action=='download'
                if download and (self.dev or not self.release or version(self.release['tag'])<=version(CURRENT)):
                    raise ValueError('적용할 수 있는 새 버전이 없습니다.')
                self.state.update(phase='downloading' if download else 'checking',message='',ready='')
                threading.Thread(target=self.run,args=(action,),daemon=True).start()
            return self.state.copy()

    def run(self, action):
        try:
            if action!='download':
                with fetch(API) as response:
                    release=latest(json.load(response))
                with self.lock:
                    self.release=release
                    self.state['latest']=release['tag']
                    if version(release['tag'])<=version(CURRENT):
                        self.state.update(phase='current',message='최신 버전입니다.')
                        return
                    if self.dev or action!='auto' or not self.state['automatic']:
                        self.state.update(phase='available',message='새 버전이 있습니다.')
                        return
                    self.state['phase']='downloading'
            release=self.release
            self.folder.mkdir(parents=True,exist_ok=True)
            if self.folder.resolve()!=self.root.resolve()/'Temp/Updates':
                raise ValueError('임시 폴더 경로를 확인해 주세요.')
            part=self.folder/'portable.part'
            with fetch(release['url']) as response, part.open('wb') as dest:
                while block:=response.read(1024*1024):
                    if dest.tell()+len(block)>release['size']:
                        raise ValueError('배포 파일 크기가 다릅니다.')
                    dest.write(block)
                    with self.lock:
                        self.state['message']=f"다운로드 중 · {dest.tell()*100//release['size']}%"
            if part.stat().st_size!=release['size']:
                raise ValueError('다운로드가 완료되지 않았습니다.')
            validate(part,release['digest'],installation_root(self.root))
            part.replace(self.folder/'portable.zip')
            with self.lock:
                self.state.update(phase='ready',message='파일 검증 완료',ready=release['digest'])
        except Exception as exc:
            with self.lock:
                self.state.update(phase='error',ready='',message='업데이트 확인 또는 다운로드 실패 · '+str(exc))


def handle_updates(app, handler, args):
    action=args.get('action','status')
    if action=='auto':
        raise ValueError('잘못된 요청입니다.')
    if action=='apply':
        if app.MODELS.status()['running'] or any(service and service.status().get('running')
                for service in (app.OCR,app.BATCH,app.TRANSLATOR)):
            raise ValueError('진행 중인 작업을 마친 뒤 업데이트해 주세요.')
    state=app.UPDATES.request(action,args.get('enabled') is True)
    if action=='apply' and (state['dev'] or state['phase']!='ready'):
        raise ValueError('업데이트 파일이 준비되지 않았습니다.')
    handler.send(json.dumps(state).encode(),'application/json')


if __name__=='__main__':
    packed = Path(__file__).resolve().parents[1].is_file()
    root = Path.cwd() if packed else Path(__file__).resolve().parents[2]
    pid, digest, restart = sys.argv[1:]
    try:
        kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        kernel.OpenProcess.restype=ctypes.c_void_p
        handle=kernel.OpenProcess(0x100000,False,int(pid))
        if handle:
            if kernel.WaitForSingleObject(ctypes.c_void_p(handle),30000)!=0:
                raise TimeoutError('앱 종료를 기다리는 시간이 초과되었습니다.')
            kernel.CloseHandle(ctypes.c_void_p(handle))
        time.sleep(.6)
        apply(root,digest)
    except Exception as error:
        ctypes.windll.user32.MessageBoxW(None,str(error),'Manga Study Card 업데이트 실패',0x10)
    if restart=='restart':
        exe = root.parent/PACKED_EXE if packed else root/'MangaStudyCard.exe'
        subprocess.Popen([str(exe)],cwd=exe.parent)
