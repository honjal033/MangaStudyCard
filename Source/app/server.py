"""Loopback-only HTTP transport; feature logic lives in feature routes."""
import json
import zipfile
from pathlib import Path
from contextlib import closing
from http.server import BaseHTTPRequestHandler
from app.routes import ROUTES
from app.guards import check_request
from core.card_schema import ConfirmationRequired
from core.card_storage import SubtitleChoiceRequired

class Handler(BaseHTTPRequestHandler):
    def parse_request(self):
        if not super().parse_request():
            return False
        if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
            self.send_error(403)
            return False
        return True

    def send(self, body, kind, status=200, cache_control='no-store'):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Cache-Control", cache_control)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        app = self.application
        try:
            from app.assets import resource
            asset = resource(app.ROOT, self.path, app.TOKEN)
            if asset is not None:
                if self.path.startswith('/app/reader-ui.'):
                    return self.send(*asset, cache_control='private, max-age=31536000, immutable')
                return self.send(*asset)
            if self.path.startswith(("/image/", "/alignment-image/")):
                # The query distinguishes browser images. Only registered page indices select files.
                _, _, book, idx = self.path.partition('?')[0].split("/")
                with closing(app.db()) as conn:
                    source, refs = conn.execute("select source,refs from books where id=?", (book,)).fetchone()
                path = Path(source)
                # The alignment editor can preview a changed image list before the edit is saved.
                registered = json.loads(refs)
                ref = (app.pages(path, preferred=registered) if self.path.startswith('/alignment-image/') else registered)[int(idx)]
                if path.is_dir() or path.suffix.lower() in app.EXT:
                    image = ((path / ref) if path.is_dir() else path).read_bytes()
                else:
                    with zipfile.ZipFile(path) as z:
                        image = z.read(ref)
                return self.send(image, "image/" + {"jpg":"jpeg"}.get(Path(ref).suffix[1:].lower(), Path(ref).suffix[1:].lower()))
            self.send(b"", "text/plain", 404)
        except Exception:
            app.DIAGNOSTICS.logger.exception("GET failed: %s", self.path.split("?")[0])
            self.send(b"Image unavailable", "text/plain", 404)

    def do_POST(self):
        app = self.application
        if self.headers.get('X-Reader') != app.TOKEN:
            return self.send(b'', 'text/plain', 403)
        try:
            args = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            action = ROUTES.get(self.path)
            if action is None:
                raise ValueError('알 수 없는 요청')
            check_request(app, self, args)
            if self.path in ('/open','/load','/card-file-link','/card-file-auto','/subtitle-preview'):
                app.subtitle_request.approval = self.headers.get('X-Subtitle-Upgrade','')
                app.subtitle_request.choice = self.headers.get('X-Subtitle-Choice','')
                # /load also refreshes the current view after edits and on focus.
                app.subtitle_request.opening = self.path in ('/open','/subtitle-preview') or (
                    self.path == '/load' and (args.get('offer_alignment') is True
                    or 'bookmark_page' in args or 'volume_direction' in args))
                try:
                    action(app, self, args)
                finally:
                    del app.subtitle_request.approval
                    del app.subtitle_request.choice
                    del app.subtitle_request.opening
            else:
                action(app, self, args)
        except SubtitleChoiceRequired as prompt:
            self.send(json.dumps(dict(subtitle_choice=prompt.details)).encode(), 'application/json')
        except ConfirmationRequired as prompt:
            self.send(json.dumps(dict(subtitle_upgrade=prompt.details)).encode(), 'application/json')
        except Exception as exc:
            app.DIAGNOSTICS.logger.exception('POST failed: %s', self.path)
            self.send(str(exc).encode(), 'text/plain; charset=utf-8', 400)
