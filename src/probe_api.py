"""Quick probe to inspect UK EA Hydrology and Open-Meteo API schemas."""

import json
import requests

EA_BASE = "https://environment.data.gov.uk/hydrology"


def main() -> None:
    print("--- Probing UK EA stations ---")
    r = requests.get(f"{EA_BASE}/id/stations.json", params={"observedProperty": "waterLevel", "_limit": 3}, timeout=30)
    r.raise_for_status()
    data = r.json()
    print("Top keys:", list(data.keys()))
    items = data.get("items", [])
    print(f"Returned {len(items)} stations. Sample 0:")
    print(json.dumps(items[0], indent=2)[:1500])

    print("\n--- Probing UK EA measures (waterLevel, period=900) ---")
    r2 = requests.get(
        f"{EA_BASE}/id/measures.json",
        params={"observedProperty": "waterLevel", "period": 900, "_limit": 3},
        timeout=30,
    )
    r2.raise_for_status()
    m_items = r2.json().get("items", [])
    print(f"Returned {len(m_items)} measures. Sample 0:")
    print(json.dumps(m_items[0], indent=2)[:1200])

    if m_items:
        m_id = m_items[0]["@id"].split("/")[-1]
        print(f"\n--- Probing readings CSV for {m_id} ---")
        r3 = requests.get(
            f"{EA_BASE}/id/measures/{m_id}/readings.csv",
            params={"mineq-date": "2024-01-01", "maxeq-date": "2024-01-02", "_limit": 5},
            timeout=30,
        )
        print("Status:", r3.status_code)
        print(r3.text[:600])


if __name__ == "__main__":
    main()
