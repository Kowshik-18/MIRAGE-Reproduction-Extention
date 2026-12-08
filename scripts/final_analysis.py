#!/usr/bin/env python3
"""
final_analysis.py - Team-5 MIRAGE participation study, milestone 5.

Reads the CSVs in results/ and writes:
  results/analysis/*.csv   statistics tables used in the final report
  results/plots/figA..D    the four report figures

Inputs (all already in results/):
  participation_routing_detailed_<ds>.csv   one row per Cadence run (Oct sweeps)
  nov15_new_runs.csv                        extra runs: ablation, replicates, k=6 seed 3
  Watched districts = the five districts most users call home (per trace and k), the same
  sets that analyze_all.py scores and participation_measure_test.go suppresses.
  participation_graph_error_<ds>[_k4|_k6].csv  setup-phase graph error (go test)

Usage:  python3 scripts/final_analysis.py
Needs:  pandas, numpy, scipy, matplotlib
"""
import os
import re

import numpy as np
import pandas as pd
from scipy import stats

os.environ.setdefault("MPLCONFIGDIR", "/tmp/mpl")
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(ROOT, "results")
OUT = os.path.join(RES, "analysis")
PLOTS = os.path.join(RES, "plots")
os.makedirs(OUT, exist_ok=True)
os.makedirs(PLOTS, exist_ok=True)

DATASETS = ["japan", "tdrive"]
LABEL = {"japan": "japan (500 walkers)", "tdrive": "tdrive (454 taxis)"}
MODES = ["uniform", "district_biased", "volume_biased"]
# Reference categorical palette, slots 1-3 (validated all-pairs), plus a marker per mode
COLOR = {"uniform": "#2a78d6", "district_biased": "#eb6834", "volume_biased": "#1baf7a"}
MARK = {"uniform": "o", "district_biased": "s", "volume_biased": "^"}
NICE = {"uniform": "uniform", "district_biased": "district-biased", "volume_biased": "volume-biased"}
INK, INK2, GRID = "#0b0b0b", "#52514e", "#e6e5e0"
PAT = re.compile(r"k=(\d+) rate=([\d.]+) mode=(\w+) strength=[\d.]+ seed=(\d+) hrp=([\d.]+)")

plt.rcParams.update({
    "font.size": 10, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2,
    "ytick.color": INK2, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
    "axes.spines.top": False, "axes.spines.right": False, "legend.frameon": False,
    "figure.dpi": 150, "savefig.bbox": "tight",
})


def parse(name):
    m = PAT.search(name)
    if not m:
        return None
    return dict(k=int(m[1]), rate=float(m[2]), mode=m[3], seed=int(m[4]), hrp=float(m[5]))


def load_runs():
    rows = []
    for ds in DATASETS:
        det = pd.read_csv(os.path.join(RES, f"participation_routing_detailed_{ds}.csv"))
        for _, r in det.iterrows():
            p = parse(r.experiment_name)
            if p:
                rows.append({**r.to_dict(), **p, "dataset": ds, "attack": "noise", "replicate": False})
    new_path = os.path.join(RES, "nov15_new_runs.csv")
    if os.path.exists(new_path):
        for _, r in pd.read_csv(new_path).iterrows():
            p = parse(r.experiment_name)
            rows.append({**r.to_dict(), **p,
                         "attack": "none" if "attack=none" in r.experiment_name else "noise",
                         "replicate": ("rep" in r.experiment_name) or ("check" in r.experiment_name)})
    df = pd.DataFrame(rows)
    # District-biased runs must suppress the same watched districts the analysis scores.
    # japan k=2 seeds 42-44 ran with the default districts 0-4, and four Nov 15 runs did too
    # (rerun as "nov15b"), so both sets are left out.
    wrong = (df["mode"] == "district_biased") & (
        ((df.dataset == "japan") & (df.k == 2) & (df.seed >= 42))
        | (df.get("suppressed_districts_ok", 1).fillna(1) == 0))
    df = df[~wrong].copy()
    df["dr"] = df.throughput * 100
    df["load_k"] = df.net_load / 1000
    return df


def welch(a, b):
    return stats.ttest_ind(a, b, equal_var=False).pvalue if len(a) > 1 and len(b) > 1 else np.nan


