#!/usr/bin/env python3
import os
import csv
import numpy as np

os.environ["MPLCONFIGDIR"] = "/tmp/mpl"
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS = os.path.join(ROOT, "results")
PLOTS = os.path.join(RESULTS, "plots")
os.makedirs(PLOTS, exist_ok=True)

plt.rcParams.update({
    "font.family": "serif",
    "font.size": 10,
    "axes.titlesize": 11,
    "axes.labelsize": 10,
    "legend.fontsize": 8.5,
    "figure.dpi": 200,
    "axes.grid": True,
    "grid.alpha": 0.3,
    "grid.linestyle": "--",
})

# 1. Plot Graph Error Ratio & Edge Retention (Japan & T-Drive, k=2 and k=6)
def plot_graph_errors():
    fig, axes = plt.subplots(1, 3, figsize=(12.5, 3.6))

    # Panel A: Suppressed / All L1 Error Ratio at k=2 (Japan & T-Drive)
    for ds, ls, marker in [("japan", "-", "o"), ("tdrive", "--", "s")]:
        rows = list(csv.DictReader(open(os.path.join(RESULTS, f"participation_graph_error_{ds}.csv"))))
        for mode, color, label_m in [
            ("district_biased", "#c0392b", "district_biased"),
            ("uniform", "#2980b9", "uniform"),
        ]:
            rates = [0.8, 0.6, 0.4, 0.2]
            ratios = []
            for r in rates:
                sub = [x for x in rows if x["mode"] == mode and abs(float(x["rate"]) - r) < 1e-6]
                l1_all = np.mean([float(x["l1_all"]) for x in sub])
                l1_sup = np.mean([float(x["l1_suppressed"]) for x in sub])
                ratios.append(l1_sup / l1_all if l1_all > 0 else 1.0)
            axes[0].plot(
                rates,
                ratios,
                linestyle=ls,
                marker=marker,
                color=color,
                linewidth=1.8,
                label=f"{ds} ({label_m})",
            )
    axes[0].axhline(1.0, color="gray", linestyle=":", linewidth=1)
    axes[0].set_xlabel("Participation Rate")
    axes[0].set_ylabel("Error Ratio: L1(suppressed) / L1(all)")
    axes[0].set_title("(a) Targeted Graph Distortion (k=2)")
    axes[0].invert_xaxis()
    axes[0].legend(loc="upper right")

    # Panel B: Distinct Edges Retained on Japan at k=6 across modes
    rows_jk6 = list(csv.DictReader(open(os.path.join(RESULTS, "participation_graph_error_japan_k6.csv"))))
    rates_all = [1.0, 0.8, 0.6, 0.4, 0.2]
    for mode, color, marker in [
        ("uniform", "#2980b9", "o"),
        ("district_biased", "#c0392b", "s"),
        ("volume_biased", "#27ae60", "^"),
    ]:
        edges_list = []
        for r in rates_all:
            m_lookup = "uniform" if r == 1.0 else mode
            sub = [x for x in rows_jk6 if x["mode"] == m_lookup and abs(float(x["rate"]) - r) < 1e-6]
            edges_list.append(np.mean([float(x["edges"]) for x in sub]))
        axes[1].plot(rates_all, edges_list, marker=marker, color=color, linewidth=1.8, label=mode)
    axes[1].set_xlabel("Participation Rate")
    axes[1].set_ylabel("Active Edges in Global Graph")
    axes[1].set_title("(b) Edge Pruning at k=6 (Japan)")
    axes[1].invert_xaxis()
    axes[1].legend(loc="upper right")

    # Panel C: Suppressed L1 Error at k=6 (Japan & T-Drive)
    for ds, ls in [("japan_k6", "-"), ("tdrive_k6", "--")]:
        rows_k6 = list(csv.DictReader(open(os.path.join(RESULTS, f"participation_graph_error_{ds}.csv"))))
        ds_label = ds.replace("_k6", "")
        for mode, color, marker in [
            ("district_biased", "#c0392b", "s"),
            ("uniform", "#2980b9", "o"),
        ]:
            vals = []
            for r in rates_all:
                m_lookup = "uniform" if r == 1.0 else mode
                sub = [x for x in rows_k6 if x["mode"] == m_lookup and abs(float(x["rate"]) - r) < 1e-6]
                vals.append(np.mean([float(x["l1_suppressed"]) for x in sub]))
            axes[2].plot(
                rates_all,
                vals,
                linestyle=ls,
                marker=marker,
                color=color,
                linewidth=1.8,
                label=f"{ds_label} ({mode})",
            )
    axes[2].set_xlabel("Participation Rate")
    axes[2].set_ylabel("L1 Error on Suppressed Edges")
    axes[2].set_title("(c) Suppressed-Edge L1 Error (k=6)")
    axes[2].invert_xaxis()
    axes[2].legend(loc="upper left")

    plt.tight_layout()
    out_path = os.path.join(PLOTS, "fig1_graph_distortion.png")
    plt.savefig(out_path, bbox_inches="tight")
    plt.close()
    print("Saved", out_path)


