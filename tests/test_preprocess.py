"""Tests for preprocessing pipeline."""

import io

from conftest import SAMPLE_CSV, SAMPLE_BOT_SUMMARY

SAMPLE_TXT = """\
Talk_2026.3.24 10:00-1.txt
저장한 날짜 : 2026. 3. 24. 오전 10:00

2026년 3월 24일 월요일
2026. 3. 24. 오전 10:01, 허인범 : Claude macOS 출시됐어요
2026. 3. 24. 오전 10:01: 허인범님이 들어왔습니다.
2026. 3. 24. 오후 1:30, 안나타르 : https://youtube.com/shorts/abc
이건 AI 영상입니다
2026. 3. 24. 오후 12:00, 박기범 : 정오 메시지
"""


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


# Task 4 tests
def test_stitch_same_user_consecutive():
    from summarize_kakao import stitch_messages

    messages = [
        {"date": "2026-03-24 00:01:44", "user": "A", "message": "보안이 엄격한 곳에서"},
        {"date": "2026-03-24 00:01:51", "user": "A", "message": "허락하는게"},
        {"date": "2026-03-24 00:03:57", "user": "A", "message": "sp"},
        {"date": "2026-03-24 00:03:58", "user": "A", "message": "네"},
    ]
    result = stitch_messages(messages)
    assert len(result) == 1
    assert "보안이 엄격한 곳에서" in result[0]["message"]
    assert "허락하는게" in result[0]["message"]


def test_stitch_breaks_on_different_user():
    from summarize_kakao import stitch_messages

    messages = [
        {"date": "2026-03-24 00:01:00", "user": "A", "message": "first"},
        {"date": "2026-03-24 00:01:10", "user": "B", "message": "reply"},
        {"date": "2026-03-24 00:01:20", "user": "A", "message": "second"},
    ]
    result = stitch_messages(messages)
    assert len(result) == 3


def test_stitch_breaks_on_time_gap():
    from summarize_kakao import stitch_messages

    messages = [
        {"date": "2026-03-24 00:01:00", "user": "A", "message": "first"},
        {"date": "2026-03-24 00:05:00", "user": "A", "message": "second"},
    ]
    result = stitch_messages(messages)
    assert len(result) == 2


def test_pair_url_with_commentary():
    from summarize_kakao import pair_url_commentary

    messages = [
        {
            "date": "2026-03-24 04:43:58",
            "user": "겟프리",
            "message": "https://youtube.com/shorts/abc",
        },
        {
            "date": "2026-03-24 04:44:09",
            "user": "겟프리",
            "message": "이거 AI 로 만든 영상입니다",
        },
    ]
    result = pair_url_commentary(messages)
    assert len(result) == 1
    assert "https://youtube.com/shorts/abc" in result[0]["message"]
    assert "AI 로 만든 영상" in result[0]["message"]


def test_pair_url_no_merge_different_user():
    from summarize_kakao import pair_url_commentary

    messages = [
        {"date": "2026-03-24 04:43:58", "user": "A", "message": "https://example.com"},
        {"date": "2026-03-24 04:44:09", "user": "B", "message": "interesting"},
    ]
    result = pair_url_commentary(messages)
    assert len(result) == 2


# Task 5 tests
def test_is_noise_catches_reactions():
    from summarize_kakao import is_noise

    assert is_noise("ㅋㅋ") is True
    assert is_noise("ㅎㅎ") is True
    assert is_noise("ㄷㄷ") is True
    assert is_noise("ㅠㅠ") is True
    assert is_noise("ㄱㄱ") is True
    assert is_noise("ㄹㅇ") is True
    assert is_noise("ㅊㅊ") is True
    assert is_noise("ㅈㅅ") is True
    assert is_noise("ㅅㄱ") is True
    assert is_noise("ㅇㅈ") is True
    assert is_noise("헐") is True
    assert is_noise("헉") is True
    assert is_noise("굿") is True
    assert is_noise("인정") is True
    assert is_noise("👍") is True
    assert is_noise("ㅋㅋㅠㅠ") is True


def test_is_noise_preserves_meaningful():
    from summarize_kakao import is_noise

    assert is_noise("Claude macOS 출시됐대요") is False
    assert is_noise("https://example.com") is False
    assert is_noise("네, 그 방법이 맞아요") is False
    assert is_noise("가능합니다") is False


