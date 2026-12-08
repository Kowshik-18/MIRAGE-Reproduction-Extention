#!/usr/bin/env python3
"""
Prints the exact reproduction slide numbers shown in the presentation.
"""
import sqlite3
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_JAPAN = os.path.join(ROOT, "cadence", "db", "japan.db")
DB_TDRIVE = os.path.join(ROOT, "cadence", "db", "tdrive.db")

def get_stats(db_path, exp_name):
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute(
        "SELECT throughput, net_load, lat_hop FROM results_dbs WHERE experiment_name=?",
        (exp_name,)
    )
    row = c.fetchone()
    conn.close()
    if not row:
        return 0.0, 0, 0.0
    dr = row[0] * 100.0 if row[0] <= 1.0 else row[0]
    return dr, row[1], row[2]

def get_broadcast_stats(db_path, prefix):
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute(
        "SELECT throughput, net_load, lat_hop FROM results_dbs WHERE experiment_name LIKE ? ORDER BY net_load ASC LIMIT 1",
        (f"{prefix} - broadcast%",)
    )
    row = c.fetchone()
    conn.close()
    if not row:
        return 0.0, 0, 0.0
    dr = row[0] * 100.0 if row[0] <= 1.0 else row[0]
    return dr, row[1], row[2]

def get_ref_k6_rate1(db_path, prefix):
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute(
        "SELECT avg(throughput) FROM results_dbs WHERE experiment_name LIKE ? AND experiment_name LIKE '%k=6%rate=1.0%hrp=0.0%'",
        (f"{prefix}%",)
    )
    row = c.fetchone()
    conn.close()
    if row and row[0]:
        val = row[0]
        return val * 100.0 if val <= 1.0 else val
    return 0.0

print("\n" + "="*72)
print("  SLIDE REPRODUCTION: MIRAGE WORKS WHEN EVERYONE SHARES (100% Opt-In)")
print("="*72)

# Japan
jp_m_dr, jp_m_tx, jp_m_hops = get_stats(DB_JAPAN, "japan - mirage p=0.65 k=6 buffer=500 run=10")
jp_b_dr, jp_b_tx, jp_b_hops = get_broadcast_stats(DB_JAPAN, "japan")
jp_k6_ref = get_ref_k6_rate1(DB_JAPAN, "japan")

# T-Drive
td_m_dr, td_m_tx, td_m_hops = get_stats(DB_TDRIVE, "tdrive - mirage p=0.65 k=6 buffer=500 run=10")
td_b_dr, td_b_tx, td_b_hops = get_broadcast_stats(DB_TDRIVE, "tdrive")
td_k6_ref = get_ref_k6_rate1(DB_TDRIVE, "tdrive")

print(f"\n[ japan (walkers) ]")
print(f"  Messages Delivered : {jp_m_dr:.1f}%  (broadcast: {jp_b_dr:.1f}%)")
print(f"  Total Transfers    : {jp_m_tx/1e6:.2f}M (broadcast: {jp_b_tx/1e6:.2f}M)")
print(f"  Hops per Message   : {jp_m_hops:.1f}   (broadcast: {jp_b_hops:.1f})")

print(f"\n[ tdrive (taxis) ]")
print(f"  Messages Delivered : {td_m_dr:.1f}%  (broadcast: {td_b_dr:.1f}%)")
print(f"  Total Transfers    : {td_m_tx/1e6:.2f}M (broadcast: {td_b_tx/1e6:.2f}M)")
print(f"  Hops per Message   : {td_m_hops:.1f}   (broadcast: {td_b_hops:.1f})")

print("\n" + "-"*72)
print(f"Our reference run (k = 6, all 500 users share / rate = 1.0):")
print(f"  japan  : {jp_k6_ref:.1f}%")
print(f"  tdrive : {td_k6_ref:.1f}%")
print("="*72 + "\n")
