"""Recent-five and independent bookmark viewing state, using only temporary data."""
from support import create_test_app
import json
import sqlite3
import tempfile
import types
import unittest
from unittest.mock import patch
from pathlib import Path
from contextlib import closing
from features.viewer.service import DEFAULT_VIEW, initialize_view_state, normalize_view
from features.viewer.routes import handle_bookmarks, handle_reading_touch
from features.cards.document_routes import handle_document
from features.library.explorer import folder_view

class ViewerMemoryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.app=create_test_app();self.app.DATA=Path(self.temp.name)/'db';self.app.EXPORT=Path(self.temp.name)/'cards'
        self.app.initialize_reader()
        self.app.prepare_book=lambda book:None
        self.app.import_draft=lambda *args:None
        self.app.card_storage=lambda:types.SimpleNamespace(load=lambda *args:None,initialize=lambda *args:None)
        with closing(self.app.db()) as conn,conn:
            for i in range(8):
                conn.execute('insert into books values(?,?,?,?,?)',(str(i),str(Path(self.temp.name)/str(i)),json.dumps(['1.png','2.png','3.png','4.png','5.png']),0,'right'))
    def call(self,path,args):
        reply=[]
        handler=types.SimpleNamespace(path=path,send=lambda body,*rest:reply.append(json.loads(body)))
        action=handle_reading_touch if path=='/reading-touch' else handle_document if path=='/load' else handle_bookmarks
        action(self.app,handler,args)
        return reply[0]
    def test_direction_is_global_only_after_explicit_commit(self):
        saved=dict(spreadView=False,reverseSpread=False,pairOffset=0)
        self.call('/reading-touch',dict(book='0',page=2,view=saved,save_direction=True))
        self.call('/reading-touch',dict(book='1',page=1,view=DEFAULT_VIEW))
        self.app.initialize_reader()
        for args in (dict(book='1'),dict(book='1',volume_direction=1)):
            loaded=self.call('/load',args)
            self.assertFalse(loaded['view']['reverseSpread'])
        self.call('/bookmark-add',dict(book='1',page=1,view=DEFAULT_VIEW))
        self.assertFalse(self.call('/load',dict(book='1',bookmark_page=1))['view']['reverseSpread'])
        own=self.call('/load',dict(book='0'))
        self.assertFalse(own['view']['spreadView'])
        self.assertEqual(own['view']['pairOffset'],0)
        self.call('/reading-touch',dict(book='1',page=1,view=DEFAULT_VIEW,save_direction=True))
        self.assertTrue(self.call('/load',dict(book='0'))['view']['reverseSpread'])

    def test_defaults_and_explicit_choices(self):
        self.assertEqual(normalize_view({}),dict(spreadView=True,reverseSpread=True,pairOffset=1))
        explicit=dict(spreadView=False,reverseSpread=False,pairOffset=0)
        self.assertEqual(normalize_view(explicit),explicit)
        self.assertEqual(normalize_view(dict(pairOffset=True)),DEFAULT_VIEW)

    def test_recent_list_is_ordered_and_uses_existing_history(self):
        def recent():
            return folder_view(self.app,dict(include_recent=True))['recent']
        self.assertEqual(recent(),[])
        for order,bid in enumerate(['0','1','2','3','4','5','2'],1):
            with patch('features.viewer.routes.time.time',return_value=order):
                self.call('/reading-touch',dict(book=bid,page=min(order,4),view=DEFAULT_VIEW))
        self.app.initialize_reader()
        with patch.object(self.app,'prepare_book',side_effect=AssertionError('history opened a book')):
            entries=recent()
        self.assertEqual([item['title'] for item in entries],['2','5','4','3','1'])
        self.assertEqual((entries[0]['page'],entries[0]['total_pages']),(5,5))
        self.assertEqual(self.call('/load',dict(book='2'))['page'],entries[0]['page']-1)
    def test_recent_settings_restore_and_bookmark_survives_eviction(self):
        saved=dict(spreadView=True,reverseSpread=False,pairOffset=0)
        self.call('/reading-touch',dict(book='0',page=2,view=saved))
        self.call('/bookmark-add',dict(book='0',page=3,view=saved))
        loaded=self.call('/load',dict(book='0'))
        self.assertEqual((loaded['page'],loaded['view']),(2,saved))
        # A later view change must not rewrite an earlier bookmark's snapshot.
        self.call('/reading-touch',dict(book='0',page=1,view=DEFAULT_VIEW))
        for i in range(1,7):self.call('/reading-touch',dict(book=str(i),page=1,view=DEFAULT_VIEW))
        with closing(self.app.db()) as conn:
            self.assertEqual(conn.execute('select count(*) from reading_history').fetchone()[0],5)
            self.assertIsNone(conn.execute("select 1 from reading_views where book='0'").fetchone())
        self.app.initialize_reader()
        ordinary=self.call('/load',dict(book='0'))
        self.assertEqual((ordinary['page'],ordinary['view']),(0,{}))
        restored=self.call('/load',dict(book='0',bookmark_page=3))
        self.assertEqual((restored['page'],restored['view']),(2,saved))
        self.assertEqual(self.call('/bookmarks',{})[0]['page'],3)
        for direction in (-1,1):
            resumed=self.call('/load',dict(book='0',volume_direction=direction,volume_boundary=True))
            self.assertEqual((resumed['page'],resumed['view']),(2,saved))
    def test_bookmark_captures_current_view_and_remove_discards_snapshot(self):
        self.call('/reading-touch',dict(book='0',page=1,view=DEFAULT_VIEW))
        self.call('/bookmark-add',dict(book='0',page=1))
        self.assertEqual(self.call('/load',dict(book='0',bookmark_page=1))['view'],DEFAULT_VIEW)
        single=dict(spreadView=False,reverseSpread=False,pairOffset=0)
        self.call('/bookmark-add',dict(book='0',page=1,view=single))
        restored=self.call('/load',dict(book='0',bookmark_page=1))
        self.assertEqual((restored['page'],restored['view']),(1,single))
        self.call('/bookmark-remove',dict(book='0',page=1))
        with self.assertRaises(ValueError):self.call('/load',dict(book='0',bookmark_page=1))
    def test_volume_without_saved_position_uses_entry_edge(self):
        for direction,expected in ((1,0),(-1,3)):
            with self.subTest(direction=direction):
                loaded=self.call('/load',dict(book='0',volume_direction=direction,volume_boundary=True))
                self.assertEqual((loaded['page'],loaded['view']),(expected,DEFAULT_VIEW))
        # Direct previous-volume buttons retain the first-page fallback.
        loaded=self.call('/load',dict(book='0',volume_direction=-1,volume_boundary=False))
        self.assertEqual(loaded['page'],0)
        with closing(self.app.db()) as conn,conn:
            conn.execute("update books set refs=? where id='0'",(json.dumps(['1','2','3','4']),))
        self.assertEqual(self.call('/load',dict(book='0',volume_direction=-1,volume_boundary=True))['page'],3)
        with closing(self.app.db()) as conn:
            self.assertEqual(conn.execute('select count(*) from reading_history').fetchone()[0],0)
            self.assertEqual(conn.execute('select count(*) from bookmarks').fetchone()[0],0)
    def test_volume_bookmarks_follow_entry_edge_and_restore_their_view(self):
        single=dict(spreadView=False,reverseSpread=False,pairOffset=0)
        # The middle bookmark is newest, but direction chooses the nearest edge instead.
        for page,stamp,view in ((0,10,single),(4,20,DEFAULT_VIEW),(2,30,single)):
            with patch('features.viewer.routes.time.time',return_value=stamp):
                self.call('/bookmark-add',dict(book='0',page=page,view=view))
        for boundary in (True,False):
            forward=self.call('/load',dict(book='0',volume_direction=1,volume_boundary=boundary))
            backward=self.call('/load',dict(book='0',volume_direction=-1,volume_boundary=boundary))
            self.assertEqual((forward['page'],forward['view']),(0,single))
            self.assertEqual((backward['page'],backward['view']),(3,DEFAULT_VIEW))
        chosen=self.call('/load',dict(book='0',bookmark_page=2,volume_direction=-1,volume_boundary=True))
        self.assertEqual((chosen['page'],chosen['view']),(2,single))
    def test_volume_uses_newer_recent_record_including_page_zero(self):
        single=dict(spreadView=False,reverseSpread=False,pairOffset=0)
        for page,stamp in ((1,10),(4,30)):
            with patch('features.viewer.routes.time.time',return_value=stamp):
                self.call('/bookmark-add',dict(book='0',page=page,view=DEFAULT_VIEW))
        with patch('features.viewer.routes.time.time',return_value=20):
            self.call('/reading-touch',dict(book='0',page=0,view=single))
        forward=self.call('/load',dict(book='0',volume_direction=1,volume_boundary=True))
        backward=self.call('/load',dict(book='0',volume_direction=-1,volume_boundary=True))
        self.assertEqual((forward['page'],forward['view']),(0,single))
        self.assertEqual((backward['page'],backward['view']),(3,DEFAULT_VIEW))
        for stamp in (30,40):
            with patch('features.viewer.routes.time.time',return_value=stamp):
                self.call('/reading-touch',dict(book='0',page=2,view=single))
            loaded=self.call('/load',dict(book='0',volume_direction=-1,volume_boundary=True))
            self.assertEqual((loaded['page'],loaded['view']),(2,single))
        self.call('/bookmark-remove',dict(book='0',page=1))
        self.call('/bookmark-remove',dict(book='0',page=4))
        self.assertEqual(self.call('/load',dict(book='0',volume_direction=1,volume_boundary=True))['page'],2)
    def test_existing_bookmark_schema_preserves_available_history(self):
        with sqlite3.connect(':memory:') as conn:
            conn.execute('create table bookmarks(book text,page integer,created real,primary key(book,page))')
            conn.execute('create table reading_views(book text primary key,settings text)')
            conn.execute('insert into bookmarks values(?,?,?)',('known',2,123))
            conn.execute('insert into bookmarks values(?,?,?)',('unknown',0,124))
            saved=dict(spreadView=False,reverseSpread=False,pairOffset=0)
            conn.execute('insert into reading_views values(?,?)',('known',json.dumps(saved)))
            initialize_view_state(conn);initialize_view_state(conn)
            self.assertEqual(json.loads(conn.execute("select view from bookmarks where book='known'").fetchone()[0]),saved)
            self.assertEqual(conn.execute("select page,created,view from bookmarks where book='unknown'").fetchone(),(0,124,None))

if __name__=='__main__':unittest.main()
