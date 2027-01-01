"""Import the real entry point with the packaged, isolated Python; use temporary state."""
from support import SOURCE
import json
import os
import subprocess
import tempfile
import unittest


class BootstrapTests(unittest.TestCase):
    def test_shared_resources_are_scoped_to_personal_copy(self):
        from pathlib import Path
        from unittest.mock import patch
        from core.worker_runtime import WorkerRuntime
        from features.ai_tasks.model_install import Installer, dictionary_dir
        from app.storage_paths import storage_paths
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, LOCALAPPDATA=tmp):
            root = Path(tmp).resolve()
            personal, clean = root/'개인용/System', root/'배포용/System'
            for system in (personal, clean):
                system.mkdir(parents=True)
                (system/'App.zip').touch()
            ocr = root/'개발자용/OCR'
            packages = ocr/'Runtime/Lib/site-packages'
            dic = packages/'unidic_lite'
            profile = root/'MangaStudyCard/paths.json'
            profile.parent.mkdir()
            profile.write_text(json.dumps(dict(app=str(ocr.parent), portable=str(personal.parent),
                data=str(root/'data'), config=str(root/'config'), portable_ocr=str(ocr),
                portable_unidic=str(dic))), encoding='utf8')
            self.assertEqual(storage_paths(personal), (root/'data', root/'config'))
            self.assertEqual(storage_paths(clean), (clean/'Data', clean/'Configs'))
            for group in ('ja','en','shared'):
                self.assertEqual(WorkerRuntime(personal).ocr_folder(group), ocr/'Models')
                self.assertEqual(WorkerRuntime(clean).ocr_folder(group), clean.parent/'Models/OCR'/group)
            self.assertIn(packages, WorkerRuntime(personal).import_paths())
            self.assertNotIn(packages, WorkerRuntime(clean).import_paths())
            self.assertEqual(dictionary_dir(personal), dic)
            self.assertFalse(Installer(clean).status()['shared'])
            for model in ('ja','en','unidic'):
                with self.assertRaisesRegex(ValueError, '공유'):
                    Installer(personal).start(model)
            self.assertFalse(ocr.exists())
            self.assertFalse((personal.parent/'Models').exists())

    def test_shared_worker_python_reads_app_paths_with_spaces(self):
        from core.worker_runtime import WorkerRuntime
        from pathlib import Path
        runtime = WorkerRuntime(SOURCE.parent)
        self.assertEqual(runtime.python, SOURCE.parent / 'Runtime/python.exe')
        with tempfile.TemporaryDirectory(prefix='작업 경로 ') as tmp:
            script = Path(tmp) / 'worker probe.py'
            script.write_text("""import json, sys
from features.translation.providers import local, codex_cli, grok_cli, agent_cli
from features.ocr import ai
from PIL import Image
print(json.dumps([sys.executable,sys.argv[0],sys.stdin.readline().strip(),'torch' in sys.modules]))
""", encoding='utf-8')
            run = subprocess.run(runtime.command(script), cwd=tmp, input='작동 확인', capture_output=True,
                                 text=True, encoding='utf-8', timeout=30)
            self.assertEqual(run.returncode, 0, run.stderr)
            executable, path, line, torch = json.loads(run.stdout)
            self.assertEqual(Path(executable), runtime.python)
            self.assertEqual(Path(path), script)
            self.assertEqual(line, '작동 확인')
            self.assertFalse(torch)

    def test_model_and_per_model_executable_follow_moved_app(self):
        from pathlib import Path
        from types import SimpleNamespace
        from features.translation.jobs import TranslationJobs
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            app = root / 'Viewer'
            models = app / 'Models'
            models.mkdir(parents=True)
            external = root / 'external.exe'
            for path in (models/'a.gguf', models/'b.gguf', app/'engine.exe', external):
                path.touch()
            jobs = TranslationJobs(SimpleNamespace(APP=app, CONFIG=app/'Configs'))
            jobs.config_path.parent.mkdir()
            jobs.config_path.write_text(json.dumps(dict(name='a', model='../Models/a.gguf',
                executable='../engine.exe', model_folder='../Models')))
            self.assertEqual(jobs.resolve_config(jobs.settings())['model'], str(models/'a.gguf'))
            jobs.configure(dict(name='b', model=str(models/'b.gguf'), executable=str(external)))
            saved = json.loads(jobs.config_path.read_text('utf-8'))
            self.assertEqual(saved['model'], str(Path('Models/b.gguf')))
            self.assertEqual(saved['model_folder'], 'Models')
            self.assertEqual(saved['executable'], str(external))
            self.assertNotIn(str(app).lower(), str(saved).replace('\\\\','\\').lower())
            moved = app.rename(root / '이동 후')
            jobs = TranslationJobs(SimpleNamespace(APP=moved, CONFIG=moved/'Configs'))
            self.assertEqual(len(jobs.settings_for_ui()['models']), 2)
            self.assertEqual(jobs.resolve_config(jobs.settings())['executable'], str(external))
            other = jobs.local_config(str(moved/'Models/a.gguf'))
            self.assertEqual(jobs.resolve_config(other)['executable'], str(moved/'engine.exe'))

    def test_portable_storage_and_installation_override(self):
        from pathlib import Path
        from unittest.mock import patch
        from app.context import Application
        from features.translation.jobs import TranslationJobs
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {'LOCALAPPDATA': tmp}):
            root = Path(tmp)
            from support import create_test_app
            diagnostics = create_test_app().DIAGNOSTICS
            app = Application(root / 'Viewer/Source', diagnostics)
            app.initialize_reader()
            self.assertTrue((app.DATA / 'reader.sqlite').is_file())
            self.assertEqual(app.api_translation_settings('openai').path.parent, app.CONFIG)
            self.assertEqual(app.DATA, root / 'Viewer/Data/library')
            self.assertEqual(app.CONFIG, root / 'Viewer/Configs')
            jobs = TranslationJobs(app)
            self.assertEqual(jobs.settings_for_ui()['active_model_path'], '')
            folder = app.APP / 'Models'
            folder.mkdir(parents=True)
            model, exe = folder / 'fixture.gguf', folder / 'fixture.exe'
            model.touch()
            exe.touch()
            jobs.configure(dict(name='fixture', executable=str(exe), model=str(model)))
            self.assertEqual(jobs.settings_for_ui()['active_model_path'], str(model))
            file = root / 'MangaStudyCard/paths.json'
            file.parent.mkdir()
            file.write_text(json.dumps(dict(app=str(app.APP), data=str(root/'books'), config=str(root/'options'), portable=str(root/'Beta'))))
            custom = Application(app.ROOT, diagnostics)
            self.assertEqual(custom.DATA, root / 'books/library')
            self.assertEqual(custom.CONFIG, root / 'options')
            self.assertEqual(Application(root/'Beta/Source', diagnostics).DATA, custom.DATA)
            self.assertEqual(Application(root/'Copy/Source', diagnostics).CONFIG, root/'Copy/Configs')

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
