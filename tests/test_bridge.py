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
    import webview

    captured = {}
    class FakeWindow:
        def create_file_dialog(self, *args, **kwargs):
            captured.update(kwargs)
            return ('/tmp/chat.csv',)

    bridge = Bridge()
    bridge.set_window(FakeWindow())
    result = bridge.pick_file()

    assert result['ok'] is True
    assert result['data']['path'] == '/tmp/chat.csv'
    assert captured['dialog_type'] == webview.OPEN_DIALOG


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
    import webview

    captured = {}
    class FakeWindow:
        def create_file_dialog(self, *args, **kwargs):
            captured.update(kwargs)
            return (str(tmp_path),)

    bridge = Bridge()
    bridge.set_window(FakeWindow())
    result = bridge.pick_folder()

    assert result['ok'] is True
    assert result['data']['path'] == str(tmp_path)
    assert captured['dialog_type'] == webview.FOLDER_DIALOG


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


def test_run_invokes_summarize_kakao_run(monkeypatch, tmp_path):
    from bridge import Bridge
    import summarize_kakao

    captured = {}

    def fake_run(args, on_progress=None, should_cancel=None, system_prompt=None):
        captured['provider'] = args.provider
        captured['output'] = args.output
        captured['system_prompt'] = system_prompt
        if on_progress:
            on_progress({'stage': 'done', 'message': str(tmp_path / 'result.html')})
        return tmp_path / 'result.html'

    monkeypatch.setattr(summarize_kakao, 'run', fake_run)
    monkeypatch.setenv('HOME', str(tmp_path))
    events = []

    class FakeWindow:
        def evaluate_js(self, js):
            events.append(js)

    bridge = Bridge()
    bridge.set_window(FakeWindow())
    result = bridge.run(
        {
            'file': '/tmp/chat.csv',
            'date_from': '2026-03-24',
            'date_to': '2026-03-24',
            'provider': 'deepseek',
            'model': 'deepseek-reasoner',
            'output_dir': str(tmp_path),
            'custom_prompt': '',
            'prompt_mode': 'append',
            'api_key': None,
        }
    )

    assert result['ok'] is True
    assert result['data']['html_path'] == str(tmp_path / 'result.html')
    assert captured['provider'] == 'deepseek'
    assert any('onProgress' in js for js in events)


def test_run_cancel_raises_cancelled(monkeypatch, tmp_path):
    from bridge import Bridge
    import summarize_kakao
    import threading
    import time

    started = threading.Event()

    def fake_run(args, on_progress=None, should_cancel=None, system_prompt=None):
        started.set()
        for _ in range(100):
            if should_cancel and should_cancel():
                raise summarize_kakao.CancelledError('cancelled')
            time.sleep(0.01)
        return tmp_path / 'r.html'

    monkeypatch.setattr(summarize_kakao, 'run', fake_run)
    monkeypatch.setenv('HOME', str(tmp_path))

    class FakeWindow:
        def evaluate_js(self, js):
            pass

    bridge = Bridge()
    bridge.set_window(FakeWindow())
    config = {
        'file': '/tmp/chat.csv',
        'date_from': '2026-03-24',
        'date_to': '2026-03-24',
        'provider': 'deepseek',
        'model': 'deepseek-reasoner',
        'output_dir': str(tmp_path),
        'custom_prompt': '',
        'prompt_mode': 'append',
        'api_key': None,
    }
    result_box = {}

    run_thread = threading.Thread(
        target=lambda: result_box.update(result=bridge.run(config)),
        name='bridge-run-test',
    )
    run_thread.start()
    assert started.wait(timeout=1)
    bridge.cancel()
    run_thread.join(timeout=2)

    result = result_box['result']

    assert result['ok'] is False
    assert 'cancel' in result['error'].lower()


def test_run_rejects_output_outside_home(monkeypatch):
    from bridge import Bridge
    import summarize_kakao

    called = False

    def fake_run(*args, **kwargs):
        nonlocal called
        called = True
        raise AssertionError('summarize_kakao.run should not be called')

    monkeypatch.setattr(summarize_kakao, 'run', fake_run)
    bridge = Bridge()
    result = bridge.run(
        {
            'file': '/tmp/chat.csv',
            'date_from': '2026-03-24',
            'date_to': '2026-03-24',
            'provider': 'deepseek',
            'model': 'deepseek-reasoner',
            'output_dir': '/etc',
            'custom_prompt': '',
            'prompt_mode': 'append',
            'api_key': None,
        }
    )

    assert result['ok'] is False
    assert 'home' in result['error'].lower()
    assert called is False


def test_run_passes_system_prompt_through(monkeypatch, tmp_path):
    from bridge import Bridge
    import summarize_kakao

    prompt_template = (
        Path(__file__).resolve().parent.parent / 'prompt_template.txt'
    ).read_text(encoding='utf-8')
    captured = {}

    def fake_run(args, on_progress=None, should_cancel=None, system_prompt=None):
        captured['system_prompt'] = system_prompt
        return tmp_path / 'result.html'

    monkeypatch.setattr(summarize_kakao, 'run', fake_run)
    monkeypatch.setenv('HOME', str(tmp_path))
    bridge = Bridge()

    result = bridge.run(
        {
            'file': '/tmp/chat.csv',
            'date_from': '2026-03-24',
            'date_to': '2026-03-24',
            'provider': 'deepseek',
            'model': 'deepseek-reasoner',
            'output_dir': str(tmp_path),
            'custom_prompt': 'EXTRA INSTRUCTIONS X',
            'prompt_mode': 'append',
            'api_key': None,
        }
    )

    assert result['ok'] is True
    assert captured['system_prompt'] is not None
    assert 'EXTRA INSTRUCTIONS X' in captured['system_prompt']
    assert prompt_template.splitlines()[0] in captured['system_prompt']
