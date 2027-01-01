"""Resolve app-local Python paths and isolate optional packages in child processes."""
from pathlib import Path
import runpy
import sys


class WorkerRuntime:
    def __init__(self, root):
        root = Path(root)
        runtime = root / 'Runtime'
        old = root / 'OCR/Runtime'
        self.python = runtime / 'python.exe'
        self.packages = runtime / 'Lib/site-packages'
        self.ocr = runtime / 'OCR'
        self.portable = (runtime / 'python312._pth').is_file()
        # Older installations may still have packages in OCR/Runtime. Never launch its Python.
        if not self.packages.is_dir() and (old / 'Lib/site-packages').is_dir():
            self.packages = old / 'Lib/site-packages'
            self.ocr = old

        # In a compact build the application root is System. Only optional
        # downloads belong beside it; keep bundled extensions in the runtime.
        self.compact = (root / 'App.zip').is_file()
        self.models = (root.parent if self.compact else root) / 'Models'
        self.translation = self.models / 'Translation' if self.compact else self.models
        self.engines = (self.translation if self.compact else root) / 'Engines'
        self.dictionaries = self.models / 'Dictionaries' if self.compact else self.packages
        self.ocr_models = self.models / 'OCR' if self.compact else root / 'OCR/Models'
        self.shared = {}
        self.shared_ocr = False
        self.ocr_packages = self.packages
        if self.compact:
            from app.storage_paths import installation_profile
            self.ocr = self.ocr_models / 'Runtime'
            profile = installation_profile(root)
            if profile.get('portable') and Path(profile['portable']) == root.resolve().parent:
                if profile.get('portable_ocr'):
                    folder = Path(profile['portable_ocr'])
                    if not folder.is_absolute():
                        raise ValueError('공유 OCR 폴더의 전체 경로가 필요합니다.')
                    self.ocr_models = folder / 'Models'
                    self.ocr_packages = folder / 'Runtime/Lib/site-packages'
                    self.shared_ocr = True
                    self.shared.update(ja=str(folder), en=str(folder))
                if profile.get('portable_unidic'):
                    folder = Path(profile['portable_unidic'])
                    if not folder.is_absolute() or folder.name.lower() != 'unidic_lite':
                        raise ValueError('공유 음역 사전의 unidic_lite 폴더 전체 경로가 필요합니다.')
                    self.dictionaries = folder.parent
                    self.shared['unidic'] = str(folder)

    def ocr_folder(self, group):
        return self.ocr_models / group if self.compact and not self.shared_ocr else self.ocr_models

    def import_paths(self):
        yield self.packages
        yield self.dictionaries
        if self.shared_ocr:
            yield self.ocr_packages
        else:
            yield self.ocr / 'Optional'
            yield self.ocr / 'Libraries'

    def ocr_environment(self):
        return dict(HF_HOME=str(self.ocr_folder('ja')),
                    XDG_CACHE_HOME=str(self.ocr_folder('shared')),
                    HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1')

    def command(self, script):
        args = [str(self.python), '-I', '-B', '-u', '-X', 'utf8']
        source = Path(__file__).resolve().parents[1]
        if source.is_file():
            module = '.'.join(Path(script).relative_to(source).with_suffix('').parts)
            return args + ['-m', 'core.worker_runtime', module]
        return args + [str(Path(__file__).resolve()), str(script)]


if __name__ == '__main__':
    source = Path(__file__).resolve().parents[1]
    runtime = WorkerRuntime(source.parent)
    # The viewer's isolated search path stays unchanged. Only workers need these modules.
    sys.path.insert(0, str(source))
    for path in runtime.import_paths():
        if path.is_dir() and str(path) not in sys.path:
            sys.path.append(str(path))
    sys.argv.pop(0)
    if source.is_file():
        runpy.run_module(sys.argv[0], run_name='__main__', alter_sys=True)
    else:
        runpy.run_path(sys.argv[0], run_name='__main__')
