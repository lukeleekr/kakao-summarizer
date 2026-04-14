# Kakao Summarizer — Desktop UI Design

**Date:** 2026-04-14
**Status:** Approved, pending implementation plan
**Target:** Double-clickable macOS `.app` that wraps the existing `summarize_kakao.py` CLI with a modern-edge, KakaoTalk-yellow GUI.

## Goals

- One-click summarization: drop a chat file, pick dates, hit Run, see HTML.
- Match KakaoTalk brand yellow (`#FEE500`) with dark-on-yellow typography.
- Zero new languages — Python + HTML/CSS/JS only.
- Preserve the CLI (`summarize_kakao.py`, `interactive.py`) unchanged in behavior; desktop UI is a new surface on the same library.

## Non-Goals (MVP)

- Windows/Linux builds. macOS only.
- Multi-file merge, drag-and-drop, cost estimator, recent-runs history, num_ctx slider, room-name override, dark mode, localization. All deferred to v2.
- Automated E2E UI tests.

## Architecture

Single `pywebview` window. Python process wraps a native WKWebView. HTML/CSS/JS frontend talks to Python via the `window.pywebview.api` bridge. `summarize_kakao.py` becomes a library — no forked subprocess, no HTTP server.

```
┌──────────────── kakao-summarizer.app ────────────────┐
│  app.py          pywebview bootstrap, Window         │
│     │                                                │
│     ├─ web/index.html, styles.css, app.js  (UI)      │
│     └─ bridge.py  @expose methods:                   │
│                    pick_file, parse_preview, run,    │
│                    cancel, reveal, open_html,        │
│                    list_ollama_models,               │
│                    load_settings, save_settings      │
│                                                      │
│  summarize_kakao.py   (imported as lib)              │
│  prompt_template.txt  (default prompt source)        │
└──────────────────────────────────────────────────────┘
```

### Core design decisions (resolved during brainstorming)

| # | Decision | Resolution |
|---|---|---|
| 1 | Platform | Native `.app` via pywebview (Python + WKWebView) |
| 2 | Layout | Single-form scroll — all fields on one page, sticky Run button |
| 3 | Theme | KakaoTalk yellow `#FEE500`, dark `#191919` text and buttons |
| 4 | Default LLM | `deepseek-reasoner` (DeepSeek provider) |
| 5 | Output path | Optional field, default `./output/`, folder picker, persisted |
| 6 | Custom prompt | `<textarea>` + two radios: **Append to default** (default) / **Replace default** |
| 7 | Provider taxonomy | Two-stage: Provider → Model. Gemma/Qwen are Ollama models, not providers |

## File Layout (new files)

```
app.py                       # pywebview entrypoint (~80 lines)
bridge.py                    # @expose API surface (~150 lines)
web/
  index.html                 # single-form scroll
  styles.css                 # KakaoTalk yellow theme
  app.js                     # form handlers, progress streaming
assets/
  icon.png                   # 1024x1024 source (user-supplied)
  icon.icns                  # macOS icon (built from icon.png)
build.sh                     # pyinstaller → .app
tests/
  test_bridge.py             # new: unit tests for bridge methods
```

`summarize_kakao.py` gets one surgical change: extract the main flow into a callable:

```python
def run(args: Namespace,
        on_progress: Callable[[dict], None] | None = None,
        should_cancel: Callable[[], bool] | None = None) -> Path: ...
```

CLI and interactive modes keep working unchanged — they pass `on_progress=None, should_cancel=None`. No forking of logic.

## Data Flow (happy path)

1. **Launch** — `app.py` starts pywebview, loads `web/index.html`. On window ready, JS calls `bridge.load_settings()` to rehydrate last-used provider, model, output path, custom prompt radio choice.
2. **Pick file** — user clicks the "Choose file" chip → `bridge.pick_file()` opens native file dialog (`create_file_dialog`), filter `.csv .txt .md .zip`. Selected path displayed.
3. **Dates** — two `<input type="date">` fields for `from` and `to`. Inline validation: `from <= to`, both required.
4. **Pre-run preview** — after file + dates are set (debounce 300ms), JS calls `bridge.parse_preview(file, date_from, date_to)`. Bridge runs only the parsing and filtering steps of `summarize_kakao.py` (no LLM call), returns `{room_name, total_parsed, date_matched, first_sample, last_sample}` where `total_parsed` is message count across the whole file and `date_matched` is the subset inside the date range. Rendered as a yellow-tinted card above Run. If `date_matched == 0`, Run is disabled with inline message.
5. **Provider → Model** — two dropdowns. Provider options: Ollama / DeepSeek / Anthropic. Model list populated dynamically:
   - **DeepSeek:** `deepseek-reasoner` (default, selected on first open), `deepseek-chat`.
   - **Ollama:** `bridge.list_ollama_models()` shells `ollama list` and parses; on failure or timeout (2s) falls back to `[qwen3.5:35b, gemma3:27b]`.
   - **Anthropic:** `claude-haiku-4-5-20251001`, `claude-sonnet-4-5`, `claude-opus-4-6`.
6. **Custom prompt block** — radio group `(•) Append to default  ( ) Replace default` (default selection = Append). A `<textarea>` beneath with placeholder text "Optional instructions for the summarizer…". The system prompt sent to the LLM is built as follows:
   - textarea empty → `prompt_template.txt` content, regardless of radio (radio has no effect).
   - non-empty + Append → `prompt_template.txt` content + `\n\n---\n\n` + user text, as a single system message.
   - non-empty + Replace → user text alone as the system message.
   - The default prompt content is never displayed in the UI (per brief).
