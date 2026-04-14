"""Tests for the pywebview bridge API."""

from pathlib import Path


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


def test_parse_preview_returns_counts_and_samples(sample_csv_path):
    from bridge import Bridge

    bridge = Bridge()
    result = bridge.parse_preview(str(sample_csv_path), '2026-03-24', '2026-03-24')

    assert result['ok'] is True
    data = result['data']
    assert data['total_parsed'] > 0
    assert data['date_matched'] > 0
    assert data['date_matched'] <= data['total_parsed']
    assert data['room_name']
    assert data['first_sample']
    assert data['last_sample']
    assert isinstance(data['first_sample'], str)
    assert '{' not in data['first_sample']
    assert "'message':" not in data['first_sample']


def test_parse_preview_zero_matches_on_out_of_range(sample_csv_path):
    from bridge import Bridge

    bridge = Bridge()
    result = bridge.parse_preview(str(sample_csv_path), '2099-01-01', '2099-01-02')

    assert result['ok'] is True
    assert result['data']['date_matched'] == 0


def test_parse_preview_missing_file():
    from bridge import Bridge

    bridge = Bridge()
    result = bridge.parse_preview('/nonexistent/path.csv', '2026-01-01', '2026-01-02')

    assert result['ok'] is False
    assert 'not found' in result['error'].lower() or 'no such' in result['error'].lower()


def test_parse_preview_md_file_support():
    from bridge import Bridge

    md_fixture = Path(__file__).parent / 'fixtures' / 'sample_chat.md'
    bridge = Bridge()
    result = bridge.parse_preview(str(md_fixture), '2020-01-01', '2099-12-31')

    assert result['ok'] is True, f"Expected ok=True, got error: {result.get('error')}"
    assert result['data']['total_parsed'] > 0
