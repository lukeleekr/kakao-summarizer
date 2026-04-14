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


def test_list_ollama_models_parses_output(monkeypatch):
    from bridge import Bridge
    import subprocess

    fake_out = (
        'NAME               ID        SIZE      MODIFIED\n'
        'qwen3.5:35b        abc       22 GB     2 days ago\n'
        'gemma3:27b         def       17 GB     1 week ago\n'
    )

    class FakeResult:
        stdout = fake_out
        returncode = 0

    monkeypatch.setattr(subprocess, 'run', lambda *args, **kwargs: FakeResult())
    bridge = Bridge()
    result = bridge.list_ollama_models()

    assert result['ok'] is True
    assert 'qwen3.5:35b' in result['data']['models']
    assert 'gemma3:27b' in result['data']['models']


def test_list_ollama_models_fallback_on_error(monkeypatch):
    from bridge import Bridge
    import subprocess

    def boom(*args, **kwargs):
        raise FileNotFoundError('ollama not installed')

    monkeypatch.setattr(subprocess, 'run', boom)
    bridge = Bridge()
    result = bridge.list_ollama_models()

    assert result['ok'] is True
    assert result['data']['models'] == ['qwen3.5:35b', 'gemma3:27b']
    assert result['data']['fallback'] is True


def test_list_ollama_models_fallback_on_timeout(monkeypatch):
    from bridge import Bridge
    import subprocess

    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd='ollama', timeout=2)

    monkeypatch.setattr(subprocess, 'run', timeout)
    bridge = Bridge()
    result = bridge.list_ollama_models()

    assert result['ok'] is True
    assert result['data']['fallback'] is True


def test_pick_file_returns_path():
    from bridge import Bridge

    class FakeWindow:
        def create_file_dialog(self, *args, **kwargs):
            return ('/tmp/chat.csv',)

    bridge = Bridge()
    bridge.set_window(FakeWindow())
    result = bridge.pick_file()

    assert result['ok'] is True
    assert result['data']['path'] == '/tmp/chat.csv'


def test_pick_file_cancelled():
    from bridge import Bridge

    class FakeWindow:
        def create_file_dialog(self, *args, **kwargs):
            return None

    bridge = Bridge()
    bridge.set_window(FakeWindow())
    result = bridge.pick_file()

    assert result['ok'] is False
    assert 'cancel' in result['error'].lower()


def test_pick_folder_returns_path(tmp_path):
    from bridge import Bridge

    class FakeWindow:
        def create_file_dialog(self, *args, **kwargs):
            return (str(tmp_path),)

    bridge = Bridge()
    bridge.set_window(FakeWindow())
    result = bridge.pick_folder()

    assert result['ok'] is True
    assert result['data']['path'] == str(tmp_path)


def test_validate_output_path_rejects_traversal():
    from bridge import Bridge

    bridge = Bridge()
    result = bridge.validate_output_path('/etc')

    assert result['ok'] is False
    assert 'home' in result['error'].lower()


def test_validate_output_path_accepts_home_subdir(tmp_path, monkeypatch):
    from bridge import Bridge

    monkeypatch.setenv('HOME', str(tmp_path))
    bridge = Bridge()
    result = bridge.validate_output_path(str(tmp_path / 'output'))

    assert result['ok'] is True


def test_open_html_calls_webbrowser(monkeypatch, tmp_path):
    from bridge import Bridge

    calls: list[str] = []
    monkeypatch.setattr('webbrowser.open', lambda url: calls.append(url) or True)
    html_path = tmp_path / 'summary.html'
    html_path.write_text('<html></html>', encoding='utf-8')

    bridge = Bridge()
    result = bridge.open_html(str(html_path))

    assert result['ok'] is True
    assert str(html_path) in calls[0]


def test_reveal_uses_open_dash_R(monkeypatch, tmp_path):
    from bridge import Bridge
    import subprocess

    called = []

    def fake_run(args, **kwargs):
        called.append(args)

        class Result:
            returncode = 0

        return Result()

    monkeypatch.setattr(subprocess, 'run', fake_run)
    html_path = tmp_path / 'summary.html'
    html_path.write_text('x', encoding='utf-8')

    bridge = Bridge()
    result = bridge.reveal(str(html_path))

    assert result['ok'] is True
    assert called[0][:2] == ['open', '-R']
    assert called[0][2] == str(html_path)
