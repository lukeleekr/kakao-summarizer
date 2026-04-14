# Desktop UI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a double-clickable macOS `.app` that wraps the existing `summarize_kakao.py` CLI with a single-form-scroll, KakaoTalk-yellow GUI.

**Architecture:** `pywebview` shell (native WKWebView) hosts an HTML/CSS/JS frontend; a Python `bridge.py` module exposes methods the frontend calls via `window.pywebview.api`. `summarize_kakao.py` gains a single `run()` entry point but keeps its CLI behavior. `pyinstaller` packages the whole thing as `.app`.

**Tech Stack:** Python 3.11+, `pywebview`, `pyinstaller`, existing deps (`openai`/DeepSeek, `anthropic`, `ollama`, `markdown`, `rich`). Frontend vanilla HTML/CSS/JS, no framework.

**Reference Spec:** `docs/superpowers/specs/2026-04-14-desktop-ui-design.md`

---

## Task 1: Add pywebview + pyinstaller dependencies

**Files:**
- Modify: `requirements.txt`
- Modify: `pyproject.toml`

- [ ] **Step 1: Add deps to `requirements.txt`**

Append two lines to `requirements.txt`:

```
pywebview
pyinstaller
```

- [ ] **Step 2: Install via uv**

Run: `uv pip install -r requirements.txt`
Expected: pywebview and pyinstaller resolve and install without error.

- [ ] **Step 3: Verify pywebview imports**

Run: `uv run python -c "import webview; print(webview.__version__)"`
Expected: prints a version number (e.g., `5.x`).

- [ ] **Step 4: Commit**

```bash
git add requirements.txt
git commit -m "chore: add pywebview and pyinstaller deps for desktop UI"
```

---

## Task 2: Extract `run()` from `summarize_kakao.main()`

**Goal:** Make the summarization flow callable from Python (not just CLI) with optional progress and cancel hooks, while keeping CLI behavior identical.

**Files:**
- Modify: `summarize_kakao.py:1065-1199` (function `main`)
- Test: `tests/test_run_api.py` (new)

- [ ] **Step 1: Write the failing test**

Create `tests/test_run_api.py`:

```python
"""Tests for the library-callable run() entry point."""
from pathlib import Path
from unittest.mock import patch
import pytest


def test_run_returns_output_path(sample_csv_path, tmp_path):
    from summarize_kakao import run
    from argparse import Namespace

    args = Namespace(
        file=str(sample_csv_path),
        date="2026-03-24",
        date_from=None,
        date_to=None,
        output=str(tmp_path),
        provider="ollama",
        model="qwen3.5:35b",
        api_key=None,
        num_ctx=131072,
        verbose=False,
        paste=False,
    )

    with patch("summarize_kakao.summarize", return_value="# title\n\n## 1. topic\nbody."), \
         patch("summarize_kakao._validate_ollama", return_value=None):
        path = run(args)

    assert isinstance(path, Path)
    assert path.exists()
    assert path.suffix == ".html"
    assert str(tmp_path) in str(path)


def test_run_invokes_on_progress(sample_csv_path, tmp_path):
    from summarize_kakao import run
    from argparse import Namespace

    events = []
    args = Namespace(
        file=str(sample_csv_path), date="2026-03-24", date_from=None, date_to=None,
        output=str(tmp_path), provider="ollama", model="qwen3.5:35b",
        api_key=None, num_ctx=131072, verbose=False, paste=False,
    )

    with patch("summarize_kakao.summarize", return_value="# t\n\n## 1. x\ny."), \
         patch("summarize_kakao._validate_ollama", return_value=None):
        run(args, on_progress=lambda ev: events.append(ev))

    stages = [e.get("stage") for e in events]
    assert "preprocessing" in stages
    assert "summarizing" in stages
    assert "rendering" in stages
    assert "done" in stages


def test_run_respects_cancel(sample_csv_path, tmp_path):
    from summarize_kakao import run, CancelledError
    from argparse import Namespace

    args = Namespace(
        file=str(sample_csv_path), date="2026-03-24", date_from=None, date_to=None,
        output=str(tmp_path), provider="ollama", model="qwen3.5:35b",
        api_key=None, num_ctx=131072, verbose=False, paste=False,
    )

    with patch("summarize_kakao._validate_ollama", return_value=None), \
         pytest.raises(CancelledError):
        run(args, should_cancel=lambda: True)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_run_api.py -v`
Expected: all 3 FAIL with `ImportError: cannot import name 'run'` (or `CancelledError`).

- [ ] **Step 3: Add `CancelledError` and `run()` to `summarize_kakao.py`**

Above the existing `def main`, add:

```python
class CancelledError(Exception):
    """Raised when a cooperative cancel is requested mid-run."""


def run(args, on_progress=None, should_cancel=None) -> Path:
    """Library-callable entry point. Returns the output HTML Path.

    on_progress: callable taking {"stage": str, "chunk": int, "total": int, "message": str}
    should_cancel: callable returning True to abort between stages. Raises CancelledError.
    """
    from rich.console import Console

    def emit(stage, **kw):
        if on_progress:
            on_progress({"stage": stage, **kw})

    def check_cancel():
        if should_cancel and should_cancel():
            raise CancelledError("Run cancelled by caller")

    console = Console(quiet=on_progress is not None)

    check_cancel()
    emit("loading", message=f"Reading {args.file}")
    all_messages = load_input_file(args.file)

    check_cancel()
    if args.file == "-" and not args.date and not args.date_from:
        messages = all_messages
        if not messages:
            raise ValueError("No messages found in pasted text.")
        first, last = get_date_range(messages)
        date_label = first if first == last else f"{first}~{last}"
        date_start, date_end = first, (last if last != first else None)
    else:
        if not args.date and not args.date_from:
            args.date = datetime.now().strftime("%Y-%m-%d")
        if args.date:
            messages = filter_by_date(all_messages, date_str=args.date)
            date_label = args.date.replace("-", ".")
            date_start, date_end = args.date, None
        else:
            messages = filter_by_date(all_messages, date_from=args.date_from, date_to=args.date_to)
            date_label = f"{args.date_from.replace('-', '.')}~{args.date_to.replace('-', '.')}"
            date_start, date_end = args.date_from, args.date_to

    if not messages:
        first, last = get_date_range(all_messages)
        raise ValueError(f"No messages for {date_label}. Available range: {first} to {last}")

    check_cancel()
    emit("preprocessing", message=f"{len(messages)} messages for {date_label}")
    content, bot_summaries = preprocess(messages)

    if args.provider == "ollama":
        _validate_ollama(args.model)

    check_cancel()
    emit("summarizing", message=f"{args.provider}/{args.model}")
    result = summarize(
        content=content, bot_summaries=bot_summaries, date_label=date_label,
        provider=args.provider, model=args.model,
        api_key=getattr(args, "api_key", None),
        num_ctx=args.num_ctx, verbose=args.verbose,
    )

    check_cancel()
    emit("rendering", message="Building HTML")
    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)
    room_name = extract_room_name(args.file)
    filename = make_output_filename(date_start, date_end, room_name)
    output_path = output_dir / filename

    if not validate_output(result):
        raw_path = output_dir / filename.replace(".html", "_raw.txt")
        raw_path.write_text(result, encoding="utf-8")

    title = f"🧠 {room_name} AI 요약 {date_label}"
    meta = f"{room_name} 카카오톡 채팅 분석 | {date_label}"
    html_output = markdown_to_html(result, title=title, meta=meta)
    output_path.write_text(html_output, encoding="utf-8")

    emit("done", message=str(output_path))
    return output_path
```

