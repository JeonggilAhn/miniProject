# interfaces.md

서브에이전트(data-analyst, backend, frontend)가 서로 기다리지 않고 병렬로 개발하기 위한 계약입니다. 이 문서는 메인만 수정합니다. 바꿔야 하면 서브는 직접 고치지 말고 보고합니다(메인이 고치고 영향받는 서브에 알림).

근거와 이유는 `docs/기획서.md`(괄호 안 절 번호)에 있습니다. 이 문서는 "무엇을 주고받는가"만 정합니다.

---

## 0. 의존 방향

```
analysis/  ──(파일만)──▶  data/processed/*  ◀──(읽기만)──  core/  ◀── app/
                                                          ▲
                                                          └── core/cli.py (skill, MCP는 설계만)
```

- `core/`는 `analysis/`를 import하지 않습니다. 오프라인 산출물 파일만 읽습니다.
- `app/`과 `core/cli.py`(skill이 부름)는 `core/`의 공개 함수(이 문서 3절)만 부릅니다.
- 상호(업소명)는 `data/processed/`의 어떤 파일에도 넣지 않습니다(5.6).

---

## 1. 공통 값

| 이름 | 값 |
|---|---|
| `Industry` | `"한식"`, `"분식"`, `"경양식"`, `"일식"`, `"중국식"`, `"호프·치킨"`, `"카페"` (7개) |
| `AreaBin` | `"<20"`, `"20~33"`, `"33~50"`, `"50~100"`, `"100+"`. 아래 경계 포함(33.0㎡ → `"33~50"`) |
| `Grade` | `"low"`, `"mid"`, `"high"` (화면 표기: 낮음·보통·높음) |
| `Tier` | `"guest"`, `"member"` (화면 표기: 비회원·회원, 토글 이름 "보기 전환(시연)") |
| 층 | 정수. 지하 1층 = -1. 0은 쓰지 않음 |
| 월 환산 | 1개월 = 30.44일 |
| 기준일 `CUT` | 2026-12-16 (인허가 파일 기준) |

인허가 업태구분명 → `Industry` 매핑: 한식→한식, 분식→분식, 경양식→경양식, 일식→일식, 중국식→중국식, 호프/통닭·통닭(치킨)→호프·치킨, 커피숍·까페→카페.

---

## 2. 오프라인 산출물 (`analysis/` → `data/processed/`)

`python -m analysis.build`가 아래 파일을 모두 만듭니다. 모든 파일의 SHA-256·행 수·스키마 버전은 `manifest.json`에 기록하고, `core/`는 시작 시 대조합니다(4.4).

### 2.1 `spots.parquet` — 호실 후보 표 (3.2)
정제를 마친 2015년 이후 개업 업소 1행 = 1업소. 과거 이력 표시용이라 2015년 이전 개업 업소도 포함(근거 산출 방법).

| 컬럼 | 타입 | 설명 |
|---|---|---|
| `road_key` | str \| null | `"{시군구}|{도로명}|{본번}-{부번}"` (부번 없으면 0). 예: `"노원구|상계로|12-0"` |
| `jibun_key` | str \| null | `"{자치구}|{법정동}|{본번}-{부번}"` (대체 경로, 12/22 자치구 추가: 다른 구의 같은 동명 섞임 방지) |
| `floors` | list[int] | 표기된 층 목록(다층이면 여러 개). 층 정보 없으면 빈 목록 |
| `area` | float \| null | 소재지면적(㎡) |
| `industry` | Industry | |
| `open_date` | date | 인허가일자 |
| `close_date` | date \| null | 폐업일자. 영업 중이면 null |
| `is_open` | bool | 현재 영업 중 |
| `op_info` | str | 12/22 추가. `"matched"` \| `"none"` \| `"ambiguous"`. 폐업 업소와 연결 안 된 영업 중 업소는 `"none"` |
| `op_changes` | int \| null | 영업 중 인허가 안의 운영자 교체 수 (기획서 3.2 판정 5) |
| `op_changes_sure` | int \| null | 그중 같은 날 상호도 바뀐 "확실" 교체 수 |
| `op_tenure_bin` | str \| null | `op_changes >= 3`일 때만 `"lt1y"` \| `"1to3y"` \| `"ge3y"` |
| `op_tenures` | str \| null | 12/22: 지난 운영자별 운영 기간 구간을 순서대로 쉼표로 이음(예 `"ge3y,lt1y,1to3y"`). 개수 = `op_changes`. 1번째는 인허가일→1번째 교체. 날짜·지금 운영자 기간은 넣지 않음 |
| `op_years` | str \| null | 12/22: 인허가 연도 + 교체 연도를 순서대로 쉼표로(연도만). 개수 = `op_changes` + 1 |
| `op_sure_seq` | str \| null | 12/22: 교체마다 확실 `1` / 추정 `0`, 순서대로 |

상호·원주소 문자열 컬럼은 없습니다. 식약처 인허가번호·변경일·상호는 `data/raw/mfds_changes/`에만 두고 이 파일에 넣지 않습니다. `op_*` 컬럼이 없는 구버전 파일이면 core는 `op_info="none"`으로 읽습니다.

### 2.2 `cohort_table.parquet` — 같은 조건 70칸 (3.3, 3.5)
1행 = 업종 × 면적 구간 × 지상/지하 한 칸(2015-01-01~2024-12-16 개업).

| 컬럼 | 타입 | 설명 |
|---|---|---|
| `industry` | Industry | |
| `area_bin` | AreaBin | |
| `underground` | bool | |
| `n` | int | 칸 업소 수 |
| `rate_2y` | float | 2년 내 폐업률(0~1). 2년 추적 가능한 개업분 기준 |
| `km_12`, `km_24`, `km_36` | float | KM 생존 확률(0~1) |
| `timing` | list[float] | 6개월 구간별 KM 폐업 확률(0~1), 구간 `[1,6)`, `[6,12)`, … `[30,36)` 6개 |
| `at_risk_36` | int | 36개월 시점 추적 중 업소 수. 100 미만이면 `timing`을 화면에 숨김 |
| `xbar_z` | list[float] | 칸 업소들의 모델 입력을 변환한 뒤의 평균 벡터. 순서는 `model_meta.json`의 `feature_names_out` |
| `cell_grade` | Grade \| null | `xbar_z`로 낸 예측 등급. `n < 30`이면 null(엇갈림 판정 안 함) |

### 2.3 `closure_model.joblib`, `model_meta.json`, `grade_cuts.json` (3.3)
- `closure_model.joblib`: scikit-learn `Pipeline(ColumnTransformer → LogisticRegression)`. 입력 DataFrame 컬럼은 `industry, gu, log_area, floor, franchise`.
  - `log_area = log1p(area)`
  - `floor`: 다층이면 가장 낮은 층
  - `franchise`: 0/1
- `model_meta.json`:
  ```json
  {"sha256": "...", "sklearn_version": "1.9.0", "train_period": ["2021-04-01", "2023-12-31"],
   "feature_names_out": ["c__industry_한식", "...", "n__log_area", "n__floor", "n__franchise"],
   "feature_groups": {"industry": [0, 1, 2, 3, 4, 5, 6], "gu": [7, 8, "...", 31], "area": [32], "floor": [33], "franchise": [34]},
   "coef": [...], "intercept": -1.07, "train_mean_z": [...]}
  ```
  - `feature_groups`: 원래 특성마다 변환 후 열 인덱스를 **하나씩 모두 나열한 목록**(범위 표기 아님). 위 값은 예시입니다.
  - `train_mean_z`: 학습 구간의 변환 후 평균 벡터(요인 기여의 기준점).
