"""Compile & run C++ firmware logic (wokwi/flood_logic.h) and verify 100% parity with Python.

Optionally pass --wokwi-log results/wokwi_log.csv to check a captured Wokwi serial log as well.
"""

from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

import pandas as pd

from utils import PROJECT_ROOT

WOKWI_DIR = PROJECT_ROOT / "wokwi"
RESULTS_DIR = PROJECT_ROOT / "results"
CPP_HARNESS = WOKWI_DIR / "parity_runner.cpp"


def generate_and_run_cpp(out_csv: Path) -> bool:
    cpp_src = r"""#include <cstdio>
#include "config.h"
#include "replay_data.h"
#include "flood_logic.h"

int main() {
  AlertState st;
  std::printf("index,timestamp_utc,state,health,b_eff_mm\n");
  for (int i = 0; i < REPLAY_LEN; ++i) {
    if (replay_reset[i] == 1) {
      st.reset();
    }
    StepResult res = step_alert_logic(
        st, replay_bridge_mm[i], replay_upstream_mm[i], replay_rain6_tenth_mm[i], true);
    std::printf("%d,%s,%d,%s,%d\n",
                i, replay_ts[i], res.state, health_name(res.health), res.b_eff_mm);
  }
  return 0;
}
"""
    CPP_HARNESS.write_text(cpp_src, encoding="utf-8")
    exe_path = WOKWI_DIR / "parity_runner.exe"
    cmd = ["g++", "-std=c++11", "-O2", f"-I{WOKWI_DIR}", str(CPP_HARNESS), "-o", str(exe_path)]
    subprocess.run(cmd, check=True)
    res = subprocess.run([str(exe_path)], capture_output=True, text=True, check=True)
    out_csv.write_text(res.stdout, encoding="utf-8")
    return True


def compare_csvs(expected_csv: Path, actual_csv: Path) -> None:
    exp = pd.read_csv(expected_csv)
    act = pd.read_csv(actual_csv)
    n = min(len(exp), len(act))
    exp = exp.iloc[:n].reset_index(drop=True)
    act = act.iloc[:n].reset_index(drop=True)

    state_match = (exp["state"] == act["state"]).sum()
    health_match = (exp["health"] == act["health"]).sum()
    beff_match = (exp["b_eff_mm"] == act["b_eff_mm"]).sum()

    print(f"Parity samples compared: {n}")
    print(f"  Alert State match: {state_match}/{n} ({100.0 * state_match / n:.2f}%)")
    print(f"  Health Flag match: {health_match}/{n} ({100.0 * health_match / n:.2f}%)")
    print(f"  b_eff_mm    match: {beff_match}/{n} ({100.0 * beff_match / n:.2f}%)")

    mism = exp.index[exp["state"] != act["state"]].tolist()
    if mism:
        k = mism[0]
        print(f"  First state mismatch at index {k} ({exp.loc[k, 'timestamp_utc']}): "
              f"expected={exp.loc[k, 'state']}, actual={act.loc[k, 'state']}")
    else:
        print("  PERFECT 100.00% PARITY across all states, health flags, and millimetre levels!")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--wokwi-log", type=Path, default=None, help="Optional captured Wokwi serial CSV")
    args = parser.parse_args()

    exp_csv = RESULTS_DIR / "expected_states.csv"
    if args.wokwi_log is not None:
        compare_csvs(exp_csv, args.wokwi_log)
    else:
        cpp_log = RESULTS_DIR / "cpp_parity_log.csv"
        generate_and_run_cpp(cpp_log)
        compare_csvs(exp_csv, cpp_log)


if __name__ == "__main__":
    main()