- [ ] **Step 4: Refactor `main()` to delegate to `run()`**

Replace the body of `main()` (lines following the paste/interactive setup) from `console = Console()` through the end of the function with:

```python
    # Apply provider default model if user didn't specify one
    if not args.model:
        args.model = _PROVIDER_DEFAULT_MODELS.get(args.provider, "qwen3.5:35b")

    from rich.console import Console
    console = Console()

    def on_progress(ev):
        stage = ev.get("stage")
        msg = ev.get("message", "")
        if stage == "loading":
            console.print(f"[dim]Reading[/dim] {msg}...")
        elif stage == "preprocessing":
            console.print(f"[green]✓[/green] {msg}")
        elif stage == "summarizing":
            console.print(f"[dim]Summarizing with[/dim] {msg}...")
        elif stage == "done":
            console.print(f"[green]✓[/green] Summary saved to [bold]{msg}[/bold]")

    try:
        run(args, on_progress=on_progress)
    except ValueError as e:
        console.print(f"[red]Error:[/red] {e}")
        sys.exit(1)
    except FileNotFoundError as e:
        console.print(f"[red]Error:[/red] {e}")
        sys.exit(1)
```

- [ ] **Step 5: Run all tests to verify passing + no regressions**

Run: `uv run pytest -v`
Expected: all tests PASS, including the three new `test_run_api.py` tests and all pre-existing tests.

- [ ] **Step 6: Commit**

```bash
git add summarize_kakao.py tests/test_run_api.py
git commit -m "refactor: extract run() entry point from main() with progress+cancel hooks"
```

---

## Task 3: Create `bridge.py` scaffold with a ping method

**Goal:** Start the bridge module with a trivial method, proving the pattern works before piling on complexity.

**Files:**
- Create: `bridge.py`
- Create: `tests/test_bridge.py`

- [ ] **Step 1: Write the failing test**

Create `tests/test_bridge.py`:

```python
"""Tests for the pywebview bridge API."""


def test_ping_returns_ok():
    from bridge import Bridge
    b = Bridge()
    assert b.ping() == {"ok": True, "data": "pong"}
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `uv run pytest tests/test_bridge.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'bridge'`.

- [ ] **Step 3: Create `bridge.py`**

```python
"""pywebview bridge: Python methods exposed to the JS frontend."""
from __future__ import annotations


class Bridge:
    """All @expose-able methods return {ok, data?, error?} for uniform frontend handling."""

    def ping(self) -> dict:
        return {"ok": True, "data": "pong"}
```

- [ ] **Step 4: Run the test to verify it passes**

Run: `uv run pytest tests/test_bridge.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add bridge.py tests/test_bridge.py
git commit -m "feat: scaffold bridge.py with Bridge class"
```

---

## Task 4: Bridge — settings load/save

**Goal:** Persist user settings to `~/Library/Application Support/kakao-summarizer/settings.json`.

**Files:**
- Modify: `bridge.py`
- Modify: `tests/test_bridge.py`

- [ ] **Step 1: Write the failing test**

Append to `tests/test_bridge.py`:

```python
def test_load_settings_returns_defaults_when_missing(tmp_path, monkeypatch):
    from bridge import Bridge
    monkeypatch.setattr("bridge.SETTINGS_DIR", tmp_path / "cfg")
    b = Bridge()
    out = b.load_settings()
    assert out["ok"] is True
    assert out["data"]["provider"] == "deepseek"
    assert out["data"]["model"] == "deepseek-reasoner"
    assert out["data"]["output_dir"] == "./output/"
    assert out["data"]["prompt_mode"] == "append"


def test_save_then_load_settings_roundtrip(tmp_path, monkeypatch):
    from bridge import Bridge
    monkeypatch.setattr("bridge.SETTINGS_DIR", tmp_path / "cfg")
    b = Bridge()
    b.save_settings({"provider": "ollama", "model": "qwen3.5:35b",
                     "output_dir": "/tmp/out", "prompt_mode": "replace"})
    out = b.load_settings()
    assert out["data"]["provider"] == "ollama"
    assert out["data"]["model"] == "qwen3.5:35b"
    assert out["data"]["output_dir"] == "/tmp/out"
    assert out["data"]["prompt_mode"] == "replace"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_bridge.py -v`
Expected: 2 FAIL with `AttributeError: 'Bridge' has no attribute 'load_settings'`.

- [ ] **Step 3: Implement in `bridge.py`**

At the top of `bridge.py`, add:

```python
import json
from pathlib import Path

SETTINGS_DIR = Path.home() / "Library" / "Application Support" / "kakao-summarizer"
SETTINGS_FILE_NAME = "settings.json"

DEFAULT_SETTINGS = {
    "provider": "deepseek",
    "model": "deepseek-reasoner",
    "output_dir": "./output/",
    "prompt_mode": "append",
}
```

Add methods to the `Bridge` class:

```python
    def load_settings(self) -> dict:
        path = SETTINGS_DIR / SETTINGS_FILE_NAME
        if not path.exists():
            return {"ok": True, "data": dict(DEFAULT_SETTINGS)}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as e:
            return {"ok": False, "error": f"Could not read settings: {e}",
                    "data": dict(DEFAULT_SETTINGS)}
        merged = {**DEFAULT_SETTINGS, **data}
        return {"ok": True, "data": merged}

    def save_settings(self, settings: dict) -> dict:
        try:
            SETTINGS_DIR.mkdir(parents=True, exist_ok=True)
            path = SETTINGS_DIR / SETTINGS_FILE_NAME
            allowed = {k: settings.get(k, DEFAULT_SETTINGS[k]) for k in DEFAULT_SETTINGS}
            path.write_text(json.dumps(allowed, indent=2), encoding="utf-8")
            return {"ok": True}
        except OSError as e:
            return {"ok": False, "error": str(e)}
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `uv run pytest tests/test_bridge.py -v`
Expected: all 3 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add bridge.py tests/test_bridge.py
git commit -m "feat(bridge): settings load/save with XDG-style path"
```

---

## Task 5: Bridge — `parse_preview`

**Goal:** Return message counts and samples after date filtering, without calling the LLM.

**Files:**
- Modify: `bridge.py`
- Modify: `tests/test_bridge.py`

- [ ] **Step 1: Write the failing test**

Append to `tests/test_bridge.py`:

```python
def test_parse_preview_returns_counts_and_samples(sample_csv_path):
    from bridge import Bridge
    b = Bridge()
    result = b.parse_preview(str(sample_csv_path), "2026-03-24", "2026-03-24")
    assert result["ok"] is True
    d = result["data"]
    assert d["total_parsed"] > 0
    assert d["date_matched"] > 0
    assert d["date_matched"] <= d["total_parsed"]
    assert d["room_name"]
    assert d["first_sample"]
    assert d["last_sample"]


def test_parse_preview_zero_matches_on_out_of_range(sample_csv_path):
    from bridge import Bridge
    b = Bridge()
    result = b.parse_preview(str(sample_csv_path), "2099-01-01", "2099-01-02")
    assert result["ok"] is True
    assert result["data"]["date_matched"] == 0