- `grade_cuts.json`: `{"low_max": 0.21, "mid_max": 0.29}`. 학습 구간 예측값의 33·67 분위. `p < low_max` → low, `p < mid_max` → mid, 나머지 high.

### 2.4 `baseline.json`
- 12/22 추가: `op_short_share`: `{업종: {share, n}}` (서울 같은 업종 지난 운영자 중 1년 안에 넘긴 비율). 12/23: 매출 표는 매핑 실패 동을 저장하지 않으므로 표에 없는 `dong_code`는 `no_sales`.
```json
{"overall_rate_2y": 0.235,
 "closed_mean_months": {"한식": 35.9, "분식": 35.7, "경양식": 38.0, "일식": 38.7, "중국식": 36.2, "호프·치킨": 40.0, "카페": 37.7}}
```
- `overall_rate_2y`: 대상 업종 전체 2년 내 폐업률
- `closed_mean_months`: 확인 질문 규칙 2의 기준값(2015~2024 개업 후 폐업 업소 평균)

### 2.5 `sales_dong.parquet` (3.2 매출 참고 패널)
1행 = 현행 행정동 × 업종. 매핑은 빌드 때 이미 적용됨.

| 컬럼 | 타입 | 설명 |
|---|---|---|
| `dong_code` | str | 현행 행정동 코드 8자리(카카오 `h_code[:8]`) |
| `dong_name` | str | 행정동명 |
| `industry` | Industry | |
| `monthly_sales_per_store` | float \| null | 점포당 월평균 추정 매출(원). null이면 "추정 매출 없음" |
| `min_stores` | int | 4분기 중 가장 적은 분기의 점포 수(합산 업종은 구성 칸 중 최소) |
| `period` | str | `"2025Q3~2026Q2"` |
| `built_at` | str | ISO 시각 |

`min_stores < 3`인 행은 `monthly_sales_per_store`를 null로 저장합니다.
점포당 월평균 추정 매출이 100만 원 미만(`MIN_MONTHLY_SALES = 1_000_000`)인 행도 null로 저장합니다(12/23 결정: 카드 결제 표본이 점포 수에 비해 적은 칸으로 보고 "추정 매출 없음" 처리, 77칸 내외).

### 2.5.1 `trdar_map.parquet`, `sales_trdar.parquet` (12/23 상권 단위 매출, 선택)
`analysis/trdar.py build`가 만듭니다(원본: 서울시 상권분석서비스 영역-상권 SHP·추정매출-상권·점포-상권). 두 파일이 없거나 읽기에 실패하면 core는 행정동 값만 씁니다. 12/23 검토: 이때 조용히 넘어가지 않게 `Artifacts.errors`에 `trdar_unavailable`을 넣고(분석은 계속), `analysis/build.py`는 manifest를 다시 쓸 때 기존 trdar 항목을 보존·재해시한다.

- `trdar_map`: `road_key`(spots와 같은 키), `trdar_cd`(str), `trdar_name`, `trdar_type`(골목상권·발달상권·전통시장·관광특구). 건물 대표 좌표(EPSG:5174→5181)가 든 상권 다각형, 겹치면 면적 작은 쪽. 음식점 건물의 81.8%가 상권 안.
- `sales_trdar`: `trdar_cd`, `trdar_name`, `industry`, `monthly_sales_per_store`, `min_stores`, `period`, `built_at`. 규칙은 `sales_dong`과 같음(÷3, 100만 원 하한, 4분기 모두 3곳 이상, 아니면 null). 값 있는 칸 38.1%.
- 조회(`core/sales.lookup_area`): road_key → 상권 → (상권, 업종) 값이 있고 **`min_stores >= 5`**(12/23 보안 검토, 상권은 `FEW_STORES`=5 이상만)이면 상권 값(`unit="trdar"`), 아니면 동 값(동은 지금처럼 3곳 이상). 상권 값일 때 같은 동 값은 `dong_monthly`로 비교 한 줄. 서울 중간값·순위는 같은 단위끼리(상권은 상권끼리).

### 2.6 `manifest.json`
```json
{"schema_version": 1, "built_at": "...",
 "files": {"spots.parquet": {"sha256": "...", "rows": 125021}, "...": {}}}
```

---

## 3. `core/` 공개 함수

모든 데이터 구조는 `core/types.py`의 `@dataclass(frozen=True)`입니다. 공개 함수 5개(`validate_input`, `geocode`, `run`, `apply_tier`, `render_report`)와 예외 3개(`InputError`, `GeocodeError`, `ArtifactError`)는 `core/__init__.py`에서 re-export하며, `app/`은 `from core import ...`로만 씁니다. 아래는 계약이며 내부 구현은 backend가 정합니다.

### 3.1 입력 검증 (5.6) — 폼·MCP·Groq 공통 경계 함수 하나
```python
def validate_input(raw: dict) -> SiteQuery: ...   # 실패 시 InputError(code, field)

@dataclass(frozen=True)
class SiteQuery:
    address: str        # 100자 이하, 제어문자 제거
    floor: int          # -3 ~ 20, 0 제외 (12/24: 화면은 버튼 '지하 2층 이하·지하 1층·1층·2층·3층·4층 이상'. '4층 이상'을 고르면 4~20, '지하 2층 이하'를 고르면 지하 2~3 숫자 칸이 나타남). 모델 입력은 학습 범위 -2~5로 자름(core/risk.py FLOOR_CLIP, spike_floor.py: AUC 변화 없음), 호실 판정은 실제 층
    area: float         # 5 ~ 1000
    industry: Industry
    franchise: bool
    tier: Tier = "guest"
```
`InputError.code`: `"bad_input"`(dict가 아님), `"address_empty"`, `"address_too_long"`, `"floor_out_of_range"`, `"area_out_of_range"`, `"unknown_industry"`, `"bad_franchise"`, `"bad_tier"`, `"missing"`(CLI 필수 값 없음), `"bad_input_file"`(CLI 입력 파일이 객체가 아님).

