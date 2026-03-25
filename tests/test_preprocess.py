"""Tests for preprocessing pipeline."""
from conftest import SAMPLE_CSV, SAMPLE_BOT_SUMMARY
import io


def test_parse_csv_returns_list_of_dicts():
    from summarize_kakao import parse_csv
    messages = parse_csv(io.StringIO(SAMPLE_CSV))
    assert len(messages) > 0
    assert all("date" in m and "user" in m and "message" in m for m in messages)


def test_parse_csv_handles_multiline_message():
    from summarize_kakao import parse_csv
    messages = parse_csv(io.StringIO(SAMPLE_BOT_SUMMARY))
    assert len(messages) == 1
    assert "하이라이트" in messages[0]["message"]
    assert "\n" in messages[0]["message"]


def test_filter_by_date_single():
    from summarize_kakao import parse_csv, filter_by_date
    messages = parse_csv(io.StringIO(SAMPLE_CSV))
    filtered = filter_by_date(messages, date_str="2026-03-24")
    assert len(filtered) == len(messages)


def test_filter_by_date_range():
    from summarize_kakao import parse_csv, filter_by_date
    messages = parse_csv(io.StringIO(SAMPLE_CSV))
    filtered = filter_by_date(messages, date_from="2026-03-24", date_to="2026-03-24")
    assert len(filtered) == len(messages)


def test_filter_by_date_no_match():
    from summarize_kakao import parse_csv, filter_by_date
    messages = parse_csv(io.StringIO(SAMPLE_CSV))
    filtered = filter_by_date(messages, date_str="2025-01-01")
    assert len(filtered) == 0


def test_parse_csv_file_path(sample_csv_path):
    from summarize_kakao import parse_csv_file
    messages = parse_csv_file(str(sample_csv_path))
    assert len(messages) > 0


def test_get_date_range():
    from summarize_kakao import parse_csv, get_date_range
    messages = parse_csv(io.StringIO(SAMPLE_CSV))
    first, last = get_date_range(messages)
    assert first == "2026-03-24"
    assert last == "2026-03-24"
