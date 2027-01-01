"""Balloon display preferences, embedded in .mscd separately from card text."""
import json
import hashlib
import math
import re
import unicodedata
from pathlib import Path

DEFAULT_STYLE = dict(field='translation', direction="horizontal-tb", text_align="center", horizontal_short_adjustments=True, layout="expand", font_size=24, font="Source Han Sans KR", opacity=0.75, white_background=False, background_color="#ffffff", outline_width=20, outline_match_background=False, letter_spacing=0, word_spacing_vertical=-0.25, line_spacing=1.25, width_scale=1, height_scale=1)
LAYOUT_RULE_DEFAULTS = {'layout_bind_single': True, 'layout_avoid_orphans': True, 'layout_box_ratio': True, 'horizontal_diamond': True, 'horizontal_merge_short': True, 'horizontal_lift_pairs': True, 'vertical_taper': True, 'vertical_short_start': True}
LAYOUT_RULE_DEFAULTS['layout_avoid_overlap'] = True
DEFAULT_STYLE.update(LAYOUT_RULE_DEFAULTS)
ARRANGEMENT_DEFAULTS = {key:DEFAULT_STYLE[key] for key in (*LAYOUT_RULE_DEFAULTS, 'direction', 'text_align', 'horizontal_short_adjustments', 'width_scale', 'height_scale', 'letter_spacing', 'word_spacing_vertical', 'line_spacing')}
MODES = ("all", "custom", "none")

def initialize(conn):
    conn.execute('CREATE TABLE IF NOT EXISTS box_translation_book_styles(book TEXT PRIMARY KEY,body TEXT NOT NULL)')
    conn.execute('CREATE TRIGGER IF NOT EXISTS box_translation_base_deleted AFTER DELETE ON books BEGIN DELETE FROM box_translation_book_styles WHERE book=OLD.id; END')
    conn.execute("CREATE TABLE IF NOT EXISTS box_translation_card_styles(book TEXT,card TEXT,body TEXT NOT NULL,PRIMARY KEY(book,card))")
    conn.execute("CREATE TRIGGER IF NOT EXISTS box_translation_card_styles_deleted AFTER DELETE ON books BEGIN DELETE FROM box_translation_card_styles WHERE book=OLD.id; END")
    conn.execute("CREATE TABLE IF NOT EXISTS box_translation_opacities(book TEXT,card TEXT,opacity REAL NOT NULL,PRIMARY KEY(book,card))")
    conn.execute("CREATE TRIGGER IF NOT EXISTS box_translation_opacities_deleted AFTER DELETE ON books BEGIN DELETE FROM box_translation_opacities WHERE book=OLD.id; END")
    conn.execute("CREATE TABLE IF NOT EXISTS box_translation_directions(book TEXT,card TEXT,direction TEXT NOT NULL,PRIMARY KEY(book,card))")
    conn.execute("CREATE TRIGGER IF NOT EXISTS box_translation_directions_deleted AFTER DELETE ON books BEGIN DELETE FROM box_translation_directions WHERE book=OLD.id; END")
    conn.execute("CREATE TABLE IF NOT EXISTS box_translation_imports(book TEXT PRIMARY KEY, digest TEXT NOT NULL)")
    conn.execute("CREATE TRIGGER IF NOT EXISTS box_translation_import_deleted AFTER DELETE ON books BEGIN DELETE FROM box_translation_imports WHERE book=OLD.id; END")
    conn.execute("CREATE TABLE IF NOT EXISTS box_translation_style(id INTEGER PRIMARY KEY CHECK(id=1), body TEXT NOT NULL)")
    conn.execute("CREATE TABLE IF NOT EXISTS box_translation_books(book TEXT PRIMARY KEY, mode TEXT NOT NULL, custom_base INTEGER NOT NULL, has_custom INTEGER NOT NULL)")
    conn.execute("CREATE TABLE IF NOT EXISTS box_translation_cards(book TEXT NOT NULL, card TEXT NOT NULL, visible INTEGER NOT NULL, PRIMARY KEY(book,card))")
    conn.execute("CREATE TRIGGER IF NOT EXISTS box_translation_book_deleted AFTER DELETE ON books BEGIN DELETE FROM box_translation_cards WHERE book=OLD.id; DELETE FROM box_translation_books WHERE book=OLD.id; END")

