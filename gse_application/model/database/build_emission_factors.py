"""Build default_emission_factors.csv from the EMEP/EEA Guidebook tables.

Run from the repository root:

    python gse_application/model/database/build_emission_factors.py

Inputs (in `sources/`, copied from the EMEP/EEA air pollutant emission
inventory guidebook 2023, chapter 1.A.4 Non-road mobile machinery):

- `eea_2023_table_3_6_diesel.csv`: Table 3-6, Tier 3 base factors for
  diesel machinery per power class and technology level (g/kWh);
- `eea_2023_table_3_8_gasoline_4stroke.csv`: Table 3-8, rows SN3 and SN4
  (non-handheld 4-stroke gasoline engines of 100 to 225 cm3 and of
  225 cm3 or more).

One row is written per EU stage (and "Pre-Stage I") and power band, so
every stage has a factor at every power. Where a stage did not apply at a
power, the row carries the technology that was required there at the
time, named in `technology` and explained in `source`:

- diesel below 19 kW, and Stage I from 19 to 37 kW: not regulated before
  Stage V, so the Guidebook's "1991-Stage I" level;
- diesel 19 to 37 kW at Stage IIIB and IV: Stage IIIA (still in force);
- diesel 37 to 56 kW at Stage IV: Stage IIIB (still in force);
- diesel above 560 kW before Stage V: not regulated; the Guidebook gives
  only Stage V there, so the 130 to 560 kW "1991-Stage I" level is used;
- gasoline: the Guidebook's SN3 class below 19 kW and SN4 from 19 kW (an
  assumption: the tables are by displacement, not power). Spark-ignition
  engines had EU stages I and II (below 19 kW) and V; for the diesel
  stages IIIA to IV, the Stage II level is used.

SOx is computed from the fuel consumption: SO2 = 2 x S x FC (Guidebook
1.A.4, Tier 1 and 2 method: all sulphur is emitted as SO2), with S = 10
mg/kg, the EU limit for petrol and diesel (Directive 98/70/EC, Annexes I
and II) and for non-road gas oil since 2011 (Directive 2009/30/EC). For
another fuel (another region or year), write a separate table:

    python build_emission_factors.py --sulphur 50 --output factors_s50.csv

and load it in the application's Emission Standards tab.
"""

import argparse
import csv
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCES = HERE / "sources"
OUTPUT = HERE / "default_emission_factors.csv"

FUEL_SULPHUR_MG_PER_KG = 10.0
GUIDEBOOK = "EMEP/EEA Guidebook 2023, 1.A.4"

STAGES = (
    "Pre-Stage I",
    "Stage I",
    "Stage II",
    "Stage IIIA",
    "Stage IIIB",
    "Stage IV",
    "Stage V",
)

# Diesel power bands: (range in the application, Guidebook power class).
DIESEL_BANDS = (
    ("P < 8", "P<8"),
    ("8 <= P < 19", "8<=P<19"),
    ("19 <= P < 37", "19<=P<37"),
    ("37 <= P < 56", "37<=P<56"),
    ("56 <= P < 75", "56<=P<75"),
    ("75 <= P < 130", "75<=P<130"),
    ("130 <= P <= 560", "130<=P<560"),
    ("560 < P", "P>560"),
)

# EU category and date of placing on the market (Directive 97/68/EC,
# Regulation (EU) 2016/1628), per stage and Guidebook power class.
EU_CATEGORY = {
    ("Stage I", "37<=P<56"): ("C", "1999-04-01"),
    ("Stage I", "56<=P<75"): ("C", "1999-04-01"),
    ("Stage I", "75<=P<130"): ("B", "1999-01-01"),
    ("Stage I", "130<=P<560"): ("A", "1999-01-01"),
    ("Stage II", "19<=P<37"): ("D", "2001-01-01"),
    ("Stage II", "37<=P<56"): ("G", "2004-01-01"),
    ("Stage II", "56<=P<75"): ("G", "2004-01-01"),
    ("Stage II", "75<=P<130"): ("F", "2003-01-01"),
    ("Stage II", "130<=P<560"): ("E", "2002-01-01"),
    ("Stage IIIA", "19<=P<37"): ("K", "2007-01-01"),
    ("Stage IIIA", "37<=P<56"): ("J", "2008-01-01"),
    ("Stage IIIA", "56<=P<75"): ("J", "2008-01-01"),
    ("Stage IIIA", "75<=P<130"): ("I", "2007-01-01"),
    ("Stage IIIA", "130<=P<560"): ("H", "2006-01-01"),
    ("Stage IIIB", "37<=P<56"): ("P", "2013-01-01"),
    ("Stage IIIB", "56<=P<75"): ("N", "2012-01-01"),
    ("Stage IIIB", "75<=P<130"): ("M", "2012-01-01"),
    ("Stage IIIB", "130<=P<560"): ("L", "2011-01-01"),
    ("Stage IV", "56<=P<75"): ("R", "2014-10-01"),
    ("Stage IV", "75<=P<130"): ("R", "2014-10-01"),
    ("Stage IV", "130<=P<560"): ("Q", "2014-01-01"),
    ("Stage V", "P<8"): ("NRE-v/c-1", "2019"),
    ("Stage V", "8<=P<19"): ("NRE-v/c-2", "2019"),
    ("Stage V", "19<=P<37"): ("NRE-v/c-3", "2019"),
    ("Stage V", "37<=P<56"): ("NRE-v/c-4", "2019"),
    ("Stage V", "56<=P<75"): ("NRE-v/c-5", "2020"),
    ("Stage V", "75<=P<130"): ("NRE-v/c-5", "2020"),
    ("Stage V", "130<=P<560"): ("NRE-v/c-6", "2019"),
    ("Stage V", "P>560"): ("NRE-v/c-7", "2019"),
}

