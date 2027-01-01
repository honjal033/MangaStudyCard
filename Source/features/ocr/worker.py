"""Local OCR worker; emits one JSON event per page."""
import io
import json
import os
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from features.ocr.regions import box_crop, image_bytes


def emit(event):
    sys.__stdout__.write(json.dumps(event, ensure_ascii=False) + "\n")
    sys.__stdout__.flush()


def extract_selected_region(engine, image, task):
    return engine(box_crop(image, task)).strip()


def watch_parent():
    # End inference if the desktop host closes its local server.
    if os.name != "nt":
        return
    import ctypes
    import threading
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = ctypes.c_void_p
    kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    handle = kernel.OpenProcess(0x00100000, False, os.getppid())
    if handle:
        def wait():
            kernel.WaitForSingleObject(handle, 0xFFFFFFFF)
            os._exit(0)
        threading.Thread(target=wait, daemon=True).start()


def vision_pages(request):
    from PIL import Image
    from features.ocr import ai
    from features.translation.providers.remote import RemoteError
    mode=request['mode']
    detecting=request.get('detect_source',False)
    # Existing cards are never evidence for a newly detected source language.
    sample_pages={p['page'] for p in request['pages'] if not p.get('before')} if detecting else set()
    votes=0
    pending=[]
    def flush_sample():
        language=ai.dominant_source(pending)
        if language:
            emit(dict(type='language',source_language=language,
                      pages=[e['page'] for e in pending if e.get('source_language')==language]))
        for event in pending:
            emit(event)
        pending.clear()
    translation=request.get('vision_translation')
    with ai.session(request['vision'],mode in ('cards','region'),detecting,translation) as send:
        for page in request['pages']:
            emit(dict(type='status',message=f'{page["page"]+1}페이지 AI 판독·번역 중' if translation else f'{page["page"]+1}페이지 AI 자동 판독 중'))
            try:
                image=Image.open(io.BytesIO(image_bytes(request['source'],page['ref'],strict=True))).convert('RGB')
                event=dict(type='page',page=page['page'],card=page.get('card'),width=image.width,height=image.height)
                eligible=detecting and page['page'] in sample_pages
                event['cards']=ai.extract(image,page,mode,request.get('bbox'),send,event if eligible else None,bool(translation))
                if translation and translation['reading'] and translation['target']=='ko':
                    from features.translation.reading import reading
                    for card in event['cards']:
                        card['reading']=reading(card['text'],translation['series'])
                if detecting:
                    sample_pages.discard(page['page'])
                    votes+=int('source_language' in event)
                    pending.append(event)
                    if votes>=3 or not sample_pages:
                        flush_sample()
                        detecting=False
                else:
                    emit(event)
            except Exception as exc:
                sample_pages.discard(page['page'])
                emit(dict(type='error',page=page['page'],card=page.get('card'),message=str(exc)))
                if isinstance(exc,RemoteError) and exc.fatal:
                    break
    if pending:
        flush_sample()


def main():
    watch_parent()
    request = json.loads(sys.stdin.readline())
    if request.get('ocr_model')=='ai':
        request['vision']['_track_usage']=True
        with redirect_stdout(sys.stderr):
            vision_pages(request)
        return
    from core.worker_runtime import WorkerRuntime
    runtime = WorkerRuntime(Path(__file__).resolve().parents[3])
    os.environ.update(runtime.ocr_environment())
    # Mokuro's official detector checkpoint contains its YOLO model class.
    os.environ["TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD"] = "1"
    with redirect_stdout(sys.stderr):
        from PIL import Image
        import torch
        torch.set_num_threads(4)
        emit(dict(type="status", message="OCR 모델을 불러오는 중"))
        english = request.get("ocr_model", "ja") == "en"
        if english:
            from features.ocr.english import EnglishOcr
            engine = EnglishOcr(runtime.ocr_folder('en'), runtime.ocr_folder('shared'))
        elif request["mode"] in ("region", "cards"):
            from manga_ocr import MangaOcr
            engine = MangaOcr()
        else:
            from mokuro.manga_page_ocr import MangaPageOcr
            engine = MangaPageOcr()
        device = "GPU" if torch.cuda.is_available() else "CPU"
        with tempfile.TemporaryDirectory(prefix="manga-ocr-") as folder:
            for page in request["pages"]:
                emit(dict(type="status", message=f'{page["page"]+1}페이지 원문 추출 중 · {device}'))
                try:
                    image = Image.open(io.BytesIO(image_bytes(request["source"], page["ref"]))).convert("RGB")
                    width, height = image.size
                    if request["mode"] == "cards":
                        text = extract_selected_region(engine, image, page)
                        cards = [dict(text=text, bbox=page['bbox'])] if text else []
                    elif request["mode"] == "region":
                        x,y,w,h = request["bbox"]
                        if x+w > width or y+h > height:
                            raise ValueError("추출 영역이 원본 이미지 범위를 벗어났습니다.")
                        text = engine(image.crop((x,y,x+w,y+h))).strip()
                        cards = [dict(text=text, bbox=[x,y,w,h])] if text else []
                    else:
                        if english:
                            blocks = engine.blocks(image)
                        else:
                            path = Path(folder) / "page.png"
                            image.save(path)
                            blocks = engine(path)["blocks"]
                        cards = []
                        for block in blocks:
                            text = (" " if english else "").join(block["lines"]).strip()
                            if not text:
                                continue
                            x1,y1,x2,y2 = [int(v) for v in block["box"]]
                            x1,y1 = max(0,x1),max(0,y1)
                            x2,y2 = min(width,x2),min(height,y2)
                            if x2>x1 and y2>y1:
                                cards.append(dict(text=text, bbox=[x1,y1,x2-x1,y2-y1]))
                    emit(dict(type="page", page=page["page"], card=page.get("card"), width=width, height=height, cards=cards))
                except Exception as exc:
                    emit(dict(type="error", page=page["page"], card=page.get("card"), message=str(exc)))


if __name__ == "__main__":
    main()
