"""KakaoTalk group chat summarizer — generates structured HTML digests."""

from __future__ import annotations

import argparse
import csv
import io
import os
import re
import sys
import zipfile
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import TextIO

import markdown as _md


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
# Task 2b: TXT parsing (KakaoTalk native export format)
# ---------------------------------------------------------------------------

_TXT_MSG_RE = re.compile(
    r"^(\d{4})\.\s+(\d{1,2})\.\s+(\d{1,2})\.\s+(오전|오후)\s+(\d{1,2}):(\d{2}),\s+(.+?)\s*:\s*(.*)"
)
_TXT_SYS_RE = re.compile(
    r"^(\d{4})\.\s+(\d{1,2})\.\s+(\d{1,2})\.\s+(오전|오후)\s+(\d{1,2}):(\d{2}):\s*(.*)"
)
_TXT_DAY_RE = re.compile(r"^\d{4}년 \d+월 \d+일")
_TXT_HEADER_RE = re.compile(r"^(Talk_|저장한 날짜)")


def _parse_korean_time(ampm: str, hour: int, minute: int) -> tuple[int, int]:
    """Convert Korean AM/PM hour to 24-hour format."""
    if ampm == "오전":
        return (0 if hour == 12 else hour), minute
    return hour if hour == 12 else hour + 12, minute


def parse_txt(source: TextIO) -> list[dict]:
    """Parse KakaoTalk TXT export into list of message dicts."""
    messages: list[dict] = []
    current: dict | None = None

    for raw_line in source:
        line = raw_line.rstrip("\n").lstrip("\ufeff")

        msg_m = _TXT_MSG_RE.match(line)
        if msg_m:
            if current:
                messages.append(current)
            year, month, day, ampm, hour, minute, user, text = msg_m.groups()
            h, m = _parse_korean_time(ampm, int(hour), int(minute))
            dt = f"{year}-{int(month):02d}-{int(day):02d} {h:02d}:{m:02d}:00"
            current = {"date": dt, "user": user.strip(), "message": text}
            continue

        if _TXT_SYS_RE.match(line):
            if current:
                messages.append(current)
                current = None
            continue

        if current is None:
            continue
        stripped = line.strip()
        if (
            not stripped
            or _TXT_DAY_RE.match(stripped)
            or _TXT_HEADER_RE.match(stripped)
        ):
            continue
        current = {**current, "message": current["message"] + "\n" + stripped}

    if current:
        messages.append(current)
    return messages


def parse_txt_file(file_path: str) -> list[dict]:
    """Parse TXT file with encoding fallback."""
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")
    for encoding in ("utf-8-sig", "utf-8", "euc-kr"):
        try:
            with open(path, encoding=encoding) as f:
                return parse_txt(f)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"Cannot decode {file_path} with utf-8-sig, utf-8, or euc-kr")


def parse_zip_file(file_path: str) -> list[dict]:
    """Extract and parse all TXT/CSV files from a ZIP archive, sorted by name."""
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")

    all_messages: list[dict] = []
    with zipfile.ZipFile(path, "r") as zf:
        names = sorted(n for n in zf.namelist() if n.lower().endswith((".txt", ".csv")))
        if not names:
            raise ValueError(f"No .txt or .csv files found in {file_path}")
        for name in names:
            data = zf.read(name)
            text: str | None = None
            for enc in ("utf-8-sig", "utf-8", "euc-kr"):
                try:
                    text = data.decode(enc)
                    break
                except UnicodeDecodeError:
                    continue
            if text is None:
                continue
            if name.lower().endswith(".csv"):
                msgs = parse_csv(io.StringIO(text))
            else:
                msgs = parse_txt(io.StringIO(text))
            all_messages.extend(msgs)

    all_messages.sort(key=lambda m: m["date"])
    seen: set[tuple] = set()
    result: list[dict] = []
    for m in all_messages:
        key = (m["date"], m["user"], m["message"])
        if key not in seen:
            seen.add(key)
            result.append(m)
    return result


