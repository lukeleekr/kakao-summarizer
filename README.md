# 카카오톡 채팅 AI 요약기

카카오톡 그룹 채팅 내보내기 파일을 받아, LLM으로 구조화된 HTML 요약 다이제스트를 생성하는 Python 스크립트입니다.
로컬 모델(Ollama)과 클라우드 모델(DeepSeek, Anthropic) 모두 지원합니다.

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
- **멀티 LLM 제공자**: Ollama (로컬), DeepSeek (deepseek-reasoner 등), Anthropic (Claude)
- **인터랙티브 모드**: `--file` 없이 실행하면 단계별 안내 프롬프트 실행
- **스타일링된 HTML 출력**: 다크 테마 GitHub 스타일 다이제스트

## 사전 요구사항

- Python 3.11+
- 아래 중 하나의 LLM 환경:
  - [Ollama](https://ollama.com/) 설치 및 실행 (로컬, 무료)
  - DeepSeek API 키
  - Anthropic API 키

## 설치

```bash
git clone https://github.com/lukeleekr/kakao-summarizer.git
cd kakao-summarizer
uv pip install -r requirements.txt   # or: pip install -r requirements.txt
```

## 사용법

### 카카오톡 채팅 내보내기

카카오톡 앱 → 채팅방 → 우측 상단 메뉴 → **대화 내보내기** → TXT 또는 ZIP으로 저장

지원 파일 형식:
- `.txt` — 카카오톡 기본 내보내기 형식
- `.csv` — 날짜/사용자/메시지 컬럼 형식
- `.zip` — 위 파일이 담긴 압축 파일

---

### 인터랙티브 모드 (추천)

인수 없이 실행하면 단계별 안내 화면이 나타납니다:

```bash
python summarize_kakao.py
```

```
  카카오톡 채팅 AI 요약기

? 카카오톡 내보내기 파일 경로를 입력하세요 (.csv / .txt / .zip): chat.zip
? 날짜 범위를 선택하세요:
  ❯ 오늘 날짜만
    특정 날짜 하루
    날짜 범위 (from ~ to)
    파일 전체 (날짜 필터 없음)
? LLM 제공자를 선택하세요:
  ❯ 🖥  Ollama  (로컬, 무료 — ollama 설치 필요)
    ☁️  DeepSeek  (deepseek-reasoner 등, API 키 필요)
    ☁️  Anthropic  (Claude, API 키 필요)
```

---

### CLI 모드

```bash
# 오늘 날짜 메시지 요약 (Ollama 기본값)
python summarize_kakao.py --file KakaoTalk_Chat_MyGroup.txt

# 특정 날짜 요약
python summarize_kakao.py --file KakaoTalk_Chat_MyGroup.zip --date 2026-03-27

# 날짜 범위 요약
python summarize_kakao.py --file KakaoTalk_Chat_MyGroup.zip --date-from 2026-03-01 --date-to 2026-03-31

# CSV 파일 사용
python summarize_kakao.py --file KakaoTalk_Chat_MyGroup.csv --date 2026-03-27

# DeepSeek 사용
python summarize_kakao.py --file chat.zip --provider deepseek --model deepseek-reasoner

# Anthropic 사용
python summarize_kakao.py --file chat.zip --provider anthropic --model claude-haiku-4-5-20251001
```

### 옵션

| 옵션 | 기본값 | 설명 |
|------|--------|------|
| `--file` | (없으면 인터랙티브) | 카카오톡 내보내기 파일 경로 |
| `--date` | 오늘 날짜 | 요약할 날짜 (YYYY-MM-DD) |
| `--date-from` | - | 날짜 범위 시작 (YYYY-MM-DD) |
| `--date-to` | - | 날짜 범위 끝 (YYYY-MM-DD) |
| `--output` | `./output/` | HTML 결과 저장 디렉토리 |
| `--provider` | `ollama` | LLM 제공자 (`ollama` / `deepseek` / `anthropic`) |
| `--model` | 제공자별 기본값 | 모델명 |
| `--api-key` | - | DeepSeek/Anthropic API 키 (환경변수 우선) |
| `--num-ctx` | `65536` | Ollama 컨텍스트 윈도우 크기 |
| `--verbose` | false | 전처리 통계 출력 |

### API 키 설정

환경변수로 미리 설정해두면 매번 입력하지 않아도 됩니다:

```bash
# DeepSeek
export DEEPSEEK_API_KEY=sk-...

# Anthropic
export ANTHROPIC_API_KEY=sk-ant-...
```

---

## LLM 제공자별 가이드

### Ollama (로컬, 무료)

```bash
# Ollama 설치: https://ollama.com
ollama serve
ollama pull qwen3.5:35b   # 최초 1회 다운로드

python summarize_kakao.py --file chat.zip --provider ollama --model qwen3.5:35b
```

M3 Ultra 등 고사양 머신에서는 더 큰 모델 사용 가능:

```bash
python summarize_kakao.py --file chat.zip --model qwen3.5:72b --num-ctx 131072
```

### DeepSeek

DeepSeek는 OpenAI 호환 엔드포인트를 사용하므로 `openai` SDK가 필요합니다.

```bash
pip install openai
export DEEPSEEK_API_KEY=sk-...
python summarize_kakao.py --file chat.zip --provider deepseek --model deepseek-reasoner
```

`DEEPSEEK_BASE_URL` 환경변수로 엔드포인트 오버라이드 가능 (기본값: `https://api.deepseek.com`).

### Anthropic (Claude)

```bash
pip install anthropic
export ANTHROPIC_API_KEY=sk-ant-...
python summarize_kakao.py --file chat.zip --provider anthropic --model claude-haiku-4-5-20251001
```

---

## 출력 예시

결과 파일은 `output/` 디렉토리에 HTML로 저장됩니다:

```
output/MyGroup_2026-03-27.html
output/MyGroup_2026-03-01~2026-03-31.html
```

HTML 요약의 구성:
1. **토픽별 섹션** (5~7개) — 주요 논의 주제별 정리
2. **주요 소식 불릿** — 원문 URL 링크 포함
3. **오늘의 감정/온도 분석** — 과열·성장·주의·패러다임 신호
4. **바이브 코딩 시사점** — 개발자를 위한 실용적 요약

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

## Desktop app (macOS)

A yellow, KakaoTalk-themed GUI for the same summarization pipeline — single-form scroll, live progress, DeepSeek default.

### Launch from source (fastest path)

```bash
uv run python app.py
```

This picks up `DEEPSEEK_API_KEY` from your shell env (e.g. `~/.zshenv`). Pick a chat file, date range, click Summarize.

### Where API keys come from

The app looks for `DEEPSEEK_API_KEY` / `ANTHROPIC_API_KEY` in this order, first match wins:

1. `os.environ` (shell env when launched from Terminal)
2. `./.env` next to `app.py`
3. `~/.kakaosummary.env`
4. `~/.env`

No manual override field in the UI — if none of the above has a key, you'll see a "DeepSeek API key required" toast and need to add one.

### Build a double-clickable `.app`

macOS GUI-launched apps don't inherit shell env, so create one of the `.env` files above before double-clicking:

```bash
echo "DEEPSEEK_API_KEY=$DEEPSEEK_API_KEY" > ~/.kakaosummary.env
chmod 600 ~/.kakaosummary.env
```

Then build:

```bash
# Supply your own 1024×1024 PNG at assets/icon.png, or generate a placeholder (requires Pillow):
uv pip install pillow
uv run python -c "from PIL import Image; Image.new('RGB',(1024,1024),(254,229,0)).save('assets/icon.png')"
./build.sh
```

Produces `dist/kakaosummary.app` (~30–40 MB). Settings persist to `~/Library/Application Support/kakaosummary/settings.json`.
