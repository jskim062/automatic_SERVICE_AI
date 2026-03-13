# 🤖 Automatic Service AI

화면을 보고 스스로 판단하여 조작하는 AI 자동화 에이전트입니다.  
Google Gemini Vision API를 활용하여 현재 화면을 분석하고, 학습된 명령 패턴을 기반으로 자율적으로 행동합니다.

---

## ✨ 주요 기능

| 기능 | 설명 |
|------|------|
| **🖥️ 화면 인식** | `mss` 스크린 캡처 + Gemini Vision으로 현재 화면 상태를 분석 |
| **🎯 직접 좌표 제어** | 비율 기반 좌표 시스템 (0.0~1.0)으로 정밀한 마우스 제어 |
| **🖱️ 부드러운 마우스 이동** | Cosine Interpolation 가감속 보간으로 자연스러운 마우스 글라이딩 |
| **📚 학습/실행 모드** | 사용자가 명령을 학습시키면, AI가 패턴을 파악하여 자율 실행 |
| **🎮 게임 프로필** | 여러 게임/작업별 프로필을 저장하고 전환 가능 |
| **👁️ 화면 변화 감지** | 행동 후 화면 모니터링 (3초 주기)으로 상황 변화 자동 감지 |

## 🛠️ 지원 액션

| 액션 | 설명 |
|------|------|
| `click` | 지정 좌표 단일 클릭 |
| `double_click` | 지정 좌표 더블클릭 (바탕화면 아이콘 등) |
| `keyboard` | 키보드 입력 (keyDown → 0.1초 → keyUp) |
| `wait` | 로딩 등 일시 대기 (3초 후 재시도, 연속 3회 시 종료) |
| `done` | 목표 달성 완료 |

---

## 📦 설치

### 1. 의존성 설치

```bash
pip install -r requirements.txt
```

### 2. 환경 변수 설정

`.env.example`을 `.env`로 복사하고 Gemini API 키를 입력하세요:

```bash
cp .env.example .env
```

```
GEMINI_API_KEY=your_gemini_api_key_here
```

### 3. 실행

```bash
python main_agent.py
```

---

## 📁 프로젝트 구조

```
game_agent/
├── main_agent.py        # 메인 AI 에이전트 (GUI + 로직)
├── vision_utils.py      # 시각 유틸리티
├── grid_test.py         # 그리드 테스트 (레거시)
├── requirements.txt     # 의존성 목록
├── .env.example         # 환경 변수 템플릿
├── game_profiles.json   # 게임/작업 프로필 저장
└── learned_data/        # 학습 데이터 저장소
    ├── 음악 플레이/      # 프로필별 학습 데이터
    ├── 검색 기능/
    └── ...
```

---

## 🎯 사용법

### 학습 모드
1. 프로필을 선택 (또는 새로 생성)
2. **학습모드**로 전환
3. 명령어 입력 (예: "크롬 클릭, 바탕화면이면 더블클릭")
4. **학습 저장** 버튼 클릭 → 현재 화면 + 명령어가 저장됨

### 실행 모드
1. 학습된 프로필 선택
2. **실행모드**로 전환
3. **자동 실행** 버튼 클릭
4. AI가 학습 데이터를 참고하여 자율적으로 행동 결정 및 실행

---

## ⚙️ 기술 스택

- **AI**: Google Gemini (gemini-3.1-pro-preview / gemini-3.1-flash-image-preview)
- **GUI**: PySide6 (Qt)
- **화면 캡처**: mss
- **입력 제어**: pydirectinput (Windows SendInput API)
- **DPI 보정**: ctypes.windll.shcore.SetProcessDpiAwareness
- **언어**: Python 3.x
- **OS**: Windows 전용

---

## 📝 라이센스

MIT License