def test_parse_preview_missing_file():
    from bridge import Bridge
    b = Bridge()
    result = b.parse_preview("/nonexistent/path.csv", "2026-01-01", "2026-01-02")
    assert result["ok"] is False
    assert "not found" in result["error"].lower() or "no such" in result["error"].lower()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_bridge.py::test_parse_preview_returns_counts_and_samples -v`
Expected: FAIL with `AttributeError`.

- [ ] **Step 3: Implement `parse_preview`**

Add to `Bridge`:

```python
    def parse_preview(self, file_path: str, date_from: str, date_to: str) -> dict:
        from summarize_kakao import load_input_file, filter_by_date, extract_room_name
        try:
            all_messages = load_input_file(file_path)
        except FileNotFoundError as e:
            return {"ok": False, "error": str(e)}
        except ValueError as e:
            return {"ok": False, "error": f"Parse failure: {e}"}

        matched = filter_by_date(all_messages, date_from=date_from, date_to=date_to)

        def _sample(msg):
            if not msg:
                return ""
            text = getattr(msg, "text", None) or str(msg)
            return text[:120]

        return {"ok": True, "data": {
            "room_name": extract_room_name(file_path),
            "total_parsed": len(all_messages),
            "date_matched": len(matched),
            "first_sample": _sample(matched[0]) if matched else "",
            "last_sample": _sample(matched[-1]) if matched else "",
        }}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_bridge.py -v`
Expected: all tests PASS.

- [ ] **Step 5: Commit**

```bash
git add bridge.py tests/test_bridge.py
git commit -m "feat(bridge): parse_preview with total/matched counts and samples"
```

---

## Task 6: Bridge — `list_ollama_models` with fallback

**Goal:** Shell out to `ollama list`, parse model names, fall back on failure or 2s timeout.

**Files:**
- Modify: `bridge.py`
- Modify: `tests/test_bridge.py`

- [ ] **Step 1: Write the failing test**

Append to `tests/test_bridge.py`:

```python
def test_list_ollama_models_parses_output(monkeypatch):
    from bridge import Bridge
    import subprocess
    fake_out = (
        "NAME               ID        SIZE      MODIFIED\n"
        "qwen3.5:35b        abc       22 GB     2 days ago\n"
        "gemma3:27b         def       17 GB     1 week ago\n"
    )
    class FakeResult:
        stdout = fake_out
        returncode = 0
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: FakeResult())
    b = Bridge()
    result = b.list_ollama_models()
    assert result["ok"] is True
    assert "qwen3.5:35b" in result["data"]["models"]
    assert "gemma3:27b" in result["data"]["models"]


def test_list_ollama_models_fallback_on_error(monkeypatch):
    from bridge import Bridge
    import subprocess
    def boom(*a, **k):
        raise FileNotFoundError("ollama not installed")
    monkeypatch.setattr(subprocess, "run", boom)
    b = Bridge()
    result = b.list_ollama_models()
    assert result["ok"] is True
    assert result["data"]["models"] == ["qwen3.5:35b", "gemma3:27b"]
    assert result["data"]["fallback"] is True


def test_list_ollama_models_fallback_on_timeout(monkeypatch):
    from bridge import Bridge
    import subprocess
    def timeout(*a, **k):
        raise subprocess.TimeoutExpired(cmd="ollama", timeout=2)
    monkeypatch.setattr(subprocess, "run", timeout)
    b = Bridge()
    result = b.list_ollama_models()
    assert result["ok"] is True
    assert result["data"]["fallback"] is True
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_bridge.py -k ollama -v`
Expected: 3 FAIL with `AttributeError`.

- [ ] **Step 3: Implement `list_ollama_models`**

Add at the module top of `bridge.py`:

```python
OLLAMA_FALLBACK = ["qwen3.5:35b", "gemma3:27b"]
OLLAMA_TIMEOUT_SECONDS = 2
```

Add to `Bridge`:

```python
    def list_ollama_models(self) -> dict:
        import subprocess
        try:
            res = subprocess.run(
                ["ollama", "list"],
                capture_output=True, text=True, timeout=OLLAMA_TIMEOUT_SECONDS,
            )
        except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
            return {"ok": True, "data": {"models": list(OLLAMA_FALLBACK), "fallback": True}}

        lines = [ln.strip() for ln in (res.stdout or "").splitlines() if ln.strip()]
        models = []
        for ln in lines[1:]:
            parts = ln.split()
            if parts:
                models.append(parts[0])
        if not models:
            return {"ok": True, "data": {"models": list(OLLAMA_FALLBACK), "fallback": True}}
        return {"ok": True, "data": {"models": models, "fallback": False}}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_bridge.py -k ollama -v`
Expected: 3 PASS.

- [ ] **Step 5: Commit**

```bash
git add bridge.py tests/test_bridge.py
git commit -m "feat(bridge): list_ollama_models with timeout + fallback"
```

---

## Task 7: Bridge — file/folder pickers and output validation

**Goal:** Wrap pywebview's native file/folder dialogs; validate output path stays under `$HOME`.

**Files:**
- Modify: `bridge.py`
- Modify: `tests/test_bridge.py`

- [ ] **Step 1: Write the failing test**

Append to `tests/test_bridge.py`:

```python
def test_pick_file_returns_path(monkeypatch):
    from bridge import Bridge
    class FakeWindow:
        def create_file_dialog(self, *a, **k):
            return ("/tmp/chat.csv",)
    b = Bridge()
    b.set_window(FakeWindow())
    result = b.pick_file()
    assert result["ok"] is True
    assert result["data"]["path"] == "/tmp/chat.csv"


def test_pick_file_cancelled(monkeypatch):
    from bridge import Bridge
    class FakeWindow:
        def create_file_dialog(self, *a, **k):
            return None
    b = Bridge()
    b.set_window(FakeWindow())
    result = b.pick_file()
    assert result["ok"] is False
    assert "cancel" in result["error"].lower()


def test_validate_output_path_rejects_traversal(tmp_path):
    from bridge import Bridge
    b = Bridge()
    out = b.validate_output_path("/etc")
    assert out["ok"] is False
    assert "home" in out["error"].lower()


