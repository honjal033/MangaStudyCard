"""User-initiated installs from a fixed, hash-pinned catalog. No network on startup."""
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import threading
import urllib.request
import zipfile

FILES = json.loads(Path(__file__).with_name('model_files.json').read_text('utf-8'))
GROUPS = {'ja': ('runtime', 'shared', 'ja'), 'en': ('runtime', 'shared', 'en'),
          'dna': ('engine', 'dna')}
DNA = next(item['path'] for item in FILES if item['group'] == 'dna')
SERVER = 'Engines/llama-b12478-cpu/llama-server.exe'


def target(root, item):
    group = item['group']
    if group == 'engine':
        return root / SERVER
    if group == 'dna':
        return root / 'Models' / item['path']
    if group == 'runtime':
        return root / 'OCR/Runtime/Optional/.complete'
    return root / 'OCR/Models' / item['path']


def needed(root, model):
    dev = (root / 'OCR/Runtime/Lib/site-packages/torch/__init__.py').is_file()
    for item in FILES:
        group = item['group']
        if group not in GROUPS[model] or (group == 'runtime' and dev):
            continue
        path = target(root, item)
        if not path.is_file() or (group not in ('runtime','engine') and path.stat().st_size != item['size']):
            yield item


def check_ocr(root, model):
    if model not in ('ja', 'en') or not (root / 'OCR/Runtime/Scripts/python312._pth').exists():
        return
    if any(needed(root, model)):
        raise ValueError('설정 → AI 번역 → 모델 설치에서 ' + ('일본어' if model=='ja' else '영어') + ' OCR을 먼저 설치해 주세요.')


class Installer:
    def __init__(self, root):
        self.root = root
        self.state = dict(running=False, message='', model='', downloaded=0, total=0)
        self.lock = threading.Lock()

    def status(self):
        with self.lock:
            state = self.state.copy()
        state['sizes'] = {key: sum(i['size'] for i in needed(self.root, key)) for key in GROUPS}
        state['folder'] = str(self.root / 'Models')
        state['server'] = str(self.root / SERVER)
        state['dna'] = str(self.root / 'Models' / DNA)
        return state

    def start(self, model):
        if model not in GROUPS:
            raise ValueError('지원하는 모델을 선택해 주세요.')
        with self.lock:
            if self.state['running']:
                raise ValueError('다른 모델 설치가 진행 중입니다.')
            items = list(needed(self.root, model))
            size = sum(i['size'] for i in items)
            if shutil.disk_usage(self.root).free < size + (1500000000 if any(i['group']=='runtime' for i in items) else 120000000):
                raise ValueError('모델 설치에 필요한 디스크 여유 공간을 확인해 주세요.')
            self.state = dict(running=True, message='설치 준비 중', model=model, downloaded=0, total=size)
            threading.Thread(target=self.run, args=(items, model), daemon=True).start()

    def download(self, item, temp):
        path = temp / 'download.part'
        digest = hashlib.sha256()
        count = 0
        with urllib.request.urlopen(item['url'], timeout=90) as response, path.open('wb') as out:
            while block := response.read(1024*1024):
                count += len(block)
                if count > item['size']:
                    raise ValueError('파일 크기 불일치')
                digest.update(block)
                out.write(block)
                with self.lock:
                    self.state['downloaded'] += len(block)
        if count != item['size'] or digest.hexdigest() != item['sha256']:
            raise ValueError('다운로드 파일 검증 실패')
        return path

    def run(self, items, model):
        name = model
        try:
            work = self.root / 'Temp' / 'Models'
            work.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=work) as tmp:
                temp = Path(tmp)
                wheels = [i for i in items if i['group']=='runtime']
                for item in items:
                    name = Path(item['path']).name
                    with self.lock:
                        self.state['message'] = name + ' 설치 중'
                    dest = target(self.root, item)
                    group = item['group']
                    if group not in ('runtime', 'engine') and dest.exists():
                        raise ValueError('기존 파일의 크기가 다릅니다. 파일을 확인해 주세요.')
                    part = self.download(item, temp)
                    dest.parent.parent.mkdir(parents=True, exist_ok=True)
                    if group == 'runtime':
                        with zipfile.ZipFile(part) as archive:
                            archive.extractall(temp/'Optional')
                        if item == wheels[-1]:
                            (temp/'Optional/.complete').touch()
                            (temp/'Optional').rename(dest.parent)
                    elif group == 'engine':
                        with zipfile.ZipFile(part) as archive:
                            archive.extractall(temp/'engine')
                        exe, = (temp/'engine').rglob('llama-server.exe')
                        exe.parent.rename(dest.parent)
                    else:
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        part.rename(dest)
                if model == 'ja':
                    ref = self.root/'OCR/Models/hub/models--kha-white--manga-ocr-base/refs/main'
                    ref.parent.mkdir(parents=True, exist_ok=True)
                    if not ref.exists():
                        revision = next(i['path'].split('/snapshots/')[1].split('/')[0] for i in FILES if i['group']=='ja')
                        ref.write_text(revision, 'ascii')
            message = '설치 완료'
        except Exception as error:
            message = f'{name} 설치 실패 · {error}'
        with self.lock:
            self.state.update(running=False, message=message)


def handle_models(app, handler, args):
    if args.get('action') == 'install':
        app.MODELS.start(args.get('model'))
    handler.send(json.dumps(app.MODELS.status()).encode(), 'application/json')
