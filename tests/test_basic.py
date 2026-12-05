import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import numpy as np
import load, analyze, model


def test_norm_sub_variants_match():
    assert load.norm_sub("Bensonhurst No. 2") == load.norm_sub("BENSONHURST NO.2") == "BENSONHURST NO.2"
    assert load.norm_sub(" fox  hills ") == "FOX HILLS"
    assert load.norm_sub(None) == ""


def test_norm_circuit():
    assert load.norm_circuit(" 7b 07 ") == "7B07"


def test_reconcile_sums_by_substation():
    rows = [dict(circuit="A")]
    dg = [dict(substation="S1", circuit="A", kw=1000.0), dict(substation="S1", circuit="B", kw=500.0),
          dict(substation="S2", circuit="A", kw=2000.0)]
    subs = {"S1": dict(connected_mw=3.0, queued_mw=10.0), "S2": dict(connected_mw=0.0, queued_mw=1.0)}
    out = {r["substation"]: r for r in analyze.reconcile(rows, dg, subs)}
    assert out["S1"]["nyserda_kwac_mw"] == 1.5
    assert out["S1"]["nyserda_kwac_mw_listed_feeders"] == 1.0
    assert out["S1"]["ratio"] == 0.5
    assert out["S2"]["ratio"] is None


def test_labels():
    rows = [dict(post_projects=0, post_kw=0), dict(post_projects=2, post_kw=10), dict(post_projects=1, post_kw=1)]
    assert list(model.labels(rows, "any_new")) == [0, 1, 1]
    assert list(model.labels(rows, "high_kw")) == [0, 1, 0]


def test_matrix_log_and_blank():
    rows = [dict(a=3, b=None)]
    X = model.matrix(rows, ["a", "b"], log_cols=("a",))
    assert np.isclose(X[0][0], np.log1p(3)) and X[0][1] == 0.0


def test_group_cv_never_splits_substation():
    from sklearn.model_selection import GroupKFold
    g = np.array(["a"] * 5 + ["b"] * 5 + ["c"] * 5 + ["d"] * 5 + ["e"] * 5)
    for tr, te in GroupKFold(n_splits=5).split(np.zeros(25), groups=g):
        assert not set(g[tr]) & set(g[te])