# ---------------------------------------------------------------- tables
def table_routing(df):
    """Delivery and load per (dataset, k, mode, rate), plus 1.0 vs 0.2 tests."""
    main = df[(df.attack == "noise") & (df.hrp == 0) & (~df.replicate)]
    g = (main.groupby(["dataset", "k", "mode", "rate"])
         .agg(runs=("dr", "size"), dr_mean=("dr", "mean"), dr_sd=("dr", "std"),
              load_k_mean=("load_k", "mean"), load_k_sd=("load_k", "std"),
              suppressed_dr=("suppressed_dr", "mean"), other_dr=("other_dr", "mean"))
         .reset_index())
    g[["suppressed_dr", "other_dr"]] *= 100
    g.round(3).to_csv(os.path.join(OUT, "routing_by_cell.csv"), index=False)

    tests = []
    for ds in DATASETS:
        for k in (2, 6):
            sub = main[(main.dataset == ds) & (main.k == k)]
            full = sub[sub.rate == 1.0]
            for m in MODES:
                low = sub[(sub["mode"] == m) & (sub.rate == 0.2)]
                both = pd.concat([full, sub[sub["mode"] == m]]).drop_duplicates("experiment_name")
                slope = stats.linregress(both.rate, both.dr)
                tests.append(dict(dataset=ds, k=k, mode=m, n_full=len(full), n_low=len(low),
                                  dr_full=full.dr.mean(), dr_020=low.dr.mean(),
                                  dr_change_pt=low.dr.mean() - full.dr.mean(), dr_p=welch(low.dr, full.dr),
                                  load_full_k=full.load_k.mean(), load_020_k=low.load_k.mean(),
                                  load_change_pct=(low.load_k.mean() / full.load_k.mean() - 1) * 100,
                                  load_p=welch(low.load_k, full.load_k),
                                  dr_slope_per_unit_rate=slope.slope, slope_p=slope.pvalue))
    t = pd.DataFrame(tests)
    t.round(4).to_csv(os.path.join(OUT, "participation_tests.csv"), index=False)
    return g, t


def table_replicates(df):
    rep = df[(df.attack == "noise") & (df.k == 2) & (df.rate == 1.0) & (df.hrp == 0)]
    out = (rep.groupby("dataset")
           .agg(runs=("dr", "size"), dr_mean=("dr", "mean"), dr_sd=("dr", "std"),
                dr_min=("dr", "min"), dr_max=("dr", "max"),
                load_cv_pct=("net_load", lambda x: x.std() / x.mean() * 100))
           .reset_index())
    out.round(3).to_csv(os.path.join(OUT, "run_to_run_noise.csv"), index=False)
    return out


def table_ablation(df):
    sub = df[(df.k == 2) & (df["mode"] == "uniform") & (df.hrp == 0) & (~df.replicate) & (df.seed.isin([1, 2, 3]))]
    rows = []
    for ds in DATASETS:
        for att in ("noise", "none"):
            s = sub[(sub.dataset == ds) & (sub.attack == att)]
            a, b = s[s.rate == 1.0], s[s.rate == 0.2]
            rows.append(dict(dataset=ds, central_noise="on (sigma=0.01)" if att == "noise" else "off",
                             runs=f"{len(a)}+{len(b)}", dr_full=a.dr.mean(), dr_020=b.dr.mean(),
                             dr_change_pt=b.dr.mean() - a.dr.mean(), p=welch(b.dr, a.dr),
                             load_full_k=a.load_k.mean(), load_020_k=b.load_k.mean()))
    t = pd.DataFrame(rows)
    t.round(4).to_csv(os.path.join(OUT, "noise_ablation.csv"), index=False)
    return t


def table_privacy(df):
    main = df[(df.attack == "noise") & (df.k == 2) & (~df.replicate)]
    pairs = []
    for _, r in main[main.hrp == 0.55].iterrows():
        b = main[(main.hrp == 0) & (main.dataset == r.dataset) & (main["mode"] == r["mode"])
                 & (main.rate == r.rate) & (main.seed == r.seed)]
        if len(b) != 1:
            continue
        b = b.iloc[0]
        pairs.append(dict(dataset=r.dataset, mode=r["mode"], rate=r.rate, seed=r.seed,
                          load_change_pct=(r.net_load / b.net_load - 1) * 100,
                          dr_change_pt=r.dr - b.dr,
                          high_risk_dr_change_pt=(r.high_risk_dr - b.high_risk_dr) * 100,
                          latency_change_h=r.lat_hours - b.lat_hours))
    p = pd.DataFrame(pairs)
    p.round(4).to_csv(os.path.join(OUT, "privacy_budget_pairs.csv"), index=False)
    summ = []
    for ds in DATASETS:
        s = p[p.dataset == ds]
        summ.append(dict(dataset=ds, pairs=len(s),
                         load_change_pct=s.load_change_pct.mean(), load_min=s.load_change_pct.min(),
                         load_max=s.load_change_pct.max(), load_p=stats.ttest_1samp(s.load_change_pct, 0).pvalue,
                         dr_change_pt=s.dr_change_pt.mean(), dr_p=stats.ttest_1samp(s.dr_change_pt, 0).pvalue,
                         high_risk_dr_change_pt=s.high_risk_dr_change_pt.mean(),
                         hr_p=stats.ttest_1samp(s.high_risk_dr_change_pt, 0).pvalue))
    t = pd.DataFrame(summ)
    t.round(6).to_csv(os.path.join(OUT, "privacy_budget_summary.csv"), index=False)
    return p, t