def parse_zip_md_file(file_path: str) -> list[dict]:
    """Handle ZIP containing .md files (same dedup/sort as parse_zip_file)."""
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")
    all_messages: list[dict] = []
    with zipfile.ZipFile(path, "r") as zf:
        names = sorted(zf.namelist())
        for name in names:
            data = zf.read(name)
            text: str | None = None
            for enc in ("utf-8-sig", "utf-8", "euc-kr"):
                try:
                    text = data.decode(enc)
                    break
                except UnicodeDecodeError:
                    continue
            if text is None:
                continue
            suffix = name.lower().split(".")[-1]
            if suffix == "csv":
                msgs = parse_csv(io.StringIO(text))
            elif suffix == "md":
                msgs = parse_md_chat(io.StringIO(text))
            else:
                msgs = parse_txt(io.StringIO(text))
            all_messages.extend(msgs)
    all_messages.sort(key=lambda m: m["date"])
    seen: set[tuple] = set()
    result: list[dict] = []
    for m in all_messages:
        key = (m["date"], m["user"], m["message"])
        if key not in seen:
            seen.add(key)
            result.append(m)
    return result


# ---------------------------------------------------------------------------
# Task 2c: MD paste format (오전/오후 H:MM username message, no delimiter)
# ---------------------------------------------------------------------------

_MD_DAY_RE = re.compile(r"^(\d{4})년 (\d{1,2})월 (\d{1,2})일")
_MD_MSG_RE = re.compile(r"^(오전|오후) (\d{1,2}):(\d{2})\s+(.*)")


def parse_md_chat(source: TextIO) -> list[dict]:
    """Parse KakaoTalk paste/MD format: 오전/오후 H:MM {username+message on one line}.

    Username cannot be reliably separated from message (no delimiter), so user=""
    and message contains the full line. format_messages_for_llm handles empty user.
    """
    messages: list[dict] = []
    current_date = ""
    current: dict | None = None

    for raw_line in source:
        line = raw_line.rstrip("\n").lstrip("\ufeff")

        day_m = _MD_DAY_RE.match(line)
        if day_m:
            if current:
                messages.append(current)
                current = None
            year, month, day = day_m.groups()
            current_date = f"{year}-{int(month):02d}-{int(day):02d}"
            continue

        msg_m = _MD_MSG_RE.match(line)
        if msg_m:
            if current:
                messages.append(current)
            if not current_date:
                continue
            ampm, hour, minute, rest = msg_m.groups()
            h, m = _parse_korean_time(ampm, int(hour), int(minute))
            dt = f"{current_date} {h:02d}:{m:02d}:00"
            current = {"date": dt, "user": "", "message": rest.strip()}
            continue

        if current is not None:
            stripped = line.strip()
            if stripped:
                current = {**current, "message": current["message"] + "\n" + stripped}

    if current:
        messages.append(current)
    return messages


def parse_md_file(file_path: str) -> list[dict]:
    """Parse .md chat file with encoding fallback."""
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")
    for encoding in ("utf-8-sig", "utf-8", "euc-kr"):
        try:
            with open(path, encoding=encoding) as f:
                return parse_md_chat(f)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"Cannot decode {file_path} with utf-8-sig, utf-8, or euc-kr")