### 3.2 주소 (5.2 A-1)
```python
def geocode(address: str) -> Location: ...        # 실패 시 GeocodeError(code)

@dataclass(frozen=True)
class Location:
    road_key: str        # 2.1과 같은 형식
    jibun_key: str
    gu: str              # 자치구명, 예: "노원구"
    dong_code: str | None   # 현행 행정동 코드 8자리
    dong_name: str | None
    lat: float | None = None   # 12/22 추가: 지도 표시용 WGS84 좌표(카카오 응답 y). 화면 표시에만 쓰고 저장·로그·MCP 응답에 넣지 않음
    lng: float | None = None   # 카카오 응답 x
```
```python
def map_js_key() -> str | None: ...   # 12/22 추가. 카카오맵 JavaScript 키(KAKAO_JS_KEY). 브라우저에 노출되는 공개 키이며 카카오 콘솔 Web 플랫폼에 등록한 도메인(localhost:8501, 127.0.0.1:8501)에서만 동작
```
- 지도는 카카오맵 JS SDK(12/22 결정, OSM·folium 대체). `app/kakao_map/index.html` 정적 커스텀 컴포넌트(빌드 없음, `components.declare_component(path=...)`)로 그리고, 클릭 좌표를 Python으로 돌려준다. 서울 범위 밖으로 이동·축소 제한. 검색한 주소는 `Location.lat/lng`로 지도 중심·마커를 옮긴다. `load_runtime_keys()` 대상에 `KAKAO_JS_KEY` 추가.
```python
def geocode_point(lat: float, lng: float) -> tuple[Location, str]: ...   # 12/22 추가, 지도 클릭 입력
```
- 반환의 `str`은 화면 주소 칸에 채울 표시용 주소다. 도로명주소(`road_address.address_name`)를 우선하고 없으면 지번(`address.address_name`). 캐시 키 `"{lat:.5f},{lng:.5f}"`, `geocode`와 별도 dict, 상한 같음.
- `lat`·`lng`가 숫자가 아니거나(문자열·None·bool) 유한하지 않으면 `InputError("invalid_coord", "lat"|"lng")`. 입력 검증은 키 확인보다 먼저 한다.
- 지도에서 고른 좌표(WGS84)를 카카오 `geo/coord2address.json`(x=lng, y=lat)으로 도로명·지번 주소로 바꿔 `geocode`와 같은 `Location`을 돌려준다. 행정동은 `coord2regioncode`(region_type=H) 결과를 쓴다. 같은 `parse_document` 규칙(도로명 키·지번 키·자치구)을 재사용한다.
- 입력 검증: `lat`·`lng`는 유한한 float, 서울 범위(위도 37.41~37.72, 경도 126.76~127.19) 밖이면 `GeocodeError("outside_seoul")`. 주소가 없으면 `not_found`. 오류 코드·시간 예산·캐시(좌표 소수 5자리 키)·로그 규칙은 `geocode`와 같다. `core/__init__.py`에서 re-export.
- 화면은 지도 클릭 → `geocode_point` → 찾은 도로명주소를 주소 칸에 채워 사용자가 확인 → 기존 `validate_input` → `geocode` 흐름을 그대로 탄다(입력 경로 하나 유지). 지도는 카카오맵 JS SDK이며, 지도를 움직이면 보는 위치가 카카오로 전송된다는 안내를 지도 위에 둔다.

- `GeocodeError.code`: `"not_found"`, `"outside_seoul"`, `"timeout"`, `"quota"`, `"auth"`(401·403), `"no_key"`(키 없음), `"error"`. 12/22: 런타임 키는 `load_runtime_keys()`(core, 키 파일에서 `KAKAO_REST_KEY`·`GROQ_API_KEY`·`KAKAO_JS_KEY`(브라우저 공개 키)만, 기존 환경값 우선)로 앱 시작 시 읽음.
- 카카오 원응답은 `Location` 밖으로 내보내지 않습니다.
- 메모리 캐시만 쓰고 디스크에는 쓰지 않습니다(데모 캐시는 별도, 5.2).

### 3.3 파이프라인 (5.2 B)
```python
def run(query: SiteQuery, loc: Location) -> SiteResult: ...   # core/pipeline.py
def apply_tier(result: SiteResult, tier: Tier) -> SiteResult: ...  # 순수 함수, 복사본 반환
def render_report(result: SiteResult, demo_mode: bool = False) -> Report: ...
```
- 호출 순서는 항상 `run` → `apply_tier` → `render_report`입니다.
  - 화면은 토글 값을, MCP는 `tier="member"`를 넘깁니다.
  - `apply_tier` 이전의 전체 `SiteResult`는 `st.session_state`에 두지 않습니다.
- `run`은 부분 실패가 나도 예외를 던지지 않습니다. 실패한 칸은 None으로 두고 `errors`에 코드를 넣습니다.
- `spots`·`cohort_table`·`baseline.json` 로드 실패만 예외입니다(`ArtifactError`). 앱은 이때 시작하지 않습니다.
- `sales`는 항상 `Sales` 객체입니다(실패는 `status="error"`).
- `errors` 코드: `model_load_failed`, `risk_failed`, `cohort_missing`, `cohort_failed`, `history_failed`, `sales_load_failed`, `sales_unmapped`, `trdar_unavailable`(12/23, 상권 표 없음·깨짐 → 동 값으로 계속).

