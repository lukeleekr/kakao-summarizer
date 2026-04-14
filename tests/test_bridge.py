"""Tests for the pywebview bridge API."""


def test_ping_returns_ok():
    from bridge import Bridge

    bridge = Bridge()
    assert bridge.ping() == {'ok': True, 'data': 'pong'}


def test_load_settings_returns_defaults_when_missing(tmp_path, monkeypatch):
    from bridge import Bridge

    monkeypatch.setattr('bridge.SETTINGS_DIR', tmp_path / 'cfg')
    bridge = Bridge()

    result = bridge.load_settings()

    assert result['ok'] is True
    assert result['data']['provider'] == 'deepseek'
    assert result['data']['model'] == 'deepseek-reasoner'
    assert result['data']['output_dir'] == './output/'
    assert result['data']['prompt_mode'] == 'append'


def test_save_then_load_settings_roundtrip(tmp_path, monkeypatch):
    from bridge import Bridge

    monkeypatch.setattr('bridge.SETTINGS_DIR', tmp_path / 'cfg')
    bridge = Bridge()

    bridge.save_settings(
        {
            'provider': 'ollama',
            'model': 'qwen3.5:35b',
            'output_dir': '/tmp/out',
            'prompt_mode': 'replace',
        }
    )
    result = bridge.load_settings()

    assert result['data']['provider'] == 'ollama'
    assert result['data']['model'] == 'qwen3.5:35b'
    assert result['data']['output_dir'] == '/tmp/out'
    assert result['data']['prompt_mode'] == 'replace'
