"""Grok API adapter. No network on import."""
# Workers are executable entry points; isolated Python must find the Source package root.
import sys
from pathlib import Path
if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
import json

from features.translation.providers.api_common import (
    BATCH_OUTPUT_TOKEN_LIMIT, NoRedirect, ProtectedSettings, batch_request, http_json, translate_api_batch, watch_parent,
)
from features.translation.providers.remote import RemoteError as ApiError, run_remote_targets, translation_batches

BASE_URL = 'https://api.x.ai/v1'
DEFAULT_MODEL = 'grok-4.3'


def request_json(key, endpoint, payload=None):
    return http_json(Settings, key, endpoint, payload)


class Settings(ProtectedSettings):
    provider = 'xai'
    vendor = 'xAI'
    label = 'Grok API'
    filename = 'api-translation.json'
    base_url = BASE_URL
    default_model = DEFAULT_MODEL
    translation_endpoint = '/chat/completions'
    auth_error = 'API 키 인증에 실패했습니다. xAI 콘솔의 Key ID가 아니라, 키를 생성할 때 표시되는 실제 API 키를 입력해 주세요.'

    def models(self):
        result = request_json(self.runtime()['api_key'], '/models')
        names = sorted({item['id'] for item in result.get('data', []) if isinstance(item,dict) and
                        isinstance(item.get('id'),str) and 'grok' in item['id'].lower() and
                        not any(word in item['id'].lower() for word in ('image','imagine','video','voice','tts'))})
        return dict(models=names)


def request_cards(config, batch, images=None):
    instructions, content, schema, output_limit = batch_request(config, batch, images)
    return send_request(config,instructions,content,schema,output_limit,bool(images))


def send_request(config,instructions,content,schema,output_limit,images):
    if images:
        parts = []
        for text, url in content:
            parts.append(dict(type='text', text=text))
            parts.append(dict(type='image_url', image_url=dict(url=url, detail='high')))
        content = parts
    data = dict(model=config['model'], stream=False, max_tokens=output_limit,
                response_format={'type':'json_schema','json_schema':{'name':'translation','strict':True,'schema':schema}},
                messages=[dict(role='system',content=instructions),
                          dict(role='user',content=content)])
    if config['model'] in ('grok-4.3','grok-4.3-latest'):
        data['reasoning_effort'] = 'none'
    result = request_json(config['api_key'], '/chat/completions', data)
    from features.ai_tasks.usage import report
    report(config,result)
    try:
        choice = result['choices'][0]
        if choice.get('finish_reason') != 'stop':raise ValueError()
        response = json.loads(choice['message']['content'])
    except (KeyError, IndexError, TypeError, ValueError, AttributeError):
        raise ApiError('묶음 번역 응답이 불완전하거나 요청하지 않은 카드 ID가 있어 기존 내용을 유지했습니다.') from None
    return response


def translate_batch(config, batch):
    return translate_api_batch(config, batch, request_cards)


def translate(config, target):
    """Single-card compatibility for callers; the worker uses translate_batch."""
    translations,errors=translate_batch(config,[target])
    if errors:raise ApiError(errors[target['id']])
    return translations[target['id']]


def run_targets(config, targets):
    run_remote_targets(config, targets, translate_batch)


def main():
    watch_parent()
    request = json.loads(sys.stdin.readline())
    run_targets(request['config'],request['targets'])

if __name__=='__main__':
    main()
