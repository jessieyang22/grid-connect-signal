import os, sys, csv
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
sys.path.insert(0, os.path.dirname(__file__))
import analyze

NAVY, GRAY, ORANGE = "#1f3a5f", "#9aa5b1", "#d9822b"


def main():
    rows, dg, subs = analyze.build_feeder_table()
    rec = [r for r in analyze.reconcile(rows, dg, subs) if r["ratio"] is not None and r["coned_connected_mw"] > 0]
    fig, ax = plt.subplots(figsize=(6, 5))
    x = [r["coned_connected_mw"] for r in rec]
    y = [r["nyserda_kwac_mw"] for r in rec]
    ax.scatter(x, y, color=NAVY, s=28)
    m = max(x + y) * 1.05
    ax.plot([0, m], [0, m], color=GRAY, lw=1)
    for r in rec:
        if r["substation"] in ("JAMAICA", "WAINWRIGHT", "WILLOWBROOK", "FRESH KILLS"):
            ax.annotate(r["substation"].title(), (r["coned_connected_mw"], r["nyserda_kwac_mw"]), fontsize=8,
                        xytext=(4, -10), textcoords="offset points")
    ax.set_xlabel("Con Edison substation CONNECTED DG (MW)")
    ax.set_ylabel("Sum of NYSERDA project kWac at substation (MW)")
    ax.set_title("Two public sources agree on connected DG, 29 substations")
    fig.tight_layout(); fig.savefig(os.path.join(analyze.RES, "reconciliation.png"), dpi=150)

    fig, ax = plt.subplots(figsize=(6, 4))
    for kv, c in (("4", NAVY), ("13", ORANGE), ("27", GRAY)):
        g = [r for r in rows if str(r["kv"]) == kv]
        share = sum(1 for r in g if r["post_projects"] > 0) / len(g)
        ax.bar(kv + " kV\n(n=%d)" % len(g), share * 100, color=c)
        ax.text(kv + " kV\n(n=%d)" % len(g), share * 100 + 1, f"{share*100:.0f}%", ha="center")
    ax.set_ylabel("% of feeders with a new connection, 2025-26")
    ax.set_ylim(0, 100)
    ax.set_title("New DG connections sit on the 4 kV feeders")
    fig.tight_layout(); fig.savefig(os.path.join(analyze.RES, "voltage_class.png"), dpi=150)


if __name__ == "__main__":
    main()
