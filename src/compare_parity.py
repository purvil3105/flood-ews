"""Compile & run the C++ firmware logic (wokwi/flood_logic.h) natively with g++ and compare it with Python.

This checks the C++ logic itself; to check a real Wokwi run, capture its serial output.

Options:
    --docker                 compile and run inside a Linux container (alpine + g++). Use this on Windows,
                             where Smart App Control blocks freshly compiled .exe files.
    --wokwi-log FILE.csv     compare a captured Wokwi serial log instead of the native run.
    --full-record            also replay the WHOLE 5-year faulty record (175k samples) through the C++ in
                             full (Run B) and bridge-only (Run C) modes and compare every sample.
"""

from __future__ import annotations

import argparse
import io
import subprocess
from pathlib import Path

import pandas as pd

from utils import PROJECT_ROOT

WOKWI_DIR = PROJECT_ROOT / "wokwi"
RESULTS_DIR = PROJECT_ROOT / "results"
BUILD_DIR = PROJECT_ROOT / "build"          # test harnesses live here, NOT in wokwi/ (Arduino would compile their main())
CPP_HARNESS = BUILD_DIR / "parity_runner.cpp"


def generate_and_run_cpp(out_csv: Path, docker: bool = False) -> bool:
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
    BUILD_DIR.mkdir(exist_ok=True)
    CPP_HARNESS.write_text(cpp_src, encoding="utf-8")
    if docker:
        cmd = ["docker", "run", "--rm", "-v", f"{WOKWI_DIR.resolve()}:/w:ro", "-v", f"{BUILD_DIR.resolve()}:/b:ro",
               "alpine:3.20", "sh", "-c",
               "apk add --no-cache g++ >/dev/null 2>&1 && "
               "g++ -std=c++11 -O2 -Wall -Wextra -I/w /b/parity_runner.cpp -o /tmp/parity && /tmp/parity"]
        res = subprocess.run(cmd, capture_output=True, text=True, check=True)
        out_csv.write_text(res.stdout, encoding="utf-8")
        if res.stderr.strip():
            print(res.stderr.strip())
        return True
    exe_path = BUILD_DIR / "parity_runner.exe"
    cmd = ["g++", "-std=c++11", "-O2", f"-I{WOKWI_DIR}", str(CPP_HARNESS), "-o", str(exe_path)]
    subprocess.run(cmd, check=True)
    res = subprocess.run([str(exe_path)], capture_output=True, text=True, check=True)
    out_csv.write_text(res.stdout, encoding="utf-8")
    return True


STREAM_SRC = r"""#include <cstdio>
#include <cstring>
#include "config.h"
#include "flood_logic.h"
int main(int argc, char** argv) {
  const bool full = !(argc > 1 && std::strcmp(argv[1], "local") == 0);
  AlertState st;
  long b, u, r;
  while (std::scanf("%ld,%ld,%ld", &b, &u, &r) == 3) {
    StepResult res = step_alert_logic(st, (int32_t)b, (int32_t)u, (int32_t)r, full);
    std::printf("%d,%s,%d\n", res.state, health_name(res.health), (int)res.b_eff_mm);
  }
  return 0;
}
"""


