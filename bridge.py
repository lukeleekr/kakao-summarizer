"""pywebview bridge: Python methods exposed to the JS frontend."""

from __future__ import annotations

import json
from pathlib import Path

import webview

SETTINGS_DIR = Path.home() / 'Library' / 'Application Support' / 'kakao-summarizer'
SETTINGS_FILE_NAME = 'settings.json'
DEFAULT_SETTINGS = {
    'provider': 'deepseek',
    'model': 'deepseek-reasoner',
    'output_dir': './output/',
    'prompt_mode': 'append',
}
OLLAMA_FALLBACK = ['qwen3.5:35b', 'gemma3:27b']
OLLAMA_TIMEOUT_SECONDS = 2


class Bridge:
    """Methods exposed to the frontend via pywebview."""

    def __init__(self) -> None:
        self._window = None

    def ping(self) -> dict:
        return {'ok': True, 'data': 'pong'}

    def set_window(self, window) -> None:
        self._window = window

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

    def parse_preview(self, file_path: str, date_from: str, date_to: str) -> dict:
        from summarize_kakao import extract_room_name, filter_by_date, load_input_file

        try:
            all_messages = load_input_file(file_path)
        except FileNotFoundError as exc:
            return {'ok': False, 'error': str(exc)}
        except ValueError as exc:
            return {'ok': False, 'error': f'Parse failure: {exc}'}

        matched = filter_by_date(all_messages, date_from=date_from, date_to=date_to)

        def _sample(message: object) -> str:
            if not message:
                return ''
            if isinstance(message, dict):
                return (message.get('message') or '')[:120]
            return str(message)[:120]

        return {
            'ok': True,
            'data': {
                'room_name': extract_room_name(file_path),
                'total_parsed': len(all_messages),
                'date_matched': len(matched),
                'first_sample': _sample(matched[0]) if matched else '',
                'last_sample': _sample(matched[-1]) if matched else '',
            },
        }

    def list_ollama_models(self) -> dict:
        import subprocess

        try:
            result = subprocess.run(
                ['ollama', 'list'],
                capture_output=True,
                text=True,
                timeout=OLLAMA_TIMEOUT_SECONDS,
            )
        except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
            return {
                'ok': True,
                'data': {'models': list(OLLAMA_FALLBACK), 'fallback': True},
            }

        lines = [line.strip() for line in (result.stdout or '').splitlines() if line.strip()]
        models: list[str] = []
        for line in lines[1:]:
            parts = line.split()
            if parts:
                models.append(parts[0])

        if not models:
            return {
                'ok': True,
                'data': {'models': list(OLLAMA_FALLBACK), 'fallback': True},
            }

        return {'ok': True, 'data': {'models': models, 'fallback': False}}

    def pick_file(self) -> dict:
        if self._window is None:
            return {'ok': False, 'error': 'Window not attached'}

        result = self._window.create_file_dialog(
            dialog_type=webview.OPEN_DIALOG,
            allow_multiple=False,
            file_types=('Chat files (*.csv;*.txt;*.md;*.zip)',),
        )
        if not result:
            return {'ok': False, 'error': 'Cancelled'}
        return {'ok': True, 'data': {'path': result[0]}}

    def pick_folder(self, start: str | None = None) -> dict:
        if self._window is None:
            return {'ok': False, 'error': 'Window not attached'}

        result = self._window.create_file_dialog(
            dialog_type=webview.FOLDER_DIALOG,
            directory=start or str(Path.home()),
        )
        if not result:
            return {'ok': False, 'error': 'Cancelled'}
        return {'ok': True, 'data': {'path': result[0]}}

    def validate_output_path(self, path: str) -> dict:
        try:
            resolved = Path(path).expanduser().resolve()
            home = Path.home().resolve()
            if not (resolved == home or resolved.is_relative_to(home)):
                return {
                    'ok': False,
                    'error': f'Output must be under your home directory ({home})',
                }
            return {'ok': True, 'data': {'path': str(resolved)}}
        except (OSError, ValueError) as exc:
            return {'ok': False, 'error': str(exc)}

    def open_html(self, path: str) -> dict:
        import webbrowser

        html_path = Path(path)
        if not html_path.exists():
            return {'ok': False, 'error': f'File not found: {path}'}

        webbrowser.open(f'file://{html_path.resolve()}')
        return {'ok': True}

    def reveal(self, path: str) -> dict:
        import subprocess

        html_path = Path(path)
        if not html_path.exists():
            return {'ok': False, 'error': f'File not found: {path}'}

        subprocess.run(['open', '-R', str(html_path.resolve())])
        return {'ok': True}