def load_input_file(file_path: str) -> list[dict]:
    """Auto-detect file type (CSV/TXT/MD/ZIP) and parse into message dicts."""
    if file_path == "-":
        return parse_md_chat(sys.stdin)
    suffix = Path(file_path).suffix.lower()
    if suffix == ".zip":
        return parse_zip_file(file_path)
    elif suffix == ".csv":
        return parse_csv_file(file_path)
    elif suffix == ".txt":
        return parse_txt_file(file_path)
    elif suffix == ".md":
        return parse_md_file(file_path)
    else:
        raise ValueError(
            f"Unsupported file type: {suffix}. Expected .csv, .txt, .md, or .zip"
        )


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
    text = text.translate(_FULLWIDTH_TRANS)
    text = re.sub(r"(ㅋ){3,}", "ㅋㅋ", text)
    text = re.sub(r"(ㅎ){3,}", "ㅎㅎ", text)
    text = re.sub(r"(ㅠ){3,}", "ㅠㅠ", text)
    text = re.sub(r"(ㄷ){3,}", "ㄷㄷ", text)
    text = re.sub(r"(ㅇ){3,}", "ㅇㅇ", text)
    text = re.sub(r"(ㄴ){3,}", "ㄴㄴ", text)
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
        # Skip stitching for MD-format messages where user is unknown
        if not m["user"] or not prev["user"]:
            result.append(dict(m))
            continue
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
        if m["user"]:
            lines.append(f"[{time_str}] {m['user']}: {m['message']}")
        else:
            lines.append(f"[{time_str}] {m['message']}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Task 7: HTML output generation
# ---------------------------------------------------------------------------

_HTML_TEMPLATE = """\
<!DOCTYPE html>
<html lang="ko">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{title}</title>
  <style>
    *, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans KR",
                   "Apple SD Gothic Neo", sans-serif;
      background: #0d1117;
      color: #c9d1d9;
      line-height: 1.75;
      padding: 2.5rem 1rem 4rem;
    }}
    .container {{ max-width: 820px; margin: 0 auto; }}
    h1 {{
      font-size: 1.65rem;
      font-weight: 700;
      color: #f0f6fc;
      border-bottom: 2px solid #1f6feb;
      padding-bottom: 0.6rem;
      margin-bottom: 0.4rem;
    }}
    .meta {{
      font-size: 0.8rem;
      color: #484f58;
      margin-bottom: 2rem;
    }}
    h2 {{
      font-size: 1.1rem;
      font-weight: 600;
      color: #79c0ff;
      background: rgba(31, 111, 235, 0.08);
      border-left: 3px solid #1f6feb;
      padding: 0.55rem 0.9rem;
      margin-top: 2.5rem;
      margin-bottom: 0.8rem;
      border-radius: 0 6px 6px 0;
    }}
    h3 {{
      font-size: 0.95rem;
      font-weight: 600;
      color: #d2a8ff;
      margin-top: 1.4rem;
      margin-bottom: 0.4rem;
    }}
    p {{ margin: 0.6rem 0; color: #c9d1d9; }}
    ul {{ margin: 0.5rem 0 0.5rem 1.3rem; }}
    li {{ margin: 0.45rem 0; color: #c9d1d9; line-height: 1.65; }}
    li p {{ margin: 0; }}
    blockquote {{
      border-left: 3px solid #6e40c9;
      padding: 0.45rem 0.9rem;
      margin: 0.8rem 0;
      background: rgba(110, 64, 201, 0.08);
      border-radius: 0 6px 6px 0;
      color: #d2a8ff;
      font-size: 0.93rem;
    }}
    a {{
      color: #58a6ff;
      text-decoration: none;
      border-bottom: 1px solid rgba(88, 166, 255, 0.3);
      transition: border-color 0.15s;
    }}
    a:hover {{ border-color: #58a6ff; color: #79c0ff; }}
    code {{
      background: rgba(110, 64, 201, 0.18);
      padding: 0.1em 0.4em;
      border-radius: 4px;
      font-size: 0.88em;
      color: #d2a8ff;
      font-family: "JetBrains Mono", "Fira Code", "SF Mono", monospace;
    }}
    strong {{ color: #f0f6fc; }}
    em {{ color: #8b949e; font-style: normal; }}
    hr {{
      border: none;
      border-top: 1px solid #21262d;
      margin: 2.5rem 0;
    }}
  </style>
</head>
<body>
  <div class="container">
    <p class="meta">{meta}</p>
    {content}
  </div>
</body>
</html>"""


def markdown_to_html(
    md_text: str, title: str = "AI 커뮤니티 요약", meta: str = ""
) -> str:
    """Convert markdown summary to a styled HTML document."""
    html_content = _md.markdown(
        md_text,
        extensions=["extra"],
    )
    return _HTML_TEMPLATE.format(title=title, meta=meta, content=html_content)


def _append_original_conversation(html: str, original_text: str) -> str:
    """Append original conversation as a collapsible section before </body>."""
    import html as _html

    escaped = _html.escape(original_text)
    section = (
        '<hr style="border-color:#30363d;margin:3em 0 1em">\n'
        '<details style="margin-bottom:2em">\n'
        '<summary style="cursor:pointer;color:#58a6ff;font-size:1.1em;font-weight:600">'
        "원문 대화 (검색용)</summary>\n"
        '<pre style="white-space:pre-wrap;word-break:break-word;color:#8b949e;'
        'font-size:0.85em;line-height:1.6;margin-top:1em">'
        f"{escaped}</pre>\n"
        "</details>\n"
    )
    return html.replace("</body>", section + "</body>")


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


def _call_ollama(
    system_prompt: str,
    user_prompt: str,
    model: str,
    num_ctx: int,
) -> str:
    import ollama as _ollama

    response = _ollama.chat(
        model=model,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        options={"num_ctx": num_ctx},
    )
    return response.message.content or ""


def _call_deepseek(
    system_prompt: str, user_prompt: str, model: str, api_key: str | None
) -> str:
    """Call DeepSeek API via its OpenAI-compatible endpoint.

    Uses the openai SDK as the HTTP client since DeepSeek serves an
    OpenAI-compatible /v1/chat/completions endpoint. Reads DEEPSEEK_API_KEY
    and defaults base_url to https://api.deepseek.com. Sets max_tokens to
    32768 so deepseek-reasoner has room for full CoT + output; deepseek-chat
    will silently cap at its 8K ceiling.
    """
    import openai

    base_url = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
    key = api_key or os.environ.get("DEEPSEEK_API_KEY")
    if not key:
        raise ValueError(
            "DeepSeek API key required. Set DEEPSEEK_API_KEY or pass --api-key"
        )
    client = openai.OpenAI(api_key=key, base_url=base_url)
    response = client.chat.completions.create(
        model=model,
        max_tokens=32768,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    )
    return response.choices[0].message.content or ""


def _call_anthropic(
    system_prompt: str, user_prompt: str, model: str, api_key: str | None
) -> str:
    import anthropic

    key = api_key or os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise ValueError(
            "Anthropic API key required. Set ANTHROPIC_API_KEY or pass --api-key"
        )
    client = anthropic.Anthropic(api_key=key)
    response = client.messages.create(
        model=model,
        max_tokens=4096,
        system=system_prompt,
        messages=[{"role": "user", "content": user_prompt}],
    )
    block = response.content[0]
    return block.text if hasattr(block, "text") else ""  # type: ignore[union-attr]


_THINK_RE = re.compile(r"<think>.*?</think>\s*", re.DOTALL)


def _strip_think_tags(text: str) -> str:
    """Remove <think>...</think> reasoning blocks leaked by reasoning models."""
    return _THINK_RE.sub("", text).lstrip()


def call_llm(
    system_prompt: str,
    user_prompt: str,
    provider: str = "ollama",
    model: str = "qwen3.5:35b",
    api_key: str | None = None,
    num_ctx: int = 131072,
) -> str:
    """Dispatch to the appropriate LLM provider and return the response text."""
    if provider == "ollama":
        raw = _call_ollama(system_prompt, user_prompt, model=model, num_ctx=num_ctx)
    elif provider == "deepseek":
        raw = _call_deepseek(system_prompt, user_prompt, model=model, api_key=api_key)
    elif provider == "anthropic":
        raw = _call_anthropic(system_prompt, user_prompt, model=model, api_key=api_key)
    else:
        raise ValueError(
            f"Unknown provider: {provider!r}. Choose from: ollama, deepseek, anthropic"
        )
    return _strip_think_tags(raw)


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
    provider: str = "ollama",
    model: str = "qwen3.5:35b",
    api_key: str | None = None,
    num_ctx: int = 131072,
    prompt_template_path: str = "prompt_template.txt",
    verbose: bool = False,
    on_progress: Callable[[dict], None] | None = None,
    should_cancel: Callable[[], bool] | None = None,
    system_prompt: str | None = None,
) -> str:
    """Run summarization: single-pass or chunked fallback."""
    resolved_system_prompt = (
        system_prompt
        if system_prompt is not None
        else Path(prompt_template_path).read_text(encoding="utf-8")
    )
    content_text = format_messages_for_llm(content)
    bot_text = "\n---\n".join(m["message"][:1000] for m in bot_summaries[:3])
    total_tokens = estimate_tokens(content_text) + estimate_tokens(bot_text)

    if verbose:
        print(f"Content messages: {len(content)}")
        print(f"Bot summaries: {len(bot_summaries)}")
        print(f"Estimated tokens: {total_tokens}")

    _llm = lambda sp, up: call_llm(  # noqa: E731
        sp, up, provider=provider, model=model, api_key=api_key, num_ctx=num_ctx
    )

    def emit_progress(**event: str | int) -> None:
        if on_progress is not None:
            on_progress({"stage": "summarizing", **event})

    def check_cancel() -> None:
        if should_cancel is not None and should_cancel():
            raise CancelledError("Run cancelled by caller")

    if total_tokens <= 90_000:
        emit_progress(message="single-pass")
        check_cancel()
        user_prompt = build_user_prompt(content_text, bot_text, date_label)
        try:
            return _llm(resolved_system_prompt, user_prompt)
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
        chunk_prompt += (
            f"\n\n(이것은 전체 {len(chunks)}개 파트 중 {i}번째입니다. "
            "토픽과 핵심 논의만 추출해주세요.)"
        )
        if verbose:
            print(f"Processing chunk {i}/{len(chunks)} ({len(chunk)} messages)...")
        emit_progress(chunk=i, total=len(chunks), message=f"chunk {i}/{len(chunks)}")
        check_cancel()
        partial_summaries.append(_llm(resolved_system_prompt, chunk_prompt))

    merge_prompt = (
        f"다음은 {date_label} 카카오톡 채팅의 파트별 요약입니다.\n\n"
        + "\n\n---\n\n".join(
            f"## 파트 {i + 1}\n{s}" for i, s in enumerate(partial_summaries)
        )
        + "\n\n위 파트별 요약을 하나의 통합 요약으로 합쳐주세요. 토픽을 통합하고, 중복을 제거하고, 최종 출력 형식에 맞춰 작성해주세요."
    )
    if verbose:
        print("Merging partial summaries...")
    check_cancel()
    return _llm(resolved_system_prompt, merge_prompt)


