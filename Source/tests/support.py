"""Isolated fixtures; production modules never depend on this compatibility layer."""
import importlib
import logging
import sys
import types
from pathlib import Path
SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE))
sys.modules['box_translation_settings'] = importlib.import_module('features.subtitles.settings')
sys.modules['card_languages'] = importlib.import_module('features.languages.service')
sys.modules['ocr_jobs'] = importlib.import_module('features.ocr.jobs')
sys.modules['ocr_worker'] = importlib.import_module('features.ocr.worker')
sys.modules['translation_jobs'] = importlib.import_module('features.translation.jobs')
sys.modules['translation_worker'] = importlib.import_module('features.translation.providers.local')
sys.modules['api_translation'] = importlib.import_module('features.translation.providers.xai')
sys.modules['japanese_reading'] = importlib.import_module('features.translation.reading')
sys.modules['batch_jobs'] = importlib.import_module('features.ai_tasks.jobs')
sys.modules['card_storage'] = importlib.import_module('core.card_storage')
sys.modules['correction_storage'] = importlib.import_module('features.corrections.storage')
sys.modules['dataset_proper_nouns'] = importlib.import_module('tools.datasets.proper_nouns')
from app.bootstrap import create_app
sys.modules['build_translation_dataset'] = importlib.import_module('tools.datasets.build')

def create_test_app():
    return create_app(diagnostics=types.SimpleNamespace(logger=logging.getLogger('msc-test')))
