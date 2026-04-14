"""Entry point for the Kakao Summarizer desktop app."""

from __future__ import annotations

import sys
from pathlib import Path

import webview

from bridge import Bridge


def _resource_dir() -> Path:
    """Resolve the bundled web/ directory for source and frozen builds."""
    if getattr(sys, 'frozen', False):
        return Path(sys._MEIPASS) / 'web'
    return Path(__file__).parent / 'web'


def main() -> None:
    bridge = Bridge()
    index_html = _resource_dir() / 'index.html'
    window = webview.create_window(
        title='Kakao Summarizer',
        url=str(index_html),
        js_api=bridge,
        width=720,
        height=880,
        min_size=(560, 680),
        background_color='#FEE500',
    )
    bridge.set_window(window)
    webview.start()


if __name__ == '__main__':
    main()
