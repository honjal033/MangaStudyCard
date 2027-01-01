"""Background OCR orchestration. Imported without loading ML dependencies."""
import json
import math
import os
import secrets
import subprocess
import threading
import unicodedata
from pathlib import Path
from core.worker_runtime import WorkerRuntime
from features.ai_tasks.scope import page_range
from features.ai_tasks.model_install import check_ocr, reading_available
from features.ai_tasks import resume, usage


def normalize_ocr_text(text):
    """User-requested dialogue punctuation correction; raw OCR is kept separately."""
    return text.replace(':', '...').replace('：', '...')


def validate_ocr_model(model):
    if model not in ("auto", "ja", "en", "ai"):
        raise ValueError("목록에서 OCR 모델을 선택해 주세요.")
    return model


class OcrJobs:
    def __init__(self, reader):
        self.reader = reader
        self.lock = threading.Lock()
        self.state = dict(running=False, message="", errors=[])
        self.process = None
        self.cancelled = False

    def status(self):
        with self.lock:
            return dict(self.state)

    def start(self, args):
        r = self.reader
        with self.lock:
            if self.state["running"]:
                raise ValueError("원문 추출이 이미 진행 중입니다.")
            if hasattr(r,'prepare_book'):r.prepare_book(args['book'])
            mode = args["mode"]
            if mode not in ("page", "book", "region", "cards", "empty", "cardless", "range"):
                raise ValueError("잘못된 추출 범위입니다.")
            existing = args.get('existing', 'keep')
            model = validate_ocr_model(args.get("ocr_model", "auto"))
            if existing not in ('replace', 'keep'):
                raise ValueError('기존 카드 처리 방식을 선택해 주세요.')
            bbox = args.get("bbox")
            if mode == "region":
                if not isinstance(bbox, list) or len(bbox) != 4 or not all(isinstance(x, (int, float)) for x in bbox):
                    raise ValueError("원문 영역을 지정해 주세요.")
                bbox = [int(x) for x in bbox]
                if min(bbox) < 0 or bbox[2] < 3 or bbox[3] < 3:
                    raise ValueError("영역을 조금 더 크게 지정해 주세요.")
            with r.closing(r.db()) as conn, conn:
                conn.execute('begin immediate')
                row = conn.execute("select source,refs from books where id=?", (args["book"],)).fetchone()
                if row is None:
                    raise ValueError("책을 먼저 열어 주세요.")
                language = r.book_languages(conn, args["book"])
                vision_translation = None
                if model=='ai' and args.get('vision_translate') is True:
                    pair = language['source_language'], language['target_language']
                    vision_translation = dict(
                        target=pair[1], reading=args.get('vision_reading') is True and reading_available(r),
                        overwrite=args.get('overwrite') is True,
                        series=r.book_name(conn,args['book'],row[0]).get('series',''),
                    )
                if 'language_revision' in args and args['language_revision'] != language.get('language_revision'):
                    raise ValueError('언어가 변경되었습니다. 원문 추출 작업창을 다시 열어 주세요.')
                if model == "auto":
                    model = "en" if language["source_language"] == "en" else "ja"
                check_ocr(r.APP, model)
                refs = json.loads(row[1])
                page = int(args["page"])
                if not 0 <= page < len(refs):
                    raise ValueError("페이지 범위가 잘못되었습니다.")
                # Take the empty-field and replacement snapshots in the language OCR will write.
                switch = model == 'en' and (language['source_language'], language.get('target_language','ko')) != ('en','ko')
                if switch:
                    language = r._language_module.change_book(r, conn, args['book'],
                        dict(action='select', source_language='en', target_language='ko'))
                if mode in ("cards", "empty"):
                    ids = args.get("cards") if mode == "cards" else []
                    if mode == "cards" and (not isinstance(ids, list) or not ids or not all(isinstance(cid, str) and cid for cid in ids)):
                        raise ValueError("추출할 카드 영역을 먼저 선택해 주세요.")
                    ids = set(ids)
                    work = []
                    found = set()
                    for index, body in conn.execute("select page,body from cards where book=? order by page", (args["book"],)):
                        for card in json.loads(body):
                            if mode == 'empty':
                                if card.get('original', '').strip() or not card.get('bbox'):
                                    continue
                            elif card.get("id") not in ids:
                                continue
                            if not 0 <= index < len(refs):
                                raise ValueError("선택 카드의 페이지를 찾을 수 없습니다.")
                            bbox = card.get("bbox")
                            dims = [card.get("iw"), card.get("ih")]
                            numeric = lambda x: type(x) in (int, float) and math.isfinite(x)
                            if (not isinstance(bbox, list) or len(bbox) != 4
                                    or not all(numeric(x) for x in bbox+dims)
                                    or min(dims) <= 0 or min(bbox) < 0 or min(bbox[2:]) < 3
                                    or bbox[0]+bbox[2] > dims[0]+1 or bbox[1]+bbox[3] > dims[1]+1):
                                raise ValueError(f"{index+1}페이지 선택 카드의 원문 영역을 먼저 지정해 주세요.")
                            found.add(card['id'])
                            work.append(dict(page=index, ref=refs[index], card=card['id'], bbox=bbox,
                                             iw=dims[0], ih=dims[1], original=card.get('original', ''), before=card))
                    if mode == "cards" and found != ids:
                        raise ValueError("선택한 카드가 삭제되었거나 다른 작품에 있습니다. 다시 선택해 주세요.")
                    indexes = work
                elif mode == 'cardless':
                    indexes = range(len(refs))
                    occupied = {p for p, in conn.execute(
                        'select page from cards where book=? and json_array_length(body)>0', (args['book'],))}
                    work = [dict(page=i, ref=refs[i], before=[]) for i in indexes if i not in occupied]
                    existing = 'keep'
                else:
                    indexes = range(len(refs)) if mode == "book" else [page]
                    if mode == 'range':
                        indexes = page_range(args, len(refs))
                    if mode == "page" and args.get("include_next_page") is True and page + 1 < len(refs):
                        indexes.append(page + 1)
                    work = []
                    for index in indexes:
                        saved = conn.execute("select body from cards where book=? and page=?", (args["book"], index)).fetchone()
                        work.append(dict(page=index, ref=refs[index], before=json.loads(saved[0]) if saved else []))
                remaining=resume.restrict(conn,args,'ocr')
                if remaining is not None:
                    work=[item for item in work if item['page'] in remaining]
            if switch:
                r.export_book(args['book'])
            if work and model=='ai':
                from .ai import configuration
                config=configuration(r,args)
                if vision_translation:
                    # The correction lookup uses its own database connection.
                    correction=r.book_correction(args['book'],*pair)
                    vision_translation['corrections']=correction.read_text('utf-8-sig') if correction and correction.is_file() else ''
            self.cancelled = False
            job_id = secrets.token_hex(12)
            self.resume_job=resume.begin(r,args,'ocr',job_id,work)
            self.state = dict(running=bool(work), id=job_id, book=args["book"], completed=0,
                              total=len(work), skipped=len(indexes)-len(work), errors=[], result_cards=[], cancelled=False,
                              message="OCR 준비 중" if work else ("카드가 없는 페이지가 없습니다." if mode=='cardless' else "원문이 비어 있는 카드 영역이 없습니다."))
            self.state.update({key:language[key] for key in ('source_language','target_language','language_revision') if key in language})
            if work:
                request = dict(source=row[0], pages=work, mode="cards" if mode == "empty" else mode,
                               bbox=bbox, existing=existing, ocr_model=model)
                if model=='ai':
                    request['vision']=config
                    if vision_translation:
                        request['vision_translation']=vision_translation
                        request['job_id']=job_id
                        self.state['message']='AI 판독·번역 준비 중'
                    request['detect_source']=mode in ('page','book','range','cardless') and any(not item['before'] for item in work)
                if 'language_revision' in language:
                    request['language_revision'] = language['language_revision']
                threading.Thread(target=self.run, args=(args["book"], request), daemon=True).start()
            return dict(self.state)

    def cancel(self):
        with self.lock:
            self.cancelled = True
            if self.process is not None and self.process.poll() is None:
                self.process.terminate()
            self.state["cancelled"] = True
            self.state["message"] = "중단 중"
            return dict(self.state)

    def run(self, book, request):
        r = self.reader
        runtime = r.APP / "OCR"
        env = dict(os.environ, HF_HOME=str(runtime / "Models"), HF_HUB_OFFLINE="1",
                   TRANSFORMERS_OFFLINE="1", PYTHONIOENCODING="utf-8")
        log_path = r.DATA / "ocr.log"
        try:
            with log_path.open("w", encoding="utf-8") as log:
                proc = subprocess.Popen(WorkerRuntime(r.APP).command(r.ROOT / 'features/ocr/worker.py'),
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log,
                                        text=True, encoding="utf-8", env=env,
                                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                with self.lock:
                    self.process = proc
                    if self.cancelled:
                        proc.terminate()
                if not self.cancelled:
                    proc.stdin.write(json.dumps(request) + "\n")
                    proc.stdin.close()
                    for line in proc.stdout:
                        event = json.loads(line)
                        if event.get('type')=='usage':
                            usage.record(r,event)
                            continue
                        with self.lock:
                            if self.cancelled:
                                break
                        if event["type"] == "language" and request.get('detect_source'):
                            self.select_source(book,request,event)
                        elif event["type"] == "page":
                            try:
                                result_cards=self.commit(book, request, event)
                                resume.complete(r,getattr(self,'resume_job',None),{event['page']})
                                with self.lock:self.state['result_cards']=list(dict.fromkeys(self.state.get('result_cards',[])+(result_cards or [])))
                            except Exception as exc:
                                with self.lock:
                                    self.state["errors"].append(dict(page=event["page"], card=event.get("card"), message=str(exc)))
                            with self.lock:
                                self.state["completed"] += 1
                                self.state["message"] = f'{event["page"]+1}페이지 처리 완료'
                        elif event["type"] == "error":
                            with self.lock:
                                self.state["errors"].append(event)
                                self.state["completed"] += 1
                        else:
                            with self.lock:
                                self.state["message"] = event.get("message", "처리 중")
                code = proc.wait()
                if code and not self.cancelled:
                    raise RuntimeError("OCR 실행 실패. " + str(log_path) + " 로그를 확인해 주세요.")
        except Exception as exc:
            with self.lock:
                self.state["errors"].append(dict(message=str(exc)))
        finally:
            with self.lock:
                if self.process and self.process.poll() is None:
                    self.process.terminate()
                self.process = None
                self.state["running"] = False
                self.state["message"] = "중단됨 · 완료 페이지는 저장되었습니다." if self.cancelled else (
                    "오류가 발생했습니다. 실패 페이지는 다시 추출할 수 있습니다." if self.state["errors"] else "AI 판독·번역 완료" if request.get('vision_translation') else "원문 추출 완료")

    def select_source(self, book, request, event):
        """Choose the book language before writing the first newly detected box."""
        r=self.reader
        source=r._language_module.registered_code(event['source_language'])
        with r.closing(r.db()) as conn, conn:
            conn.execute('begin immediate')
            meta=r.book_languages(conn,book)
            if meta['source_language']==source:
                return
            tasks={task['page']:task for task in request['pages']}
            for index in event['pages']:
                self.check_source(conn,book,request,tasks[index])
            def snapshot():
                return {p:json.loads(body) for p,body in conn.execute('select page,body from cards where book=?',(book,)) if p in tasks}
            previous=snapshot()
            if not any(not tasks[p]['before'] and not previous.get(p) for p in event['pages']):
                return
            if any(task['before']!=previous.get(p,[]) for p,task in tasks.items()):
                raise ValueError('판독 중 카드가 변경되어 원문 언어를 바꾸지 않았습니다.')
            selected=r._language_module.change_book(r,conn,book,dict(action='select',source_language=source,
                target_language=meta['target_language'],language_revision=request['language_revision']))
            # The language switch projects existing cards into the new language.
            for page,cards in snapshot().items():
                tasks[page]['before']=cards
        request['language_revision']=selected['language_revision']
        with self.lock:
            self.state.update(source_language=source,language_revision=request['language_revision'])
        r.export_book(book)

    @staticmethod
    def overlap(card, bbox, width, height):
        """Return covered fractions in one image coordinate system."""
        if not card.get('bbox') or not card.get('iw') or not card.get('ih'):
            return 0, 0
        x,y,w,h=card['bbox'];x*=width/card['iw'];w*=width/card['iw'];y*=height/card['ih'];h*=height/card['ih']
        bx,by,bw,bh=bbox
        area=max(0,min(x+w,bx+bw)-max(x,bx))*max(0,min(y+h,by+bh)-max(y,by))
        return area/max(1,w*h), area/max(1,bw*bh)

    @staticmethod
    def new_card(raw, bbox, width, height, order):
        original=normalize_ocr_text(raw).strip()
        if not original or all(ch.isspace() or unicodedata.category(ch)[0] in 'PS' for ch in original):
            return None
        return dict(id=secrets.token_hex(16), original=original, original_ocr=raw,
                    reading='',translation='',note='',bbox=bbox,iw=width,ih=height,side='right',rank=order,order=order)

    def save_cards(self, conn, book, page, previous, cards):
        if previous == cards:
            return False
        r=self.reader
        if hasattr(r,'_language_module'):
            metadata=r.book_languages(conn,book)
            cards=[r._language_module.sync(c,metadata) for c in cards]
        display=getattr(r,'_box_module',None)
        if hasattr(r,'remember_edit'):
            snapshot=dict(cards=previous,display=display.embedded(conn,book)) if display else previous
            r.remember_edit(conn,book,page,snapshot,cards)
        removed={c['id'] for c in previous}-{c['id'] for c in cards}
        if removed and conn.execute("select 1 from sqlite_master where type='table' and name='dismissed_drafts'").fetchone():
            conn.executemany('insert or ignore into dismissed_drafts values(?,?)',
                             [(book,c['draft_key']) for c in previous if c['id'] in removed and c.get('draft_key')])
        conn.execute('insert or replace into cards values(?,?,?)',(book,page,json.dumps(cards,ensure_ascii=False)))
        if removed and conn.execute("select 1 from sqlite_master where type='table' and name='translation_proposals'").fetchone():
            conn.executemany('delete from translation_proposals where book=? and card=?',[(book,cid) for cid in removed])
        if display:
            display.cleanup(conn,book)
        return True

    def check_source(self, conn, book, request, task):
        if 'language_revision' in request and request['language_revision'] != self.reader.book_languages(conn,book)['language_revision']:
            raise ValueError('추출 중 언어가 바뀌어 결과를 적용하지 않았습니다.')
        source=conn.execute('select source,refs from books where id=?',(book,)).fetchone()
        if source is None or source[0]!=request['source']:
            raise ValueError('처리 중 원본 경로가 바뀌었습니다. 다시 실행해 주세요.')
        refs=json.loads(source[1])
        if not 0<=task['page']<len(refs) or refs[task['page']]!=task['ref']:
            raise ValueError('처리 중 페이지가 바뀌었습니다. 다시 실행해 주세요.')

    def apply_vision_translation(self, conn, book, request, card, item):
        options=request.get('vision_translation')
        if not options:
            return
        if item['translation'] and (options['overwrite'] or not card.get('translation')):
            card.update(translation=item['translation'],note=item['note'])
            self.reader._box_module.fit_translation(conn,book,card)
        elif not card.get('translation') and item['note']:
            card['note']=item['note']
        if options['reading'] and self.reader.book_languages(conn,book)['source_language']=='ja':
            if options['overwrite'] or not card.get('reading'):
                card['reading']=item.get('reading','')

    def commit(self, book, request, event):
        if request['mode']=='cards':
            return self.commit_selected(book,request,event)
        r=self.reader
        task=next((p for p in request['pages'] if p['page']==event['page']),None)
        if task is None:
            raise ValueError('요청하지 않은 페이지의 추출 결과입니다.')
        replace=request.get('existing','keep')=='replace'
        region=request['mode']=='region'
        with r.closing(r.db()) as conn,conn:
            conn.execute('begin immediate');self.check_source(conn,book,request,task)
            saved=conn.execute('select body from cards where book=? and page=?',(book,event['page'])).fetchone()
            previous=json.loads(saved[0]) if saved else []
            if request['mode'] == 'cardless' and previous:
                # Another edit may have populated this page after OCR was scheduled.
                return []
            affected=lambda c:not region or self.overlap(c,request['bbox'],event['width'],event['height'])[0]>=.5
            if replace and [c for c in previous if affected(c)] != [c for c in task['before'] if affected(c)]:
                raise ValueError('추출 중 카드가 수정되어 교체하지 않았습니다. 다시 실행해 주세요.')
            cards=[c for c in previous if not affected(c)] if replace else list(previous)
            order=max((c.get('order',0) for c in cards),default=-1)+1
            additions=[]
            for item in event['cards']:
                card=self.new_card(item['text'],item['bbox'],event['width'],event['height'],order)
                if card is None:
                    continue
                if not replace and not region and any(max(self.overlap(old,card['bbox'],card['iw'],card['ih']))>=.5 for old in cards+additions):
                    continue
                self.apply_vision_translation(conn,book,request,card,item)
                additions.append(card);order+=1
            if replace and any(affected(c) for c in previous) and not additions:
                raise ValueError('추출된 원문이 없어 기존 카드를 유지했습니다.')
            cards.extend(additions)
            changed=self.save_cards(conn,book,event['page'],previous,cards)
            if not region:
                conn.execute('insert or replace into ocr_completed values(?,?)',(book,event['page']))
        if changed:r.export_book(book)
        return [card['id'] for card in additions]

    def commit_selected(self, book, request, event):
        r=self.reader
        task=next((p for p in request['pages'] if p.get('card')==event.get('card') and p['page']==event['page']),None)
        if task is None:
            raise ValueError('선택하지 않은 카드의 추출 결과입니다.')
        raw=''.join(item['text'] for item in event['cards']).strip()
        extracted=self.new_card(raw,task['bbox'],task['iw'],task['ih'],0)
        if extracted is None:
            raise ValueError('선택 영역에서 글자를 찾지 못했습니다. 기존 카드를 유지합니다.')
        replace=request.get('existing','keep')=='replace'
        with r.closing(r.db()) as conn,conn:
            conn.execute('begin immediate');self.check_source(conn,book,request,task)
            saved=conn.execute('select body from cards where book=? and page=?',(book,task['page'])).fetchone()
            cards=json.loads(saved[0]) if saved else []
            card=next((c for c in cards if c.get('id')==task['card']),None)
            if (card is None or (replace and card!=task['before'])
                    or any(card.get(key,'' if key=='original' else None)!=task[key] for key in ('original','bbox','iw','ih'))):
                raise ValueError('추출 중 카드가 수정되거나 삭제되어 결과를 적용하지 않았습니다.')
            previous=json.loads(saved[0])
            if replace:
                extracted.update(order=card.get('order',card.get('rank',0)),rank=card.get('rank',card.get('order',0)))
                cards[cards.index(card)]=extracted
            else:
                card.update(original=extracted['original'],original_ocr=raw)
            item=event['cards'][0]
            options=request.get('vision_translation')
            review=bool(options and options['overwrite'] and not replace and card.get('translation') and item['translation'])
            if review:
                metadata=r.book_languages(conn,book)
                after=dict(translation=item['translation'],note=item['note'])
                if options['reading'] and metadata['source_language']=='ja':
                    after['reading']=item.get('reading','')
                before={key:card.get(key,'') for key in after}
                if before!=after:
                    r.TRANSLATOR.store_proposal(conn,request['job_id'],book,task['page'],card['id'],card['original'],
                        before,after,request['vision'].get('model') or request['vision']['transport'],metadata)
                else:
                    review=False
            else:
                self.apply_vision_translation(conn,book,request,extracted if replace else card,item)
            changed=self.save_cards(conn,book,task['page'],previous,cards)
        if review:
            with self.lock:self.state['review_required']=True
        if changed:r.export_book(book)
        return [extracted['id'] if replace else card['id']]
