"""Per-card language banks; legacy fields mirror the book's selected language pair."""
import copy
import json
from importlib.resources import files
import re
from functools import lru_cache
from pathlib import Path

NAMES={'ja':'일본어','ko':'한국어','en':'영어','zh':'중국어','es':'스페인어','fr':'프랑스어','de':'독일어','pt':'포르투갈어','it':'이탈리아어','ru':'러시아어','vi':'베트남어','th':'태국어','id':'인도네시아어','ar':'아랍어'}
FIELDS=('original','reading','translation','note')

DEFAULT_OPTIONS=[dict(code='ja',name='일본어',source=True,target=False),dict(code='ko',name='한국어',source=False,target=True)]

@lru_cache(maxsize=1)
def language_codes():
    return json.loads((files(__package__) / 'language_codes.json').read_text('utf-8'))

def registered_code(value):
    if not isinstance(value,str):raise ValueError('존재하지 않는 언어 코드입니다. 내장 코드 목록에서 선택해 주세요.')
    canonical=language_codes()['aliases'].get(value.strip().lower())
    if canonical is None:raise ValueError('존재하지 않는 언어 코드입니다. 내장 코드 목록에서 선택해 주세요.')
    return canonical

def options_checked(value):
    if not isinstance(value,list) or len(value)>64:raise ValueError('사용 언어 목록은 최대 64개까지 지정할 수 있습니다.')
    result=[];seen=set()
    for item in value:
        if not isinstance(item,dict):raise ValueError('사용 언어 항목을 확인해 주세요.')
        lang=registered_code(item.get('code'));name=item.get('name')
        if lang in seen:raise ValueError('같은 언어 코드를 중복해서 추가할 수 없습니다.')
        if not isinstance(name,str) or not 1<=len(name.strip())<=40:raise ValueError('언어 이름은 1~40자로 입력해 주세요.')
        if any(type(item.get(role)) is not bool for role in ('source','target')):raise ValueError('원문·번역 사용 여부를 체크해 주세요.')
        seen.add(lang);result.append(dict(code=lang,name=language_codes()['names'][lang],source=item['source'],target=item['target']))
    return sorted(result,key=lambda item:item['code'])

def code(value):
    if not isinstance(value,str) or not re.fullmatch(r'[a-z]{2,3}',value):raise ValueError('언어 코드는 en·ja·ko처럼 소문자 2~3자로 입력해 주세요.')
    return value
def pair(meta):return meta['source_language'],meta['target_language']
def key(meta):return '-'.join(pair(meta))
def initialize(conn):
    conn.execute('create table if not exists card_languages(book text primary key,source text not null,target text not null,catalog text not null,revision integer not null default 0)')
    conn.execute('create trigger if not exists card_languages_removed after delete on books begin delete from card_languages where book=old.id; end')
def get(conn,book):
    initialize(conn)
    row=conn.execute('select source,target,catalog,revision from card_languages where book=?',(book,)).fetchone()
    return dict(source_language=row[0],target_language=row[1],language_catalog=json.loads(row[2]),language_revision=row[3]) if row else dict(source_language='ja',target_language='ko',language_catalog={'ja':['ko']},language_revision=0)
def put(conn,book,source,target,catalog,revision=None):
    code(source);code(target)
    if not isinstance(catalog,dict) or len(catalog)>32:raise ValueError('원문 언어 목록을 확인해 주세요.')
    catalog=copy.deepcopy(catalog)
    for src,targets in catalog.items():
        code(src)
        if not isinstance(targets,list) or len(targets)>32:raise ValueError('번역 언어 목록을 확인해 주세요.')
        catalog[src]=list(dict.fromkeys(code(lang) for lang in targets))
    if target not in catalog.setdefault(source,[]):catalog[source].append(target)
    if len(catalog)>32 or any(len(values)>32 for values in catalog.values()):raise ValueError('원문·번역 언어는 각각 32개까지 보관할 수 있습니다.')
    old=get(conn,book)
    if revision is None:revision=old['language_revision']+1
    conn.execute('insert or replace into card_languages values(?,?,?,?,?)',(book,source,target,json.dumps(catalog),revision))
    return get(conn,book)
def validate(card):
    bank=card.get('language_data')
    if bank is None:return
    if not isinstance(bank,dict) or len(bank)>32:raise ValueError('카드 언어 자료를 확인해 주세요.')
    for src,value in bank.items():
        code(src)
        if not isinstance(value,dict) or any(not isinstance(value.get(f,''),str) for f in ('original','reading','original_ocr')):raise ValueError('원문 언어별 내용을 확인해 주세요.')
        targets=value.get('translations',{})
        if not isinstance(targets,dict) or len(targets)>32:raise ValueError('언어별 번역을 확인해 주세요.')
        for dst,text in targets.items():
            code(dst)
            if not isinstance(text,dict) or any(not isinstance(text.get(f,''),str) for f in ('reading','translation','note')):raise ValueError('언어별 음역·번역·주석은 문자열이어야 합니다.')
