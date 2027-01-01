"""OpenAI Responses API for Codex and compatible text models."""
import json
import sys
from pathlib import Path

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from features.translation.providers.api_common import (
    ProtectedSettings, batch_request, http_json, protect, store_settings_file, translate_api_batch, watch_parent,
)
from features.translation.providers.remote import RemoteError as ApiError, run_remote_targets

BASE_URL = 'https://api.openai.com/v1'
DEFAULT_MODEL = 'gpt-5.3-codex'


def request_json(key, endpoint, payload=None):
    return http_json(Settings, key, endpoint, payload)


class Settings(ProtectedSettings):
    provider = 'openai'
    vendor = 'OpenAI'
    label = 'OpenAI API'
    filename = 'api-translation-openai.json'
    base_url = BASE_URL
    default_model = DEFAULT_MODEL
    translation_endpoint = '/responses'
    auth_error = 'OpenAI API 키 인증에 실패했습니다. OpenAI 플랫폼에서 발급한 API 키를 확인해 주세요.'

    @staticmethod
    def custom_path(raw):
        if raw == '':
            return None
        if not isinstance(raw,str) or any(ord(char)<32 for char in raw):
            raise ValueError('키 파일 경로를 확인해 주세요.')
        path = Path(raw.strip().strip('"'))
        if not path.is_absolute() or path.suffix.lower() != '.dpapi' or ':' in path.name:
            raise ValueError('파일명까지 포함한 .dpapi 키 파일의 전체 경로를 입력해 주세요.')
        return path

    def key_status(self, value):
        path = self.custom_path(value.get('key_path',''))
        return dict(key_path=str(path) if path else '', default_key_path=str(self.path),
                    key_saved=path.is_file() if path else bool(value.get('key_protected')))

    def save_key(self, value, args, key):
        current = self.custom_path(value.get('key_path',''))
        path = self.custom_path(args.get('key_path',value.get('key_path','')))
        if path and path.is_dir():
            raise ValueError('폴더 대신 .dpapi 파일을 지정해 주세요.')
        if path != current:
            if key or args.get('clear_key'):
                raise ValueError('키 파일 경로를 먼저 적용한 뒤 키를 변경해 주세요.')
            if path:
                value['key_path'] = str(path)
            else:
                value.pop('key_path',None)
            return
        if not path:
            return super().save_key(value, args, key)
        if not key and not args.get('clear_key'):
            return
        if 'key_path' not in args:
            raise ValueError('변경할 키 파일 경로를 확인해 주세요.')
        if args.get('clear_key'):
            path.unlink(missing_ok=True)
        else:
            if any(c.isspace() for c in key):
                raise ValueError('API 키 입력을 확인해 주세요.')
            encrypted = protect(key.encode('utf-16-le')).hex()
            store_settings_file(path, encrypted)

    def load_key(self, value):
        path = self.custom_path(value.get('key_path',''))
        if not path:
            return super().load_key(value)
        # PowerShell ConvertFrom-SecureString writes DPAPI bytes as hex, with UTF-16LE plaintext.
        # Read on each job so rotating the Obsidian key requires no app restart or key copy.
        try:
            if not path.is_file():
                raise FileNotFoundError()
            data = path.read_text(encoding='ascii')
            key = protect(bytes.fromhex(data), decrypt=True).decode('utf-16-le').strip()
            if not key or len(key)>4096 or not all(33 <= ord(c) <= 126 for c in key):
                raise ValueError()
            return key
        except FileNotFoundError:
            raise ValueError('지정 경로에 OpenAI 키가 없습니다. API 설정에서 경로를 확인하거나 키를 입력해 주세요.') from None
        except (OSError, ValueError):
            raise ValueError('지정한 OpenAI 키를 읽지 못했습니다. 키를 저장한 Windows 계정과 .dpapi 파일을 확인해 주세요.') from None

    def models(self):
        result = request_json(self.runtime()['api_key'], '/models')
        if not isinstance(result, dict) or not isinstance(result.get('data'), list):
            raise ApiError('OpenAI 모델 목록을 읽지 못했습니다.', True)
        names = set()
        for item in result['data']:
            name = item.get('id') if isinstance(item, dict) else None
            if not isinstance(name, str) or not name.startswith(('gpt-', 'codex-', 'o3', 'o4')):
                continue
            if name=='gpt-5.3' or name.startswith(('gpt-5.3-','gpt-5.3.')):
                continue
            if any(word in name for word in ('audio','image','realtime','transcribe','tts','search','deep-research','embedding','moderation','instruct','gpt-3.5')):
                continue
            names.add(name)
        return dict(models=sorted(names, key=lambda name: (name != DEFAULT_MODEL, 'codex' not in name, name)))


def response_cards(result):
    """Only completed assistant text can be applied. Reasoning items may precede it."""
    try:
        if result.get('status') != 'completed' or result.get('error') or result.get('incomplete_details'):
            raise ValueError()
        messages = [item for item in result['output'] if item['type'] == 'message']
        if len(messages) != 1:
            raise ValueError()
        message = messages[0]
        if message.get('role') != 'assistant' or message.get('status','completed') != 'completed':
            raise ValueError()
        parts = message['content']
        if any(part['type'] == 'refusal' for part in parts):
            raise ApiError('OpenAI가 이 묶음의 번역을 거절해 기존 내용을 유지했습니다.')
        if not parts or any(part['type'] != 'output_text' for part in parts):
            raise ValueError()
        return json.loads(''.join(part['text'] for part in parts))
    except (KeyError, TypeError, AttributeError, ValueError):
        raise ApiError('OpenAI 번역 응답이 불완전해 기존 내용을 유지했습니다.') from None


def request_cards(config, batch, images=None):
    instructions, content, schema, output_limit = batch_request(config, batch, images)
    return send_request(config,instructions,content,schema,output_limit,bool(images))


def send_request(config,instructions,content,schema,output_limit,images):
    if images:
        parts = []
        for text, url in content:
            parts.append(dict(type='input_text', text=text))
            parts.append(dict(type='input_image', image_url=url, detail='high'))
        content = [dict(role='user', content=parts)]
    data = dict(model=config['model'], instructions=instructions, input=content,
                store=False, stream=False, max_output_tokens=output_limit,
                text={'format':dict(type='json_schema', name='translation', strict=True, schema=schema)})
    if 'codex' in config['model']:
        data['reasoning'] = {'effort':'low'}
    result = request_json(config['api_key'], Settings.translation_endpoint, data)
    from features.ai_tasks.usage import report
    report(config,result)
    return response_cards(result)


def translate_batch(config, batch):
    return translate_api_batch(config, batch, request_cards)


def run_targets(config, targets):
    run_remote_targets(config, targets, translate_batch)


if __name__ == '__main__':
    watch_parent()
    request = json.loads(sys.stdin.readline())
    run_targets(request['config'], request['targets'])
