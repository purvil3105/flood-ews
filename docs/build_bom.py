"""Bill of materials v2 and yearly running cost. Single source of truth for every price in the docs.

Run:  python docs/build_bom.py    -> docs/bom.csv, docs/yearly_cost.csv (and prints the totals)

Prices are INR including 18 % GST (where a seller showed a price before GST, it is multiplied by 1.18 and
the note says so). "Checked" = the page was opened on the date shown. "Index only" = the seller page was
rate-limited or blocked for the automated check and the price comes from a search-engine copy of that
page: OPEN THESE IN A BROWSER on the submission day and update the price. Local items have no web
seller; their price is an estimate for a district town in Uttarakhand and is marked as such.
"""

from __future__ import annotations

import csv
from pathlib import Path

DOCS_DIR = Path(__file__).resolve().parent
DATE = "2026-12-03"
CAP = 25000

PROBOTS_CTRL_URL = ("https://probots.co.in/12v-24v-10a-pwm-solar-charge-controller-intelligent-digital-lcd-"
                    "battery-charger-dual-usb-output.html")

# (subsystem, item, exact model / spec, qty, unit_inr_incl_gst, seller, link, verification)
BOM = [
    ("Sensing (end A)", "Ultrasonic water-level sensor",
     "JSN-SR04T waterproof probe, 25-450 cm, on a drop bracket with its face at HFL + 0.5 m", 1, 345,
     "Robocraze", "https://robocraze.com/products/waterproof-ultrasonic-sensor", "Checked, in stock"),
    ("Sensing (end A)", "Air-temperature probe (speed-of-sound correction)",
     "DS18B20 waterproof probe, in the shaded air gap beside the sensor (0.17 %/degC = up to 0.2 m error uncorrected)", 1, 70,
     "Robocraze", "https://robocraze.com/products/ds18b20-waterproof-digital-thermometer-sensor-probe", "Checked"),
    ("Controllers", "Microcontroller, one per bridge end", "ESP32-WROOM-32 30-pin dev board", 2, 442,
     "Robocraze", "https://robocraze.com/products/nodemcu-32-wifi-bluetooth-esp32-development-board30-pin", "Checked"),
    ("Comms (end A)", "4G LTE Cat-1 modem (India bands B1/B3/B5/B8/B40/B41) with SMS",
     "SIMCom A7670C breakout", 1, 1700,
     "Robocraze (sold out on check); budgeted at the next seller's price", "https://robocraze.com/products/a7670c-gsm-4g-breakout-board-adiy",
     "Index only: Robocraze Rs 1,234-1,349 but sold out; theengineerstore.in / vishaworld about Rs 1,700 incl."),
    ("Comms (end A)", "External 4G antenna on the parapet post (weak signal)", "2G/3G/4G LTE SMA-male antenna", 1, 102,
     "Robocraze", "https://robocraze.com/products/4g-sma-antenna-with-2g-3g-4g-support", "Checked; showed a sold-out flag"),
    ("Comms (end A)", "Antenna pigtail", "IPEX1 (u.FL) to SMA-female, 15 cm, RG1.13", 1, 74,
     "electronicscomp", "https://www.electronicscomp.com/15cm-ipex1-to-sma-female-connector-cable-11mm-rg113",
     "Checked: Rs 62.40 + GST"),
    ("Comms (end A to end B)", "LoRa link across the bridge, licence-free 865-867 MHz (India)",
     "Ebyte E220-900M22S (22 dBm), configured to a channel in 865-867 MHz", 2, 359,
     "Hubtronics", "https://hubtronics.in/e220-900m22s", "Checked"),
    ("Comms (end A to end B)", "LoRa antennas", "TX868-JZ-5 868 MHz antenna", 2, 146,
     "Hubtronics", "https://hubtronics.in/tx868-jz-5", "Checked"),
    ("Comms (end A)", "SIM + 1-year data and SMS plan",
     "BSNL PV 1198: 365 days, 3 GB/month, 30 SMS/month (need about 6 MB/month + under 15 alert SMS/month)", 1, 1198,
     "BSNL", "https://www.chennai.bsnl.co.in/mobile_tarrifs/Plan_Vouchers_12_04_2025.pdf",
     "Index only (BSNL circle tariff PDF). Choose the operator with signal at the site; Airtel 365-day 30 GB is Rs 2,249"),
    ("Outputs (both ends)", "Red 'BRIDGE CLOSED' beacon", "Promax 12 V red LED strobe, round tower, 70 mA, no hooter (fit under the sign hood)", 2, 599,
     "Probots", "https://probots.co.in/promax-12v-red-strobe-warning-round-tower-light-flashing.html", "Checked, in stock"),
    ("Outputs (both ends)", "Amber 'CAUTION' beacon", "Promax 12 V yellow LED strobe, small tower, IP44, 70 mA, no hooter", 2, 899,
     "Probots", "https://probots.co.in/promax-12v-yellow-strobe-warning-small-tower-light-flashing-ip44.html", "Checked, in stock"),
    ("Outputs (both ends)", "Barrier release latch", "12 V DC solenoid lock, 600 mA, trips the drop-arm catch (2 s pulse)", 2, 310,
     "Robocraze", "https://robocraze.com/products/12v-dc-lock-electric-solenoid-assembly",
     "Index only (rate-limited): Rs 310; Zbotic equivalent Rs 346.92 incl."),
    ("Outputs (both ends)", "Load switches (2 beacons + latch per end)", "D4184 MOSFET module, 15 A low-side", 6, 70,
     "electronicscomp", "https://www.electronicscomp.com/d4184-mosfet-control-module-replacement-relay", "Checked: Rs 59 + GST"),
    ("Outputs (both ends)", "Engineer reset / acknowledge button (inside box)", "PBS-11B 12 mm momentary push button", 2, 19,
     "Robocraze", "https://robocraze.com/products/red-pbs-11b-2pin-12mm-no-lock-push-button-momentary-switch-3a-250v",
     "Index only: v1 price, not re-checked"),
    ("Outputs (both ends)", "Signboard", "600 x 450 mm retro-reflective sign on 3 mm ACP: 'FLOOD WARNING - AMBER FLASHING: CAUTION - RED FLASHING: BRIDGE CLOSED'", 2, 500,
     "Local sign maker", "Local quotation", "Estimate"),
    ("Power (both ends)", "Solar panel", "Solar Universe India 20 W polycrystalline, with lead", 2, 1159,
     "Moglix", "https://www.moglix.com/solar-universe-india-20w-polycrystalline-solar-panel-with-5m-wire-20w-spv-5mw/mp/msnekpqx0vmy52",
     "Checked: Rs 1,103 + GST; Voc not listed (alt: Clare Solar 20 W on Flipkart Rs 1,833)"),
    ("Power (end A)", "Battery, main node", "EnerRocket ES 12-12, 12 V 12 Ah AGM VRLA (144 Wh)", 1, 1850,
     "Moglix", "https://www.moglix.com/enerrocket-12v-12ah-smf-battery-for-ups-telecom-medical-equipment-other-applications-es-12-12/mp/msn4k6zx7328kq",
     "Checked: 'available on request' (alt: Amaid 12 Ah on Flipkart Rs 1,972)"),
    ("Power (end B)", "Battery, far-end node", "12 V 9 Ah sealed lead-acid (108 Wh), EC-0967", 1, 1533,
     "electronicscomp", "https://www.electronicscomp.com/12v-9ah-rechargeable-lead-acid-battery", "Checked: Rs 1,299 + GST, 127 in stock"),
    ("Power (both ends)", "Charge controller (lead-acid, matches the battery)", "12/24 V 10 A PWM solar charge controller, LCD, dual USB, PV input < 50 V (lead-acid profile)", 2, 379,
     "Probots", PROBOTS_CTRL_URL, "Checked: Rs 321.19 + GST, in stock"),
    ("Power (both ends)", "Battery fuse (3 A, at the battery)", "5 x 20 mm inline fuse holder with leads, 5 A", 2, 12,
     "Hubtronics", "https://hubtronics.in/5x20mm-inline-fuse-holder", "Index only: Rs 10 + GST"),
    ("Power (both ends)", "12 V to 5 V converter", "LM2596 buck module (no display)", 2, 59,
     "Hubtronics", "https://hubtronics.in/lm2596-m", "Checked"),
    ("Power (both ends)", "Surge clamp on the 12 V input", "SMCJ16A 1500 W TVS diode", 2, 10,
     "Evelta", "https://evelta.com/smcj16a-16v-1500w-esd-suppressor-tvs-diode-2pin-smc-do-214ab/", "Checked (stock unclear)"),
    ("Enclosures & wiring", "Electronics enclosure", "IP65 ABS junction box 240 x 120 x 75 mm, with a PG9 breather", 2, 455,
     "Quartz Components", "https://quartzcomponents.com/products/ip65-waterproof-abs-plastic-junction-box-240x120x75-mm-with-mounting-holes",
     "Index only (rate-limited)"),
    ("Enclosures & wiring", "Cable glands", "PG9 IP68 nylon gland", 8, 5,
     "Quartz Components", "https://quartzcomponents.com/products/pg9-cable-gland-connector-dia-15mm-plastic-nylon-gland-black", "Index only"),
    ("Enclosures & wiring", "Outdoor cable (beacons, latch, battery box)", "GVD 1 sq mm 2-core black FR PVC flexible copper cable, 10 m coil (panels already include 5 m leads)", 1, 459,
     "Moglix",
     "https://www.moglix.com/gvd-1-sqmm-black-2-core-fr-pvc-flexible-stranded-insulated-copper-wire-for-home-domestic-industrial-use-length-10-m/mp/msne9j8e3n709d",
     "Checked 2026-12-05: Rs 459 incl. GST (10 m coil, in stock; 20 m coil also Rs 819)"),
    ("Enclosures & wiring", "Small parts", "Glass fuses, terminal blocks, perfboard, divider resistors, silica gel, conformal coat", 1, 330,
     "Local electronics shop", "Local purchase", "Estimate"),
    ("Fabrication (local)", "Sensor drop bracket", "GI angle arm, 1.5 m reach past the parapet, U-clamps, sun/rain hood over the sensor", 1, 800,
     "Local fabricator", "Local quotation", "Estimate"),
    ("Fabrication (local)", "Drop-arm barrier, one per end", "2.5 m light aluminium/PVC arm with red-white reflective tape, pivot, counterweight, rest post, latch catch", 2, 700,
     "Local fabricator", "Local quotation", "Estimate"),
    ("Fabrication (local)", "Battery box, one per end", "Vented, lockable, powder-coated MS pole-mount box (street-light type): lead-acid must not share the sealed electronics box", 2, 500,
     "Local fabricator", "Local quotation", "Estimate"),
    ("Fabrication (local)", "Mounting hardware", "Clamps/brackets for panels, beacons, signs and antenna on existing parapet posts", 1, 500,
     "Local fabricator", "Local quotation", "Estimate"),
    ("Installation", "Field installation and commissioning",
     "2 technicians x 1 day (nodes pre-assembled and bench-tested) + transport; the bridge owner provides traffic control and access", 1, 2200,
     "Local technicians", "Labour estimate", "Estimate"),
]