def bank(card,meta):
    validate(card)
    result=copy.deepcopy(card.get('language_data',{}));src,dst=pair(meta)
    shared_reading='reading' in result.get(src,{})
    explicit_ko='reading' in result.get(src,{}).get('translations',{}).get('ko',{})
    # The old source-wide Japanese reading was always written in Hangul.
    for entry in result.values():
        if 'reading' in entry:
            value=entry.pop('reading')
            entry.setdefault('translations',{}).setdefault('ko',{}).setdefault('reading',value)
    entry=result.setdefault(src,{})
    entry['original']=card.get('original','')
    if 'original_ocr' in card:entry['original_ocr']=card['original_ocr']
    else:entry.pop('original_ocr',None)
    translation=entry.setdefault('translations',{}).setdefault(dst,{})
    for f in ('translation','note'):translation[f]=card.get(f,'')
    reading_target='ko' if shared_reading else dst
    if not (shared_reading and (('reading' not in card) or (dst!='ko' and explicit_ko))):
        entry['translations'].setdefault(reading_target,{})['reading']=card.get('reading','')
    return result
def show(card,data,meta):
    result=copy.deepcopy(card);src,dst=pair(meta);entry=data.get(src,{})
    target=entry.get('translations',{}).get(dst,{})
    result['original']=entry.get('original','')
    for f in ('reading','translation','note'):result[f]=target.get(f,'')
    if 'original_ocr' in entry:result['original_ocr']=entry['original_ocr']
    else:result.pop('original_ocr',None)
    for field,value in (('source_language',src),('target_language',dst)):
        if field in result:result[field]=value
    result['language_data']=data
    return result
def sync(card,meta,legacy=False):
    card=copy.deepcopy(card)
    if legacy and 'language_data' not in card and meta['source_language']=='ja' and meta['target_language']!='ko' and card.get('reading'):
        card['language_data']={'ja':{'reading':card['reading']}}
    result=show(card,bank(card,meta),meta) if 'language_data' in card or (pair(meta)!=('ja','ko') and card.get('reading')) else card
    if isinstance(result.get('mergedCards'),list):result['mergedCards']=[sync(child,meta,legacy) for child in result['mergedCards']]
    return result

def normalize_book(conn,book):
    # Only the opened book is upgraded; startup remains metadata-only.
    meta=get(conn,book)
    for page,body in conn.execute('select page,body from cards where book=?',(book,)).fetchall():
        before=json.loads(body);after=[sync(card,meta,legacy=True) for card in before]
        if after!=before:conn.execute('update cards set body=? where book=? and page=?',(json.dumps(after,ensure_ascii=False),book,page))
    catalog=counts(conn,book)['language_catalog']
    if catalog!=meta['language_catalog']:put(conn,book,*pair(meta),catalog)
    history_init(conn)
    for table in ('edit_history','redo_history'):
        for seq,old,new,language in conn.execute('select seq,previous,edited,language_pair from '+table+' where book=? and page>=0',(book,)).fetchall():
            src,dst=language.split('-');context=dict(source_language=src,target_language=dst);values=[]
            for raw in (old,new):
                value=json.loads(raw);cards=value.get('cards') if isinstance(value,dict) else value
                normalized=[sync(card,context,legacy=True) for card in cards]
                if isinstance(value,dict):value['cards']=normalized
                else:value=normalized
                values.append(json.dumps(value))
            if values!=[old,new]:conn.execute('update '+table+' set previous=?,edited=? where seq=?',(*values,seq))
    # Old ja-en jobs could have generated a shared Hangul reading. Do not apply it to English.
    for pid,before,after in conn.execute('select id,before_json,after_json from translation_proposals where book=?',(book,)).fetchall():
        if pair(proposal_pair(conn,pid))==('ja','ko'):continue
        previous,updated=json.loads(before),json.loads(after)
        if 'reading' in previous or 'reading' in updated:
            previous.pop('reading',None);updated.pop('reading',None)
            if updated:conn.execute('update translation_proposals set before_json=?,after_json=? where id=?',(json.dumps(previous),json.dumps(updated),pid))
            else:conn.execute('delete from translation_proposals where id=?',(pid,))
