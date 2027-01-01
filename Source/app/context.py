"""Application-owned dependencies. Features receive this object explicitly.

No reader globals are copied. Creating a context does not scan manga, load models,
read cards or start background jobs; initialize_reader() creates lightweight schema.
"""
import secrets
import threading
from contextlib import closing
from pathlib import Path
from types import MethodType
import core.history
import core.settings
import core.database
import core.card_document
import features.library.service
import features.viewer.service
import features.corrections.service
import features.subtitles.defaults
import app.services
import app.initialize
import features.subtitles.settings as _box_module
import features.translation.jobs as _translation_module
import features.ocr.jobs as _ocr_module
import features.ai_tasks.jobs as _batch_module
import core.card_storage as _storage_module
import features.corrections.storage as _correction_module
import features.languages.service as _language_module
from features.translation.providers import openai_api, xai
from app.server import Handler
from app.storage_paths import storage_paths
from app.updates import Updates
from features.ai_tasks.model_install import Installer
from core.diagnostics import Diagnostics

class Application:
    def __init__(self, source_root, diagnostics=None):
        self.ROOT = Path(source_root)
        self.APP = self.ROOT.parent
        self.USER_DATA, self.CONFIG = storage_paths(self.APP)
        self.DATA = self.USER_DATA / 'library'
        self.MODELS = Installer(self.APP, lambda: self.TRANSLATOR.settings() if self.TRANSLATOR else {})
        self.UPDATES = Updates(self.APP, self.CONFIG)
        self.EXPORT = self.APP / 'study_card'
        self.EXT = {'.jpg', '.jpeg', '.png', '.webp'}
        self.TOKEN = secrets.token_urlsafe(24)
        self.DIAGNOSTICS = diagnostics if diagnostics is not None else Diagnostics(self.USER_DATA, self.APP)
        self.closing = closing
        self.OCR = self.TRANSLATOR = self.BATCH = None
        self._prepared_books = set()
        self._preparing_books = set()
        self._recovery_books = set()
        self._prepare_lock = threading.RLock()
        self.subtitle_request = threading.local()
        self._box_module = _box_module
        self._translation_module = _translation_module
        self._ocr_module = _ocr_module
        self._batch_module = _batch_module
        self._storage_module = _storage_module
        self._correction_module = _correction_module
        self._language_module = _language_module
        self._api_modules = {'xai':xai, 'openai':openai_api}
        self.undo_limit = MethodType(core.history.undo_limit, self)
        self.initialize_redo = MethodType(core.history.initialize_redo, self)
        self.undo_status = MethodType(core.history.undo_status, self)
        self.trim_edits = MethodType(core.history.trim_edits, self)
        self.clear_redo = MethodType(core.history.clear_redo, self)
        self.remember_edit = MethodType(core.history.remember_edit, self)
        self.normalized_display = MethodType(core.history.normalized_display, self)
        self.apply_edit_history = MethodType(core.history.apply_edit_history, self)
        self.validate_shortcut_bindings = MethodType(core.settings.validate_shortcut_bindings, self)
        self.db = MethodType(core.database.db, self)
        self.study_path = MethodType(core.card_document.study_path, self)
        self.migrate_display_files = MethodType(core.card_document.migrate_display_files, self)
        self.prepare_book = MethodType(core.card_document.prepare_book, self)
        self.import_study_card = MethodType(core.card_document.import_study_card, self)
        self.study_file_stem = MethodType(core.card_document.study_file_stem, self)
        self.export_text = MethodType(core.card_document.export_text, self)
        self.export_book = MethodType(core.card_document.export_book, self)
        self.export_all = MethodType(core.card_document.export_all, self)
        self.import_draft = MethodType(core.card_document.import_draft, self)
        self.initialize_library_summaries = MethodType(features.library.service.initialize_library_summaries, self)
        self.library_entries = MethodType(features.library.service.library_entries, self)
        self.build_library_categories = MethodType(features.library.service.build_library_categories, self)
        self.library_categories = MethodType(features.library.service.library_categories, self)
        self.folder_series = MethodType(features.library.service.folder_series, self)
        self.add_series_folder = MethodType(features.library.service.add_series_folder, self)
        self.manga_folders = MethodType(features.library.service.manga_folders, self)
        self.scan_manga_folder = MethodType(features.library.service.scan_manga_folder, self)
        self.scan_manga_path = MethodType(features.library.service.scan_manga_path, self)
        self.book_name = MethodType(features.library.service.book_name, self)
        self.book_author = MethodType(features.library.service.book_author, self)
        self.natural = MethodType(features.viewer.service.natural, self)
        self.relative = MethodType(features.viewer.service.relative, self)
        self.pages = MethodType(features.viewer.service.pages, self)
        self.trim_reading_history = MethodType(features.viewer.service.trim_reading_history, self)
        self.correction_root = MethodType(features.corrections.service.correction_root, self)
        self.correction_file = MethodType(features.corrections.service.correction_file, self)
        self.correction_series = MethodType(features.corrections.service.correction_series, self)
        self.book_correction = MethodType(features.corrections.service.book_correction, self)
        self.initialize_display_defaults = MethodType(features.subtitles.defaults.initialize_display_defaults, self)
        self.api_translation_settings = MethodType(app.services.api_translation_settings, self)
        self.book_languages = MethodType(app.services.book_languages, self)
        self.card_storage = MethodType(app.services.card_storage, self)
        self.correction_storage = MethodType(app.services.correction_storage, self)
        self.initialize_reader = MethodType(app.initialize.initialize_reader, self)
        self.Handler = type('ReaderHandler', (Handler,), {'application': self})