def test_validate_output_path_accepts_home_subdir(tmp_path, monkeypatch):
    from bridge import Bridge
    monkeypatch.setenv("HOME", str(tmp_path))
    b = Bridge()
    out = b.validate_output_path(str(tmp_path / "output"))
    assert out["ok"] is True
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_bridge.py -k "pick or validate" -v`
Expected: 4 FAIL with `AttributeError`.

- [ ] **Step 3: Implement pickers + validation**

Add to `Bridge` (and `__init__` for window reference):

```python
    def __init__(self):
        self._window = None

    def set_window(self, window):
        self._window = window

    def pick_file(self) -> dict:
        if not self._window:
            return {"ok": False, "error": "Window not attached"}
        result = self._window.create_file_dialog(
            dialog_type=10,  # webview.OPEN_DIALOG
            allow_multiple=False,
            file_types=("Chat files (*.csv;*.txt;*.md;*.zip)",),
        )
        if not result:
            return {"ok": False, "error": "Cancelled"}
        return {"ok": True, "data": {"path": result[0]}}

    def pick_folder(self, start: str | None = None) -> dict:
        if not self._window:
            return {"ok": False, "error": "Window not attached"}
        result = self._window.create_file_dialog(
            dialog_type=20,  # webview.FOLDER_DIALOG
            directory=start or str(Path.home()),
        )
        if not result:
            return {"ok": False, "error": "Cancelled"}
        return {"ok": True, "data": {"path": result[0]}}

    def validate_output_path(self, path: str) -> dict:
        try:
            resolved = Path(path).expanduser().resolve()
            home = Path.home().resolve()
            if not (resolved == home or resolved.is_relative_to(home)):
                return {"ok": False, "error": f"Output must be under your home directory ({home})"}
            return {"ok": True, "data": {"path": str(resolved)}}
        except (OSError, ValueError) as e:
            return {"ok": False, "error": str(e)}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_bridge.py -v`
Expected: all tests PASS.

- [ ] **Step 5: Commit**

```bash
git add bridge.py tests/test_bridge.py
git commit -m "feat(bridge): file/folder pickers + output path validation"
```

---

## Task 8: Bridge — `open_html` and `reveal`

**Goal:** Open the finished HTML in the default browser; reveal it in Finder.

**Files:**
- Modify: `bridge.py`
- Modify: `tests/test_bridge.py`

- [ ] **Step 1: Write the failing test**

Append to `tests/test_bridge.py`:

```python
def test_open_html_calls_webbrowser(monkeypatch, tmp_path):
    from bridge import Bridge
    calls = []
    monkeypatch.setattr("webbrowser.open", lambda url: calls.append(url) or True)
    p = tmp_path / "summary.html"
    p.write_text("<html></html>", encoding="utf-8")
    b = Bridge()
    result = b.open_html(str(p))
    assert result["ok"] is True
    assert str(p) in calls[0]


def test_reveal_uses_open_dash_R(monkeypatch, tmp_path):
    from bridge import Bridge
    import subprocess
    called = []
    def fake_run(args, **k):
        called.append(args)
        class R: returncode = 0
        return R()
    monkeypatch.setattr(subprocess, "run", fake_run)
    p = tmp_path / "summary.html"
    p.write_text("x", encoding="utf-8")
    b = Bridge()
    result = b.reveal(str(p))
    assert result["ok"] is True
    assert called[0][:2] == ["open", "-R"]
    assert called[0][2] == str(p)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_bridge.py -k "open or reveal" -v`
Expected: 2 FAIL.

- [ ] **Step 3: Implement**

Add to `Bridge`:

```python
    def open_html(self, path: str) -> dict:
        import webbrowser
        p = Path(path)
        if not p.exists():
            return {"ok": False, "error": f"File not found: {path}"}
        webbrowser.open(f"file://{p.resolve()}")
        return {"ok": True}

    def reveal(self, path: str) -> dict:
        import subprocess
        p = Path(path)
        if not p.exists():
            return {"ok": False, "error": f"File not found: {path}"}
        subprocess.run(["open", "-R", str(p.resolve())])
        return {"ok": True}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_bridge.py -v`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add bridge.py tests/test_bridge.py
git commit -m "feat(bridge): open_html + reveal-in-Finder"
```

---

## Task 9: Bridge — `run` with threading, cancel, and progress piping

**Goal:** Kick off `summarize_kakao.run()` in a thread; pipe progress events back to JS via `window.evaluate_js`; support cancel.

**Files:**
- Modify: `bridge.py`
- Modify: `tests/test_bridge.py`

- [ ] **Step 1: Write the failing test**

Append to `tests/test_bridge.py`:

```python
def test_run_invokes_summarize_kakao_run(monkeypatch, tmp_path):
    from bridge import Bridge
    import summarize_kakao
    captured = {}
    def fake_run(args, on_progress=None, should_cancel=None):
        captured["provider"] = args.provider
        captured["output"] = args.output
        if on_progress:
            on_progress({"stage": "done", "message": str(tmp_path / "result.html")})
        return tmp_path / "result.html"
    monkeypatch.setattr(summarize_kakao, "run", fake_run)

    events = []
    class FakeWindow:
        def evaluate_js(self, js):
            events.append(js)
    b = Bridge()
    b.set_window(FakeWindow())

    result = b.run({
        "file": "/tmp/chat.csv", "date_from": "2026-03-24", "date_to": "2026-03-24",
        "provider": "deepseek", "model": "deepseek-reasoner",
        "output_dir": str(tmp_path), "custom_prompt": "", "prompt_mode": "append",
        "api_key": None,
    })
    assert result["ok"] is True
    assert result["data"]["html_path"] == str(tmp_path / "result.html")
    assert captured["provider"] == "deepseek"
    assert any("onProgress" in js for js in events)


def test_run_cancel_raises_cancelled(monkeypatch, tmp_path):
    from bridge import Bridge
    import summarize_kakao

    def fake_run(args, on_progress=None, should_cancel=None):
        if should_cancel and should_cancel():
            raise summarize_kakao.CancelledError("cancelled")
        return tmp_path / "r.html"

    monkeypatch.setattr(summarize_kakao, "run", fake_run)
    b = Bridge()
    class W:
        def evaluate_js(self, js): pass
    b.set_window(W())
    b.cancel()

    result = b.run({
        "file": "/tmp/chat.csv", "date_from": "2026-03-24", "date_to": "2026-03-24",
        "provider": "deepseek", "model": "deepseek-reasoner",
        "output_dir": str(tmp_path), "custom_prompt": "", "prompt_mode": "append",
        "api_key": None,
    })
    assert result["ok"] is False
    assert "cancel" in result["error"].lower()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_bridge.py -k "test_run_" -v`
Expected: 2 FAIL.

- [ ] **Step 3: Implement `run` + `cancel` + prompt assembly**

Add to the top of `bridge.py`:

```python
import json
import subprocess
import threading
from argparse import Namespace

PROMPT_TEMPLATE_PATH = Path(__file__).parent / "prompt_template.txt"
```

Add to `Bridge.__init__`:

```python
        self._cancel_flag = threading.Event()
```

Add methods:

```python
    def _build_system_prompt(self, custom: str, mode: str) -> str:
        default = PROMPT_TEMPLATE_PATH.read_text(encoding="utf-8")
        custom = (custom or "").strip()
        if not custom:
            return default
        if mode == "replace":
            return custom
        return f"{default}\n\n---\n\n{custom}"

    def cancel(self) -> dict:
        self._cancel_flag.set()
        return {"ok": True}

    def run(self, config: dict) -> dict:
        import summarize_kakao
        self._cancel_flag.clear()

        system_prompt = self._build_system_prompt(
            config.get("custom_prompt", ""), config.get("prompt_mode", "append"),
        )
        summarize_kakao.SYSTEM_PROMPT_OVERRIDE = system_prompt

        args = Namespace(
            file=config["file"],
            date=None,
            date_from=config["date_from"],
            date_to=config["date_to"],
            output=config["output_dir"],
            provider=config["provider"],
            model=config["model"],
            api_key=config.get("api_key"),
            num_ctx=131072,
            verbose=False,
            paste=False,
        )

        def on_progress(ev):
            if self._window:
                try:
                    self._window.evaluate_js(f"window.onProgress({json.dumps(ev)})")
                except Exception:
                    pass

        def should_cancel():
            return self._cancel_flag.is_set()

        try:
            html_path = summarize_kakao.run(
                args, on_progress=on_progress, should_cancel=should_cancel,
            )
        except summarize_kakao.CancelledError:
            return {"ok": False, "error": "Cancelled by user"}
        except (ValueError, FileNotFoundError) as e:
            return {"ok": False, "error": str(e)}
        finally:
            summarize_kakao.SYSTEM_PROMPT_OVERRIDE = None

        return {"ok": True, "data": {"html_path": str(html_path)}}
```

