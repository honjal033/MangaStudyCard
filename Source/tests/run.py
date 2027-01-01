"""Run one feature's checks, or all Python checks, without importing test scripts into the app."""
import argparse
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
GROUPS = {
 'architecture': ['test_architecture.py', 'test_bootstrap.py', 'test_updates.py'],
 'viewer': ['test_viewer_memory.py'],
 'storage': ['test_sidecar_storage.py', 'test_lazy_loading.py'],
 'subtitles': ['test_box_translation_settings.py'],
 'languages': ['test_card_languages.py'],
 'corrections': ['test_correction_editor.py', 'test_work_glossaries.py'],
 'ocr': ['test_ocr_selection.py'],
 'translation': ['test_agent_cli.py', 'test_api_batches.py', 'test_api_translation.py', 'test_openai_api.py', 'test_api_reread.py', 'test_direct_card.py', 'test_generation_choices.py', 'test_translation_processing.py'],
}
parser=argparse.ArgumentParser()
parser.add_argument('feature', choices=['all', *GROUPS], default='all', nargs='?')
args=parser.parse_args()
tests=sum(GROUPS.values(), []) if args.feature=='all' else GROUPS[args.feature]
failures=[]
for name in tests:
    result=subprocess.run([sys.executable, '-B', str(HERE/name)],cwd=HERE,capture_output=True,text=True,encoding='utf-8',errors='replace',env={**__import__('os').environ,'PYTHONIOENCODING':'utf-8'})
    print(('PASS' if result.returncode==0 else 'FAIL')+' '+name,flush=True)
    if result.returncode:
        failures.append(name)
        print((result.stdout+'\n'+result.stderr)[-2200:],flush=True)
raise SystemExit(bool(failures))
