# kakao-summarizer

## Project Overview

CLI tool that takes KakaoTalk chat exports (CSV, TXT, MD, or ZIP) and produces an HTML digest via LLM summarization. Supports four input formats, handles Korean text normalization quirks, and uses DeepSeek reasoner as the default provider. Single-file monolith at ~1200 lines.

## Commands

```bash
pytest                                          # all tests
python summarize_kakao.py                       # interactive mode
python summarize_kakao.py --file chat.zip --date-from 2026-03-27 --date-to 2026-03-29 --provider deepseek
```

**Always pass `--provider deepseek`** unless user asks for Ollama/Anthropic. CLI default is `ollama` for backward compat, but DeepSeek is what Luke uses (Ollama hangs on large exports).

**Use `--date-from` + `--date-to` for multi-day files.** `--date` filters to single day only — silently drops other days.

## Gotchas

- **Default outputs to `output/`** — interactive CLI and desktop UI both allow override, but default stays `./output/`
- **Text normalization avoids NFKC** — deliberate, not laziness. NFKC breaks Hangul jamo-compression regexes. See `summarize_kakao.py:353`.
- **MD paste format has no user delimiter** — `user=""` for every message. Downstream code must handle empty users.
- **Preprocessing order matters** — 7-step pipeline in `preprocess()`, steps depend on prior ones. Add new steps in the right position, don't append.
- **Prompt is external** — `prompt_template.txt` is the system prompt. Edit the template, not Python, for output shape changes.
- **`openai` package is the DeepSeek HTTP client** — there is no OpenAI provider

## References

- `prompt_template.txt` — LLM system prompt (output format rules)
- Inherits conventions from `~/projects/CLAUDE.md`
