# MIRAGE participation study (Team-5, Advanced Networking, Fall 2026)

We extend the MIRAGE artifact (NDSS 2026, Cadence simulator, commit `d3cdb0f`)
with an opt-in sampler and per-user privacy budgets, and we measure what biased
participation does to the city mobility map, message delivery, and network load.

## Layout

| Path | What it holds |
|---|---|
| `cadence/` | The authors' simulator with our changes |
| `cadence/pkg/logic/participation.go` | Opt-in sampler (uniform, district-biased, volume-biased) |
| `cadence/pkg/logic/participation_test.go` | 12 unit tests for the sampler |
| `cadence/pkg/logic/participation_measure_test.go` | Setup-phase map error measurement (`go test`) |
| `cadence/pkg/logic/logic-mirage.go` | Per-user privacy budget (`high_risk_p`) and reporting-set aggregation |
| `patch/mirage-optin-sampler.patch` | Our Go changes as one patch |
| `scripts/run_participation_sweep.py` | Runs one sweep (rates x modes x seeds); restores the configs afterwards |
| `scripts/analyze_all.py` | Exports `results_dbs` and per-district delivery from the SQLite databases |
| `scripts/final_analysis.py` | Statistics tables (`results/analysis/`) and report figures A-D (`results/plots/`) |
| `scripts/show_baseline_results.py` | Prints the baseline numbers used on the slides |
| `DEMO_COMMANDS.md` | Step-by-step baseline demo |

## Reproduce

All simulator commands run from `cadence/`, because the config paths are relative to it.

```bash
cd cadence
go build -o cmd/cadence/cadence ./cmd/cadence        # Go 1.24+
./cmd/cadence/cadence import cmd/cadence/configs/NDSS/config_japan_mirage.json
./cmd/cadence/cadence import cmd/cadence/configs/NDSS/config_tdrive_mirage.json
cd pkg/logic && go test -run 'Test' . && cd ../..   # sampler tests + map error CSVs
cd ..

# participation sweeps (k = 2), one call per trace
python3 scripts/run_participation_sweep.py --dataset japan  --k 2 \
  --rates 1.0 0.8 0.6 0.4 0.2 --modes uniform district_biased volume_biased --seeds 1 2 3
python3 scripts/run_participation_sweep.py --dataset tdrive --k 2 \
  --rates 1.0 0.8 0.6 0.4 0.2 --modes uniform district_biased volume_biased --seeds 1 2 3
# per-user privacy budget
python3 scripts/run_participation_sweep.py --dataset japan --k 2 --rates 1.0 0.8 0.6 \
  --modes uniform district_biased --seeds 1 2 3 --high-risk-p 0.55
# central-noise ablation
python3 scripts/run_participation_sweep.py --dataset japan --k 2 --rates 1.0 0.2 \
  --modes uniform --seeds 1 2 3 --attack none

python3 scripts/analyze_all.py       # DB -> results/*.csv
python3 scripts/final_analysis.py    # tables + figures (needs pandas, scipy, matplotlib)
```

An experiment name must be new for each run. Cadence refuses a name that is
already in `experiment_configs`.

## Notes

- `tdrive` has 454 active taxis in the simulation window, and 4,860 messages; `japan` has 500 walkers and 5,000 messages.
- Cadence is not fully deterministic: repeated runs at 100% sharing give a delivery SD of 0.9 points (japan) and 1.2 points (tdrive), because the central noise uses an unseeded random generator.
- `results/nov15_new_runs.csv` holds the runs added on Nov 15: the noise ablation, repeat runs, and k = 6 seed 3.
- Watched districts are the five districts most users call home (japan k=2: 47 55 87 54 56; japan k=6: 47 72 39 95 56;
  tdrive k=2: 13 11 62 51 5; tdrive k=6: 11 5 62 29 22). The sweep script uses these by default.
- japan k=2 district-biased runs with seeds 42-44 used districts 0-4 by mistake; `final_analysis.py` leaves them out.
- The final report lives in the Claude doc "MIRAGE Participation Study: Final Report".
