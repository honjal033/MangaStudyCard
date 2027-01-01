"""Shared task defaults. No credentials, book targets or page ranges."""
from features.translation.providers.cli_names import CLI_NAMES
import re

def checked(value):
    choices = dict(engine=('local','xai','cli'), provider=('openai','xai'),
                   cli=tuple(CLI_NAMES), existing=('keep','replace'), ocr_model=('ja','en','auto','ai'))
    flags = ('ocr','translate','reading','make_translation','overwrite','reread')
    strings = ('local_model','api_model','grok_path')
    if isinstance(value,dict):
        strings+=tuple(key for key in ('page_model','vision_xai_model','vision_grok_path') if key in value)
        if 'vision_engine' in value:
            choices['vision_engine']=('','xai','openai',*CLI_NAMES)
    if (not isinstance(value,dict) or set(value) != set(choices).union(flags,strings)
            or any(value[k] not in allowed for k,allowed in choices.items())
            or any(type(value[k]) is not bool for k in flags)
            or any(not isinstance(value[k],str) or len(value[k])>4096 or '\0' in value[k] for k in strings)):
        raise ValueError('원문 추출·번역 설정을 확인해 주세요.')
    for key in ('api_model','page_model','vision_xai_model'):
        if key in value and (key=='page_model' or value[key]) and not re.fullmatch(r'[A-Za-z0-9._:/-]{1,160}',value[key]):
            raise ValueError('API 모델 ID를 확인해 주세요.')
    return value
