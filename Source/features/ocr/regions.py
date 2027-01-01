"""Original page bytes and card coordinates shared by OCR and API image reading."""
import math
import zipfile
from pathlib import Path


def image_bytes(source, ref, *, strict=False):
    source = Path(source)
    if source.is_dir():
        path = source / ref
        if strict and path.resolve().parent != source.resolve():
            raise ValueError('책 폴더의 페이지를 찾을 수 없습니다.')
        return path.read_bytes()
    if source.suffix.lower() in {'.png', '.jpg', '.jpeg', '.webp'}:
        if strict and ref != source.name:
            raise ValueError('원본 이미지가 일치하지 않습니다.')
        return source.read_bytes()
    with zipfile.ZipFile(source) as archive:
        return archive.read(ref)


def box_crop(image, task, *, strict=False):
    # Card coordinates use the resolution saved with the box, not the viewer zoom.
    width, height = image.size
    x, y, w, h = task['bbox']
    iw, ih = task['iw'], task['ih']
    if not all(type(n) in (int, float) and math.isfinite(n) for n in (x,y,w,h,iw,ih)) or min(iw,ih) <= 0:
        raise ValueError('박스 좌표를 확인해 주세요.')
    if strict and (min(x,y) < 0 or x+w > iw+1 or y+h > ih+1):
        raise ValueError('박스가 원본 페이지를 벗어납니다.')
    left = max(0, min(width, round(x * width / iw)))
    top = max(0, min(height, round(y * height / ih)))
    right = max(0, min(width, round((x+w) * width / iw)))
    bottom = max(0, min(height, round((y+h) * height / ih)))
    if right-left < 3 or bottom-top < 3:
        raise ValueError('선택 영역이 너무 작습니다.')
    if strict and (left,top,right,bottom) == (0,0,width,height):
        raise ValueError('페이지 전체는 재판독용 이미지로 보내지 않습니다.')
    return image.crop((left, top, right, bottom))
