# CLAUDE.md

미니 프로젝트(개인): **「이 자리, 괜찮을까?」 서울 음식점·카페 창업 자리 분석**. 동네 평균 리포트(서울시 상권분석서비스)가 놓치는 "이 호실"과 "내 조건"을 다룬다. 인허가 데이터로 같은 호실 이력을 요약하고, 분류 모델로 내 조건의 2년 내 폐업 위험 등급을 낸다. 상세는 `docs/기획서.md`.

- 스택: Python MCP 서버 + Claude Code 플러그인 + Streamlit. 무료만 사용 (공공데이터, 카카오 로컬 무료 쿼터, Groq 무료 티어, 로컬 오픈소스).
- 기능 우선순위: ① 같은 조건 업소의 실제 2년 내 폐업률(중심) + 위험 등급·요인·같은 조건 KM 생존 곡선(보조) → ② 호실 이력 요약("N번 바뀜, 평균 X개월" + 목록, 사실 정보) + 계약 전 확인 질문(템플릿 규칙 6개, 기획서 3.2) → ③ 매출 참고 패널(행정동·업종 점포당 추정 매출, 모델에는 안 씀).
- 방향 재정의(12/21): 서울시 상권분석서비스가 영역 분석·세부 업종·임대시세·건물별 점포이력 목록·템플릿 리포트를 이미 제공함을 확인. 지도·동네 맥락 지표·업종 생존 곡선 비교는 만들지 않고 서울시 서비스로 링크 안내. 근거 실험(강사 재검토 후 공정 비교, `analysis/prototype/spike_fair.py`): 기본(업종·자치구·면적·층·월)에 동네 지표 +0.002, 자리 이력 +0.001(모두 유의하지 않음), 가맹 +0.011. 업종×면적 표만으로 AUC 0.645 vs 서비스 모델 0.661. → 기능 ① 같은 조건 업소 실측 폐업률(중심) + 모델 등급·생존 곡선(보조), ② 호실 이력 요약은 사실 정보(층 기준과 폐업 횟수 44% 다름, 위험 신호는 같음 29.3% vs 30.2%). 반사실 등급("면적이 50㎡였다면")은 쓰지 않고 다른 조건의 과거 실측치만 보여준다. 첫 비교(spike_vs_seoul.py, 0.570 vs 0.661)는 면적 유무가 섞여 불공정해 폐기. 폐업 예측 모델 자체는 선행 연구(2018 서울 치킨집)가 있어 새롭다고 내세우지 않는다.
- 범위 결정(12/21 검토 반영): 로컬 시연 전용(MCP stdio, 공개 배포 없음). 상호는 화면·리포트에 표시하지 않음. 리포트는 템플릿 문장만(LLM 문장 없음), Groq는 자유 입력 → 폼 채우기 보조만. 상가정보 API, 비교 시나리오, LightGBM·SHAP·물가·지하철은 범위 밖.
- 모델 확정(12/21): 라벨 = 개업 후 2년 내 폐업, 시간 분할(학습 2021-04~2023, 테스트 2024). 모델 = 로지스틱 회귀. 특성 = 업종·자치구·면적(로그)·층·가맹 여부 5개 (CTO 재검토 12/21: 폼 입력과 일치, 가맹은 학습 때 상호 5곳↑ 추정·서비스는 사용자 입력). 개업 월·같은 자리 이력·지점 특성은 효과 없고 지점은 학습/서비스 시점 불일치라 뺌. 등급 경계는 학습 구간 예측값 3분위로 고정, 서비스는 학습 구간 모델 그대로(2024 재학습 안 함). 생존 곡선은 Cox 대신 같은 조건 칸(업종×면적 5구간×지상/지하 = 70칸) Kaplan-Meier 표를 오프라인 계산. 사전 검증(축소 모델, `analysis/prototype/spike_service.py`) AUC 0.658 [0.646~0.671], "높음" 등급 실제 폐업률 37.7% (평균의 1.53배). 호실 판정 온라인 규칙·주소 왕복 측정은 기획서 3.2. MCP 도구는 `site_report`, `get_spot_history` 2개. Groq 자유 입력은 12/24 이후 여유 시, 12/28 오전까지 기준 미달이면 제외. 12/25~27은 작업 안 함.
- 면담 반영(12/21): 서울시 대비 차이는 중첩 모델 교차표로 수치화(동네 지표 모델 등급 안에서 면적·층·가맹을 더하면 높음/낮음 2.5~2.7배, 반대로 가게 조건 모델에 동네 지표를 더하면 88.9%가 같은 등급. `spike_seoul_cross.py` → `out/seoul_cross.json`, 기획서 2.2. "서울시 등급"이라 부르지 않음). 매출은 공공데이터만(서울시 추정매출 2025Q3~2026Q2 4분기 평균, 행정동 코드는 카카오 `h_code[:8]` + 개편 코드 매핑.). 산출물은 `sales_dong.parquet`. 공정위 브랜드 매출은 별도 키가 필요한 외부 연계 API라 제외(12/21), 런타임 키는 카카오·Groq 2종(12/22 변경: 공공데이터포털 키 `DATA_GO_KR_KEY`는 식약처 변경 이력 오프라인 수집에서만 사용, 사용자가 `!`로 실행). 흐름은 `SiteResult → apply_tier → render_report`. 보안 검토 반영: 최소 점포 수는 구성 칸마다 분기 최소 3곳. 유료 일괄 리포트 없음. 시연 모드는 주소를 자치구·층까지만. 토글 이름 "보기 전환(시연)". `scripts/check_keys.py`는 카카오·Groq만 점검, HTTP 코드만 출력(12/21). 가게명별 매출(오픈업 등)은 공개 API 없고 동의 논란이라 안 씀. ③ 매출 패널은 보조 기능(문제 정의 밖, "동네·업종 평균, 영업 중 점포 기준, 수익 아님" 표시). 비즈니스 모델은 기획서 7장 설계 가설(tier는 상세도 기준, 중개사는 고객 제외) + `core/`의 `apply_tier(result, tier)`와 사이드바 토글만(계정 저장 없음). 건물주 광고는 넣지 않음. 매출 패널·tier는 12/28에 배치(12/24 마일스톤 밖, 12/28 오전까지 못 끝내면 설계만 발표). 최종 점검(12/21) 반영: 확인 질문 규칙 2는 폐업 업소끼리 평균 비교(`closed_duration.py`), "면적·가맹이 가장 크게 가름"은 특성 하나씩 빼기로 확인(`spike_drop_one.py`), 사용자 테스트는 회원 화면. CTO 최종 점검 반영: 엇갈림은 모델 안에서 비교(칸 평균 예측 vs 사용자 예측, 이유 후보 면적·층·가맹·자치구), 12/28 일은 12/22(interfaces에 SiteResult·apply_tier)·12/23(sales_dong 빌드·매핑 검증·명세 확인)·12/24(apply_tier 항등 연결)로 나눔, Groq는 12/24 종료 시 미착수면 제외.
- 보안 결정(12/21 재검토): Streamlit은 `.streamlit/config.toml`로 127.0.0.1에만 바인딩. 런타임 키는 카카오·Groq 2종(공공데이터 키 제외). 상호는 서비스용 파일·리포트·캐시·MCP 응답 어디에도 넣지 않음(오프라인에서 플래그만). 현재 영업 중 업소는 "있음"만 표시. 입력 검증은 `core/` 경계 함수 하나에서 폼·MCP·Groq 공통. MCP 반환값은 코드값·숫자·템플릿 문장만. 데모 캐시는 데모 주소 5건의 파생 값만, 파일명은 키 해시. 상세는 기획서 5.6.