def project(card,current,target):return show(card,bank(card,current),target)
def load_metadata(conn,book,payload,only_missing=False):
    initialize(conn)
    if only_missing and conn.execute('select 1 from card_languages where book=?',(book,)).fetchone():return get(conn,book)
    src=code(payload.get('source_language','ja'));dst=code(payload.get('target_language','ko'))
    catalog=copy.deepcopy(payload.get('language_catalog',{src:[dst]}))
    if not isinstance(catalog,dict):raise ValueError('언어 목록을 확인해 주세요.')
    for page in payload.get('pages',[]):
        for card in page.get('cards',[]):
            validate(card)
            for source,value in bank(sync(card,dict(source_language=src,target_language=dst),legacy=True),dict(source_language=src,target_language=dst)).items():
                for target in value.get('translations',{}):
                    if target not in catalog.setdefault(source,[]):catalog[source].append(target)
    return put(conn,book,src,dst,catalog)
def counts(conn,book):
    meta=get(conn,book);catalog=copy.deepcopy(meta['language_catalog']);totals={}
    for (body,) in conn.execute('select body from cards where book=?',(book,)):
        for card in json.loads(body):
            for src,value in bank(card,meta).items():
                stat=totals.setdefault(src,dict(original=0,targets={}))
                stat['original']+=bool(value.get('original','').strip())
                for dst,entry in value.get('translations',{}).items():
                    if dst not in catalog.setdefault(src,[]):catalog[src].append(dst)
                    counter=stat['targets'].setdefault(dst,dict(reading=0,translation=0,note=0))
                    for f in counter:counter[f]+=bool(entry.get(f,'').strip())
    return dict(meta,language_catalog=catalog,counts=totals,names=NAMES)
def history_init(conn):
    for table in ('edit_history','redo_history'):
        columns={r[1] for r in conn.execute('pragma table_info('+table+')')}
        if columns and 'language_pair' not in columns:conn.execute("alter table "+table+" add column language_pair text not null default 'ja-ko'")
def comparable(cards):
    return [dict({k:v for k,v in c.items() if k not in ('language_data','source_language','target_language')},**{f:c.get(f,'') for f in FIELDS}) for c in cards]
def restore(previous,current,meta):
    by_id={c['id']:c for c in current};result=[]
    for before in previous:
        now=by_id.get(before['id'])
        if now is None or ('language_data' not in now and 'language_data' not in before):result.append(copy.deepcopy(before));continue
        data=bank(now,meta)
        source,target=pair(meta);entry=data.setdefault(source,{})
        entry['original']=before.get('original','')
        if 'original_ocr' in before:entry['original_ocr']=before['original_ocr']
        else:entry.pop('original_ocr',None)
        dst=entry.setdefault('translations',{}).setdefault(target,{})
        for f in ('reading','translation','note'):dst[f]=before.get(f,'')
        result.append(show(before,data,meta))
    return result
def remove_data(data,source,target=None):
    if target is None:data.pop(source,None)
    elif source in data:data[source].get('translations',{}).pop(target,None)
def purge_history(conn,book,source,target=None):
    history_init(conn)
    for table in ('edit_history','redo_history'):
        for seq,page,old,new,language in conn.execute('select seq,page,previous,edited,language_pair from '+table+' where book=?',(book,)).fetchall():
            src,dst=language.split('-')
            if src==source and (target is None or target==dst):
                conn.execute('delete from '+table+' where seq=?',(seq,));continue
            if page<0:continue
            meta=dict(source_language=src,target_language=dst)
            values=[]
            for raw in (old,new):
                value=json.loads(raw);cards=value.get('cards') if isinstance(value,dict) else value
                def prune(card):
                    data=bank(sync(card,meta,legacy=True),meta);remove_data(data,source,target)
                    updated=show(card,data,meta);card.clear();card.update(updated)
                    for child in card.get('mergedCards',[]):prune(child)
                for card in cards:prune(card)
                values.append(json.dumps(value))
            conn.execute('update '+table+' set previous=?,edited=? where seq=?',(*values,seq))
def change_book(app, conn, book, args):
    """Use the same file/conflict checks for manual changes and OCR language selection."""
    if 'language_revision' in args and args['language_revision'] != get(conn,book)['language_revision']:
        raise ValueError('다른 창에서 언어 설정이 변경되었습니다. 다시 열어 주세요.')
    storage = app.card_storage()
    storage.check_write(conn, book, storage.location(conn, book))
    result = change(conn,book,args)
    app._box_module.cleanup(conn,book)
    return result


def _merge_source(destination, incoming):
    # A previous language switch may have left an empty or partially filled destination.
    for field, value in incoming.items():
        if field not in destination or destination[field] == '':
            destination[field] = value
        elif isinstance(value,dict) and isinstance(destination[field],dict):
            _merge_source(destination[field],value)
        elif value != '' and destination[field] != value:
            raise ValueError('교체할 언어에 서로 다른 내용이 있습니다. 기존 자료를 보호하기 위해 변경하지 않았습니다.')


