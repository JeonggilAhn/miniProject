# 이 가게 자리, 괜찮을까? (SpotCheck Seoul)

서울에서 음식점·카페를 창업할 자리를 계약하기 전에 보는 분석 도구입니다. 서울시 상권분석서비스는 동네 평균을 보여 줍니다. 이 도구는 **"이 호실"의 이력과 "내 조건"(업종·면적·층·가맹)**을 봅니다.

클로드를 활용한 시스템 개발 미니 프로젝트(개인)이며, 로컬 시연 전용입니다. 공개 배포는 하지 않습니다.

![전체 구조](docs/img/overview.png)

## 기능

1. **같은 조건 업소의 실제 2년 내 폐업률** (중심)
   - 업종·면적 구간·지상/지하가 같은 서울 업소 중 2년 안에 문 닫은 비율을 인허가 데이터에서 셉니다.
   - 보조로 위험 등급(로지스틱 회귀, AUC 0.66)과 등급에 영향을 준 조건, 같은 조건 생존 곡선을 보여 줍니다.
   - 면적이나 업종만 바꾼 같은 조건 칸의 과거 실측 폐업률도 보여 줍니다. 예측이 아니라 과거 기록입니다.
2. **호실 이력과 계약 전 확인 질문**
   - 같은 호실·층·건물에서 문 닫은 가게, 운영자 교체(식약처 인허가 변경 이력 연결), 지난 운영자별 연도·운영 기간을 보여 줍니다.
   - 같은 층에 영업 중인 가게가 여럿이면 가게별 면적·업종·교체 수 목록을 보여 줍니다.
   - 이력에 맞춰 임대인·중개사에게 물어볼 질문을 템플릿 규칙으로 만듭니다.
3. **매출 참고** (보조)
   - 상권(없으면 행정동)·업종의 점포당 한 달 추정 매출입니다. 서울시 상권분석서비스 공공데이터를 씁니다.
   - 영업 중 점포 기준이며 수익이 아닙니다.

입력은 폼, 지도 클릭, 또는 **문장 한 줄**("가상로 12 1층 20평 일식집, 개인 가게")로 할 수 있습니다. 문장 입력은 Groq가 폼 칸만 채우고, 분석은 사용자가 확인한 뒤에 합니다. 이 앱이 쓰는 Groq 계정은 Zero Data Retention을 켜 두어 문장을 보관하지 않습니다. 다른 키를 쓰면 그 계정 콘솔에서 먼저 켜야 합니다.

상호는 어디에도 표시하지 않습니다. 리포트 문장은 모두 템플릿이며 LLM이 쓰지 않습니다.

## 실행 방법

Python 3.12 이상이 필요합니다(개발 환경 3.14).

```bash
pip install -r requirements.txt
```

### 키

`.env.example`을 복사해 `.env`를 만들고 값을 채웁니다. 앱은 시작할 때 아래 세 키만 읽습니다.

| 키 | 용도 | 없으면 |
|---|---|---|
| `KAKAO_REST_KEY` | 주소 → 좌표·행정동 | 데모 주소 5곳만 캐시로 동작 |
| `KAKAO_JS_KEY` | 지도에서 위치 고르기(브라우저 키, localhost만 등록) | 지도 숨김 |
| `GROQ_API_KEY` | 문장으로 폼 채우기 | 문장 입력 칸 숨김 |

`DATA_GO_KR_KEY`는 식약처 변경 이력 오프라인 수집(`analysis/mfds_changes.py`)에만 씁니다. Groq 모델은 `GROQ_MODEL`로 바꿀 수 있고, 기본값은 `openai/gpt-oss-120b`입니다.

키 점검 명령은 키 값을 출력하지 않습니다.

```bash
python scripts/check_keys.py                                        # 카카오·Groq HTTP 상태 코드만
python -m core.freeform --probe "가상로 12 1층 20평 일식집, 개인 가게"   # Groq 폼 채우기 결과
python -m core.freeform --models                                    # 쓸 수 있는 Groq 모델 id
```

