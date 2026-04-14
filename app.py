"""Entry point for the Kakao Summarizer desktop app."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import webview

from bridge import Bridge


def _resource_dir() -> Path:
    """Resolve the bundled web/ directory for source and frozen builds."""
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS) / "web"
    return Path(__file__).parent / "web"


def _load_env_files() -> None:
    """Populate os.environ from .env files so Finder-launched .app has API keys.

    macOS GUI apps don't inherit shell env (~/.zshenv, ~/.zshrc). Check these
    locations in order and merge; existing os.environ values win.
    """
    candidates = [
        Path(__file__).parent / ".env",
        Path.home() / ".kakao-summarizer.env",
        Path.home() / ".env",
    ]
    for path in candidates:
        if not path.is_file():
            continue
        try:
            for line in path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, value = line.partition("=")
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                if key and key not in os.environ:
                    os.environ[key] = value
        except OSError:
            continue


def main() -> None:
    _load_env_files()
    bridge = Bridge()
    index_html = _resource_dir() / "index.html"
    window = webview.create_window(
        title="Kakao Summarizer",
        url=str(index_html),
        js_api=bridge,
        width=720,
        height=880,
        min_size=(560, 680),
        background_color="#FEE500",
    )
    bridge.set_window(window)
    webview.start()


if __name__ == "__main__":
    main()
