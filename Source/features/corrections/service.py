"""features / corrections / service: explicit application services; no process-wide reader globals."""
from pathlib import Path
from contextlib import closing
import hashlib
import json
import re

def correction_root(app, source_lang='ja', target_lang='ko'):
    if not all(re.fullmatch(r'[a-z]{2,3}', code) for code in (source_lang,target_lang)):
        raise ValueError('언어 코드를 확인해 주세요.')
    return app.APP / 'corrections' / (source_lang + '-' + target_lang)


def correction_file(app, series, source_lang='ja', target_lang='ko'):
    folder = app.correction_root(source_lang,target_lang) / 'works' / hashlib.sha256(series.encode()).hexdigest()[:12]
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / 'rules.md'
    if not target.exists():
        target.write_text('# ' + series + ' 교정\n\n## 인물 이름·호칭\n\n## 말투·용어\n\n## 번역 교정 사항\n', encoding='utf-8-sig')
    return target


def correction_series(app, conn, book, source):
    conn.execute('create table if not exists ui_settings(key text primary key,value text not null)')
    parent = Path(source).resolve().parent
    row = conn.execute("select value from ui_settings where key='manga_folders'").fetchone()
    roots = [Path(path).resolve() for path in json.loads(row[0])] if row else [app.USER_DATA / 'manga']
    # The first folder below an automatic registration root identifies the work.
    ancestors = [root for root in roots if root in parent.parents]
    if ancestors:
        root = min(ancestors, key=lambda path: len(path.parts))
        work = root / parent.relative_to(root).parts[0]
        return app.folder_series(conn, work)
    return app.book_name(conn, book, source)['series']


def book_correction(app, book, source_lang='ja', target_lang='ko'):
    with closing(app.db()) as conn, conn:
        row = conn.execute('select source from books where id=?', (book,)).fetchone()
        if not row:
            raise ValueError('책을 먼저 열어 주세요.')
        return app.correction_storage().path(conn,book,source_lang,target_lang,create=False)
