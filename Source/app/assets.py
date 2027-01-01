"""UI composition and an explicit resource allowlist. No arbitrary file serving."""
import hashlib
import json
import re
import zipfile
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if ROOT.is_file():
    ROOT = zipfile.Path(ROOT)
SCRIPTS = json.loads((ROOT / 'app/frontend.json').read_text('utf-8'))
PUBLIC = {'/' + path: path for path in SCRIPTS}
PUBLIC.update({'/ui/shell.css': 'ui/shell.css', '/features/subtitles/style.css': 'features/subtitles/style.css',
               '/features/translation/style.css': 'features/translation/style.css',
               '/fonts/SourceHanSansKR-Regular.otf': 'assets/fonts/SourceHanSansKR-Regular.otf'})
PAGES = {'/correction-editor': 'features/corrections/editor.html', '/progress': 'features/ai_tasks/progress.html'}

@lru_cache(maxsize=1)
def script_bundle(root):
    # Preserve statement boundaries between modules and share the same URL across reader windows.
    body = b'\n;\n'.join((root / path).read_bytes() for path in SCRIPTS)
    digest = hashlib.sha256(body).hexdigest()
    return f'/app/reader-ui.{digest}.js', body

def render_shell(root, token):
    """Assemble feature-owned markup in its original DOM order, before scripts execute."""
    shell = (root / 'reader.html').read_text('utf-8')
    fragments = {}
    def include(match):
        file, name = match.groups()
        if file not in fragments:
            text = (root / file).read_text('utf-8')
            fragments[file] = dict(re.findall(r'<!-- fragment:(\w+) -->\n([\s\S]*?)\n<!-- /fragment:\1 -->', text))
        return fragments[file][name]
    shell = re.sub(r'<!-- view:([a-z_/]+\.html)#(\w+) -->', include, shell)
    url, _ = script_bundle(root)
    scripts = f'<script src="{url}"></script>'
    return shell.replace('<!-- scripts -->', scripts).replace('__TOKEN__', token)

def resource(root, url, token):
    if isinstance(ROOT, zipfile.Path):
        root = ROOT
    if url == '/':
        return render_shell(root, token).encode(), 'text/html; charset=utf-8'
    if url.startswith('/app/reader-ui.'):
        bundle_url, body = script_bundle(root)
        if url == bundle_url:
            return body, 'text/javascript; charset=utf-8'
    if url in PAGES:
        return (root / PAGES[url]).read_text('utf-8-sig').replace('__TOKEN__', token).encode(), 'text/html; charset=utf-8'
    path = PUBLIC.get(url)
    if path is None:
        return None
    kind = {'.js': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8', '.otf': 'font/otf'}[Path(path).suffix]
    return (root / path).read_bytes(), kind
