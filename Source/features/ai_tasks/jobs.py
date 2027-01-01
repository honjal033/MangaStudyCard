"""Sequential book jobs shared by all reader windows."""
from features.translation.providers.cli_names import CLI_NAMES
import copy
import threading
import time
import secrets
from features.translation.jobs import UnsupportedReadingLanguage
from features.ocr.jobs import validate_ocr_model


class BatchJobs:
    def __init__(self, ocr, translator):
        self.engines = {'ocr': ocr, 'translation': translator}
        self.lock = threading.RLock()
        self.stopped = threading.Event()
        self.state = dict(running=False, total=0, completed=0, message='', errors=[])

    def status(self):
        with self.lock:
            state = dict(copy.deepcopy(self.state), cancelled=self.stopped.is_set())
            if 'book_ids' in state:
                # Stages run across all volumes. Only the last stage releases edit locks.
                finished = max(0, state['completed'] - (state['total'] - state['books']))
                state['book_ids'] = state['book_ids'][finished:] if state['running'] else []
            return state

    def start(self, mode, books, ocr_existing="keep", fields=None, translation_options=None, scope=None, ocr_model="auto"):
        with self.lock:
            requested = [mode] if isinstance(mode,str) else mode
            if not isinstance(requested,list) or not requested or any(m not in self.engines for m in requested) or not books:
                raise ValueError('책과 작업을 선택해 주세요.')
            scope = dict(scope or {'mode':'book'})
            if scope['mode'] not in ('book','range','cardless'):
                raise ValueError('작업할 페이지 범위를 확인해 주세요.')
            if scope['mode']=='cardless' and 'ocr' not in requested:
                raise ValueError('카드가 없는 페이지의 원문 추출을 선택해 주세요.')
            if 'translation' in requested and fields is not None and (not isinstance(fields,list) or not fields or any(key not in ('reading','translation') for key in fields)):
                raise ValueError('음역 또는 번역을 선택해 주세요.')
            fields=copy.deepcopy(fields)
            options = dict(translation_options or {})
            if 'translation' in requested and options.get('engine', 'local') not in ('local','xai','openai',*CLI_NAMES):
                raise ValueError('지원하지 않는 번역 방식입니다.')
            if 'overwrite' in options and not isinstance(options['overwrite'], bool):
                raise ValueError('기존 내용 작성 옵션을 확인해 주세요.')
            if self.state['running'] or any(e.status()['running'] for e in self.engines.values()):
                raise ValueError('진행 중인 작업을 완료하거나 중단해 주세요.')
            if ocr_existing not in ('replace','keep'):raise ValueError('기존 카드 처리 방식을 선택해 주세요.')
            if 'ocr' in requested:
                validate_ocr_model(ocr_model)
                if ocr_model == 'en' and 'translation' in requested:
                    if fields is not None and 'translation' not in fields:
                        raise ValueError('영어 OCR을 사용할 때는 번역 생성을 선택해 주세요.')
                    fields = ['translation']
            combined = ocr_model=='ai' and {'ocr','translation'}.issubset(requested) and (fields is None or 'translation' in fields)
            if combined:
                options.update(vision_translate=True,vision_reading=fields is not None and 'reading' in fields)
            modes = [m for m in ('ocr','translation') if m in requested and not (combined and m=='translation')]
            self.stopped.clear()
            self.state = dict(id=secrets.token_hex(12), running=True, mode=modes[0], modes=modes, books=len(books), book_ids=[bid for bid, _ in books], total=len(books)*len(modes), completed=0, message='준비 중', errors=[], review_jobs=[], fields=fields)
            threading.Thread(target=self.run, args=(modes, books, ocr_existing, fields, options, scope, ocr_model), daemon=True).start()
            return self.status()

    def cancel(self):
        with self.lock:
            self.stopped.set()
            if self.state['running']:
                self.engines[self.state['mode']].cancel()
            return self.status()

    def run(self, modes, books, ocr_existing="keep", fields=None, translation_options=None, scope=None, ocr_model="auto"):
        options = translation_options or {}
        scope = scope or {'mode':'book'}
        cardless = scope['mode']=='cardless'
        extracted = {}
        language_revisions = {}
        failed_extractions = set()
        skipped_readings = 0
        try:
            for mode, book, title in [(m,b,t) for m in modes for b,t in books]:
                engine = self.engines[mode]
                phase = ('판독·번역' if options.get('vision_translate') else '추출') if mode == 'ocr' else '음역' if fields==['reading'] else '번역'
                with self.lock:
                    if self.stopped.is_set():
                        break
                    if mode == 'translation' and (book in failed_extractions or (cardless and not extracted.get(book))):
                        self.state['completed'] += 1
                        continue
                    self.state['mode'] = mode
                    self.state['message'] = phase + ' · ' + title + ' · 준비 중'
                    try:
                        request = dict(book=book, page=0, overwrite=False, **scope)
                        if mode == 'ocr':
                            request.update(existing=ocr_existing, ocr_model=ocr_model)
                            if ocr_model=='ai':
                                request.update({k:options[k] for k in ('engine','api_model','grok_executable','vision_translate','vision_reading','overwrite') if k in options})
                        else:
                            if cardless:
                                request.update(mode='cards', cards=extracted[book])
                            request.update(options)
                            if book in language_revisions:
                                request['language_revision'] = language_revisions[book]
                            # Older clients use per-card detection when they omit the overwrite option.
                            request['auto_detect'] = options.get('overwrite', True)
                            if fields is not None:
                                request['fields'] = fields
                        state = engine.start(request)
                    except UnsupportedReadingLanguage:
                        skipped_readings += 1
                        self.state['completed'] += 1
                        continue
                    except Exception as exc:
                        if mode == 'ocr':
                            failed_extractions.add(book)
                        self.state['errors'].append(title + ' · ' + str(exc))
                        self.state['completed'] += 1
                        continue
                while state['running']:
                    with self.lock:
                        self.state['message'] = phase + ' · ' + title + ' · ' + state.get('message','') + f" ({state.get('completed',0)}/{state.get('total',0)})"
                    time.sleep(.2)
                    state = engine.status()
                with self.lock:
                    if mode == 'ocr' and (state.get('errors') or state.get('cancelled')):
                        failed_extractions.add(book)
                    elif mode == 'ocr':
                        if 'language_revision' in state:
                            language_revisions[book] = state['language_revision']
                        if cardless:
                            extracted[book] = state.get('result_cards', [])
                    if state.get('review_required'):
                        self.state.setdefault('review_jobs',[]).append(dict(book=book,job=state['id']))
                    self.state['errors'].extend(title + ' · ' + e.get('message',str(e)) for e in state.get('errors',[]))
                    if not self.stopped.is_set():
                        self.state['completed'] += 1
        finally:
            with self.lock:
                self.state['running'] = False
                self.state['message'] = '중단됨 · 완료한 결과는 저장되었습니다.' if self.stopped.is_set() else '완료 · 오류 항목을 확인해 주세요.' if self.state['errors'] else ('완료 · 기존 음역과 새 음역을 비교해 주세요.' if fields==['reading'] else '완료 · 기존 번역과 새 번역을 비교해 주세요.') if self.state.get('review_jobs') else ('완료 · 음역 결과를 자동 적용했습니다.' if fields==['reading'] else '완료 · 번역 결과를 자동 적용했습니다.') if 'translation' in modes else '판독·번역 완료' if options.get('vision_translate') else '추출 완료'
                if skipped_readings:
                    self.state['message'] += f' · 음역 미지원 {skipped_readings}권 제외'
