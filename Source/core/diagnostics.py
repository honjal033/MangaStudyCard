"""Local diagnostics; never uploads reports or includes cards/configuration files."""
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
from core.worker_runtime import WorkerRuntime
import platform
import re
import secrets
import sys
import threading
import time
import traceback
import zipfile


def clean(value):
    text = str(value)
    for key in ('USERPROFILE', 'HOME'):
        home = os.environ.get(key)
        if home:
            text = text.replace(home, '<USER>')
    text = re.sub(r'(?i)(authorization|api[_-]?key|access[_-]?token|password|secret)([\s\"\x27:=]+)([^\s,;]+)', r'\1\2<REDACTED>', text)
    return text


class SafeFormatter(logging.Formatter):
    def format(self, record):
        return clean(super().format(record))


class Diagnostics:
    def __init__(self, data, app):
        self.data, self.app = Path(data), Path(app)
        self.folder = self.data / 'logs'
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
        except OSError:
            self.folder = Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'MangaStudyCard' / 'logs'
            self.folder.mkdir(parents=True, exist_ok=True)
        self.logger = logging.getLogger('manga-diagnostics')
        self.logger.setLevel(logging.INFO)
        self.logger.propagate = False
        handler = RotatingFileHandler(self.folder / 'app.log', maxBytes=2*1024*1024, backupCount=3, encoding='utf-8')
        handler.setFormatter(SafeFormatter('%(asctime)s %(levelname)s %(message)s'))
        self.logger.addHandler(handler)
        sys.excepthook = self.unhandled
        threading.excepthook = lambda args: self.unhandled(args.exc_type, args.exc_value, args.exc_traceback)
        self.logger.info('Backend started: %s', json.dumps(self.environment(), ensure_ascii=False))

    def unhandled(self, kind, value, tb):
        self.logger.error('Unhandled exception', exc_info=(kind, value, tb))

    def environment(self):
        runtime = WorkerRuntime(self.app)
        return dict(created=time.strftime('%Y-%m-%d %H:%M:%S %z'), os=platform.platform(),
                    machine=platform.machine(), python=sys.version, cpu_count=os.cpu_count(),
                    app_path=clean(self.app), executable=clean(sys.executable),
                    components={name: (self.app / name).exists() for name in
                                ('Runtime/python.exe', runtime.python.relative_to(self.app).as_posix(),
                                 (runtime.packages / 'PIL').relative_to(self.app).as_posix(),
                                 (runtime.packages / 'fugashi').relative_to(self.app).as_posix(),
                                 '../망가스튜디오.exe' if (self.app/'App.zip').is_file() else 'MangaStudyCard.exe', 'WebView2Loader.dll')})

    def report(self):
        for handler in self.logger.handlers:
            handler.flush()
        reports = self.folder / 'reports'
        reports.mkdir(exist_ok=True)
        target = reports / ('MangaStudyCard-diagnostics-' + time.strftime('%Y%m%d-%H%M%S') + '-' + secrets.token_hex(3) + '.zip')
        files = [self.folder / name for name in ('app.log', 'app.log.1', 'app.log.2', 'app.log.3', 'launcher.log', 'launcher.log.1')]
        files += [self.data / 'library' / name for name in ('ocr.log', 'translation.log')]
        try:
            with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as z:
                z.writestr('environment.json', json.dumps(self.environment(), ensure_ascii=False, indent=2))
                z.writestr('사용 안내.txt', '문제가 발생한 시각과 재현 순서를 적어 이 ZIP을 개발자에게 보내 주세요.\n카드·만화·DB·설정 파일은 포함하지 않습니다.\n오류 로그에는 파일 경로나 처리 중인 문장이 포함될 수 있으므로 전송 전 확인해 주세요.\n')
                for p in files:
                    if not p.is_file():
                        continue
                    with p.open('rb') as f:
                        f.seek(max(0, p.stat().st_size - 2*1024*1024))
                        z.writestr(p.name, clean(f.read().decode('utf-8', errors='replace')))
        except Exception:
            target.unlink(missing_ok=True)
            raise
        return target