def table_graph():
    rows = []
    for ds in DATASETS:
        for suf, k in (("", 2), ("_k4", 4), ("_k6", 6)):
            g = pd.read_csv(os.path.join(RES, f"participation_graph_error_{ds}{suf}.csv"))
            a = (g.groupby(["mode", "rate"])
                 .agg(edges=("edges", "mean"), l1_all=("l1_all", "mean"), l1_suppressed=("l1_suppressed", "mean"),
                      high_risk_optin=("high_risk_optin", "mean"), high_risk_total=("high_risk_total", "mean"),
                      reporting=("reporting_nodes", "mean"))
                 .reset_index())
            a["targeted_ratio"] = a.l1_suppressed / a.l1_all
            a["high_risk_share"] = a.high_risk_optin / a.high_risk_total
            a.insert(0, "k", k)
            a.insert(0, "dataset", ds)
            rows.append(a)
    t = pd.concat(rows)
    t.round(5).to_csv(os.path.join(OUT, "graph_error_by_cell.csv"), index=False)
    return t


# ---------------------------------------------------------------- figures
def fig_graph(gt):
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.4), sharey=True)
    for ax, ds in zip(axes, DATASETS):
        for m in MODES:
            s = gt[(gt.dataset == ds) & (gt.k == 2) & (gt["mode"] == m) & (gt.rate < 1)].sort_values("rate")
            ax.plot(s.rate * 100, s.targeted_ratio, color=COLOR[m], marker=MARK[m], lw=2, ms=7,
                    markeredgecolor="white", markeredgewidth=1.5, label=NICE[m])
        ax.axhline(1, color=INK2, lw=1, ls="--")
        ax.set_title(LABEL[ds], color=INK, fontsize=10, loc="left")
        ax.set_xlabel("Users who share their map (%)")
        ax.set_xticks([20, 40, 60, 80])
        ax.invert_xaxis()
    axes[0].set_ylabel("Map error in watched districts\n÷ map error citywide")
    axes[0].legend(loc="upper right")
    fig.suptitle("Fig. A  District-biased opt-in concentrates map error in watched districts (k = 2)",
                 x=0.0, y=1.04, ha="left", fontsize=11, color=INK)
    fig.savefig(os.path.join(PLOTS, "figA_targeted_map_error.png"))
    plt.close(fig)


def fig_routing(cells):
    fig, axes = plt.subplots(2, 2, figsize=(9, 6.2), sharex=True)
    for col, ds in enumerate(DATASETS):
        for row, (metric, sd, ylab) in enumerate((("dr_mean", "dr_sd", "Messages delivered (%)"),
                                                   ("load_k_mean", "load_k_sd", "Network load (k transfers)"))):
            ax = axes[row, col]
            for k, ls in ((2, "-"), (6, ":")):
                full = cells[(cells.dataset == ds) & (cells.k == k) & (cells.rate == 1.0)]
                for m in MODES:
                    s = pd.concat([full, cells[(cells.dataset == ds) & (cells.k == k) & (cells["mode"] == m)]])
                    s = s.drop_duplicates(["rate"]).sort_values("rate")
                    ax.errorbar(s.rate * 100, s[metric], yerr=s[sd], color=COLOR[m], marker=MARK[m], ls=ls,
                                lw=2, ms=6, capsize=2, markeredgecolor="white", markeredgewidth=1,
                                label=f"{NICE[m]}, k={k}")
            if row == 0:
                ax.set_title(LABEL[ds], color=INK, fontsize=10, loc="left")
            if col == 0:
                ax.set_ylabel(ylab)
            if row == 1:
                ax.set_xlabel("Users who share their map (%)")
            ax.set_xticks([20, 40, 60, 80, 100])
            ax.invert_xaxis()
    h, l = axes[0, 0].get_legend_handles_labels()
    fig.legend(h, l, loc="lower center", ncol=3, bbox_to_anchor=(0.5, -0.06))
    fig.suptitle("Fig. B  Lower participation does not lower delivery; on japan it raises delivery and load "
                 "(solid k=2, dotted k=6; bars = 1 SD)", x=0.0, ha="left", fontsize=11, color=INK)
    fig.savefig(os.path.join(PLOTS, "figB_delivery_and_load.png"))
    plt.close(fig)


