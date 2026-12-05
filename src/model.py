"""Which feeders get new DG connections in 2025-2026?

Label: feeder has at least one NYSERDA-listed interconnection dated 2025 or 2026.
Feature sets:
  history  : connections through 2024 on the feeder (count, kW)
  grid     : Con Edison feeder and substation fields only (headroom, voltage, ratings, queue)
  both     : history + grid
Validation: 5-fold GroupKFold by substation, so a substation is never in train and test together.
"""
import os, sys, json
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import analyze, load
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score, average_precision_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

HISTORY = ["pre_projects", "pre_kw"]
GRID = ["summer_headroom", "winter_headroom", "kv", "xfmr_mw", "subst_peak", "segments",
        "sub_connected_mw", "sub_queued_mw", "sub_summer_cap", "sub_winter_cap"]


def matrix(rows, cols, log_cols=()):
    X = []
    for r in rows:
        v = []
        for c in cols:
            x = float(r[c]) if r[c] not in (None, "") else 0.0
            if c in log_cols:
                x = np.log1p(max(x, 0))
            v.append(x)
        X.append(v)
    return np.array(X)


LOGC = ("pre_projects", "pre_kw", "segments", "sub_queued_mw", "sub_connected_mw")


def labels(rows, task):
    if task == "any_new":
        return np.array([1 if r["post_projects"] > 0 else 0 for r in rows])
    med = float(np.median([r["post_kw"] for r in rows]))
    return np.array([1 if r["post_kw"] > med else 0 for r in rows])


def cv_auc(rows, cols, make_model, task="any_new", seed=0):
    X = matrix(rows, cols, log_cols=LOGC)
    y = labels(rows, task)
    g = np.array([r["substation"] for r in rows])
    oof = np.zeros(len(y))
    for tr, te in GroupKFold(n_splits=5).split(X, y, g):
        m = make_model()
        m.fit(X[tr], y[tr])
        oof[te] = m.predict_proba(X[te])[:, 1]
    return roc_auc_score(y, oof), average_precision_score(y, oof), y.mean()


def boot_ci(rows, cols, make_model, task="any_new", n=200, seed=1):
    """Bootstrap CI on the pooled out-of-fold AUC by resampling feeders."""
    X = matrix(rows, cols, log_cols=LOGC)
    y = labels(rows, task)
    g = np.array([r["substation"] for r in rows])
    oof = np.zeros(len(y))
    for tr, te in GroupKFold(n_splits=5).split(X, y, g):
        m = make_model(); m.fit(X[tr], y[tr]); oof[te] = m.predict_proba(X[te])[:, 1]
    rng = np.random.default_rng(seed)
    a = []
    for _ in range(n):
        i = rng.integers(0, len(y), len(y))
        if y[i].min() == y[i].max():
            continue
        a.append(roc_auc_score(y[i], oof[i]))
    return float(np.percentile(a, 2.5)), float(np.percentile(a, 97.5))


def main():
    rows, _, _ = analyze.build_feeder_table()
    lr = lambda: make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000, C=1.0))
    gb = lambda: GradientBoostingClassifier(n_estimators=150, max_depth=2, learning_rate=0.05, random_state=0)
    k4 = [r for r in rows if str(r["kv"]) == "4"]
    tasks = [
        ("A. any new connection 2025-26, all 1,023 feeders", rows, "any_new",
         [("kv only", ["kv"]), ("history only", HISTORY), ("grid fields only", GRID),
          ("history + grid", HISTORY + GRID), ("headroom only", ["summer_headroom"])]),
        ("B. above-median new kW 2025-26, 735 four-kV feeders", k4, "high_kw",
         [("history only", HISTORY), ("grid fields only (no voltage)", [c for c in GRID if c != "kv"]),
          ("history + grid", HISTORY + [c for c in GRID if c != "kv"]), ("headroom only", ["summer_headroom"])]),
    ]
    out = []
    for tname, rs, task, sets in tasks:
        for name, cols in sets:
            for mname, mk in [("logistic", lr), ("gbm", gb)]:
                auc, ap, base = cv_auc(rs, cols, mk, task)
                lo, hi = boot_ci(rs, cols, mk, task)
                out.append(dict(task=tname, features=name, model=mname, auc=round(auc, 3), ci_lo=round(lo, 3),
                                ci_hi=round(hi, 3), avg_precision=round(ap, 3), base_rate=round(float(base), 3)))
                print(out[-1])
    analyze.write_csv(os.path.join(analyze.RES, "model_cv.csv"), out)
    return out


if __name__ == "__main__":
    main()
