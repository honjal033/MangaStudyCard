"""One isolated, non-interactive invocation per batch or page."""
import base64
import json
import os
import re
import shutil
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from features.translation.providers.cli_names import CLI_NAMES
from features.translation.providers.local import process_lifetime
from features.translation.providers.remote import RemoteError, run_json_cli


def runtime(engine):
    command = {'antigravity':'agy', 'gemini':'gemini', 'claude':'claude'}[engine]
    folders = [Path.home()/'.local'/'bin']
    if os.environ.get('LOCALAPPDATA'):
        local = Path(os.environ['LOCALAPPDATA'])
        folders.extend([local/'agy'/'bin', local/'Microsoft'/'WinGet'/'Links'])
    if os.environ.get('APPDATA'):
        folders.append(Path(os.environ['APPDATA'])/'npm')
    path = shutil.which(command) or shutil.which(command, path=os.pathsep.join(map(str,folders)))
    if not path:
        raise ValueError(f'{CLI_NAMES[engine]} 실행 파일({command})을 찾지 못했습니다. 설치와 PATH를 확인해 주세요.')
    return dict(transport=engine, name=CLI_NAMES[engine], executable=path)


def invocation(engine, prompt, image):
    # Keep all user text off the command line, including when npm uses a .cmd shim.
    if engine == 'claude':
        content = [dict(type='text',text=prompt)]
        if image:
            data = base64.b64encode(image.read_bytes()).decode('ascii')
            content.insert(0,dict(type='image',source=dict(type='base64',media_type='image/png',data=data)))
        message = dict(type='user', message=dict(role='user',content=content))
        return ['-p','--input-format','stream-json','--output-format','json','--tools','',
                '--no-session-persistence','--max-turns','1'], json.dumps(message)+'\n'
    if image:
        prompt = (f'현재 폴더의 {image.name} 이미지만 열어 판독한다. 열지 못하면 {{"error":"image"}}를 반환한다. '
                  '다른 파일이나 명령은 사용하지 않는다.\n'+prompt)
    if engine == 'gemini':
        return ['-p', '@'+image.name if image else 'Return JSON only.', '--output-format','json',
                '--approval-mode','plan'], prompt
    message = dict(event='user',message=dict(content=prompt))
    return ['--input-format','stream-json','--output-format','stream-json','--mode','plan',
            '--disable-slash-commands','--no-server'], json.dumps(message)+'\n'


def decode(config, output):
    engine = config['transport']
    try:
        if engine == 'antigravity':
            events = (json.loads(line) for line in output.splitlines() if line.strip())
            envelope = next(event['result'] for event in events if event.get('event')=='result')
        else:
            envelope = json.loads(output)
        from features.ai_tasks.usage import report
        report(config,envelope)
        if envelope.get('status','SUCCESS') != 'SUCCESS' or envelope.get('error') or envelope.get('is_error'):
            raise ValueError()
        text = envelope['result' if engine=='claude' else 'response'].strip()
        fenced = re.fullmatch(r'```(?:json)?\s*(.*?)\s*```',text,re.S|re.I)
        result = json.loads(fenced[1] if fenced else text)
        if not isinstance(result.get('cards'),list):
            raise ValueError()
        return result
    except (ValueError,KeyError,TypeError,AttributeError,StopIteration):
        raise RemoteError(config['name']+' 응답을 읽지 못했습니다. 모델의 이미지 지원과 출력 형식을 확인해 주세요.',True) from None


@contextmanager
def session(config):
    with TemporaryDirectory(prefix='manga-cli-') as folder:
        job = None
        def send(prompt,schema,image):
            nonlocal job
            if schema:
                prompt += '\nJSON Schema: '+json.dumps(schema)
            flags, data = invocation(config['transport'],prompt,image)
            try:
                with subprocess.Popen([config['executable'],*flags],cwd=folder,stdin=subprocess.PIPE,
                                      stdout=subprocess.PIPE,stderr=subprocess.PIPE,encoding='utf-8',
                                      errors='replace',creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as proc:
                    try:
                        job = process_lifetime(proc,job)
                        output,_ = proc.communicate(data,timeout=180)
                    finally:
                        if proc.poll() is None:
                            proc.kill()
                if proc.returncode:
                    raise RemoteError(config['name']+' 요청 실패. 로그인, CLI 버전과 사용 한도를 확인해 주세요.',True)
            except (OSError,subprocess.TimeoutExpired):
                raise RemoteError(config['name']+' 응답을 받지 못했습니다.',True) from None
            return decode(config,output)
        yield Path(folder),send


def run_targets(config, targets):
    run_json_cli(config, targets, session)


if __name__ == '__main__':
    request = json.loads(sys.stdin.readline())
    run_targets(request['config'],request['targets'])
