#!/usr/bin/env python3
import os
import csv
import json
import sqlite3
import collections
import re
import numpy as np

os.environ["MPLCONFIGDIR"] = "/tmp/mpl"
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CADENCE = os.path.join(ROOT, "cadence")
RESULTS = os.path.join(ROOT, "results")
PLOTS = os.path.join(RESULTS, "plots")
os.makedirs(PLOTS, exist_ok=True)


def analyze_dataset(ds, start_t, end_t, suppressed_k2, suppressed_k6):
    db_path = os.path.join(CADENCE, "db", f"{ds}.db")
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    # Export raw results_dbs
    cols = [d[0] for d in cur.execute("SELECT * FROM results_dbs LIMIT 1").description]
    raw_rows = cur.execute("SELECT * FROM results_dbs").fetchall()
    with open(os.path.join(RESULTS, f"routing_results_{ds}.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        w.writerows(raw_rows)

    # Compute node -> top districts from PMGDataMap (10% to 20% window)
    t1 = start_t + (end_t - start_t) * 0.10
    t2 = start_t + (end_t - start_t) * 0.20
    districts = cur.execute(
        "SELECT district_id, x, y, z FROM districts WHERE dataset_name=?", (ds,)
    ).fetchall()
    ev_rows = cur.execute(
        "SELECT node, x, y, z, time FROM events WHERE dataset_name=? AND time>=? AND time<=? ORDER BY time",
        (ds, start_t, end_t),
    ).fetchall()
    node_ctr = collections.defaultdict(collections.Counter)
    for node, x, y, z, t in ev_rows:
        if t1 < t <= t2:
            best_d, best_dist = -1, 1e30
            for d_id, dx, dy, dz in districts:
                dist = (x - dx) ** 2 + (y - dy) ** 2 + (z - dz) ** 2
                if dist < best_dist:
                    best_dist = dist
                    best_d = d_id
            node_ctr[node][best_d] += 1

    node_home = {}
    node_top2 = {}
    node_top6 = {}
    for node, ctr in node_ctr.items():
        node_home[node] = ctr.most_common(1)[0][0]
        node_top2[node] = [d for d, _ in ctr.most_common(2)]
        node_top6[node] = [d for d, _ in ctr.most_common(6)]

    sup2_set = set(suppressed_k2)
    sup6_set = set(suppressed_k6)
    hr_nodes_k2 = {n for n, tops in node_top2.items() if any(d in sup2_set for d in tops)}
    sh_nodes_k2 = {n for n, d in node_home.items() if d in sup2_set}
    hr_nodes_k6 = {n for n, tops in node_top6.items() if any(d in sup6_set for d in tops)}
    sh_nodes_k6 = {n for n, d in node_home.items() if d in sup6_set}

    msg_file = os.path.join(CADENCE, "message_files", f"messages_{ds}_type_3.json")
    msgs_dict = json.load(open(msg_file))
    all_msgs = [m for mlist in msgs_dict.values() for m in mlist if m]
    total_msgs = len(all_msgs)

    hr_msgs_k2 = sum(1 for m in all_msgs if int(m["destination"]) in hr_nodes_k2)
    sh_msgs_k2 = sum(1 for m in all_msgs if int(m["destination"]) in sh_nodes_k2)
    oth_msgs_k2 = total_msgs - sh_msgs_k2

    hr_msgs_k6 = sum(1 for m in all_msgs if int(m["destination"]) in hr_nodes_k6)
    sh_msgs_k6 = sum(1 for m in all_msgs if int(m["destination"]) in sh_nodes_k6)
    oth_msgs_k6 = total_msgs - sh_msgs_k6

    print(f"\n==================== {ds.upper()} ====================")
    print(f"Total messages: {total_msgs}")
    print(f"k=2: High-risk nodes={len(hr_nodes_k2)}/{len(node_ctr)}, HR msgs={hr_msgs_k2}, Suppressed-home msgs={sh_msgs_k2}")
    print(f"k=6: High-risk nodes={len(hr_nodes_k6)}/{len(node_ctr)}, HR msgs={hr_msgs_k6}, Suppressed-home msgs={sh_msgs_k6}")

    # Group experiments
    res_rows = cur.execute(
        "SELECT experiment_name, throughput, net_load, lat_sec, lat_hop, average_load, peak_load, max_buf, num_messages FROM results_dbs"
    ).fetchall()

    detailed = []
    grouped = collections.defaultdict(list)

    for exp, tp, nl, ls, lh, al, pl, mb, nm in res_rows:
        deliv = cur.execute(
            "SELECT DISTINCT message_id, destination FROM delivered_message_dbs WHERE experiment_name=?",
            (exp,),
        ).fetchall()
        is_k6 = "k=6" in exp and "rate=" in exp
        hr_nodes = hr_nodes_k6 if is_k6 else hr_nodes_k2
        sh_nodes = sh_nodes_k6 if is_k6 else sh_nodes_k2
        hr_m = hr_msgs_k6 if is_k6 else hr_msgs_k2
        sh_m = sh_msgs_k6 if is_k6 else sh_msgs_k2
        ot_m = oth_msgs_k6 if is_k6 else oth_msgs_k2

        hr_del = sum(1 for _, d in deliv if int(d) in hr_nodes)
        sh_del = sum(1 for _, d in deliv if int(d) in sh_nodes)
        ot_del = len(deliv) - sh_del

        hr_dr = hr_del / hr_m if hr_m else 0.0
        sh_dr = sh_del / sh_m if sh_m else 0.0
        ot_dr = ot_del / ot_m if ot_m else 0.0

        rec = {
            "experiment_name": exp,
            "throughput": tp,
            "suppressed_dr": sh_dr,
            "other_dr": ot_dr,
            "high_risk_dr": hr_dr,
            "net_load": nl,
            "lat_sec": ls,
            "lat_hours": ls / 3600.0,
            "lat_hop": lh,
            "average_load": al,
            "peak_load": pl,
            "max_buf": mb,
            "num_messages": nm,
        }
        detailed.append(rec)

        # Parse sweep key if applicable
        m = re.search(
            r"p=([0-9.]+)\s+k=(\d+)\s+rate=([0-9.]+)\s+mode=(\w+)\s+strength=([0-9.]+)\s+seed=(\d+)\s+hrp=([0-9.]+)",
            exp,
        )
        if m:
            p_val, k_val, rate_val, mode_val, str_val, seed_val, hrp_val = m.groups()
            key = (int(k_val), float(hrp_val), mode_val, float(rate_val))
            grouped[key].append(rec)
        else:
            grouped[("baseline", exp, "", 0.0)].append(rec)

    # Save detailed per-run CSV
    with open(os.path.join(RESULTS, f"participation_routing_detailed_{ds}.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(detailed[0].keys()))
        w.writeheader()
        w.writerows(detailed)

    print("\n--- Baselines ---")
    for key, items in grouped.items():
        if key[0] == "baseline":
            r = items[0]
            print(
                f"  {r['experiment_name']:55s} | DR={r['throughput']*100:5.2f}% | SupDR={r['suppressed_dr']*100:5.2f}% | HR_DR={r['high_risk_dr']*100:5.2f}% | NL={r['net_load']:8d} | Lat={r['lat_hours']:6.2f}h ({r['lat_hop']:.2f} hops)"
            )

    print("\n--- Sweep Averages (across seeds) ---")
    summary_rows = []
    for key in sorted(k for k in grouped.keys() if k[0] != "baseline"):
        k_val, hrp_val, mode_val, rate_val = key
        items = grouped[key]
        dr_mean = np.mean([x["throughput"] for x in items])
        dr_std = np.std([x["throughput"] for x in items])
        sup_dr = np.mean([x["suppressed_dr"] for x in items])
        oth_dr = np.mean([x["other_dr"] for x in items])
        hr_dr = np.mean([x["high_risk_dr"] for x in items])
        nl_mean = np.mean([x["net_load"] for x in items])
        lat_h = np.mean([x["lat_hours"] for x in items])
        lat_hop = np.mean([x["lat_hop"] for x in items])
        srow = {
            "dataset": ds,
            "k": k_val,
            "high_risk_p": hrp_val,
            "mode": mode_val,
            "rate": rate_val,
            "runs": len(items),
            "dr_mean": round(dr_mean, 5),
            "dr_std": round(dr_std, 5),
            "suppressed_dr_mean": round(sup_dr, 5),
            "other_dr_mean": round(oth_dr, 5),
            "high_risk_dr_mean": round(hr_dr, 5),
            "net_load_mean": round(nl_mean, 1),
            "lat_hours_mean": round(lat_h, 2),
            "lat_hop_mean": round(lat_hop, 2),
        }
        summary_rows.append(srow)
        print(
            f"  k={k_val} hrp={hrp_val:4.2f} {mode_val:15s} rate={rate_val:4.2f} (n={len(items)}) | DR={dr_mean*100:5.2f}%±{dr_std*100:4.2f}% | SupDR={sup_dr*100:5.2f}% | OthDR={oth_dr*100:5.2f}% | HR_DR={hr_dr*100:5.2f}% | NL={nl_mean:8.0f} | Lat={lat_h:6.2f}h"
        )

    with open(os.path.join(RESULTS, f"participation_routing_summary_{ds}.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(summary_rows[0].keys()))
        w.writeheader()
        w.writerows(summary_rows)

    return summary_rows


if __name__ == "__main__":
    j_sum = analyze_dataset("japan", 1704067200, 1710545400, [47, 55, 87, 54, 56], [47, 72, 39, 95, 56])
    t_sum = analyze_dataset("tdrive", 1201959058, 1202492359, [13, 11, 62, 51, 5], [11, 5, 62, 29, 22])