- [ ] **Step 4: Wire `SYSTEM_PROMPT_OVERRIDE` into `summarize_kakao.summarize()`**

In `summarize_kakao.py`, near the top of the module (after imports), add:

```python
SYSTEM_PROMPT_OVERRIDE: str | None = None
```

In `summarize_kakao.summarize()` (function at line 864), find the code that reads `prompt_template.txt` and replace:

```python
# Before: reads PROMPT_TEMPLATE_PATH directly
# After: use override if set, else read file
if SYSTEM_PROMPT_OVERRIDE is not None:
    system_prompt = SYSTEM_PROMPT_OVERRIDE
else:
    system_prompt = PROMPT_TEMPLATE_PATH.read_text(encoding="utf-8")
```

(The worker should first `Read` `summarize_kakao.py` around line 864 to find the exact current shape before making this edit.)

- [ ] **Step 5: Run tests to verify they pass**

Run: `uv run pytest tests/test_bridge.py tests/test_run_api.py -v`
Expected: all PASS.

- [ ] **Step 6: Commit**

```bash
git add bridge.py summarize_kakao.py tests/test_bridge.py
git commit -m "feat(bridge): run() with threading, cancel, progress, prompt override"
```

---

## Task 10: App shell — `app.py`

**Goal:** Minimal pywebview bootstrap that creates a window and attaches the bridge.

**Files:**
- Create: `app.py`

- [ ] **Step 1: Create `app.py`**

```python
"""Entry point for the Kakao Summarizer desktop app."""
from __future__ import annotations

import sys
from pathlib import Path

import webview

from bridge import Bridge


def _resource_dir() -> Path:
    """Resolve the web/ directory whether running from source or a pyinstaller .app."""
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS) / "web"
    return Path(__file__).parent / "web"


def main() -> None:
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
```

- [ ] **Step 2: Create a placeholder `web/index.html` so the app can launch**

```html
<!doctype html>
<html lang="ko">
<head><meta charset="utf-8"><title>Kakao Summarizer</title></head>
<body style="background:#FEE500;font-family:-apple-system;padding:40px">
  <h1>Kakao Summarizer</h1>
  <p>placeholder — full UI in next task.</p>
</body>
</html>
```

- [ ] **Step 3: Smoke test — launch the app**

Run: `uv run python app.py`
Expected: a yellow window titled "Kakao Summarizer" appears with the placeholder. Close the window.

- [ ] **Step 4: Commit**

```bash
git add app.py web/index.html
git commit -m "feat: pywebview app shell with placeholder HTML"
```

---

## Task 11: Frontend — HTML skeleton + CSS theme

**Goal:** Full single-form-scroll markup with all fields; KakaoTalk-yellow theme styled. No JS logic yet.

**Files:**
- Replace: `web/index.html`
- Create: `web/styles.css`

- [ ] **Step 1: Replace `web/index.html`**

```html
<!doctype html>
<html lang="ko">
<head>
  <meta charset="utf-8">
  <title>Kakao Summarizer</title>
  <link rel="stylesheet" href="styles.css">
</head>
<body>
  <main class="app">
    <header class="hero">
      <div class="logo-dot"></div>
      <h1>Kakao Summarizer</h1>
      <p class="subtitle">KakaoTalk chat → AI summary (HTML)</p>
    </header>

    <section id="form-view" class="card">
      <!-- File -->
      <div class="field">
        <label>Chat file</label>
        <div class="file-row">
          <button id="pick-file-btn" class="btn btn-ghost">Choose file…</button>
          <span id="file-chip" class="chip chip-muted">none selected</span>
        </div>
        <p class="hint">.csv · .txt · .md · .zip</p>
      </div>

      <!-- Dates -->
      <div class="field row-2">
        <div>
          <label for="date-from">From</label>
          <input type="date" id="date-from">
        </div>
        <div>
          <label for="date-to">To</label>
          <input type="date" id="date-to">
        </div>
      </div>

      <!-- Preview card -->
      <div id="preview-card" class="preview hidden">
        <div class="preview-header"><span id="preview-room"></span></div>
        <div class="preview-body">
          <div><strong id="preview-matched">0</strong> messages matched (<span id="preview-total">0</span> total)</div>
          <div class="preview-samples">
            <div class="sample"><span class="label">First</span><span id="preview-first"></span></div>
            <div class="sample"><span class="label">Last</span><span id="preview-last"></span></div>
          </div>
        </div>
      </div>

      <!-- Provider / Model -->
      <div class="field row-2">
        <div>
          <label for="provider">Provider</label>
          <select id="provider">
            <option value="deepseek" selected>DeepSeek</option>
            <option value="ollama">Ollama (local)</option>
            <option value="anthropic">Anthropic</option>
          </select>
        </div>
        <div>
          <label for="model">Model</label>
          <select id="model"></select>
        </div>
      </div>
      <div id="api-key-row" class="field hidden">
        <label for="api-key">API key (session only)</label>
        <input type="password" id="api-key" placeholder="sk-…">
      </div>

      <!-- Custom prompt -->
      <div class="field">
        <label>Custom instructions (optional)</label>
        <div class="radio-row">
          <label class="radio"><input type="radio" name="prompt-mode" value="append" checked> Append to default</label>
          <label class="radio"><input type="radio" name="prompt-mode" value="replace"> Replace default</label>
        </div>
        <textarea id="custom-prompt" rows="4" placeholder="Optional instructions for the summarizer…"></textarea>
      </div>

      <!-- Output path -->
      <div class="field">
        <label>Save to</label>
        <div class="file-row">
          <input type="text" id="output-dir" value="./output/">
          <button id="pick-folder-btn" class="btn btn-ghost">📁</button>
        </div>
      </div>

      <!-- Run -->
      <div class="run-bar">
        <button id="run-btn" class="btn btn-primary" disabled>▶ Summarize</button>
      </div>
    </section>

    <!-- Progress view -->
    <section id="progress-view" class="card hidden">
      <h2 id="progress-stage">Preprocessing…</h2>
      <p id="progress-message" class="subtitle"></p>
      <div class="spinner"></div>
      <p class="elapsed">Elapsed: <span id="elapsed">0s</span></p>
      <button id="cancel-btn" class="btn btn-primary">Cancel</button>
    </section>

    <!-- Done view -->
    <section id="done-view" class="card hidden">
      <h2>✓ Saved</h2>
      <p id="done-path" class="path"></p>
      <div class="run-bar">
        <button id="open-html-btn" class="btn btn-primary">Open HTML</button>
        <button id="reveal-btn" class="btn btn-ghost">Reveal in Finder</button>
        <button id="back-btn" class="btn btn-ghost">New run</button>
      </div>
    </section>

    <!-- Toast -->
    <div id="toast" class="toast hidden"></div>
  </main>

  <script src="app.js"></script>
</body>
</html>
```

