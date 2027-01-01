"""HTTP actions for corrections. Token/host checks belong to app.server."""
from pathlib import Path
from contextlib import closing
import json
import os
import secrets

def handle_corrections(app, self, args):
    kind=args.get('kind','work')
    if kind not in ('common','work'):raise ValueError('교정 종류를 확인해 주세요.')
    with closing(app.db()) as conn,conn:
        language=app.book_languages(conn,args['book']);pair=app._language_module.pair(language)
        if 'pair' in args and list(pair)!=args['pair']:
            raise ValueError('번역 언어가 변경되었습니다. 교정문을 다시 열어 주세요.')
        storage=app.correction_storage()
        code=None
        if kind=='common':path=storage.common_path(*pair)
        else:
            path=storage.path(conn,args['book'],*pair,create=self.path=='/corrections',create_file=False)
            group=storage.owner(conn,args['book'])
            code=storage.identity(conn,group['id'],create=False) if group else None
    if path is None:raise ValueError('작품의 대분류가 없습니다. 목록에서 카테고리를 지정한 뒤 교정문을 열어 주세요.')
    exists=path.is_file();previous=path.read_text('utf-8-sig') if exists else ''
    if self.path == '/save-corrections':
        if kind=='work' and args.get('code')!=code:
            raise ValueError('작품 교정 연결이 변경되었습니다. 교정문을 다시 열어 주세요.')
        if args.get('path') and os.path.normcase(str(path.resolve()))!=os.path.normcase(str(Path(args['path']).resolve())):
            raise ValueError('교정문 연결이 변경되거나 삭제되었습니다. 다시 열어 주세요.')
        if ('previous_text' in args and previous!=args['previous_text']) or ('exists' in args and exists!=args['exists']):
            raise ValueError('다른 창에서 교정문이 변경되거나 삭제되었습니다. 다시 열어 확인해 주세요.')
        if not isinstance(args.get('text'),str):raise ValueError('교정문 내용을 확인해 주세요.')
        if kind=='work' and not path.parent.is_dir():
            raise ValueError('작품 폴더를 찾을 수 없습니다. 경로를 확인해 주세요.')
        path.parent.mkdir(parents=True,exist_ok=True)
        temp=path.with_suffix('.'+secrets.token_hex(6)+'.tmp')
        try:
            temp.write_text(args['text'],encoding='utf-8');temp.replace(path)
        finally:temp.unlink(missing_ok=True)
        exists=True;previous=args['text']
    label='-'.join({'ja':'JP','ko':'KR'}.get(code,code.upper()) for code in pair)
    title=label+' '+('공통 교정' if kind=='common' else '작품 교정')
    return self.send(json.dumps(dict(path=str(path),text=previous,exists=exists,kind=kind,pair=list(pair),title=title,code=code)).encode(),'application/json')
