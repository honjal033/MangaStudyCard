"""Direct, non-interactive Codex translation using the user's CLI sign-in."""
import json
import os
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
    RemoteError, batch_ids, cli_translation_prompt, decode_translations, response_schema, run_cli_targets,
)


def find_executable(application=None):
    if application:
        candidate = Path(application) / ('codex.exe' if os.name == 'nt' else 'codex')
        if candidate.is_file():
            return str(candidate.resolve())
    executable = shutil.which('codex')
    if executable:
        return executable
    if os.name == 'nt':
        # Windows Store installations expose a bundled CLI without adding it to PATH.
        script = '(Get-AppxPackage -Name OpenAI.Codex | Select-Object -First 1).InstallLocation'
        result = subprocess.run(
            ['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', script],
            capture_output=True, text=True, timeout=10, creationflags=subprocess.CREATE_NO_WINDOW)
        location = result.stdout.strip()
        if result.returncode == 0 and location:
            candidate = Path(location) / 'app' / 'resources' / 'codex.exe'
            if candidate.is_file():
                return str(candidate)
    raise ValueError('Codex CLI 실행 파일을 찾을 수 없습니다. OpenAI Codex를 설치해 주세요.')


def runtime(application=None):
    try:
        executable = find_executable(application)
        result = subprocess.run(
            [executable, 'login', 'status'], stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except (OSError, subprocess.TimeoutExpired):
        raise ValueError('Codex CLI 실행 상태를 확인할 수 없습니다.') from None
    if result.returncode:
        raise ValueError('OpenAI Codex에 로그인한 뒤 다시 실행해 주세요.')
    return dict(transport='codex', name='Codex CLI', executable=executable)


@contextmanager
def session(config):
    with TemporaryDirectory(prefix='manga-codex-') as folder:
        directory = Path(folder)
        schema_path = directory / 'translation-schema.json'
        response_path = directory / 'translation-result.json'
        job = None

        def send(prompt,schema,image):
            nonlocal job
            schema_path.write_text(json.dumps(schema), 'utf-8')
            response_path.unlink(missing_ok=True)
            command = [config['executable'], '-a', 'never', '--disable', 'shell_tool',
                       '--disable', 'hooks', '-c', 'web_search="disabled"', 'exec', '--ignore-user-config',
                       '--ephemeral', '--json', '--skip-git-repo-check', '--sandbox', 'read-only',
                       *(['--image',str(image)] if image else []),
                       '--output-schema', str(schema_path), '--output-last-message', str(response_path), '-']
            try:
                with subprocess.Popen(command, cwd=directory, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=subprocess.DEVNULL, text=True, encoding='utf-8',
                                      creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)) as process:
                    try:
                        job = process_lifetime(process, job)
                        result=process.communicate(prompt, timeout=180)
                        from features.ai_tasks.usage import report
                        for line in ((result or ('',))[0] or '').splitlines():
                            try:
                                info=json.loads(line)
                                if isinstance(info,dict) and info.get('type')=='turn.completed':
                                    report(config,info)
                            except ValueError:
                                pass
                    finally:
                        if process.poll() is None:
                            process.kill()
                if process.returncode:
                    raise RemoteError('Codex CLI 번역 요청에 실패했습니다. 로그인 또는 사용 한도를 확인해 주세요.', True)
            except (OSError, subprocess.TimeoutExpired):
                raise RemoteError('Codex CLI에서 번역 응답을 받지 못했습니다.', True) from None

            try:
                response = json.loads(response_path.read_text('utf-8-sig'))
            except (OSError, ValueError):
                raise RemoteError('Codex CLI 번역 응답을 읽을 수 없어 기존 내용을 유지했습니다.') from None
            return response

        yield directory,send


def run_targets(config, targets):
    with session(config) as (directory,send):
        def translate_batch(config,batch,image=None):
            ids = batch_ids(batch)
            extra={'original':'string','uncertain':'boolean'} if image else None
            schema=response_schema(ids,include_note=True,extra_fields=extra)
            response=send(cli_translation_prompt(config,batch),schema,image)
            return response if image else decode_translations(response,ids,include_note=True)

        run_cli_targets(config, targets, translate_batch, directory)


if __name__ == '__main__':
    request = json.loads(sys.stdin.readline())
    run_targets(request['config'], request['targets'])