# 2. Plot Routing Outcomes (Delivery Rate, Suppressed DR, Network Load, Per-User Budget)
def plot_routing_outcomes():
    fig, axes = plt.subplots(1, 3, figsize=(12.5, 3.6))

    j_rows = list(csv.DictReader(open(os.path.join(RESULTS, "participation_routing_summary_japan.csv"))))
    t_rows = list(csv.DictReader(open(os.path.join(RESULTS, "participation_routing_summary_tdrive.csv"))))

    # Panel A: Delivery Rate vs Rate (Japan & T-Drive, k=2)
    rates = [1.0, 0.8, 0.6, 0.4, 0.2]
    for ds_name, rows, ls in [("japan", j_rows, "-"), ("tdrive", t_rows, "--")]:
        for mode, color, marker in [
            ("uniform", "#2980b9", "o"),
            ("district_biased", "#c0392b", "s"),
        ]:
            drs = []
            for r in rates:
                m_lookup = "uniform" if r == 1.0 else mode
                sub = [
                    x
                    for x in rows
                    if int(x["k"]) == 2
                    and float(x["high_risk_p"]) == 0.0
                    and x["mode"] == m_lookup
                    and abs(float(x["rate"]) - r) < 1e-6
                ]
                drs.append(float(sub[0]["dr_mean"]) * 100.0)
            axes[0].plot(
                rates,
                drs,
                linestyle=ls,
                marker=marker,
                color=color,
                linewidth=1.8,
                label=f"{ds_name} ({mode})",
            )
    axes[0].set_xlabel("Participation Rate")
    axes[0].set_ylabel("Delivery Rate (%)")
    axes[0].set_title("(a) End-to-End Delivery Rate (k=2)")
    axes[0].invert_xaxis()
    axes[0].legend(loc="center right")

    # Panel B: Network Load Inflation vs Participation Rate on Japan (k=2 and k=6)
    for k_val, rates_k, ls, marker_u, marker_d in [
        (2, [1.0, 0.8, 0.6, 0.4, 0.2], "-", "o", "s"),
        (6, [1.0, 0.6, 0.2], "--", "^", "D"),
    ]:
        for mode, color, mkr in [
            ("uniform", "#2980b9", marker_u),
            ("district_biased", "#c0392b", marker_d),
        ]:
            nls = []
            for r in rates_k:
                m_lookup = "uniform" if r == 1.0 else mode
                sub = [
                    x
                    for x in j_rows
                    if int(x["k"]) == k_val
                    and float(x["high_risk_p"]) == 0.0
                    and x["mode"] == m_lookup
                    and abs(float(x["rate"]) - r) < 1e-6
                ]
                nls.append(float(sub[0]["net_load_mean"]) / 1e3)
            axes[1].plot(
                rates_k,
                nls,
                linestyle=ls,
                marker=mkr,
                color=color,
                linewidth=1.8,
                label=f"k={k_val} ({mode})",
            )
    axes[1].set_xlabel("Participation Rate")
    axes[1].set_ylabel("Network Load (×10³ transfers)")
    axes[1].set_title("(b) Gossip Inflation on Japan")
    axes[1].invert_xaxis()
    axes[1].legend(loc="lower right")

    # Panel C: Per-User Privacy Budget Impact (hrp=0.0 vs hrp=0.55) on Network Load
    categories = [
        "Japan\nUnif 1.0",
        "Japan\nBias 0.8",
        "Japan\nBias 0.6",
        "T-Drive\nUnif 1.0",
        "T-Drive\nBias 0.8",
        "T-Drive\nBias 0.6",
    ]
    specs = [
        (j_rows, "uniform", 1.0),
        (j_rows, "district_biased", 0.8),
        (j_rows, "district_biased", 0.6),
        (t_rows, "uniform", 1.0),
        (t_rows, "district_biased", 0.8),
        (t_rows, "district_biased", 0.6),
    ]
    nl_shared = []
    nl_peruser = []
    for rows, mode, r in specs:
        s0 = [
            x
            for x in rows
            if int(x["k"]) == 2
            and float(x["high_risk_p"]) == 0.0
            and x["mode"] == mode
            and abs(float(x["rate"]) - r) < 1e-6
        ][0]
        s1 = [
            x
            for x in rows
            if int(x["k"]) == 2
            and abs(float(x["high_risk_p"]) - 0.55) < 1e-6
            and x["mode"] == mode
            and abs(float(x["rate"]) - r) < 1e-6
        ][0]
        nl_shared.append(float(s0["net_load_mean"]) / 1e3)
        nl_peruser.append(float(s1["net_load_mean"]) / 1e3)

    x_idx = np.arange(len(categories))
    width = 0.36
    axes[2].bar(x_idx - width / 2, nl_shared, width, label="Shared p=0.65", color="#34495e")
    axes[2].bar(x_idx + width / 2, nl_peruser, width, label="Per-User high_risk_p=0.55", color="#e67e22")
    axes[2].set_xticks(x_idx)
    axes[2].set_xticklabels(categories, fontsize=8)
    axes[2].set_ylabel("Network Load (×10³ transfers)")
    axes[2].set_title("(c) Per-User Privacy Budget Overhead")
    axes[2].legend(loc="upper right")

    plt.tight_layout()
    out_path = os.path.join(PLOTS, "fig2_routing_and_budgets.png")
    plt.savefig(out_path, bbox_inches="tight")
    plt.close()
    print("Saved", out_path)


if __name__ == "__main__":
    plot_graph_errors()
    plot_routing_outcomes()
