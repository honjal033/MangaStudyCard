"""User-initiated installs from a fixed, hash-pinned catalog. No network on startup."""
import hashlib
import json
from pathlib import Path
from core.worker_runtime import WorkerRuntime
import shutil
import tempfile
import threading
import urllib.request
import zipfile

FILES = json.loads(Path(__file__).with_name('model_files.json').read_text('utf-8'))
OCR_PACKAGES = {'libraries': 'Libraries', 'runtime': 'Optional'}
GROUPS = {'ja': ('libraries', 'runtime', 'shared', 'ja'), 'en': ('libraries', 'runtime', 'shared', 'en'),
          'dna': ('engine', 'dna'), 'unidic': ('unidic',)}
DNA = next(item['path'] for item in FILES if item['group'] == 'dna')
SERVER = 'Engines/llama-b12478-cpu/llama-server.exe'


def dictionary_dir(root):
    return WorkerRuntime(root).packages / 'unidic_lite'


def dictionary_ready(root):
    folder = dictionary_dir(root)
    return all((folder / name).is_file() for name in (
        '__init__.py', 'unidic.py', 'dicdir/matrix.bin', 'dicdir/sys.dic', 'dicdir/mecabrc'))


def reading_available(app):
    # Source fixtures and development environments use their own Python packages.
    root = getattr(app, 'APP', None)
    return not root or not WorkerRuntime(root).portable or dictionary_ready(root)


def extract_package(archive, temp, prefix):
    import tarfile
    # Only unpack the verified Python package, never run the archive's setup.py.
    with tarfile.open(archive, 'r:gz') as source:
        for member in source:
            if not member.isfile() or not member.name.startswith(prefix):
                continue
            path = (temp / member.name[len(prefix):]).resolve()
            if not path.is_relative_to(temp.resolve()):
                raise ValueError('잘못된 사전 파일 경로입니다.')
            path.parent.mkdir(parents=True, exist_ok=True)
            with source.extractfile(member) as inp, path.open('xb') as out:
                shutil.copyfileobj(inp, out)


def install_dictionary(archive, temp, dest):
    extract_package(archive, temp, 'unidic-lite-1.0.8/unidic_lite/')
    dest.parent.mkdir(parents=True, exist_ok=True)
    temp.rename(dest)


def extract_library(archive, folder, name):
    if name == 'yattag-1.16.1.tar.gz':
        extract_package(archive, folder/'yattag', 'yattag-1.16.1/yattag/')
        extract_package(archive, folder/'yattag/license', 'yattag-1.16.1/license/')
    else:
        with zipfile.ZipFile(archive) as package:
            package.extractall(folder)


def target(root, item):
    group = item['group']
    if group == 'unidic':
        return dictionary_dir(root)
    if group == 'engine':
        return root / SERVER
    if group == 'dna':
        return root / 'Models' / item['path']
    if group in OCR_PACKAGES:
        return WorkerRuntime(root).ocr / OCR_PACKAGES[group] / '.complete'
    return root / 'OCR/Models' / item['path']


def needed(root, model):
    runtime = WorkerRuntime(root)
    packages = runtime.packages
    # Earlier portable builds bundled the libraries. Never disturb a developer's GPU runtime.
    included = {}
    if model in ('ja', 'en'):
        for group, module in [('libraries', 'mokuro'), ('runtime', 'torch')]:
            included[group] = ((packages/module/'__init__.py').is_file() or
                               (runtime.ocr/OCR_PACKAGES[group]/'.complete').is_file())
    for item in FILES:
        group = item['group']
        if group not in GROUPS[model]:
            continue
        if group in OCR_PACKAGES:
            if not included[group]:
                yield item
            continue
        if group == 'unidic':
            if not dictionary_ready(root):
                yield item
            continue
        path = target(root, item)
        if not path.is_file() or (group != 'engine' and path.stat().st_size != item['size']):
            yield item


def check_ocr(root, model):
    if model not in ('ja', 'en') or not WorkerRuntime(root).portable:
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
            if shutil.disk_usage(self.root).free < size + (1500000000 if any(i['group'] in OCR_PACKAGES for i in items) else 300000000 if model=='unidic' else 120000000):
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
                last_package = {i['group']: i for i in items if i['group'] in OCR_PACKAGES}
                for item in items:
                    name = Path(item['path']).name
                    with self.lock:
                        self.state['message'] = name + ' 설치 중'
                    dest = target(self.root, item)
                    group = item['group']
                    if group not in OCR_PACKAGES and group != 'engine' and dest.exists():
                        raise ValueError('기존 파일의 크기가 다릅니다. 파일을 확인해 주세요.')
                    part = self.download(item, temp)
                    dest.parent.parent.mkdir(parents=True, exist_ok=True)
                    if group == 'unidic':
                        install_dictionary(part, temp/'dictionary', dest)
                    elif group in OCR_PACKAGES:
                        # Publish each dependency group only after every file has passed verification.
                        folder = temp / OCR_PACKAGES[group]
                        extract_library(part, folder, name)
                        if item == last_package[group]:
                            (folder/'.complete').touch()
                            folder.rename(dest.parent)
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
