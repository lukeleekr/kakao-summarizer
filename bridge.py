"""pywebview bridge: Python methods exposed to the JS frontend."""

from __future__ import annotations

import json
from pathlib import Path

SETTINGS_DIR = Path.home() / 'Library' / 'Application Support' / 'kakao-summarizer'
SETTINGS_FILE_NAME = 'settings.json'
DEFAULT_SETTINGS = {
    'provider': 'deepseek',
    'model': 'deepseek-reasoner',
    'output_dir': './output/',
    'prompt_mode': 'append',
}


class Bridge:
    """Methods exposed to the frontend via pywebview."""

    def ping(self) -> dict:
        return {'ok': True, 'data': 'pong'}

    def load_settings(self) -> dict:
        path = SETTINGS_DIR / SETTINGS_FILE_NAME
        if not path.exists():
            return {'ok': True, 'data': dict(DEFAULT_SETTINGS)}

        try:
            data = json.loads(path.read_text(encoding='utf-8'))
        except (json.JSONDecodeError, OSError) as exc:
            return {
                'ok': False,
                'error': f'Could not read settings: {exc}',
                'data': dict(DEFAULT_SETTINGS),
            }

        return {'ok': True, 'data': {**DEFAULT_SETTINGS, **data}}

    def save_settings(self, settings: dict) -> dict:
        try:
            SETTINGS_DIR.mkdir(parents=True, exist_ok=True)
            path = SETTINGS_DIR / SETTINGS_FILE_NAME
            allowed = {
                key: settings.get(key, DEFAULT_SETTINGS[key])
                for key in DEFAULT_SETTINGS
            }
            path.write_text(json.dumps(allowed, indent=2), encoding='utf-8')
            return {'ok': True}
        except OSError as exc:
            return {'ok': False, 'error': str(exc)}
