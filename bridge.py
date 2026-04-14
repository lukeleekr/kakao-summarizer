"""pywebview bridge: Python methods exposed to the JS frontend."""

from __future__ import annotations


class Bridge:
    """Methods exposed to the frontend via pywebview."""

    def ping(self) -> dict:
        return {'ok': True, 'data': 'pong'}
