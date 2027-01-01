"""One-request HTTP transport and per-provider Windows credential storage."""
import base64
import ctypes
import http.client
import json
import os
import re
import tempfile
import threading
import urllib.error
import urllib.request
from pathlib import Path

from features.translation.providers.remote import RemoteError as ApiError, batch_ids, decode_translations, response_schema

BATCH_OUTPUT_TOKEN_LIMIT = 16384
_settings_lock = threading.RLock()

def protect(raw, decrypt=False):
    if os.name != 'nt':
        raise ValueError('API 키 보관에는 Windows 사용자 암호화가 필요합니다.')
    class Blob(ctypes.Structure):
        _fields_ = [('size', ctypes.c_uint32), ('data', ctypes.POINTER(ctypes.c_ubyte))]
    buffer = ctypes.create_string_buffer(raw)
    source = Blob(len(raw), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte)))
    target = Blob()
    crypt = ctypes.WinDLL('crypt32', use_last_error=True)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    operation = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    operation.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(Blob)]
    operation.restype = ctypes.c_int
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    if not operation(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(target)):
        raise ValueError('API 키를 암호화하거나 읽지 못했습니다. 이 Windows 계정에서 키를 다시 입력해 주세요.')
    try:
        return ctypes.string_at(target.data, target.size)
    finally:
        kernel.LocalFree(target.data)

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def http_json(provider, key, endpoint, payload):
    # Keep credentials confined to the selected provider; redirects are never followed.
    if endpoint not in ('/models', provider.translation_endpoint):
        raise ApiError('지원하지 않는 API 요청입니다.', True)
    req = urllib.request.Request(provider.base_url + endpoint,
        None if payload is None else json.dumps(payload, ensure_ascii=False).encode('utf-8'),
        {'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'})
    try:
        with urllib.request.build_opener(NoRedirect()).open(req, timeout=120) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        status = exc.code
        messages = {400:'API 요청 또는 모델 설정을 확인해 주세요.',401:'API 키가 올바르지 않습니다.',
                    402:'API 사용 잔액 또는 결제 설정을 확인해 주세요.',403:'API 키의 모델 사용 권한을 확인해 주세요.',
                    404:'해당 모델을 찾을 수 없습니다. 모델 목록을 새로 불러오세요.',
                    429:'API 사용 한도에 도달했습니다. 잠시 후 다시 실행해 주세요.'}
        # Inspect a bounded response only to classify it. Never return provider text or keys.
        try:
            detail=json.loads(exc.read(8192).decode('utf-8',errors='replace'))
            error=detail.get('error','')
            reason=(error.get('message','') if isinstance(error,dict) else error)
            reason=str(reason or detail.get('message','')).lower()
        except (OSError,http.client.HTTPException,ValueError,TypeError,AttributeError):reason=''
        message=messages.get(status,'API 서버 요청에 실패했습니다.')
        if status==401 or any(term in reason for term in ('incorrect api key','invalid api key','invalid_api_key','invalid authentication token')):
            message=provider.auth_error
        elif status==429 and any(term in reason for term in ('quota','billing','credit balance')):
            message=messages[402]
        elif status==400 and 'model' in reason and any(term in reason for term in ('not found','does not exist','not exist')):
            message='사용할 수 없는 모델 ID입니다. 실제 API 키로 모델 목록을 다시 불러와 선택해 주세요.'
        raise ApiError(message + f' (HTTP {status})', True) from None
    except (OSError, http.client.HTTPException, ValueError, TypeError):
        raise ApiError('API 응답을 받지 못했습니다. 연결 상태를 확인하고 다시 실행해 주세요.', True) from None