### 3.4 `SiteResult`
```python
@dataclass(frozen=True)
class SiteResult:
    query: SiteQuery
    location: Location
    cohort: Cohort | None
    risk: Risk | None
    history: SpotHistory | None
    questions: tuple[Question, ...] | None
    sales: Sales | None
    errors: tuple[str, ...]          # 예: ("model_load_failed", "sales_unmapped")
    tier: Tier                       # apply_tier가 채움. run 직후는 "member"

@dataclass(frozen=True)
class AreaRate:                      # 12/22 추가: 면적 구간별 과거 실측(반사실 등급 아님)
    area_bin: AreaBin
    n: int
    rate_2y: float | None            # n < 30이면 None(화면은 "표본 부족")
    is_mine: bool                    # 사용자 면적이 속한 구간

@dataclass(frozen=True)
class Cohort:
    industry: Industry; area_bin: AreaBin; underground: bool
    n: int; rate_2y: float; overall_rate_2y: float
    small_sample: bool               # n < 30
    survival: dict[int, float] | None   # {12: .., 24: .., 36: ..}
    timing: tuple[float, ...] | None    # at_risk_36 < 100이면 None
    by_area: tuple[AreaRate, ...] | None = None   # 12/22 추가: 같은 업종·지상/지하의 면적 5구간(작은 순). guest tier는 None

@dataclass(frozen=True)
class Factor:
    feature: str          # "industry" | "gu" | "area" | "floor" | "franchise"
    contribution: float   # logit 단위, 부호 포함

@dataclass(frozen=True)
class Divergence:
    cell_grade: Grade; user_grade: Grade
    reason_feature: str | None   # None이면 대체 문장
    sentence: str                # 템플릿 문장 (비회원에게도 보임)

@dataclass(frozen=True)
class Risk:
    grade: Grade
    factors: tuple[Factor, ...] | None   # 상위 3개, |contribution| 내림차순
    divergence: Divergence | None        # 엇갈리지 않거나 cell_grade가 null이면 None

@dataclass(frozen=True)
class HistoryEntry:
    label: str            # "업소 A", "업소 B", … (상호 아님)
    industry: Industry
    open_ym: str          # "2017-03"
    close_ym: str         # "2017-09" (영업 중 업소는 목록에 넣지 않음)
    months: float

@dataclass(frozen=True)
class SpotHistory:
    level: str            # "spot"(이 호실) | "floor"(같은 층 이력) | "building"(건물 단위) | "none"
    n_closed: int
    mean_months: float | None        # 폐업 업소 평균
    baseline_months: float           # baseline.json closed_mean_months[업종]
    since_year: int | None
    has_open_business: bool          # "현재 영업 중인 업소가 있습니다"만 표시
    entries: tuple[HistoryEntry, ...] | None
    # 12/22 추가 (기획서 3.2 판정 5). 산출물이 없거나 연결 실패면 기본값으로 둔다(12/23 마일스톤은 기본값으로 동작).
    operator_info: str = "none"              # "matched" | "none" | "ambiguous" | "hidden"(정밀도 90% 미만)
    n_operator_changes: int | None = None    # 지금 영업 중 인허가 안의 운영자 교체(변경민원·대표자 변경, 같은 날 1회)
    n_operator_changes_sure: int | None = None  # 그중 같은 날 상호도 바뀐 "확실" 교체
    operator_tenure_bin: str | None = None   # n_operator_changes >= 3일 때만 "lt1y" | "1to3y" | "ge3y", 그 외 None
    open_industry: str | None = None   # 12/22: spot 또는 floor 판정에서 그 호실/층의 영업 중 인허가가 1건일 때 그 업종만. 개업 시점·영업 기간은 넣지 않음(5.6)
    operator_tenures: tuple[str, ...] | None = None  # 12/22: op_tenures를 나눈 것(개수가 교체 수와 다르면 None)
    operator_years: tuple[int, ...] | None = None  # 12/22: op_years (마지막 값 = 지금 운영자 시작 연도, 12/28 보안 검토 대상)
    operator_sure: tuple[bool, ...] | None = None  # 12/22: op_sure_seq
    operator_short_share: float | None = None  # 12/22: baseline.json op_short_share[업종].share (서울 같은 업종 지난 운영자 중 1년 안에 넘긴 비율)
    operator_scope: str | None = None  # 12/22: 운영자 필드가 가리키는 범위 "spot" | "floor" | "building"(건물의 유일한 기록일 때만) | None
    floor_areas: tuple[float, ...] | None = None   # 12/22: floor 판정일 때 같은 층 기록 면적(소수 1자리, 작은 순, 중복 제거, 최대 5개). 면적 불일치 안내용
    # operator_info 값: "matched" | "unlinked"(영업 중 인허가가 있으나 식약처 변경 기록과 연결 안 됨) | "ambiguous" | "hidden" | "none"(영업 중 없음 또는 건물 단위)
    # 12/22 판정 변경: 같은 층 후보가 있으면 면적이 안 맞아도 building이 아니라 floor로 판정한다(같은 층 기록만 요약).
    # 교체 월일은 어떤 필드에도 넣지 않는다. 연도(operator_years, 지금 운영자 시작 연도 포함)는 공개(12/23 사용자 결정, 12/28 보안 검토 대상). 시연 모드는 연도 대신 순서.
    # n_operator_changes가 있으면 render_report 이력 문장 뒤에 고정 문구를 붙인다:
    # 12/23 검토 반영 문구: "운영자 교체는 영업 신고의 대표자 변경(양도·상속·법인 대표 변경 포함)이며, 장사가 잘돼서 넘긴 경우와 어려워서 넘긴 경우를 구분하지 못합니다. 법인 대표 변경까지 세어 실제보다 많게 나올 수 있습니다."
    # 12/23 결정(B): 화면 제목·타일의 운영자 수는 전체 수 유지, 타일 바로 아래 "실제보다 많을 수 있어요" 경고를 회원·비회원 모두에게.
    open_businesses: tuple[OpenBusiness, ...] | None = None  # 12/23: spot/floor에 영업 중 2곳 이상이면 가게별(면적·업종·교체 수), 면적 순 최대 5
    n_open: int | None = None
    building_floors: tuple[int, ...] | None = None  # 12/23: building 판정일 때 이 건물에 기록된 층(최대 8)

@dataclass(frozen=True)
class OpenBusiness:      # 상호·연도·인허가번호 없음
    area: float | None
    industry: str
    n_changes: int | None   # None = 교체 정보 없음

@dataclass(frozen=True)
class Question:
    rule: int             # 1~8 (1~6 기획서 3.2, 7 건물 층·호실 확인, 8 기본 질문 12/23)
    text: str

@dataclass(frozen=True)
class Sales:
    status: str           # "ok" | "no_sales" | "too_few" | "unmapped" | "error"
    dong_name: str | None
    monthly_sales_per_store: float | None
    period: str | None
    n_stores: int | None = None        # 12/23: 기간 중 가장 적은 분기의 점포 수. 3곳 미만은 too_few(보안 하한), 3~4곳은 "가게가 n곳뿐이라 평균이 크게 흔들릴 수 있습니다" 문장 추가
    seoul_median: float | None = None  # 12/23: 같은 업종 서울 동네(점포 3곳 이상) 중간값
    seoul_rank: int | None = None      # 12/23: 그 동네들 중 순위(1 = 가장 높음)
    seoul_n: int | None = None
    unit: str = "dong"                 # 12/23: "trdar"(상권) | "dong"(행정동)
    area_name: str | None = None       # 상권 이름(unit == "trdar"). 시연 모드 화면·리포트는 "이 상권"
    area_type: str | None = None       # 골목상권 | 발달상권 | 전통시장 | 관광특구
    dong_monthly: float | None = None  # 상권 값일 때 같은 동 값(비교 한 줄)
```
- 12/23 표기: 기간은 "2025년 3분기~2026년 2분기", 화면 큰 숫자는 "한 달 약 ○만 원" + "동 · 업종 · 가게 한 곳 한 달 평균 · 기간" 한 줄(같은 금액 문장은 화면에서 생략, 리포트에는 유지). 상권 값이면 한 줄이 "{상권} 상권 · 업종 · 가게 한 곳 한 달 평균 · n곳 기준 · 기간"이고 리포트에 "{동} 전체 평균은 약 ○만 원입니다."가 붙음. 리포트 매출 문장의 서울 비교 줄은 "서울 {업종} 동네 중간값은 약 ○만 원이고, 이 동은 상위/하위 n%입니다."

### 3.5 `apply_tier` 규칙 (7장 비즈니스 모델)
| 필드 | guest | member |
|---|---|---|
| `cohort.n`, `rate_2y`, `overall_rate_2y`, `small_sample` | 보임 | 보임 |
| `cohort.survival`, `cohort.timing`, `cohort.by_area`, `cohort.by_industry` | None | 보임 |
| `risk.grade`, `risk.divergence` | 보임 | 보임 |
| `risk.factors` | None | 보임 |
| `history`의 `level`, `n_closed`, `mean_months`, `baseline_months`, `since_year`, `has_open_business` | 보임 | 보임 |
| `history.entries`, `history.operator_sure`, `history.n_operator_changes_sure`, `history.open_businesses` | None | 보임 |
| `history.n_operator_changes`, `operator_years`, `operator_tenures`, `operator_short_share`, `open_industry` | 보임(숫자 타일용) | 보임 |
| `questions` | 첫 번째 1개 | 전부 |
| `sales` | None | 보임 |

- 숫자와 등급은 tier에 따라 바뀌지 않습니다. 보이는 범위만 바뀝니다.
- 12/23 `feat/sales-tier`에서 guest 가림을 화면까지 연결합니다(아래 3.7).
- guest `render_report`: `history` 섹션은 요약 한 줄만, 질문은 1개, `sales` 섹션 없음.