def full_record_parity(docker: bool) -> bool:
    """Replay the whole faulty record through Python and C++ (full and local mode); compare every sample."""
    import numpy as np
    from alert_logic import AlertConfig
    from evaluate import rain6_tenth_mm, run_simulation, sensor_codes
    from utils import load_config

    cfg = load_config()
    df = pd.read_csv(PROJECT_ROOT / "data" / "processed" / "wharfe_faulty_15min.csv",
                     parse_dates=["timestamp_utc"], index_col="timestamp_utc")
    BUILD_DIR.mkdir(exist_ok=True)
    src = BUILD_DIR / "stream_runner.cpp"
    src.write_text(STREAM_SRC, encoding="utf-8")
    ok_all = True
    for mode in ("full", "local"):
        acfg = AlertConfig.from_dict(cfg, mode=mode)
        b = sensor_codes(df["bridge_faulty_m"].to_numpy(dtype=float), acfg.sensor_floor_mm)
        uv = df["upstream_m"].to_numpy(dtype=float)
        u = np.where(np.isnan(uv), -1, np.round(np.nan_to_num(uv) * 1000.0)).astype(np.int64)
        r = rain6_tenth_mm(df)
        stdin = "\n".join(f"{x},{y},{z}" for x, y, z in zip(b, u, r)) + "\n"
        if docker:
            cmd = ["docker", "run", "--rm", "-i", "-v", f"{WOKWI_DIR.resolve()}:/w:ro", "-v", f"{BUILD_DIR.resolve()}:/b:ro",
                   "alpine:3.20", "sh", "-c",
                   "apk add --no-cache g++ >/dev/null 2>&1 && g++ -std=c++11 -O2 -Wall -Wextra -I/w /b/stream_runner.cpp "
                   f"-o /tmp/s && /tmp/s {mode}"]
        else:
            exe = BUILD_DIR / "stream_runner.exe"
            subprocess.run(["g++", "-std=c++11", "-O2", f"-I{WOKWI_DIR}", str(src), "-o", str(exe)], check=True)
            cmd = [str(exe), mode]
        out = subprocess.run(cmd, input=stdin, capture_output=True, text=True, check=True).stdout.split()
        cpp = pd.DataFrame([ln.split(",") for ln in out], columns=["state", "health", "b_eff_mm"])
        py = run_simulation(df, acfg, "bridge_faulty_m")
        n = len(py)
        st_ok = int((cpp["state"].astype(int).to_numpy() == py["state"].to_numpy()).sum())
        h_ok = int((cpp["health"].to_numpy() == py["health"].to_numpy()).sum())
        be_ok = int((cpp["b_eff_mm"].astype(int).to_numpy() == np.round(py["b_eff_m"].to_numpy() * 1000).astype(int)).sum())
        print(f"Full record, {mode} mode: {len(cpp)}/{n} samples; state {st_ok}/{n}, health {h_ok}/{n}, b_eff {be_ok}/{n}")
        ok_all &= len(cpp) == n and st_ok == n and h_ok == n and be_ok == n
    print("  FULL-RECORD PARITY: " + ("100% in both modes" if ok_all else "MISMATCH - see counts above"))
    return ok_all


def compare_csvs(expected_csv: Path, actual_csv: Path) -> None:
    exp = pd.read_csv(expected_csv)
    # A copied Wokwi Serial Monitor log may start with ESP32 boot lines: start at the CSV header
    lines = actual_csv.read_text(encoding="utf-8", errors="replace").splitlines()
    start = next((i for i, ln in enumerate(lines) if ln.strip().startswith("index,")), None)
    if start is None:
        raise SystemExit(f"{actual_csv}: no 'index,timestamp_utc,...' header line found")
    act = pd.read_csv(io.StringIO("\n".join(lines[start:])), on_bad_lines="skip")
    act = act[pd.to_numeric(act["index"], errors="coerce").notna()].copy()   # drop LIVE rows if any
    act["index"] = act["index"].astype(int)
    act = act.drop_duplicates("index", keep="first")                       # replay loops in Wokwi
    # Match by sample index, so a log that starts mid-replay still lines up
    exp = exp[exp["index"].isin(act["index"])].sort_values("index").reset_index(drop=True)
    act = act.set_index("index").loc[exp["index"]].reset_index()
    act["state"] = act["state"].astype(int)
    act["b_eff_mm"] = act["b_eff_mm"].astype(int)
    n = len(exp)
    if n == 0:
        raise SystemExit("No replay samples in the log matched results/expected_states.csv")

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
    parser.add_argument("--docker", action="store_true", help="Compile/run the C++ in a Linux container")
    parser.add_argument("--full-record", action="store_true", help="Also compare the whole 5-year record")
    args = parser.parse_args()

    exp_csv = RESULTS_DIR / "expected_states.csv"
    if args.wokwi_log is not None:
        compare_csvs(exp_csv, args.wokwi_log)
    else:
        cpp_log = RESULTS_DIR / "cpp_parity_log.csv"
        generate_and_run_cpp(cpp_log, docker=args.docker)
        compare_csvs(exp_csv, cpp_log)
        if args.full_record:
            full_record_parity(args.docker)


if __name__ == "__main__":
    main()