def store_settings_file(path, text):
    """Commit an encrypted key or settings file without replacing another app's temp file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, suffix='.tmp', delete=False) as temp:
        temporary = Path(temp.name)
    try:
        temporary.write_text(text, 'utf-8')
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


class ProtectedSettings:
    def __init__(self, directory):
        self.path = Path(directory) / self.filename

    def read(self):
        with _settings_lock:
            if not self.path.exists():
                return {'provider':self.provider,'model':self.default_model}
            value = json.loads(self.path.read_text('utf-8'))
            if not isinstance(value,dict) or value.get('provider',self.provider) != self.provider:
                raise ValueError('API 설정 파일의 서비스가 일치하지 않습니다.')
            return value

    def public(self):
        value = self.read()
        return dict(provider=self.provider,model=value.get('model',self.default_model),
                    base_url=self.base_url,**self.key_status(value))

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
            return self._save_default_key(value, args, key)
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
            return self._load_default_key(value)
        # PowerShell ConvertFrom-SecureString writes DPAPI bytes as hex, with UTF-16LE plaintext.
        # Read on each job so rotating a shared key requires no app restart or key copy.
        try:
            if not path.is_file():
                raise FileNotFoundError()
            data = path.read_text(encoding='ascii')
            key = protect(bytes.fromhex(data), decrypt=True).decode('utf-16-le').strip()
            if not key or len(key)>4096 or not all(33 <= ord(c) <= 126 for c in key):
                raise ValueError()
            return key
        except FileNotFoundError:
            raise ValueError(f'지정 경로에 {self.vendor} 키가 없습니다. API 설정에서 경로를 확인하거나 키를 입력해 주세요.') from None
        except (OSError, ValueError):
            raise ValueError(f'지정한 {self.vendor} 키를 읽지 못했습니다. 키를 저장한 Windows 계정과 .dpapi 파일을 확인해 주세요.') from None

    def _save_default_key(self, value, args, key):
        if args.get('clear_key'):
            value.pop('key_protected', None)
        elif key:
            value['key_protected'] = base64.b64encode(protect(key.encode())).decode('ascii')

    def configure(self, args):
        with _settings_lock:
            value = self.read()
            previous = value.copy()
            model = str(args.get('model', value.get('model', self.default_model))).strip()
            if not re.fullmatch(r'[A-Za-z0-9._:/-]{1,160}', model):
                raise ValueError('올바른 모델 ID를 입력해 주세요.')
            value.update(provider=self.provider, model=model)
            key = args.get('api_key', '')
            if not isinstance(key, str) or len(key)>4096 or not key.isascii() or any(ord(c)<32 or ord(c)==127 for c in key):
                raise ValueError('API 키 입력을 확인해 주세요.')
            self.save_key(value, args, key.strip())
            if value != previous:
                store_settings_file(self.path,json.dumps(value,ensure_ascii=False,indent=2))
            return self.public()

    def _load_default_key(self, value):
        if not value.get('key_protected'):
            raise ValueError(f'API 설정에서 {self.vendor} API 키를 입력해 주세요.')
        try:
            return protect(base64.b64decode(value['key_protected'], validate=True), decrypt=True).decode()
        except Exception:
            raise ValueError('저장된 API 키를 읽지 못했습니다. 키를 다시 입력해 주세요.') from None

    def runtime(self, model=None):
        value = self.read()
        model = value.get('model',self.default_model) if model is None else model
        if not isinstance(model, str) or not re.fullmatch(r'[A-Za-z0-9._:/-]{1,160}', model):
            raise ValueError('올바른 모델 ID를 입력해 주세요.')
        key = self.load_key(value)
        return dict(transport=self.provider, name=self.label+' · '+model, model=model, api_key=key,
                    max_tokens=4096, temperature=.1, lora='')


def batch_request(config, batch, images=None):
    from features.translation.providers.local import translation_instructions, translation_input
    ids = batch_ids(batch)
    reread = config.get('api_reread', False)
    instructions = translation_instructions(config, include_common=False, include_note=reread)
    if not config.get('direct_image'):
        instructions += ('\n\nThe input contains multiple independent cards. Translate EVERY requested card and return '
                         'each id exactly once. Keep each translation attached to its own id; never merge cards or '
                         'transfer dialogue between them. Do not infer a card’s politeness from other cards.')
    extra_fields = None
    if reread:
        from features.translation.providers.reread import DIRECT_PROMPT, SCREEN_PROMPT, VISION_PROMPT
        instructions += '\n\n' + (DIRECT_PROMPT if config.get('direct_image') else VISION_PROMPT if images else SCREEN_PROMPT)
        extra_fields = {'original':'string', 'uncertain':'boolean'} if images else {'needs_image':'boolean'}
    schema = response_schema(ids, include_note=reread, extra_fields=extra_fields)
    # The serializer allowlists id and original. Paths, geometry and existing notes stay local.
    content = ([(translation_input([card]), images[card['id']]) for card in batch]
               if images else translation_input(batch))
    # Allow room for all translations and JSON IDs; a truncated response is never applied.
    allowance=(4 if images else 2)*sum(len(t['original']) for t in batch)+(256 if reread else 128)*len(batch)+256
    output_limit=min(BATCH_OUTPUT_TOKEN_LIMIT,max(config['max_tokens'],allowance))
    return instructions, content, schema, output_limit


def translate_api_batch(config, batch, send):
    if config.get('direct_image'):
        from features.translation.providers.reread import read_one
        return read_one(config, batch, send)
    response = send(config, batch)
    if not config.get('api_reread'):
        return decode_translations(response, batch_ids(batch))
    from features.translation.providers.reread import resolve_cards
    return resolve_cards(config, batch, response, send)


def watch_parent():
    if os.name!='nt':return
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.OpenProcess.argtypes=[ctypes.c_uint32,ctypes.c_int,ctypes.c_uint32]
    kernel.OpenProcess.restype=ctypes.c_void_p
    kernel.WaitForSingleObject.argtypes=[ctypes.c_void_p,ctypes.c_uint32]
    parent=kernel.OpenProcess(0x00100000,False,os.getppid())
    if parent:
        def wait():
            kernel.WaitForSingleObject(parent,0xFFFFFFFF);os._exit(0)
        threading.Thread(target=wait,daemon=True).start()
