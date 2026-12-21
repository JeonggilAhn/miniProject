# 사전 검증 스크립트 (12/18~12/21, 기획서 수치의 출처)

기획서 2절·3.3의 수치를 만든 탐색용 코드다. 정리되지 않았으며, 12/22에 data-analyst가 `analysis/`의 정식 모듈로 옮긴 뒤 이 폴더는 지운다.

| 파일 | 만든 수치 | 실행 |
|---|---|---|
| `spike_km.py` | 2.1 업종별 Kaplan-Meier 생존율 | `python spike_km.py <일반음식점.csv> <휴게음식점.csv>` |
| `spike_overlap.py` | 2.2·2.3 같은 자리 415곳, 1,428곳 중 37.5% | 위와 같음 |
| `spike_model_dong.py` | EPSG:5174 확정, 행정동 판정, 상권 지표 포함 모델 (3년·2년 라벨) | `python spike_model_dong.py <miniProject 경로>` |
| `spike_model_point.py` | 지점 특성 추가 모델 | 위와 같음 |
| `spike_model_final.py` | 서비스 모델 AUC 0.661, 신뢰구간, 학습 구간 등급 경계 | 위와 같음 |
| `spike_model_more.py` | 학습 기간 확대·다중이용업소·상호 텍스트 실험 (최대 0.670) | 위와 같음 |
| `spike_cox.py` | Cox 생존 모델 비교 | 위와 같음 |
| `spike_vs_seoul.py` | 첫 동네 지표 비교 (면적 유무가 섞여 불공정, 기록용) | 위와 같음 |
| `spike_fair.py` | 3.3 한 가지씩 바꾼 비교, 면적표 vs 모델, 면적 구간 내 등급, 같은 층 vs 같은 호실 | 위와 같음 |
| `spike_service.py` | 서비스 축소 모델(업종·자치구·면적·층·가맹) AUC 0.658, 개업 월 효과 확인 | 위와 같음 |
| `spike_seoul_cross.py` | 2.2 중첩 모델 양방향 교차표 (동네 지표 모델 + 면적·층·가맹: 높음/낮음 2.5~2.7배, 가게 조건 모델 + 동네 지표: 88.9% 같은 등급). 결과는 `out/seoul_cross.json` | 위와 같음 |
| `chart_seoul_cross.py` | 위 교차표 그림(`docs/img/seoul_vs_service.png`), `out/seoul_cross.json`을 읽어 그림 | `python chart_seoul_cross.py <출력 png>` |
| `spike_drop_one.py` | 서비스 모델에서 특성 하나씩 빼기 (면적 −0.066, 가맹 −0.011, 업종·자치구·층 0.003 이하) | 위와 같음 |
| `closed_duration.py` | 업종별 폐업 업소 평균 영업 기간 (확인 질문 규칙 2 기준값, 호프·치킨 40.0개월) | `python closed_duration.py <miniProject 경로>` |
| `closure_timing.py` | 같은 조건 칸의 폐업 시기 분포(KM, 6개월 구간), 70칸의 36개월 추적 표본 수 | `python closure_timing.py <miniProject 경로>` |
| `review_checks.py` | 검토 반영 수치: KM 16.2개월, 면적·업종 통제 +6.7%p, 양도 추정 1.1% | `miniProject`에서 `python review_checks.py` |

`spike_model_*.py`는 앞 스크립트의 코드를 이어 붙여 만들었다. 의존 패키지: pandas, numpy, scikit-learn, scipy, pyproj, shapely, lifelines.
