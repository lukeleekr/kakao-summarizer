"""KakaoTalk group chat summarizer — generates structured markdown digests."""

from __future__ import annotations

import csv
import io
import re
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path
from typing import TextIO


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
