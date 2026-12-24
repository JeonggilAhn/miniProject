# analysis/ 재현 절차

시간은 tier_ci(28초)·dong_mapping(수 초)만 실측했고 나머지는 추정이다(실행하지 않음). 모든 명령은 프로젝트 루트에서 실행한다(`python -m analysis.<모듈>`). Windows는 출력 깨짐 방지로 `PYTHONIOENCODING=utf-8`를 붙인다. 시간은 이 PC 기준 대략값이며, 사용자 실행이 필요한 것은 따로 표시했다.

산출물 기준 시점: `data/processed/manifest.json` `built_at` = 2026-12-23T11:02:21+09:00 (build), `sales_trdar.parquet` 2026-12-23T13:04:29 (trdar build), `analysis/prototype/out/model_compare.json` 2026-12-23T17:30:36. 다시 만들면 `built_at`이 바뀐다(수치는 같아야 한다).

## 1. 원본·수집 (build 전에 한 번)
| 순서 | 명령 | 시간 | 비고 |
|---|---|---|---|
| 1-1 | `python -m analysis.mfds_changes` | 약 50분 | 식약처 변경 이력, 서울 행만 `data/raw/mfds_changes/`에 저장. 키 필요(`DATA_GO_KR_KEY`, 사용자가 실행). 이어받기 가능. 빠른 시험 `--limit-pages 3`, 합치기만 `--merge-only`, 재조회 대조 `--verify 40`, 업종 변경 확인 `--probe-industry 40` |
| 1-2 | `python -m analysis.trdar merge` | 약 1분 | 연도별 상권 원본을 합침(`--delete`는 검증 통과 시 연도 파일 삭제). 이미 합쳐져 있으면 생략 |

원본 CSV(`data/raw/`)는 수정하지 않는다. 키 없이도 1-1을 건너뛰면 build는 `op_*` 기본값으로 동작한다.

## 2. 서비스 산출물 빌드
| 순서 | 명령 | 시간 | 만드는 것 |
|---|---|---|---|
| 2-1 | `python -m analysis.build` | 약 3~5분(추정) | `spots`, `cohort_table`, `closure_model.joblib`, `model_meta`, `grade_cuts`, `baseline`, `sales_dong`, `review_sample`, `manifest.json`. 서비스 모델 AUC 0.656, 등급 15.0/21.8/37.1%, 테스트 n=10,156 |
| 2-2 | `python -m analysis.trdar build` | 약 1~2분 | `trdar_map`, `sales_trdar`(상권 매출). manifest 갱신 |

2-1을 다시 돌리면 `sales_trdar`·`trdar_map`이 manifest에서 빠질 수 있으므로 2-2를 이어서 실행한다.

## 3. 문서 수치 재현
| 수치 | 명령 | 시간 |
|---|---|---|
| 서비스 모델 AUC 0.656 [CI], 등급 15.0/21.8/37.1% | 2-1 출력 `[모델]` 줄 | (2-1에 포함) |
| 사전 검증 축소 모델 AUC 0.658 (기획서 사전 검증 수치) | `python analysis/prototype/spike_service.py .` | 몇 분 |
| 행정동 필터 있음·없음 AUC 비교, 가맹 집계 변형 | `python -m analysis.reproduce` | 약 5분 (pyproj·shapely·scipy 필요) |
| 모델 비교(로지스틱 vs HistGradientBoosting), `prototype/out/model_compare.json`·`model_compare_calibration.png` | `python -m analysis.model_compare` | 약 5~10분 |
| 등급별 폐업률·"높음/평균 1.52배" 부트스트랩 CI(2000회, seed 0), `data/processed/tier_ci.json` | `python -m analysis.measure.tier_ci` | 약 30초 |
| 현행 행정동 427개 매출 표 매핑(`data/processed/dong_mapping.json`) | `python -m analysis.measure.dong_mapping` | 몇 초 |
| 동네 지표 중첩 모델 교차표(`prototype/out/seoul_cross.json`) | `python analysis/prototype/spike_seoul_cross.py .` | 몇 분 |
| 운영자 교체 연결 수치·30건 대조표 | `python -m analysis.op_report` | 약 1분 |

`reproduce`(0.658 쪽, 사전 검증 재현)와 `build`(0.656, 서비스 산출물)는 특성 집합이 달라 수치가 조금 다르다. 문서의 서비스 수치는 build 쪽이다.

## 4. 검증 측정
| 대상 | 명령 | 비고 |
|---|---|---|
| 호실 판정 워크시트 생성 | `python -m analysis.spot_check` | 이미 입력값이 있으면 `_v2`로 저장 |
| 2015년 이후 개업 기준 칸 추가 | `python -m analysis.spot_check --add-2015` | |
| 판정 집계(Wilson CI, 층그룹별) | `python -m analysis.spot_check --summary` | |
| 이벤트 시점 대조 | `--init-events`, `--events <번호...> [--show-address]`, `--verify-events`, `--event-summary` | 사용자가 서울시 화면과 대조, `data/processed/spot_event_check.csv` (51/72) |
| 이벤트 우연 기준선 | `python -m analysis.spot_check --event-null` | `data/processed/spot_event_null.json` |
| 주소 왕복 200건 | `python -m analysis.roundtrip --n 200` | 카카오 키 필요(사용자 실행), `data/processed/roundtrip_200.csv`(주소 원문 포함, 커밋 금지) |
| 응답 시간 | `PYTHONPATH=. python analysis/measure/response_time.py` | 카카오 키 필요(사용자 실행) |
| 리포트 정확성 10건 | `PYTHONPATH=. python analysis/measure/report_accuracy.py` | 카카오 키 필요(사용자 실행) |
| 매출 패널 독립 계산 대조 | `PYTHONPATH=. python analysis/measure/sales_check.py` | 키 불필요 |

## 5. 테스트
`PYTHONIOENCODING=utf-8 python -m pytest tests/analysis -q` (원본 데이터 없이 합성 데이터로 동작).
