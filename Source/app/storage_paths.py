"""Portable defaults, with an optional Windows user override for one installation."""
import json
import os
from pathlib import Path


def installation_profile(app):
    """An unrelated portable copy must never inherit the local user's overrides."""
    app = Path(app).resolve()
    if not os.environ.get('LOCALAPPDATA'):
        return {}
    file = Path(os.environ['LOCALAPPDATA']) / 'MangaStudyCard' / 'paths.json'
    try:
        paths = json.loads(file.read_text('utf-8-sig'))
    except FileNotFoundError:
        return {}
    if (app / 'App.zip').is_file():
        app = app.parent
    if app not in (Path(paths['app']), Path(paths.get('portable', paths['app']))):
        return {}
    return paths


def storage_paths(app):
    app = Path(app).resolve()
    paths = installation_profile(app)
    if not paths:
        return app / 'Data', app / 'Configs'
    data, config = Path(paths['data']), Path(paths['config'])
    if not data.is_absolute() or not config.is_absolute():
        raise ValueError(f'저장 폴더의 전체 경로를 확인해 주세요. {file}')
    return data, config


if __name__ == '__main__':
    logs = storage_paths(Path(__file__).resolve().parents[2])[0] / 'logs'
    logs.mkdir(parents=True, exist_ok=True)
    os.startfile(logs)
