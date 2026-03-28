"""Tests for LLM integration (mocked — no actual Ollama calls)."""

from unittest.mock import patch, MagicMock


def test_build_user_prompt():
    from summarize_kakao import build_user_prompt

    prompt = build_user_prompt(
        "[10:30] 허인범: Claude 출시", "하이라이트 요약", "2026.03.24"
    )
    assert "2026.03.24" in prompt
    assert "Claude 출시" in prompt
    assert "하이라이트 요약" in prompt


def test_build_user_prompt_no_bot_summary():
    from summarize_kakao import build_user_prompt

    prompt = build_user_prompt("chat content", "", "2026.03.24")
    assert "봇 요약" not in prompt
    assert "chat content" in prompt


def test_call_llm_single_pass():
    from summarize_kakao import call_llm

    with patch(
        "summarize_kakao._call_ollama",
        return_value="## 1. Test Topic\n\nSome content here",
    ) as mock:
        result = call_llm(
            "system prompt",
            "user prompt",
            provider="ollama",
            model="test-model",
            num_ctx=4096,
        )
        assert "Test Topic" in result
        mock.assert_called_once()


def test_summarize_single_pass():
    from summarize_kakao import summarize

    llm_output = "## 1. Topic\n\nContent " + "x" * 500
    with (
        patch("summarize_kakao.call_llm", return_value=llm_output) as mock_llm,
        patch("summarize_kakao.Path") as mock_path,
    ):
        mock_path.return_value.read_text.return_value = "system prompt"
        content = [{"date": "2026-03-24 10:00:00", "user": "A", "message": "short msg"}]
        summarize(content, [], "2026.03.24", prompt_template_path="prompt.txt")
        assert mock_llm.call_count == 1


def test_summarize_chunks_on_overflow():
    from summarize_kakao import summarize

    llm_output = "## 1. Topic\n\nContent " + "x" * 500
    with (
        patch("summarize_kakao.call_llm", return_value=llm_output) as mock_llm,
        patch("summarize_kakao.Path") as mock_path,
        patch("summarize_kakao.estimate_tokens", return_value=60000),
    ):
        mock_path.return_value.read_text.return_value = "system prompt"
        content = [
            {"date": "2026-03-24 01:00:00", "user": "A", "message": "m1"},
            {"date": "2026-03-24 12:00:00", "user": "B", "message": "m2"},
            {"date": "2026-03-24 23:00:00", "user": "C", "message": "m3"},
        ]
        summarize(content, [], "2026.03.24", prompt_template_path="prompt.txt")
        assert mock_llm.call_count == 4  # 3 chunks + 1 merge


def test_summarize_retries_on_context_overflow_error():
    from summarize_kakao import summarize

    ok_output = "## 1. Topic\n\nContent " + "x" * 500
    call_count = {"n": 0}

    def side_effect(*args, **kwargs):
        call_count["n"] += 1
        if call_count["n"] == 1:
            raise Exception("context length exceeded")
        return ok_output

    with (
        patch("summarize_kakao.call_llm", side_effect=side_effect),
        patch("summarize_kakao.Path") as mock_path,
    ):
        mock_path.return_value.read_text.return_value = "system prompt"
        content = [
            {"date": "2026-03-24 01:00:00", "user": "A", "message": "m1"},
            {"date": "2026-03-24 12:00:00", "user": "B", "message": "m2"},
            {"date": "2026-03-24 23:00:00", "user": "C", "message": "m3"},
        ]
        summarize(content, [], "2026.03.24", prompt_template_path="prompt.txt")
        assert call_count["n"] >= 4


def test_chunk_messages_by_time():
    from summarize_kakao import chunk_messages_by_time

    messages = [
        {"date": "2026-03-24 01:00:00", "user": "A", "message": "morning"},
        {"date": "2026-03-24 09:00:00", "user": "B", "message": "midday"},
        {"date": "2026-03-24 17:00:00", "user": "C", "message": "evening"},
    ]
    chunks = chunk_messages_by_time(messages, n_chunks=3)
    assert len(chunks) == 3
    assert len(chunks[0]) >= 1
