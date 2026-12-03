"""Screen UK Environment Agency river gauge pairs for Case 1 Flood EWS.

Workflow:
1. Fetch and cache UK EA station catalog and 15-min (900s) water-level measures.
2. Pair non-tidal active river gauges on the same river 10-50 km apart.
3. Stage 1: Fetch a 7-month winter flood window (2023-10-01 to 2024-04-30) to filter
   out low-variance, gappy, zero-lag, or poorly correlated pairs.
4. Stage 2: Fetch full 5-year records (2021-01-01 to 2025-12-31) for the top pairs
   and compute the full river-selection scorecard.
"""

from __future__ import annotations

import argparse
import io
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import requests

from utils import PROJECT_ROOT, haversine_km

EA_BASE = "https://environment.data.gov.uk/hydrology"
CACHE_DIR = PROJECT_ROOT / "data" / "raw" / "screen_cache"
RESULTS_DIR = PROJECT_ROOT / "results"

EXCLUDE_RIVER_WORDS = (
    "tidal",
    "estuary",
    "sea",
    "dock",
    "canal",
    "reservoir",
    "lake",
    "harbour",
    "harbor",
    "coast",
)


def fetch_json_cached(url: str, params: dict[str, Any], cache_path: Path) -> dict[str, Any]:
    if cache_path.exists():
        with open(cache_path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    resp = requests.get(url, params=params, timeout=60)
    resp.raise_for_status()
    data = resp.json()
    with open(cache_path, "w", encoding="utf-8") as fh:
        json.dump(data, fh)
    return data


def fetch_readings_csv(measure_id: str, start_date: str, end_date: str) -> pd.DataFrame:
    """Download 15-min readings CSV for [start_date, end_date] with local caching."""
    cache_file = CACHE_DIR / "readings" / f"{measure_id}_{start_date}_{end_date}.csv"
    if cache_file.exists():
        text = cache_file.read_text(encoding="utf-8")
    else:
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        url = f"{EA_BASE}/id/measures/{measure_id}/readings.csv"
        params = {"mineq-date": start_date, "maxeq-date": end_date, "_limit": 50000}
        resp = requests.get(url, params=params, timeout=60)
        resp.raise_for_status()
        text = resp.text
        cache_file.write_text(text, encoding="utf-8")

    if not text.strip():
        return pd.DataFrame(columns=["dateTime", "value", "quality"])
    df = pd.read_csv(io.StringIO(text), usecols=lambda c: c in {"dateTime", "value", "quality"})
    return df


def fetch_multi_year_series(measure_id: str, start_year: int, end_year: int) -> pd.Series:
    """Fetch yearly chunks and return a clean 15-min UTC Series of valid water levels (m)."""
    frames = []
    for yr in range(start_year, end_year + 1):
        try:
            df = fetch_readings_csv(measure_id, f"{yr}-01-01", f"{yr}-12-31")
            if not df.empty:
                frames.append(df)
        except Exception as exc:
            print(f"    Warning: {measure_id} year {yr} failed: {exc}")
    if not frames:
        return pd.Series(dtype=float)

    raw = pd.concat(frames, ignore_index=True)
    return to_15min_series(raw, f"{start_year}-01-01T00:00:00Z", f"{end_year}-12-31T23:45:00Z")


def to_15min_series(df: pd.DataFrame, start_ts: str, end_ts: str) -> pd.Series:
    """Parse timestamps to UTC, keep Good/Estimated/Unchecked (exclude Missing/Suspect/Rejected), resample to 15-min."""
    if df.empty:
        idx = pd.date_range(start_ts, end_ts, freq="15min", tz="UTC")
        return pd.Series(np.nan, index=idx, dtype=float)

    work = df.copy()
    work["dt"] = pd.to_datetime(work["dateTime"], utc=True, errors="coerce")
    work["val"] = pd.to_numeric(work["value"], errors="coerce")
    if "quality" in work.columns:
        bad_q = work["quality"].astype(str).str.lower().isin({"missing", "suspect", "rejected", "bad"})
        work.loc[bad_q, "val"] = np.nan
    work = work.dropna(subset=["dt"]).sort_values("dt").drop_duplicates(subset=["dt"], keep="last")
    s = work.set_index("dt")["val"]
    idx = pd.date_range(start_ts, end_ts, freq="15min", tz="UTC")
    return s.reindex(idx)


def _is_active_nontidal_river_station(st: dict[str, Any]) -> bool:
    river = str(st.get("riverName") or "").strip()
    label = str(st.get("label") or "").strip()
    if not river:
        return False
    combined = f"{river} {label}".lower()
    if any(w in combined for w in EXCLUDE_RIVER_WORDS):
        return False

    types = st.get("type") or []
    type_str = " ".join(str(t.get("@id", t) if isinstance(t, dict) else t) for t in types).lower()
    if any(w in type_str for w in ("tidal", "coastal", "groundwater", "borehole")):
        return False

    statuses = st.get("status") or []
    if statuses:
        st_str = " ".join(str(s.get("@id", s) if isinstance(s, dict) else s) for s in statuses).lower()
        if "closed" in st_str or "suspended" in st_str:
            return False

    return st.get("lat") is not None and st.get("long") is not None


def build_candidate_pairs() -> list[dict[str, Any]]:
    """Build same-river gauge pairs 10-50 km apart with 15-min level measures."""
    stations_data = fetch_json_cached(
        f"{EA_BASE}/id/stations.json",
        {"observedProperty": "waterLevel", "_limit": 20000},
        CACHE_DIR / "uk_ea_stations.json",
    )
    measures_data = fetch_json_cached(
        f"{EA_BASE}/id/measures.json",
        {"observedProperty": "waterLevel", "period": 900, "_limit": 20000},
        CACHE_DIR / "uk_ea_measures_900.json",
    )

    # Map station URI/id -> best 15-min level measure
    station_to_measure: dict[str, str] = {}
    for m in measures_data.get("items", []):
        if m.get("parameter") != "level" or m.get("unitName") != "m":
            continue
        st_ref = m.get("station")
        st_id = st_ref.get("@id") if isinstance(st_ref, dict) else st_ref
        if not st_id:
            continue
        m_id = str(m.get("notation") or m["@id"].split("/")[-1])
        # Prefer qualified instantaneous measure
        prev = station_to_measure.get(st_id)
        if prev is None or ("-i-900-m-qualified" in m_id and "-i-900-m-qualified" not in prev):
            station_to_measure[st_id] = m_id

    by_river: dict[str, list[dict[str, Any]]] = {}
    for st in stations_data.get("items", []):
        if not _is_active_nontidal_river_station(st):
            continue
        st_uri = st.get("@id", "")
        m_id = station_to_measure.get(st_uri)
        if not m_id:
            continue
        river_key = " ".join(str(st["riverName"]).strip().lower().split())
        by_river.setdefault(river_key, []).append(
            {
                "station_id": st.get("notation") or st_uri.split("/")[-1],
                "measure_id": m_id,
                "label": st.get("label", ""),
                "river": str(st["riverName"]).strip(),
                "lat": float(st["lat"]),
                "lon": float(st["long"]),
                "catchment_area": st.get("catchmentArea"),
            }
        )

    pairs: list[dict[str, Any]] = []
    for river_key, sts in by_river.items():
        if len(sts) < 2:
            continue
        river_pairs = []
        for i in range(len(sts)):
            for j in range(i + 1, len(sts)):
                a, b = sts[i], sts[j]
                dist = haversine_km(a["lat"], a["lon"], b["lat"], b["lon"])
                if 10.0 <= dist <= 50.0:
                    # Prefer 20-40 km distance
                    score = abs(dist - 30.0)
                    river_pairs.append((score, dist, a, b))
        river_pairs.sort(key=lambda x: x[0])
        # Keep up to 4 best-spaced pairs per river for Stage 1 coverage across many UK rivers
        for _, dist, a, b in river_pairs[:4]:
            pairs.append({"river": a["river"], "dist_km": round(dist, 2), "a": a, "b": b})

    return pairs


def compute_rise_lag(sa: pd.Series, sb: pd.Series, max_lag_steps: int = 96) -> tuple[int, float]:
    """Return (lag_steps, corr) where positive lag means sa leads sb (sa is upstream)."""
    da = sa.diff()
    db = sb.diff()
    best_lag = 0
    best_corr = -1.0
    for lag in range(-max_lag_steps, max_lag_steps + 1):
        if lag == 0:
            continue
        shifted_a = da.shift(lag)
        valid = shifted_a.notna() & db.notna()
        if valid.sum() < 500:
            continue
        va = shifted_a[valid].to_numpy()
        vb = db[valid].to_numpy()
        if np.std(va) < 1e-6 or np.std(vb) < 1e-6:
            continue
        c = float(np.corrcoef(va, vb)[0, 1])
        if c > best_corr:
            best_corr = c
            best_lag = lag
    return best_lag, best_corr


def count_events(series: pd.Series, threshold: float, merge_gap_hours: int = 24) -> int:
    """Count distinct threshold exceedance events separated by >= merge_gap_hours below threshold."""
    above = (series >= threshold).fillna(False).to_numpy()
    if not above.any():
        return 0
    gap_steps = merge_gap_hours * 4
    events = 0
    in_event = False
    below_count = 0
    for val in above:
        if val:
            if not in_event:
                events += 1
                in_event = True
            below_count = 0
        else:
            if in_event:
                below_count += 1
                if below_count >= gap_steps:
                    in_event = False
    return events


def evaluate_pair(up_s: pd.Series, br_s: pd.Series, up_meta: dict, br_meta: dict, dist_km: float, lag_steps: int, lag_corr: float) -> dict[str, Any]:
    """Compute the full river-selection scorecard metrics for an oriented (upstream -> bridge) pair."""
    br_valid = br_s.dropna()
    up_valid = up_s.dropna()
    n_total = len(br_s)
    br_miss = 100.0 * (1.0 - len(br_valid) / max(n_total, 1))
    up_miss = 100.0 * (1.0 - len(up_valid) / max(n_total, 1))

    med = float(br_valid.median())
    p98 = float(br_valid.quantile(0.98))
    p995 = float(br_valid.quantile(0.995))
    hfl = float(br_valid.max())
    stage_range = p995 - med

    danger_ev = count_events(br_s, p995, merge_gap_hours=24)
    warn_ev = count_events(br_s, p98, merge_gap_hours=24)

    max_1h_rise = float(br_s.diff(4).max(skipna=True))
    max_3h_rise = float(br_s.diff(12).max(skipna=True))

    # Sanity check for tidal signature (~12.25h = 49 steps vs 6h = 24 steps)
    ac_12h = float(br_valid.autocorr(lag=49)) if len(br_valid) > 100 else 0.0

    return {
        "river": br_meta["river"],
        "upstream_name": up_meta["label"],
        "upstream_id": up_meta["station_id"],
        "upstream_measure": up_meta["measure_id"],
        "bridge_name": br_meta["label"],
        "bridge_id": br_meta["station_id"],
        "bridge_measure": br_meta["measure_id"],
        "dist_km": dist_km,
        "lag_min": abs(lag_steps) * 15,
        "lag_corr_rise": round(lag_corr, 3),
        "years": round(len(br_valid) / (365.25 * 96), 2),
        "bridge_miss_pct": round(br_miss, 2),
        "upstream_miss_pct": round(up_miss, 2),
        "median_m": round(med, 3),
        "warn_p98_m": round(p98, 3),
        "danger_p995_m": round(p995, 3),
        "hfl_m": round(hfl, 3),
        "stage_range_m": round(stage_range, 3),
        "danger_events": danger_ev,
        "warn_events": warn_ev,
        "max_1h_rise_m": round(max_1h_rise, 3),
        "max_3h_rise_m": round(max_3h_rise, 3),
        "autocorr_12h": round(ac_12h, 3),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage1-max-pairs", type=int, default=80, help="Max pairs to fetch in Stage 1")
    parser.add_argument("--stage2-top-k", type=int, default=10, help="Top pairs to evaluate over 5 full years")
    args = parser.parse_args()

    print("Building candidate pairs from UK EA catalog...")
    pairs = build_candidate_pairs()
    print(f"Found {len(pairs)} candidate same-river pairs (10-50 km apart, up to 4 per river).")

    # Stage 1: Winter 2023-2024 flood season quick screen
    s1_start, s1_end = "2023-10-01", "2024-04-30"
    s1_ts0, s1_ts1 = f"{s1_start}T00:00:00Z", f"{s1_end}T23:45:00Z"

    # Sort pairs slightly preferring 20-38 km and upland rivers with catchment area data
    def _pair_prior(p: dict[str, Any]) -> float:
        has_ca = (p["a"].get("catchment_area") is not None) and (p["b"].get("catchment_area") is not None)
        return abs(p["dist_km"] - 28.0) - (5.0 if has_ca else 0.0)

    pairs.sort(key=_pair_prior)
    subset = pairs[: args.stage1_max_pairs]

    print(f"Stage 1: Screening {len(subset)} pairs on {s1_start}..{s1_end}...")
    s1_series: dict[str, pd.Series] = {}
    s1_results = []

    for idx, p in enumerate(subset, 1):
        ma, mb = p["a"]["measure_id"], p["b"]["measure_id"]
        try:
            for m_id in (ma, mb):
                if m_id not in s1_series:
                    df = fetch_readings_csv(m_id, s1_start, s1_end)
                    s1_series[m_id] = to_15min_series(df, s1_ts0, s1_ts1)
        except Exception as exc:
            print(f"  [{idx}/{len(subset)}] {p['river']} failed: {exc}")
            continue

        sa, sb = s1_series[ma], s1_series[mb]
        if sa.notna().mean() < 0.85 or sb.notna().mean() < 0.85:
            continue

        lag_steps, corr = compute_rise_lag(sa, sb, max_lag_steps=96)
        if lag_steps == 0 or corr < 0.30:
            continue

        if lag_steps > 0:
            up_meta, br_meta = p["a"], p["b"]
            up_s, br_s = sa, sb
        else:
            up_meta, br_meta = p["b"], p["a"]
            up_s, br_s = sb, sa

        br_range = float(br_s.quantile(0.995) - br_s.median())
        lag_min = abs(lag_steps) * 15
        if br_range < 1.0 or lag_min < 90:
            continue

        # Heuristic Stage 1 score: reward good lag (>= 120m), strong corr, and large stage range
        s1_score = corr * min(br_range, 4.0) * (1.2 if lag_min >= 120 else 0.7)
        s1_results.append((s1_score, p["dist_km"], up_meta, br_meta, lag_steps, corr))
        print(
            f"  Match: {p['river']} | {up_meta['label']} -> {br_meta['label']} | "
            f"{p['dist_km']} km | lag={lag_min} min (r={corr:.2f}) | range={br_range:.2f} m"
        )

    s1_results.sort(key=lambda x: x[0], reverse=True)
    top = s1_results[: args.stage2_top_k]
    print(f"\nStage 2: Fetching full 5-year (2021-2025) data for top {len(top)} pairs...")

    scorecard_rows = []
    full_cache: dict[str, pd.Series] = {}
    for _, dist_km, up_meta, br_meta, _, _ in top:
        print(f"  Downloading {br_meta['river']}: {up_meta['label']} -> {br_meta['label']}...")
        for meta in (up_meta, br_meta):
            mid = meta["measure_id"]
            if mid not in full_cache:
                full_cache[mid] = fetch_multi_year_series(mid, 2021, 2025)

        up_s = full_cache[up_meta["measure_id"]]
        br_s = full_cache[br_meta["measure_id"]]
        if up_s.notna().mean() < 0.80 or br_s.notna().mean() < 0.80:
            print("    Skipping due to >20% missing over 5 years.")
            continue

        lag_steps, lag_corr = compute_rise_lag(up_s, br_s, max_lag_steps=96)
        if lag_steps < 0:
            # Flip if full 5-year lag disagrees
            up_meta, br_meta = br_meta, up_meta
            up_s, br_s = br_s, up_s
            lag_steps = abs(lag_steps)

        row = evaluate_pair(up_s, br_s, up_meta, br_meta, dist_km, lag_steps, lag_corr)
        scorecard_rows.append(row)

    if not scorecard_rows:
        print("No pairs passed Stage 2 criteria.")
        return

    res_df = pd.DataFrame(scorecard_rows)
    # Rank: prefer lag >= 120 min, danger_events >= 6, low missing %, high rise correlation, stage_range >= 1.5 m
    res_df["rank_score"] = (
        res_df["lag_corr_rise"] * 2.0
        + np.minimum(res_df["stage_range_m"], 4.0) * 0.5
        + np.minimum(res_df["danger_events"], 12) * 0.15
        + np.where(res_df["lag_min"] >= 120, 1.5, 0.0)
        - (res_df["bridge_miss_pct"] + res_df["upstream_miss_pct"]) * 0.1
    )
    res_df = res_df.sort_values("rank_score", ascending=False).reset_index(drop=True)

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out_csv = RESULTS_DIR / "river_screening_scorecard.csv"
    res_df.to_csv(out_csv, index=False)
    print(f"\nSaved scorecard to {out_csv}\n")
    cols = [
        "river",
        "upstream_name",
        "bridge_name",
        "dist_km",
        "lag_min",
        "lag_corr_rise",
        "years",
        "bridge_miss_pct",
        "stage_range_m",
        "danger_events",
        "warn_events",
        "max_1h_rise_m",
        "max_3h_rise_m",
    ]
    print(res_df[cols].to_string(index=False))


if __name__ == "__main__":
    main()
