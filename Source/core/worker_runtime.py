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

    def command(self, script):
        return [str(self.python), '-I', '-B', '-u', '-X', 'utf8', str(Path(__file__).resolve()), str(script)]


if __name__ == '__main__':
    source = Path(__file__).resolve().parents[1]
    runtime = WorkerRuntime(source.parent)
    # The viewer's isolated search path stays unchanged. Only workers need these modules.
    sys.path.insert(0, str(source))
    sys.path.extend(str(path) for path in (runtime.packages, runtime.ocr / 'Optional',
                                            runtime.ocr / 'Libraries') if path.is_dir())
    sys.argv.pop(0)
    runpy.run_path(sys.argv[0], run_name='__main__')
