"""Join the two sources and produce the results tables."""
import csv, os, sys, json
from collections import defaultdict
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import load

RES = os.path.join(load.ROOT, "results")
CUTOFF = 2024  # features use connections through this year, label looks at 2025-2026


def build_feeder_table():
    feeders = load.load_feeders()
    dg = load.load_dg()
    by_c = defaultdict(list)
    for p in dg:
        by_c[p["circuit"]].append(p)
    subs = load.load_substations()
    rows = []
    for f in feeders:
        ps = by_c.get(f["circuit"], [])
        pre = [p for p in ps if p["year"] <= CUTOFF]
        post = [p for p in ps if p["year"] > CUTOFF]
        s = subs.get(f["substation"], {})
        rows.append(dict(
            f,
            total_projects=len(ps), total_kw=sum(p["kw"] for p in ps),
            pre_projects=len(pre), pre_kw=sum(p["kw"] for p in pre),
            post_projects=len(post), post_kw=sum(p["kw"] for p in post),
            first_year=min((p["year"] for p in ps), default=None),
            sub_connected_mw=s.get("connected_mw"), sub_queued_mw=s.get("queued_mw"),
            sub_total_mw=s.get("total_mw"), sub_summer_cap=s.get("summer_cap"),
            sub_winter_cap=s.get("winter_cap"), sub_vprot=s.get("v_protection"),
            sub_dg_analysis=s.get("dg_analysis"),
            dg_substation_matches=int(all(p["substation"] == f["substation"] for p in ps)) if ps else None,
        ))
    return rows, dg, subs


def reconcile(rows, dg, subs):
    """Con Ed substation CONNECTED MW vs the sum of NYSERDA project kWac on that substation's feeders."""
    fc = {r["circuit"] for r in rows}
    agg = defaultdict(float)
    cnt = defaultdict(int)
    agg_l = defaultdict(float)
    for p in dg:
        agg[p["substation"]] += p["kw"] / 1000
        cnt[p["substation"]] += 1
        if p["circuit"] in fc:
            agg_l[p["substation"]] += p["kw"] / 1000
    out = []
    for s, v in subs.items():
        n = agg.get(s, 0.0)
        out.append(dict(substation=s, coned_connected_mw=round(v["connected_mw"], 2),
                        coned_queued_mw=round(v["queued_mw"], 2), nyserda_kwac_mw=round(n, 2),
                        nyserda_projects=cnt.get(s, 0),
                        nyserda_kwac_mw_listed_feeders=round(agg_l.get(s, 0.0), 2),
                        ratio=round(n / v["connected_mw"], 2) if v["connected_mw"] else None))
    return out


def spearman(x, y):
    from scipy.stats import spearmanr
    r = spearmanr(x, y)
    return float(r.statistic), float(r.pvalue)


def write_csv(path, rows):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def main():
    rows, dg, subs = build_feeder_table()
    os.makedirs(RES, exist_ok=True)
    write_csv(os.path.join(RES, "feeder_table.csv"), rows)
    rec = reconcile(rows, dg, subs)
    write_csv(os.path.join(RES, "substation_reconciliation.csv"), rec)
    S = {}
    S["feeders"] = len(rows)
    S["feeders_with_dg"] = sum(1 for r in rows if r["total_projects"] > 0)
    S["dg_projects_total_coned"] = len(dg)
    S["dg_projects_on_listed_feeders"] = sum(r["total_projects"] for r in rows)
    S["dg_mw_on_listed_feeders"] = round(sum(r["total_kw"] for r in rows) / 1000, 1)
    S["dg_mw_total_coned"] = round(sum(p["kw"] for p in dg) / 1000, 1)
    S["substation_name_mismatch_feeders"] = sum(1 for r in rows if r["dg_substation_matches"] == 0)
    hr = np.array([r["summer_headroom"] for r in rows], float)
    tk = np.array([r["total_kw"] for r in rows], float)
    S["spearman_summer_headroom_vs_total_kw"] = spearman(hr, tk)
    S["spearman_summer_headroom_vs_total_projects"] = spearman(hr, [r["total_projects"] for r in rows])
    rr = [r for r in rec if r["ratio"] is not None]
    S["recon_substations"] = len(rr)
    S["recon_total_coned_mw"] = round(sum(r["coned_connected_mw"] for r in rr), 1)
    S["recon_ratio_median"] = float(np.median([r["ratio"] for r in rr]))
    S["recon_ratio_min_max"] = (min(r["ratio"] for r in rr), max(r["ratio"] for r in rr))
    for kv in ("4", "13", "27"):
        g = [r for r in rows if str(r["kv"]) == kv]
        S[f"kv{kv}_feeders"] = len(g)
        S[f"kv{kv}_with_new_2025_26"] = sum(1 for r in g if r["post_projects"] > 0)
        S[f"kv{kv}_total_mw"] = round(sum(r["total_kw"] for r in g) / 1000, 1)
    nh = [r for r in rows if r["pre_projects"] == 0]
    S["no_history_feeders"] = len(nh)
    S["no_history_first_connection_2025_26"] = sum(1 for r in nh if r["post_projects"] > 0)
    S["sub_connected_mw_total"] = round(sum(v["connected_mw"] for v in subs.values()), 1)
    S["sub_queued_mw_total"] = round(sum(v["queued_mw"] for v in subs.values()), 1)
    S["recon_within_25pct"] = sum(1 for r in rr if r["coned_connected_mw"] and 0.75 <= r["ratio"] <= 1.25)
    S["recon_all_projects_mw"] = round(sum(r["nyserda_kwac_mw"] for r in rr), 1)
    json.dump(S, open(os.path.join(RES, "summary.json"), "w"), indent=1)
    for k, v in S.items():
        print(k, v)


if __name__ == "__main__":
    main()
