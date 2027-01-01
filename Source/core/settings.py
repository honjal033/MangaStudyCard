"""core / settings: explicit application services; no process-wide reader globals."""
import re

def validate_shortcut_bindings(app, value):
    if not isinstance(value, dict) or len(value) > 100:
        raise ValueError('단축키 설정 형식을 확인해 주세요.')
    result = {}
    for action, keys in value.items():
        if not isinstance(action, str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,63}', action):
            raise ValueError('단축키 기능 이름이 올바르지 않습니다.')
        if not isinstance(keys, list) or len(keys) > 16:
            raise ValueError('한 기능에 지정할 수 있는 단축키는 16개까지입니다.')
        if any(not isinstance(key, str) or not 1 <= len(key) <= 80 or any(ord(c) < 32 for c in key) for key in keys):
            raise ValueError('단축키 내용을 확인해 주세요.')
        result[action] = list(dict.fromkeys(keys))
    return result