7. **Output path** — text input, default `./output/`, 📁 button opens folder picker (`create_file_dialog(dialog_type=FOLDER_DIALOG)`). Persisted across runs.
8. **Run** — button enabled only when file + valid dates + `date_matched > 0`. On click, `bridge.run({...})` starts a Python worker thread; frontend switches to progress view:
   - Spinner + stage label: `"Preprocessing…"` → `"Summarizing… (chunk N of M)"` when multi-pass, or `"Summarizing…"` when single-pass (below 90K token threshold) → `"Rendering HTML…"`
   - Elapsed time counter (frontend-driven, updates every 1s)
   - Cancel button (large, dark on yellow)
   - Python worker calls `window.evaluate_js('window.onProgress({stage, chunk, total, message})')` at each boundary. `chunk`/`total` are omitted for single-pass runs. `message` is an optional short human-readable string (e.g., parsed count, model response status).
9. **Done** — HTML path returned. Frontend shows a "✓ Saved" card with:
   - `Open HTML` button → `bridge.open_html(path)` via `webbrowser.open()`
   - `Reveal in Finder` button → `bridge.reveal(path)` via `subprocess.run(["open", "-R", path])`
   - Form state retained for quick re-run.

## Bridge API Surface

All methods return `{ok: bool, error?: str, data?: ...}` for uniform frontend handling.

| Method | Args | Returns |
|---|---|---|
| `load_settings()` | — | `{provider, model, output_dir, prompt_mode}` |
| `save_settings(obj)` | settings dict | `{ok}` |
| `pick_file()` | — | `{path}` or `{ok:false, error:"cancelled"}` |
| `pick_folder(start)` | start path | `{path}` |
| `parse_preview(file, date_from, date_to)` | — | `{room_name, total_parsed, date_matched, first_sample, last_sample}` |
| `list_ollama_models()` | — | `{models: [...]}` (falls back on timeout) |
| `run(config)` | full form dict | `{html_path}` (blocks; progress streamed via `evaluate_js`) |
| `cancel()` | — | `{ok}` (sets cancel flag checked by worker) |
| `open_html(path)` | path | `{ok}` |
| `reveal(path)` | path | `{ok}` |

Settings persisted to `~/Library/Application Support/kakao-summarizer/settings.json`.

## Error Handling

All bridge methods return `{ok, error?, data?}`. Frontend renders errors as a yellow-on-black toast dismissed on click. Specific cases:

- **Missing API key** (`DEEPSEEK_API_KEY` or `ANTHROPIC_API_KEY` absent) → error names the env var; inline password field revealed to enter it for this session only (never persisted).
- **File parse failure** → show first 3 lines that failed; offer "switch format?" hint.
- **LLM timeout / network failure** → progress card flips red, Cancel becomes "Retry".
- **User-cancel** → cooperative via `should_cancel` callback checked between chunks. Partial result discarded; no "Saved partial" surprise.
- **Ollama not running** → `list_ollama_models()` returns fallback list + warning banner ("Ollama unreachable — showing defaults").

## Security / Filesystem

- No outbound network except to configured LLM provider endpoints.
- API keys typed into the inline field live in Python memory only; not written to settings.
- File paths validated: no traversal past user's selected directory; output path resolved via `Path.resolve()` + `is_relative_to(Path.home())` check (reject writes outside `$HOME`).
- `subprocess.run` calls (`ollama list`, `open -R`) use list-form args, never shell=True.

## Testing

- **Existing pytest suite** covers `summarize_kakao.py` (parsing, preprocessing, LLM stub). Unchanged, still source of truth for correctness.
- **New: `tests/test_bridge.py`** — unit tests for each `@expose` method with pywebview's `window` mocked:
  - `load_settings` / `save_settings` roundtrip with tmpdir
  - `parse_preview` returns correct counts for fixture chat files
  - `list_ollama_models` fallback when `ollama` binary absent
  - `run` invokes `summarize_kakao.run()` with properly mapped args
  - Path validation rejects traversal attempts in `pick_folder` / output path
- **Manual smoke test** before each release: full happy path + cancel + API key error.
- **No E2E UI automation.** Desktop app automation ROI is poor for this scope.

## Packaging

`build.sh`:

```bash
#!/bin/bash
set -euo pipefail
# 1. Convert icon.png → icon.icns via iconutil (macOS built-in)
# 2. pyinstaller --windowed --onefile \
#      --icon=assets/icon.icns \
#      --name "Kakao Summarizer" \
#      --add-data "web:web" \
#      --add-data "prompt_template.txt:." \
#      app.py
```

Produces `dist/Kakao Summarizer.app`, expected size 30–40 MB. User supplies `assets/icon.png` (1024×1024); `build.sh` handles conversion.

## Migration Note

The `CLAUDE.md` gotcha *"Always write outputs to `output/` — never prompt for directory"* is superseded by the Q1 design decision. During implementation, `CLAUDE.md` line will be updated to: *"Default output to `./output/`; desktop UI allows override. Interactive CLI currently also allows override (see `interactive.py`)."*

## Open Items for Implementation Plan

- Exact threading model for `bridge.run()` — `threading.Thread` + thread-safe cancel flag vs `concurrent.futures` executor.
- Debounce and request coalescing for `parse_preview` on rapid date changes.
- Which Anthropic model IDs to expose in the dropdown (model registry drifts — verify at plan time).
- Icon source — user to provide, or do we generate a placeholder chat-bubble-with-yellow icon for v0.1?

## Scope Boundary

This spec covers the UI shell, bridge API, packaging, and testing strategy only. The summarization engine (`summarize_kakao.py`) changes to a single `run()` signature extraction — no rewrites, no new summarization features. Any prompt-template or preprocessing changes are out of scope for this spec.