## 오케스트레이션 (메인 → 서브)

- 메인 세션(Opus)이 오케스트레이터다. 인터페이스를 먼저 `docs/interfaces.md`에 정하고, 기능 단위로 서브에이전트(Sonnet)에 나눠 맡긴다.
- 서브에이전트와 담당 폴더. 각자 자기 폴더만 수정한다.
  | 에이전트 | 폴더 | 담당 |
  |---|---|---|
  | data-analyst | `analysis/`, `tests/analysis/` | CSV 정제, 같은 자리 매칭, 생존분석, 매출 참고 표 |
  | backend | `core/`, `mcp_server/`, `skills/`, `scripts/build_demo_cache.py`, `tests/core/` | 온라인 파이프라인(주소 매칭·예측·템플릿 리포트·`apply_tier`), 카카오·Groq 연동, FastMCP 래퍼, skill, 데모 캐시 |
  | frontend | `app/`, `tests/app/` | Streamlit 화면 |
- `docs/`, `CLAUDE.md`, `.claude/`, `hooks/`, `.claude-plugin/`, `scripts/check_keys.py`, `scripts/make_dummy_artifacts.py`, `requirements.txt`는 메인만 수정한다.
- 서브에이전트는 이 폴더(`miniProject`)에서 Claude Code를 시작해야 로드된다.
- 서브는 커밋·패키지 설치를 하지 않는다. 메인이 보고(바뀐 파일·실행 방법·검증 결과·남은 문제)를 검토한 뒤 커밋하고 `requirements.txt`를 갱신한다.
- 개발 진행 방식(12/21 확정):
  - 브랜치는 마일스톤 단위로 `main`에서 딴다: `feat/setup`(12/22) → `feat/mvp`(12/23~24) → `feat/sales-tier`(12/28). worktree는 쓰지 않는다(서브 담당 폴더가 겹치지 않음).
  - 12/22는 순차(메인이 `interfaces.md`·더미·보안 설정, data-analyst가 이관), 12/23부터 서브 3개를 병렬로 돌린다.
  - 커밋은 서브 보고 1건마다 메인이 검토·테스트 후 그 폴더만 커밋한다(커밋마다 사용자 승인). PR·머지는 마일스톤마다 사용자가 하고, PR 문구는 메인이 준비한다.
  - 서브가 인터페이스 변경을 보고하면 메인이 `interfaces.md`와 더미를 고치고 영향받는 서브에만 알린다.
  - 보안 설정 적용 후 `git push`는 deny라 사용자가 직접 한다(`! git push -u origin feat/...`).
