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


# Task 3 tests
def test_remove_system_messages():
    from summarize_kakao import remove_system_messages

    messages = [
        {"date": "2026-03-24 00:01:00", "user": "A", "message": "hello"},
        {"date": "2026-03-24 00:02:00", "user": "B", "message": "사진"},
        {"date": "2026-03-24 00:03:00", "user": "B", "message": "사진 2장"},
        {"date": "2026-03-24 00:04:00", "user": "C", "message": "C님이 나갔습니다."},
        {"date": "2026-03-24 00:05:00", "user": "D", "message": "동영상"},
        {"date": "2026-03-24 00:06:00", "user": "E", "message": "이모티콘"},
        {"date": "2026-03-24 00:07:00", "user": "F", "message": "삭제된 메시지입니다"},
        {"date": "2026-03-24 00:08:00", "user": "G", "message": "음성메시지"},
        {"date": "2026-03-24 00:09:00", "user": "H", "message": "지도"},
        {"date": "2026-03-24 00:10:00", "user": "I", "message": "연락처"},
        {"date": "2026-03-24 00:11:00", "user": "J", "message": "good point"},
    ]
    result = remove_system_messages(messages)
    assert len(result) == 2
    assert result[0]["message"] == "hello"
    assert result[1]["message"] == "good point"


def test_normalize_text():
    from summarize_kakao import normalize_text

    assert normalize_text("ㅋㅋㅋㅋㅋ") == "ㅋㅋ"
    assert normalize_text("ㅎㅎㅎㅎ") == "ㅎㅎ"
    assert normalize_text("ㅠㅠㅠㅠ") == "ㅠㅠ"
    assert normalize_text("hello   world") == "hello world"
    assert normalize_text("ＡＢＣ") == "ABC"
    assert "\n" in normalize_text("line1\nline2")  # preserves newlines