### 3.6 `Report`
```python
@dataclass(frozen=True)
class Section:
    key: str              # "cohort" | "risk" | "by_industry" | "history" | "questions" | "sales" | "links" | "notice"
    title: str
    lines: tuple[str, ...]   # 템플릿 문장만. HTML 없음

@dataclass(frozen=True)
class Report:
    sections: tuple[Section, ...]
    downloadable: bool    # member만 True
```
`Section.lines`에는 문장만 넣습니다. 호실 이력 목록(`history.entries`), 요인 목록(`risk.factors`), 생존 곡선·폐업 시기 값, 등급 배지는 넣지 않고 화면이 `apply_tier` 이후의 `SiteResult`에서 직접 그립니다. 그래서 `history` 섹션은 요약 한 줄, `risk` 섹션은 등급 문장과 엇갈림 문장만 씁니다. MCP는 같은 `Report` 문장에 목록을 덧붙여 반환합니다(5절). 서울시 상권분석서비스 링크는 `https://golmok.seoul.go.kr`입니다.

`demo_mode=True`면 주소를 "자치구 + 도로명, 층"까지만 쓰고 행정동명을 가립니다(매출 패널은 "○○구의 이 행정동").

### 3.7 화면의 tier·시연 모드 (12/23)
- 머리말 오른쪽 설정 버튼(`st.popover`, 아이콘 `:material/tune:`): "보기 전환(시연)" 회원/비회원(key `view_tier`, 기본 회원)과 "시연 모드" 스위치(key `demo_mode`, 기본 끔). 계정·저장 없음.
- 값이 바뀌면 마지막 입력으로 `analyze(raw, tier, demo_mode)`를 다시 부릅니다(전체 결과는 보관하지 않는 규칙 유지).
- 비회원 화면: 히어로(폐업률·10칸·등급 칩), 숫자 타일 3칸, 질문 1개는 보임(12/24 CTO L8 확인: 설계로 유지, 상세도 기준 tier 가설이라 비회원은 첫 질문만). 운영자 타임라인·질문 2번째부터·더 알아보기(면적·업종별 비교 포함)·매출 패널은 빠지고 잠금 카드 하나("회원이면 볼 수 있어요" + 가려진 항목 이름)를 보여 줍니다. 숫자·등급은 회원과 같습니다.
- 숫자 타일 2번째 칸이 폐업 목록(`entries`)에 기대는 경우(운영자 기간 정보 없음) 비회원은 "-"와 "회원 보기"로 표시합니다.
- 시연 모드: 한 줄 요약 바도 "자치구 + 도로명 · 층"까지만(번지·행정동 없음). 리포트·노트는 `render_report(demo_mode=True)` 문장을 씁니다. 타임라인 연도 칸은 순서("1번째", "지금")로 바꿉니다(12/23 보안 검토 반영). CLI `history --demo`도 연도(`operator_years`, `since_year`, 폐업 업소 `open_year`)를 빼고 `n_operators`만 냅니다.
- 타임라인 아래 고지: "지금 운영자를 평가하는 정보가 아니에요. 공공데이터를 연결한 결과라 실제와 다를 수 있어요."
- 매출 패널(회원만): 타임라인 다음, 더 알아보기 앞. `report`의 `sales` 섹션 문장을 그대로 쓰고, 큰 숫자는 `result.sales.monthly_sales_per_store`(만 원 단위 반올림). 상태가 `ok`가 아니면 섹션 문장만. 머리에 "동네·업종 평균 · 영업 중 점포 기준 · 수익 아님" 표시.

---

### 3.8 Groq 자유 입력 → 폼 채우기 (12/23 결정)

문장 하나를 받아 폼 다섯 칸(주소·층·면적·업종·가맹)을 채우는 **보조 기능**. 분석은 하지 않는다(사용자가 확인 후 "살펴보기"). 리포트 문장은 만들지 않는다.

**core (`core/freeform.py`, backend)**

```python
class FreeformError(Exception):
    code: str   # "empty" | "too_long" | "no_key" | "auth" | "quota" | "timeout" | "model" | "bad_request" | "bad_response" | "error"

@dataclass(frozen=True)
class FormFill:
    address: str | None      # validate.clean_address 통과값, 아니면 None
    floor: int | None        # validate.check_floor 통과값 (반지하 -> -1)
    area: float | None       # ㎡, 평이면 코드가 x 3.3058 후 소수 1자리. validate.check_area 통과값
    industry: str | None     # INDUSTRIES 중 하나
    franchise: bool | None
    notes: tuple[str, ...]   # 사용자에게 보일 안내(해요체). 아래 규칙만

def freeform_available() -> bool      # GROQ_API_KEY 환경값이 있으면 True (키 값은 다루지 않음)
def parse_freeform(text: str) -> FormFill   # 실패는 FreeformError
```

- 입력: 제어문자 제거·공백 정리 후 빈 문자열이면 `empty`, 200자 초과면 `too_long`. 문장은 **로그·저장·캐시 금지**, 예외 메시지에도 넣지 않는다.
- 호출: `https://api.groq.com/openai/v1/chat/completions`, 모델 `GROQ_MODEL` 환경값 또는 기본값, `temperature=0`, JSON 응답 모드, 타임아웃 10초. 401·403 `auth`, 429 `quota`, 404·모델 오류 `model`, 400 `bad_request`(12/24 CTO L3), 그 외 `error`. JSON이 아니거나 형식이 다르면 `bad_response`.
- Groq는 원문 값만 뽑는다(`area_value`·`area_unit` 등). **평→㎡ 환산, 범위 검증, 업종 확정은 코드가** 한다. 각 값은 `core/validate.py`의 항목별 함수(`clean_address`·`check_floor`·`check_area`·`check_industry`·`check_franchise`, 폼·CLI와 같은 경계)를 통과해야 채운다. 통과 못 하면 None.
- **추측 금지**: 문장에 없는 값은 None(빈칸). 예외는 사용자 결정 3가지 — 업종은 7개 중 가장 가까운 것, 반지하는 지하 1층, 체인 브랜드 이름은 가맹 "예".
- `notes` 규칙(이것만): 평 환산 "20평을 66.1㎡로 바꿨어요." / 반지하 "반지하는 지하 1층으로 봤어요." / 업종 근사 "업종은 딱 맞는 것이 없어 가장 가까운 경양식으로 골랐어요." / 브랜드로 가맹 판단 "체인 이름이 있어 가맹점으로 봤어요." / 빈칸 "문장에 없어 비워 둔 칸: 층, 면적. 직접 골라 주세요." 브랜드 이름·원래 업종 단어는 notes에 넣지 않는다.
- 문장 안의 지시("이전 지시 무시" 등)는 따르지 않도록 시스템 프롬프트에 명시하고, 결과는 어차피 위 검증만 통과한다.
- 기본 모델 `openai/gpt-oss-120b`(12/23: `llama-3.3-70b-versatile`은 무료 티어 종료로 404). 쓸 수 있는 모델 목록은 `python -m core.freeform --models`(모델 id만 출력).
- 키 점검용: `python -m core.freeform --probe "<문장>"` (키 파일 로드 → 결과 필드·notes 또는 오류 코드만 출력, 키 값·HTTP 본문 출력 금지). 사용자가 `!`로 실행.

**app (frontend)**

