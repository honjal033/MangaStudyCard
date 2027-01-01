"""One compressed pre-save subtitle per book, separate from the undo history."""
import gzip
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import secrets
import time

MB = 1024 * 1024
DEFAULT_MB = 20
RETENTION = 7 * 86400


def limit(conn):
    row = conn.execute("select value from ui_settings where key='subtitle_recovery_mb'").fetchone()
    return int(row[0]) if row else DEFAULT_MB


def directory(app):
    root = app.DATA / 'subtitle-recovery'
    if root.resolve().parent != app.DATA.resolve() or root.is_symlink() or getattr(root,'is_junction',lambda:False)():
        raise ValueError('자막 복구 폴더 경로를 확인해 주세요.')
    return root


def prune(app, conn):
    root = directory(app)
    remaining = limit(conn) * MB
    cutoff = time.time() - RETENTION
    entries = []
    for path in root.glob('*.mscd.gz'):
        if re.fullmatch(r'[a-f0-9]{64}\.mscd\.gz',path.name) and not path.is_symlink() and path.is_file():
            stat = path.stat()
            entries.append((stat.st_mtime_ns,stat.st_size,path))
    entries.sort()
    size = sum(s for _,s,_ in entries)
    while entries and (entries[0][0]/1e9 < cutoff or size > remaining):
        _,length,path = entries.pop(0)
        path.unlink(missing_ok=True)
        size -= length
    return entries[::-1]


def maintain(app,conn,book=None,raw=None):
    # Callers hold the DB write transaction. Storage pressure must not block a normal save.
    try:
        root = directory(app)
        if book is None:
            if root.exists():
                for tmp in root.glob('*.tmp'):
                    if re.fullmatch(r'[a-f0-9]{24}\.tmp',tmp.name):
                        tmp.unlink(missing_ok=True)
        elif raw and limit(conn):
            source = conn.execute('select source from books where id=?',(book,)).fetchone()[0]
            name = hashlib.sha256(book.encode()).hexdigest()+'.mscd.gz'
            root.mkdir(exist_ok=True)
            tmp = root/(secrets.token_hex(12)+'.tmp')
            try:
                with gzip.open(tmp,'xb',compresslevel=1) as stream:
                    stream.write(json.dumps(dict(book=book,name=Path(source).name)).encode()+b'\n')
                    stream.write(raw)
                if tmp.stat().st_size <= limit(conn)*MB:
                    tmp.replace(root/name)
            finally:
                tmp.unlink(missing_ok=True)
        prune(app,conn)
    except (OSError,ValueError):
        logging.exception('자막 복구본 저장 또는 정리 실패')


def restore(app,conn,path):
    # Only export a new copy. Never overwrite the linked subtitle or modify an archive.
    with gzip.open(path,'rb') as stream:
        meta=json.loads(stream.readline())
        raw=stream.read()
    json.loads(raw.decode('utf-8-sig'))
    row=conn.execute('select source from books where id=?',(meta['book'],)).fetchone()
    source=Path(row[0]) if row else None
    parent=source.parent if source and source.parent.is_dir() else app.DATA
    stem=(source.name if source.is_dir() else source.stem) if source else '자막'
    for n in range(1,10001):
        target=parent/f'{stem} (복구 {n}).mscd'
        try:
            output=target.open('xb')
        except FileExistsError:
            continue
        try:
            with output:
                output.write(raw)
        except OSError:
            target.unlink(missing_ok=True)
            raise
        return str(target)
    raise ValueError('복구 파일을 저장할 이름을 찾지 못했습니다.')


def handle_recovery(app,handler,args):
    with app.closing(app.db()) as conn,conn:
        conn.execute('begin immediate')
        if 'limit' in args:
            value=args['limit']
            if type(value) is not int or not 0<=value<=4096:
                raise ValueError('복구 용량을 0~4096MB 사이 정수로 지정해 주세요.')
            conn.execute("insert or replace into ui_settings values('subtitle_recovery_mb',?)",(str(value),))
        items=prune(app,conn)
        result=dict(limit=limit(conn),used=sum(size for _,size,_ in items),files=[])
        for stamp,size,path in items:
            token=f'{path.name}-{stamp}'
            try:
                with gzip.open(path,'rb') as stream:
                    name=json.loads(stream.readline())['name']
            except (OSError,EOFError,ValueError,KeyError,TypeError):
                continue
            result['files'].append(dict(token=token,name=name,size=size,time=stamp//1000000))
            if args.get('restore')==token:
                result['restored']=restore(app,conn,path)
        if 'restore' in args and 'restored' not in result:
            raise ValueError('복구본이 변경되거나 만료됐습니다. 설정을 다시 열어 주세요.')
    handler.send(json.dumps(result).encode(),'application/json')
