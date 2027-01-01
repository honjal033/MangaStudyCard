"""One selected image and one request using the saved AI engine."""
import json
from features.translation.providers.cli_names import CLI_NAMES
import math
import secrets


def defaults(app, *, save=None):
    with app.closing(app.db()) as conn, conn:
        conn.execute('create table if not exists ui_settings(key text primary key,value text not null)')
        row=conn.execute("select value from ui_settings where key='ai_work_options'").fetchone()
        work=json.loads(row[0]) if row else {}
        if save is not None:
            provider = save.get('provider')
            app.api_translation_settings(provider)
            reading = save.get('make_reading', True)
            if type(reading) is not bool:
                raise ValueError('음역 생성 옵션을 확인해 주세요.')
            value = dict(provider=provider,make_reading=reading)
            conn.execute('insert or replace into ui_settings values(?,?)',('card_api_defaults',json.dumps(value)))
            if work.get('engine')=='xai':
                work.update(provider=provider,api_model=save.get('model',''))
                from features.ai_tasks.preferences import checked
                conn.execute("update ui_settings set value=? where key='ai_work_options'",(json.dumps(checked(work)),))
        else:
            row = conn.execute("select value from ui_settings where key='card_api_defaults'").fetchone()
            value = json.loads(row[0]) if row else None
    if work.get('engine')=='cli' and save is None:
        cli=work['cli']
        return dict(provider=cli,model=CLI_NAMES[cli],
                    make_reading=work['reading'],grok_executable=work['grok_path'] if cli=='grok' else '')
    if work.get('engine')=='xai':
        value=dict(provider=work['provider'],make_reading=(value or {}).get('make_reading',True))
    if not value:
        provider = 'openai' if app.api_translation_settings('openai').public()['key_saved'] else 'xai'
        value = dict(provider=provider,make_reading=True)
    setting = app.api_translation_settings(value['provider']).public()
    model=(work.get('api_model') if work.get('engine')=='xai' else '') or setting['model']
    return dict(value,model=model,key_saved=setting['key_saved'])


def target(app, conn, args, refs, fields):
    page = args['page']
    if type(page) is not int or not 0 <= page < len(refs) or args.get('ref') != refs[page]:
        raise ValueError('페이지가 변경되었습니다. 영역을 다시 지정해 주세요.')
    row = conn.execute('select body from cards where book=? and page=?',(args['book'],page)).fetchone()
    cards = json.loads(row[0]) if row else []
    card_id = args.get('card')
    card = {}
    if card_id is not None:
        card = next((c for c in cards if c['id'] == card_id),None)
        if not card:
            raise ValueError('판독할 카드를 찾을 수 없습니다.')
        # A box moved in another window must not change what the user consented to send.
        current_box = {key:card.get(key) for key in ('bbox','iw','ih')} if card.get('bbox') else None
        if 'expected_box' in args and args['expected_box'] != current_box:
            raise ValueError('카드의 박스가 변경되었습니다. 영역을 확인하고 다시 실행해 주세요.')
    # An existing box uses its own saved coordinate system. New boxes use the displayed page.
    data = card if card.get('bbox') else args
    bbox, iw, ih = data.get('bbox'), data.get('iw'), data.get('ih')
    if (not isinstance(bbox,list) or len(bbox) != 4
            or not all(type(n) in (int,float) and math.isfinite(n) for n in bbox+[iw,ih])
            or min(iw,ih) <= 0 or min(bbox) < 0 or min(bbox[2:]) < 3
            or bbox[0]+bbox[2] > iw+1 or bbox[1]+bbox[3] > ih+1):
        raise ValueError('판독할 박스를 페이지 안에 지정해 주세요.')
    if bbox[0]==bbox[1]==0 and bbox[2]>=iw and bbox[3]>=ih:
        raise ValueError('페이지 전체 대신 대사가 있는 부분만 지정해 주세요.')
    storage=app.card_storage()
    storage.check_write(conn,args['book'],storage.location(conn,args['book']))
    return dict(id=card_id or secrets.token_hex(16),page=page,new_card=card_id is None,
                original=card.get('original',''),original_ocr=card.get('original_ocr',''),
                note=card.get('note',''),previous_reading=card.get('reading',''),
                before={k:card.get(k,'') for k in fields},
                previous_box={k:card.get(k,'') for k in ('bbox','iw','ih')},
                region=dict(ref=refs[page],bbox=bbox,iw=iw,ih=ih),
                auto_apply=not any(card.get(k,'').strip() for k in ('original',*fields)))


def append_card(app, conn, book, target, result):
    """Commit the whole new card in one undoable edit, never a blank placeholder."""
    page = target['page']
    row = conn.execute('select body from cards where book=? and page=?',(book,page)).fetchone()
    previous = json.loads(row[0]) if row else []
    if any(c['id']==target['id'] for c in previous):
        raise ValueError('이미 추가된 카드입니다.')
    order = max((c.get('order',c.get('rank',0)) for c in previous),default=-1)+1
    region = target['region']
    card = app.OCR.new_card(result['original'],region['bbox'],region['iw'],region['ih'],order)
    if not card or not result.get('translation','').strip():
        raise ValueError('원문과 번역을 확인할 수 없어 카드를 만들지 않았습니다.')
    card.update(id=target['id'],translation=result['translation'],reading=result.get('reading',''),
                note=result.get('note',''),original_ocr=result.get('original_ocr',result['original']))
    storage=app.card_storage()
    storage.check_write(conn,book,storage.location(conn,book))
    app._box_module.fit_translation(conn,book,card)
    app.OCR.save_cards(conn,book,page,previous,[*previous,card])
