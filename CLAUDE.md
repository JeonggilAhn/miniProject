# CLAUDE.md

미니 프로젝트(개인): **서울 음식점·카페 창업 입지 분석**. 인허가 데이터로 같은 자리 폐업 이력과 업종별 생존 기간을 보여준다.

- 스택: Python MCP 서버 + Claude Code 플러그인 + Streamlit. 무료만 사용 (공공데이터, 카카오 로컬 무료 쿼터, Groq 무료 티어, 로컬 오픈소스).
- 기능 우선순위: ① 같은 자리 폐업 이력 → ② 업종별 생존 기간 → ④ 지도 시각화.

## 오케스트레이션 (메인 → 서브)

- 메인 세션(Opus)이 오케스트레이터다. 인터페이스를 먼저 `docs/interfaces.md`에 정하고, 기능 단위로 서브에이전트(Sonnet)에 나눠 맡긴다.
- 서브에이전트와 담당 폴더. 각자 자기 폴더만 수정한다.
  | 에이전트 | 폴더 | 담당 |
  |---|---|---|
  | data-analyst | `analysis/` | CSV 정제, 같은 자리 매칭, 생존분석 |
  | backend | `mcp_server/` | MCP 도구, 공공 API·카카오·Groq 연동 |
  | frontend | `app/` | Streamlit 화면, Folium 지도 |
- `docs/`, `CLAUDE.md`, `.claude/`는 메인만 수정한다.
- 서브에이전트는 이 폴더(`miniProject`)에서 Claude Code를 시작해야 로드된다.
- 서브는 커밋·패키지 설치를 하지 않는다. 메인이 보고(바뀐 파일·실행 방법·검증 결과·남은 문제)를 검토한 뒤 커밋하고 `requirements.txt`를 갱신한다.
- 기획서·설계서 확정 전 검토 순서: `instructor`(문제 정의·근거) → `cto`(기술) → `security`(보안). 셋 다 전역 에이전트(`~/.claude/agents/`)이며 읽기 전용이다.

## 데이터

- 원본: `data/raw/` (대용량, 커밋 금지). 가공본: `data/processed/` (커밋 금지).
  - 인허가: `data/raw/식품_일반음식점_서울특별시.csv`, `식품_휴게음식점_서울특별시.csv` (cp949)
  - 서울 상권분석(행정동, 2021Q1~2026Q2): `data/raw/seoul/`
    - `점포-행정동`, `추정매출-행정동`: 연도별 파일을 합친 것 (**utf-8-sig**). 점포는 2024년 이전 컬럼을 2025년 체계로 바꿨음 (`점포_수`→`일반_점포_수`, `유사_업종_점포_수`→`전체_점포_수`).
    - `길단위인구`, `상주인구`, `직장인구`, `상권변화지표`: cp949
  - 행정동 경계: `data/raw/geo/HangJeongDong_ver20261001.geojson` (WGS84). `adm_cd2` 앞 8자리 = 상권 `행정동_코드`. 상권 데이터의 상일동(11740520), 일원2동(11680740), 용신동(11230536)은 개편으로 경계에 없음 → 수동 매핑. 출처 표시 필수(통계청 SGIS, vuski/admdongkor, CC BY 4.0).
- API 키 점검: `python scripts/check_keys.py` (키 값은 출력하지 않음).

## 실행 방법

- TBD (스택 확정 후 작성)

## 브랜치 규칙

- `main`: 항상 돌아가는 상태만 둔다. 직접 push 금지 (초기 세팅 커밋 제외).
- `feat/<기능명>`: 기능 개발
- `fix/<버그명>`: 버그 수정
- 작업 흐름: `git switch main` → `git pull` → `git switch -c feat/...` → 작업·커밋 → `git push -u origin feat/...`
- PR은 사용자가 GitHub 웹의 "Compare & pull request" 버튼으로 직접 올리고 머지한다. Claude는 PR을 만들거나 머지하지 않는다.
- 이 PC에는 `gh` CLI가 없다.

## 커밋 메시지

- `feat:` 기능 추가 / `fix:` 버그 수정 / `docs:` 문서 / `style:` 서식 / `refactor:` 구조 정리
- 한 줄로, 무엇을 왜 바꿨는지 알 수 있게.

## 비밀 키

- API 키·토큰은 `.env`에만 두고 코드에서는 환경 변수로 읽는다. 하드코딩 금지.
- 필요한 키 목록은 `.env.example`에 값 없이 적는다.

## 문서

- 기획서: `docs/기획서.md`