- [ ] **Step 2: Create `web/styles.css`**

```css
:root {
  --yellow: #FEE500;
  --yellow-soft: #FFF4A3;
  --ink: #191919;
  --ink-soft: rgba(25, 25, 25, 0.7);
  --surface: #FFFDF5;
  --border: rgba(25, 25, 25, 0.12);
  --danger: #B3261E;
  --radius: 14px;
  --radius-sm: 8px;
  --shadow: 0 8px 32px rgba(0, 0, 0, 0.12);
}

* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; }
body {
  background: var(--yellow);
  color: var(--ink);
  font-family: -apple-system, "SF Pro Display", BlinkMacSystemFont, "Helvetica Neue", sans-serif;
  -webkit-font-smoothing: antialiased;
  min-height: 100vh;
}

.app { max-width: 640px; margin: 0 auto; padding: 32px 24px 80px; }

.hero { display: flex; align-items: center; gap: 12px; margin-bottom: 24px; }
.logo-dot { width: 36px; height: 36px; border-radius: 50%; background: var(--ink);
  position: relative; flex: 0 0 36px; }
.logo-dot::after { content: ""; position: absolute; right: -2px; top: 50%;
  transform: translateY(-50%); width: 10px; height: 10px; background: var(--ink);
  border-radius: 3px 0 0 3px; }
.hero h1 { font-size: 22px; margin: 0; font-weight: 700; letter-spacing: -0.01em; }
.hero .subtitle { margin: 0 0 0 auto; font-size: 12px; color: var(--ink-soft); }

.card {
  background: var(--surface);
  border-radius: var(--radius);
  padding: 24px;
  box-shadow: var(--shadow);
  margin-bottom: 16px;
}

.field { margin-bottom: 18px; }
.field.row-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
label { display: block; font-size: 11px; font-weight: 700; text-transform: uppercase;
  letter-spacing: 0.06em; color: var(--ink-soft); margin-bottom: 6px; }

input[type=text], input[type=password], input[type=date], select, textarea {
  width: 100%; font: inherit; font-size: 14px; padding: 10px 12px;
  border-radius: var(--radius-sm); border: 1.5px solid var(--border);
  background: #fff; color: var(--ink); transition: border-color .15s;
}
input:focus, select:focus, textarea:focus { outline: none; border-color: var(--ink); }
textarea { resize: vertical; font-family: inherit; }

.btn { border: none; font: inherit; font-weight: 600; padding: 10px 16px;
  border-radius: var(--radius-sm); cursor: pointer; transition: transform .05s, background .15s; }
.btn:active { transform: translateY(1px); }
.btn:disabled { opacity: 0.4; cursor: not-allowed; }
.btn-primary { background: var(--ink); color: var(--yellow); font-size: 14px; }
.btn-primary:hover:not(:disabled) { background: #000; }
.btn-ghost { background: transparent; color: var(--ink); border: 1.5px solid var(--border); }
.btn-ghost:hover { background: var(--yellow-soft); }

.file-row { display: flex; gap: 8px; align-items: center; }
.file-row input[type=text] { flex: 1; }

.chip { display: inline-block; padding: 6px 12px; border-radius: 999px;
  background: var(--yellow-soft); font-size: 13px; font-weight: 500; }
.chip-muted { color: var(--ink-soft); background: rgba(25, 25, 25, 0.06); }

.hint { font-size: 11px; color: var(--ink-soft); margin: 6px 0 0; }

.radio-row { display: flex; gap: 18px; margin-bottom: 10px; }
.radio { display: flex; align-items: center; gap: 6px; font-size: 13px;
  text-transform: none; letter-spacing: normal; font-weight: 500; color: var(--ink); }

.preview {
  background: var(--yellow-soft); border-radius: var(--radius-sm);
  padding: 14px 16px; margin-bottom: 18px;
}
.preview-header { font-weight: 700; font-size: 13px; margin-bottom: 6px; }
.preview-body { font-size: 13px; }
.preview-samples { margin-top: 8px; display: grid; gap: 4px; }
.sample { display: flex; gap: 8px; font-size: 12px; color: var(--ink-soft); }
.sample .label { font-weight: 700; min-width: 40px; }

.run-bar { display: flex; gap: 8px; justify-content: flex-end; margin-top: 8px; }

.spinner { width: 32px; height: 32px; border: 3px solid var(--yellow);
  border-top-color: var(--ink); border-radius: 50%;
  animation: spin 0.8s linear infinite; margin: 16px 0; }
@keyframes spin { to { transform: rotate(360deg); } }
.elapsed { font-size: 13px; color: var(--ink-soft); margin-bottom: 16px; }

.path { font-family: "SF Mono", Menlo, monospace; font-size: 12px;
  background: rgba(25, 25, 25, 0.05); padding: 8px 12px; border-radius: var(--radius-sm);
  word-break: break-all; }

.toast { position: fixed; bottom: 24px; left: 50%; transform: translateX(-50%);
  background: var(--ink); color: var(--yellow); padding: 12px 20px;
  border-radius: var(--radius-sm); font-size: 13px; max-width: 90%;
  box-shadow: var(--shadow); cursor: pointer; z-index: 10; }

.hidden { display: none !important; }
```

- [ ] **Step 3: Smoke test — visual check**

Run: `uv run python app.py`
Expected: a 720×880 yellow window shows the full form (file, dates, provider, model, prompt, output path, Run button disabled). No JS errors in dev console (right-click → Inspect Element if enabled, else skip).

- [ ] **Step 4: Commit**

```bash
git add web/index.html web/styles.css
git commit -m "feat(ui): single-form skeleton with KakaoTalk-yellow theme"
```

---

## Task 12: Frontend JS — form state, validation, Run gating

**Goal:** Wire fields to state; enable Run only when file + valid dates + matched > 0.

**Files:**
- Create: `web/app.js`

- [ ] **Step 1: Create `web/app.js`**

