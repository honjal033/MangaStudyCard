"""Build from clean, pinned Windows dependencies. Never copy an installed profile."""
from pathlib import Path
import argparse
import hashlib
import re
import subprocess
import zipfile

SOURCE = Path(__file__).resolve().parents[1]
PREFIX = 'MangaStudyCard/'
BASE_SHA = '61cf3a1c5cd34e0605c409eb214170d9ae154ddacf2e209a5c5bfd1d8bdb69b6'


def build(base, target):
    with base.open('rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != BASE_SHA:
            raise ValueError('Expected the original 0.1.1 portable dependencies')
    version = re.search(r"^CURRENT = 'v([0-9.]+)'", (SOURCE/'app/updates.py').read_text('utf8'), re.M)[1]
    native = (SOURCE/'app/native/Version.cs').read_text('utf8')
    for tag in (f'AssemblyVersion("{version}.0")', f'AssemblyFileVersion("{version}.0")',
                f'AssemblyInformationalVersion("{version}")', f'DisplayVersion = "Beta {version}"'):
        if tag not in native:
            raise ValueError('Launcher and updater versions must match before packaging')
    system = target / 'System'
    system.mkdir(parents=True, exist_ok=False)
    for group in ('OCR', 'Translation', 'Dictionaries'):
        (target/'Models'/group).mkdir(parents=True, exist_ok=True)
    subprocess.run(['powershell.exe','-NoProfile','-ExecutionPolicy','Bypass','-File',
                    str(SOURCE/'build-reader.ps1'),'-OutputPath',str(target/'망가스튜디오.exe')],check=True)
    with zipfile.ZipFile(base) as old, zipfile.ZipFile(system/'App.zip','w',zipfile.ZIP_DEFLATED) as app:
        # Explicit package marker is required by zipimport for the namespace.
        app.writestr('features/__init__.py',b'')
        for path in sorted(SOURCE.rglob('*')):
            rel = path.relative_to(SOURCE)
            if set(rel.parts) & {'native','tests','tools','__pycache__'} or not path.is_file():
                continue
            if path.suffix in {'.py','.html','.js','.json','.css','.otf','.txt'}:
                # Avoid inflating the large Korean font on each WebView font request.
                method = zipfile.ZIP_STORED if rel.as_posix() == 'assets/fonts/SourceHanSansKR-Regular.otf' else zipfile.ZIP_DEFLATED
                app.write(path, rel.as_posix(), compress_type=method)
        for item in old.infolist():
            name = item.filename.removeprefix(PREFIX)
            if item.is_dir() or name.startswith('Source/') or name in {
                'MangaStudyCard.exe','Runtime/reader.py','Runtime/python.cat','Runtime/pythonw.exe'}:
                continue
            data = old.read(item)
            if name == 'Runtime/python312._pth':
                data = b'python312.zip\n.\n../App.zip\n'
            if name == 'OCR/Models/en_PP-OCRv5_mobile_rec/LICENSE.txt':
                app.writestr(name, data)
                continue
            if name == '시작 안내.txt':
                data = data.decode('utf-8-sig').replace('Beta 0.1.1  |', f'Beta {version}  |').replace(
                    '설정 → 업데이트 확인 및 적용', '설정 → 업데이트 · 진단 → 업데이트 확인 및 적용').replace(
                    '로컬 엔진 · 모델에서', '로컬 엔진 · 모델 설정에서').replace(
                    'MangaStudyCard.exe','망가스튜디오.exe').replace(
                    'Source/assets/', 'App.zip 안의 assets/').replace('구성 요소 및 라이선스',
                    '아래 구성 요소 경로와 기본 데이터 경로는 System 폴더 기준입니다.\n구성 요소 및 라이선스').replace(
                    '개인 DB와 로그는 Data, 번역 설정은 Configs에 저장됩니다.',
                    '추가 설치 파일은 실행 파일 옆의 Models에 저장됩니다. OCR은 OCR, 번역 모델과 실행기는 Translation, 음역 사전은 Dictionaries에 들어갑니다.\n'
                    '개인 DB와 로그는 System/Data, 번역 설정은 System/Configs에 저장됩니다.').replace(
                    'Runtime 아래 Lib/site-packages, OCR/Libraries, OCR/Optional의 각 패키지와 dist-info',
                    'Models/OCR/Runtime 및 Models/Dictionaries의 각 패키지와 App.zip 안의 dist-info').replace(
                    '영어 모델 — OCR/Models/', '영어 모델 — App.zip 안의 OCR/Models/').encode('utf-8-sig')
            if name.endswith('.cmd'):
                data = b'@echo off\r\n"%~dp0Runtime\\python.exe" -I -B -m app.storage_paths\r\n'
            prefix = 'Runtime/Lib/site-packages/'
            if name.startswith(prefix):
                sub = name[len(prefix):]
                if not (sub.endswith(('.pyd','.dll')) or sub=='fugashi/__init__.py'):
                    if sub == 'PIL/__init__.py':
                        # Binary codecs must be loaded from the filesystem.
                        data += b'\nimport sys, os\n__path__.append(os.path.join(os.path.dirname(sys.executable),"Lib","site-packages","PIL"))\n'
                    app.writestr(sub,data)
                    continue
            dest = system/name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
    entries = [f for f in target.rglob('*') if f.is_file()]
    print(len(entries), sum(f.stat().st_size for f in entries))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('base',type=Path)
    parser.add_argument('target',type=Path)
    args = parser.parse_args()
    build(args.base.resolve(),args.target.resolve())