def test_classify_noise():
    from summarize_kakao import classify_noise

    messages = [
        {"date": "2026-03-24 00:01:00", "user": "A", "message": "AI 뉴스입니다"},
        {"date": "2026-03-24 00:01:10", "user": "B", "message": "ㅋㅋ"},
        {"date": "2026-03-24 00:01:20", "user": "C", "message": "👍"},
        {"date": "2026-03-24 00:01:30", "user": "D", "message": "좋은 정보 감사합니다"},
    ]
    result = classify_noise(messages)
    assert len(result) == 2
    assert result[0]["message"] == "AI 뉴스입니다"
    assert result[1]["message"] == "좋은 정보 감사합니다"


def test_extract_bot_summaries():
    from summarize_kakao import extract_bot_summaries, parse_csv
    import io
    from conftest import SAMPLE_BOT_SUMMARY

    messages = parse_csv(io.StringIO(SAMPLE_BOT_SUMMARY))
    content, bot_summaries = extract_bot_summaries(messages)
    assert len(content) == 0
    assert len(bot_summaries) == 1
    assert "하이라이트" in bot_summaries[0]["message"]


def test_extract_bot_summaries_keeps_short_messages():
    from summarize_kakao import extract_bot_summaries

    messages = [
        {"date": "2026-03-24 00:01:00", "user": "바이브랩스 랩장", "message": "ㅎㅎ"},
        {
            "date": "2026-03-24 00:02:00",
            "user": "바이브랩스 랩장",
            "message": "네 맞습니다",
        },
    ]
    content, bot_summaries = extract_bot_summaries(messages)
    assert len(content) == 2
    assert len(bot_summaries) == 0


def test_deduplicate():
    from summarize_kakao import deduplicate

    messages = [
        {"date": "2026-03-24 00:01:00", "user": "A", "message": "hello"},
        {"date": "2026-03-24 00:02:00", "user": "A", "message": "hello"},
        {"date": "2026-03-24 00:03:00", "user": "A", "message": "hello"},
    ]
    result = deduplicate(messages)
    assert len(result) == 1


def test_deduplicate_keeps_if_intervening_reply():
    from summarize_kakao import deduplicate

    messages = [
        {"date": "2026-03-24 00:01:00", "user": "A", "message": "hello"},
        {"date": "2026-03-24 00:02:00", "user": "B", "message": "hi"},
        {"date": "2026-03-24 00:03:00", "user": "A", "message": "hello"},
    ]
    result = deduplicate(messages)
    assert len(result) == 3


def test_deduplicate_keeps_urls():
    from summarize_kakao import deduplicate

    messages = [
        {"date": "2026-03-24 00:01:00", "user": "A", "message": "https://example.com"},
        {"date": "2026-03-24 00:02:00", "user": "A", "message": "https://example.com"},
    ]
    result = deduplicate(messages)
    assert len(result) == 2


# Task 6 tests
def test_preprocess_full_pipeline():
    from summarize_kakao import parse_csv, preprocess, is_noise
    import io
    from conftest import SAMPLE_CSV

    messages = parse_csv(io.StringIO(SAMPLE_CSV))
    content, bot_summaries = preprocess(messages)
    assert len(content) > 0
    assert all(not is_noise(m["message"]) for m in content)


def test_estimate_tokens():
    from summarize_kakao import estimate_tokens

    assert 10 < estimate_tokens("안녕하세요 테스트입니다") < 30
    assert 2 < estimate_tokens("hello world test") < 10
    assert estimate_tokens("https://example.com/very/long/path?q=test") == 30


def test_format_messages_for_llm():
    from summarize_kakao import format_messages_for_llm

    messages = [
        {
            "date": "2026-03-24 10:30:00",
            "user": "허인범",
            "message": "Claude 출시 https://example.com",
        },
        {"date": "2026-03-24 10:31:00", "user": "코린이", "message": "대박이네요"},
    ]
    text = format_messages_for_llm(messages)
    assert "[10:30] 허인범:" in text
    assert "Claude 출시" in text
    assert "[10:31] 코린이:" in text