def style_checked(value):
    if not isinstance(value, dict): raise ValueError("표시 설정 형식이 올바르지 않습니다.")
    result = dict(DEFAULT_STYLE)
    result.update({k:v for k,v in value.items() if k in result})
    if result['field'] not in ('original','reading','translation'): raise ValueError('표시할 언어 항목을 확인해 주세요.')
    if result['direction'] not in ('vertical-rl','vertical-lr','horizontal-tb') or result['layout'] not in ('expand','inside'):
        raise ValueError("글자 방향 또는 배치 방식을 확인해 주세요.")
    if type(result['horizontal_short_adjustments']) is not bool:raise ValueError('짧은 줄 배열 보정 설정을 확인해 주세요.')
    if any(type(result[key]) is not bool for key in LAYOUT_RULE_DEFAULTS):raise ValueError('배열 보정 규칙의 체크 상태를 확인해 주세요.')
    if result['text_align'] not in ('left','center','right'):raise ValueError('자막 정렬을 확인해 주세요.')
    if result['font'] not in ('Source Han Sans KR','Malgun Gothic','Noto Sans KR','Batang'): raise ValueError("지원하지 않는 글꼴입니다.")
    if type(result['outline_match_background']) is not bool:raise ValueError('윤곽선 색 연결 설정을 확인해 주세요.')
    if type(result['white_background']) is not bool: raise ValueError('박스 가리기 설정을 확인해 주세요.')
    if not isinstance(result['background_color'],str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',result['background_color']):raise ValueError('카드 박스 색을 확인해 주세요.')
    result['background_color']=result['background_color'].lower()
    for key,lo,hi in [('font_size',8,96),('opacity',0,1),('outline_width',0,60),('letter_spacing',-0.1,1),('word_spacing_vertical',-0.4,1),('line_spacing',1,3),('width_scale',0.25,4),('height_scale',0.25,4)]:
        n=result[key]
        if isinstance(n,bool) or not isinstance(n,(int,float)) or not lo<=n<=hi: raise ValueError("글자 크기·배경 농도 범위를 확인해 주세요.")
    result.update(layout_bind_single=True,layout_avoid_orphans=True)
    return result

def card_style_checked(custom):
    checked=style_checked(custom)
    result={k:checked[k] for k in custom if k in DEFAULT_STYLE}
    for key in ('offset_x','offset_y'):
        if key in custom:
            value=custom[key]
            if type(value) not in (int,float) or not math.isfinite(value) or not -10<=value<=10: raise ValueError('자막 위치 범위를 확인해 주세요.')
            result[key]=value
    manual=custom.get('manual_layout')
    if manual is not None:
        if not isinstance(manual,dict) or manual.get('field') not in ('original','reading','translation') or not isinstance(manual.get('source'),str):
            raise ValueError('수동 줄 배치 형식을 확인해 주세요.')
        if 'text' in manual:
            text=manual['text'];source=manual['source']
            if not isinstance(text,str) or len(text)>len(source)*2+1000 or re.sub(r'\s','',text)!=re.sub(r'\s','',source):
                raise ValueError('줄바꿈 편집에서는 글자 내용은 유지해 주세요.')
            result['manual_layout']=dict(field=manual['field'],source=source,text=text)
        else:
            breaks=manual.get('breaks')
            count=len(manual['source'].split())
            if not isinstance(breaks,list) or len(breaks)>1000 or any(type(n) is not int or not 0<n<count for n in breaks) or breaks!=sorted(set(breaks)):
                raise ValueError('수동 줄바꿈 위치를 확인해 주세요.')
            result['manual_layout']=dict(field=manual['field'],source=manual['source'],breaks=breaks)

    return result


def current_card(conn,book,cid):
    for (body,) in conn.execute('SELECT body FROM cards WHERE book=?',(book,)):
        for card in json.loads(body):
            if card.get('id')==cid:return card
    return None


def discard_stale_layout(custom,card):
    manual=custom.get('manual_layout')
    if manual and (not card or card.get(manual['field'],'')!=manual['source']):
        values=[]
        for entry in (card or {}).get('language_data',{}).values():
            values.append(entry.get(manual['field']))
            values.extend(value.get(manual['field']) for value in entry.get('translations',{}).values())
        if manual['source'] not in values:
            custom=dict(custom);custom.pop('manual_layout',None)
    return custom


def card_ids(conn,book):
    return {c['id'] for (body,) in conn.execute('SELECT body FROM cards WHERE book=?',(book,)) for c in json.loads(body) if isinstance(c.get('id'),str)}

def cleanup(conn,book=None):
    initialize(conn)
    conn.execute('DELETE FROM box_translation_imports WHERE book NOT IN (SELECT id FROM books)')
    ids = {r[0] for r in conn.execute('SELECT book FROM box_translation_books UNION SELECT book FROM box_translation_cards UNION SELECT book FROM box_translation_directions UNION SELECT book FROM box_translation_opacities UNION SELECT book FROM box_translation_card_styles UNION SELECT book FROM box_translation_book_styles')} if book is None else {book}
    for bid in ids:
        source=conn.execute('SELECT source FROM books WHERE id=?',(bid,)).fetchone()
        if not source or not Path(source[0]).exists():
            conn.execute('DELETE FROM box_translation_book_styles WHERE book=?',(bid,))
            conn.execute('DELETE FROM box_translation_card_styles WHERE book=?',(bid,))
            conn.execute('DELETE FROM box_translation_opacities WHERE book=?',(bid,))
            conn.execute('DELETE FROM box_translation_directions WHERE book=?',(bid,))
            conn.execute('DELETE FROM box_translation_cards WHERE book=?',(bid,))
            conn.execute('DELETE FROM box_translation_books WHERE book=?',(bid,))
            continue
        # Decode each page once, instead of scanning all pages for every style.
        by_id={card['id']:card for (body,) in conn.execute('SELECT body FROM cards WHERE book=?',(bid,)) for card in json.loads(body) if isinstance(card.get('id'),str)}
        valid=set(by_id)
        stale_styles=[(bid,cid) for (cid,) in conn.execute('SELECT card FROM box_translation_card_styles WHERE book=?',(bid,)) if cid not in valid]
        conn.executemany('DELETE FROM box_translation_card_styles WHERE book=? AND card=?',stale_styles)
        for cid,body in conn.execute('SELECT card,body FROM box_translation_card_styles WHERE book=?',(bid,)).fetchall():
            custom=json.loads(body);clean=discard_stale_layout(custom,by_id.get(cid))
            if clean!=custom:conn.execute('UPDATE box_translation_card_styles SET body=? WHERE book=? AND card=?',(json.dumps(clean),bid,cid))
        stale_opacities=[(bid,cid) for (cid,) in conn.execute('SELECT card FROM box_translation_opacities WHERE book=?',(bid,)) if cid not in valid]
        conn.executemany('DELETE FROM box_translation_opacities WHERE book=? AND card=?',stale_opacities)
        stale_directions=[(bid,cid) for (cid,) in conn.execute('SELECT card FROM box_translation_directions WHERE book=?',(bid,)) if cid not in valid]
        conn.executemany('DELETE FROM box_translation_directions WHERE book=? AND card=?',stale_directions)
        stale=[(bid,cid) for (cid,) in conn.execute('SELECT card FROM box_translation_cards WHERE book=?',(bid,)) if cid not in valid]
        conn.executemany('DELETE FROM box_translation_cards WHERE book=? AND card=?',stale)
        if not valid:
            conn.execute('DELETE FROM box_translation_books WHERE book=?',(bid,))

def book_style(conn,book):
    row=conn.execute('SELECT body FROM box_translation_style WHERE id=1').fetchone()
    style=style_checked(json.loads(row[0])) if row else dict(DEFAULT_STYLE)
    base=conn.execute('SELECT body FROM box_translation_book_styles WHERE book=?',(book,)).fetchone()
    if base:style=style_checked(dict(style,**json.loads(base[0])))
    return style


def checked_ai_sizes(value):
    if (not isinstance(value,dict) or set(value)-{'font'}!={'base','minimum'}
            or any(type(value[k]) is not int for k in ('base','minimum'))
            or not 8<=value['minimum']<=value['base']<=96):
        raise ValueError('글자 크기는 8~96 사이의 정수로, 최소 크기는 기본 크기 이하로 설정해 주세요.')
    if 'font' in value:
        style_checked({'font':value['font']})
    return value


def initial_font_size(card, style, floor=17):
    """Estimate the wrapped text in the same 1000-wide coordinates as the reader."""
    box=card.get('bbox')
    iw=card.get('iw')
    if not isinstance(box,list) or len(box)!=4 or not all(type(n) in (int,float) and math.isfinite(n) and n>0 for n in [iw,*box[2:]]):
        return None
    text=card.get('translation','')
    if not text.strip():
        return None
    size=style['font_size']
    if size<=floor:
        return None
    # Allow a small overhang so short dialogue keeps its normal size.
    width=box[2]*1000/iw*1.12
    height=box[3]*1000/iw*1.12
    vertical=style['direction']!='horizontal-tb'
    if vertical:
        width,height=height,width
    spacing=style['letter_spacing']
    space=max(.05,.5+style['word_spacing_vertical']) if vertical else .25
    words=[sum((1 if vertical or unicodedata.east_asian_width(ch) in 'WF' else .55)+spacing for ch in word)-spacing for word in text.split()]
    def fits(font):
        line=0
        lines=1
        for word in words:
            if word*font>width:
                return False
            joined=line+space+2*spacing+word if line else word
            if joined*font>width:
                lines+=1
                line=word
            else:
                line=joined
        return (1+(lines-1)*style['line_spacing'])*font<=height
    if fits(size):
        return None
    return next((n for n in range(math.ceil(size)-1,floor,-1) if fits(n)),floor)


def fit_translation(conn,book,card):
    # Keep the estimate with the result so approving a shorter translation resets it.
    card.pop('translation_font_size',None)
    card.pop('translation_font_min',None)
    card.pop('translation_font',None)
    if not card.get('bbox') or not card.get('translation'):
        return
    cid=card['id']
    row=conn.execute('SELECT body FROM box_translation_card_styles WHERE book=? AND card=?',(book,cid)).fetchone()
    custom=json.loads(row[0]) if row else {}
    row=conn.execute("SELECT value FROM ui_settings WHERE key='ai_subtitle_sizes'").fetchone()
    sizes=checked_ai_sizes(json.loads(row[0])) if row else None
    if sizes and 'font' in sizes and 'font' not in custom:
        card['translation_font']=sizes['font']
    if 'font_size' in custom or custom.get('manual_layout',{}).get('source')==card['translation']:
        return
    style=book_style(conn,book)
    direction=conn.execute('SELECT direction FROM box_translation_directions WHERE book=? AND card=?',(book,cid)).fetchone()
    if direction:
        style['direction']=direction[0]
    if sizes:
        style['font_size']=sizes['base']
        card['translation_font_min']=sizes['minimum']
    size=initial_font_size(card,dict(style,**custom),sizes['minimum'] if sizes else 17)
    if size is not None:
        card['translation_font_size']=size
    elif sizes:
        card['translation_font_size']=sizes['base']


def get(conn,book=None):
    if book is None:initialize(conn)
    else:cleanup(conn,book)
    style=book_style(conn,book)
    state=conn.execute('SELECT mode,custom_base,has_custom FROM box_translation_books WHERE book=?',(book,)).fetchone()
    return dict(card_styles={cid:card_style_checked(json.loads(body)) for cid,body in conn.execute('SELECT card,body FROM box_translation_card_styles WHERE book=?',(book,))}, opacities=dict(conn.execute('SELECT card,opacity FROM box_translation_opacities WHERE book=?',(book,))), directions=dict(conn.execute('SELECT card,direction FROM box_translation_directions WHERE book=?',(book,))), style=style, mode=state[0] if state else 'all', custom_base=bool(state[1]) if state else True,
                has_custom=bool(state[2]) if state else False,
                cards={cid:bool(v) for cid,v in conn.execute('SELECT card,visible FROM box_translation_cards WHERE book=?',(book,))})

def require_book(conn,book):
    row=conn.execute('SELECT source FROM books WHERE id=?',(book,)).fetchone()
    if not row or not Path(row[0]).exists(): raise ValueError('작품 경로를 찾을 수 없습니다.')

def set_state(conn,book,mode,base,custom):
    conn.execute('INSERT OR REPLACE INTO box_translation_books VALUES(?,?,?,?)',(book,mode,int(base),int(custom)))

def export_settings(conn):
    cleanup(conn)
    entries=[]
    for bid,source in conn.execute('SELECT s.id,s.source FROM books s WHERE s.id IN (SELECT book FROM box_translation_books UNION SELECT book FROM box_translation_directions UNION SELECT book FROM box_translation_opacities UNION SELECT book FROM box_translation_card_styles)'):
        value=get(conn,bid);value.pop('style')
        entries.append(dict(book=bid,source=source,**value))
    return dict(format='manga-study-card-box-display',version=1,style=get(conn)['style'],books=entries)

def import_settings(conn,payload):
    if not isinstance(payload,dict) or payload.get('format')!='manga-study-card-box-display' or payload.get('version')!=1:
        raise ValueError('지원하는 자막 표시 설정 파일이 아닙니다.')
    style=style_checked(payload.get('style',{})); entries=payload.get('books')
    if not isinstance(entries,list) or len(entries)>10000: raise ValueError('작품 설정 목록을 확인해 주세요.')
    existing=dict(conn.execute('SELECT id,source FROM books')); prepared=[];skipped=0;seen=set()
    for value in entries:
        if not isinstance(value,dict) or value.get('mode') not in MODES or type(value.get('custom_base')) is not bool or type(value.get('has_custom')) is not bool:
            raise ValueError('작품 표시 설정 형식이 올바르지 않습니다.')
        cards=value.get('cards')
        if not isinstance(cards,dict) or len(cards)>100000 or any(not isinstance(k,str) or type(v) is not bool for k,v in cards.items()): raise ValueError('카드 표시 설정을 확인해 주세요.')
        styles=value.get('card_styles',{})
        if not isinstance(styles,dict) or len(styles)>100000: raise ValueError('개별 자막 설정을 확인해 주세요.')
        for cid,custom in styles.items():
            if not isinstance(cid,str): raise ValueError('카드 ID를 확인해 주세요.')
            card_style_checked(custom)
        opacities=value.get('opacities',{})
        if not isinstance(opacities,dict) or len(opacities)>100000 or any(not isinstance(k,str) or type(v) not in (int,float) or not 0<=v<=1 for k,v in opacities.items()): raise ValueError('개별 불투명도를 확인해 주세요.')
        directions=value.get('directions',{})
        if not isinstance(directions,dict) or len(directions)>100000 or any(not isinstance(k,str) or v not in ('vertical-rl','vertical-lr','horizontal-tb') for k,v in directions.items()): raise ValueError('개별 읽기 방향을 확인해 주세요.')
        bid=value.get('book')
        if not isinstance(bid,str): raise ValueError('작품 ID를 확인해 주세요.')
        if bid not in existing:
            matches=[k for k,v in existing.items() if v==value.get('source')]
            bid=matches[0] if len(matches)==1 else None
        if bid is None or not Path(existing[bid]).exists(): skipped+=1;continue
        if bid in seen: raise ValueError('중복된 작품 설정입니다.')
        seen.add(bid);valid=card_ids(conn,bid)
        prepared.append((bid,value,{cid:v for cid,v in cards.items() if cid in valid}))
    # Validation completes before any stored settings are replaced.
    conn.execute('INSERT OR REPLACE INTO box_translation_style VALUES(1,?)',(json.dumps(style),))
    for bid,value,cards in prepared:
        conn.execute('DELETE FROM box_translation_directions WHERE book=?',(bid,))
        valid=card_ids(conn,bid)
        conn.executemany('INSERT INTO box_translation_directions VALUES(?,?,?)',[(bid,cid,d) for cid,d in value.get('directions',{}).items() if cid in valid])
        conn.execute('DELETE FROM box_translation_opacities WHERE book=?',(bid,))
        conn.executemany('INSERT INTO box_translation_opacities VALUES(?,?,?)',[(bid,cid,v) for cid,v in value.get('opacities',{}).items() if cid in valid])
        conn.execute('DELETE FROM box_translation_card_styles WHERE book=?',(bid,))
        conn.executemany('INSERT INTO box_translation_card_styles VALUES(?,?,?)',[(bid,cid,json.dumps(discard_stale_layout(card_style_checked(custom),current_card(conn,bid,cid)))) for cid,custom in value.get('card_styles',{}).items() if cid in valid])
        set_state(conn,bid,value['mode'],value['custom_base'],value['has_custom'])
        conn.execute('DELETE FROM box_translation_cards WHERE book=?',(bid,))
        conn.executemany('INSERT INTO box_translation_cards VALUES(?,?,?)',[(bid,cid,int(v)) for cid,v in cards.items() if v!=value['custom_base']])
    for bid,_,_ in prepared:cleanup(conn,bid)
    return dict(imported=len(prepared),skipped=skipped)

def edit_targets(conn,book,args):
    require_book(conn,book)
    rows={page:json.loads(body) for page,body in conn.execute('SELECT page,body FROM cards WHERE book=?',(book,))}
    all_cards={card['id']:card for cards in rows.values() for card in cards}
    scope=args.get('scope','cards')
    if scope=='book':return all_cards
    if scope=='pages':
        pages=args.get('pages')
        if not isinstance(pages,list) or not pages or any(type(page) is not int or page<0 for page in pages):raise ValueError('적용할 페이지를 확인해 주세요.')
        return {card['id']:card for page in set(pages) for card in rows.get(page,[])}
    if scope!='cards':raise ValueError('적용 범위를 확인해 주세요.')
    ids=args.get('cards')
    if not isinstance(ids,list) or not ids or any(not isinstance(cid,str) or cid not in all_cards for cid in ids):raise ValueError('자막을 먼저 선택해 주세요.')
    return {cid:all_cards[cid] for cid in set(ids)}


def edit_styles(conn,book,args):
    targets=edit_targets(conn,book,args)
    if args.get('reset_layout') is True:
        for cid in targets:
            row=conn.execute('SELECT body FROM box_translation_card_styles WHERE book=? AND card=?',(book,cid)).fetchone()
            custom=json.loads(row[0]) if row else {}
            for key in ('manual_layout','offset_x','offset_y'):custom.pop(key,None)
            custom.update(ARRANGEMENT_DEFAULTS)
            conn.execute('INSERT OR REPLACE INTO box_translation_card_styles VALUES(?,?,?)',(book,cid,json.dumps(custom)))
            conn.execute('DELETE FROM box_translation_directions WHERE book=? AND card=?',(book,cid))
        return
    if args.get('reset') is True:
        for table in ('box_translation_card_styles','box_translation_directions','box_translation_opacities'):
            conn.executemany('DELETE FROM '+table+' WHERE book=? AND card=?',[(book,cid) for cid in targets])
        baseline={k:v for k,v in DEFAULT_STYLE.items() if k not in ('field','layout')}
        conn.executemany('INSERT INTO box_translation_card_styles VALUES(?,?,?)',[(book,cid,json.dumps(baseline)) for cid in targets])
        return
    patch=args.get('patch',{})
    allowed=set(DEFAULT_STYLE)-{'field','layout'}
    if not isinstance(patch,dict) or not patch or any(key not in allowed for key in patch):raise ValueError('적용할 자막 서식을 확인해 주세요.')
    style_checked(patch)
    prepared=[]
    for cid,card in targets.items():
        row=conn.execute('SELECT body FROM box_translation_card_styles WHERE book=? AND card=?',(book,cid)).fetchone()
        custom=json.loads(row[0]) if row else {}
        custom.update(patch)
        custom=discard_stale_layout(card_style_checked(custom),card)
        prepared.append((book,cid,json.dumps(custom)))
    conn.executemany('INSERT OR REPLACE INTO box_translation_card_styles VALUES(?,?,?)',prepared)
    if 'direction' in patch:conn.executemany('DELETE FROM box_translation_directions WHERE book=? AND card=?',[(book,cid) for cid in targets])


def edit_positions(conn,book,args):
    require_book(conn,book)
    positions=args.get('positions')
    if not isinstance(positions,list) or not positions or len(positions)>10000:raise ValueError('이동할 자막을 확인해 주세요.')
    valid=card_ids(conn,book);seen=set();prepared=[]
    for position in positions:
        if not isinstance(position,dict):raise ValueError('자막 위치 형식을 확인해 주세요.')
        cid=position.get('card')
        if not isinstance(cid,str) or cid not in valid or cid in seen:raise ValueError('이동할 자막을 찾을 수 없습니다.')
        seen.add(cid)
        if 'offset_x' not in position or 'offset_y' not in position:raise ValueError('자막 위치를 확인해 주세요.')
        row=conn.execute('SELECT body FROM box_translation_card_styles WHERE book=? AND card=?',(book,cid)).fetchone()
        custom=json.loads(row[0]) if row else {}
        custom.update(offset_x=position['offset_x'],offset_y=position['offset_y'])
        custom=card_style_checked(custom)
        prepared.append((book,cid,json.dumps(custom)))
    conn.executemany('INSERT OR REPLACE INTO box_translation_card_styles VALUES(?,?,?)',prepared)


def handle(conn,args):
    initialize(conn);book=args.get('book');action=args.get('action','get')
    if action=='export': return export_settings(conn)
    if action=='import': return import_settings(conn,args.get('payload'))
    state=get(conn,book)
    if action=='edit_styles':
        edit_styles(conn,book,args)
    elif action=='edit_positions':
        edit_positions(conn,book,args)
    elif action=='card_style':
        require_book(conn,book)
        cid=args.get('card');custom=args.get('style')
        if cid not in card_ids(conn,book): raise ValueError('카드를 찾을 수 없습니다.')
        custom=card_style_checked(custom)
        if custom.get('manual_layout') and discard_stale_layout(custom,current_card(conn,book,cid))!=custom: raise ValueError('카드 내용이 변경되었습니다. 자막 편집창을 다시 열어 주세요.')
        conn.execute('DELETE FROM box_translation_card_styles WHERE book=? AND card=?',(book,cid))
        if custom: conn.execute('INSERT INTO box_translation_card_styles VALUES(?,?,?)',(book,cid,json.dumps(custom)))
        conn.execute('DELETE FROM box_translation_directions WHERE book=? AND card=?',(book,cid))
    elif action=='opacity':
        require_book(conn,book)
        cid=args.get('card');opacity=args.get('opacity')
        if cid not in card_ids(conn,book): raise ValueError('카드를 찾을 수 없습니다.')
        if opacity is not None and (type(opacity) not in (int,float) or not 0<=opacity<=1): raise ValueError('불투명도를 확인해 주세요.')
        conn.execute('DELETE FROM box_translation_opacities WHERE book=? AND card=?',(book,cid))
        if opacity is not None: conn.execute('INSERT INTO box_translation_opacities VALUES(?,?,?)',(book,cid,opacity))
    elif action=='direction':
        require_book(conn,book)
        cid=args.get('card');direction=args.get('direction')
        if cid not in card_ids(conn,book): raise ValueError('카드를 찾을 수 없습니다.')
        if direction not in ('default','vertical-rl','vertical-lr','horizontal-tb'): raise ValueError('읽기 방향을 확인해 주세요.')
        conn.execute('DELETE FROM box_translation_directions WHERE book=? AND card=?',(book,cid))
        if direction!='default': conn.execute('INSERT INTO box_translation_directions VALUES(?,?,?)',(book,cid,direction))
    elif action=='style':
        patch=args.get('style')
        if not isinstance(patch,dict):raise ValueError('표시 설정을 확인해 주세요.')
        row=conn.execute('SELECT body FROM box_translation_style WHERE id=1').fetchone()
        style=style_checked(dict(json.loads(row[0]) if row else DEFAULT_STYLE,**patch))
        conn.execute('INSERT OR REPLACE INTO box_translation_style VALUES(1,?)',(json.dumps(style),))
        for bid,body in conn.execute('SELECT book,body FROM box_translation_book_styles').fetchall():
            base=json.loads(body)
            for key in patch:base.pop(key,None)
            conn.execute('UPDATE box_translation_book_styles SET body=? WHERE book=?',(json.dumps(base),bid))
    elif action in ('mode','toggle','visibility','reset'):
        require_book(conn,book)
        if action=='mode':
            mode=args.get('mode')
            if mode not in MODES: raise ValueError('표시 모드를 확인해 주세요.')
            set_state(conn,book,mode,state['custom_base'],state['has_custom'])
        elif action=='reset':
            conn.execute('DELETE FROM box_translation_cards WHERE book=?',(book,))
            conn.execute('DELETE FROM box_translation_books WHERE book=?',(book,))
        else:
            ids=args.get('cards') if action=='visibility' else [args.get('card')]
            valid=card_ids(conn,book)
            if not isinstance(ids,list) or not ids or any(not isinstance(cid,str) or cid not in valid for cid in ids):raise ValueError('자막을 먼저 선택해 주세요.')
            ids=list(dict.fromkeys(ids))
            if action=='visibility' and type(args.get('visible')) is not bool:raise ValueError('자막 표시 상태를 확인해 주세요.')
            if state['mode']!='custom' and state['has_custom'] and args.get('confirm_reset') is not True:
                return dict(needs_confirmation=True,state=state)
            base=state['custom_base']
            if state['mode']!='custom':
                base=state['mode']=='all'
                conn.execute('DELETE FROM box_translation_cards WHERE book=?',(book,))
            set_state(conn,book,'custom',base,True)
            for cid in ids:
                current=state['cards'].get(cid,base) if state['mode']=='custom' else base
                visible=args['visible'] if action=='visibility' else not current
                conn.execute('DELETE FROM box_translation_cards WHERE book=? AND card=?',(book,cid))
                if visible!=base:conn.execute('INSERT INTO box_translation_cards VALUES(?,?,?)',(book,cid,int(visible)))
    elif action!='get': raise ValueError('알 수 없는 표시 설정 요청입니다.')
    return get(conn,book)


def autoload(conn, book, path):
    """Import a companion once per content revision, preserving later local edits."""
    initialize(conn)
    path = Path(path)
    if not path.is_file():
        return False
    if path.stat().st_size > 10 * 1024 * 1024:
        raise ValueError('표시 설정 파일은 10MB 이하만 불러올 수 있습니다.')
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    previous = conn.execute('SELECT digest FROM box_translation_imports WHERE book=?',(book,)).fetchone()
    if previous and previous[0] == digest:
        return False
    payload = json.loads(raw.decode('utf-8-sig'))
    if not isinstance(payload,dict) or not isinstance(payload.get('books'),list):
        raise ValueError('표시 설정 파일 형식이 올바르지 않습니다.')
    entries = [entry for entry in payload['books'] if isinstance(entry,dict) and entry.get('book') == book]
    if len(entries) != 1:
        raise ValueError('카드와 표시 설정의 작품 ID가 일치하지 않습니다.')
    payload = dict(payload,books=entries)
    imported = import_settings(conn,payload)
    if imported['imported'] != 1:
        return False
    conn.execute('INSERT OR REPLACE INTO box_translation_imports VALUES(?,?)',(book,digest))
    return True


def embedded(conn,book):
    return dict(version=1,defaults_version=1,**get(conn,book))


def embedded_digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode('utf-8')).hexdigest()


