"""features / subtitles / defaults: explicit application services; no process-wide reader globals."""
import json

def initialize_display_defaults(app, conn):
    app._box_module.initialize(conn)
    conn.execute('create table if not exists ui_settings(key text primary key,value text not null)')
    if not conn.execute("select 1 from ui_settings where key='balloon_unified_v1'").fetchone():
        old=conn.execute('select body from box_translation_style where id=1').fetchone()
        style=app._box_module.style_checked(json.loads(old[0]) if old else {})
        style['opacity']=.75
        conn.execute('insert or replace into box_translation_style values(1,?)',(json.dumps(style),))
        conn.execute('insert into ui_settings values(?,?)',('balloon_unified_v1','1'))
