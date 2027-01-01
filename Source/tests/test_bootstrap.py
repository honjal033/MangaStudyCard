"""Import the real entry point with the packaged, isolated Python; use temporary state."""
from support import SOURCE
import json
import os
import subprocess
import tempfile
import unittest


class BootstrapTests(unittest.TestCase):
    def test_embedded_runtime_imports_and_initializes_without_models(self):
        runtime=SOURCE.parent/'Runtime/python.exe'
        self.assertTrue(runtime.is_file())
        script='''
import json, logging, runpy, sys, types
from pathlib import Path
entry=runpy.run_path(sys.argv[1],run_name='bootstrap_check')
app=entry['create_app'](diagnostics=types.SimpleNamespace(logger=logging.getLogger('bootstrap-check')))
base=Path(sys.argv[2]);app.APP=base/'app';app.USER_DATA=base/'user';app.DATA=base/'db';app.CONFIG=base/'config';app.EXPORT=base/'cards'
app.initialize_reader()
from unittest.mock import patch
from features.translation.providers import codex_cli, grok_cli
for engine, provider in [('codex', codex_cli), ('grok', grok_cli)]:
    with patch.object(provider,'find_executable',return_value='fixture-cli'), patch.object(provider.subprocess,'run') as invoke:
        invoke.return_value.returncode=0
        invoke.return_value.stdout='grok fixture'
        invoke.return_value.stderr=''
        assert app.TRANSLATOR.cli_ready({'engine':engine})=={'ready':True}
from app.assets import render_shell
html=render_shell(app.ROOT,app.TOKEN)
assert '<!-- view:' not in html and '__TOKEN__' not in html
assert app.library_entries()==[]
assert not any(name=='torch' or name.startswith('transformers') or name=='fugashi' for name in sys.modules)
print(json.dumps({'ok':True,'html_bytes':len(html),'models_loaded':False}))
'''
        with tempfile.TemporaryDirectory() as tmp:
            result=subprocess.run([str(runtime),'-I','-B','-c',script,str(SOURCE/'reader.py'),tmp],capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=20,env={**os.environ,'PYTHONIOENCODING':'utf-8'})
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertTrue(json.loads(result.stdout)['ok'])

if __name__=='__main__':unittest.main()
