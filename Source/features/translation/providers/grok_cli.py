"""Grok Build headless translation with an independently installed or portable CLI."""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from contextlib import contextmanager
from tempfile import TemporaryDirectory

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from features.translation.providers.local import process_lifetime
from features.translation.providers.remote import (
    RemoteError, decode_translations, run_json_cli,
)


def find_executable(path='', application=None):
    if path:
        candidate = Path(path.strip().strip('"')).expanduser()
        if not candidate.is_absolute() or not candidate.is_file() or (os.name == 'nt' and candidate.suffix.lower() != '.exe'):
            raise ValueError('Grok Build 실행 파일의 전체 경로를 입력해 주세요.')
        return str(candidate.resolve())

    command = 'grok.exe' if os.name == 'nt' else 'grok'
    if application:
        app_folder = Path(application)
        candidate = app_folder / command
        if candidate.is_file():
            return str(candidate.resolve())
        if os.name == 'nt':
            portable = [file for file in app_folder.glob('grok-*-windows-*.exe') if file.is_file()]
            if portable:
                return str(max(portable, key=lambda file: file.stat().st_mtime).resolve())
    executable = shutil.which(command)
    if executable:
        return str(Path(executable).resolve())
    home = Path(os.environ.get('GROK_HOME') or Path.home() / '.grok')
    candidate = home / 'bin' / command
    if candidate.is_file():
        return str(candidate.resolve())
    if os.name == 'nt' and os.environ.get('LOCALAPPDATA'):
        candidate = Path(os.environ['LOCALAPPDATA']) / 'Microsoft' / 'WinGet' / 'Links' / command
        if candidate.is_file():
            return str(candidate.resolve())
    raise ValueError('Grok Build 실행 파일이 없습니다. 설치된 grok.exe나 휴대용 실행 파일의 경로를 지정해 주세요.')


def runtime(path='', application=None):
    executable = find_executable(path, application)
    try:
        check = subprocess.run(
            [executable, '--version'], stdin=subprocess.DEVNULL, capture_output=True,
            text=True, encoding='utf-8', errors='replace', timeout=10,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except (OSError, subprocess.TimeoutExpired):
        raise ValueError('Grok Build 실행 상태를 확인할 수 없습니다.') from None
    if check.returncode or 'grok' not in (check.stdout + check.stderr).lower():
        raise ValueError('선택한 실행 파일이 Grok Build CLI인지 확인해 주세요.')
    return dict(transport='grok', name='Grok Build CLI', executable=executable)


def parse_response(output, ids, *, image=False):
    try:
        envelope = json.loads(output)
        if envelope['stopReason'] != 'end_turn':
            raise ValueError()
        content = envelope['text'].strip()
        fenced = re.fullmatch(r'```(?:json)?[ \t]*\r?\n(.*?)\r?\n[ \t]*```', content, re.DOTALL | re.IGNORECASE)
        response = json.loads(fenced[1] if fenced else content)
    except (KeyError, TypeError, AttributeError, ValueError):
        raise RemoteError('Grok Build 번역 응답을 읽을 수 없어 기존 내용을 유지했습니다.') from None
    return response if image else decode_translations(response, ids, include_note=True)


@contextmanager
def session(config):
    with TemporaryDirectory(prefix='manga-grok-') as folder:
        directory = Path(folder)
        prompt_path = directory / 'translation-prompt.txt'
        job = None

        def send(prompt,schema,image):
            nonlocal job
            prompt_path.write_text(prompt, 'utf-8')
            # An empty --tools value restores Grok's default tools. Remove the one allowlisted tool.
            command = [config['executable'], '--prompt-file', str(prompt_path), '--output-format', 'json',
                       '--no-auto-update', '--no-plan', '--no-subagents', '--no-memory',
                       '--disable-web-search', '--tools', 'read_file', '--disallowed-tools', 'read_file,Agent',
                       '--deny', 'MCPTool', '--max-turns', '1']
            if image:
                command.extend(['--image',str(image)])
            try:
                with subprocess.Popen(command, cwd=directory, stdin=subprocess.DEVNULL,
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                      text=True, encoding='utf-8', errors='replace',
                                      creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)) as process:
                    try:
                        job = process_lifetime(process, job)
                        output, error = process.communicate(timeout=180)
                    finally:
                        if process.poll() is None:
                            process.kill()
                if process.returncode:
                    if image and '--image' in error:
                        raise RemoteError('이미지 첨부를 지원하는 Grok Build CLI가 필요합니다.',True)
                    if any(term in error.lower() for term in ('not signed in', 'grok login', 'not authenticated')):
                        raise RemoteError('Grok Build에 로그인한 뒤 번역을 다시 시작해 주세요.', True)
                    raise RemoteError('Grok Build 번역 요청에 실패했습니다. 계정과 사용 한도를 확인해 주세요.', True)
            except (OSError, subprocess.TimeoutExpired):
                raise RemoteError('Grok Build에서 번역 응답을 받지 못했습니다.', True) from None
            from features.ai_tasks.usage import report
            try:
                report(config,json.loads(output))
            except ValueError:
                pass
            return parse_response(output, [], image=True)

        yield directory,send


def run_targets(config, targets):
    run_json_cli(config, targets, session)


if __name__ == '__main__':
    request = json.loads(sys.stdin.readline())
    run_targets(request['config'], request['targets'])