YEARLY = [
    ("Connectivity", "SIM plan renewal", "Annual", 1198, "BSNL PV 1198 (Rs 2,249 if Airtel is the only operator with signal)"),
    ("Power", "Lead-acid battery replacement (amortised)", "Every 2.5 years", round((1850 + 1533) / 2.5),
     "AGM life is short in Indian summer heat; LiFePO4 (about Rs 3,000 per 12 Ah) lasts longer and is the first upgrade"),
    ("Sensing", "Ultrasonic sensor replacement (amortised)", "Every 2 years", round(345 / 2), "Condensation/corrosion swap; keep one spare"),
    ("Maintenance", "Pre-monsoon visit (May)", "Annual", 800,
     "Clean panel and sensor face, test beacons and latch release, check seals, battery voltage under load"),
    ("Maintenance", "Barrier re-arm after each closure", "About 5 times a year", 0,
     "Done by the highway patrol/engineer who inspects the bridge before reopening (part of their duty)"),
    ("Spares", "Fuses, glands, MOSFET module, beacon spare pool", "Annual allowance", 300, "Consumables"),
]


def main() -> None:
    rows = []
    total = 0
    for sub, item, model, qty, unit, seller, link, ver in BOM:
        line = int(round(qty * unit))
        total += line
        rows.append([sub, item, model, qty, unit, line, seller, link, DATE, ver])
    with open(DOCS_DIR / "bom.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Subsystem", "Item", "Exact model / spec", "Qty", "Unit price (INR incl. GST)", "Line total (INR)",
                    "Seller", "Link", "Date checked", "Verification"])
        w.writerows(rows)
        w.writerow(["TOTAL", "Installed system, both bridge ends, 1 year of data", "-", "-", "-", total, "-", "-", DATE,
                    f"Cap Rs {CAP:,}: headroom Rs {CAP - total:,}"])
    yr_total = sum(r[3] for r in YEARLY)
    with open(DOCS_DIR / "yearly_cost.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Category", "Item", "Frequency", "Annual cost (INR)", "Notes"])
        w.writerows(YEARLY)
        w.writerow(["TOTAL", "Running cost from year 2", "-", yr_total, f"About Rs {yr_total / 12:.0f} per month"])

    by_sub: dict[str, int] = {}
    for r in rows:
        key = r[0].split(" (")[0]
        by_sub[key] = by_sub.get(key, 0) + r[5]
    print(f"BOM v2 total: Rs {total:,} (cap Rs {CAP:,}, headroom Rs {CAP - total:,}); {len(rows)} lines")
    for k, v in by_sub.items():
        print(f"  {k:<22} Rs {v:>6,}  ({100 * v / total:4.1f} %)")
    idx = sum(1 for r in rows if r[9].startswith("Index only"))
    est = sum(1 for r in rows if r[9] == "Estimate")
    print(f"  lines to open in a browser (index only): {idx}; local estimates: {est}")
    print(f"Yearly running cost from year 2: Rs {yr_total:,}")


if __name__ == "__main__":
    main()