# TXT parsing tests
def test_parse_txt_basic():
    from summarize_kakao import parse_txt

    msgs = parse_txt(io.StringIO(SAMPLE_TXT))
    assert len(msgs) >= 2
    assert all("date" in m and "user" in m and "message" in m for m in msgs)
    assert msgs[0]["user"] == "허인범"
    assert msgs[0]["message"] == "Claude macOS 출시됐어요"


def test_parse_txt_pm_time():
    from summarize_kakao import parse_txt

    msgs = parse_txt(io.StringIO(SAMPLE_TXT))
    afternoon = [m for m in msgs if m["user"] == "안나타르"]
    assert len(afternoon) == 1
    assert afternoon[0]["date"].startswith("2026-03-24 13:30")


def test_parse_txt_noon():
    from summarize_kakao import parse_txt

    msgs = parse_txt(io.StringIO(SAMPLE_TXT))
    noon = [m for m in msgs if m["user"] == "박기범"]
    assert len(noon) == 1
    assert noon[0]["date"].startswith("2026-03-24 12:00")


def test_parse_txt_multiline():
    from summarize_kakao import parse_txt

    msgs = parse_txt(io.StringIO(SAMPLE_TXT))
    url_msg = [m for m in msgs if m["user"] == "안나타르"]
    assert len(url_msg) == 1
    assert "AI 영상입니다" in url_msg[0]["message"]


def test_parse_txt_skips_system_lines():
    from summarize_kakao import parse_txt

    msgs = parse_txt(io.StringIO(SAMPLE_TXT))
    users = [m["user"] for m in msgs]
    assert "허인범님이 들어왔습니다." not in users


def test_parse_zip_file(tmp_path):
    from summarize_kakao import parse_zip_file
    import zipfile as zf

    zip_path = tmp_path / "chat.zip"
    # Two TXT files — second starts where first ends (same message = dedup)
    txt1 = "2026. 3. 24. 오전 10:01, A : 첫번째 메시지\n"
    txt2 = "2026. 3. 24. 오전 10:01, A : 첫번째 메시지\n2026. 3. 24. 오전 10:02, B : 두번째 메시지\n"
    with zf.ZipFile(zip_path, "w") as z:
        z.writestr("part1.txt", txt1.encode("utf-8"))
        z.writestr("part2.txt", txt2.encode("utf-8"))

    msgs = parse_zip_file(str(zip_path))
    assert len(msgs) == 2
    assert msgs[0]["user"] == "A"
    assert msgs[1]["user"] == "B"


def test_load_input_file_csv(sample_csv_path):
    from summarize_kakao import load_input_file

    msgs = load_input_file(str(sample_csv_path))
    assert len(msgs) > 0


def test_load_input_file_txt(tmp_path):
    from summarize_kakao import load_input_file

    p = tmp_path / "chat.txt"
    p.write_text("2026. 3. 24. 오전 10:01, 허인범 : 안녕하세요\n", encoding="utf-8")
    msgs = load_input_file(str(p))
    assert len(msgs) == 1


def test_load_input_file_md(tmp_path):
    from summarize_kakao import load_input_file

    p = tmp_path / "chat.md"
    p.write_text(
        "2026년 3월 31일 화요일\n오후 10:08 코딩러 Claude Code 팁 공유\n오후 10:09 키바 감사합니다\n",
        encoding="utf-8",
    )
    msgs = load_input_file(str(p))
    assert len(msgs) == 2
    assert msgs[0]["user"] == ""
    assert "코딩러 Claude Code 팁 공유" in msgs[0]["message"]
    assert msgs[0]["date"].startswith("2026-03-31 22:08")


def test_parse_md_chat_multiline(tmp_path):
    from summarize_kakao import parse_md_file

    p = tmp_path / "chat.md"
    content = (
        "2026년 4월 1일 수요일\n"
        "오전 10:00 허인범 여러 줄 메시지\n"
        "두번째 줄입니다\n"
        "세번째 줄\n"
        "오전 10:01 키바 다음 메시지\n"
    )
    p.write_text(content, encoding="utf-8")
    msgs = parse_md_file(str(p))
    assert len(msgs) == 2
    assert "두번째 줄입니다" in msgs[0]["message"]
    assert "세번째 줄" in msgs[0]["message"]


def test_load_input_file_unsupported(tmp_path):
    import pytest
    from summarize_kakao import load_input_file

    p = tmp_path / "chat.json"
    p.write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="Unsupported file type"):
        load_input_file(str(p))
