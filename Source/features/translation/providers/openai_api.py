"""OpenAI Responses API for Codex and compatible text models."""
import json
import sys
from pathlib import Path

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from features.translation.providers.api_common import (
    ProtectedSettings, batch_request, http_json, protect, translate_api_batch, watch_parent,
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
