# Reproduction & Extension Walkthrough: Command Playbook

This guide lists every command in sequence — first **Part 1 (Paper Baseline Reproduction)**, then **Part 2 (Our Extension: Opt-In Sampler, Map Distortion, Biased Sweeps, Per-User Privacy Budgets, and Central-Noise Ablation)**.

---

## 0. Setup & Build (One-Time Prerequisite)

Start from the repository root:

```bash
cd mirage-participation
```

Build the Cadence binary and import both mobility datasets (`japan` and `tdrive`) into SQLite:

```bash
cd cadence
go build -o cmd/cadence/cadence ./cmd/cadence
./cmd/cadence/cadence import cmd/cadence/configs/NDSS/config_japan_mirage.json
./cmd/cadence/cadence import cmd/cadence/configs/NDSS/config_tdrive_mirage.json
cd ..
```

---

# Part 1: Reproduction of Published MIRAGE Baselines

## Step 1.1: Broadcast Baselines (Theoretical Upper Bound)

```bash
cd cadence
./cmd/cadence/cadence sim cmd/cadence/configs/NDSS/config_japan_broadcast.json
./cmd/cadence/cadence sim cmd/cadence/configs/NDSS/config_tdrive_broadcast.json
```
* **Japan (Walkers):** **86.3%** messages delivered | **2.88M** transfers | **7.0** hops
* **T-Drive (Taxis):** **61.0%** messages delivered | **1.94M** transfers | **6.0** hops

## Step 1.2: MIRAGE Baselines ($k=6$, 100% Sharing)

```bash
./cmd/cadence/cadence sim cmd/cadence/configs/NDSS/config_japan_mirage.json
./cmd/cadence/cadence sim cmd/cadence/configs/NDSS/config_tdrive_mirage.json
cd ..
```
* **Japan (Walkers):** **36.3%** messages delivered | **0.80M** transfers | **5.7** hops
* **T-Drive (Taxis):** **17.5%** messages delivered | **0.56M** transfers | **4.9** hops

> **Note:** Cadence protects existing experiment records in SQLite (`UNIQUE constraint failed: experiment_configs.experiment_name`). To re-run an existing baseline name, remove its old record from `db/<dataset>.db` first.

## Step 1.3: Display Baseline Reproduction Card

```bash
python3 scripts/show_baseline_results.py
```

---

# Part 2: Our Extension — Opt-In Participation & Per-User Privacy Budgets

## Step 2.1: Unit Test the Opt-In Sampler & Privacy Budget Logic

Verifies all 12 unit tests (`SelectReportingSet`, `uniform`, `district_biased`, `volume_biased`, `IsHighRisk`, reporting-set normalization) in under 1 second:

```bash
cd cadence/pkg/logic
TMPDIR=/tmp CGO_ENABLED=0 go test -run "TestFull|TestParticipation|TestSampling|TestDistrict|TestZero|TestUniform|TestPartial|TestEmpty|TestFilter|TestHighRisk|TestVolume" -v
cd ../../..
```

## Step 2.2: Measure Setup-Phase Mobility Map Distortion (RQ2)

Runs the setup-phase map aggregator in isolation across sharing rates `1.0, 0.8, 0.6, 0.4, 0.2`, modes (`uniform`, `district_biased`, `volume_biased`), and $k \in \{2, 4, 6\}$, writing `results/participation_graph_error_*.csv`:

```bash
cd cadence/pkg/logic
TMPDIR=/tmp go test -run "TestMeasureParticipationError" -v
cd ../../..
```
* **Key Result:** At 80% sharing ($k=2$), `district_biased` opt-in concentrates **$2.20\times$ (Japan)** and **$2.18\times$ (T-Drive)** higher $L_1$ weight error onto watched districts compared to citywide average error.

## Step 2.3: Run Biased Opt-In Participation Routing Sweeps (RQ1 & RQ2)

Sweeps sharing rates (`1.0, 0.8, 0.6, 0.4, 0.2`) across `uniform`, `district_biased`, and `volume_biased` modes and 3 seeds (automatically restoring config files after completion):

```bash
# Compact footprint sweeps (k = 2)
python3 scripts/run_participation_sweep.py --dataset japan --k 2 \
  --rates 1.0 0.8 0.6 0.4 0.2 --modes uniform district_biased volume_biased --seeds 1 2 3

python3 scripts/run_participation_sweep.py --dataset tdrive --k 2 \
  --rates 1.0 0.8 0.6 0.4 0.2 --modes uniform district_biased volume_biased --seeds 1 2 3

# Published footprint sweeps (k = 6)
python3 scripts/run_participation_sweep.py --dataset japan --k 6 \
  --rates 1.0 0.6 0.2 --modes uniform district_biased volume_biased --seeds 1 2 3

python3 scripts/run_participation_sweep.py --dataset tdrive --k 6 \
  --rates 1.0 0.6 0.2 --modes uniform district_biased volume_biased --seeds 1 2 3
```

## Step 2.4: Run Per-User Privacy Budget Sweeps (RQ3)

Assigns stricter local privacy ($p_{\text{high-risk}} = 0.55$ vs. population default $p = 0.65$) to users visiting watched districts:

```bash
python3 scripts/run_participation_sweep.py --dataset japan --k 2 \
  --rates 1.0 0.8 0.6 --modes uniform district_biased --seeds 1 2 3 --high-risk-p 0.55

python3 scripts/run_participation_sweep.py --dataset tdrive --k 2 \
  --rates 1.0 0.8 0.6 --modes uniform district_biased --seeds 1 2 3 --high-risk-p 0.55
```
* **Key Result:** High-risk users act as "gossip sponges" due to higher local false-positive edge retention, raising total network load by **+10.9% on Japan** and **+16.8% on T-Drive** ($p < 0.001$).

## Step 2.5: Run Central-Noise Ablation (`--attack none`)

Tests why delivery rate holds or slightly rises as sharing drops from 100% to 20% by disabling central map noise ($\sigma = 0.01 \to 0$):

```bash
python3 scripts/run_participation_sweep.py --dataset japan --k 2 \
  --rates 1.0 0.2 --modes uniform --seeds 1 2 3 --attack none

python3 scripts/run_participation_sweep.py --dataset tdrive --k 2 \
  --rates 1.0 0.2 --modes uniform --seeds 1 2 3 --attack none
```
* **Key Result:** With central noise ON ($\sigma = 0.01$), Japan delivery jumps from **34.9% (100% sharing) to 38.7% (20% sharing)** ($+3.8\text{ pt}, p = 0.0003$) because dropped rare edges fall back to `w = 0.1` ($N = 18$) instead of being pushed negative by central Gaussian noise. With central noise OFF, delivery stays flat (**39.0% vs. 38.8%**, $p = 0.80$).

## Step 2.6: Export Metrics, Statistical Tables & Report Figures

```bash
# 1. Extract simulation tables & per-district delivery from SQLite -> results/*.csv
python3 scripts/analyze_all.py

# 2. Compute Welch/paired t-tests (results/analysis/*.csv) and render Figures A-D (results/plots/)
python3 scripts/final_analysis.py
```
