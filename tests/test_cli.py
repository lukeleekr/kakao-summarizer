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
    args = parse_args(["--file", "chat.csv", "--date-from", "2026-03-24", "--date-to", "2026-03-25"])
    assert args.date_from == "2026-03-24"
    assert args.date_to == "2026-03-25"


def test_parse_args_mutual_exclusion():
    from summarize_kakao import parse_args
    import pytest
    with pytest.raises(SystemExit):
        parse_args(["--file", "chat.csv", "--date", "2026-03-24", "--date-from", "2026-03-24"])


def test_parse_args_defaults():
    from summarize_kakao import parse_args
    args = parse_args(["--file", "chat.csv"])
    assert args.model == "qwen3.5:35b"
    assert args.num_ctx == 65536
    assert args.output == "./output/"


def test_output_filename_single_date():
    from summarize_kakao import make_output_filename
    assert make_output_filename("2026-03-24") == "AI_trend_summary_2026-03-24.md"


def test_output_filename_date_range():
    from summarize_kakao import make_output_filename
    assert make_output_filename("2026-03-24", "2026-03-25") == "AI_trend_summary_2026-03-24~2026-03-25.md"


def test_validate_output_malformed():
    from summarize_kakao import validate_output
    assert validate_output("short") is False
    assert validate_output("## 1. Topic\n" + "x" * 500) is True
    assert validate_output("no topic header\n" + "x" * 500) is False
