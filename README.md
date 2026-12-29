# 이 가게 자리, 괜찮을까? (SpotCheck Seoul)

서울에서 음식점·카페 자리를 계약하기 전에, **"내 조건"(업종·면적·층·가맹)으로 연 가게들이 실제로 얼마나 버텼는지**와 **"이 호실"을 거쳐 간 가게·운영자 이력**을 보여 주는 분석 도구입니다.

서울시 상권분석서비스는 동네 평균을 보여 줍니다. 이 도구는 그 평균이 놓치는 "내 가게 조건"과 "이 자리의 과거"를 다룹니다.

> 클로드를 활용한 시스템 개발 미니 프로젝트(개인)입니다. 로컬 시연 전용이며 공개 배포하지 않습니다.
> 아래 화면은 모두 개발용 가짜 결과(`SITE_FAKE_BACKEND=1`)로 찍었습니다. 숫자는 의미가 없습니다.

<p align="center"><img src="docs/img/screens/hero.png" width="720" alt="결과 첫 화면: 같은 조건 가게 10곳 중 몇 곳이 2년 안에 닫았는지"></p>

## 한눈에 보기

| | |
|---|---|
| **문제** | 같은 동네라도 가게 크기·층·가맹 여부에 따라 폐업률이 2.5배 넘게 갈리는데, 기존 서비스에서는 이 조건을 넣을 수 없고 호실의 운영자 교체도 직접 세야 함 |
| **해결** | 인허가 대장으로 같은 조건 가게들의 실제 2년 내 폐업률을 세고, 식약처 변경 이력으로 이 자리의 운영자 교체를 붙여 계약 전 물어볼 질문을 만듦 |
| **데이터** | 서울 음식점·카페 인허가 약 69만 건, 식약처 변경 이력 약 37만 건(서울), 서울시 상권 매출 |
| **모델** | 로지스틱 회귀(업종·자치구·면적·층·가맹), 2021-04~2023 학습 → 2024 시험, AUC 0.656, "높음" 등급 실제 폐업률은 평균의 1.52배 |
| **스택** | Python, pandas, scikit-learn, lifelines, Streamlit, 카카오 로컬 API, Groq |

## 화면

### 1. 입력

주소·층·면적·가맹·업종을 넣습니다. 지도에서 위치를 고르거나, 문장 한 줄("가상로 12 1층 20평 일식집, 개인 가게")로 칸을 채울 수도 있습니다.

<p align="center"><img src="docs/img/screens/input.png" width="520" alt="입력 카드"></p>

### 2. 이 자리의 기록과 계약 전 질문

같은 호실(없으면 같은 층·건물)에서 문 닫은 가게 수, 1년 안에 넘긴 운영자 수를 보여 주고, 그 이력에 맞춰 중개사·임대인에게 물어볼 질문을 템플릿 규칙으로 만듭니다.

<p align="center"><img src="docs/img/screens/facts.png" width="640" alt="이 자리 숫자 타일"></p>
<p align="center"><img src="docs/img/screens/questions.png" width="640" alt="계약 전 질문 카드"></p>
<p align="center"><img src="docs/img/screens/story.png" width="640" alt="이 자리를 거쳐 간 가게 타임라인"></p>

### 3. 더 알아보기

면적이나 업종을 바꾼 같은 조건 가게들의 **과거 기록**입니다. "바꾸면 안전해진다"는 예측이 아니라 실제로 있었던 일입니다.

<p align="center">
  <img src="docs/img/screens/panel_area.png" width="380" alt="면적별 과거 기록">
  <img src="docs/img/screens/panel_industry.png" width="380" alt="업종별 과거 기록">
</p>

이 밖에 상권·업종 평균 매출(보조), 상담용 A4 한 장 내려받기, 회원·비회원 보기, 번지를 숨기는 시연 모드가 있습니다.

## 구조

![전체 구조](docs/img/overview.png)

- **오프라인(`analysis/`)**: 원본 CSV를 정제하고 같은 자리끼리 묶은 뒤, 식약처 변경 이력을 연결하고 모델·생존표·매출표를 서비스용 파일로 만듭니다.
- **온라인(`core/`)**: 입력 검증 → 카카오로 주소 표준화 → 호실 이력·같은 조건 실측치 조회 → 모델 등급 계산 → 템플릿 리포트. 화면의 숫자와 문장은 모두 계산과 정해진 문장 틀에서 나오며 LLM이 쓰지 않습니다.
- **화면(`app/`)**: Streamlit. 127.0.0.1에만 바인딩합니다.

| 폴더 | 내용 |
|---|---|
| `analysis/` | 정제, 같은 자리 매칭, 운영자 교체 연결, 모델, 생존표, 매출·상권 표, 검증 스크립트 |
| `core/` | 입력 검증, 주소, 예측, 호실 이력, 질문, 리포트, `apply_tier`, CLI, Groq 폼 채우기 |
| `app/` | Streamlit 화면 |
| `skills/`, `.claude-plugin/` | Claude Code skill·플러그인 |
| `docs/` | [기획서](docs/기획서.md), [근거와 결정](docs/근거와_결정.md), [인터페이스](docs/interfaces.md), [이슈](docs/issues.md) |
| `tests/` | analysis·core·app 테스트 |

## 실행

Python 3.12 이상(개발 환경 3.14).

