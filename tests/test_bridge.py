"""Tests for the pywebview bridge API."""


def test_ping_returns_ok():
    from bridge import Bridge

    bridge = Bridge()
    assert bridge.ping() == {'ok': True, 'data': 'pong'}
