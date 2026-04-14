"""Tests for the library-callable run() entry point."""

from argparse import Namespace
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest


def _build_args(sample_csv_path, tmp_path) -> Namespace:
    return Namespace(
        file=str(sample_csv_path),
        date='2026-03-24',
        date_from=None,
        date_to=None,
        output=str(tmp_path),
        provider='ollama',
        model='qwen3.5:35b',
        api_key=None,
        num_ctx=131072,
        verbose=False,
        paste=False,
    )


def test_run_returns_output_path(sample_csv_path, tmp_path):
    from summarize_kakao import run

    args = _build_args(sample_csv_path, tmp_path)

    with (
        patch(
            'summarize_kakao.summarize',
            return_value='# title\n\n## 1. topic\nbody.',
        ) as mock_summarize,
        patch('summarize_kakao._validate_ollama', return_value=None),
    ):
        path = run(args, system_prompt='custom system prompt')

    assert isinstance(path, Path)
    assert path.exists()
    assert path.suffix == '.html'
    assert str(tmp_path) in str(path)
    assert mock_summarize.call_args.kwargs['system_prompt'] == 'custom system prompt'


def test_run_invokes_on_progress(sample_csv_path, tmp_path):
    from summarize_kakao import run

    events: list[dict] = []
    args = _build_args(sample_csv_path, tmp_path)

    def fake_summarize(**kwargs):
        kwargs['on_progress'](
            {'stage': 'summarizing', 'chunk': 1, 'total': 3, 'message': 'chunk 1/3'}
        )
        return '# t\n\n## 1. x\ny.'

    with (
        patch('summarize_kakao.summarize', side_effect=fake_summarize),
        patch('summarize_kakao._validate_ollama', return_value=None),
    ):
        run(args, on_progress=lambda ev: events.append(ev))

    stages = [event.get('stage') for event in events]
    assert 'loading' in stages
    assert 'preprocessing' in stages
    assert 'summarizing' in stages
    assert 'rendering' in stages
    assert 'done' in stages


def test_run_respects_cancel(sample_csv_path, tmp_path):
    from summarize_kakao import CancelledError, run

    args = _build_args(sample_csv_path, tmp_path)
    should_cancel_results = iter([False, False, True])

    with (
        patch('summarize_kakao._validate_ollama', return_value=None),
        patch('summarize_kakao.summarize') as mock_summarize,
        pytest.raises(CancelledError),
    ):
        run(args, should_cancel=lambda: next(should_cancel_results))

    mock_summarize.assert_not_called()


def test_run_raises_valueerror_on_bad_ollama(sample_csv_path, tmp_path):
    from summarize_kakao import run

    args = _build_args(sample_csv_path, tmp_path)

    with patch(
        'summarize_kakao._validate_ollama',
        side_effect=ValueError('bad model'),
    ):
        with pytest.raises(ValueError, match='bad model'):
            run(args)


def test_run_reads_clipboard_when_paste_enabled(sample_csv_path, tmp_path):
    from summarize_kakao import run

    args = _build_args(sample_csv_path, tmp_path)
    args.file = '-'
    args.paste = True
    clipboard = '2026년 3월 24일\n오전 12:01 hello world\n'

    with (
        patch(
            'subprocess.run',
            return_value=MagicMock(stdout=clipboard),
        ) as mock_pbpaste,
        patch('summarize_kakao._validate_ollama', return_value=None),
        patch('summarize_kakao.summarize', return_value='# t\n\n## 1. x\ny.'),
    ):
        path = run(args)

    assert path.exists()
    mock_pbpaste.assert_called_once()