### 데이터 빌드

원본은 `data/raw/`(커밋하지 않음)에 둡니다. 데이터 목록은 [기획서](docs/기획서.md) 데이터 절과 `CLAUDE.md`에 있습니다. 산출물은 `data/processed/`에 생깁니다.

```bash
python -m analysis.build      # spots·cohort·모델·매출 표
python -m analysis.trdar build # 상권 매핑·상권 매출 표
python -m analysis.reproduce  # 사전 검증 수치 재현
```

전체 재현 순서와 3.7 측정 스크립트는 [analysis/README.md](analysis/README.md)에 있습니다.

원본 없이 화면만 개발할 때는 더미 산출물을 씁니다.

```bash
python scripts/make_dummy_artifacts.py
SITE_DATA_DIR=data/processed/dummy streamlit run app/main.py
```

### 앱

```bash
streamlit run app/main.py        # http://127.0.0.1:8501 (.streamlit/config.toml로 로컬에만 바인딩)
SITE_FAKE_BACKEND=1 streamlit run app/main.py   # 카카오·데이터 없이 가짜 결과로 화면 확인
```

### CLI와 Claude Code skill

```bash
python -m core.cli report  --input-file query.json [--json] [--demo] [--tier member|guest]
python -m core.cli history --input-file query.json [--json]
```

`query.json` 예: `{"address": "노원구 가상로 12", "floor": 1, "area": 40, "industry": "일식", "franchise": false}`

종료 코드는 0 정상, 2 입력 오류, 3 주소 오류, 4 산출물 오류입니다. Claude Code 플러그인(`.claude-plugin/`)의 `site-report` skill이 이 CLI를 불러 결과를 전달합니다. MCP 서버는 설계만 했습니다.

### 테스트·시연 점검

```bash
pytest tests/                # 키·원본 데이터 없이 동작 (GitHub Actions도 같은 명령)
python -m core.rehearsal     # 키 제거·네트워크 차단 상태로 데모 주소 5건 끝까지 실행
```

## 폴더

| 폴더 | 내용 |
|---|---|
| `analysis/` | 오프라인 빌드: 정제, 같은 자리 매칭, 운영자 교체 연결, 모델, 생존표, 매출·상권 표, 검증 스크립트 |
| `core/` | 온라인 파이프라인: 입력 검증, 주소, 예측, 호실 이력, 질문, 템플릿 리포트, `apply_tier`, CLI, Groq 폼 채우기 |
| `app/` | Streamlit 화면 |
| `skills/`, `.claude-plugin/` | Claude Code skill·플러그인 |
| `docs/` | [기획서](docs/기획서.md), [근거와 결정](docs/근거와_결정.md), [인터페이스](docs/interfaces.md), [이슈](docs/issues.md) |
| `tests/` | analysis·core·app 테스트 |

## 데이터 출처

- 인허가: 행정안전부 지방행정인허가(공공데이터포털) 일반음식점·휴게음식점
- 운영자 변경: 식품의약품안전처 음식점 업소 인허가 변경 정보(공공데이터포털 15145167)
- 상권·매출: 서울시 우리마을가게 상권분석서비스(서울 열린데이터광장)
- 행정동 경계: 통계청 SGIS, vuski/admdongkor (CC BY 4.0)
- 지도·주소: 카카오

## 한계

- 위험 등급은 과거 통계에 근거한 신호이며 인과가 아닙니다. 임대료·운영 역량은 반영하지 않습니다.
- 운영자 교체는 영업 중 인허가만 연결됩니다(연결률 51.3%). 법인 대표 변경까지 세어 실제보다 많게 나올 수 있습니다.
- 매출은 카드 매출 기반 추정이며, 서울시 화면과는 나누는 가게 수 기준이 달라 값이 다를 수 있습니다.
