"""Portable defaults, with an optional Windows user override for one installation."""
import json
import os
from pathlib import Path


def storage_paths(app):
    app = Path(app).resolve()
    defaults = app / 'Data', app / 'Configs'
    if not os.environ.get('LOCALAPPDATA'):
        return defaults
    file = Path(os.environ['LOCALAPPDATA']) / 'MangaStudyCard' / 'paths.json'
    try:
        paths = json.loads(file.read_text('utf-8-sig'))
    except FileNotFoundError:
        return defaults
    if app not in (Path(paths['app']), Path(paths.get('portable', paths['app']))):
        return defaults
    data, config = Path(paths['data']), Path(paths['config'])
    if not data.is_absolute() or not config.is_absolute():
        raise ValueError(f'저장 폴더의 전체 경로를 확인해 주세요. {file}')
    return data, config


if __name__ == '__main__':
    logs = storage_paths(Path(__file__).resolve().parents[2])[0] / 'logs'
    logs.mkdir(parents=True, exist_ok=True)
    os.startfile(logs)