def _rename_card(card, current, selected, old, new):
    # Read top-level fields with the old code before projecting the new code.
    data = bank(card,current)
    if old in data:
        entry = data.pop(old)
        if new == 'en':
            for text in entry.get('translations',{}).values():
                if 'reading' in text:
                    text['reading'] = ''
        _merge_source(data.setdefault(new,{}),entry)
    updated = show(card,data,selected)
    if isinstance(card.get('mergedCards'),list):
        updated['mergedCards'] = [_rename_card(child,current,selected,old,new) for child in card['mergedCards']]
    validate(updated)
    return updated


def rename_source(conn, book, current, old, new):
    catalog = copy.deepcopy(current['language_catalog'])
    if old not in catalog or old == new:
        raise ValueError('교체할 원문 언어를 확인해 주세요.')
    for pid, in conn.execute('select id from translation_proposals where book=?',(book,)).fetchall():
        if proposal_pair(conn,pid)['source_language'] in (old,new):
            raise ValueError('대기 중인 번역안 검토를 마친 뒤 원문 언어를 교체해 주세요.')
    languages = catalog.pop(old)
    catalog[new] = list(dict.fromkeys([*catalog.get(new,[]),*languages]))
    next_meta = put(conn,book,new,current['target_language'],catalog)

    def convert(cards, context, selected):
        return [_rename_card(card,context,selected,old,new) for card in cards]

    for page, body in conn.execute('select page,body from cards where book=?',(book,)).fetchall():
        try:
            cards = convert(json.loads(body),current,next_meta)
        except ValueError as error:
            raise ValueError(f'{page+1}페이지 · {error}') from error
        conn.execute('update cards set body=? where book=? and page=?',(json.dumps(cards,ensure_ascii=False),book,page))
    # Old snapshots must not recreate the retired source on undo or redo.
    history_init(conn)
    for table in ('edit_history','redo_history'):
        rows=conn.execute(f'select seq,previous,edited,language_pair from {table} where book=? and page>=0',(book,)).fetchall()
        for seq, previous, edited, language in rows:
            src,dst=language.split('-')
            context=dict(source_language=src,target_language=dst)
            selected=dict(source_language=new if src==old else src,target_language=dst)
            snapshots=[]
            for raw in (previous,edited):
                value=json.loads(raw)
                if isinstance(value,dict):
                    value['cards']=convert(value['cards'],context,selected)
                else:
                    value=convert(value,context,selected)
                snapshots.append(json.dumps(value,ensure_ascii=False))
            conn.execute(f'update {table} set previous=?,edited=?,language_pair=? where seq=?',(*snapshots,key(selected),seq))
    return counts(conn,book)


def change(conn,book,args):
    current=get(conn,book);action=args.get('action','select')
    source=code(args.get('source_language',current['source_language']));target=code(args.get('target_language',current['target_language']))
    if action=='rename_source':
        return rename_source(conn,book,current,code(args.get('from_source',current['source_language'])),registered_code(source))
    catalog=copy.deepcopy(current['language_catalog'])
    if action not in ('select','delete_source','delete_target'):raise ValueError('언어 관리 작업을 확인해 주세요.')
    if action=='select':source=registered_code(source);target=registered_code(target)
    removed_source=source;removed_target=target if action=='delete_target' else None
    if action=='delete_source':catalog.pop(source,None)
    elif action=='delete_target' and source in catalog:catalog[source]=[t for t in catalog[source] if t!=target]
    if action!='select':
        purge_history(conn,book,removed_source,removed_target)
        source=current['source_language'];target=current['target_language']
        if source not in catalog:source=next(iter(catalog),source)
        if target not in catalog.get(source,[]):target=next(iter(catalog.get(source,[])),'ko' if source!='ko' else 'en')
    next_meta=put(conn,book,source,target,catalog)
    def update_card(card):
        data=bank(card,current)
        if action!='select':remove_data(data,removed_source,removed_target)
        elif source not in data and args.get('copy_original'):
            data[source]=dict(original=card.get('original',''),translations={})
        result=show(card,data,next_meta)
        if isinstance(card.get('mergedCards'),list):result['mergedCards']=[update_card(c) for c in card['mergedCards']]
        validate(result)
        return result
    for page,body in conn.execute('select page,body from cards where book=?',(book,)).fetchall():
        updated=[update_card(card) for card in json.loads(body)]
        conn.execute('update cards set body=? where book=? and page=?',(json.dumps(updated,ensure_ascii=False),book,page))
    return counts(conn,book)
def proposal_init(conn):
    conn.execute('create table if not exists translation_proposal_languages(id text primary key,source text not null,target text not null)')
    conn.execute('create trigger if not exists translation_language_removed after delete on translation_proposals begin delete from translation_proposal_languages where id=old.id; end')
def proposal_pair(conn,pid):
    proposal_init(conn)
    row=conn.execute('select source,target from translation_proposal_languages where id=?',(pid,)).fetchone()
    return dict(source_language=row[0],target_language=row[1]) if row else dict(source_language='ja',target_language='ko')
