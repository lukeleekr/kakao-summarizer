"""KakaoTalk group chat summarizer — generates structured markdown digests."""

from __future__ import annotations

import csv
import io
from datetime import datetime
from pathlib import Path
from typing import TextIO


def parse_csv(source: TextIO) -> list[dict]:
    """Parse KakaoTalk CSV export into list of message dicts."""
    reader = csv.reader(source)
    header = next(reader)
    if header != ["Date", "User", "Message"]:
        raise ValueError(f"Unexpected CSV header: {header}. Expected: Date,User,Message")
    messages = []
    for row in reader:
        if len(row) < 3:
            continue
        messages.append({
            "date": row[0].strip(),
            "user": row[1].strip(),
            "message": row[2],
        })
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