- 기획서·설계서 확정 전 검토 순서: `instructor`(문제 정의·근거) → `cto`(기술) → `security`(보안). 셋 다 전역 에이전트(`~/.claude/agents/`)이며 읽기 전용이다.

## 데이터

- 원본: `data/raw/` (대용량, 커밋 금지). 가공본: `data/processed/` (커밋 금지).
  - 인허가: `data/raw/식품_일반음식점_서울특별시.csv`, `식품_휴게음식점_서울특별시.csv` (cp949). `좌표정보(X/Y)`는 **EPSG:5174** (2097로 변환하면 자치구 일치율 94%로 틀림, 5174는 99.95%)
  - 서울 상권분석(행정동, 2021Q1~2026Q2): `data/raw/seoul/`
    - `점포-행정동`, `추정매출-행정동`: 연도별 파일을 합친 것 (**utf-8-sig**). 점포는 2024년 이전 컬럼을 2025년 체계로 바꿨음 (`점포_수`→`일반_점포_수`, `유사_업종_점포_수`→`전체_점포_수`).
    - `길단위인구`, `상주인구`, `직장인구`, `상권변화지표`: cp949
  - 행정동 경계: `data/raw/geo/HangJeongDong_ver20261001.geojson` (WGS84). `adm_cd2` 앞 8자리 = 상권 `행정동_코드`. 상권 데이터의 상일동(11740520), 일원2동(11680740), 용신동(11230536)은 개편으로 경계에 없음 → 수동 매핑. 출처 표시 필수(통계청 SGIS, vuski/admdongkor, CC BY 4.0).
- API 키 점검: `python scripts/check_keys.py` (키 값은 출력하지 않음).

## 진행 상황 (다음 세션은 여기부터)