```javascript
"use strict";

const $ = (id) => document.getElementById(id);
const api = () => window.pywebview.api;

const state = {
  file: null,
  dateFrom: null,
  dateTo: null,
  totalParsed: 0,
  dateMatched: 0,
  provider: "deepseek",
  model: "deepseek-reasoner",
  customPrompt: "",
  promptMode: "append",
  outputDir: "./output/",
  apiKey: null,
};

const MODELS = {
  deepseek: ["deepseek-reasoner", "deepseek-chat"],
  anthropic: ["claude-haiku-4-5-20251001", "claude-sonnet-4-5", "claude-opus-4-6"],
  ollama: ["qwen3.5:35b", "gemma3:27b"],
};

function populateModels(provider) {
  const sel = $("model");
  sel.innerHTML = "";
  for (const m of MODELS[provider] || []) {
    const opt = document.createElement("option");
    opt.value = m; opt.textContent = m;
    sel.appendChild(opt);
  }
  sel.value = MODELS[provider][0];
  state.model = sel.value;
  $("api-key-row").classList.toggle("hidden", provider === "ollama");
}

function updateRunEnabled() {
  const ok = state.file && state.dateFrom && state.dateTo
    && state.dateFrom <= state.dateTo && state.dateMatched > 0;
  $("run-btn").disabled = !ok;
}

function toast(msg) {
  const t = $("toast");
  t.textContent = msg;
  t.classList.remove("hidden");
  setTimeout(() => t.classList.add("hidden"), 5000);
  t.onclick = () => t.classList.add("hidden");
}

async function waitForPywebview() {
  while (!window.pywebview || !window.pywebview.api) {
    await new Promise(r => setTimeout(r, 50));
  }
}

async function init() {
  await waitForPywebview();
  const res = await api().load_settings();
  if (res && res.ok) {
    const s = res.data;
    state.provider = s.provider; state.outputDir = s.output_dir; state.promptMode = s.prompt_mode;
    $("provider").value = s.provider;
    populateModels(s.provider);
    if (MODELS[s.provider].includes(s.model)) {
      $("model").value = s.model; state.model = s.model;
    }
    $("output-dir").value = s.output_dir;
    document.querySelector(`input[name=prompt-mode][value=${s.prompt_mode}]`).checked = true;
  } else {
    populateModels(state.provider);
  }
  bindEvents();
}

function bindEvents() {
  $("pick-file-btn").onclick = async () => {
    const res = await api().pick_file();
    if (res.ok) {
      state.file = res.data.path;
      $("file-chip").textContent = state.file.split("/").pop();
      $("file-chip").classList.remove("chip-muted");
      await maybePreview();
    } else if (res.error !== "Cancelled") toast(res.error);
  };

  $("pick-folder-btn").onclick = async () => {
    const res = await api().pick_folder($("output-dir").value);
    if (res.ok) { state.outputDir = res.data.path; $("output-dir").value = res.data.path; }
  };

  $("date-from").onchange = async (e) => { state.dateFrom = e.target.value; await maybePreview(); };
  $("date-to").onchange = async (e) => { state.dateTo = e.target.value; await maybePreview(); };

  $("provider").onchange = (e) => {
    state.provider = e.target.value;
    populateModels(e.target.value);
    if (e.target.value === "ollama") refreshOllamaModels();
  };
  $("model").onchange = (e) => { state.model = e.target.value; };

  for (const r of document.querySelectorAll("input[name=prompt-mode]")) {
    r.onchange = (e) => { state.promptMode = e.target.value; };
  }
  $("custom-prompt").oninput = (e) => { state.customPrompt = e.target.value; };
  $("output-dir").onchange = (e) => { state.outputDir = e.target.value; };
  $("api-key").oninput = (e) => { state.apiKey = e.target.value; };

  $("run-btn").onclick = () => doRun();
  $("cancel-btn").onclick = () => api().cancel();
  $("open-html-btn").onclick = () => api().open_html(state.lastPath);
  $("reveal-btn").onclick = () => api().reveal(state.lastPath);
  $("back-btn").onclick = () => showView("form");
}

async function refreshOllamaModels() {
  const res = await api().list_ollama_models();
  if (res.ok) {
    const sel = $("model"); sel.innerHTML = "";
    for (const m of res.data.models) {
      const o = document.createElement("option"); o.value = m; o.textContent = m; sel.appendChild(o);
    }
    sel.value = res.data.models[0]; state.model = sel.value;
    if (res.data.fallback) toast("Ollama unreachable — showing defaults");
  }
}

let previewTimer = null;
async function maybePreview() {
  if (!state.file || !state.dateFrom || !state.dateTo) return;
  if (state.dateFrom > state.dateTo) { toast("From date must be on or before To date"); return; }
  clearTimeout(previewTimer);
  previewTimer = setTimeout(runPreview, 300);
}

async function runPreview() {
  const res = await api().parse_preview(state.file, state.dateFrom, state.dateTo);
  if (!res.ok) { toast(res.error); return; }
  const d = res.data;
  state.totalParsed = d.total_parsed; state.dateMatched = d.date_matched;
  $("preview-room").textContent = d.room_name;
  $("preview-matched").textContent = d.date_matched;
  $("preview-total").textContent = d.total_parsed;
  $("preview-first").textContent = d.first_sample || "—";
  $("preview-last").textContent = d.last_sample || "—";
  $("preview-card").classList.remove("hidden");
  updateRunEnabled();
}

function showView(name) {
  for (const v of ["form", "progress", "done"]) {
    $(v + "-view").classList.toggle("hidden", v !== name);
  }
}

let elapsedTimer = null;
async function doRun() {
  await api().save_settings({
    provider: state.provider, model: state.model,
    output_dir: state.outputDir, prompt_mode: state.promptMode,
  });
  showView("progress");
  $("progress-stage").textContent = "Starting…";
  $("progress-message").textContent = "";
  const start = Date.now();
  elapsedTimer = setInterval(() => {
    $("elapsed").textContent = Math.floor((Date.now() - start) / 1000) + "s";
  }, 1000);

  const res = await api().run({
    file: state.file, date_from: state.dateFrom, date_to: state.dateTo,
    provider: state.provider, model: state.model,
    output_dir: state.outputDir,
    custom_prompt: state.customPrompt, prompt_mode: state.promptMode,
    api_key: state.apiKey,
  });
  clearInterval(elapsedTimer);
  if (res.ok) {
    state.lastPath = res.data.html_path;
    $("done-path").textContent = res.data.html_path;
    showView("done");
  } else {
    showView("form");
    toast(res.error);
  }
}

window.onProgress = (ev) => {
  const STAGE_LABELS = {
    loading: "Reading file…",
    preprocessing: "Preprocessing…",
    summarizing: "Summarizing…",
    rendering: "Rendering HTML…",
    done: "Done",
  };
  $("progress-stage").textContent = STAGE_LABELS[ev.stage] || ev.stage;
  if (ev.message) $("progress-message").textContent = ev.message;
};

init();
```

- [ ] **Step 2: Smoke test — interactive**

Run: `uv run python app.py`
Expected:
- Click "Choose file…" → native dialog opens → select a sample `.csv` → filename chip updates.
- Fill both date fields with dates present in the file → preview card appears with counts.
- If dates match 0 messages, Run stays disabled and preview shows "0 matched".
- Change provider → model dropdown updates.
- Output dir 📁 button opens folder picker.

- [ ] **Step 3: Commit**

```bash
git add web/app.js
git commit -m "feat(ui): frontend state, validation, preview, provider/model cascade"
```

---

## Task 13: End-to-end smoke test (manual)

**Goal:** Prove the full flow works with a real DeepSeek call.

**Files:** (none — manual verification)

- [ ] **Step 1: Export API key**

Run: `export DEEPSEEK_API_KEY=<your-key>`

- [ ] **Step 2: Launch the app and run a real summary**

Run: `uv run python app.py`
Then in the UI:
1. Pick a known good chat file (e.g., one from `input/` in the repo).
2. Pick a date range you know has messages.
3. Leave provider=DeepSeek, model=deepseek-reasoner.
4. Leave custom prompt empty, mode=Append.
5. Click Summarize.
6. Watch progress stages transition: Reading → Preprocessing → Summarizing → Rendering → Done.
7. Click "Open HTML" → verify the HTML renders in browser.
8. Click "Reveal in Finder" → verify Finder opens with file selected.

- [ ] **Step 3: Test Cancel**

While a fresh run is in the Summarizing stage, click Cancel.
Expected: returns to form view with a "Cancelled by user" toast. No partial file saved at the target path (or if one exists from before, it is not overwritten).

- [ ] **Step 4: Test custom prompt**