# ---------------------------------------------------------------------------
# Task 9: CLI entry point + output
# ---------------------------------------------------------------------------


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments. Returns Namespace with file=None when no args given (triggers interactive mode)."""
    parser = argparse.ArgumentParser(
        description="Summarize KakaoTalk group chat into structured HTML digest"
    )
    parser.add_argument(
        "--file",
        default=None,
        help="Path to KakaoTalk export (CSV, TXT, or ZIP). Use '-' to read from stdin.",
    )
    parser.add_argument(
        "--paste",
        action="store_true",
        help="Read from clipboard (macOS pbpaste). Overrides --file.",
    )
    date_group = parser.add_mutually_exclusive_group()
    date_group.add_argument("--date", help="Single date (YYYY-MM-DD, default: today)")
    date_group.add_argument("--date-from", help="Range start (YYYY-MM-DD)")
    parser.add_argument(
        "--date-to", help="Range end (YYYY-MM-DD, requires --date-from)"
    )
    parser.add_argument("--output", default="./output/", help="Output directory")
    parser.add_argument(
        "--provider",
        default="ollama",
        choices=["ollama", "deepseek", "anthropic"],
        help="LLM provider (default: ollama)",
    )
    parser.add_argument(
        "--model",
        default=None,
        help="Model name (provider-specific default used if omitted)",
    )
    parser.add_argument(
        "--api-key",
        default=None,
        dest="api_key",
        help="API key for OpenAI or Anthropic",
    )
    parser.add_argument(
        "--num-ctx", type=int, default=131072, help="Ollama context window size"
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


def extract_room_name(file_path: str) -> str:
    """Extract chat room name from input filename.

    Handles three formats:
    - KakaoTalk export: ``KakaoTalk_Chat_바이브랩스.csv``
    - KakaoTalk export with timestamp: ``KakaoTalk_Chat_바이브랩스_2026-04-02-20-43-05.csv``
    - Manual copy: ``바이브랩스 4.4-4.5.md``, ``인공지능연구방_4.3-4.5.md``
    """
    stem = Path(file_path).stem
    m = re.search(r"[Kk]akao[Tt]alk_[Cc]hat_(.+)", stem, re.IGNORECASE)
    if m:
        room = m.group(1)
        # Strip trailing export timestamp (_YYYY-MM-DD-HH-MM-SS)
        room = re.sub(r"_\d{4}-\d{2}-\d{2}-\d{2}-\d{2}-\d{2}$", "", room)
        return room
    # Strip trailing numeric date patterns ("_4.3-4.5", " 2026-04-04~04-05", etc.)
    cleaned = re.sub(r"[\s_]*\d[\d.\-~]*$", "", stem).strip()
    return cleaned or "AI_trend_summary"


def _format_date_range(date_start: str, date_end: str | None) -> str:
    """Format a date range for filenames: 'Apr4', 'Apr4-5', 'Mar31-Apr2'."""
    start = datetime.strptime(date_start, "%Y-%m-%d")
    start_label = f"{start.strftime('%b')}{start.day}"
    if not date_end or date_end == date_start:
        return start_label
    end = datetime.strptime(date_end, "%Y-%m-%d")
    if start.year == end.year and start.month == end.month:
        return f"{start_label}-{end.day}"
    return f"{start_label}-{end.strftime('%b')}{end.day}"


def make_output_filename(
    date_start: str,
    date_end: str | None = None,
    room_name: str = "AI_trend_summary",
) -> str:
    """Generate output filename as '<room>_<date-range>.html' (e.g., '바이브랩스_Apr4-5.html')."""
    date_label = _format_date_range(date_start, date_end)
    return f"{room_name}_{date_label}.html"


def validate_output(text: str) -> bool:
    """Check if LLM output is well-formed."""
    if len(text) < 500:
        return False
    if not re.search(r"##\s+\d+\.", text):
        return False
    return True


_PROVIDER_DEFAULT_MODELS: dict[str, str] = {
    "ollama": "qwen3.5:35b",
    "deepseek": "deepseek-reasoner",
    "anthropic": "claude-haiku-4-5-20251001",
}


def _validate_ollama(model: str) -> None:
    """Check Ollama is running and model is available."""
    import ollama as _ollama

    try:
        models = _ollama.list()
    except Exception as exc:
        raise ValueError(
            f"Ollama model not available: {model}. Start with: ollama serve"
        ) from exc
    available: list[str] = (
        [m.model for m in models.models if m.model] if models.models else []
    )
    if not any(m == model or m.startswith(model + ":") for m in available):
        available_text = ", ".join(available) if available else "none"
        raise ValueError(
            f"Ollama model not available: {model}. "
            f"Run: ollama pull {model}. Available models: {available_text}"
        )


class CancelledError(Exception):
    """Raised when a cooperative cancel is requested mid-run."""


def run(
    args: argparse.Namespace,
    on_progress: Callable[[dict], None] | None = None,
    should_cancel: Callable[[], bool] | None = None,
    system_prompt: str | None = None,
) -> Path:
    """Library-callable entry point. Returns the output HTML Path."""

    def emit(stage: str, **event: str | int) -> None:
        if on_progress is not None:
            on_progress({"stage": stage, **event})

    def check_cancel() -> None:
        if should_cancel is not None and should_cancel():
            raise CancelledError("Run cancelled by caller")

    if not getattr(args, "model", None):
        args.model = _PROVIDER_DEFAULT_MODELS.get(args.provider, "qwen3.5:35b")

    original_stdin = None
    if getattr(args, "paste", False):
        import subprocess

        try:
            clipboard = subprocess.run(
                ["pbpaste"], capture_output=True, text=True, check=True
            ).stdout
        except (FileNotFoundError, subprocess.CalledProcessError) as exc:
            raise ValueError(
                f"clipboard read failed ({exc}). Use --file instead."
            ) from exc
        args.file = "-"
        original_stdin = sys.stdin
        sys.stdin = io.StringIO(clipboard)

    source_label = (
        "clipboard"
        if args.file == "-" and getattr(args, "paste", False)
        else args.file
    )

    check_cancel()
    emit("loading", message=f"{source_label}")
    try:
        all_messages = load_input_file(args.file)
    finally:
        if original_stdin is not None:
            sys.stdin = original_stdin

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
            messages = filter_by_date(
                all_messages, date_from=args.date_from, date_to=args.date_to
            )
            date_label = (
                f"{args.date_from.replace('-', '.')}~{args.date_to.replace('-', '.')}"
            )
            date_start, date_end = args.date_from, args.date_to

    if not messages:
        first, last = get_date_range(all_messages)
        raise ValueError(
            f"No messages found for {date_label}. Available range: {first} to {last}"
        )

    check_cancel()
    emit("preprocessing", message=f"{len(messages)} messages for {date_label}")
    content, bot_summaries = preprocess(messages)

    if args.provider == "ollama":
        _validate_ollama(args.model)

    check_cancel()
    emit("summarizing", message=f"{args.provider}/{args.model}")
    result = summarize(
        content=content,
        bot_summaries=bot_summaries,
        date_label=date_label,
        provider=args.provider,
        model=args.model,
        api_key=getattr(args, "api_key", None),
        num_ctx=args.num_ctx,
        verbose=args.verbose,
        on_progress=on_progress,
        should_cancel=should_cancel,
        system_prompt=system_prompt,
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
        emit(
            "warning",
            message=f"LLM output appears malformed. Raw output saved to {raw_path}",
        )

    title = f"🧠 {room_name} AI 요약 {date_label}"
    meta = f"{room_name} 카카오톡 채팅 분석 | {date_label}"
    html_output = markdown_to_html(result, title=title, meta=meta)
    output_path.write_text(html_output, encoding="utf-8")

    emit("done", message=str(output_path))
    return output_path


def main(argv: list[str] | None = None) -> None:
    """Main entry point. Launches interactive mode when no --file is provided."""
    args = parse_args(argv)

    # Interactive mode: no --file given on the command line
    if args.file is None:
        try:
            from interactive import run_interactive
        except ImportError:
            print(
                "Error: questionary is required for interactive mode. Run: pip install questionary",
                file=sys.stderr,
            )
            sys.exit(1)
        args = run_interactive()

    # Apply provider default model if user didn't specify one
    if not args.model:
        args.model = _PROVIDER_DEFAULT_MODELS.get(args.provider, "qwen3.5:35b")

    from rich.console import Console

    console = Console()

    def on_progress(event: dict) -> None:
        stage = event.get("stage")
        message = event.get("message", "")
        if stage == "loading":
            console.print(f"[dim]Reading[/dim] {message}...")
        elif stage == "preprocessing":
            console.print(f"[green]✓[/green] {message}")
        elif stage == "summarizing":
            if event.get("chunk") and event.get("total"):
                console.print(
                    f"[dim]Summarizing[/dim] chunk {event['chunk']}/{event['total']}..."
                )
            elif message == "single-pass":
                console.print("[dim]Summarizing[/dim] single-pass...")
            else:
                console.print(f"[dim]Summarizing with[/dim] {message}...")
        elif stage == "rendering":
            console.print(f"[dim]Rendering[/dim] {message}...")
        elif stage == "warning":
            console.print(f"[yellow]Warning:[/yellow] {message}")
        elif stage == "done":
            console.print(f"[green]✓[/green] Summary saved to [bold]{message}[/bold]")

    try:
        run(args, on_progress=on_progress)
    except (FileNotFoundError, ValueError) as e:
        console.print(f"[red]Error:[/red] {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
