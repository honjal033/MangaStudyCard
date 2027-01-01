"""features / viewer / service: explicit application services; no process-wide reader globals."""
from xml.etree import ElementTree as ET
from pathlib import Path, PurePosixPath
import json
import posixpath
import re
from urllib.parse import unquote, urlsplit
import zipfile

def natural(app, name):
    return [int(s) if s.isdigit() else s.casefold() for s in re.split(r"(\d+)", name)]


def relative(app, base, href):
    return posixpath.normpath(posixpath.join(posixpath.dirname(base), unquote(urlsplit(href).path)))


def page_order(path, refs, preferred):
    """An approved order may only permute unique files. EPUB has its own spine."""
    if (not isinstance(preferred, list) or len(preferred) != len(refs)
            or not all(isinstance(name, str) and name for name in preferred)
            or (path.suffix.lower() == '.epub' and not path.is_dir())):
        return refs
    names = set(refs)
    return preferred if len(names) == len(refs) and names == set(preferred) else refs


def archive_entry(name):
    """Normalize only for matching. ZipFile.read needs the original member name."""
    path = PurePosixPath(name.replace('\\', '/'))
    if '__MACOSX' in path.parts or path.name.startswith('._'):
        return None
    return path


def pages(app, path, *, preferred=None):
    if path.is_dir():
        refs = sorted((p.name for p in path.iterdir() if p.is_file() and p.suffix.lower() in app.EXT), key=app.natural)
        return page_order(path, refs, preferred)
    if path.suffix.lower() in app.EXT:
        return [path.name]
    with zipfile.ZipFile(path) as z:
        if path.suffix.lower() != ".epub":
            refs = sorted((n for n in z.namelist() if not n.endswith(('/', '\\'))
                           and (entry := archive_entry(n)) and entry.suffix.lower() in app.EXT), key=app.natural)
            return page_order(path, refs, preferred)
        opf = ET.fromstring(z.read("META-INF/container.xml")).find(".//{*}rootfile").attrib["full-path"]
        package = ET.fromstring(z.read(opf))
        manifest = {e.attrib["id"]: app.relative(opf, e.attrib["href"]) for e in package.findall(".//{*}manifest/{*}item")}
        result = []
        for item in package.findall(".//{*}spine/{*}itemref"):
            ref = manifest[item.attrib["idref"]]
            if Path(ref).suffix.lower() not in app.EXT:
                doc = ET.fromstring(z.read(ref))
                images = [e.get("src") or e.get("href") or e.get("{http://www.w3.org/1999/xlink}href") for e in doc.iter() if e.tag.split("}")[-1] in ("img", "image")]
                if len(images) != 1 or not images[0]:
                    raise ValueError("한 페이지에 이미지 하나인 만화 EPUB을 선택해 주세요.")
                ref = app.relative(ref, images[0])
            z.getinfo(ref)
            result.append(ref)
        return result


def trim_reading_history(app, conn):
    keep = 'select book from reading_history order by last_read desc, book limit 5'
    conn.execute('update books set page=0 where page<>0 and id not in (' + keep + ')')
    conn.execute('delete from reading_views where book not in (' + keep + ')')
    conn.execute('delete from reading_history where book not in (' + keep + ')')


DEFAULT_VIEW = dict(spreadView=True, reverseSpread=True, pairOffset=1)


def normalize_view(value):
    """Only viewer settings are persisted; explicit single/forward/odd choices survive."""
    value = value if isinstance(value, dict) else {}
    return dict(
        spreadView=value.get('spreadView') if type(value.get('spreadView')) is bool else DEFAULT_VIEW['spreadView'],
        reverseSpread=value.get('reverseSpread') if type(value.get('reverseSpread')) is bool else DEFAULT_VIEW['reverseSpread'],
        pairOffset=value.get('pairOffset') if type(value.get('pairOffset')) is int and value['pairOffset'] in (0, 1) else DEFAULT_VIEW['pairOffset'],
    )


def initialize_view_state(conn):
    columns = {row[1] for row in conn.execute('pragma table_info(bookmarks)')}
    if 'view' not in columns:
        conn.execute('alter table bookmarks add column view text')
        # Older bookmarks only know their page; capture available history before its five-book trim.
        conn.execute('update bookmarks set view=(select settings from reading_views where book=bookmarks.book)')


def bookmark_state(conn, book, page):
    row = conn.execute('select view from bookmarks where book=? and page=?', (book, page)).fetchone()
    if row is None:
        raise ValueError('삭제된 책갈피입니다. 목록을 다시 열어 주세요.')
    view = normalize_view(json.loads(row[0]) if row[0] else None)
    return spread_start(page, view), view


def spread_start(page, view):
    # A bookmark on the second half of a spread restores that pair, not an isolated page.
    return page - 1 if view['spreadView'] and page > 0 and page % 2 != view['pairOffset'] else page


def volume_state(conn, book, direction, page_count, *, from_boundary):
    if type(direction) is not int or direction not in (-1, 1):
        raise ValueError('권 이동 방향이 올바르지 않습니다.')
    order = 'asc' if direction > 0 else 'desc'
    bookmark = conn.execute(
        'select page,created,view from bookmarks where book=? and page>=0 and page<? '
        'order by page ' + order + ' limit 1', (book, page_count)
    ).fetchone()
    recent = conn.execute(
        'select b.page,h.last_read,v.settings from reading_history h '
        'join books b on b.id=h.book left join reading_views v on v.book=h.book '
        'where h.book=?', (book,)
    ).fetchone()
    last = max(0, page_count - 1)
    # Choose the bookmark nearest the entry edge first, then compare its timestamp with recent reading.
    if recent and (not bookmark or recent[1] >= bookmark[1]):
        view = normalize_view(json.loads(recent[2]) if recent[2] else None)
        return max(0, min(last, recent[0])), view
    if bookmark:
        view = normalize_view(json.loads(bookmark[2]) if bookmark[2] else None)
        return spread_start(bookmark[0], view), view
    view = normalize_view(None)
    page = last if from_boundary and direction < 0 else 0
    return spread_start(page, view), view
