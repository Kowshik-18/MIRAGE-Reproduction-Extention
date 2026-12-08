#!/usr/bin/env python3
"""
run_participation_sweep.py

Runs the opt-in participation sweep for the MIRAGE setup phase.

For each configuration the script rewrites the MIRAGE logic config, runs one
simulation, and records the experiment name so the results can be pulled from
the database afterwards.

The grid is deliberately small. Each cell is one simulation, and a full
Cadence run takes several minutes, so widen the grid only on a machine that
can spare the hours.

Usage:
    python3 scripts/run_participation_sweep.py --dataset japan
    python3 scripts/run_participation_sweep.py --dataset japan --rates 1.0 0.6 0.2
"""

import argparse
import json
import os
import subprocess
import sys
import time

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CADENCE_DIR = os.path.join(REPO_ROOT, "cadence") if os.path.isdir(os.path.join(REPO_ROOT, "cadence")) else REPO_ROOT

SIM_CONFIG = {
    "japan": "cmd/cadence/configs/NDSS/config_japan_mirage.json",
    "tdrive": "cmd/cadence/configs/NDSS/config_tdrive_mirage.json",
}

LOGIC_CONFIG = {
    "japan": "pkg/logic/logic_configs/NDSS/logic_config_japan_mirage.json",
    "tdrive": "pkg/logic/logic_configs/NDSS/logic_config_tdrive_mirage.json",
}


WATCHED = {
    ("japan", 2): [47, 55, 87, 54, 56],
    ("japan", 6): [47, 72, 39, 95, 56],
    ("tdrive", 2): [13, 11, 62, 51, 5],
    ("tdrive", 6): [11, 5, 62, 29, 22],
}


def load(path):
    with open(path) as handle:
        return json.load(handle)


def save(path, data):
    with open(path, "w") as handle:
        json.dump(data, handle, indent=4)


def run_one(dataset, rate, mode, strength, suppressed, seed, high_risk_p, p, k, dry_run, attack="noise"):
    """Configure and run a single simulation. Returns the experiment name."""

    sim_path = os.path.join(CADENCE_DIR, SIM_CONFIG[dataset])
    logic_path = os.path.join(CADENCE_DIR, LOGIC_CONFIG[dataset])

    logic = load(logic_path)
    logic["p"] = p
    logic["k"] = k
    logic["participation_rate"] = rate
    logic["participation_mode"] = mode
    logic["suppression_strength"] = strength
    logic["suppressed_districts"] = suppressed
    logic["participation_seed"] = seed
    logic["high_risk_p"] = high_risk_p
    logic["attack_type"] = attack  # "noise" = published setting, "none" = ablation
    save(logic_path, logic)

    experiment = (
        f"{dataset} - mirage p={p} k={k} "
        f"rate={rate} mode={mode} strength={strength} seed={seed} hrp={high_risk_p}"
        + ("" if attack == "noise" else f" attack={attack}")
    )

    sim = load(sim_path)
    sim["simulation"]["experiment_name"] = experiment
    sim["simulation"]["messages_file"] = f"message_files/messages_{dataset}_type_3.json"
    sim["simulation"]["message_generation_type"] = 3
    save(sim_path, sim)

    print(f"[run] {experiment}")
    if dry_run:
        return experiment

    started = time.time()
    result = subprocess.run(
        ["./cmd/cadence/cadence", "sim", SIM_CONFIG[dataset]],
        cwd=CADENCE_DIR,
        capture_output=True,
        text=True,
    )
    elapsed = time.time() - started

    if result.returncode != 0:
        print(f"[fail] {experiment} exited {result.returncode} after {elapsed:.0f}s")
        print(result.stderr[-2000:])
    else:
        print(f"[done] {experiment} in {elapsed:.0f}s")

    # surface the participation line so the draw is visible in the console log
    for line in result.stdout.splitlines():
        if "Participation:" in line:
            print(f"       {line.strip()}")
            break

    return experiment


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", choices=["japan", "tdrive"], default="japan")
    parser.add_argument("--rates", type=float, nargs="+", default=[1.0, 0.8, 0.6, 0.4, 0.2])
    parser.add_argument("--modes", nargs="+", default=["uniform", "district_biased"])
    parser.add_argument("--strength", type=float, default=0.9)
    parser.add_argument("--suppressed", type=int, nargs="+", default=None,
                        help="watched districts; default = the five most common home districts for the trace and k")
    parser.add_argument("--seeds", type=int, nargs="+", default=[1])
    parser.add_argument("--high-risk-p", type=float, default=0.0)
    parser.add_argument("--p", type=float, default=0.65)
    parser.add_argument("--k", type=int, default=2)
    parser.add_argument("--attack", choices=["noise", "none"], default="noise",
                        help="central DP noise on the city map (noise = published setting)")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if args.suppressed is None:
        # the five districts most users call home (participation_measure_test.go); these are
        # the same sets analyze_all.py scores, so district-biased runs and the analysis agree
        if (args.dataset, args.k) not in WATCHED:
            parser.error("no default watched districts for this k; pass --suppressed")
        args.suppressed = WATCHED[(args.dataset, args.k)]

    experiments = []

    # keep a copy of both configs so the published setting is restored afterwards
    paths = [os.path.join(CADENCE_DIR, SIM_CONFIG[args.dataset]),
             os.path.join(CADENCE_DIR, LOGIC_CONFIG[args.dataset])]
    originals = {path: open(path).read() for path in paths}
    try:
        _sweep(args, experiments)
    finally:
        for path, text in originals.items():
            with open(path, "w") as handle:
                handle.write(text)
        print("configs restored")

    print(f"\n{len(experiments)} experiments configured")
    if args.dry_run:
        return 0  # a dry run must not overwrite the manifest of a real sweep
    manifest = os.path.join(REPO_ROOT, "results", f"participation_manifest_{args.dataset}.json")
    os.makedirs(os.path.dirname(manifest), exist_ok=True)
    save(manifest, experiments)
    print(f"manifest written to {manifest}")

    return 0


def _sweep(args, experiments):
    for seed in args.seeds:
        for mode in args.modes:
            for rate in args.rates:
                # full participation is identical across modes, so run it once
                if rate >= 1.0 and mode != args.modes[0]:
                    continue

                experiments.append(
                    run_one(
                        dataset=args.dataset,
                        rate=rate,
                        mode=mode,
                        strength=args.strength,
                        suppressed=args.suppressed,
                        seed=seed,
                        high_risk_p=args.high_risk_p,
                        p=args.p,
                        k=args.k,
                        dry_run=args.dry_run,
                        attack=args.attack,
                    )
                )


if __name__ == "__main__":
    sys.exit(main())
