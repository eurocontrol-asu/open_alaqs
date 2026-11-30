"""Build the default_gate_profiles shipped with OpenALAQS.

Run from the repository root after editing `default_gse.csv`,
`default_emission_factors.csv` or `default_turnarounds.csv`:

    python gse_application/model/database/build_default_gate_profiles.py

It computes the grams per operation of the equipment in
`default_turnarounds.csv` (gate type, aircraft group, arrival or
departure, item, count and, if given, operating time; otherwise the
item's `time` from `default_gse.csv`) with the GSE application's
calculation, and writes the rates and times to
`open_alaqs/database/data/default_gate_profiles.csv` (and its copy in
`gse_application/tests/`). With `--sync` it also replaces the table in
the study template and in the example databases that must match the CSV
(`SYNC_TARGETS`); the test fixtures under `tests/data` and the standalone
validation databases keep the profiles they were made with.

The turnarounds are an illustrative default, not data of one airport:
operating times per turnaround from ACRP Report 149 (2015), Tables 7
and 8, equipment and stands after ICAO Doc 9889 (3rd edition 2023),
Appendix 2 to Chapter 3; see `default_turnarounds.csv` and the README.
"""

import argparse
import csv
import shutil
import sqlite3
import sys
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE.parents[1]
REPO = APP.parent
sys.path.insert(0, str(APP))

from model import emissions  # noqa: E402

PROFILES = REPO / "open_alaqs" / "database" / "data" / "default_gate_profiles.csv"
TEST_COPY = APP / "tests" / "default_gate_profiles.csv"
SYNC_TARGETS = (
    REPO / "open_alaqs" / "core" / "templates" / "project.alaqs",
    REPO / "example" / "training" / "training.alaqs",
    REPO / "example" / "training" / "training_out.alaqs",
    APP / "tests" / "example_db.alaqs",
)
SOURCE = (
    "GSE application defaults: EMEP/EEA Guidebook 2023 factors, "
    "ACRP Report 149 operating times, ICAO Doc 9889 equipment"
)
COLUMNS = (
    "oid",
    "gate_type",
    "ac_group",
    "emis_type",
    "time_unit",
    "op_type",
    "time",
    "emis_unit",
    "co",
    "hc",
    "nox",
    "sox",
    "pm10",
    "source",
)


@dataclass
class Assignment:
    assigned: bool
    gse_obj: dict
    time: float
    count: int = 1
    deterioration_factor: float = 1.0


