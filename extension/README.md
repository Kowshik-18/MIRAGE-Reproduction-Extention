# MIRAGE Extension: Opt-In Participation Sampler & Per-User Privacy Budgets

This folder provides a direct top-level view of all Go files we added or modified to extend the MIRAGE protocol (NDSS 2026) inside the Cadence simulator (`cadence/pkg/logic/`).

> **Note:** The active build copies live inside [`../cadence/pkg/logic/`](../cadence/pkg/logic/) so `go build` and `go test` execute directly within the Cadence Go workspace. A single unified Git patch against upstream Cadence (`d3cdb0f`) is also available in [`../patch/mirage-optin-sampler.patch`](../patch/mirage-optin-sampler.patch).

---

## New & Modified Go Files

| File | Status | Purpose & Key Functions |
| :--- | :--- | :--- |
| [`participation.go`](participation.go) | **New** | Implements `ParticipationConfig`, `SelectReportingSet` (weighted sampling without replacement via exponential keys $u^{1/w}$), `IsHighRisk`, `FilterReportingGraphs`, and `Summarize` across three modes: `uniform`, `district_biased`, and `volume_biased`. |
| [`participation_test.go`](participation_test.go) | **New** | 12 unit tests verifying exact participation rates, deterministic seeding, 4× district-bias suppression, volume-bias wide-footprint pruning, high-risk detection, and reporting-set normalization. |
| [`participation_measure_test.go`](participation_measure_test.go) | **New** | Standalone setup-phase evaluation harness (`TestMeasureParticipationError`, `TestMeasureParticipationErrorK4K6`, `TestMeasureParticipationErrorTDrive`) measuring citywide and watched-district $L_1$ / $L_\infty$ weight error and surviving edge counts across $k \in \{2, 4, 6\}$. |
| [`global-mobility-graph.go`](global-mobility-graph.go) | **Modified** | Adds `GenerateGraphFromReportingSet(privateMobilityGraphs, reporting)` so only opt-in nodes $U_R \subseteq U$ contribute edges and the estimator normalizes by $|U_R|$. |
| [`logic-mirage.go`](logic-mirage.go) | **Modified** | Wires `SelectReportingSet` into `DataPreparation` (while keeping all nodes active as physical message relays) and adds per-user privacy budgets (`HighRiskP`, e.g., $p = 0.55$ vs. default $p = 0.65$) in `GeneratePrivateMobilityGraph`. |
| [`logic_config_reader.go`](logic_config_reader.go) | **Modified** | Parses `participation_rate`, `participation_mode`, `suppressed_districts`, `suppression_strength`, `participation_seed`, and `high_risk_p` from JSON logic configs (defaulting cleanly to 100% uniform sharing when omitted). |

---

## Quick Verification Commands

Run the 12 sampler unit tests (~0.5s):
```bash
cd ../cadence/pkg/logic
go test -run "TestFull|TestParticipation|TestSampling|TestDistrict|TestZero|TestUniform|TestPartial|TestEmpty|TestFilter|TestHighRisk|TestVolume" -v
```

Run the setup-phase map distortion measurements (requires raw traces in `cadence/marathon-mobility-data/`):
```bash
cd ../cadence/pkg/logic
go test -run "TestMeasureParticipationError" -v
```
