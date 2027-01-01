"""Translation jobs: fill empty fields immediately; compare replacements without losing edits."""
from features.translation.providers.cli_names import CLI_NAMES
import copy
import json
import os
import re
import secrets
import subprocess
import threading
from collections import Counter
from pathlib import Path
from core.worker_runtime import WorkerRuntime
from features.ai_tasks.scope import page_range
from features.ai_tasks.model_install import reading_available
from features.ai_tasks import resume, usage
from features.translation import direct_card
from features.translation.reading import latin_dialogue


class UnsupportedReadingLanguage(ValueError):
    """The book has no reading output for its active language pair."""


class TranslationJobs:
    def __init__(self, reader):
        self.reader = reader
        self.lock = threading.Lock()
        self.process = None
        self.cancelled = False
        self.state = dict(running=False, message="", total=0, completed=0, errors=[])
        self.config_path = reader.CONFIG / "translation-engine.json"

    def settings(self):
        if not self.config_path.exists():
            from features.ai_tasks.model_install import DNA, SERVER
            model = self.reader.APP / 'Models' / DNA
            server = self.reader.APP / SERVER
            installed = model.is_file() and server.is_file()
            return dict(name='DNA 3.0 9B · Q4_K_M' if installed else '로컬 모델',
                        model=str(model) if installed else '', executable=str(server) if installed else '',
                        model_folder=str(self.reader.APP / 'Models'),
                        context_size=8192, max_tokens=2048, temperature=0.2, batch_size=1, lora='', extra_args=['--jinja', '--reasoning-budget', '0'] if installed else [])
        config = json.loads(self.config_path.read_text("utf-8-sig"))
        # Older engine settings resolved relative paths from the JSON directory.
        base = self.reader.APP if config.get('path_base') == 'app' else self.config_path.parent
        def expand(value):
            return str((base / value).resolve())
        return self._map_paths(config, expand)

    @staticmethod
    def _map_paths(config, convert):
        mapped = config.copy()
        for key in ('model', 'model_folder', 'executable', 'lora'):
            if config.get(key):
                mapped[key] = convert(config[key])
        if 'model_executables' in config:
            mapped['model_executables'] = {
                os.path.normcase(convert(model)): convert(exe)
                for model, exe in config['model_executables'].items() if model and exe
            }
        return mapped

    def _portable_settings(self, config):
        root = self.reader.APP.resolve()
        def portable(value):
            path = self.configured_path(value)
            return str(path.relative_to(root)) if path.is_relative_to(root) else str(path)
        return dict(self._map_paths(config, portable), path_base='app')

    def lora_options(self):
        options = []
        root = self.reader.APP / 'Adapters' / 'ja-ko'
        for folder in sorted(root.glob('*'), reverse=True):
            info_path = folder / 'runtime.json'
            if not info_path.is_file():
                continue
            try:
                info = json.loads(info_path.read_text('utf-8'))
                adapter = folder / info.get('file', 'adapter.gguf')
                if not adapter.is_file() or not (folder / 'training_report.json').is_file():
                    continue
                with adapter.open('rb') as stream:
                    if stream.read(4) != b'GGUF':
                        continue
                options.append(dict(path=str(adapter.resolve()), name=info.get('name', folder.name),
                                    base_model=info['base_model']))
            except (OSError, ValueError, KeyError, TypeError):
                continue
        return options

    def configured_path(self, value):
        return (self.reader.APP / value).resolve()

    def model_options(self, folder):
        root = self.configured_path(folder)
        if not root.is_dir():
            raise ValueError(f'모델 폴더를 찾을 수 없습니다. {root}')
        options = []
        for path in sorted(root.rglob('*'), key=lambda item: str(item).casefold()):
            if path.suffix.lower() != '.gguf' or not path.is_file():
                continue
            # llama.cpp opens a split model from its first shard.
            shard = re.search(r'-(\d{5})-of-\d{5}$', path.stem)
            if shard and shard[1] != '00001':
                continue
            options.append(dict(path=str(path), name=str(path.relative_to(root))))
        return options

    def settings_for_ui(self, requested=None):
        config = self.settings()
        config['lora_options'] = self.lora_options()
        model = self.configured_path(config['model'])
        default_folder = model.parent if config['model'] else self.reader.APP / 'Models'
        config['config_path'] = str(self.config_path)
        folder = requested if requested is not None else config.get('model_folder', str(default_folder))
        folder = folder.strip().strip('"')
        config['model_folder'] = folder
        config['models'] = []
        if folder:
            if requested is not None or self.configured_path(folder).is_dir():
                config['models'] = self.model_options(folder)
        executables = config.pop('model_executables', {})
        for option in config['models']:
            executable = executables.get(os.path.normcase(option['path']))
            if executable:
                option['executable'] = executable
        config['active_model_path'] = str(model) if config['model'] else ''
        return config

    def configure(self, args):
        if self.status()["running"]:
            raise ValueError("번역을 중단한 뒤 엔진 설정을 변경해 주세요.")
        config = self.settings()
        executables = config.setdefault('model_executables', {})
        if config['model'] and config['executable']:
            executables[os.path.normcase(str(self.configured_path(config['model'])))] = config['executable']
        for key in ("name", "executable", "model"):
            value = args.get(key, "").strip().strip('"')
            if not value:
                raise ValueError("엔진 이름, 실행 파일, 모델 경로를 모두 입력해 주세요.")
            config[key] = value
        if 'lora' in args:
            config['lora'] = str(args.get('lora') or '').strip()
        if 'model_folder' in args:
            config['model_folder'] = args['model_folder'].strip().strip('"')
        if 'batch_size' in args:
            size = int(args['batch_size'])
            if size not in (1, 4):
                raise ValueError('로컬 번역 요청당 카드 수는 1장 또는 4장을 선택해 주세요.')
            config['batch_size'] = size
        resolved = self.resolve_config(config)
        executables[os.path.normcase(resolved['model'])] = config['executable']
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.config_path.with_suffix(".tmp")
        temp.write_text(json.dumps(self._portable_settings(config), ensure_ascii=False, indent=2), "utf-8")
        temp.replace(self.config_path)
        return config

    def resolve_config(self, config):
        config = copy.deepcopy(config)
        for key in ("executable", "model"):
            if not config.get(key):
                raise ValueError("번역 엔진 설정에서 실행 파일과 모델 파일을 지정해 주세요.")
            path = self.configured_path(config[key])
            if not path.is_file():
                raise ValueError(f"파일을 찾을 수 없습니다. {path}")
            config[key] = str(path)
        adapter = str(config.get('lora') or '').strip()
        if adapter:
            chosen = next((item for item in self.lora_options()
                           if Path(item['path']).resolve() == Path(adapter).resolve()), None)
            if chosen is None:
                raise ValueError('선택한 LoRA를 찾을 수 없습니다. 목록을 새로고침해 주세요.')
            if Path(chosen['base_model']).resolve() != Path(config['model']).resolve():
                raise ValueError('선택한 LoRA와 기본 모델이 맞지 않습니다. LoRA를 해제하거나 맞는 모델을 선택해 주세요.')
            config['lora'] = chosen['path']
            config['lora_name'] = chosen['name']
        else:
            config['lora'] = ''
        return config

    def status(self):
        with self.lock:
            return dict(copy.deepcopy(self.state), cancelled=self.cancelled)

    def cli_config(self, args):
        engine = args.get('engine', 'codex')
        if engine == 'codex':
            from features.translation.providers.codex_cli import runtime
            return runtime(self.reader.APP)
        if engine == 'grok':
            from features.translation.providers.grok_cli import runtime
            return runtime(args.get('grok_executable', ''), self.reader.APP)
        if engine in CLI_NAMES:
            from features.translation.providers.agent_cli import runtime
            return runtime(engine)
        raise ValueError('지원하지 않는 CLI 번역 엔진입니다.')

    def cli_ready(self, args):
        self.cli_config(args)
        return {'ready': True}

    def local_config(self, model):
        config = self.settings()
        if not model or model == str(self.configured_path(config['model'])):
            return config
        chosen = next((option for option in self.settings_for_ui()['models'] if option['path'] == model), None)
        if chosen is None:
            raise ValueError('선택한 로컬 모델을 찾을 수 없습니다. 모델 목록을 다시 열어 주세요.')
        config.update(model=chosen['path'], name=Path(chosen['path']).stem, lora='')
        config['executable'] = chosen.get('executable', config['executable'])
        return config

    def start(self, args):
        r = self.reader
        with self.lock:
            if self.state["running"]:
                raise ValueError("번역이 진행 중입니다.")
            if hasattr(r,'prepare_book'):r.prepare_book(args['book'])
            mode = args["mode"]
            direct = mode == 'api_region'
            if mode not in ("page", "book", "card", "cards", "range", "api_region"):
                raise ValueError("잘못된 번역 범위입니다.")
            engine=args.get('engine','local')
            if direct:
                defaults = direct_card.defaults(r)
                if (engine, args.get('api_model')) != (defaults['provider'],defaults['model']):
                    raise ValueError('AI 설정이 변경되었습니다. 사용할 모델을 확인하고 다시 실행해 주세요.')
                if engine=='grok':
                    args=dict(args,grok_executable=defaults['grok_executable'])
            if engine not in ('local','xai','openai',*CLI_NAMES):raise ValueError('지원하지 않는 번역 방식입니다.')
            with r.closing(r.db()) as conn:
                language=r.book_languages(conn,args['book']) if hasattr(r,'book_languages') else dict(source_language='ja',target_language='ko')
                if 'language_revision' in args and args['language_revision']!=language.get('language_revision'):raise ValueError('언어가 변경되었습니다. 번역 작업창을 다시 열어 주세요.')
            pair=(language['source_language'],language['target_language'])
            available=('reading','translation') if pair==('ja','ko') else ('translation',)
            requested=args.get('fields')
            if direct:
                requested = ['reading','translation'] if defaults['make_reading'] else ['translation']
            if requested is not None and (not isinstance(requested,list) or not requested or any(key not in ('reading','translation') for key in requested)):
                raise ValueError('음역 또는 번역을 선택해 주세요.')
            requested=[key for key in available if requested is None or key in requested]
            if 'reading' in requested and not reading_available(r):
                if 'translation' not in requested:
                    raise ValueError('설정 → 모델 설치에서 일본어 음역 사전을 먼저 설치해 주세요.')
                requested.remove('reading')
            if not requested:raise UnsupportedReadingLanguage('음역 생성은 ja-ko에서만 지원합니다.')
            translating='translation' in requested
            if not translating:
                config = dict(name='일본어 한글 음역', transport='local')
            elif engine in CLI_NAMES:
                config = self.cli_config(args)
            elif engine in ('xai','openai'):
                settings = r.api_translation_settings(engine)
                config = settings.runtime(args['api_model']) if args.get('api_model') else settings.runtime()
                # Only the API setup that disclosed image transfer can enable this pass.
                if args.get('api_reread') is True:
                    config['api_reread'] = True
                    config['language_revision'] = language.get('language_revision')
            else:
                config = self.local_config(args.get('local_model'))
            if direct:
                config.update(direct_image=True,api_reread=True,language_revision=language.get('language_revision'))
            config.update({key:language[key] for key in ('source_language','target_language')})
            if pair!=('ja','ko'):
                config['lora']='';config.pop('lora_name',None)
            if translating and engine=='local':config=self.resolve_config(config)
            # Common corrections are sent only to the local model.
            config.pop('common_corrections', None)
            if translating and engine == 'local':
                common_path = (r.correction_root(*pair) if hasattr(r,'book_languages') else r.correction_root()) / 'common.md'
                config['common_corrections'] = common_path.read_text('utf-8-sig') if common_path.is_file() else ''
            work_path = None
            if translating:
                work_path = r.book_correction(args['book'], *pair) if hasattr(r, 'book_languages') else r.book_correction(args['book'])
            config['corrections'] = work_path.read_text('utf-8-sig') if work_path and work_path.is_file() else ''
            page = int(args["page"])
            overwrite = bool(args.get("overwrite", False))
            selected = set(args.get("cards", []))
            if mode == "cards" and not selected:
                raise ValueError("번역할 카드를 선택해 주세요.")
            with r.closing(r.db()) as conn:
                source = conn.execute("select source,refs from books where id=?" if config.get('api_reread')
                                      else "select 1 from books where id=?", (args["book"],)).fetchone()
                if not source:
                    raise ValueError("책을 먼저 열어 주세요.")
                if config.get('api_reread'):
                    config['image_source'] = source[0]
                    refs = json.loads(source[1])
                series_row = conn.execute('select series from book_names where book=?', (args['book'],)).fetchone()
                config['reading_series'] = series_row[0] if series_row else ''
                query = "select page,body from cards where book=?"
                params = [args["book"]]
                if mode in ("page", "card"):
                    last_page = page + 1 if mode == "page" and args.get("include_next_page") is True else page
                    query += " and page between ? and ?"
                    params.extend((page, last_page))
                elif mode == 'range':
                    count, = conn.execute('select json_array_length(refs) from books where id=?', (args['book'],)).fetchone()
                    pages = page_range(args, count)
                    query += " and page between ? and ?"
                    params.extend((pages.start, pages.stop - 1))
                rows = () if direct else conn.execute(query + " order by page", params)
                unfinished=resume.restrict(conn,args,'translation')
                targets = [direct_card.target(r,conn,args,refs,requested)] if direct else []
                for idx, body in rows:
                    if unfinished is not None and idx not in unfinished:
                        continue
                    for card in sorted(json.loads(body), key=lambda c: c.get("order", 0)):
                        if mode == "card" and card["id"] != args.get("card"):
                            continue
                        if mode == "cards" and card["id"] not in selected:
                            continue
                        if not card.get("original", "").strip():
                            continue
                        rewrite = overwrite or (args.get("auto_detect", False) and bool(card.get("translation" if translating else "reading", "").strip()))
                        fields = [key for key in requested if rewrite or not card.get(key, "").strip()]
                        if not fields:
                            continue
                        before = {key: card.get(key, "") for key in fields}
                        target = dict(page=idx, id=card["id"], original=card["original"], before=before,
                                      previous_reading=card.get('reading',''),
                                      note=card.get("note",""), auto_apply=not (rewrite and bool(card.get("translation" if "translation" in fields else "reading", "").strip())))
                        if config.get('api_reread') and 'translation' in fields and 0 <= idx < len(refs) and card.get('bbox'):
                            target['region'] = dict(ref=refs[idx], bbox=card['bbox'], iw=card.get('iw'), ih=card.get('ih'))
                            target['original_ocr'] = card.get('original_ocr', '')
                        targets.append(target)
            job = secrets.token_hex(12)
            self.resume_job=resume.begin(r,args,'translation',job,targets)
            self.cancelled = False
            self.state = dict(id=job, book=args["book"], running=bool(targets), total=len(targets),
                              completed=0, errors=[], overwrite=overwrite, review_required=any(not t["auto_apply"] for t in targets), fields=requested, message=('번역 모델 준비 중' if translating else '음역 생성 준비 중') if targets else '선택한 항목을 생성할 원문이 없습니다.')
            if direct:
                self.state.update(message='박스 판독·번역 준비 중',direct_image=True,review_required=False)
            if targets:
                threading.Thread(target=self.run, args=(args["book"], job, config, targets), daemon=True).start()
            return copy.deepcopy(self.state)

    def cancel(self):
        with self.lock:
            self.cancelled = True
            if self.process and self.process.poll() is None:
                self.process.terminate()
            self.state["message"] = "중단 중"
            return copy.deepcopy(self.state)

    def run(self, book, job, config, targets):
        r = self.reader
        request = dict(config=config, targets=targets)
        snapshots = {target["id"]: target for target in targets}
        outstanding = Counter(t['page'] for t in targets)
        # One page can straddle several API batches. Commit its automatic proposals together
        # so the page snapshot for undo includes the other translations on that page.
        pending = {}
        remaining = Counter(t['page'] for t in targets) if config.get('api_reread') else Counter()

        def apply_page(page):
            ids = pending.pop(page, [])
            if ids and self.review(dict(book=book,ids=ids,action='approve'))['conflicts']:
                with self.lock:
                    self.state['errors'].append(dict(page=page,message='번역 중 카드가 수정되어 기존 내용을 보호했습니다. 해당 카드를 다시 번역해 주세요.'))

        def finished(page):
            if page in remaining:
                remaining[page] -= 1
                if remaining[page] == 0:
                    apply_page(page)

        provider = {'xai':'xai', 'openai':'openai_api', 'codex':'codex_cli', 'grok':'grok_cli'}.get(config.get('transport'), 'agent_cli' if config.get('transport') in CLI_NAMES else 'local')
        if provider != 'local':
            request['config']=dict(config,_track_usage=True)
            # The reader owns the existing text and note snapshots used for applying results.
            request['targets'] = [
                dict(id=target['id'], page=target['page'], original='' if config.get('direct_image') else target['original'],
                     before=dict.fromkeys(target['before'], ''),
                     **({'region':target['region']} if config.get('api_reread') and 'region' in target else {}))
                for target in targets
            ]
        try:
            with (r.DATA / "translation.log").open("w", encoding="utf-8") as log:
                proc = subprocess.Popen(
                    WorkerRuntime(r.APP).command(r.ROOT / 'features/translation/providers' / f'{provider}.py'),
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, text=True, encoding="utf-8",
                    env=dict(os.environ, PYTHONIOENCODING="utf-8"),
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                with self.lock:
                    self.process = proc
                    if self.cancelled:
                        proc.terminate()
                if not self.cancelled:
                    proc.stdin.write(json.dumps(request) + chr(10))
                    proc.stdin.close()
                    for line in proc.stdout:
                        event = json.loads(line)
                        if event.get('type')=='usage':
                            usage.record(r,event)
                            continue
                        with self.lock:
                            if self.cancelled:
                                break
                        if event["type"] == "result":
                            for candidate in event["cards"]:
                                target = snapshots[candidate["id"]]
                                before = dict(target['before'])
                                after = {key:candidate[key] for key in before if key in candidate}
                                before = {key:before[key] for key in after}
                                image_read = config.get('api_reread') and candidate.get('image_read') and 'region' in target
                                if config.get('direct_image'):
                                    if not image_read or not candidate.get('original','').strip() or not after.get('translation','').strip():
                                        raise ValueError('원문과 번역을 모두 확인할 수 없어 카드를 변경하지 않았습니다.')
                                    before.update(target['previous_box'], original=target['original'], original_ocr=target['original_ocr'])
                                    after.update({key:target['region'][key] for key in ('bbox','iw','ih')})
                                    after.update(original=candidate['original'],original_ocr=target['original_ocr'] or candidate['original_ocr'])
                                elif image_read:
                                    # Validate the original crop again on approval, even when only its translation changed.
                                    before.update({key:target['region'][key] for key in ('bbox','iw','ih')})
                                    if candidate.get('original') and 'translation' in after:
                                        before.update(original=target['original'], original_ocr=target['original_ocr'])
                                        after['original'] = candidate['original']
                                        if not target['original_ocr']:
                                            after['original_ocr'] = target['original']
                                # Only a successful replacement retires notes from the old translation.
                                # Keep these changes in the proposal so decline and conflict checks cover them.
                                translated = bool(after.get('translation','').strip())
                                replacing = translated and bool(target['before'].get('translation','').strip()
                                    or (config.get('direct_image') and target['original'].strip()))
                                original = after.get('original',target['original'])
                                no_reading = config.get('source_language') == 'en' or latin_dialogue(original)
                                if no_reading and translated:
                                    after.pop('reading',None)
                                    before.pop('reading',None)
                                previous_reading = target.get('previous_reading',target['before'].get('reading',''))
                                if translated and (replacing or no_reading) and previous_reading and not after.get('reading'):
                                    before['reading'] = previous_reading
                                    after['reading'] = ''
                                warnings = candidate.get('warnings',[])
                                note_lines = ['[자동 처리] '+warning for warning in warnings]
                                existing_note = target.get('note', '')
                                retained_note = '' if replacing else existing_note
                                if (config.get('transport') in CLI_NAMES or config.get('api_reread')) and candidate.get('note'):
                                    prefix = '[번역 주석] '
                                    if config.get('api_reread'):
                                        prefix = ('[재판독 추정] ' if image_read else '[원문 추정] ') if 'translation' in after else '[판독 불가] '
                                    if config.get('direct_image'):
                                        prefix = '[이미지 판독 추정] '
                                    added_note = prefix + candidate['note']
                                    if '\n' + added_note + '\n' not in '\n' + (retained_note or '') + '\n':
                                        note_lines.append(added_note)
                                if note_lines or (replacing and existing_note):
                                    before['note'] = existing_note
                                    after['note'] = '\n'.join(filter(None, [retained_note, *note_lines]))
                                if warnings:
                                    with self.lock:
                                        self.state['errors'].append(dict(page=target['page'],card=target['id'],message='; '.join(warnings)))
                                if not after:
                                    continue
                                if target.get('new_card'):
                                    with r.closing(r.db()) as conn, conn:
                                        conn.execute('begin immediate')
                                        r.OCR.check_source(conn,book,dict(source=config['image_source'],language_revision=config['language_revision']),
                                                           dict(page=target['page'],ref=target['region']['ref']))
                                        direct_card.append_card(r,conn,book,target,after)
                                    r.export_book(book)
                                    with self.lock:
                                        self.state['result_card'] = target['id']
                                    continue
                                with r.closing(r.db()) as conn, conn:
                                    row = conn.execute("select source,refs from books where id=?" if image_read
                                                       else "select 1 from books where id=?", (book,)).fetchone()
                                    if not row:
                                        raise ValueError("처리 중 책이 삭제되었습니다.")
                                    if image_read:
                                        refs = json.loads(row[1])
                                        if (row[0] != config['image_source'] or not 0 <= target['page'] < len(refs)
                                                or refs[target['page']] != target['region']['ref']
                                                or r.book_languages(conn,book).get('language_revision') != config['language_revision']):
                                            with self.lock:
                                                self.state['errors'].append(dict(page=target['page'],message='페이지 또는 언어가 바뀌어 재판독 결과를 적용하지 않았습니다.'))
                                            continue
                                    proposal_id=self.store_proposal(
                                        conn,job,book,target['page'],target['id'],target['original'],
                                        before,after,config['name'],config)
                                if target.get('auto_apply', False):
                                    pending.setdefault(target['page'],[]).append(proposal_id)
                                    if not config.get('api_reread'):
                                        apply_page(target['page'])
                                elif config.get('direct_image'):
                                    # A failed image read has no proposal to compare.
                                    with self.lock:
                                        self.state['review_required'] = True
                            done=set()
                            for candidate in event["cards"]:
                                page=snapshots[candidate['id']]['page']
                                finished(page)
                                outstanding[page]-=1
                                if not outstanding[page] and not any(e.get('page')==page for e in self.state['errors']):
                                    done.add(page)
                            resume.complete(r,getattr(self,'resume_job',None),done)
                            with self.lock:
                                self.state["completed"] += len(event["cards"])
                                self.state["message"] = '음역 생성 중' if self.state.get('fields')==['reading'] else '번역안 생성 중'
                        elif event["type"] == "error":
                            if event.get('count') == 1:
                                finished(event.get('page'))
                            with self.lock:
                                self.state["errors"].append(event)
                                self.state["completed"] += event.get("count",0)
                        else:
                            with self.lock:
                                self.state["message"] = event.get("message","번역 중")
                for page in list(pending):
                    apply_page(page)
                code = proc.wait()
                if code and not self.cancelled:
                    raise RuntimeError("번역 엔진 실행 실패. " + str(r.DATA / "translation.log"))
                with self.lock:
                    if not self.cancelled and not self.state["errors"] and self.state["completed"] < len(targets):
                        self.state["errors"].append(dict(message="일부 카드의 결과를 받기 전에 작업이 종료되었습니다."))
        except Exception as exc:
            with self.lock:
                self.state["errors"].append(dict(message=str(exc)))
        finally:
            with self.lock:
                if self.process and self.process.poll() is None:
                    self.process.terminate()
                self.process = None
                self.state["running"] = False
                self.state["message"] = "중단됨 · 생성한 번역안은 저장되었습니다." if self.cancelled else (
                    '완료 · 오류 항목을 확인해 주세요.' if self.state["errors"] else '음역 완료' if self.state.get('fields')==['reading'] else '번역 완료')

    def store_proposal(self, conn, job, book, page, card, original, before, after, engine, language):
        r=self.reader
        proposal_id=secrets.token_hex(16)
        conn.execute(
            "insert into translation_proposals values(?,?,?,?,?,?,?,?,?,?)",
            (proposal_id,job,book,page,card,original,json.dumps(before,ensure_ascii=False),
             json.dumps(after,ensure_ascii=False),"pending",engine))
        if hasattr(r,'_language_module'):
            r._language_module.proposal_init(conn)
            conn.execute('insert into translation_proposal_languages values(?,?,?)',
                         (proposal_id,language.get('source_language','ja'),language.get('target_language','ko')))
        return proposal_id

    def proposals(self, book):
        with self.reader.closing(self.reader.db()) as conn:
            rows = conn.execute(
                "select id,page,card,original,before_json,after_json,engine,job from translation_proposals where book=? and status='pending' order by page,rowid",
                (book,)).fetchall()
            if hasattr(self.reader,'_language_module'):
                language=self.reader.book_languages(conn,book)
                rows=[row for row in rows if self.reader._language_module.pair(self.reader._language_module.proposal_pair(conn,row[0]))==self.reader._language_module.pair(language)]
        return [dict(id=row[0],page=row[1],card=row[2],original=row[3],before=json.loads(row[4]),
                     after=json.loads(row[5]),engine=row[6],job=row[7]) for row in rows]

    def language_view(self,conn,book,pid,card):
        r=self.reader
        if not hasattr(r,'_language_module') or card is None:return card,None
        current=r.book_languages(conn,book);selected=r._language_module.proposal_pair(conn,pid)
        if r._language_module.pair(current)==r._language_module.pair(selected):return card,(current,selected)
        return r._language_module.project(card,current,selected),(current,selected)

    def apply_fields(self,conn,book,card,updates):
        card.update(updates)
        if 'translation' in updates and hasattr(self.reader,'_box_module'):
            self.reader._box_module.fit_translation(conn,book,card)

    def restore_view(self,card,context):
        if context is None:return dict(card)
        current,selected=context;module=self.reader._language_module
        return module.sync(card,current) if module.pair(current)==module.pair(selected) else module.project(card,selected,current)

    def remember_corrections(self, conn, previous):
        # Only restore corrected cards. Unrelated translations approved at the same time stay put.
        for (book,page), originals in previous.items():
            saved = conn.execute('select body from cards where book=? and page=?',(book,page)).fetchone()
            current = json.loads(saved[0])
            before = [originals.get(card['id'],card) for card in current]
            self.reader.remember_edit(conn,book,page,before,current)

    def review(self, args):
        r = self.reader
        action = args["action"]
        if action not in ("approve","discard"):
            raise ValueError("잘못된 검토 요청입니다.")
        applied, conflicts = 0, []
        corrected = {}
        with r.closing(r.db()) as conn, conn:
            conn.execute("begin immediate")
            for proposal_id in dict.fromkeys(args["ids"]):
                row = conn.execute(
                    "select page,card,original,before_json,after_json from translation_proposals where id=? and book=? and status='pending'",
                    (proposal_id,args["book"])).fetchone()
                if row is None:
                    continue
                if action == "discard":
                    conn.execute("delete from translation_proposals where id=?", (proposal_id,))
                    continue
                page, card_id, original, before_raw, after_raw = row
                before, after = json.loads(before_raw), json.loads(after_raw)
                saved = conn.execute("select body from cards where book=? and page=?", (args["book"], page)).fetchone()
                cards = json.loads(saved[0]) if saved else []
                stored_card = next((c for c in cards if c["id"] == card_id), None)
                card,context=self.language_view(conn,args['book'],proposal_id,stored_card)
                if card is None or card.get("original","") != original or any(card.get(k,"") != v for k,v in before.items()):
                    conflicts.append(proposal_id)
                    continue
                if 'original' in after or (before.get('translation') and ('note' in after or 'reading' in after)):
                    corrected.setdefault((args['book'],page),{}).setdefault(card_id,copy.deepcopy(stored_card))
                self.apply_fields(conn,args['book'],card,after)
                updated=self.restore_view(card,context);stored_card.clear();stored_card.update(updated)
                conn.execute("update cards set body=? where book=? and page=?",
                             (json.dumps(cards,ensure_ascii=False),args["book"],page))
                conn.execute("delete from translation_proposals where id=?", (proposal_id,))
                applied += 1
            self.remember_corrections(conn,corrected)
        if applied:
            r.export_book(args["book"])
        return dict(applied=applied,conflicts=conflicts)

    def finalize(self, book=None, job=None):
        """Keep existing translations, fill untouched blanks, and clean pending results."""
        r = self.reader
        changed = set()
        corrected = {}
        applied = skipped = 0
        with r.closing(r.db()) as conn, conn:
            conn.execute('begin immediate')
            clauses=["status=?"];params=['pending']
            if book is not None:clauses.append('book=?');params.append(book)
            if job is not None:clauses.append('job=?');params.append(job)
            where=' and '.join(clauses)
            rows = conn.execute('select id,book,page,card,original,before_json,after_json from translation_proposals where '+where+' order by rowid', params).fetchall()
            for pid, bid, page, cid, original, before_raw, after_raw in rows:
                saved = conn.execute('select body from cards where book=? and page=?', (bid,page)).fetchone()
                cards = json.loads(saved[0]) if saved else []
                stored_card = next((c for c in cards if c['id'] == cid), None)
                card,context=self.language_view(conn,bid,pid,stored_card)
                before, after = json.loads(before_raw), json.loads(after_raw)
                # Closing keeps existing results, including reading-only comparisons.
                primary='translation' if 'translation' in after else 'reading'
                updates = {}
                if 'bbox' in before:
                    # A corrected original and its translation are one edit, including during recovery.
                    if (card is not None and card.get('original','') == original
                            and not before.get(primary,'').strip() and after.get(primary,'').strip()
                            and not ('bbox' in after and any(before.get(field,'').strip() for field in ('original','reading')))
                            and all(card.get(k,'') == v for k,v in before.items())):
                        updates = after
                elif (card is not None and card.get('original','') == original
                        and not card.get(primary,'').strip()
                        and not before.get(primary,'').strip()):
                    for key in ('reading','translation'):
                        value = after.get(key)
                        if (isinstance(value,str) and value.strip()
                                and card.get(key,'') == before.get(key,'')
                                and card.get(key,'') != value):
                            updates[key] = value
                    if updates and 'note' in after and card.get('note','') == before.get('note',''):
                        updates['note'] = after['note']
                if updates:
                    if 'original' in updates:
                        corrected.setdefault((bid,page),{}).setdefault(cid,copy.deepcopy(stored_card))
                    self.apply_fields(conn,bid,card,updates)
                    updated=self.restore_view(card,context);stored_card.clear();stored_card.update(updated)
                    conn.execute('update cards set body=? where book=? and page=?', (json.dumps(cards,ensure_ascii=False),bid,page))
                    changed.add(bid)
                    applied += 1
                else:
                    skipped += 1
                conn.execute('delete from translation_proposals where id=?', (pid,))
            self.remember_corrections(conn,corrected)
            conn.execute("delete from translation_proposals where status != 'pending'"+(' and book=?' if book is not None else '')+(' and job=?' if job is not None else ''),([book] if book is not None else [])+([job] if job is not None else []))
        for bid in changed:
            r.export_book(bid)
        return dict(applied=applied,skipped=skipped)
