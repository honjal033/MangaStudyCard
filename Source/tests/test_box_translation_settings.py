from support import SOURCE, create_test_app
import ast,importlib.util,json,pathlib,sqlite3,tempfile,threading,types,urllib.request,urllib.error
from contextlib import ExitStack
from http.server import HTTPServer
ROOT=SOURCE
for name in ('reader.py','features/subtitles/settings.py'):ast.parse((ROOT/name).read_text('utf-8-sig'))
reader=create_test_app()
b=reader._box_module
with tempfile.TemporaryDirectory(prefix='msc_test_') as tmp, ExitStack() as cleanup:
    tmp=pathlib.Path(tmp);reader.DATA=tmp;reader.EXPORT=tmp/'study_card';reader.EXPORT.mkdir();reader.book_correction=lambda _:None
    reader.import_draft=lambda *args:None
    source=tmp/'manga';source.mkdir()
    conn=reader.db();cleanup.callback(conn.close);conn.isolation_level=None
    conn.executescript('''create table books(id text primary key,source text,refs text,page integer,mode text);
    create table cards(book text,page integer,body text,primary key(book,page));
    create table book_names(book text primary key,series text,volume text);
    create table book_authors(book text primary key,ja text,en text,ko text);
    create table edit_history(seq integer primary key,book text,page integer,previous text,edited text);
    create table redo_history(seq integer primary key,book text,page integer,previous text,edited text);
    create table translation_proposals(id text primary key,job text,book text,page integer,card text,original text,before_json text,after_json text,status text,engine text);
    create table reading_views(book text primary key,settings text);create table reading_history(book text primary key,last_read real);
    create table dismissed_drafts(book text,draft_key text,primary key(book,draft_key));''')
    refs=['1.png','2.png','3.png'];original={}
    for bid in ('book_1234567890','other_book'):
        source=tmp/bid;source.mkdir()
        conn.execute('insert into books values(?,?,?,?,?)',(bid,str(source),json.dumps(refs),0,'split'))
        conn.execute('insert into book_names values(?,?,?)',(bid,'Test',bid))
        for page in range(3):
            cards=[dict(id=f'{bid}_{page}_{i}',original='text',translation='테스트 자막 문장',reading='',note='',bbox=[10,10,80,100],iw=1000,ih=1500) for i in range(2)]
            original[(bid,page)]=json.dumps(cards);conn.execute('insert into cards values(?,?,?)',(bid,page,json.dumps(cards)))
    conn.commit();bid='book_1234567890';a=bid+'_0_0';second=bid+'_1_0'
    def act(action,**args):
        with conn:return b.handle(conn,dict(book=bid,action=action,**args))
    # Group visibility is atomic and leaves the source cards unchanged.
    state=act('visibility',cards=[a,second],visible=False)
    assert state['mode']=='custom' and state['cards'][a] is False and state['cards'][second] is False
    before=act('get')
    try:act('visibility',cards=[a,'missing'],visible=True)
    except ValueError:pass
    else:raise AssertionError('Invalid visibility target accepted')
    assert act('get')==before
    state=act('visibility',cards=[a],visible=True)
    assert a not in state['cards'] and state['cards'][second] is False
    # All/none modes retain saved custom choices until an explicit confirmed edit.
    old_custom=act('get')
    all_state=act('mode',mode='all')
    assert all_state['cards']==old_custom['cards'] and all_state['has_custom']
    blocked=act('visibility',cards=[a],visible=False)
    assert blocked['needs_confirmation'] and act('get')==all_state
    confirmed=act('visibility',cards=[a],visible=False,confirm_reset=True)
    assert confirmed['mode']=='custom' and confirmed['custom_base'] and confirmed['cards']=={a:False}
    none_state=act('mode',mode='none')
    assert act('toggle',card=second)['needs_confirmation'] and act('get')==none_state
    confirmed=act('toggle',card=second,confirm_reset=True)
    assert confirmed['mode']=='custom' and not confirmed['custom_base'] and confirmed['cards']=={second:True}
    act('edit_styles',scope='cards',cards=[a],patch=dict(font_size=30))
    reset=act('reset')
    assert reset['mode']=='all' and not reset['has_custom'] and not reset['cards'] and reset['card_styles'][a]['font_size']==30
    assert b.style_checked({})['text_align']=='center'
    act('edit_styles',scope='cards',cards=[a],patch=dict(text_align='right'))
    assert act('get')['card_styles'][a]['text_align']=='right'
    try:act('edit_styles',scope='cards',cards=[a],patch=dict(text_align='justify'))
    except ValueError:pass
    else:raise AssertionError('Invalid alignment accepted')
    manual=dict(field='translation',source='테스트 자막 문장',breaks=[1])
    act('card_style',card=a,style=dict(manual_layout=manual,font_size=25))
    act('edit_positions',positions=[dict(card=a,offset_x=.03,offset_y=-.02),dict(card=second,offset_x=-.04,offset_y=.08)])
    act('edit_styles',scope='pages',pages=[0],patch=dict(font_size=32,background_color='#88aacc',white_background=True))
    state=act('get');assert state['card_styles'][a]['offset_x']==.03 and state['card_styles'][a]['manual_layout']==manual
    assert 'font_size' not in state['card_styles'][second]
    act('edit_styles',scope='cards',cards=[a],patch=dict(outline_match_background=True))
    assert act('get')['card_styles'][a]['outline_match_background'] is True
    try:act('edit_styles',scope='cards',cards=[a],patch=dict(outline_match_background='yes'))
    except ValueError:pass
    else:raise AssertionError('Invalid outline flag accepted')
    act('style',style=dict(font_size=67,opacity=.2))
    act('edit_styles',scope='pages',pages=[0],reset=True)
    state=act('get');assert state['card_styles'][a]['font_size']==24 and state['card_styles'][a]['opacity']==.75 and 'offset_x' not in state['card_styles'][a] and state['card_styles'][a]['outline_match_background'] is False
    assert state['card_styles'][a]['text_align']=='center'
    assert state['card_styles'][second]['offset_x']==-.04
    snapshot=act('get')
    for bad in (True,float('nan'),11):
        try:act('edit_positions',positions=[dict(card=a,offset_x=.5,offset_y=.5),dict(card=second,offset_x=bad,offset_y=0)])
        except ValueError:pass
        else:raise AssertionError('Invalid movement accepted')
        assert act('get')==snapshot
    act('edit_styles',scope='book',patch=dict(font='Batang'));assert len(act('get')['card_styles'])==6
    assert dict(((book,page),body) for book,page,body in conn.execute('select * from cards'))==original
    reader.export_book(bid);target=reader.study_path(conn,bid);payload=json.loads(target.read_text('utf-8'));assert payload['balloon_display']['card_styles'][second]['offset_y']==.08
    assert payload['pages'][0]['cards']==json.loads(original[(bid,0)])
    # Unknown root metadata survives export.
    payload['extension_metadata']={'keep':True};target.write_text(json.dumps(payload),encoding='utf-8')
    with conn:reader.card_storage().load(conn,bid)
    reader.export_book(bid);assert json.loads(target.read_text('utf-8'))['extension_metadata']=={'keep':True}
    # Repeated startup/autosave must preserve both contents and file timestamps.
    stamp=target.stat().st_mtime_ns;unchanged=target.read_bytes()
    reader.export_book(bid)
    assert target.stat().st_mtime_ns==stamp and target.read_bytes()==unchanged
    assert not list(reader.EXPORT.glob('*.tmp'))
    with conn:conn.execute('update books set page=1 where id=?',(bid,))
    reader.export_book(bid)
    assert json.loads(target.read_text('utf-8'))['last_page']==2
    with conn:conn.execute('update books set page=0 where id=?',(bid,))
    reader.export_book(bid)
    # Missing and renamed files are recreated even when their contents match.
    target.unlink();reader.export_book(bid);assert target.is_file()
    with conn:conn.execute('update book_names set volume=? where book=?',('renamed',bid))
    renamed=reader.export_book(bid);assert renamed==target and renamed.is_file()
    with conn:conn.execute('update book_names set volume=? where book=?',(bid,bid))
    target=reader.export_book(bid);assert target.is_file() and target==renamed
    # A file read once by migration still imports external display changes.
    payload=json.loads(target.read_text('utf-8'));payload['balloon_display']['style']['font_size']=27
    target.write_text(json.dumps(payload),encoding='utf-8')
    with conn:assert reader.card_storage().load(conn,bid)
    assert b.get(conn,bid)['style']['font_size']==27
    with conn:assert not reader.card_storage().load(conn,bid)
    reader.export_book(bid)
    # Verified legacy copies are removed even when the unified file is unchanged.
    stamp=target.stat().st_mtime_ns
    duplicate=reader.EXPORT/('Test_'+bid[:12]+'_display.json')
    duplicate.write_text(json.dumps(dict(format='manga-study-card-box-display',version=1,books=[dict(book=bid)])),encoding='utf-8')
    reader.export_book(bid);assert not duplicate.exists() and target.stat().st_mtime_ns==stamp
    # Display import is scoped to one book; the other book keeps program defaults.
    before_other=b.get(conn,'other_book');value=b.embedded(conn,bid);value['style']['font_size']=19
    with conn:b.import_embedded(conn,bid,value)
    assert b.get(conn,bid)['style']['font_size']==19 and b.get(conn,'other_book')==before_other
    # A validated legacy file is removed only after unified write.
    legacy=reader.EXPORT/('Test_'+bid[:12]+'_display.json');legacy.write_text(json.dumps(dict(format='manga-study-card-box-display',version=1,books=[dict(book=bid)])),encoding='utf-8')
    reader.export_book(bid);assert not legacy.exists() and json.loads(target.read_text('utf-8'))['balloon_display']
    # One optional flag controls both horizontal corrections and travels with scoped styles.
    assert b.style_checked({})['horizontal_short_adjustments'] is True
    act('edit_styles',scope='cards',cards=[a],patch=dict(horizontal_short_adjustments=False))
    assert act('get')['card_styles'][a]['horizontal_short_adjustments'] is False
    value=b.embedded(conn,bid)
    with conn:b.import_embedded(conn,bid,value)
    assert b.get(conn,bid)['card_styles'][a]['horizontal_short_adjustments'] is False
    reader.export_book(bid)
    assert json.loads(target.read_text('utf-8'))['balloon_display']['card_styles'][a]['horizontal_short_adjustments'] is False
    try:act('edit_styles',scope='cards',cards=[a],patch=dict(horizontal_short_adjustments=1))
    except ValueError:pass
    else:raise AssertionError('Invalid optional-layout flag')
    act('edit_styles',scope='cards',cards=[a],reset=True)
    assert act('get')['card_styles'][a]['horizontal_short_adjustments'] is True
    # Free cursor breaks are whitespace-only, round trip through .mscd, and become stale with source edits.
    free=dict(field='translation',source='테스트 자막 문장',text='테\n스트 자막\n문장')
    # Every detail flag round-trips; arrangement-only reset preserves content and appearance.
    previous_custom=act('get')['card_styles'][a]
    flags={key:False for key in b.LAYOUT_RULE_DEFAULTS if key not in ('layout_bind_single','layout_avoid_orphans')}
    assert b.style_checked(dict(layout_bind_single=False,layout_avoid_orphans=False))['layout_bind_single'] is True
    assert b.card_style_checked(dict(layout_bind_single=False,layout_avoid_orphans=False))==dict(layout_bind_single=True,layout_avoid_orphans=True)
    act('edit_styles',scope='cards',cards=[a],patch=flags)
    assert all(act('get')['card_styles'][a][key] is False for key in flags)
    display=b.embedded(conn,bid);b.import_embedded(conn,bid,display)
    assert all(b.get(conn,bid)['card_styles'][a][key] is False for key in flags)
    reader.export_book(bid)
    assert all(json.loads(target.read_text('utf-8'))['balloon_display']['card_styles'][a][key] is False for key in flags)
    for key in flags:
        try:act('edit_styles',scope='cards',cards=[a],patch={key:'false'})
        except ValueError:pass
        else:raise AssertionError('Non-boolean rule accepted: '+key)
    act('card_style',card=a,style=dict(font_size=31,background_color='#124578',offset_x=.1,manual_layout=dict(field='translation',source='테스트 자막 문장',text='테스트\n자막 문장'),**flags))
    act('direction',card=a,direction='vertical-rl')
    act('edit_styles',scope='cards',cards=[a],reset_layout=True)
    arrangement=act('get')['card_styles'][a]
    assert all(arrangement[key]==value for key,value in b.ARRANGEMENT_DEFAULTS.items())
    assert arrangement['font_size']==31 and arrangement['background_color']=='#124578' and 'manual_layout' not in arrangement and 'offset_x' not in arrangement
    assert a not in act('get')['directions']
    act('card_style',card=a,style=previous_custom)
    act('card_style',card=a,style=dict(manual_layout=free))
    reader.export_book(bid)
    assert json.loads(target.read_text('utf-8'))['balloon_display']['card_styles'][a]['manual_layout']==free
    value=b.embedded(conn,bid)
    with conn:b.import_embedded(conn,bid,value)
    assert b.get(conn,bid)['card_styles'][a]['manual_layout']==free
    try:act('card_style',card=a,style=dict(manual_layout={**free,'text':'다른 글자'}))
    except ValueError:pass
    else:raise AssertionError('Layout changed card letters')
    assert 'manual_layout' not in b.discard_stale_layout(dict(manual_layout=free),{'translation':'changed'})
    # Real HTTP route exercises autosave, undo and file integration against a disposable database.
    server=HTTPServer(('127.0.0.1',0),reader.Handler);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    def api(route,args):
        req=urllib.request.Request(f'http://127.0.0.1:{server.server_port}/'+route,data=json.dumps(args).encode(),headers={'X-Reader':reader.TOKEN,'Content-Type':'application/json'})
        with urllib.request.urlopen(req,timeout=30) as response:return json.load(response)
    try:
        assert api('ui-settings',{})['undo_history_limit']==5
        for key in ('hide_tooltip_description','hide_tooltip_keys','card_panel_hidden'):
            assert api('ui-settings',{}).get(key) is False
            assert api('ui-settings',{key:True})[key] is True and api('ui-settings',{})[key] is True
            assert api('ui-settings',{key:False})[key] is False
        # ZIP open/browse/group registration and actual image bytes, with nested Unicode names.
        import zipfile,base64
        archives=tmp/'압축 작품';archives.mkdir()
        archive=archives/'01권.ZIP'
        png=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII=')
        with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
            for name in ('안쪽/10.png','안쪽/2.PNG','안쪽/1.png'):z.writestr(name,png)
            z.writestr('설명.txt','not a page')
        assert reader.pages(archive)==['안쪽/1.png','안쪽/2.PNG','안쪽/10.png']
        assert any(pathlib.Path(item['path']).resolve()==archive.resolve() for item in api('browse',{'path':str(archives)})['entries'])
        conn.execute('create table if not exists categories(name text primary key)')
        opened=api('open',{'source':str(archive)})
        assert opened['refs']==reader.pages(archive)
        with urllib.request.urlopen(f'http://127.0.0.1:{server.server_port}/image/{opened["book"]}/1') as response:
            assert response.read()==png and response.headers['Content-Type']=='image/png'
        again=api('open',{'source':str(archive)});assert again['book']==opened['book']
        grouped=reader.add_series_folder(str(archives));assert grouped['existing']==1 and grouped['added']==0
        assert sorted(p.name for p in archives.iterdir())==['01권.ZIP'],'ZIP opening must not extract loose files'

        conn.executemany('insert into edit_history(book,page,previous,edited) values(?,?,?,?)',[('other_book',0,'[]','[]') for _ in range(105)])
        r=api('ui-settings',{'book':'other_book','undo_history_limit':99});assert r['undo_history_limit']==99 and r['undo_count']==99
        assert conn.execute("select count(*) from edit_history where book='other_book'").fetchone()[0]==99
        try:api('ui-settings',{'undo_history_limit':100})
        except urllib.error.HTTPError:pass
        else:raise AssertionError('Undo limit over 99 accepted')
        r=api('ui-settings',{'box_color_palette':['#AABBCC','#aabbcc','#123456']});assert r['box_color_palette']==['#aabbcc','#123456']
        try:api('ui-settings',{'box_color_palette':['not-a-color']})
        except urllib.error.HTTPError:pass
        else:raise AssertionError('Invalid palette accepted')
        r=api('ui-settings',{'undo_history_limit':7});assert r['undo_history_limit']==7
        for size in range(30,39):api('box-translation-settings',dict(book=bid,action='edit_styles',scope='cards',cards=[a],patch=dict(font_size=size)))
        assert conn.execute('select count(*) from edit_history where book=?',(bid,)).fetchone()[0]==7
        assert json.loads(target.read_text('utf-8'))['balloon_display']['card_styles'][a]['font_size']==38
        r=api('undo-edit',{'book':bid});assert r['display'] and r['undo_count']==6 and r['redo_count']==1 and b.get(conn,bid)['card_styles'][a]['font_size']==37
        r=api('redo-edit',{'book':bid});assert r['undo_count']==7 and r['redo_count']==0 and b.get(conn,bid)['card_styles'][a]['font_size']==38
        assert json.loads(target.read_text('utf-8'))['balloon_display']['card_styles'][a]['font_size']==38
        api('undo-edit',{'book':bid})
        api('box-translation-settings',dict(book=bid,action='edit_styles',scope='cards',cards=[a],patch=dict(font_size=36)))
        assert api('ui-settings',{'book':bid})['redo_count']==0
        try:api('redo-edit',{'book':bid})
        except urllib.error.HTTPError:pass
        else:raise AssertionError('Redo survived a new edit')
        api('undo-edit',{'book':bid});assert b.get(conn,bid)['card_styles'][a]['font_size']==37
        r=api('save',dict(book=bid,page=1,mode='split'));assert r['redo_count']==1
        assert api('ui-settings',{'book':bid})['undo_count']+api('ui-settings',{'book':bid})['redo_count']<=7
        api('ui-settings',{'undo_history_limit':3});assert conn.execute('select count(*) from edit_history where book=?',(bid,)).fetchone()[0]==3
        page_cards=json.loads(original[(bid,0)])
        api('save',dict(book=bid,page=0,card_page=0,mode='split',cards=page_cards[1:]));assert a not in b.get(conn,bid)['card_styles']
        r=api('undo-edit',{'book':bid});assert r['cards']==page_cards and b.get(conn,bid)['card_styles'][a]['font_size']==37
        assert r['redo_count']==1
        api('redo-edit',{'book':bid});assert a not in b.get(conn,bid)['card_styles']
        assert json.loads(target.read_text('utf-8'))['pages'][0]['cards']==page_cards[1:]
        r=api('undo-edit',{'book':bid});assert r['cards']==page_cards and b.get(conn,bid)['card_styles'][a]['font_size']==37
        # Undo/redo travels through mixed card and style edits in the same order.
        api('undo-edit',{'book':bid});older_size=b.get(conn,bid)['card_styles'][a]['font_size'];assert older_size!=37
        api('redo-edit',{'book':bid});assert b.get(conn,bid)['card_styles'][a]['font_size']==37
        api('redo-edit',{'book':bid});assert a not in b.get(conn,bid)['card_styles']
        api('undo-edit',{'book':bid})
        # Unchanged autosave preserves redo; an external change cannot be overwritten.
        r=api('save',dict(book=bid,page=0,card_page=0,mode='split',cards=page_cards));assert r['redo_count']==1
        changed=json.loads(json.dumps(page_cards));changed[0]['note']='external change'
        conn.execute('update cards set body=? where book=? and page=0',(json.dumps(changed),bid))
        try:api('redo-edit',{'book':bid})
        except urllib.error.HTTPError:pass
        else:raise AssertionError('Redo overwrote an external change')
        assert json.loads(conn.execute('select body from cards where book=? and page=0',(bid,)).fetchone()[0])==changed
        conn.execute('update cards set body=? where book=? and page=0',(json.dumps(page_cards),bid))
        data=json.loads(target.read_text('utf-8'));data['balloon_display']['card_styles'][a]['background_color']='#123456';data['balloon_display']['card_styles'][a]['outline_match_background']=True;data['balloon_display']['card_styles'][a]['text_align']='left'
        data['pages'][0]['cards'][0]['note']='round trip'
        api('import-study-card',dict(book=bid,payload=data))
        assert api('ui-settings',{'book':bid})['redo_count']==0
        assert json.loads(target.read_text('utf-8'))['pages'][0]['cards'][0]['note']=='round trip'
        assert b.get(conn,bid)['card_styles'][a]['background_color']=='#123456' and b.get(conn,bid)['card_styles'][a]['outline_match_background'] is True
        assert b.get(conn,bid)['card_styles'][a]['text_align']=='left'
        # Bad settings roll back card replacement too.
        data['pages'][0]['cards'][0]['note']='must not commit';data['balloon_display']['card_styles'][a]['background_color']='invalid'
        try:api('import-study-card',dict(book=bid,payload=data))
        except urllib.error.HTTPError:pass
        else:raise AssertionError('Invalid import accepted')
        assert json.loads(conn.execute('select body from cards where book=? and page=0',(bid,)).fetchone()[0])[0]['note']=='round trip'
        # OCR replacement participates in card undo, including removed display settings.
        from ocr_jobs import OcrJobs
        conn.execute('create table if not exists ocr_completed(book text,page integer,primary key(book,page))')
        page_before=json.loads(conn.execute('select body from cards where book=? and page=0',(bid,)).fetchone()[0])
        display_before=b.embedded(conn,bid)
        source_path,refs_json=conn.execute('select source,refs from books where id=?',(bid,)).fetchone()
        request=dict(source=source_path,mode='page',existing='replace',bbox=None,pages=[dict(page=0,ref=json.loads(refs_json)[0],before=page_before)])
        OcrJobs(reader).commit(bid,request,dict(page=0,width=1000,height=1500,cards=[dict(text='replacement',bbox=[10,10,80,100])]))
        replaced=json.loads(conn.execute('select body from cards where book=? and page=0',(bid,)).fetchone()[0])
        assert len(replaced)==1 and replaced[0]['id'] not in {c['id'] for c in page_before}
        assert a not in b.get(conn,bid)['card_styles']
        with conn:reader.apply_edit_history(conn,bid)
        assert json.loads(conn.execute('select body from cards where book=? and page=0',(bid,)).fetchone()[0])==page_before
        assert b.embedded(conn,bid)==display_before
        with conn:reader.apply_edit_history(conn,bid,redo=True)
        assert json.loads(conn.execute('select body from cards where book=? and page=0',(bid,)).fetchone()[0])==replaced
        with conn:reader.apply_edit_history(conn,bid)
        reader.export_book(bid)
        # Inline text edits preserve metadata/languages and undo wording + layout together.
        saved_page=json.loads(conn.execute('select body from cards where book=? and page=1',(bid,)).fetchone()[0])
        saved_page[0]['note']='keep note';saved_page[0]['extra']={'keep':True}
        saved_page[0]['language_data']={'ja':{'original':'text','translations':{'en':{'translation':'English retained','note':'English note'}}}}
        saved_page[0]=reader._language_module.sync(saved_page[0],reader.book_languages(conn,bid))
        conn.execute('update cards set body=? where book=? and page=1',(json.dumps(saved_page),bid))
        def edit_inline(**changes):
            args=dict(book=bid,action='edit_text',page=1,card=second,field='translation',expected_source=saved_page[0]['translation'],text='고친 문장',layout_text='고친\n문장',language_revision=reader.book_languages(conn,bid)['language_revision'])
            args.update(changes);return api('box-translation-settings',args)
        before_view=conn.execute('select page,mode from books where id=?',(bid,)).fetchone()
        result=edit_inline();updated=result['edited_card']['card']
        assert updated['translation']=='고친 문장' and updated['id']==second
        for key in ('original','reading','note','bbox','iw','ih','extra'):assert updated[key]==saved_page[0][key]
        assert updated['language_data']['ja']['translations']['en']==saved_page[0]['language_data']['ja']['translations']['en']
        assert updated['language_data']['ja']['translations']['ko']['translation']=='고친 문장'
        assert conn.execute('select page,mode from books where id=?',(bid,)).fetchone()==before_view
        assert json.loads(target.read_text('utf-8'))['pages'][1]['cards'][0]['translation']=='고친 문장'
        restored=api('undo-edit',{'book':bid});assert restored['cards']==saved_page
        result=api('redo-edit',{'book':bid});assert result['cards'][0]['translation']=='고친 문장'
        assert b.get(conn,bid)['card_styles'][second]['manual_layout']['text']=='고친\n문장'
        for bad in ({},dict(expected_source='고친 문장',language_revision=-1),dict(card='missing'),dict(expected_source='고친 문장',layout_text='different letters'),dict(field='note')):
            try:edit_inline(**bad)
            except urllib.error.HTTPError:pass
            else:raise AssertionError('Invalid/stale inline edit accepted')
        assert json.loads(conn.execute('select body from cards where book=? and page=1',(bid,)).fetchone()[0])[0]==updated
        result=edit_inline(expected_source='고친 문장',text='',layout_text='');assert result['edited_card']['card']['translation']==''
        assert len(json.loads(conn.execute('select body from cards where book=? and page=1',(bid,)).fetchone()[0]))==len(saved_page)
        api('undo-edit',{'book':bid})
        prior_engine=reader.TRANSLATOR
        reader.TRANSLATOR=types.SimpleNamespace(status=lambda:dict(running=True,book=bid))
        try:
            try:edit_inline(expected_source='고친 문장')
            except urllib.error.HTTPError:pass
            else:raise AssertionError('Inline editing bypassed busy-book guard')
        finally:reader.TRANSLATOR=prior_engine
        # Correction MD storage must never alter card undo/redo records.
        correction=tmp/'rules.md';correction.write_text('before',encoding='utf-8')
        reader.correction_storage=lambda:types.SimpleNamespace(path=lambda *a,**k:correction,owner=lambda *a:None)
        history=[conn.execute('select * from '+table).fetchall() for table in ('edit_history','redo_history')]
        response=api('save-corrections',dict(book=bid,text='after',previous_text='before'))
        assert response['text']=='after' and correction.read_text('utf-8-sig')=='after'
        assert history==[conn.execute('select * from '+table).fetchall() for table in ('edit_history','redo_history')]
        try:api('save-corrections',dict(book=bid,text='stale',previous_text='before'))
        except urllib.error.HTTPError:pass
        else:raise AssertionError('Conflicting correction overwrite accepted')
        assert correction.read_text('utf-8-sig')=='after' and not list(tmp.glob('rules.*.tmp'))
        with urllib.request.urlopen(f'http://127.0.0.1:{server.server_port}/correction-editor') as response:
            html=response.read().decode('utf-8');assert 'closeWithSave' in html and '__TOKEN__' not in html
    finally:server.shutdown();server.server_close();thread.join();conn.close()
print('PASS: scoped edits/reset, group moves, validation, color, unchanged card text, unified file round trip, legacy cleanup, autosave, undo/redo styles and deletion, bounded history, new-edit invalidation and conflict protection')
