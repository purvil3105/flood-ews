"""Download River Wharfe 15-min gauge levels (UK EA) and hourly rainfall (Open-Meteo)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

from utils import PROJECT_ROOT, load_config

EA_BASE = "https://environment.data.gov.uk/hydrology"
OPEN_METEO_ARCHIVE = "https://archive-api.open-meteo.com/v1/archive"
RAW_DIR = PROJECT_ROOT / "data" / "raw"


def download_ea_year(measure_id: str, year: int, out_path: Path, force: bool = False) -> str:
    url = f"{EA_BASE}/id/measures/{measure_id}/readings.csv"
    params = {"mineq-date": f"{year}-01-01", "maxeq-date": f"{year}-12-31", "_limit": 50000}
    req_url = requests.Request("GET", url, params=params).prepare().url or url

    if out_path.exists() and not force:
        return req_url

    # Reuse screening cache if already downloaded
    cache_candidate = RAW_DIR / "screen_cache" / "readings" / f"{measure_id}_{year}-01-01_{year}-12-31.csv"
    if cache_candidate.exists() and not force:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(cache_candidate.read_text(encoding="utf-8"), encoding="utf-8")
        return req_url

    resp = requests.get(url, params=params, timeout=90)
    resp.raise_for_status()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(resp.text, encoding="utf-8")
    return req_url


def download_open_meteo_year(lat: float, lon: float, year: int, out_path: Path, force: bool = False) -> str:
    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": f"{year}-01-01",
        "end_date": f"{year}-12-31",
        "hourly": "precipitation,rain,temperature_2m",
        "timezone": "UTC",
    }
    req_url = requests.Request("GET", OPEN_METEO_ARCHIVE, params=params).prepare().url or OPEN_METEO_ARCHIVE
    if out_path.exists() and not force:
        return req_url

    resp = requests.get(OPEN_METEO_ARCHIVE, params=params, timeout=60)
    resp.raise_for_status()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(resp.json(), indent=2), encoding="utf-8")
    return req_url


def fetch_all(force: bool = False) -> dict[str, Any]:
    cfg = load_config()
    start_year = int(str(cfg["data"]["start_date"])[:4])
    end_year = int(str(cfg["data"]["end_date"])[:4])

    br = cfg["stations"]["bridge"]
    up = cfg["stations"]["upstream"]

    urls: list[str] = []
    for yr in range(start_year, end_year + 1):
        print(f"Fetching year {yr}...")
        urls.append(download_ea_year(br["measure_id"], yr, RAW_DIR / f"bridge_{yr}.csv", force=force))
        urls.append(download_ea_year(up["measure_id"], yr, RAW_DIR / f"upstream_{yr}.csv", force=force))
        urls.append(download_open_meteo_year(br["lat"], br["lon"], yr, RAW_DIR / f"rain_bridge_{yr}.json", force=force))
        urls.append(download_open_meteo_year(up["lat"], up["lon"], yr, RAW_DIR / f"rain_upstream_{yr}.json", force=force))

    provenance = {
        "downloaded_utc": datetime.now(timezone.utc).isoformat(),
        "river": cfg["stations"]["river_name"],
        "bridge_station": br,
        "upstream_station": up,
        "uk_ea_licence": "Open Government Licence v3.0 (Contains Environment Agency information)",
        "open_meteo_licence": "CC-BY 4.0 (ERA5 / Open-Meteo Historical Weather API)",
        "urls": urls,
    }
    (RAW_DIR / "provenance.json").write_text(json.dumps(provenance, indent=2), encoding="utf-8")
    print(f"Saved raw files and provenance to {RAW_DIR}")
    return provenance


if __name__ == "__main__":
    fetch_all()
