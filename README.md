# Who Opts In Matters: Evaluating MIRAGE Under Biased Participation and Per-User Privacy Budgets

**Reproduction & Extension Study of MIRAGE (NDSS 2026)**  
**Team-5:** Redwanul Islam Arif, Kowshik Chowdhury — *Advanced Networking, Kennesaw State University (Fall 2026)*

📄 **Final Report:** [`results/MIRAGE_Team5_Report.docx`](results/MIRAGE_Team5_Report.docx)  
📊 **Final Presentation:** [`results/presentation/MIRAGE_Team5_Final.pptx`](results/presentation/MIRAGE_Team5_Final.pptx)  
💻 **Step-by-Step Demo Playbook:** [`DEMO_COMMANDS.md`](DEMO_COMMANDS.md)

---

## Overview

**MIRAGE** (NDSS 2026) is a censorship-evasion store-carry-forward routing protocol built on the **Cadence** mobility simulator (commit `d3cdb0f`). In its setup phase, participating users submit differentially private mobility graphs to construct a citywide **Global Mobility Graph** across 100 districts; in its routing phase, encountering devices forward messages using local randomized response ($p = 0.65$).

The published evaluation assumes **100% of users opt in uniformly** under **one shared privacy budget**. In real censorship scenarios, participation is voluntary and skewed—residents in heavily surveilled districts or wide-roaming users are far less likely to share mobility traces, and high-risk users require stronger local privacy.

This project delivers:
1. **Part 1 — Baseline Reproduction:** Full reproduction of MIRAGE ($k=6$ and $k=2$) alongside Broadcast (Max Flooding), Handoff (Random Walk), Probabilistic Flooding, and PPBR on both pedestrian (`japan`, YJMob100K, 500 walkers, 5,000 messages) and vehicular (`tdrive`, T-Drive, 454 active taxis, 4,860 messages) traces.
2. **Part 2 — Protocol Extension (190 Valid Simulation Runs + 156 Map-Error Cells):**
   - **Opt-In Participation Sampler** (`uniform`, `district_biased`, `volume_biased`) sweeping sharing rates from `100%` down to `20%`.
   - **Per-User Privacy Budgets** (`high_risk_p = 0.55` for users touching watched districts vs. `p = 0.65` default).
   - **Setup-Phase Map Distortion Harness** isolating citywide vs. watched-district $L_1$ / $L_\infty$ graph error and edge pruning across $k \in \{2, 4, 6\}$.
   - **Central-Noise Mechanism Ablation** (`attack_type = none` vs. $\sigma = 0.01$) explaining why delivery holds while network traffic inflates under low sharing.

---

## Repository Structure

| Path | Description |
| :--- | :--- |
| **[`extension/`](extension/)** | **Direct top-level view of our Go extension files** (`participation.go`, `participation_test.go`, `participation_measure_test.go`, and modified `logic-mirage.go`, `global-mobility-graph.go`, `logic_config_reader.go`) |
| **[`patch/mirage-optin-sampler.patch`](patch/mirage-optin-sampler.patch)** | Complete unified Git patch (1,252 lines) of all new & modified Go files against upstream Cadence `d3cdb0f` |
| **[`cadence/`](cadence/)** | Integrated Cadence simulator source tree with our extension wired into [`cadence/pkg/logic/`](cadence/pkg/logic/) |
| **[`scripts/run_participation_sweep.py`](scripts/run_participation_sweep.py)** | Automated multi-seed sweep runner (rates $\times$ modes $\times$ seeds $\times$ `high_risk_p` $\times$ `attack_type`); restores configs cleanly after runs |
| **[`scripts/analyze_all.py`](scripts/analyze_all.py)** | Extracts `results_dbs` and per-district / high-risk delivery metrics from SQLite into `results/*.csv` |
| **[`scripts/final_analysis.py`](scripts/final_analysis.py)** | Computes Welch & paired $t$-test tables ([`results/analysis/`](results/analysis/)) and generates report Figures A–D ([`results/plots/`](results/plots/)) |
| **[`scripts/show_baseline_results.py`](scripts/show_baseline_results.py)** | Prints the baseline reproduction comparison card |
| **[`results/`](results/)** | Raw & summarized CSV datasets, [`analysis/`](results/analysis/) statistical tables, [`plots/`](results/plots/) figures, [`MIRAGE_Team5_Report.docx`](results/MIRAGE_Team5_Report.docx), and [`presentation/`](results/presentation/) slides & animations |
| **[`DEMO_COMMANDS.md`](DEMO_COMMANDS.md)** | Copy-paste command playbook for both baseline reproduction and extension experiments |

