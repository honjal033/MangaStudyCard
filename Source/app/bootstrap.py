"""Create one application instance or launch its local server."""
import subprocess
import sys
from pathlib import Path
from http.server import HTTPServer
from app.context import Application

def create_app(diagnostics=None):
    return Application(Path(__file__).resolve().parents[1], diagnostics=diagnostics)

def main():
    app = create_app()
    if '--serve' not in sys.argv:
        subprocess.Popen([str(app.APP / 'MangaStudyCard.exe'), *sys.argv[1:]])
        return
    app.initialize_reader()
    server = HTTPServer(('127.0.0.1', 0), app.Handler)
    print(f'http://127.0.0.1:{server.server_port}/', flush=True)
    server.serve_forever()
