"""app / initialize: explicit application services; no process-wide reader globals."""
from contextlib import closing
from features.viewer.service import initialize_view_state
from features.library.explorer import initialize_favorites
from core import recovery

def initialize_reader(app):
    """Create schemas and read lightweight startup metadata, never whole-book card files."""
    pass
    app.DATA.mkdir(parents=True, exist_ok=True)
    with closing(app.db()) as conn:
        conn.executescript("create table if not exists books(id text primary key,source text,refs text,page integer,mode text); create table if not exists cards(book text,page integer,body text,primary key(book,page));")
    with closing(app.db()) as conn:
        conn.execute("create table if not exists ocr_completed(book text,page integer,primary key(book,page))")
        conn.execute("create table if not exists dismissed_drafts(book text,draft_key text,primary key(book,draft_key))")
        conn.execute("create table if not exists categories(name text primary key)")
        conn.execute("create table if not exists folder_categories(path text primary key,series text not null)")
        conn.execute('create table if not exists reading_history(book text primary key,last_read real not null)')
        conn.execute('create table if not exists edit_history(seq integer primary key,book text,page integer,previous text,edited text)')
        app.trim_edits(conn)
        conn.execute('create table if not exists bookmarks(book text,page integer,created real,primary key(book,page))')
        conn.execute('create table if not exists reading_views(book text primary key,settings text not null)')
        initialize_view_state(conn)
        app.trim_reading_history(conn)
        conn.commit()
        conn.execute('create table if not exists book_authors(book text primary key,ja text,en text,ko text)')
        conn.execute("create table if not exists book_names(book text primary key,series text not null,volume text not null)")
    with closing(app.db()) as conn:
        conn.execute("create table if not exists translation_proposals(id text primary key,job text,book text,page integer,card text,original text,before_json text,after_json text,status text,engine text)")
    with closing(app.db()) as conn, conn:
        app.initialize_display_defaults(conn)
        initialize_favorites(conn)
        app.initialize_library_summaries(conn)
        app.card_storage().initialize(conn)
        conn.execute('create table if not exists ui_settings(key text primary key,value text not null)')
        recovery.maintain(app,conn)
        app.correction_storage().initialize(conn)
        app._language_module.initialize(conn)
        app._language_module.proposal_init(conn)
        app._recovery_books.clear()
        app._recovery_books.update(bid for bid, in conn.execute("select distinct book from translation_proposals where status='pending'"))
    app._prepared_books.clear();app._preparing_books.clear()
    app.TRANSLATOR = app._translation_module.TranslationJobs(app)
    app.OCR = app._ocr_module.OcrJobs(app)
    app.BATCH = app._batch_module.BatchJobs(app.OCR, app.TRANSLATOR)
