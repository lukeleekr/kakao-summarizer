"""KakaoTalk group chat summarizer — generates structured markdown digests."""

from __future__ import annotations

import argparse
import csv
import io
import re
import sys
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path
from typing import TextIO

import ollama


# ---------------------------------------------------------------------------
# Task 2: CSV parsing and date filtering
# ---------------------------------------------------------------------------


def parse_csv(source: TextIO) -> list[dict]:
    """Parse KakaoTalk CSV export into list of message dicts."""
    reader = csv.reader(source)
    header = next(reader)
    if header != ["Date", "User", "Message"]:
        raise ValueError(
            f"Unexpected CSV header: {header}. Expected: Date,User,Message"
        )
    messages = []
    for row in reader:
        if len(row) < 3:
            continue
        messages.append(
            {
                "date": row[0].strip(),
                "user": row[1].strip(),
                "message": row[2],
            }
        )
    return messages


def parse_csv_file(file_path: str) -> list[dict]:
    """Parse CSV file with encoding fallback: utf-8-sig -> utf-8 -> euc-kr."""
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")
    for encoding in ("utf-8-sig", "utf-8", "euc-kr"):
        try:
            with open(path, encoding=encoding, newline="") as f:
                return parse_csv(f)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"Cannot decode {file_path} with utf-8-sig, utf-8, or euc-kr")


def filter_by_date(
    messages: list[dict],
    date_str: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
) -> list[dict]:
    """Filter messages by single date or date range (YYYY-MM-DD)."""

    def msg_date(m: dict) -> str:
        return m["date"][:10]

    if date_str:
        return [m for m in messages if msg_date(m) == date_str]
    if date_from and date_to:
        return [m for m in messages if date_from <= msg_date(m) <= date_to]
    return messages


def get_date_range(messages: list[dict]) -> tuple[str, str]:
    """Return (first_date, last_date) from message list."""
    dates = [m["date"][:10] for m in messages]
    return min(dates), max(dates)


# ---------------------------------------------------------------------------
# Task 3: System message removal and text normalization
# ---------------------------------------------------------------------------

SYSTEM_MSG_PATTERNS: list[re.Pattern] = [
    re.compile(r"^사진(\s*\d+장)?$"),
    re.compile(r"^동영상$"),
    re.compile(r"^이모티콘$"),
    re.compile(r"^음성메시지$"),
    re.compile(r"^지도$"),
    re.compile(r"^연락처$"),
    re.compile(r"^파일\s*:"),
    re.compile(r"^.+님이\s*(나갔|들어왔)습니다\.$"),
    re.compile(r"^삭제된 메시지입니다$"),
]


def remove_system_messages(messages: list[dict]) -> list[dict]:
    """Step 1: Remove system/media placeholder messages."""
    result = []
    for m in messages:
        text = m["message"].strip()
        if any(p.search(text) for p in SYSTEM_MSG_PATTERNS):
            continue
        result.append(m)
    return result


_FULLWIDTH_OFFSET = 0xFEE0
_FULLWIDTH_TRANS = str.maketrans(
    {chr(c): chr(c - _FULLWIDTH_OFFSET) for c in range(0xFF01, 0xFF5F)}
)


