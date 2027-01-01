"""Stable correction identities owned by library categories, not display names."""
import hashlib
import os
import re
import secrets
from pathlib import Path

class CorrectionStorage:
    def __init__(self,reader):self.r=reader
    def initialize(self,conn):
        conn.execute('create table if not exists category_corrections(category text primary key,code text unique not null)')
        conn.execute('create table if not exists category_correction_files(category text,pair text,path text collate nocase unique not null,primary key(category,pair))')
    def owner(self,conn,book):
        groups=self.r.library_categories(conn)
        automatic=[g for g in groups if g['kind']=='auto' and not g.get('hidden') and not g.get('parent') and book in g.get('descendant_books',g['books'])]
        manual=[g for g in groups if g['kind']=='manual' and book in g['books']]
        return next(iter(sorted(automatic or manual,key=lambda g:g['id'])),None)
    def identity(self,conn,category,create=True):
        self.initialize(conn)
        row=conn.execute('select code from category_corrections where category=?',(category,)).fetchone()
        if row:return row[0]
        if not create:return None
        code=secrets.token_hex(8)
        conn.execute('insert into category_corrections values(?,?)',(category,code))
        return code
    def common_path(self,source='ja',target='ko'):
        return self.r.correction_root(source,target)/'common.md'
    def location(self,conn,group,source,target,code=None):
        # One glossary for the top-level work, including nested volume folders.
        self.r.correction_root(source,target)  # Validate language codes.
        suffix=''
        if group['kind']=='auto':
            folder=Path(group['path'])
        else:
            members=sorted(group['books'])
            if not members or code is None:return None
            storage = self.r.card_storage()
            # Keep the established glossary directory when folder subtitles move inside a volume.
            folder = (storage.linked_path(conn, members[0]) or storage.book_source(conn, members[0])).parent
            # Unrelated manual collections may share the same card directory.
            suffix='_'+code
        return folder/('glossary_'+source+'_'+target+suffix+'.md')
    def path(self,conn,book,source='ja',target='ko',create=True,create_file=True):
        self.r.correction_root(source,target)
        group=self.owner(conn,book)
        if group is None:return None
        code=self.identity(conn,group['id'],create)
        if code is None:
            candidate=self.location(conn,group,source,target)
            if candidate is None or not candidate.is_file():return None
            # A portable work folder may already contain its glossary.
            code=self.identity(conn,group['id'])
        pair=source+'-'+target
        saved=conn.execute('select path from category_correction_files where category=? and pair=?',(group['id'],pair)).fetchone()
        path=Path(saved[0]) if saved else self.location(conn,group,source,target,code)
        if path is None:return None
        if not saved:
            absolute=os.path.abspath(path)
            used=conn.execute('select category from category_correction_files where path=?',(absolute,)).fetchone()
            if used and used[0]!=group['id']:
                raise ValueError('다른 대분류에서 사용 중인 교정문입니다. 기존 대분류 연결을 먼저 정리해 주세요.')
            conn.execute('insert into category_correction_files values(?,?,?)',(group['id'],pair,absolute))
        if create and create_file:
            if not path.parent.is_dir():raise ValueError('작품 교정문 폴더를 찾을 수 없습니다: '+str(path.parent))
            if not path.exists():path.write_text('# '+group['name']+' 고유명사 교정\n\n',encoding='utf-8')
        return path
    def relocate(self,conn):
        """Explicit migration only. Caller commits, verifies, then removes old files."""
        self.initialize(conn)
        groups={g['id']:g for g in self.r.library_categories(conn) if not g.get('hidden')}
        base=(self.r.APP/'corrections').resolve()
        pairs=[p for p in base.iterdir() if p.is_dir() and re.fullmatch(r'[a-z]{2,3}-[a-z]{2,3}',p.name)] if base.exists() else []
        plan=[]
        for category,code in conn.execute('select category,code from category_corrections').fetchall():
            if not re.fullmatch(r'[0-9a-f]{16}',code):raise ValueError('교정 코드 형식을 확인해 주세요.')
            group=groups.get(category)
            for pair in pairs:
                old=pair/'works'/code/'rules.md'
                if not old.exists():continue
                if old.is_symlink() or not old.resolve().is_relative_to(base):raise ValueError('교정문 경로를 확인해 주세요.')
                members=group.get('descendant_books',group['books']) if group else []
                book=next((b for b in sorted(members) if (self.owner(conn,b) or {}).get('id')==category),None)
                if book is None:raise ValueError('교정문이 속한 작품을 찾을 수 없습니다: '+code)
                target=self.path(conn,book,*pair.name.split('-'),create_file=False)
                if not target.parent.is_dir():raise ValueError('작품 폴더를 찾을 수 없습니다: '+str(target.parent))
                raw=old.read_bytes()
                if target.is_symlink() or (target.exists() and target.read_bytes()!=raw):
                    raise ValueError('이동 위치에 다른 교정문이 있어 덮어쓰지 않았습니다: '+str(target))
                plan.append((old,target,raw))
        for old,target,raw in plan:
            if not target.exists():
                with target.open('xb') as f:f.write(raw)
            if target.read_bytes()!=raw:raise RuntimeError('교정문 이동 확인 실패')
        return [(str(old),str(target),hashlib.sha256(raw).hexdigest()) for old,target,raw in plan]
    def delete(self,conn,category):
        code=self.identity(conn,category,create=False)
        if code is None:return
        if not re.fullmatch(r'[0-9a-f]{16}',code):raise ValueError('교정 코드 형식을 확인해 주세요.')
        base=self.r.APP/'corrections'
        paths=[]
        sidecars=[]
        for pair,value in conn.execute('select pair,path from category_correction_files where category=?',(category,)).fetchall():
            path=Path(value)
            expected='glossary_'+pair.replace('-','_')
            if not path.is_absolute() or path.name not in (expected+'.md',expected+'_'+code+'.md') or path.is_symlink():
                raise ValueError('작품 교정문 경로를 확인해 주세요.')
            if path.exists() and not path.is_file():raise ValueError('교정문 파일이 아닙니다: '+str(path))
            sidecars.append(path)
        for pair in base.iterdir() if base.exists() else []:
            if not pair.is_dir() or not re.fullmatch(r'[a-z]{2,3}-[a-z]{2,3}',pair.name):continue
            folder=pair/'works'/code
            if not folder.exists():continue
            resolved=folder.resolve()
            if folder.is_symlink() or not resolved.is_relative_to(base.resolve()):raise ValueError('교정문 경로가 앱 교정 폴더 밖입니다.')
            files=list(folder.iterdir())
            if any(p.name!='rules.md' or not p.is_file() or p.is_symlink() for p in files):raise ValueError('교정 폴더에 별도 파일이 있어 삭제하지 않았습니다: '+str(folder))
            paths.append((folder,files))
        for folder,files in paths:
            for path in files:path.unlink()
            folder.rmdir()
        for path in sidecars:path.unlink(missing_ok=True)
        conn.execute('delete from category_correction_files where category=?',(category,))
        conn.execute('delete from category_corrections where category=?',(category,))
    def cleanup(self,conn):
        self.initialize(conn)
        visible={g['id'] for g in self.r.library_categories(conn) if not g.get('hidden')}
        for category, in conn.execute('select category from category_corrections').fetchall():
            if category not in visible:self.delete(conn,category)
    def migrate(self,conn):
        """Explicit once-only migration; never called from startup or list display."""
        associations={}
        for book,source in conn.execute('select id,source from books').fetchall():
            group=self.owner(conn,book)
            if group is None:continue
            series=self.r.correction_series(conn,book,source)
            legacy=hashlib.sha256(series.encode()).hexdigest()[:12]
            associations.setdefault(legacy,{})[group['id']]=book
        moved=[]
        base=self.r.APP/'corrections'
        # Earlier display-name changes could leave identical old copies behind.
        # Only identical contents with one known owner are folded into that owner.
        for pair in base.iterdir() if base.exists() else []:
            if not pair.is_dir() or not re.fullmatch(r'[a-z]{2,3}-[a-z]{2,3}',pair.name):continue
            contents={}
            for old in (pair/'works').glob('*/rules.md'):
                if old.parent.name in associations:
                    text=old.read_text('utf-8-sig')
                    contents.setdefault(text,{}).update(associations[old.parent.name])
            for old in (pair/'works').glob('*/rules.md'):
                if old.parent.name in associations or not re.fullmatch(r'[0-9a-f]{12}',old.parent.name):continue
                owners=contents.get(old.read_text('utf-8-sig'),{})
                if len(owners)==1:associations[old.parent.name]=dict(owners)
        for pair in base.iterdir() if base.exists() else []:
            if not pair.is_dir() or not re.fullmatch(r'[a-z]{2,3}-[a-z]{2,3}',pair.name):continue
            for legacy,owners in associations.items():
                old=pair/'works'/legacy/'rules.md'
                if not old.is_file():continue
                text=old.read_text('utf-8-sig')
                for book in owners.values():
                    target=self.path(conn,book,*pair.name.split('-'))
                    previous=target.read_text('utf-8-sig')
                    if text not in previous:
                        temp=target.with_suffix('.tmp')
                        temp.write_text(previous+'\n\n'+text,encoding='utf-8')
                        temp.replace(target)
                    if text not in target.read_text('utf-8-sig'):raise RuntimeError('교정문 이동 확인 실패')
                # The explicit migration caller removes old files after its DB commit.
                moved.append(str(old))
        return moved