- 12/21: 기획서 완성, 검토 3회(instructor·cto·security) 반영, `feat/기획서` push. PR은 사용자가 웹에서 생성.
- 12/21 오후: 12/22 할 일(아래 ①~③)을 당겨 끝냄. `feat/setup` push 완료, PR은 사용자가 올림. 재현 결과 AUC 0.658(행정동 필터 없이도 0.658), 등급 14.8/21.9/37.7%.
- 일정 재배치(12/21 결정, 기획서 1장·5.4는 12/22에 반영): 12/22~23 = 기존 12/23~24 일(서브 3개 병렬, `feat/mvp`, 12/23 종료 시 마일스톤), 12/24 = 매출 패널·tier(`feat/sales-tier`), 12/28 = **검증 고도화**(판정 검수 30건·주소 왕복 200건·서울시 화면 대조 결과를 기획서·발표 수치로 확정) + 성공 기준 측정·데모 캐시·발표. 새 기능 추가 없음(두 매물 비교·Groq 확정은 안 함). 토큰 절약: 서브 병렬은 하루 1~2회, 강사·CTO·보안 검토는 12/28 최종 1회, 자잘한 수정은 메인이 직접.
- (완료) 12/22 할 일: ① `analysis/prototype/`의 사전 검증 코드를 `analysis/` 정식 모듈로 옮겨 기획서 수치(AUC 0.661 등) 재현(축소 모델 0.658, 행정동 필터 없이도 재측정) ② `docs/interfaces.md`(더미 모델·더미 parquet 스키마 포함) 확정 ③ `requirements.txt`(버전 고정: pandas, scikit-learn, pyarrow, requests, lifelines, streamlit, mcp. pyproj·shapely·scipy는 재현용), `.env.example`, `.claude/settings.json`(permissions.deny: 키 파일 Read·Edit·Write, `.claude/settings*.json`·`hooks/**`·`scripts/check_keys.py` Edit·Write, `git add -f`·`git push`. `git commit`은 ask)·보안 hook(감시 `Read|Grep|Glob|Bash|PowerShell|Edit|Write`, `.env.example` 허용)·pre-commit·`.streamlit/config.toml` 생성 후 우회 명령으로 차단 시험. settings·hooks는 잠근 뒤 사용자가 직접 수정. 일정 상세는 기획서 1장·5.4.
- 12/21 저녁: `feat/mvp`에서 analysis 빌드·core·app 1차 완성(커밋 전, 승인 대기 5건: analysis·core·app·docs·issues). 실사용 테스트 발견 사항은 `docs/issues.md`. 핵심 약점(#1): 인허가 원본은 영업자 지위승계를 못 잡아 호실 이력이 운영자 교체를 놓침(서울시 점포이력은 6건, 우리는 1건). LOCALDATA는 2026-04 종료·공공데이터포털 통합, 행안부 이력조회는 2026-01-01부터만.
- 12/21 저녁 식약처 API(data.go.kr 15145167) 시험 결과: 키 발급됨(`.env`의 `DATA_GO_KR_KEY`, Claude는 못 읽으므로 사용자가 `!`로 실행). 오퍼레이션 `https://apis.data.go.kr/1471000/FoodRstrtLcnsChgInfo01/getFoodRstrtLcnsChgInfo01`. 필드 `BSSH_NM, INDUTY_CD_NM, PRMT_NO, BSN_LCTN_ADDR(시군구까지), CHNG_DT, CHNG_BF_CN, CHNG_AF_CN, CHNG_PRVNS`. 전국 3,017,924건, numOfRows 최대 500(약 6,040회 호출). 문제 사례(PRMT_NO 19970025485) 변경 17건의 날짜가 서울시 점포이력 운영자 교체 시점과 일치(1998~2020). 단 `CHNG_PRVNS`는 `변경민원`·`초기자료등록`·`자료변환`뿐이라 무엇이 바뀌었는지는 BF/AF 내용으로만 판별 가능(대표자명 포함 가능 → 출력·저장 금지). 시험 스크립트는 scratchpad `mfds_probe.py`, `mfds_probe2.py`.
- 12/22 오전: probe3 결과 같은 날짜에 대표자(`가**`, API가 가림)·상호 변경이 짝으로 기록 → 대표자 변경일 = 운영자 교체. 휴게음식점 포함. 연결 표본 영업 중 9곳 중 6곳, 폐업 31곳은 0곳(API는 영업 중 인허가만). 범위 반영 결정(영업 중 인허가만). `analysis/mfds_changes.py`로 전국 6,036페이지 수집(6병렬, 약 50분, 재실행 시 이어받기) → `data/raw/mfds_changes/mfds_changes_seoul.parquet`(상호 포함이라 raw). 기획서 3.2 판정 5·3.6·5.6(키 3종)·데이터 출처·히스토리 반영, 서비스 빌드 수치(0.656, 15.0/21.8/37.1) 병기. 커밋 4건(560dd83~4640b33) 완료, push는 사용자.
- 12/22 cto·security 변경분 검토 반영: 교체는 `변경민원` 대표자 변경만·같은 날 1회·확실(상호도 바뀜)/추정, 연결은 양쪽 1:1(정규화 상호+자치구+업종+연도)·30건 대조 정밀도 90% 미만이면 숨김, 화면은 "폐업 a곳 · 교체 b번"·b≥3일 때만 기간 구간(사용자 결정), 평균 개월·질문 2는 폐업 업소만, 수집 후 키 파일에서 공공데이터 키 삭제(사용자), `export` 금지, pre-commit 키 패턴 보강은 사용자가 직접(잠김). interfaces `spots`에 `op_*` 4컬럼·`SpotHistory`에 교체 필드(기본값 있음). 12/23 정오까지 연결 검증 미완이면 12/28로.
- 12/22 화면 결정: 업종·가맹은 아이콘 버튼(`st.pills`)으로 디자인 작업 때 반영. 지도 위치 선택은 **12/24 매출·tier 후 여유 시**(folium+OSM 클릭 → 카카오 좌표→주소, 주소 입력은 유지, 외부 전송 고지·보안 확인 필요, 못 하면 확장 후보로 발표).
- 12/22 issues #2~9 수정: `core/keyfile.py`(두 키만 로드), `GeocodeError` `no_key`·`auth`, altair 차트(순서·y축 0~100%), "등급을 ~ 쪽", 면적 도움말, `jibun_key`에 자치구 추가·재빌드, 화면 테스트는 `SITE_FAKE_BACKEND=1`. 테스트 95개 통과.
- (참고, 완료) 12/22 첫 작업: ① BF/AF 내용을 출력 없이 유형 분류(대표자/상호/면적/기타)해 "대표자 변경일 = 운영자 교체"로 셀 수 있는지 확인 ② 연결 키 시험(PRMT_NO ≠ 관리번호 → 상호+자치구+인허가 연도) ③ 휴게음식점(카페) 포함 여부 ④ 범위 결정(키 3종, 오프라인 수집만, 대표자명 저장 안 함). 카페가 안 나오면 15145168(식품업소) 추가. 그 뒤 issues #2~9 처리.
- 일정과 범위는 `docs/기획서.md` 1절 일정, 5.4절 표를 따른다. 12/23 마일스톤(12/21 재배치): 주소 → 같은 자리 이력 → 위험 등급이 화면에서 끝까지 동작.
- 결정 배경(왜 CV를 뺐는지, 왜 2년 라벨·로지스틱인지)은 기획서 7절 "개발 히스토리"에 있다. 주제는 유지하기로 확정(모델 AUC 0.66 한계는 받아들이고 검증 과정을 강점으로).

## 실행 방법

- Python 3.12 이상(기본 환경 3.14). conda `py311`은 고정 버전 설치가 안 되고 모델 로드가 실패함
- 패키지: `pip install -r requirements.txt` (mcp는 12/24에 추가)
- 앱: `streamlit run app/main.py` (시작 시 `core.load_runtime_keys()`가 키 파일에서 카카오·Groq 키만 읽음. 화면 테스트는 `SITE_FAKE_BACKEND=1`로 가짜 결과 사용)
- 더미 산출물: `python scripts/make_dummy_artifacts.py` → `data/processed/dummy/`. 실제 산출물 전까지 `SITE_DATA_DIR=data/processed/dummy`로 개발 (`docs/interfaces.md` 6절)
- 사전 검증 수치 재현: `python -m analysis.reproduce`
- 테스트: `pytest tests/`
- 보안 설정(12/21 적용): `.claude/settings.json`(deny·commit ask·PreToolUse hook `hooks/guard.py`). pre-commit은 clone 후 한 번 `git config core.hooksPath hooks`로 켠다. settings·`hooks/`·`scripts/check_keys.py`·`.gitattributes`는 잠겨 있어 사용자가 직접 수정한다. 원격 반영(push)은 사용자가 직접 한다. hook은 명령 문자열에 `.env`·`git push` 같은 토큰만 있어도 막는다(오탐 감수).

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