Re-run with:
- Custom prompt = "요약을 영어로 작성해주세요."
- Mode = Replace.
Expected: HTML output in English, different from Korean default.

Re-run again with:
- Custom prompt = "각 섹션 끝에 이모지 🎯 추가."
- Mode = Append.
Expected: HTML output in Korean (default still active) but with 🎯 at section ends.

- [ ] **Step 5: Document results in commit message**

```bash
git commit --allow-empty -m "test: manual E2E smoke passed — happy path, cancel, custom prompt (append+replace)"
```

---

## Task 14: Packaging — `build.sh` with icon conversion

**Goal:** Produce `dist/Kakao Summarizer.app` from one command.

**Files:**
- Create: `build.sh`
- Create: `assets/README.md` (note on icon source)

- [ ] **Step 1: Create `assets/README.md`**

```markdown
# assets/

Place a 1024×1024 PNG at `assets/icon.png` before running `../build.sh`.
The build script converts it to `icon.icns` via macOS `iconutil`.

A placeholder yellow square can be generated with:

    python3 -c "from PIL import Image; Image.new('RGB',(1024,1024),(254,229,0)).save('assets/icon.png')"
```

- [ ] **Step 2: Create `build.sh`**

```bash
#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

ICON_PNG="assets/icon.png"
ICONSET_DIR="assets/icon.iconset"
ICON_ICNS="assets/icon.icns"

if [[ ! -f "$ICON_PNG" ]]; then
  echo "Missing $ICON_PNG — see assets/README.md" >&2
  exit 1
fi

rm -rf "$ICONSET_DIR"
mkdir -p "$ICONSET_DIR"
for size in 16 32 64 128 256 512 1024; do
  sips -z "$size" "$size" "$ICON_PNG" --out "$ICONSET_DIR/icon_${size}x${size}.png" >/dev/null
done
cp "$ICONSET_DIR/icon_32x32.png"   "$ICONSET_DIR/icon_16x16@2x.png"
cp "$ICONSET_DIR/icon_64x64.png"   "$ICONSET_DIR/icon_32x32@2x.png"
cp "$ICONSET_DIR/icon_256x256.png" "$ICONSET_DIR/icon_128x128@2x.png"
cp "$ICONSET_DIR/icon_512x512.png" "$ICONSET_DIR/icon_256x256@2x.png"
cp "$ICONSET_DIR/icon_1024x1024.png" "$ICONSET_DIR/icon_512x512@2x.png"
iconutil -c icns "$ICONSET_DIR" -o "$ICON_ICNS"

uv run pyinstaller \
  --windowed \
  --noconfirm \
  --icon="$ICON_ICNS" \
  --name "Kakao Summarizer" \
  --add-data "web:web" \
  --add-data "prompt_template.txt:." \
  app.py

echo "Built: dist/Kakao Summarizer.app"
```

- [ ] **Step 3: Make it executable and run it**

Run:
```bash
chmod +x build.sh
# If you don't have an icon yet, generate the placeholder:
uv run python -c "from PIL import Image; Image.new('RGB',(1024,1024),(254,229,0)).save('assets/icon.png')"
./build.sh
```
Expected: creates `dist/Kakao Summarizer.app`. If `PIL` is not installed, `uv pip install pillow` first.

- [ ] **Step 4: Double-click test**

In Finder, navigate to `dist/` and double-click `Kakao Summarizer.app`.
Expected: the yellow window launches.

- [ ] **Step 5: Commit**

```bash
git add build.sh assets/README.md
git commit -m "feat: packaging script (icon + pyinstaller → .app)"
```

- [ ] **Step 6: Ignore build artifacts**

Append to `.gitignore`:

```
build/
dist/
*.spec
assets/icon.iconset/
assets/icon.icns
assets/icon.png
```

Commit:
```bash
git add .gitignore
git commit -m "chore: ignore pyinstaller build artifacts and generated icons"
```

---

## Task 15: Update CLAUDE.md gotcha

**Goal:** Supersede the "never prompt for directory" gotcha (per spec Migration Note).

**Files:**
- Modify: `CLAUDE.md`

- [ ] **Step 1: Read current gotcha line in `CLAUDE.md`**

Find the line: `- **Always write outputs to `output/`** — never prompt for directory`

- [ ] **Step 2: Replace with updated text**

Replace that line with:

```markdown
- **Default outputs to `output/`** — interactive CLI and desktop UI both allow override, but default stays `./output/`
```

- [ ] **Step 3: Commit**

```bash
git add CLAUDE.md
git commit -m "docs: update output-path gotcha (desktop UI allows override)"
```

---

## Task 16: Add README section for the desktop app

**Goal:** Document how to launch and build the `.app`.

**Files:**
- Modify: `README.md`

- [ ] **Step 1: Append a new section to `README.md`**

```markdown
## Desktop app (macOS)

Launch from source:

    uv run python app.py

Build a double-clickable `.app`:

    # Supply your own 1024×1024 PNG at assets/icon.png, or generate a placeholder:
    uv run python -c "from PIL import Image; Image.new('RGB',(1024,1024),(254,229,0)).save('assets/icon.png')"
    ./build.sh

The built app is at `dist/Kakao Summarizer.app`. All settings persist to
`~/Library/Application Support/kakao-summarizer/settings.json`.
```

- [ ] **Step 2: Commit**

```bash
git add README.md
git commit -m "docs: README section for desktop app"
```

---

## Self-Review Notes

After drafting this plan, these checks were run:

**Spec coverage:**
- Layout (single-form scroll) → Task 11
- KakaoTalk yellow theme → Task 11
- DeepSeek default → Task 4 (default settings) + Task 12 (MODELS order)
- Provider→Model cascade → Task 12 (`populateModels`)
- Custom prompt Append/Replace radio → Task 9 (`_build_system_prompt`) + Task 11 (HTML) + Task 12 (state)
- Output path field with folder picker, default `./output/` → Task 7 + Task 11 + Task 12
- Pre-run preview with count + samples → Task 5 + Task 12 (`runPreview`)
- Live progress + cancel → Task 2 (CancelledError) + Task 9 (threading + cancel flag) + Task 12 (`doRun`)
- Error as yellow-on-black toast → Task 12 (`toast`)
- Open HTML / Reveal in Finder → Task 8 + Task 11 + Task 12
- Settings persistence → Task 4 + Task 12 (`init` / `doRun`)
- Ollama model list with fallback → Task 6 + Task 12 (`refreshOllamaModels`)
- Path validation under `$HOME` → Task 7
- ZIP support retained → inherited from `summarize_kakao.load_input_file`; Task 11 accepts `.zip` in the hint.
- pyinstaller packaging with icon → Task 14

**Placeholders:** none found — all code blocks contain actual code, all commands are executable.

**Type consistency:** `parse_preview` returns `{room_name, total_parsed, date_matched, first_sample, last_sample}` in spec, bridge (Task 5), and frontend (Task 12). `run()` config dict shape consistent across Task 9 (bridge) and Task 12 (frontend). `CancelledError` defined in Task 2, caught in Task 9.

**Deferred to implementation judgment (noted in spec's Open Items):**
- Exact Anthropic model IDs — captured as hardcoded list in Task 12; verify against current Anthropic catalog at implementation time.
- Icon source — placeholder generation included in Task 14 so the build runs even without a final icon.