def _read(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def _assignments(change=None):
    """Assignments of the default turnarounds; `change(item, minutes, count,
    deterioration)` may return other values (sensitivity cases)."""
    equipment = {g["description"]: g for g in _read(HERE / "default_gse.csv")}
    assignments = {}
    for row in _read(HERE / "default_turnarounds.csv"):
        item = dict(equipment[row["description"]])
        minutes = float(row["time"]) if row["time"] else float(item["time"])
        count = int(row["count"])
        deterioration = float(item["deterioration_factor"])
        if change is not None:
            item, minutes, count, deterioration = change(
                item, minutes, count, deterioration
            )
        code = f"{row['ac_group']}/{row['gate_type']}/{row['op_type']}"
        assignments.setdefault(code, []).append(
            Assignment(True, item, minutes, count, deterioration)
        )
    return assignments


def build():
    factors = _read(HERE / "default_emission_factors.csv")
    rows, missing = emissions.calculate(_assignments(), factors)
    if missing:
        raise SystemExit(f"No emission factor for: {missing}")
    profiles = emissions.gate_profile_rows(rows, source=SOURCE)
    for row in profiles:
        # 10 significant digits: the grams change by less than 1e-9.
        for name, _ in emissions.POLLUTANT_FACTORS:
            row[name] = float(f"{row[name]:.10g}")
    return profiles


def _set(**values):
    def change(item, minutes, count, deterioration):
        item = dict(item)
        for key, value in values.items():
            if key in item and item["fuel"] != "Electric":
                item[key] = value(item[key]) if callable(value) else value
        return item, minutes, count, deterioration

    return change


SENSITIVITY_CASES = (
    ("Defaults", None),
    ("All combustion items Stage IIIA", _set(Stage="Stage IIIA")),
    ("All combustion items Stage V", _set(Stage="Stage V")),
    ("Load factors x 0.5", _set(load=lambda v: float(v) * 0.5)),
    ("Load factors x 1.5 (at most 1)", _set(load=lambda v: min(1.0, float(v) * 1.5))),
    (
        "Equipment-minutes x 2 (two units, or time doubled)",
        lambda i, m, c, d: (i, m, c * 2, d),
    ),
    ("Deterioration factor 1.2 (not SOx)", lambda i, m, c, d: (i, m, c, 1.2)),
    (
        "Belt loaders and stairs on gasoline (Pre-Stage I)",
        lambda i, m, c, d: (
            (
                dict(i, fuel="Gasoline", Stage="Pre-Stage I")
                if any(
                    k in i["description"] for k in ("Belt loader", "Passenger Stairs")
                )
                else i
            ),
            m,
            c,
            d,
        ),
    ),
    (
        "GPU replaced by fixed electrical power",
        lambda i, m, c, d: (
            dict(i, fuel="Electric") if i["type"] == "GPU" else i,
            m,
            c,
            d,
        ),
    ),
)
SENSITIVITY_STANDS = (("REMOTE", "JET SMALL"), ("REMOTE", "JET LARGE"))
SENSITIVITY_POLLUTANTS = (("NOx", "nox", 0), ("CO", "co", 0), ("PM10", "pm10", 1))


def sensitivity():
    """Markdown table: NOx, CO and PM10 grams per turnaround (arrival plus
    departure, GSE plus GPU) for each case and stand."""
    factors = _read(HERE / "default_emission_factors.csv")
    header = "| Case | " + " | ".join(
        f"{g.title()} {a.title()} {p}"
        for g, a in SENSITIVITY_STANDS
        for p, _, _ in SENSITIVITY_POLLUTANTS
    )
    n = len(SENSITIVITY_STANDS) * len(SENSITIVITY_POLLUTANTS)
    lines = [header + " |", "|---" + "|---:" * n + "|"]
    for label, change in SENSITIVITY_CASES:
        rows, missing = emissions.calculate(_assignments(change), factors)
        if missing:
            raise SystemExit(f"{label}: {missing}")
        cells = []
        for gate_type, ac_group in SENSITIVITY_STANDS:
            sel = [
                r
                for r in rows
                if (r["gate_type"], r["ac_group"]) == (gate_type, ac_group)
            ]
            for _, name, decimals in SENSITIVITY_POLLUTANTS:
                cells.append(f"{sum(r[name] for r in sel):.{decimals}f}")
        lines.append(f"| {label} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


# ICAO Doc 9889 (3rd ed., 2023), Table 3-A2-4, Zurich Airport, GSE
# technology 2005 to 2020, per cycle: CO2 and NOx in kg.
ZURICH_2005_2020 = {"narrow": (17.2, 0.150), "wide": (41.5, 0.400)}
FUEL_CHECK_STANDS = (
    ("PIER", "JET SMALL", "narrow"),
    ("REMOTE", "JET SMALL", "narrow"),
    ("PIER", "JET LARGE", "wide"),
    ("REMOTE", "JET LARGE", "wide"),
)


def fuel_check():
    """Markdown table: fuel, CO2 and NOx per turnaround (arrival plus
    departure, GSE plus GPU) against Zurich's CO2 and NOx (ICAO Doc 9889
    Table 3-A2-4). Zurich's fuel is its CO2 divided by 3.16 kg/kg (diesel,
    ICAO Table 3-A2-5), an approximation for its mixed fleet."""
    factors = _read(HERE / "default_emission_factors.csv")
    rows, missing = emissions.calculate(_assignments(), factors)
    if missing:
        raise SystemExit(missing)
    lines = [
        "| Gate type, aircraft group | Fuel (kg) | CO2 (kg) | Zurich CO2 (kg) "
        "| CO2 / Zurich | NOx (g) | NOx per kg fuel (g) | Zurich NOx per kg fuel (g) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for gate_type, ac_group, body in FUEL_CHECK_STANDS:
        sel = [
            r for r in rows if (r["gate_type"], r["ac_group"]) == (gate_type, ac_group)
        ]
        fuel = sum(r["fuel_kg"] for r in sel)
        co2 = sum(r["co2_kg"] for r in sel)
        nox = sum(r["nox"] for r in sel)
        z_co2, z_nox = ZURICH_2005_2020[body]
        z_fuel = z_co2 / (emissions.CO2_G_PER_KG["Diesel"] / 1000.0)
        lines.append(
            f"| {gate_type.title()}, {ac_group.title()} | {fuel:.1f} | {co2:.1f} | "
            f"{z_co2:.1f} | {co2 / z_co2:.2f} | {nox:.0f} | {nox / fuel:.1f} | "
            f"{1000 * z_nox / z_fuel:.1f} |"
        )
    return "\n".join(lines)


def sync(path):
    """Replace default_gate_profiles in one database by the CSV rows."""
    rows = _read(PROFILES)
    conn = sqlite3.connect(path)
    try:
        conn.execute("DELETE FROM default_gate_profiles")
        conn.executemany(
            f"INSERT INTO default_gate_profiles ({', '.join(COLUMNS)}) "
            f"VALUES ({', '.join('?' * len(COLUMNS))})",
            [
                tuple(
                    _number(row[c]) if c not in TEXT_COLUMNS else row[c]
                    for c in COLUMNS
                )
                for row in rows
            ],
        )
        conn.commit()
    finally:
        conn.close()


TEXT_COLUMNS = {"gate_type", "ac_group", "emis_type", "time_unit", "op_type"}
TEXT_COLUMNS |= {"emis_unit", "source"}


def _number(text):
    value = float(text)
    return int(value) if text.strip().lstrip("-").isdigit() else value


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--sync",
        action="store_true",
        help="also replace the table in the template and example databases",
    )
    parser.add_argument(
        "--sensitivity",
        action="store_true",
        help="print the sensitivity table of the documentation and stop",
    )
    parser.add_argument(
        "--fuel-check",
        action="store_true",
        help="print the fuel and CO2 check of the documentation and stop",
    )
    args = parser.parse_args()
    if args.sensitivity:
        print(sensitivity())
        return
    if args.fuel_check:
        print(fuel_check())
        return
    profiles = build()
    with open(PROFILES, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(profiles)
    shutil.copyfile(PROFILES, TEST_COPY)
    print(f"{PROFILES.relative_to(REPO)}: {len(profiles)} rows")
    if args.sync:
        for path in SYNC_TARGETS:
            sync(path)
            print(f"  {path.relative_to(REPO)}: synced")


if __name__ == "__main__":
    main()