---

## Part 1: Baseline Reproduction Results (100% Sharing)

| Protocol | `japan` Delivery | `japan` Transfers | `japan` Hops | `tdrive` Delivery | `tdrive` Transfers | `tdrive` Hops |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Broadcast (Max Flooding)** | 86.3% | 2.88M | 7.0 | 61.0% | 1.94M | 6.0 |
| **Probabilistic Flooding** | 10.0% | 0.31M | 11.9 | 21.1% | 0.91M | 15.1 |
| **Random Walk (Handoff)** | 2.6% | 0.08M | 10.1 | 2.6% | 0.07M | 10.9 |
| **PPBR** | — | — | — | 65.4% | 1.59M | 5.9 |
| **MIRAGE Baseline ($k = 6$)** | **36.3%** | **0.80M** | **5.7** | **17.5%** | **0.56M** | **4.9** |
| **MIRAGE Reference ($k = 2$)** | **35.0%** | **0.92M** | **5.8** | **18.5%** | **0.59M** | **4.9** |

MIRAGE achieves **$3.5\times$** higher delivery than Probabilistic Flooding on pedestrian traces (matching the paper's $\approx 4\times$ claim) at a fraction of Broadcast's transmission load.

---

## Part 2: Extension Findings (RQ1, RQ2, RQ3 & Mechanism Analysis)

### 1. RQ2 — Targeted Setup-Phase Map Distortion (`district_biased` & `volume_biased`)
* At **80% participation ($k=2$)**, `district_biased` opt-out inflicts **$2.20\times$ (Japan)** and **$2.18\times$ (T-Drive)** higher $L_1$ transition weight error on watched districts than the citywide average (`0.00211` vs. `0.00096` on Japan) — hiding severe local blindspots behind benign citywide metrics.
* At **20% participation ($k=6$)**, `volume_biased` opt-out removes **25.0%** of distinct mobility edges on pedestrian data (`japan`), compared to only **4.5%** on vehicular taxi data (`tdrive`) where routes overlap heavily.

![Figure A: Targeted Map Error](results/plots/figA_targeted_map_error.png)

---

### 2. RQ1 — Delivery Holds Down to 20% Sharing, Paid for by Higher Network Load
* Dropping participation from **100% to 20%** does **not** collapse message delivery on either trace. On `japan`, delivery actually rises by **+3.6 to +4.1 percentage points** at $k=2$ ($35.0\% \to 38.6\text{--}39.1\%, p \le 0.0001$) and **+7.8 to +9.2 points** at $k=6$ ($36.1\% \to 43.9\text{--}45.4\%, p < 0.01$), while total transmissions climb by **+4.9% to +5.8%** ($k=2$) and **+23.6% to +24.4%** ($k=6$, $814\text{k} \to 1{,}012\text{k}$).

![Figure B: Delivery and Network Load](results/plots/figB_delivery_and_load.png)

---

### 3. Why Delivery Holds: The Central-Noise Fallback Mechanism (`CalculateN`)
* Inspecting `CalculateN` in [`logic-mirage.go`](extension/logic-mirage.go) and running a central-noise ablation (`--attack none`, $\sigma = 0.01 \to 0$) revealed the exact mechanism:
  1. When an edge is **present** with a small weight, central Gaussian DP noise ($\sigma = 0.01$) frequently Perturbs it negative ($N \le 0$), blocking forwarding along rare routes (costing **4.1 percentage points** of delivery at 100% sharing on `japan`: `34.9%` with noise ON vs. `39.0%` with noise OFF).
  2. When non-participation **drops** an edge completely (`weight == 0.0`), `CalculateN` substitutes a deterministic floor weight of `0.1` ($N = 18$ copies), bypassing negative noise clamping and replicating more aggressively. With central noise turned OFF, the 100% vs. 20% delivery gap vanishes (`39.0%` vs. `38.8%`, $p = 0.80$).

![Figure C: Central-Noise Ablation](results/plots/figC_noise_ablation.png)

---

### 4. RQ3 — Per-User Privacy Budgets & the "Gossip Sponge" Effect
* Letting high-risk users choose stricter local privacy (`high_risk_p = 0.55` vs. `p = 0.65`) increases randomized-response false-positive edges in their local `NodePMG` from 35% to 45%.
* During encounters, `RoutingDecision` evaluates the receiver's noisy `NodePMG`, causing high-risk users to accept more relay traffic ("gossip sponges"). Across 15 matched run pairs per dataset, total network load rises by **+10.9% on Japan** ($p < 0.0001$) and **+16.8% on T-Drive** ($p < 0.0001$), while high-risk destination delivery rises by **+5.6 pt** (Japan) and **+5.2 pt** (T-Drive).

![Figure D: Per-User Privacy Budget Cost](results/plots/figD_per_user_privacy.png)

---

## Summary Comparison: Published Paper vs. Our Extension

| Topic | Published MIRAGE Paper (NDSS 2026) | Our Study Result |
| :--- | :--- | :--- |
| **MIRAGE vs. Prob. Flooding (Walkers)** | $\approx 4\times$ higher delivery | **$3.5\times$** (reproduced) |
| **Maximal Flooding Upper Bound** | 86.9% (`japan`) / 68.9% (`tdrive`) | **86.3%** (`japan`) / **61.0%** (`tdrive`) |
| **Participation Level (100% $\to$ 20%)** | Not evaluated (assumes 100%) | **Delivery holds down to 20% sharing; load rises up to +24.4%** *(new)* |
| **Biased Opt-In (`district_biased`)** | Assumes uniform; conjectures bias may hurt | **Watched-district map error $2.2\times$ higher; delivery preserved via fallback** *(new)* |
| **Central Map Noise ($\sigma = 0.01$)** | Models sampling uncertainty | **Clamps rare edges negative; costs 4.1 pt delivery on `japan`** *(new)* |
| **Per-User Privacy (`high_risk_p = 0.55`)** | Left to future work (single shared $p$) | **Raises network load +10.9% (`japan`) / +16.8% (`tdrive`) via relay absorption** *(new)* |

---

## Reproducing From Scratch

> **Note on Ignored Large Artifacts:** To keep the repository lightweight (~13.5 MB), generated SQLite databases (`cadence/db/*.db`, ~46 GB), compiled binaries (`cadence/cmd/cadence/cadence`), Go module caches, and raw CSV/TXT trace files are excluded via [`.gitignore`](.gitignore). Obtain the upstream mobility traces from the [MIRAGE / Cadence artifact](https://github.com/GUSecLab/cadence) (`d3cdb0f`) under `cadence/marathon-mobility-data/` before running `cadence import`. All pre-extracted CSV outputs and statistical tables are already committed in [`results/`](results/).

```bash
# 1. Build Cadence & import mobility traces (Go 1.24+)
cd cadence
go build -o cmd/cadence/cadence ./cmd/cadence
./cmd/cadence/cadence import cmd/cadence/configs/NDSS/config_japan_mirage.json
./cmd/cadence/cadence import cmd/cadence/configs/NDSS/config_tdrive_mirage.json

# 2. Run our 12 sampler unit tests & setup-phase map distortion harness
cd pkg/logic && go test -run 'Test' -v . && cd ../../..

# 3. Run opt-in participation sweeps (k = 2)
python3 scripts/run_participation_sweep.py --dataset japan  --k 2 \
  --rates 1.0 0.8 0.6 0.4 0.2 --modes uniform district_biased volume_biased --seeds 1 2 3
python3 scripts/run_participation_sweep.py --dataset tdrive --k 2 \
  --rates 1.0 0.8 0.6 0.4 0.2 --modes uniform district_biased volume_biased --seeds 1 2 3

# 4. Run per-user privacy budget sweep (RQ3) & central-noise ablation
python3 scripts/run_participation_sweep.py --dataset japan --k 2 --rates 1.0 0.8 0.6 \
  --modes uniform district_biased --seeds 1 2 3 --high-risk-p 0.55
python3 scripts/run_participation_sweep.py --dataset japan --k 2 --rates 1.0 0.2 \
  --modes uniform --seeds 1 2 3 --attack none

# 5. Export SQLite metrics & regenerate all statistical tables + Figures A-D
python3 scripts/analyze_all.py
python3 scripts/final_analysis.py
```

### Experimental Notes
- **Dataset Scale:** `japan` has 500 walkers and 5,000 messages; `tdrive` has 454 active taxis in the simulation window and 4,860 messages.
- **Watched Districts:** The five districts most users call home per trace and $k$ (`japan` $k=2$: `47, 55, 87, 54, 56`; `japan` $k=6$: `47, 72, 39, 95, 56`; `tdrive` $k=2$: `13, 11, 62, 51, 5`; `tdrive` $k=6$: `11, 5, 62, 29, 22`). `scripts/run_participation_sweep.py` selects these automatically.
- **Run-to-Run Variance:** Repeated runs at 100% sharing have a delivery SD of `0.9 pt` (`japan`) and `1.2 pt` (`tdrive`) because central Gaussian noise uses an unseeded generator.
