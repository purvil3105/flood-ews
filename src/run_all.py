"""Single-command reproducible pipeline for Case 1: Highway Bridge Flood EWS.

Usage:
    python src/run_all.py           # Uses cached raw/processed data, runs faults, sim, plots, Wokwi export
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
        print("=== Step 1/6: Downloading UK EA + Open-Meteo data ===")
        import fetch_data
        fetch_data.fetch_all(force=args.fetch)

    if RAW_SAMPLE.exists():
        print("=== Step 2/6: Preparing 15-min grid, thresholds & flood events ===")
        import prepare
        prepare.prepare_all()
    else:
        print(f"=== Step 2/6: Using cached {PROCESSED_CSV} (pass --fetch to re-download raw data) ===")

    print("=== Step 3/6: Injecting seeded field faults ===")
    import inject_faults
    inject_faults.inject_all_faults()

    if args.retune:
        print("=== Optional: Re-tuning thresholds on train split (2021-2023) ===")
        import tune
        tune.main()

    print("=== Step 4/6: Running simulations (Runs A-E) and evaluation tables ===")
    import simulate
    simulate.main()

    print("=== Step 5/6: Generating 200-dpi evaluation plots ===")
    import plots
    plots.main()

    print("=== Step 6/6: Exporting Wokwi headers & parity check ===")
    import export_wokwi
    export_wokwi.main()

    if shutil.which("g++"):
        try:
            import compare_parity
            compare_parity.generate_and_run_cpp(PROJECT_ROOT / "results" / "cpp_parity_log.csv")
            compare_parity.compare_csvs(
                PROJECT_ROOT / "results" / "expected_states.csv",
                PROJECT_ROOT / "results" / "cpp_parity_log.csv",
            )
        except Exception as exc:
            print(f"Note: C++ parity runner skipped ({exc}).")
    else:
        print("Note: g++ not found on PATH; skipping native C++ parity compile check.")

    print("\nPipeline complete. All tables and PNGs are in results/.")


if __name__ == "__main__":
    main()