def fig_ablation(df):
    sub = df[(df.k == 2) & (df["mode"] == "uniform") & (df.hrp == 0) & (~df.replicate) & (df.seed.isin([1, 2, 3]))]
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.4), sharey=True)
    cols = {"noise": "#2a78d6", "none": "#eb6834"}
    names = {"noise": "central noise on (published setting)", "none": "central noise off"}
    for ax, ds in zip(axes, DATASETS):
        x = np.arange(2)
        for i, att in enumerate(("noise", "none")):
            vals = [sub[(sub.dataset == ds) & (sub.attack == att) & (sub.rate == r)].dr for r in (1.0, 0.2)]
            means = [v.mean() for v in vals]
            sds = [v.std() for v in vals]
            pos = x + (i - 0.5) * 0.36
            ax.bar(pos, means, width=0.34, color=cols[att], yerr=sds, capsize=3, label=names[att],
                   edgecolor="white", linewidth=2)
            for px, mv, sd in zip(pos, means, sds):
                ax.text(px, mv + sd + 0.8, f"{mv:.1f}", ha="center", fontsize=9, color=INK)
        ax.set_xticks(x, ["100% share", "20% share"])
        ax.set_title(LABEL[ds], color=INK, fontsize=10, loc="left")
        ax.set_ylim(0, 48)
    axes[0].set_ylabel("Messages delivered (%)")
    h, l = axes[0].get_legend_handles_labels()
    fig.legend(h, l, loc="lower center", ncol=2, bbox_to_anchor=(0.5, -0.08))
    fig.suptitle("Fig. C  Turning off central noise removes the participation effect (k = 2, uniform, 3 seeds)",
                 x=0.0, y=1.04, ha="left", fontsize=11, color=INK)
    fig.savefig(os.path.join(PLOTS, "figC_noise_ablation.png"))
    plt.close(fig)


def fig_privacy(pairs):
    fig, axes = plt.subplots(1, 3, figsize=(9, 3.2))
    metrics = (("load_change_pct", "Network load change (%)"),
               ("dr_change_pt", "Delivery change (pt), all msgs"),
               ("high_risk_dr_change_pt", "Delivery change (pt),\nmsgs to high-risk users"))
    for ax, (mcol, lab) in zip(axes, metrics):
        for i, ds in enumerate(DATASETS):
            v = pairs[pairs.dataset == ds][mcol]
            jitter = np.linspace(-0.12, 0.12, len(v))
            ax.scatter(i + jitter, v, s=28, color=["#2a78d6", "#eb6834"][i], edgecolor="white", linewidth=1, zorder=3)
            ax.hlines(v.mean(), i - 0.25, i + 0.25, color=INK, lw=2, zorder=4)
            ax.text(i + 0.28, v.mean(), f"{v.mean():+.1f}", va="center", fontsize=9, color=INK)
        ax.axhline(0, color=INK2, lw=1)
        ax.set_xticks([0, 1], ["japan", "tdrive"])
        ax.set_xlim(-0.5, 1.7)
        ax.set_title(lab, fontsize=9.5, color=INK, loc="left")
    fig.suptitle("Fig. D  Stricter privacy for high-risk users (p 0.65 → 0.55): paired runs, same mode/rate/seed",
                 x=0.0, ha="left", fontsize=11, color=INK)
    fig.tight_layout()
    fig.savefig(os.path.join(PLOTS, "figD_per_user_privacy.png"))
    plt.close(fig)


def main():
    df = load_runs()
    cells, tests = table_routing(df)
    reps = table_replicates(df)
    abl = table_ablation(df)
    pairs, priv = table_privacy(df)
    gt = table_graph()
    fig_graph(gt)
    fig_routing(cells)
    fig_ablation(df)
    fig_privacy(pairs)
    pd.set_option("display.width", 200)
    print("== participation tests (rate 1.0 vs 0.2) ==\n", tests.round(3).to_string(index=False))
    print("\n== run-to-run noise at rate 1.0 ==\n", reps.round(2).to_string(index=False))
    print("\n== central-noise ablation ==\n", abl.round(3).to_string(index=False))
    print("\n== per-user privacy budget (paired) ==\n", priv.round(4).to_string(index=False))
    print(f"\nTables -> {OUT}\nFigures -> {PLOTS}")


if __name__ == "__main__":
    main()
