"""User-initiated installs from a fixed, hash-pinned catalog. No network on startup."""
import hashlib
import json
import os
from importlib.resources import files
from pathlib import Path
from core.worker_runtime import WorkerRuntime
import shutil
import tempfile
import threading
import urllib.request
import zipfile

FILES = json.loads((files(__package__) / 'model_files.json').read_text('utf-8'))
OCR_PACKAGES = {'libraries': 'Libraries', 'runtime': 'Optional'}
GROUPS = {'ja': ('libraries', 'runtime', 'shared', 'ja'), 'en': ('libraries', 'runtime', 'shared', 'en'),
          'dna': ('engine', 'dna'), 'unidic': ('unidic',)}
DNA = next(item['path'] for item in FILES if item['group'] == 'dna')
SERVER = 'llama-b12478-cpu/llama-server.exe'


def translation_paths(root):
    runtime = WorkerRuntime(root)
    return dict(folder=str(runtime.translation), server=str(runtime.engines / SERVER),
                dna=str(runtime.translation / DNA))


def dictionary_dir(root):
    return WorkerRuntime(root).dictionaries / 'unidic_lite'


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


def target(root, item, runtime=None):
    group = item['group']
    runtime = runtime or WorkerRuntime(root)
    if group == 'unidic':
        return runtime.dictionaries / 'unidic_lite'
    if group == 'engine':
        return runtime.engines / SERVER
    if group == 'dna':
        return runtime.translation / item['path']
    if group in OCR_PACKAGES:
        return runtime.ocr / OCR_PACKAGES[group] / '.complete'
    return runtime.ocr_folder(group) / item['path']


def needed(root, model, runtime=None):
    runtime = runtime or WorkerRuntime(root)
    packages = runtime.ocr_packages
    # Earlier portable builds bundled the libraries. Never disturb a developer's GPU runtime.
    included = {}
    if model in ('ja', 'en'):
        for group, module in [('libraries', 'mokuro'), ('runtime', 'torch')]:
            included[group] = ((packages/module/'__init__.py').is_file() or
                               (not runtime.shared_ocr and (runtime.ocr/OCR_PACKAGES[group]/'.complete').is_file()))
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
        path = target(root, item, runtime)
        if not path.is_file() or (group != 'engine' and path.stat().st_size != item['size']):
            yield item


def check_ocr(root, model):
    if model not in ('ja', 'en') or not WorkerRuntime(root).portable:
        return
    runtime = WorkerRuntime(root)
    if any(needed(root, model, runtime)):
        if runtime.shared_ocr:
            raise ValueError('공유 OCR 파일을 확인해 주세요. ' + runtime.shared[model])
        raise ValueError('설정 → AI 번역 → 모델 설치에서 ' + ('일본어' if model=='ja' else '영어') + ' OCR을 먼저 설치해 주세요.')


class Installer:
    def __init__(self, root, settings=None):
        self.settings = settings
        self.root = root
        self.state = dict(running=False, message='', model='', downloaded=0, total=0)
        self.lock = threading.Lock()

    def dna_plan(self, runtime):
        paths = translation_paths(self.root)
        items = list(needed(self.root, 'dna', runtime))
        if not self.settings:
            return paths, items
        config = self.settings()
        active = config.get('model') or ''
        engines = config.get('model_executables') or {}
        folder = Path(config.get('model_folder') or paths['folder'])
        size = next(i['size'] for i in FILES if i['group'] == 'dna')
        # Only check configured paths and catalog locations. Never scan or hash GBs on menu open.
        for candidate in (active, *engines, folder / DNA, folder / Path(DNA).name, paths['dna']):
            model = Path(candidate)
            if model.name.casefold() != Path(DNA).name.casefold():
                continue
            if not model.is_file() or model.stat().st_size != size:
                continue
            selected = bool(active) and model == Path(active)
            exe = config.get('executable') if selected else engines.get(os.path.normcase(str(model)))
            paired = bool(exe and Path(exe).suffix.lower() == '.exe' and Path(exe).is_file())
            if paired:
                paths['server'] = str(exe)
            paths.update(external_dna=model != Path(paths['dna']), dna_active=selected and paired,
                         dna=str(model), folder=str(folder if model.is_relative_to(folder) else model.parent))
            items = [i for i in items if i['group'] == 'engine' and not paired]
            break
        return paths, items

    def status(self):
        with self.lock:
            state = self.state.copy()
        runtime = WorkerRuntime(self.root)
        state['shared'] = runtime.shared
        state['sizes'] = {key: sum(i['size'] for i in needed(self.root, key, runtime))
                          for key in GROUPS if key != 'dna'}
        try:
            paths, items = self.dna_plan(runtime)
            state.update(paths)
            state['sizes']['dna'] = sum(i['size'] for i in items)
        except (OSError, ValueError, TypeError, AttributeError):
            state['dna_error'] = '로컬 엔진 설정과 모델 경로를 확인해 주세요.'
            state['sizes']['dna'] = None
        return state

    def start(self, model):
        if model not in GROUPS:
            raise ValueError('지원하는 모델을 선택해 주세요.')
        with self.lock:
            if self.state['running']:
                raise ValueError('다른 모델 설치가 진행 중입니다.')
            runtime = WorkerRuntime(self.root)
            if model in runtime.shared:
                raise ValueError('공유 항목은 개발자용에서 관리합니다. ' + runtime.shared[model])
            items = self.dna_plan(runtime)[1] if model == 'dna' else list(needed(self.root, model, runtime))
            if not items:
                self.state.update(message='이미 설치되어 있습니다.', model=model, downloaded=0, total=0)
                return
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
            runtime = WorkerRuntime(self.root)
            # Never publish downloads into a shared installation, even after a profile change.
            if model in runtime.shared:
                raise ValueError('공유 항목은 개발자용에서 관리합니다.')
            work = runtime.models if runtime.compact else self.root / 'Temp' / 'Models'
            work.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=work, prefix='.install-') as tmp:
                temp = Path(tmp)
                last_package = {i['group']: i for i in items if i['group'] in OCR_PACKAGES}
                for item in items:
                    name = Path(item['path']).name
                    with self.lock:
                        self.state['message'] = name + ' 설치 중'
                    dest = target(self.root, item, runtime)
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
                    ref = runtime.ocr_folder('ja') / 'hub/models--kha-white--manga-ocr-base/refs/main'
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