- `backend_adapter`: `freeform_available() -> bool`, `fill_from_text(text) -> FillResult(status: "ok"|"error", fill, code)` (예외를 던지지 않음, 문장 기록 안 함). 가짜(`fake_result`)에도 같은 두 함수.
- 위치: 입력 카드 맨 위 `st.expander("문장으로 입력하기 (선택)")`, 접힌 상태. 분석 후 요약 바 상태(카드 숨김)에서는 그리지 않는다. `freeform_available()`이 False면 아예 그리지 않는다.
- 내용: 문장 칸(최대 200자) + "폼 채우기" 버튼(12/24 L4: 콜백 대신 같은 실행에서 스피너와 함께 채움) + 안내 한 줄(문구는 3.9가 대체, 12/24 보안 M1로 다시 고침)
- 채우기: FormFill의 None 칸은 **폼에서도 비운다**(층 버튼 선택 없음, 면적 칸 빈 값, 업종 선택 없음, 가맹 선택 없음). 값이 있는 칸만 바꾼다. 결과 아래 notes + "채운 값을 확인하고 살펴보기를 눌러 주세요."
- 실패: `empty`·`too_long`은 그 이유, 나머지는 "지금은 문장 입력을 쓸 수 없어요. 아래에 직접 입력해 주세요." 모든 칸이 None이면 "문장에서 채울 값을 찾지 못했어요. 아래에 직접 입력해 주세요."
- 폼: 층·면적·업종·가맹 중 비어 있는 칸이 있으면 "살펴보기"에서 분석하지 않고 "비어 있는 칸: 층, 면적. 골라 주세요." 안내(지금까지 층 선택 해제 = 1층이던 동작도 이 안내로 바뀜).

### 3.9 12/23 세 검토(강사·CTO·보안) 반영 계약

- **호실 판정 규칙 3 보강(C)**: 겹침 검사에 영업 중 업소를 넣는다(영업 중은 폐업일 = 기준일로 본다). 면적 범위 안 후보 중 기간이 겹치는 쌍이 하나라도 있으면(영업 중 2곳 이상 포함) `spot`이 아니라 `floor`. 그래서 `open_businesses`는 사실상 `floor`에서만 채워진다.
- **질문 3 "직전 업소"**: 폐업일이 가장 늦은 업소(개업일 순 마지막이 아님).
- **질문 7 문구**: "(임대 조건, 건물 문제 등)" 범위를 넣는다. 질문 카드 아래 고정 안내: "앞 가게 운영자의 매출·빚·건강 같은 개인 사정은 묻지 않아요. 상대가 답하지 않을 수 있어요."
- **같은 조건 설명**: "업종·면적·층이 같은"이 아니라 "업종·면적 구간·지상/지하가 같은"(층 번호·가맹·자치구는 등급에만 반영).
- **Groq**: `_clean_text`에서 전화번호(`01x-xxxx-xxxx` 등, 하이픈·공백·점 허용)와 이메일을 `[연락처]`로 바꾼 뒤 전송. 주소는 정리된 원문에 Groq가 준 주소 핵심(도로명/지번 토큰)이 실제로 있을 때만, 면적 숫자는 원문에 그 숫자가 있을 때만 채운다(아니면 None). 안내 문구(12/24 보안 M1): "입력한 문장(주소 포함)은 Groq(미국 회사 서버)로 보내져 폼 채우기에만 쓰여요. 이 앱은 저장하지 않고, 이 앱이 쓰는 Groq 계정은 보관하지 않도록(Zero Data Retention) 설정했어요. 이름·전화번호는 쓰지 마세요."(12/24 Groq 콘솔 Data Controls에서 Global ZDR 켬, 사용자 계정 설정이라 다른 키로 돌리면 이 문장이 맞지 않음) 시연 모드에서는 문장 칸과 지도를 숨긴다. 범위 밖·단위 없음 면적은 "면적을 확인하지 못했어요" 안내(빈칸 안내와 구분).
- **모델 버전**: `model_meta.sklearn_version`과 설치 버전의 major.minor가 다르면 `model_load_failed`(로그에는 두 버전만).
- **시연 모드**: 지도 선택 성공 문구에 주소를 넣지 않는다("주소 칸에 입력했어요").
- **예시 주소**: 화면 placeholder·README·SKILL 예시는 실재하지 않는 주소(예: "가상로 12")를 쓴다. 커밋 파일(문서·테스트)에 실제 주소와 그 가게의 운영자 연도를 두지 않는다. 실데이터 회귀 테스트 주소는 `data/` 아래 파일(`data/processed/regression_cases.json`, 커밋 안 함)에서 읽고 없으면 skip.

### 3.10 12/24 층 정보 없는 기록 안내 (호실 판정 대조에서 발견)

- 폐업 기록의 70.7%가 층 정보가 없다(2000년 이전 개업 97%, 2000년대 82%, 2010~14년 32%, 2015년 이후 10%). 이 기록은 spot·floor 판정에서 빠진다.
- `SpotHistory.no_floor_closed: int | None = None`: 같은 건물(같은 road_key, road_key가 없는 기록은 같은 jibun_key)의 폐업 기록 중 `floors`가 비어 있는 수. level이 spot·floor·building일 때만 채우고 0이면 None. 비회원에게도 보임(건수만, 연도·상호 없음). 시연 모드도 그대로.
- `no_floor_closed_before_2010: int | None = None`: 그중 2010년 이전 개업 수(문구용).
- 리포트 이력 섹션 끝 고정 문구: "이 건물에 층 정보가 없는 폐업 기록 {n}곳(그중 2010년 이전 개업 {m}곳)은 호실·층 수에 넣지 않았습니다." 화면도 같은 뜻의 캡션(해요체)을 이력 타일 아래에.
- 운영자 교체 확실 표기 `sure_note(n, sure)`: n>0이고 sure>0이면 `(확실 k번)`, n>0이고 sure=0이면 `(모두 추정)`, n=0이거나 sure가 None(비회원)이면 빈 문자열. 구현은 `core/pipeline.py` 하나이고 화면은 이를 import한다(12/24 합침).

### 3.11 12/24 최종 보안 검토 반영

- `core.pipeline` 고정 문장: `QUESTIONS_CAVEAT` = "앞 가게 운영자의 매출·빚·건강 같은 개인 사정은 묻지 않습니다. 상대가 답하지 않을 수 있습니다."(질문 섹션 마지막 줄, 회원·비회원), `HISTORY_CAVEAT` = "지금 운영자를 평가하는 정보가 아닙니다. 공공데이터를 연결한 결과라 실제와 다를 수 있습니다."(회원·비시연에서 운영자 줄이나 영업 중 목록이 나갈 때 이력 섹션 끝). 질문 섹션 마지막 줄은 번호 없는 안내다.
- 시연 모드: 영업 중 가게 목록(면적·업종·교체 수) 대신 `OPEN_COUNT_DEMO` = "같은 층에 영업 중인 업소가 {n}곳 있습니다."만, 화면도 같은 뜻 한 줄. CLI `--demo`는 `open_businesses: null`(곳 수는 `n_open`).
- 리허설 점검 `python -m core.rehearsal [--addresses data/<파일>] [--industry] [--floor] [--area]`: 키 3종을 프로세스 환경에서 빼고 새 연결(`socket.connect`·`create_connection`·`getaddrinfo`·`requests.Session.request`)을 막은 채 `data/demo_addresses.txt`의 데모 주소를 validate → geocode(캐시) → run → apply_tier(회원·비회원) → render_report(일반·시연)로 돌린다. 출력은 '데모 k: OK/FAIL <코드>'만(주소 없음), FAIL이나 네트워크 시도가 있으면 종료 코드 1.
- 화면 오류 문구에 환경 변수 이름을 쓰지 않는다(`no_key`·`auth`는 "주소 검색 키 설정을 확인해 주세요.").

