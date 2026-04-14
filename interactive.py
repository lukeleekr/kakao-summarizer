"""Interactive prompts for kakao-summarizer when no CLI args are provided."""

from __future__ import annotations

import os
from argparse import Namespace
from datetime import datetime
from pathlib import Path

import questionary
from questionary import Style

_STYLE = Style(
    [
        ("qmark", "fg:#58a6ff bold"),
        ("question", "bold"),
        ("answer", "fg:#79c0ff bold"),
        ("pointer", "fg:#58a6ff bold"),
        ("highlighted", "fg:#58a6ff bold"),
        ("selected", "fg:#58a6ff"),
        ("separator", "fg:#484f58"),
        ("instruction", "fg:#484f58"),
    ]
)

_PROVIDER_DEFAULTS: dict[str, str] = {
    "ollama": "qwen3.5:35b",
    "deepseek": "deepseek-reasoner",
    "anthropic": "claude-haiku-4-5-20251001",
}


def _ask_file() -> str:
    """Prompt for input file path with validation."""
    while True:
        path = questionary.path(
            "카카오톡 내보내기 파일 경로를 입력하세요 (.csv / .txt / .zip):",
            style=_STYLE,
        ).ask()
        if path is None:
            raise SystemExit(0)
        p = Path(path)
        if not p.exists():
            print(f"  파일을 찾을 수 없습니다: {path}")
            continue
        if p.suffix.lower() not in (".csv", ".txt", ".zip"):
            print(
                f"  지원하지 않는 형식입니다: {p.suffix}  (.csv / .txt / .zip만 가능)"
            )
            continue
        return str(p)


def _ask_date() -> tuple[str | None, str | None, str | None]:
    """Return (date, date_from, date_to) — at most one set is non-None."""
    mode = questionary.select(
        "날짜 범위를 선택하세요:",
        choices=[
            questionary.Choice("오늘 날짜만", value="today"),
            questionary.Choice("특정 날짜 하루", value="single"),
            questionary.Choice("날짜 범위 (from ~ to)", value="range"),
            questionary.Choice("파일 전체 (날짜 필터 없음)", value="all"),
        ],
        style=_STYLE,
    ).ask()
    if mode is None:
        raise SystemExit(0)

    today = datetime.now().strftime("%Y-%m-%d")

    if mode == "today":
        return today, None, None

    if mode == "single":
        d = questionary.text(
            f"날짜를 입력하세요 (YYYY-MM-DD, 예: {today}):",
            default=today,
            style=_STYLE,
        ).ask()
        if d is None:
            raise SystemExit(0)
        return d.strip(), None, None

    if mode == "range":
        d_from = questionary.text(
            "시작 날짜 (YYYY-MM-DD):",
            style=_STYLE,
        ).ask()
        d_to = questionary.text(
            "종료 날짜 (YYYY-MM-DD):",
            style=_STYLE,
        ).ask()
        if d_from is None or d_to is None:
            raise SystemExit(0)
        return None, d_from.strip(), d_to.strip()

    # all
    return None, None, None


def _ask_provider() -> tuple[str, str, str | None]:
    """Return (provider, model, api_key)."""
    provider = questionary.select(
        "LLM 제공자를 선택하세요:",
        choices=[
            questionary.Choice(
                "🖥  Ollama  (로컬, 무료 — ollama 설치 필요)", value="ollama"
            ),
            questionary.Choice(
                "☁️  DeepSeek  (deepseek-reasoner 등, API 키 필요)", value="deepseek"
            ),
            questionary.Choice(
                "☁️  Anthropic  (Claude, API 키 필요)", value="anthropic"
            ),
        ],
        style=_STYLE,
    ).ask()
    if provider is None:
        raise SystemExit(0)

    default_model = _PROVIDER_DEFAULTS[provider]
    model = questionary.text(
        f"모델명 (기본값: {default_model}):",
        default=default_model,
        style=_STYLE,
    ).ask()
    if model is None:
        raise SystemExit(0)
    model = model.strip() or default_model

    api_key: str | None = None
    if provider == "deepseek":
        env_key = os.environ.get("DEEPSEEK_API_KEY", "")
        if not env_key:
            api_key = questionary.password(
                "DeepSeek API 키 (DEEPSEEK_API_KEY 환경변수 설정 시 생략 가능):",
                style=_STYLE,
            ).ask()
            if api_key is None:
                raise SystemExit(0)
        else:
            print("  ✓ DEEPSEEK_API_KEY 환경변수에서 API 키를 사용합니다.")

    elif provider == "anthropic":
        env_key = os.environ.get("ANTHROPIC_API_KEY", "")
        if not env_key:
            api_key = questionary.password(
                "Anthropic API 키 (ANTHROPIC_API_KEY 환경변수 설정 시 생략 가능):",
                style=_STYLE,
            ).ask()
            if api_key is None:
                raise SystemExit(0)
        else:
            print("  ✓ ANTHROPIC_API_KEY 환경변수에서 API 키를 사용합니다.")

    return provider, model, api_key or None


def run_interactive() -> Namespace:
    """Walk the user through all settings and return a populated Namespace."""
    print("\n  카카오톡 채팅 AI 요약기\n")

    file = _ask_file()
    date, date_from, date_to = _ask_date()
    provider, model, api_key = _ask_provider()

    output = questionary.text(
        "결과 저장 디렉토리:",
        default="./output/",
        style=_STYLE,
    ).ask()
    if output is None:
        raise SystemExit(0)

    verbose = questionary.confirm(
        "전처리 통계를 출력할까요?",
        default=False,
        style=_STYLE,
    ).ask()

    print()

    return Namespace(
        file=file,
        date=date,
        date_from=date_from,
        date_to=date_to,
        output=output.strip() or "./output/",
        provider=provider,
        model=model,
        api_key=api_key,
        num_ctx=65536,
        verbose=verbose or False,
    )