def normalize_text(text: str) -> str:
    """Step 2: Normalize whitespace, compress repeated jamo, full-width -> half-width.

    Full-width Latin/digits (U+FF01–U+FF5E) are mapped to ASCII via a targeted
    translation table instead of NFKC, because NFKC remaps standalone Hangul
    compatibility jamo (U+314x) to choseong codepoints (U+11xx), which breaks
    jamo compression and the noise-detection regexes downstream.
    """
    # Full-width Latin/punctuation -> ASCII (targeted, does not touch Korean)
    text = text.translate(_FULLWIDTH_TRANS)
    # Compress repeated jamo (operates on U+314x compatibility jamo)
    text = re.sub(r"(ㅋ){3,}", "ㅋㅋ", text)
    text = re.sub(r"(ㅎ){3,}", "ㅎㅎ", text)
    text = re.sub(r"(ㅠ){3,}", "ㅠㅠ", text)
    text = re.sub(r"(ㄷ){3,}", "ㄷㄷ", text)
    text = re.sub(r"(ㅇ){3,}", "ㅇㅇ", text)
    text = re.sub(r"(ㄴ){3,}", "ㄴㄴ", text)
    # Normalize horizontal whitespace (preserve newlines)
    text = re.sub(r"[^\S\n]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text


def normalize_messages(messages: list[dict]) -> list[dict]:
    """Apply normalization to all message texts."""
    return [{**m, "message": normalize_text(m["message"])} for m in messages]


# ---------------------------------------------------------------------------
# Task 4: Message stitching and URL-commentary pairing
# ---------------------------------------------------------------------------

URL_PATTERN = re.compile(r"https?://\S+")
STITCH_GAP = timedelta(minutes=3)
URL_PAIR_GAP = timedelta(minutes=2)


def _parse_dt(date_str: str) -> datetime:
    """Parse message datetime string."""
    return datetime.strptime(date_str, "%Y-%m-%d %H:%M:%S")


def stitch_messages(messages: list[dict]) -> list[dict]:
    """Step 3: Merge consecutive same-user messages within 3 min gap."""
    if not messages:
        return []
    result = [dict(messages[0])]
    for m in messages[1:]:
        prev = result[-1]
        time_gap = _parse_dt(m["date"]) - _parse_dt(prev["date"])
        if m["user"] == prev["user"] and time_gap <= STITCH_GAP:
            result[-1] = {**prev, "message": prev["message"] + "\n" + m["message"]}
        else:
            result.append(dict(m))
    return result


def _is_url_only(text: str) -> bool:
    """Check if message is just a URL."""
    return bool(URL_PATTERN.fullmatch(text.strip()))


def pair_url_commentary(messages: list[dict]) -> list[dict]:
    """Step 4: Merge URL-only message with following commentary from same user."""
    if not messages:
        return []
    result = []
    skip_next = False
    for i, m in enumerate(messages):
        if skip_next:
            skip_next = False
            continue
        if _is_url_only(m["message"]) and i + 1 < len(messages):
            nxt = messages[i + 1]
            time_gap = _parse_dt(nxt["date"]) - _parse_dt(m["date"])
            if (
                nxt["user"] == m["user"]
                and time_gap <= URL_PAIR_GAP
                and not _is_url_only(nxt["message"])
            ):
                result.append({**m, "message": m["message"] + "\n" + nxt["message"]})
                skip_next = True
                continue
        result.append(dict(m))
    return result


# ---------------------------------------------------------------------------
# Task 5: Noise classification, bot extraction, deduplication
# ---------------------------------------------------------------------------

EMOJI_PATTERN = re.compile(
    r"[\U0001F600-\U0001F64F"
    r"\U0001F300-\U0001F5FF"
    r"\U0001F680-\U0001F6FF"
    r"\U0001F1E0-\U0001F1FF"
    r"\U0001FA00-\U0001FAFF"
    r"\U00002702-\U000027B0"
    r"\u2600-\u27BF"
    r"\uFE0F]",
)
JAMO_NOISE = re.compile(r"^[ㄱ-ㅎㅏ-ㅣ]{1,6}$")
SHORT_INTERJECTIONS = frozenset(
    {
        "헐",
        "헉",
        "굿",
        "인정",
        "오",
        "완",
        "콜",
        "ok",
        "thx",
        "ㅇㅋ",
        "ㄱㅅ",
    }
)
JAMO_ABBREV = frozenset(
    {"ㄱㄱ", "ㄹㅇ", "ㅊㅊ", "ㅈㅅ", "ㅅㄱ", "ㅇㅈ", "ㄴㄴ", "ㅇㅇ"}
)


def _is_emoji_only(text: str) -> bool:
    """Check if message consists solely of emoji characters."""
    stripped = text.strip()
    if not stripped:
        return False
    cleaned = EMOJI_PATTERN.sub("", stripped).strip()
    return len(cleaned) == 0


def is_noise(text: str) -> bool:
    """Return True if message carries no meaningful information."""
    stripped = text.strip().lower()
    if not stripped:
        return True
    if _is_emoji_only(stripped):
        return True
    if JAMO_NOISE.match(stripped):
        return True
    if re.match(r"^[ㄱ-ㅎㅏ-ㅣ]+$", stripped) and len(stripped) <= 8:
        return True
    if stripped in SHORT_INTERJECTIONS:
        return True
    if stripped in JAMO_ABBREV:
        return True
    no_emoji = EMOJI_PATTERN.sub("", stripped).strip()
    if len(no_emoji) <= 1 and len(stripped) > len(no_emoji):
        return True
    return False


def classify_noise(messages: list[dict]) -> list[dict]:
    """Step 5: Remove noise/reaction-only messages."""
    return [m for m in messages if not is_noise(m["message"])]


BOT_SENDERS = frozenset({"바이브랩스 랩장"})
BOT_KEYWORDS = re.compile(r"하이라이트|중요\s*정보|주요\s*소식")
BOT_SEPARATORS = re.compile(r"={4,}|-{4,}")


def _is_bot_summary(m: dict) -> bool:
    """Detect structured bot-generated summary messages."""
    if m["user"] not in BOT_SENDERS:
        return False
    text = m["message"]
    if len(text) < 100:
        return False
    return len(BOT_SEPARATORS.findall(text)) >= 2 and bool(BOT_KEYWORDS.search(text))


def extract_bot_summaries(messages: list[dict]) -> tuple[list[dict], list[dict]]:
    """Step 6: Separate bot summary messages from regular content."""
    content: list[dict] = []
    bot_summaries: list[dict] = []
    for m in messages:
        (bot_summaries if _is_bot_summary(m) else content).append(m)
    return content, bot_summaries


DEDUP_GAP = timedelta(minutes=5)


def deduplicate(messages: list[dict]) -> list[dict]:
    """Step 7: Remove consecutive duplicate messages from the same user."""
    if not messages:
        return []
    result = [messages[0]]
    for m in messages[1:]:
        is_dup = False
        if not URL_PATTERN.search(m["message"]):
            for j in range(len(result) - 1, -1, -1):
                prev = result[j]
                time_gap = _parse_dt(m["date"]) - _parse_dt(prev["date"][:19])
                if time_gap > DEDUP_GAP:
                    break
                if prev["user"] != m["user"]:
                    break
                if prev["user"] == m["user"] and prev["message"] == m["message"]:
                    is_dup = True
                    break
        if not is_dup:
            result.append(m)
    return result


# ---------------------------------------------------------------------------
# Task 6: Full pipeline + token estimation
# ---------------------------------------------------------------------------


def preprocess(messages: list[dict]) -> tuple[list[dict], list[dict]]:
    """Run full 7-step preprocessing pipeline. Returns (content, bot_summaries)."""
    msgs = remove_system_messages(messages)
    msgs = normalize_messages(msgs)
    msgs = stitch_messages(msgs)
    msgs = pair_url_commentary(msgs)
    msgs = classify_noise(msgs)
    content, bot_summaries = extract_bot_summaries(msgs)
    content = deduplicate(content)
    return content, bot_summaries


def estimate_tokens(text: str) -> int:
    """Estimate token count. Korean: ~1.5 tok/char, ASCII: ~0.25 tok/char, URLs: 30 flat."""
    urls = URL_PATTERN.findall(text)
    url_tokens = len(urls) * 30
    text_no_urls = URL_PATTERN.sub("", text)
    korean_chars = sum(
        1
        for c in text_no_urls
        if "\uac00" <= c <= "\ud7af" or "\u3131" <= c <= "\u318e"
    )
    ascii_chars = sum(1 for c in text_no_urls if c.isascii() and not c.isspace())
    return int(korean_chars * 1.5 + ascii_chars * 0.25 + url_tokens)


def format_messages_for_llm(messages: list[dict]) -> str:
    """Format preprocessed messages as readable text for LLM input."""
    lines = []
    for m in messages:
        time_str = m["date"][11:16]
        lines.append(f"[{time_str}] {m['user']}: {m['message']}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Task 8: LLM integration (Ollama + chunking)
# ---------------------------------------------------------------------------


def build_user_prompt(content_text: str, bot_summary_text: str, date_label: str) -> str:
    """Build the user prompt with chat content and optional bot summary."""
    parts = [f"다음은 {date_label} 바이브랩스 카카오톡 채팅 내용입니다.\n"]
    if bot_summary_text.strip():
        parts.append(f"## 참고: 봇 요약 (보조 컨텍스트)\n{bot_summary_text}\n")
    parts.append(f"## 채팅 내용\n{content_text}\n")
    parts.append("위 채팅을 분석하여 트렌드 요약을 작성해주세요.")
    return "\n".join(parts)


def call_llm(
    system_prompt: str,
    user_prompt: str,
    model: str = "qwen3.5:35b",
    num_ctx: int = 65536,
) -> str:
    """Call Ollama LLM and return the response text."""
    response = ollama.chat(
        model=model,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        options={"num_ctx": num_ctx},
    )
    return response.message.content


def chunk_messages_by_time(messages: list[dict], n_chunks: int = 3) -> list[list[dict]]:
    """Split messages into N roughly equal time-based chunks."""
    if not messages:
        return []
    times = [_parse_dt(m["date"]) for m in messages]
    t_min, t_max = min(times), max(times)
    span = (t_max - t_min) / n_chunks
    if span.total_seconds() == 0:
        return [messages]
    chunks: list[list[dict]] = [[] for _ in range(n_chunks)]
    for m, t in zip(messages, times):
        idx = min(int((t - t_min) / span), n_chunks - 1)
        chunks[idx].append(m)
    return [c for c in chunks if c]


def summarize(
    content: list[dict],
    bot_summaries: list[dict],
    date_label: str,
    model: str = "qwen3.5:35b",
    num_ctx: int = 65536,
    prompt_template_path: str = "prompt_template.txt",
    verbose: bool = False,
) -> str:
    """Run summarization: single-pass or chunked fallback."""
    system_prompt = Path(prompt_template_path).read_text(encoding="utf-8")
    content_text = format_messages_for_llm(content)
    bot_text = "\n---\n".join(m["message"][:1000] for m in bot_summaries[:3])
    total_tokens = estimate_tokens(content_text) + estimate_tokens(bot_text)

    if verbose:
        print(f"Content messages: {len(content)}")
        print(f"Bot summaries: {len(bot_summaries)}")
        print(f"Estimated tokens: {total_tokens}")

    if total_tokens <= 50_000:
        user_prompt = build_user_prompt(content_text, bot_text, date_label)
        try:
            return call_llm(system_prompt, user_prompt, model=model, num_ctx=num_ctx)
        except Exception as e:
            if "context length" in str(e).lower():
                if verbose:
                    print("Context overflow detected, falling back to chunking...")
            else:
                raise

    # Chunked fallback
    chunks = chunk_messages_by_time(content, n_chunks=3)
    partial_summaries = []
    for i, chunk in enumerate(chunks, 1):
        chunk_text = format_messages_for_llm(chunk)
        chunk_prompt = build_user_prompt(
            chunk_text, bot_text if i == 1 else "", date_label
        )
        chunk_prompt += f"\n\n(이것은 전체 {len(chunks)}개 파트 중 {i}번째입니다. 토픽과 핵심 논의만 추출해주세요.)"
        if verbose:
            print(f"Processing chunk {i}/{len(chunks)} ({len(chunk)} messages)...")
        partial = call_llm(system_prompt, chunk_prompt, model=model, num_ctx=num_ctx)
        partial_summaries.append(partial)

    merge_prompt = (
        f"다음은 {date_label} 바이브랩스 카카오톡 채팅의 파트별 요약입니다.\n\n"
        + "\n\n---\n\n".join(
            f"## 파트 {i + 1}\n{s}" for i, s in enumerate(partial_summaries)
        )
        + "\n\n위 파트별 요약을 하나의 통합 요약으로 합쳐주세요. 토픽을 통합하고, 중복을 제거하고, 최종 출력 형식에 맞춰 작성해주세요."
    )
    if verbose:
        print("Merging partial summaries...")
    return call_llm(system_prompt, merge_prompt, model=model, num_ctx=num_ctx)


# ---------------------------------------------------------------------------
# Task 9: CLI entry point + output
# ---------------------------------------------------------------------------


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(
        description="Summarize KakaoTalk group chat into structured markdown digest"
    )
    parser.add_argument("--file", required=True, help="Path to KakaoTalk CSV export")
    date_group = parser.add_mutually_exclusive_group()
    date_group.add_argument("--date", help="Single date (YYYY-MM-DD, default: today)")
    date_group.add_argument("--date-from", help="Range start (YYYY-MM-DD)")
    parser.add_argument(
        "--date-to", help="Range end (YYYY-MM-DD, requires --date-from)"
    )
    parser.add_argument("--output", default="./output/", help="Output directory")
    parser.add_argument("--model", default="qwen3.5:35b", help="Ollama model name")
    parser.add_argument(
        "--num-ctx", type=int, default=65536, help="Ollama context window size"
    )
    parser.add_argument(
        "--verbose", action="store_true", help="Print preprocessing stats"
    )
    args = parser.parse_args(argv)
    if args.date_from and not args.date_to:
        parser.error("--date-from requires --date-to")
    if args.date_to and not args.date_from:
        parser.error("--date-to requires --date-from")
    return args


def make_output_filename(date_start: str, date_end: str | None = None) -> str:
    """Generate output filename."""
    if date_end and date_end != date_start:
        return f"AI_trend_summary_{date_start}~{date_end}.md"
    return f"AI_trend_summary_{date_start}.md"


def validate_output(text: str) -> bool:
    """Check if LLM output is well-formed."""
    if len(text) < 500:
        return False
    if not re.search(r"##\s+\d+\.", text):
        return False
    return True


def main(argv: list[str] | None = None) -> None:
    """Main entry point."""
    args = parse_args(argv)
    if not args.date and not args.date_from:
        args.date = datetime.now().strftime("%Y-%m-%d")

    print(f"Reading {args.file}...")
    try:
        all_messages = parse_csv_file(args.file)
    except (FileNotFoundError, ValueError) as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    if args.date:
        messages = filter_by_date(all_messages, date_str=args.date)
        date_label = args.date.replace("-", ".")
        date_start, date_end = args.date, None
    else:
        messages = filter_by_date(
            all_messages, date_from=args.date_from, date_to=args.date_to
        )
        date_label = (
            f"{args.date_from.replace('-', '.')}~{args.date_to.replace('-', '.')}"
        )
        date_start, date_end = args.date_from, args.date_to

    if not messages:
        first, last = get_date_range(all_messages)
        print(
            f"Error: No messages found for {date_label}. Available range: {first} to {last}",
            file=sys.stderr,
        )
        sys.exit(1)

    print(f"Found {len(messages)} messages for {date_label}")
    content, bot_summaries = preprocess(messages)
    print(
        f"After preprocessing: {len(content)} content messages, {len(bot_summaries)} bot summaries"
    )

    # Check Ollama is running and model is available
    try:
        models = ollama.list()
    except Exception:
        print("Error: Ollama is not running. Start with: ollama serve", file=sys.stderr)
        sys.exit(1)
    available = [m.model for m in models.models] if models.models else []
    if not any(m == args.model or m.startswith(args.model + ":") for m in available):
        print(
            f"Error: Model {args.model} not found. Run: ollama pull {args.model}",
            file=sys.stderr,
        )
        print(f"Available models: {', '.join(available)}", file=sys.stderr)
        sys.exit(1)

    print(f"Generating summary with {args.model}...")
    result = summarize(
        content=content,
        bot_summaries=bot_summaries,
        date_label=date_label,
        model=args.model,
        num_ctx=args.num_ctx,
        verbose=args.verbose,
    )

    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)
    filename = make_output_filename(date_start, date_end)
    output_path = output_dir / filename

    if not validate_output(result):
        raw_path = output_dir / filename.replace(".md", "_raw.md")
        raw_path.write_text(result, encoding="utf-8")
        print(f"Warning: LLM output appears malformed. Raw output saved to {raw_path}")

    output_path.write_text(result, encoding="utf-8")
    print(f"Summary saved to {output_path}")


if __name__ == "__main__":
    main()
