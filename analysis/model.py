"""서비스 모델: 업종·자치구·log면적·층·가맹 로지스틱 회귀, 시간 분할, 부트스트랩 CI, 3분위 등급."""
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

CAT = ["업종", "gu"]
NUM = ["log_area", "floor", "franchise"]
TRAIN_START, TEST_START = "2021-04-01", "2024-01-01"


def make_pipeline_model(cat=CAT):
    ct = ColumnTransformer([
        ("c", make_pipeline(SimpleImputer(strategy="constant", fill_value="없음"),
                            OneHotEncoder(handle_unknown="ignore", sparse_output=False)), cat),
        ("n", make_pipeline(SimpleImputer(strategy="median"), StandardScaler()), NUM)])
    return make_pipeline(ct, LogisticRegression(max_iter=3000))


def split(d: pd.DataFrame, cutoff: pd.Timestamp):
    """학습 2021-04~2023, 테스트 2024. 2년 관측이 끝난 개업(cutoff-2년 이하)만 사용."""
    d = d[(d["open"] >= TRAIN_START) & (d["open"] <= cutoff - pd.DateOffset(years=2))]
    return d[d["open"] < TEST_START], d[d["open"] >= TEST_START]


def fit_evaluate(tr, te, n_boot: int = 500, seed: int = 0, cat=CAT) -> dict:
    X = list(cat) + NUM
    m = make_pipeline_model(cat).fit(tr[X], tr["y"])
    pt, pr = m.predict_proba(te[X])[:, 1], m.predict_proba(tr[X])[:, 1]
    cuts = np.quantile(pr, [1 / 3, 2 / 3])  # 학습 구간 예측값 3분위
    grade = np.digitize(pt, cuts)
    y = te["y"].values
    rng = np.random.default_rng(seed)
    aucs = []
    for _ in range(n_boot):
        b = rng.integers(0, len(te), len(te))
        aucs.append(roc_auc_score(y[b], pt[b]))
    return {"model": m, "cuts": cuts, "n_train": len(tr), "n_test": len(te),
            "rate_train": tr["y"].mean(), "rate_test": y.mean(),
            "auc": roc_auc_score(y, pt), "ci": tuple(np.quantile(aucs, [.025, .975])),
            "grade_rate": [y[grade == i].mean() for i in range(3)],
            "grade_n": [int((grade == i).sum()) for i in range(3)]}


def prepare(d: pd.DataFrame) -> pd.DataFrame:
    d = d.copy()
    d["log_area"] = np.log1p(d["area"])
    d["y"] = ((d["closed"]) & (d["days"] <= 730)).astype(int)
    return d