```bash
pip install -r requirements.txt

# 키·데이터 없이 화면만 보기
SITE_FAKE_BACKEND=1 streamlit run app/main.py

# 실제 데이터로 실행 (http://127.0.0.1:8501)
streamlit run app/main.py
```

<details>
<summary><b>키 설정</b></summary>

`.env.example`을 복사해 `.env`를 만들고 값을 채웁니다. 앱은 아래 세 키만 읽습니다.

| 키 | 용도 | 없으면 |
|---|---|---|
| `KAKAO_REST_KEY` | 주소 → 좌표·행정동 | 데모 주소 5곳만 캐시로 동작 |
| `KAKAO_JS_KEY` | 지도에서 위치 고르기(localhost만 등록) | 지도 숨김 |
| `GROQ_API_KEY` | 문장으로 폼 채우기 | 문장 입력 칸 숨김 |

`DATA_GO_KR_KEY`는 식약처 변경 이력 오프라인 수집에만 씁니다. Groq 모델은 `GROQ_MODEL`로 바꿀 수 있습니다(기본 `openai/gpt-oss-120b`). 이 앱의 Groq 계정은 Zero Data Retention을 켜 두었고, 다른 키를 쓰면 그 계정 콘솔에서 먼저 켜야 합니다.

```bash
python scripts/check_keys.py                                        # HTTP 상태 코드만 출력
python -m core.freeform --probe "가상로 12 1층 20평 일식집, 개인 가게"
```
</details>

<details>
<summary><b>데이터 빌드</b></summary>

원본은 `data/raw/`(커밋하지 않음)에 둡니다. 목록은 [기획서](docs/기획서.md) 데이터 절에 있습니다.

```bash
python -m analysis.build        # spots·cohort·모델·매출 표
python -m analysis.trdar build  # 상권 매핑·상권 매출 표
python -m analysis.reproduce    # 사전 검증 수치 재현
```

전체 재현 순서와 측정 스크립트는 [analysis/README.md](analysis/README.md)에 있습니다. 원본 없이 개발할 때는 더미 산출물을 씁니다.

```bash
python scripts/make_dummy_artifacts.py
SITE_DATA_DIR=data/processed/dummy streamlit run app/main.py
```
</details>

<details>
<summary><b>CLI, 테스트, 시연 점검</b></summary>

```bash
python -m core.cli report  --input-file query.json [--json] [--demo] [--tier member|guest]
python -m core.cli history --input-file query.json [--json]
```

`query.json` 예: `{"address": "노원구 가상로 12", "floor": 1, "area": 40, "industry": "일식", "franchise": false}`
종료 코드는 0 정상, 2 입력 오류, 3 주소 오류, 4 산출물 오류입니다. Claude Code 플러그인의 `site-report` skill이 이 CLI를 부릅니다.

```bash
pytest tests/              # 키·원본 데이터 없이 동작 (GitHub Actions도 같은 명령)
python -m core.rehearsal   # 키 제거·네트워크 차단 상태로 데모 주소 5건 끝까지 실행
```
</details>

## 검증

| 항목 | 결과 |
|---|---|
| 모델 | AUC 0.656. HGB(+0.008)·신경망(+0.007)·동네 지표·주변 가게·건물·지하철역·공시지가를 더해도 0.01 안 → 공개 데이터의 한계로 보고 설명 가능한 로지스틱 회귀 선택 |
| 운영자 교체 연결 | 영업 중 인허가 51.3% 연결(1:1 98.8%), 직접 대조 11/11 일치(95% 하한 74%) |
| 호실 판정 | 서울시 점포이력과 이벤트 시점 대조 51/72(70.8%), 우연 기준선 59.4%. 면적 기준을 ±5~30%로 바꿔도 69.7~70.8% |
| 기준 바꿔 보기 | 학습 기간·실측 기간·가맹 추정 기준을 바꿔도 조건 간 순서 유지 |
| 테스트 | 449개, 리허설 5/5 |

## 한계

- 위험 등급은 과거 통계에 근거한 신호이며 인과가 아닙니다. 임대료·자본·운영 역량은 공개되지 않아 반영하지 못했습니다.
- 운영자 교체는 영업 중 인허가만 연결됩니다. 법인 대표 변경까지 세어 실제보다 많게 나올 수 있습니다.
- 폐업 신고 지연과 구청 일괄 정리 때문에 폐업률은 실제보다 조금(최대 약 2%p) 낮게 나올 수 있습니다.
- 사용자 테스트는 하지 않았습니다.

## 개인정보

상호와 대표자 이름은 서비스 데이터·화면·리포트 어디에도 넣지 않습니다. 지금 운영자의 영업 기간은 숨기고, 입력한 주소는 저장하지 않습니다. 키는 `.env`에만 두고 코드에 적지 않습니다.

## 데이터 출처

- 인허가: 행정안전부 지방행정인허가(공공데이터포털) 일반음식점·휴게음식점
- 운영자 변경: 식품의약품안전처 음식점 업소 인허가 변경 정보(공공데이터포털 15145167)
- 상권·매출: 서울시 우리마을가게 상권분석서비스(서울 열린데이터광장)
- 행정동 경계: 통계청 SGIS, vuski/admdongkor (CC BY 4.0)
- 지도·주소: 카카오
