"""Headless browser scenarios; each uses a temporary browser profile and fake data/API."""
import argparse
import os
import subprocess
import sys
from pathlib import Path

SCENARIOS=['startup','layout','visibility','requested','optional-rules','links','group-links','editing-tools','inline-text','arrangement-help','page-seam','rule-four','panel','lazy-library','library-import','pan','comparison-close','card-files','corrections','card-region','box-eyedropper','languages','spread-settings','api-workflow','lifecycle','dialog-actions','volume-transition']
SCENARIOS.extend(['page-alignment','direct-card'])
parser=argparse.ArgumentParser()
parser.add_argument('scenarios',nargs='*',choices=SCENARIOS)
args=parser.parse_args()
failed=[]
for scenario in args.scenarios or SCENARIOS:
    result=subprocess.run([sys.executable,'-B',str(Path(__file__).with_name('test_balloon_ui.py')),'--'+scenario],capture_output=True,text=True,encoding='utf-8',errors='replace',env={**os.environ,'PYTHONIOENCODING':'utf-8'})
    print(('FAIL' if result.returncode else 'PASS')+' '+scenario,flush=True)
    if result.returncode:
        failed.append(scenario)
        print((result.stdout+'\n'+result.stderr)[-3000:],flush=True)
raise SystemExit(bool(failed))
