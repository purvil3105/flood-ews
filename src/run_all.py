"""Single-command reproducible pipeline for Case 1: Highway Bridge Flood EWS.

Usage:
    python src/run_all.py           # cached data -> faults -> simulations -> plots -> Variant C -> Wokwi export
    python src/run_all.py --fetch   # Re-downloads 5-yr UK EA + Open-Meteo data before running
    python src/run_all.py --retune  # Re-runs train-only grid search before evaluation
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from utils import PROJECT_ROOT

RAW_SAMPLE = PROJECT_ROOT / "data" / "raw" / "bridge_2021.csv"
PROCESSED_CSV = PROJECT_ROOT / "data" / "processed" / "wharfe_15min.csv"


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Flood EWS end-to-end pipeline.")
    parser.add_argument("--fetch", action="store_true", help="Re-download UK EA and Open-Meteo raw data")
    parser.add_argument("--retune", action="store_true", help="Re-run train-only grid search (tune.py)")
    args = parser.parse_args()

    if args.fetch or (not RAW_SAMPLE.exists() and not PROCESSED_CSV.exists()):
        print("=== Step 1/7: Downloading UK EA + Open-Meteo data ===")
        import fetch_data
        fetch_data.fetch_all(force=args.fetch)

    if RAW_SAMPLE.exists():
        print("=== Step 2/7: Preparing 15-min grid, thresholds & flood events ===")
        import prepare
        prepare.prepare_all()
    else:
        print(f"=== Step 2/7: Using cached {PROCESSED_CSV} (pass --fetch to re-download raw data) ===")

    print("=== Step 3/7: Sensor model + seeded field faults ===")
    import inject_faults
    inject_faults.inject_all_faults()

    if args.retune:
        print("=== Optional: Re-tuning thresholds on the training years only (2021-2023) ===")
        import tune
        tune.main()

    print("=== Step 4/7: Simulations (Runs A-E), tables, sensitivity ===")
    import simulate
    simulate.main()

    print("=== Step 5/7: Plots (200 dpi) ===")
    import plots
    plots.main()

    print("=== Step 6/7: Variant C pier-tilt simulation ===")
    import tilt_sim
    tilt_sim.main()

    print("=== Step 7/7: Wokwi headers + Python/C++ parity check ===")
    import export_wokwi
    export_wokwi.main()

    import compare_parity
    exp_csv = PROJECT_ROOT / "results" / "expected_states.csv"
    log_csv = PROJECT_ROOT / "results" / "cpp_parity_log.csv"
    done = False
    for how, use_docker in (("native g++", False), ("Docker (alpine + g++)", True)):
        if (not use_docker and not shutil.which("g++")) or (use_docker and not shutil.which("docker")):
            continue
        try:
            compare_parity.generate_and_run_cpp(log_csv, docker=use_docker)
            print(f"C++ logic compiled and run with {how}:")
            compare_parity.compare_csvs(exp_csv, log_csv)
            done = True
            break
        except Exception as exc:
            print(f"Note: C++ parity via {how} did not run ({str(exc).splitlines()[0][:160]}).")
    if not done:
        print("C++ parity skipped. On Windows, Smart App Control can block freshly compiled .exe files: "
              "start Docker Desktop and run `python src/compare_parity.py --docker --full-record`, "
              "or run it on Linux/macOS/WSL.")

    print("\nPipeline complete. All tables and PNGs are in results/.")


if __name__ == "__main__":
    main()   # (guard required: tune.py uses multiprocessing)