COLUMNS = (
    "stage",
    "category",
    "power_range",
    "valid_as_of",
    "CO_g_per_kWh",
    "HC_g_per_kWh",
    "NOx_g_per_kWh",
    "PM_g_per_kWh",
    "SOx_g_per_kWh",
    "fuel",
    "FC_g_per_kWh",
    "technology",
    "source",
)


def _read(name):
    with open(SOURCES / name, newline="") as f:
        return list(csv.DictReader(f))


def _sox(fc_g_per_kwh, sulphur_mg_per_kg=None):
    """SO2 in g/kWh: 2 x sulphur mass fraction x fuel consumption."""
    if sulphur_mg_per_kg is None:
        sulphur_mg_per_kg = FUEL_SULPHUR_MG_PER_KG
    return round(2.0 * sulphur_mg_per_kg * 1e-6 * fc_g_per_kwh, 5)


def _diesel_source(stage, power_class):
    """(Guidebook power class, technology, note) used for a stage and band."""
    technology = "1991-Stage I" if stage == "Pre-Stage I" else stage
    if power_class in ("P<8", "8<=P<19") and stage not in ("Pre-Stage I", "Stage V"):
        return power_class, "1991-Stage I", "not regulated below 19 kW before Stage V"
    if power_class == "19<=P<37" and stage == "Stage I":
        return power_class, "1991-Stage I", "Stage I did not apply below 37 kW"
    if power_class == "19<=P<37" and stage in ("Stage IIIB", "Stage IV"):
        return power_class, "Stage IIIA", f"{stage} did not apply below 37 kW"
    if power_class == "37<=P<56" and stage == "Stage IV":
        return power_class, "Stage IIIB", "Stage IV did not apply below 56 kW"
    if power_class == "P>560" and stage != "Stage V":
        return (
            "130<=P<560",
            "1991-Stage I",
            "not regulated above 560 kW before Stage V; "
            "the Guidebook's 130-560 kW level",
        )
    return power_class, technology, ""


def diesel_rows(sulphur=None):
    table = {
        (r["power"], r["technology"]): r for r in _read("eea_2023_table_3_6_diesel.csv")
    }
    rows = []
    for stage in STAGES:
        for power_range, power_class in DIESEL_BANDS:
            src_class, technology, note = _diesel_source(stage, power_class)
            src = table[(src_class, technology)]
            category, date = EU_CATEGORY.get((stage, power_class), ("", ""))
            source = f"{GUIDEBOOK}, Table 3-6 ({src_class}, {technology})"
            if note:
                source += f": {note}"
            rows.append(
                {
                    "stage": stage,
                    "category": category,
                    "power_range": power_range,
                    "valid_as_of": date,
                    "CO_g_per_kWh": src["CO"],
                    "HC_g_per_kWh": src["VOC"],
                    "NOx_g_per_kWh": src["NOx"],
                    "PM_g_per_kWh": src["PM"],
                    "SOx_g_per_kWh": _sox(float(src["FC"]), sulphur),
                    "fuel": "Diesel",
                    "FC_g_per_kWh": src["FC"],
                    "technology": technology,
                    "source": source,
                }
            )
    return rows


def _gasoline_technology(stage):
    if stage == "Pre-Stage I":
        return "1991-Stage I", ""
    if stage in ("Stage IIIA", "Stage IIIB", "Stage IV"):
        return "Stage II", f"{stage} is a diesel stage; the gasoline Stage II level"
    return stage, ""


def gasoline_rows(sulphur=None):
    table = {
        (r["size_code"], r["technology"]): r
        for r in _read("eea_2023_table_3_8_gasoline_4stroke.csv")
    }
    rows = []
    for stage in STAGES:
        for power_range, size_code in (("P < 19", "SN3"), ("19 <= P", "SN4")):
            technology, note = _gasoline_technology(stage)
            src = table[(size_code, technology)]
            source = (
                f"{GUIDEBOOK}, Table 3-8 ({size_code} {src['size_class']} cm3, "
                f"{technology}); class chosen by power"
            )
            if note:
                source += f"; {note}"
            rows.append(
                {
                    "stage": stage,
                    "category": "",
                    "power_range": power_range,
                    "valid_as_of": "",
                    "CO_g_per_kWh": src["CO"],
                    "HC_g_per_kWh": src["VOC"],
                    "NOx_g_per_kWh": src["NOx"],
                    "PM_g_per_kWh": src["TSP"],
                    "SOx_g_per_kWh": _sox(float(src["FC"]), sulphur),
                    "fuel": "Gasoline",
                    "FC_g_per_kWh": src["FC"],
                    "technology": technology,
                    "source": source,
                }
            )
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--sulphur",
        type=float,
        default=FUEL_SULPHUR_MG_PER_KG,
        help="fuel sulphur content in mg/kg (default: %(default)s, EU limit)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=OUTPUT,
        help="file to write (default: the shipped default_emission_factors.csv)",
    )
    args = parser.parse_args(argv)
    if not (math.isfinite(args.sulphur) and args.sulphur >= 0):
        parser.error("--sulphur must be a finite number of 0 or more")
    rows = diesel_rows(args.sulphur) + gasoline_rows(args.sulphur)
    with open(args.output, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"{args.output.name}: {len(rows)} rows, sulphur {args.sulphur:g} mg/kg")


if __name__ == "__main__":
    main()