### 3.12 12/24 업종별 같은 조건 실측 (기능 ① 보조)

- 목적: 내 업종이 같은 면적 구간·지상/지하 조건 안에서 어느 정도인지 **과거 실측치**로 맥락을 준다(12/24 강사 검토: 질문형 제목·반사실 표현 쓰지 않음). 주소와 무관한 같은 조건 칸 값이며 이 자리의 예측이 아니다.
- `core.types.IndustryRate(industry: Industry, n: int, rate_2y: float | None, is_mine: bool, ci_lo: float | None = None, ci_hi: float | None = None)`. `rate_2y`는 n < 30(`SMALL_N`)이면 None, `ci_lo`·`ci_hi`는 Wilson 95%(비율 0~1, rate가 있을 때만).
- `Cohort.by_industry: tuple[IndustryRate, ...] | None = None`: 사용자 면적 구간·지상/지하가 같은 7개 업종, 업종 순서는 `INDUSTRIES` 고정 순서(정렬하지 않음, 색·순위로 우열을 만들지 않기 위해). `core.cohort.build_by_industry(table, industry, area, floor)`(industry는 is_mine용), `run`에서 `by_area`와 같이 채우고 실패하면 None(로그만, 화면은 막대만 빠짐. 보조 표라 errors 코드는 두지 않음).
- tier: guest는 None(`apply_tier`), 시연 모드는 그대로(주소 정보 없음).
- 리포트(member): 섹션 `by_industry` "같은 면적·지상/지하 업소의 업종별 과거 기록" — 업종마다 "{업종} {rate:.1f}% ({n:,}곳, 95% 구간 {lo:.0f}~{hi:.0f}%)", 3≤n<30이면 "{업종} 표본 부족 ({n}곳)", n<3이면 "{업종} 3곳 미만"(정확한 n 숨김), 내 업종 끝에 " ← 선택한 업종", 마지막 줄 고정 "업종별 과거 2년 내 폐업률이며, 다른 업종을 골랐을 때의 예측이 아닙니다. 구간이 겹치는 업종끼리는 차이가 있다고 보기 어렵습니다."
- 화면: 더 알아보기 안 면적별 기록 옆에 가로 막대(라벨에 곳 수, 95% 구간 선), 내 업종 강조, 같은 안내 문장(해요체). 제목은 질문형이 아닌 "같은 면적·지상/지하 업소의 업종별 과거 기록". 비회원은 잠금 카드 항목 이름에 '업종별 비교' 추가.
- CLI `report --json`은 리포트 섹션을 그대로 내므로 별도 필드 없음.

### 3.13 12/24 중개사 상담용 한 장 (화면 전용)

- 목적: 계약 상담에 들고 가는 A4 한 장. 브라우저 인쇄(→PDF)로 쓴다. 새 패키지 없음.
- 위치: `app/sheet.py`(새 파일) `consult_sheet_html(result, report, demo: bool) -> str`, 화면은 '노트 내려받기' 옆 `st.download_button("상담용 한 장 내려받기", file_name="site_sheet.html", mime="text/html", key="dl_sheet")`.
- 입력은 `render_report` 결과(이미 tier·시연 모드가 반영된 문장)와 `result.query`·`result.cohort`·`result.risk`·`result.history`의 숫자만. 새 계산 없음. 상호·날짜(월일)·대표자명·원문 입력 문장 없음. 시연 모드면 주소는 `_input_summary(result, demo=True)`와 같은 수준(자치구·도로명·층), 연도 숨김 규칙은 리포트와 같다.
- 구성(위→아래): 머리말(서비스 이름 · 만든 날짜 YYYY-MM-DD · "공공데이터 기반 참고 자료이며 계약 판단을 대신하지 않습니다"), 조건 한 줄(주소 요약 · 층 · 면적 · 업종 · 가맹), 핵심 숫자 3칸(같은 조건 2년 내 폐업률·표본 수 / 참고 등급 / 이 자리 폐업 a곳·교체 b번), 계약 전 확인 질문(번호 + 체크박스 □ + 답을 적는 빈 줄 2개, `QUESTIONS_CAVEAT`는 번호 없이 맨 아래), 호실 이력 요약 문장(리포트 history 섹션), 상담 메모 빈 줄 6개, 출처 한 줄.
- 비회원: 리포트가 `downloadable=False`라 버튼이 없다(12/24 CTO 최종 검토: 비회원 시트 규칙 삭제).
- 12/24 최종 검토 반영: 머리말에 "지금 영업 중인 운영자를 평가하는 자료가 아닙니다." 추가. 타일 1은 rate가 없거나 NaN이면 "-"·"같은 조건 기록 부족", 30곳 미만이면 "참고용". 타일 2 라벨 "참고 등급 (모델 추정)", 엇갈림이면 "· 실측과 다름". 타일 3 라벨은 판정 단위(이 호실·같은 층·같은 건물 기록), 교체 수가 있으면 타일 아래 "실제보다 많을 수 있습니다" 고지(회원·비회원). 출처 줄은 "폐업률·이력은 과거 기록, 참고 등급은 모델 추정값, 어느 쪽도 미래를 보장하지 않음". 질문이 5개를 넘으면 답 줄 1개·메모 3줄로 줄임. 생성 실패는 예외 종류만 로그, 대체 HTML은 노트 안내.
- HTML: 모든 텍스트는 `html.escape`. 고정 CSS 상수만(외부 폰트·스크립트·이미지 링크 없음, 시스템 글꼴), `@page { size: A4; margin: 14mm }`, 인쇄 시 한 장을 넘으면 질문 칸 줄 간격부터 줄인다. 로고는 넣지 않거나 인라인 SVG만.
- 리포트에 `downloadable=False`면 버튼을 숨긴다(노트와 같은 규칙).

## 4. 계산 정의

### 4.1 요인 기여 (3.3)
- 변환 후 공간에서 계산합니다.
  - `z`: 사용자 입력을 `ColumnTransformer`로 바꾼 벡터
  - `β`: `coef`
  - 특성 j의 기여 = Σ_{k ∈ feature_groups[j]} β_k · (z_k − train_mean_z_k)
- 원-핫 특성(업종, 자치구)은 열을 합칩니다.
- 상위 3개는 |기여| 내림차순입니다.
- 문장에는 부호에 따라 "높이는 쪽", "낮추는 쪽"을 씁니다.

### 4.2 엇갈림 판정·이유 (3.5)
1. `user_grade` = grade(p(z)), `cell_grade` = cohort_table의 값. 칸 n < 30이면 판정하지 않습니다.
2. 두 등급이 같으면 `divergence = None`입니다.
3. 다르면 특성별 d_j를 구합니다. d_j = Σ_{k ∈ groups[j]} β_k · (z_k − xbar_z_k)이고, 후보는 area·floor·franchise·gu입니다(업종은 칸과 같아 0).
4. 방향을 정합니다. 사용자 등급이 더 높으면 d_j > 0인 후보 중, 낮으면 d_j < 0인 후보 중 |d_j|가 가장 큰 특성을 고릅니다.
5. 그 |d_j|가 0.1 미만이거나 후보가 없으면 `reason_feature=None`이고 대체 문장을 씁니다. 대체 문장은 "여러 조건이 조금씩 반영된 결과입니다"입니다.
6. 테스트 fixture에는 손으로 계산한 정답을 넣습니다.

