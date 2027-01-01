"""HTTP actions for diagnostic_routes.py. Token/host checks belong to app.server."""
import json
import os
import subprocess

def handle_diagnostics(app, self, args):
    action = args.get('action')
    if action == 'client-error':
        app.DIAGNOSTICS.logger.error('UI: %s', str(args.get('message', ''))[:6000])
        return self.send(b'{}', 'application/json')
    if action == 'open':
        os.startfile(str(app.DIAGNOSTICS.folder))
        return self.send(b'{}', 'application/json')
    if action == 'export':
        target = app.DIAGNOSTICS.report()
        subprocess.Popen(['explorer.exe', '/select,', str(target)])
        return self.send(json.dumps(dict(path=str(target)), ensure_ascii=False).encode(), 'application/json')
    raise ValueError('알 수 없는 진단 작업입니다.')
