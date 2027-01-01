"""Exact HTTP route ownership. Add feature actions here, not in the server."""
from core.diagnostic_routes import handle_diagnostics
from app.updates import handle_updates
from core.settings_routes import handle_ui_settings
from core.recovery import handle_recovery
from features.ai_tasks.routes import handle_batch_start
from features.ai_tasks.usage import handle_usage
from features.ai_tasks.model_install import handle_models
from features.cards.document_routes import handle_document
from features.cards.page_alignment import handle_page_alignment
from features.cards.routes import handle_card_file_info, handle_export_text, handle_import_study_card, handle_shift_card_pages
from features.corrections.routes import handle_corrections
from features.languages.routes import handle_card_languages, handle_language_codes
from features.library.explorer import handle_explorer
from features.library.routes import handle_add_series_folder, handle_browse, handle_categories, handle_create_category, handle_delete_book, handle_delete_library, handle_library, handle_library_categories, handle_library_import, handle_library_view, handle_manga_folders, handle_rename_book, handle_rename_series, handle_scan_manga
from features.ocr.routes import handle_ocr_start
from features.subtitles.routes import handle_box_translation_settings
from features.translation.routes import handle_api_translation_settings, handle_translation_start
from features.viewer.routes import handle_bookmarks, handle_reading_touch, handle_volume_list

ROUTES = {
    '/diagnostics': handle_diagnostics,
    '/updates': handle_updates,
    '/subtitle-recovery': handle_recovery,
    '/ai-usage': handle_usage,
    '/model-install': handle_models,
    '/card-languages': handle_card_languages,
    '/card-file-info': handle_card_file_info,
    '/subtitle-preview': handle_document,
    '/card-file-link': handle_card_file_info,
    '/card-file-auto': handle_card_file_info,
    '/card-file-save-as': handle_card_file_info,
    '/import-study-card': handle_import_study_card,
    '/box-translation-settings': handle_box_translation_settings,
    '/manga-folders': handle_manga_folders,
    '/library-folder': handle_explorer,
    '/library-favorite': handle_explorer,
    '/library-resolve': handle_explorer,
    '/library-pick': handle_explorer,
    '/scan-manga': handle_scan_manga,
    '/export-text': handle_export_text,
    '/language-codes': handle_language_codes,
    '/ui-settings': handle_ui_settings,
    '/batch-options': handle_batch_start,
    '/batch-start': handle_batch_start,
    '/batch-status': handle_batch_start,
    '/batch-cancel': handle_batch_start,
    '/shift-card-pages': handle_shift_card_pages,
    '/subtitle-page-layout': handle_page_alignment,
    '/bookmarks': handle_bookmarks,
    '/bookmark-add': handle_bookmarks,
    '/bookmark-remove': handle_bookmarks,
    '/reading-touch': handle_reading_touch,
    '/library-import': handle_library_import,
    '/add-series-folder': handle_add_series_folder,
    '/corrections': handle_corrections,
    '/save-corrections': handle_corrections,
    '/api-translation-settings': handle_api_translation_settings,
    '/api-translation-defaults': handle_api_translation_settings,
    '/api-translation-configure': handle_api_translation_settings,
    '/api-translation-models': handle_api_translation_settings,
    '/api-translation-ready': handle_api_translation_settings,
    '/translation-start': handle_translation_start,
    '/translation-status': handle_translation_start,
    '/translation-cancel': handle_translation_start,
    '/translation-cli-ready': handle_translation_start,
    '/translation-settings': handle_translation_start,
    '/translation-configure': handle_translation_start,
    '/translation-proposals': handle_translation_start,
    '/translation-finalize': handle_translation_start,
    '/translation-review': handle_translation_start,
    '/ocr-start': handle_ocr_start,
    '/ocr-status': handle_ocr_start,
    '/ocr-cancel': handle_ocr_start,
    '/browse': handle_browse,
    '/library-categories': handle_library_categories,
    '/category-create': handle_library_categories,
    '/category-rename': handle_library_categories,
    '/category-add': handle_library_categories,
    '/category-remove': handle_library_categories,
    '/category-delete': handle_library_categories,
    '/category-restore': handle_library_categories,
    '/categories': handle_categories,
    '/create-category': handle_create_category,
    '/move-book': handle_create_category,
    '/rename-series': handle_rename_series,
    '/rename-book': handle_rename_book,
    '/delete-library': handle_delete_library,
    '/delete-book': handle_delete_book,
    '/volume-list': handle_volume_list,
    '/library-view': handle_library_view,
    '/library': handle_library,
    '/open': handle_document,
    '/load': handle_document,
    '/save': handle_document,
    '/undo-edit': handle_document,
    '/redo-edit': handle_document,
}