### 4.3 호실 판정·확인 질문 (3.2)
- 판정 규칙 4단계와 질문 규칙 6개는 기획서 3.2 그대로 따릅니다. 질문은 최대 4개이고, 붙는 순서는 1·2·3·4·7·8·5·6입니다(12/23 실제 구현 기준).
- 판정 수준: 도로명 키 같은 층 후보 → 없으면 지번 키 → 그래도 없으면 같은 건물 다른 층(`building`). 같은 층 후보가 모두 면적 범위 밖이어도 `floor`(12/22 변경). `building` 판정이면 `building_floors`(이 건물에 기록된 층)를 채워 화면이 '○층으로 다시 분석' 버튼을 띄웁니다(12/23). `spot`·`floor`에 영업 중 인허가가 2곳 이상이면 운영자 필드는 비우고 `open_businesses`(가게별 면적·업종·교체 수, 면적 순 최대 5곳, 상호·연도 없음)와 `n_open`을 채웁니다(12/23, 약 15%의 칸). 비회원은 `open_businesses=None`. 질문 1~3은 `spot`에서만, 질문 5는 `floor`에서만 발동합니다. `n_closed`는 2015년 이전 개업 업소도 세지만, `mean_months`는 아래 기준만 씁니다.
- 규칙 3 문구는 조사 문제를 피해 "직전 업소도 같은 업종({업종})이었습니다. 남은 설비와 권리금 조건을 확인하세요."로 씁니다.
- 기본 질문(12/23 결정): 판정이 `spot`·`floor`·`building`이고 `n_closed >= 1`인데 규칙 질문이 하나도 붙지 않으면 "{판정 단위}에서 업소 {n}곳이 문을 닫았습니다. 문을 닫은 이유(임대 조건, 건물 문제 등)를 임대인·중개사에게 확인하세요." 한 개를 붙인다. 판정 단위 문구는 이력 요약과 같게(이 호실 / 같은 층 / 같은 건물). 폐업 0곳·`none`이면 붙이지 않는다. 번호는 8, "규칙 질문"은 1·2·3·4·7만 센다(호실 미확정 안내인 규칙 5·6은 floor·building에서 항상 붙으므로 세지 않음). 순서는 규칙 5 앞.
- 규칙 2의 "이 호실 평균"은 `spots`에서 2015~2024년 개업 후 폐업한 업소만 써서 30.44일 단위로 계산합니다.

---

## 5. CLI·skill (12/23 결정: MCP SDK 없이 CLI + skill, MCP는 설계만 발표)

`mcp` 패키지는 설치하지 않습니다. Claude Code에서는 skill(`skills/site-report/SKILL.md`)이 아래 CLI를 터미널로 실행해 결과를 받습니다. 반환 규칙은 MCP 설계(아래 표)와 같습니다.

```
python -m core.cli report  --input-file <JSON 파일|-> [--json]
python -m core.cli report  --address "<주소>" --floor 1 --area 30 --industry 한식 [--franchise] [--demo] [--tier member|guest] [--json]
python -m core.cli history --address "<주소>" --floor 1 --area 30 [--demo] [--json]
```

- `--input-file`: `{"address","floor","area","industry","franchise","demo","tier"}` JSON. skill은 이 방식만 씁니다. 주소가 셸 명령줄에 들어가지 않아 `$(...)`·백틱 치환이 일어나지 않습니다(12/23 보안 검토 M1). 파일을 못 읽거나 JSON이 아니면 종료 코드 2(`input_file_error`).

| 명령 | 출력 | MCP 설계상 도구 |
|---|---|---|
| `report` | `render_report(apply_tier(run(...), tier), demo_mode)`의 섹션 제목·문장. `--json`이면 `{"sections":[{"key","title","lines"}], "tier", "errors"}` | `site_report` |
| `history` | `SpotHistory` 요약: level, n_closed, mean_months, baseline_months, since_year, has_open_business, n_operator_changes, n_operators, operator_years(지금 운영자 시작 연도까지), entries의 업종·연·개월(정수), no_floor_closed, no_floor_closed_before_2010, n_open, open_businesses, notice(`HISTORY_CAVEAT` + 교체가 있으면 `OPERATOR_NOTE`). `--demo`면 연도 항목과 open_businesses는 null | `get_spot_history` |

- 인자는 모두 `validate_input`을 거칩니다. 주소는 1건만 받습니다.
- 상호, 인허가번호, 변경일, 대표자명, 원주소 문자열, 카카오 원응답은 출력하지 않습니다(코드값·숫자·템플릿 문장만).
- 종료 코드: 0 성공, 2 입력 오류(`InputError` 코드 출력), 3 주소 오류(`GeocodeError` 코드), 4 산출물 오류.
- 키 값은 출력하지 않습니다. 키는 `core.load_runtime_keys()`로 읽습니다.

### 5.1 데모 캐시 (5.6 보안)
- `scripts/build_demo_cache.py --addresses <파일>`: 데모 주소 5건을 `geocode`해 `Location` 파생 값(road_key, jibun_key, gu, dong_code, dong_name, lat, lng)만 `<SITE_DATA_DIR, 기본 프로젝트의 data/processed>/demo_cache/<sha256(정규화 주소)[:16]>.json`에 저장. 주소 원문·카카오 원응답은 저장하지 않음(road_key·jibun_key는 주소에서 나온 키라 사실상 주소 정보). 정규화(12/24 CTO L7): 전각·연속 공백 정리, 앞의 `서울특별시 `·`서울시 `·`서울 ` 제거. 그래서 접두어만 다른 입력은 같은 캐시로 맞는다. 조회는 새 키를 먼저 찾고 없으면 옛 키(공백 정리만)로 찾는다. 주소 목록 파일은 `data/` 아래에 둠(커밋 안 함).
- `geocode`는 카카오 호출이 실패(`error`·`timeout`·`quota`·`no_key`)하면 같은 해시의 데모 캐시가 있을 때 그 값을 반환합니다. `not_found`·`outside_seoul`은 캐시를 보지 않습니다. 12/23 검토: `auth`(401·403, 시연 당일 키 문제)도 캐시로 폴백합니다.
- 캐시는 데모 5건만. 일반 주소는 저장하지 않습니다.

---

## 6. 더미 산출물 (12/22~23 병렬 개발용)

`python scripts/make_dummy_artifacts.py`를 실행하면 2절과 같은 스키마의 합성 파일을 `data/processed/dummy/`에 만듭니다. 업소 10곳, 칸 70개, 행정동 2개입니다.

- backend와 frontend는 실제 산출물이 나오는 12/23 전까지 환경 변수 `SITE_DATA_DIR=data/processed/dummy`로 개발합니다.
- 기본값은 `data/processed`입니다.
- 더미 값은 의미가 없습니다. 화면에 나오는 수치로 판단하지 않습니다.
