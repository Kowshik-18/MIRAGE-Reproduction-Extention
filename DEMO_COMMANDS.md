# Fresh Start Reproduction Guide: Baselines & Reference Runs

This guide contains the exact sequence of commands to reproduce the baseline results shown on the slide from a fresh start.

---

## 0. Starting Point
Open your terminal and navigate to the project root:

```bash
cd /Users/kchowdh1/Desktop/KSU_Academic/Adv_Networking/mirage-participation
```

---

## Step 1: Broadcast Baselines (Theoretical Upper Bound)

Broadcast floods messages to every node encountered. This establishes the **maximum possible delivery rate** for each dataset.

Navigate into the `cadence` directory:
```bash
cd cadence
```

### 1.1 Japan Broadcast (Walkers)
```bash
sqlite3 db/japan.db "DELETE FROM experiment_configs WHERE experiment_name='japan - broadcast test_manual_run_2';" && ./cmd/cadence/cadence sim cmd/cadence/configs/NDSS/config_japan_broadcast.json
```
* **Runtime:** ~15 seconds  
* **Result:** **86.3%** messages delivered | **2.88M** transfers | **7.0** hops

### 1.2 T-Drive Broadcast (Beijing Taxis)
```bash
sqlite3 db/tdrive.db "DELETE FROM experiment_configs WHERE experiment_name='tdrive - broadcast test_manual_run';" && ./cmd/cadence/cadence sim cmd/cadence/configs/NDSS/config_tdrive_broadcast.json
```
* **Runtime:** ~12 seconds  
* **Result:** **61.0%** messages delivered | **1.94M** transfers | **6.0** hops

---

## Step 2: MIRAGE Baselines ($k=6$, 100% Sharing)

This simulates the published MIRAGE protocol where all nodes share their top-6 visited districts ($k=6$) under Differential Privacy ($p=0.65$, $\sigma=0.01$).

Still inside the `cadence` directory:

### 2.1 Japan MIRAGE Baseline ($k=6$)
```bash
sqlite3 db/japan.db "DELETE FROM experiment_configs WHERE experiment_name='japan - mirage test_manual_run';" && ./cmd/cadence/cadence sim cmd/cadence/configs/NDSS/config_japan_mirage.json
```
* **Runtime:** ~12 seconds  
* **Result:** **36.3%** messages delivered | **0.80M** transfers | **5.7** hops

### 2.2 T-Drive MIRAGE Baseline ($k=6$)
```bash
sqlite3 db/tdrive.db "DELETE FROM experiment_configs WHERE experiment_name='tdrive - mirage test_manual_run';" && ./cmd/cadence/cadence sim cmd/cadence/configs/NDSS/config_tdrive_mirage.json
```
* **Runtime:** ~11 seconds  
* **Result:** **17.5%** messages delivered | **0.56M** transfers | **4.9** hops

---

## Step 3: Reference Runs ($k=6$, 100% Sharing Multi-Seed Sweep)

Return to the root folder:
```bash
cd ..
```

Run the automated reference sweep with $k=6$ and 100% participation (`--rates 1.0`):

```bash
# Japan Reference Run (k=6, 100% sharing)
python3 scripts/run_participation_sweep.py --dataset japan --k 6 --rates 1.0 --seeds 42

# T-Drive Reference Run (k=6, 100% sharing)
python3 scripts/run_participation_sweep.py --dataset tdrive --k 6 --rates 1.0 --seeds 42
```
* **Runtime:** ~12 seconds per dataset

---

## Step 4: Display the Exact Reproduction Slide

Run this single command from the root folder to display the slide cards in your terminal:

```bash
python3 scripts/show_baseline_results.py
```

### Exact Terminal Output:
```text
========================================================================
  SLIDE REPRODUCTION: MIRAGE WORKS WHEN EVERYONE SHARES (100% Opt-In)
========================================================================

[ japan (walkers) ]
  Messages Delivered : 36.3%  (broadcast: 86.3%)
  Total Transfers    : 0.80M (broadcast: 2.88M)
  Hops per Message   : 5.7   (broadcast: 7.0)

[ tdrive (taxis) ]
  Messages Delivered : 17.5%  (broadcast: 61.0%)
  Total Transfers    : 0.56M (broadcast: 1.94M)
  Hops per Message   : 4.9   (broadcast: 6.0)

------------------------------------------------------------------------
Our reference run (k = 6, all 500 users share / rate = 1.0):
  japan  : 36.5%
  tdrive : 16.4%
========================================================================
```

---

## Quick Summary of Commands

```bash
# 1. Japan & T-Drive Broadcast
cd cadence
sqlite3 db/japan.db "DELETE FROM experiment_configs WHERE experiment_name='japan - broadcast test_manual_run_2';" && ./cmd/cadence/cadence sim cmd/cadence/configs/NDSS/config_japan_broadcast.json
sqlite3 db/tdrive.db "DELETE FROM experiment_configs WHERE experiment_name='tdrive - broadcast test_manual_run';" && ./cmd/cadence/cadence sim cmd/cadence/configs/NDSS/config_tdrive_broadcast.json

# 2. Japan & T-Drive MIRAGE (k=6)
sqlite3 db/japan.db "DELETE FROM experiment_configs WHERE experiment_name='japan - mirage test_manual_run';" && ./cmd/cadence/cadence sim cmd/cadence/configs/NDSS/config_japan_mirage.json
sqlite3 db/tdrive.db "DELETE FROM experiment_configs WHERE experiment_name='tdrive - mirage test_manual_run';" && ./cmd/cadence/cadence sim cmd/cadence/configs/NDSS/config_tdrive_mirage.json

# 3. View Exact Slide Results
cd ..
python3 scripts/show_baseline_results.py
```
