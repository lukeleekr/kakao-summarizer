"""Shared fixtures for KakaoTalk summarizer tests."""
import pytest

SAMPLE_CSV = """Date,User,Message
2026-03-24 00:01:09,"티비 보는 라이언","안드로이드 환경에서 클로드 코드 사용은 ssh 접속이 가장 편합니다."
2026-03-24 00:01:22,"바이브랩스 랩장","ㅎㅎ"
2026-03-24 00:01:44,"바이브랩스 랩장","보안이 엄격한 곳에서 스마트폰 허락안하는 게 참 희한했습니다 ㅎ"
2026-03-24 00:01:51,"바이브랩스 랩장","허락하는게"
2026-03-24 00:03:57,"바이브랩스 랩장","sp"
2026-03-24 00:03:58,"바이브랩스 랩장","네"
2026-03-24 00:37:51,"꿈과열정","꿈과열정님이 나갔습니다."
2026-03-24 04:43:58,"겟프리","https://www.youtube.com/shorts/LFo-z8zywhU?feature=share"
2026-03-24 04:44:09,"겟프리","이거 AI 로 만든 영상 같은데 꽤 참신하네요"
2026-03-24 06:24:32,"허인범","사진 2장"
2026-03-24 06:46:05,"안나타르","https://youtube.com/shorts/-ELOjrIsxLo?si=xtWTR0AhRa5nLKb_"
2026-03-24 06:46:38,"안나타르","테라팹이 이거 였군요 자체 칩생산"
2026-03-24 06:57:04,"코린이","사진"
2026-03-24 07:09:23,"허인범","ㅋㅋㅋㅋ"
2026-03-24 07:09:30,"허인범","ㄷㄷㄷ"
2026-03-24 07:10:00,"코린이","ㅇㅈ"
2026-03-24 07:10:15,"코린이","👍"
"""

SAMPLE_BOT_SUMMARY = """Date,User,Message
2026-03-24 00:03:56,"바이브랩스 랩장","📋 [AI 코딩 연구소, 바이브랩스] 하이라이트 (2026년 03월 23일)
========================================

오늘 대화는 클로드 컴퓨터 제어 기능 출시가 주요 토픽이었습니다.

========================================
📌 중요 정보
========================================

## 중요 정보

### 링크/URL
- [허인범] Claude macOS 출시: https://x.com/claudeai/status/123
"
"""


@pytest.fixture
def sample_csv_path(tmp_path):
    p = tmp_path / "chat.csv"
    p.write_text(SAMPLE_CSV, encoding="utf-8")
    return p


@pytest.fixture
def sample_bot_csv_path(tmp_path):
    p = tmp_path / "bot_chat.csv"
    p.write_text(SAMPLE_BOT_SUMMARY, encoding="utf-8")
    return p
