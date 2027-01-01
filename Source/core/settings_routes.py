"""HTTP actions for settings_routes.py. Token/host checks belong to app.server."""
from contextlib import closing
import json
import re
from features.ai_tasks.preferences import checked as checked_ai_preferences

DEFAULT_CACHE_LIMIT_MB = 200


def handle_ui_settings(app, self, args):
    with closing(app.db()) as conn, conn:
        conn.execute('create table if not exists ui_settings(key text primary key,value text not null)')
        if 'cache_limit_mb' in args:
            limit = args['cache_limit_mb']
            if type(limit) is not int or not 0 <= limit <= 2147483647:
                raise ValueError('캐시 기준은 0 이상의 정수로 입력해 주세요.')
            conn.execute('insert or replace into ui_settings values(?,?)', ('cache_limit_mb', str(limit)))
        if 'undo_history_limit' in args:
            limit=args['undo_history_limit']
            if type(limit) is not int or not 1<=limit<=99:raise ValueError('되돌리기 횟수는 1~99회로 지정해 주세요.')
            conn.execute('insert or replace into ui_settings values(?,?)',('undo_history_limit',str(limit)))
            app.trim_edits(conn)
        if 'box_color_palette' in args:
            colors=args['box_color_palette']
            if not isinstance(colors,list) or len(colors)>8 or any(not isinstance(c,str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',c) for c in colors):raise ValueError('팔레트 색상은 최대 8개의 색상 코드로 지정해 주세요.')
            conn.execute('insert or replace into ui_settings values(?,?)',('box_color_palette',json.dumps(list(dict.fromkeys(c.lower() for c in colors)))))
        if 'shortcut_bindings' in args:
            shortcuts = app.validate_shortcut_bindings(args['shortcut_bindings'])
            conn.execute('insert or replace into ui_settings values(?,?)', ('shortcut_bindings', json.dumps(shortcuts)))
        if 'ai_subtitle_sizes' in args:
            sizes=app._box_module.checked_ai_sizes(args['ai_subtitle_sizes'])
            conn.execute('insert or replace into ui_settings values(?,?)',('ai_subtitle_sizes',json.dumps(sizes)))
        if 'ai_work_options' in args:
            options=checked_ai_preferences(args['ai_work_options'])
            conn.execute('insert or replace into ui_settings values(?,?)',('ai_work_options',json.dumps(options)))
        if 'card_language_options' in args:
            languages=app._language_module.options_checked(args['card_language_options'])
            conn.execute('insert or replace into ui_settings values(?,?)',('card_language_options',json.dumps(languages,ensure_ascii=False)))
        if 'card_panel_width' in args:
            width = max(160, min(10000, int(args['card_panel_width'])))
            conn.execute('insert or replace into ui_settings values(?,?)', ('card_panel_width',str(width)))
        if 'library_order' in args:
            order = args['library_order']
            if not isinstance(order, dict) or any(not isinstance(v, list) or any(not isinstance(item, str) for item in v) for v in order.values()):
                raise ValueError('목록 순서를 확인해 주세요.')
            conn.execute('insert or replace into ui_settings values(?,?)', ('library_order', json.dumps(order)))
        for key in ('hide_header','hide_footer','hide_tooltip_description','hide_tooltip_keys','card_panel_hidden'):
            if key in args:
                conn.execute('insert or replace into ui_settings values(?,?)',(key,'1' if args[key] is True else '0'))
        values=dict(conn.execute('select key,value from ui_settings'))
        result=dict(**app.undo_status(conn,args.get('book')),box_color_palette=json.loads(values.get('box_color_palette','[]')),undo_history_limit=app.undo_limit(conn),card_panel_width=int(values['card_panel_width']) if 'card_panel_width' in values else None,
                    hide_header=values.get('hide_header')=='1',hide_footer=values.get('hide_footer')=='1',card_panel_hidden=values.get('card_panel_hidden')=='1',
                    hide_tooltip_description=values.get('hide_tooltip_description')=='1',hide_tooltip_keys=values.get('hide_tooltip_keys')=='1',
                    cache_limit_mb=int(values.get('cache_limit_mb', DEFAULT_CACHE_LIMIT_MB)),
                    cache_default_mb=DEFAULT_CACHE_LIMIT_MB,
                    library_order=json.loads(values.get('library_order', '{}')),
                    ai_work_options=json.loads(values.get('ai_work_options','null')),
                    ai_subtitle_sizes=json.loads(values.get('ai_subtitle_sizes','null')),
                    card_language_options=json.loads(values['card_language_options']) if 'card_language_options' in values else app._language_module.DEFAULT_OPTIONS,
                    shortcut_bindings=json.loads(values.get('shortcut_bindings', '{}')))
    return self.send(json.dumps(result).encode(), 'application/json')
