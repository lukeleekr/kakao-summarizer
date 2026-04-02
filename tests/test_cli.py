"""Tests for CLI argument parsing and main flow."""


def test_parse_args_required_file():
    from summarize_kakao import parse_args

    args = parse_args(["--file", "chat.csv"])
    assert args.file == "chat.csv"


def test_parse_args_date():
    from summarize_kakao import parse_args

    args = parse_args(["--file", "chat.csv", "--date", "2026-03-24"])
    assert args.date == "2026-03-24"
    assert args.date_from is None


def test_parse_args_date_range():
    from summarize_kakao import parse_args

    args = parse_args(
        ["--file", "chat.csv", "--date-from", "2026-03-24", "--date-to", "2026-03-25"]
    )
    assert args.date_from == "2026-03-24"
    assert args.date_to == "2026-03-25"


def test_parse_args_mutual_exclusion():
    from summarize_kakao import parse_args
    import pytest

    with pytest.raises(SystemExit):
        parse_args(
            ["--file", "chat.csv", "--date", "2026-03-24", "--date-from", "2026-03-24"]
        )


def test_parse_args_defaults():
    from summarize_kakao import parse_args

    args = parse_args(["--file", "chat.csv"])
    assert args.model is None  # resolved to provider default inside main()
    assert args.num_ctx == 131072
    assert args.output == "./output/"


def test_output_filename_single_date():
    from summarize_kakao import make_output_filename

    assert make_output_filename("2026-03-24") == "AI_trend_summary_2026-03-24.html"


def test_output_filename_date_range():
    from summarize_kakao import make_output_filename

    assert (
        make_output_filename("2026-03-24", "2026-03-25")
        == "AI_trend_summary_2026-03-24~2026-03-25.html"
    )


def test_output_filename_with_room_name():
    from summarize_kakao import make_output_filename

    assert (
        make_output_filename("2026-03-24", None, "바이브랩스")
        == "바이브랩스_2026-03-24.html"
    )
    assert (
        make_output_filename("2026-03-27", "2026-03-28", "바이브랩스")
        == "바이브랩스_2026-03-27~2026-03-28.html"
    )


def test_extract_room_name():
    from summarize_kakao import extract_room_name

    assert extract_room_name("/Downloads/Kakaotalk_Chat_바이브랩스.zip") == "바이브랩스"
    assert extract_room_name("/Downloads/kakaotalk_chat_TeamA.csv") == "TeamA"
    assert extract_room_name("/Downloads/chat.csv") == "AI_trend_summary"


def test_markdown_to_html_structure():
    from summarize_kakao import markdown_to_html

    md = (
        "# 제목\n\n## 1. 토픽\n\n내용입니다.\n\n- 항목 하나 [🔗](https://example.com)\n"
    )
    html = markdown_to_html(md, title="테스트", meta="2026-03-28")
    assert "<!DOCTYPE html>" in html
    assert "<h1>" in html
    assert "<h2>" in html
    assert 'href="https://example.com"' in html
    assert "테스트" in html


def test_validate_output_malformed():
    from summarize_kakao import validate_output

    assert validate_output("short") is False
    assert validate_output("## 1. Topic\n" + "x" * 500) is True
    assert validate_output("no topic header\n" + "x" * 500) is False