def import_embedded(conn,book,value):
    """A book's defaults never overwrite the defaults of other books."""
    initialize(conn);require_book(conn,book)
    if not isinstance(value,dict) or value.get('version')!=1:raise ValueError('자막 설정 버전을 확인해 주세요.')
    source=conn.execute('SELECT source FROM books WHERE id=?',(book,)).fetchone()[0]
    style=style_checked(value.get('style',{}))
    old=conn.execute('SELECT body FROM box_translation_style WHERE id=1').fetchone()
    entry={k:v for k,v in value.items() if k not in ('version','defaults_version','style')}
    result=import_settings(conn,dict(format='manga-study-card-box-display',version=1,style=style,books=[dict(entry,book=book,source=source)]))
    if old:conn.execute('INSERT OR REPLACE INTO box_translation_style VALUES(1,?)',(old[0],))
    else:conn.execute('DELETE FROM box_translation_style WHERE id=1')
    conn.execute('INSERT OR REPLACE INTO box_translation_book_styles VALUES(?,?)',(book,json.dumps(style)))
    conn.execute('INSERT OR REPLACE INTO box_translation_imports VALUES(?,?)',(book,embedded_digest(value)))
    return result


def autoload_card(conn,book,path,payload=None):
    path=Path(path)
    if payload is None:
        if not path.is_file():return False
        payload=json.loads(path.read_text('utf-8-sig'))
    if payload.get('book_id')!=book:raise ValueError('카드 파일의 작품 ID가 일치하지 않습니다.')
    value=payload.get('balloon_display')
    if value is None:return False
    initialize(conn)
    old=conn.execute('SELECT digest FROM box_translation_imports WHERE book=?',(book,)).fetchone()
    if old and old[0]==embedded_digest(value):return False
    import_embedded(conn,book,value)
    return True
