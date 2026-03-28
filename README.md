# 카카오톡 채팅 AI 요약기

카카오톡 그룹 채팅 내보내기 파일을 받아, 로컬 LLM(Ollama)으로 구조화된 HTML 요약 다이제스트를 생성하는 Python 스크립트입니다.

## 주요 기능

- **다양한 입력 형식 지원**: CSV, TXT, ZIP (카카오톡 내보내기 원본 형식)
- **7단계 전처리 파이프라인**
  - 시스템/미디어 플레이스홀더 메시지 제거
  - 전각 문자 정규화 및 반복 자모 압축 (ㅋㅋㅋ→ㅋㅋ)
  - 동일 사용자의 연속 메시지 합치기 (3분 이내)
  - URL + 댓글 쌍 묶기
  - 노이즈/반응 메시지 분류 제거
  - 봇 요약 메시지 분리
  - 중복 메시지 제거
- **로컬 LLM 요약**: Ollama를 통한 단일 패스 또는 청크 폴백 처리
- **스타일링된 HTML 출력**: 다크 테마 GitHub 스타일 다이제스트

## 사전 요구사항

- Python 3.11+
- [Ollama](https://ollama.com/) 설치 및 실행
- 요약에 사용할 모델 (기본값: `qwen3.5:35b`)

```bash
# Ollama 서버 시작
ollama serve

# 모델 다운로드 (최초 1회)
ollama pull qwen3.5:35b
```

## 설치

```bash
git clone https://github.com/lukelee91/kakao-summarizer.git
cd kakao-summarizer
pip install ollama markdown
```

## 사용법

### 카카오톡 채팅 내보내기

카카오톡 앱 → 채팅방 → 우측 상단 메뉴 → **대화 내보내기** → TXT 또는 ZIP으로 저장

### 기본 실행

```bash
# 오늘 날짜 메시지 요약 (기본값)
python summarize_kakao.py --file KakaoTalk_Chat_바이브랩스.txt

# 특정 날짜 요약
python summarize_kakao.py --file KakaoTalk_Chat_바이브랩스.zip --date 2026-03-27

# 날짜 범위 요약
python summarize_kakao.py --file KakaoTalk_Chat_바이브랩스.zip --date-from 2026-03-01 --date-to 2026-03-31

# ZIP 파일에서 CSV 입력
python summarize_kakao.py --file KakaoTalk_Chat_바이브랩스.csv --date 2026-03-27
```

### 옵션

| 옵션 | 기본값 | 설명 |
|------|--------|------|
| `--file` | (필수) | 카카오톡 내보내기 파일 경로 (.csv / .txt / .zip) |
| `--date` | 오늘 날짜 | 요약할 날짜 (YYYY-MM-DD) |
| `--date-from` | - | 날짜 범위 시작 (YYYY-MM-DD) |
| `--date-to` | - | 날짜 범위 끝 (YYYY-MM-DD) |
| `--output` | `./output/` | HTML 결과 저장 디렉토리 |
| `--model` | `qwen3.5:35b` | 사용할 Ollama 모델명 |
| `--num-ctx` | `65536` | Ollama 컨텍스트 윈도우 크기 |
| `--verbose` | false | 전처리 통계 출력 |

### 출력 예시

결과 파일은 `output/` 디렉토리에 HTML로 저장됩니다.

```
output/바이브랩스_2026-03-27.html
output/바이브랩스_2026-03-01~2026-03-31.html
```

HTML 요약의 구성:
1. **토픽별 섹션** (5~7개) — 주요 논의 주제별 정리
2. **주요 소식 불릿** — 원문 URL 링크 포함
3. **오늘의 감정/온도 분석** — 과열·성장·주의·패러다임 신호
4. **바이브 코딩 시사점** — 개발자를 위한 실용적 요약

## 다른 모델 사용

```bash
# 더 가벼운 모델로 빠르게 실행
python summarize_kakao.py --file chat.txt --model qwen2.5:14b --num-ctx 32768

# 고성능 모델 사용 (M3 Ultra 등 고사양 머신 권장)
python summarize_kakao.py --file chat.txt --model qwen3.5:72b --num-ctx 131072
```

## 프롬프트 커스터마이징

`prompt_template.txt`를 편집하여 요약 형식과 분석 기준을 자유롭게 변경할 수 있습니다.
기본 프롬프트는 한국 AI/테크 커뮤니티 분석에 최적화되어 있습니다.

## 테스트

```bash
pytest
pytest --cov=summarize_kakao --cov-report=html
```

## 라이선스

MIT
