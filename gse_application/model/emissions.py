"""GSE emission calculation, without Qt.

Grams of one item of equipment in one operation (ICAO Doc 9889, 3rd
edition 2023, Appendix 2 to Chapter 3, Eq. 3-A2-5):

    grams = power [kW] x load factor x EF [g/kWh] x hours x count x DF

The deterioration factor DF applies to CO, HC, NOx and PM10, not to SOx,
which follows the fuel burnt and its sulphur content.

For diesel factors taken from the EMEP/EEA Guidebook 2023 (chapter 1.A.4,
Table 3-6, rows with a `technology` value), EF is multiplied by the
Guidebook's transient operation adjustment factor (Table 3-14), chosen by
the technology of the factor row and the load factor: the base factors are
for steady-state test cycles, GSE run mostly at low and varying load.

OpenALAQS stores per category (gate type, aircraft group, arrival or
departure) and class (GSE, GPU) a rate in g/h and a time in minutes, and
computes the grams of an operation as rate x time / 60 (plugin:
`GateEmissionCalculator`; standalone: `compute_gate_movements`).
"""

import math
import re

# Output column and emission factor field of each pollutant.
POLLUTANT_FACTORS = (
    ("co", "CO_g_per_kWh"),
    ("hc", "HC_g_per_kWh"),
    ("nox", "NOx_g_per_kWh"),
    ("sox", "SOx_g_per_kWh"),
    ("pm10", "PM_g_per_kWh"),
)
# Pollutants the deterioration factor applies to.
DETERIORATING = ("co", "hc", "nox", "pm10")
CLASSES = ("GSE", "GPU")

# EMEP/EEA Guidebook 2023, 1.A.4, Table 3-14: transient operation adjustment
# factors for diesel engines, per technology group and load band, for
# NOx, VOC, CO, TSP and FC. VOC applies to HC, TSP to PM10 and FC to SOx
# (SOx is proportional to the fuel burnt).
_TAF = {
    "Stage II and prior": {
        "high": {"nox": 0.95, "hc": 1.05, "co": 1.53, "pm10": 1.23, "sox": 1.01},
        "middle": {"nox": 1.025, "hc": 1.67, "co": 2.05, "pm10": 1.6, "sox": 1.095},
        "low": {"nox": 1.1, "hc": 2.29, "co": 2.57, "pm10": 1.97, "sox": 1.18},
    },
    "Stage IIIA": {
        "high": {"nox": 1.04, "hc": 1.05, "co": 1.53, "pm10": 1.47, "sox": 1.01},
        "middle": {"nox": 1.125, "hc": 1.67, "co": 2.05, "pm10": 1.92, "sox": 1.095},
        "low": {"nox": 1.21, "hc": 2.29, "co": 2.57, "pm10": 2.37, "sox": 1.18},
    },
}
# Technology of a Guidebook factor row -> Table 3-14 group. Stage IIIB, IV
# and V: factor 1 (Table 3-14: "Stage IIIB-V").
_TAF_GROUP = {
    "<1981": "Stage II and prior",
    "1981-1990": "Stage II and prior",
    "1991-Stage I": "Stage II and prior",
    "Stage I": "Stage II and prior",
    "Stage II": "Stage II and prior",
    "Stage IIIA": "Stage IIIA",
}

# Fuel names are compared without case. These have a fixed meaning; any
# other name (e.g. CNG) is written in capitals and matches factor rows of
# the same name.
FUEL_ALIASES = {
    "petrol": "Gasoline",
    "gasoline": "Gasoline",
    "diesel": "Diesel",
    "electric": "Electric",
    "hybrid": "Hybrid",
}
# Fuels with no exhaust at the gate.
NO_EXHAUST = ("Electric",)
# Fuels that cannot have an emission factor row.
NO_FACTOR_FUELS = ("Electric", "Hybrid")

# Decimals of the time written to default_gate_profiles; the rate is
# derived from the time as written.
TIME_DECIMALS = 2
# Shortest positive operating time accepted (minutes).
MIN_TIME = 10**-TIME_DECIMALS

_RANGE_RE = re.compile(
    r"^\s*(?:(?P<lo>\d+(?:\.\d+)?)\s*(?P<lo_op><=|<)\s*)?P"
    r"(?:\s*(?P<hi_op><=|<)\s*(?P<hi>\d+(?:\.\d+)?))?\s*$"
)


def _number(value):
    """A finite float, or None for anything else (text, NaN, infinity)."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def normalise_fuel(fuel):
    """'Diesel', 'Gasoline' (also 'Petrol'), 'Electric', 'Hybrid' in any
    case; any other name in capitals; '' for none."""
    text = str(fuel or "").strip()
    return FUEL_ALIASES.get(text.lower(), text.upper())


def parse_power_range(power_range):
    """(lower, lower inclusive, upper, upper inclusive), None for an open
    bound, or None if the text is not a range such as '75 <= P < 130',
    '130 <= P <= 560', 'P < 8' or '560 < P'."""
    match = _RANGE_RE.match(str(power_range or ""))
    if not match or not (match.group("lo") or match.group("hi")):
        return None
    lo = float(match.group("lo")) if match.group("lo") else None
    hi = float(match.group("hi")) if match.group("hi") else None
    return lo, match.group("lo_op") == "<=", hi, match.group("hi_op") == "<="


def in_power_range(power, power_range):
    """Whether `power` lies in the range; False for a non-finite power."""
    power = _number(power)
    bounds = parse_power_range(power_range)
    if power is None or bounds is None:
        return False
    lo, lo_incl, hi, hi_incl = bounds
    if lo is not None and (power < lo or (power == lo and not lo_incl)):
        return False
    if hi is not None and (power > hi or (power == hi and not hi_incl)):
        return False
    return True


def _as_dict(ef):
    return ef.__dict__ if hasattr(ef, "__dict__") else dict(ef)


def _has_fuel_column(ef_list):
    return any((_as_dict(ef).get("fuel") or "").strip() for ef in ef_list)


def _row_fuel(ef, fuel_column):
    """Fuel a factor row applies to; None for any combustion fuel."""
    if not fuel_column:
        return None
    return normalise_fuel(_as_dict(ef).get("fuel") or "Diesel")


def emission_factor_row(ef_list, stage, power, fuel="Diesel"):
    """The factor row for this stage, power and fuel, or None.

    In a table with a fuel column, a row without a fuel is a diesel row.
    A table without a fuel column (as shipped up to 5.4.4) applies to
    every combustion fuel, as the application did before.
    """
    fuel = normalise_fuel(fuel)
    fuel_column = _has_fuel_column(ef_list)
    for ef in ef_list:
        row_fuel = _row_fuel(ef, fuel_column)
        ef = _as_dict(ef)
        if (
            ef.get("stage") == stage
            and row_fuel in (None, fuel)
            and in_power_range(power, ef.get("power_range", ""))
        ):
            return ef
    return None


def load_band(load_factor):
    """Table 3-14 load band: high above 0.45, middle 0.25 to 0.45, low below."""
    if load_factor > 0.45:
        return "high"
    if load_factor >= 0.25:
        return "middle"
    return "low"


def transient_factors(ef_row, load_factor):
    """Guidebook Table 3-14 factors for a diesel Guidebook row, else 1."""
    ones = {name: 1.0 for name, _ in POLLUTANT_FACTORS}
    ef_row = _as_dict(ef_row)
    if normalise_fuel(ef_row.get("fuel") or "Diesel") != "Diesel":
        return ones
    group = _TAF_GROUP.get(str(ef_row.get("technology") or "").strip())
    if group is None:
        return ones
    return dict(_TAF[group][load_band(load_factor)])


def _overlap(a, b):
    """Whether two parsed power ranges share at least one power."""
    a_lo, a_lo_incl, a_hi, a_hi_incl = a
    b_lo, b_lo_incl, b_hi, b_hi_incl = b
    lo, lo_incl = max(
        ((a_lo, a_lo_incl), (b_lo, b_lo_incl)),
        key=lambda x: (-math.inf if x[0] is None else x[0], not x[1]),
    )
    hi, hi_incl = min(
        ((a_hi, a_hi_incl), (b_hi, b_hi_incl)),
        key=lambda x: (math.inf if x[0] is None else x[0], x[1]),
    )
    if lo is None or hi is None:
        return True
    return lo < hi or (lo == hi and lo_incl and hi_incl)


def _empty(bounds):
    """Whether a parsed power range contains no power (e.g. 100 <= P < 10)."""
    lo, lo_incl, hi, hi_incl = bounds
    if lo is None or hi is None:
        return False
    return lo > hi or (lo == hi and not (lo_incl and hi_incl))


def validate_factor_table(ef_list):
    """Problems of an emission factor table, as text (empty if none).

    Every row needs a stage, a fuel that can burn (not Electric or Hybrid)
    if it has one, a readable, non-empty power range and a finite,
    non-negative value for each pollutant; two rows of the same stage and
    fuel must not cover the same power. An empty table is a problem.
    """
    if not ef_list:
        return ["the emission factor table is empty"]
    problems = []
    parsed = []
    fuel_column = _has_fuel_column(ef_list)
    for idx, ef in enumerate(ef_list, start=1):
        row_fuel = _row_fuel(ef, fuel_column)
        ef = _as_dict(ef)
        label = (
            f"row {idx} ({ef.get('stage')}, {row_fuel or 'any fuel'}, "
            f"{ef.get('power_range')})"
        )
        if not str(ef.get("stage") or "").strip():
            problems.append(f"{label}: no stage")
        if row_fuel in NO_FACTOR_FUELS:
            problems.append(f"{label}: fuel {row_fuel} cannot have a factor")
        bounds = parse_power_range(ef.get("power_range"))
        if bounds is None:
            problems.append(f"{label}: power range not readable")
        elif _empty(bounds):
            problems.append(f"{label}: power range contains no power")
            bounds = None
        for _, field in POLLUTANT_FACTORS:
            value = _number(ef.get(field))
            if value is None or value < 0:
                problems.append(f"{label}: {field} missing or invalid")
        # Optional: fuel consumption, for the fuel and CO2 check only.
        fc = ef.get("FC_g_per_kWh")
        if fc is not None and str(fc).strip() != "":
            value = _number(fc)
            if value is None or value < 0:
                problems.append(f"{label}: FC_g_per_kWh invalid")
        if bounds is not None:
            key = (ef.get("stage"), row_fuel)
            for other_key, other_bounds, other_label in parsed:
                if other_key == key and _overlap(bounds, other_bounds):
                    problems.append(f"{label}: overlaps {other_label}")
            parsed.append((key, bounds, label))
    return problems


def equipment_properties(gse_obj):
    """Type, description, stage, fuel, power and load factor of an item."""
    if isinstance(gse_obj, dict):
        get = gse_obj.get
    else:

        def get(name, default=None):
            return getattr(gse_obj, name, default)

    return {
        "type": get("type", "") or "",
        "description": get("description", "") or "",
        "stage": get("Stage", "") or "Stage IIIA",
        "fuel": normalise_fuel(get("fuel", "Diesel") or "Diesel"),
        "power": _number(get("power", 0)),
        "load": _number(get("load", 0)),
    }


def assignment_problem(item, minutes, count, deterioration):
    """Why an assignment cannot be calculated, or None."""
    if item["power"] is None or item["power"] < 0:
        return "power must be a number of 0 kW or more"
    if item["load"] is None or not 0 <= item["load"] <= 1:
        return "load factor must be between 0 and 1"
    if minutes is None or minutes < 0:
        return "time must be a number of 0 minutes or more"
    if 0 < minutes < MIN_TIME:
        return f"time below {MIN_TIME:g} min cannot be stored"
    if count is None or count < 1 or count != int(count):
        return "count must be a whole number of 1 or more"
    if deterioration is None or deterioration < 1:
        return "deterioration factor must be 1 or more"
    return None


def grams_per_operation(item, ef_row, minutes, count=1, deterioration=1.0):
    """Grams of each pollutant for `count` items running `minutes`,
    with the transient adjustment of the factor row (see module doc)."""
    energy_kwh = item["power"] * item["load"] * minutes / 60.0 * count
    taf = transient_factors(ef_row, item["load"])
    grams = {}
    for name, field in POLLUTANT_FACTORS:
        value = float(_as_dict(ef_row)[field]) * taf[name] * energy_kwh
        if name in DETERIORATING:
            value *= deterioration
        grams[name] = value
    return grams


# ICAO Doc 9889 (3rd ed., 2023), Table 3-A2-5: CO2 per kg of fuel.
CO2_G_PER_KG = {"Diesel": 3160.0, "Gasoline": 3197.0}


def fuel_kg_per_operation(item, ef_row, minutes, count=1):
    """Fuel burnt in kg: energy x fuel consumption of the factor row x the
    transient adjustment for fuel (the one SOx takes). None if the row has
    no valid fuel consumption (tables before the Guidebook factors; a table
    with an invalid one is refused by validate_factor_table)."""
    fc = _number(_as_dict(ef_row).get("FC_g_per_kWh"))
    if fc is None or fc < 0:
        return None
    energy_kwh = item["power"] * item["load"] * minutes / 60.0 * count
    return energy_kwh * fc * transient_factors(ef_row, item["load"])["sox"] / 1000.0


def _assignment_value(assign, name, default):
    return _number(getattr(assign, name, default))


def calculate(assignments, ef_list):
    """Grams per operation per movement category and equipment class.

    `assignments` maps 'ac_group/gate_type/A|D' to assignment objects
    (assigned, gse_obj, time, count, deterioration_factor). Returns
    (rows, problems): one row per (gate type, aircraft group, operation
    type, GSE or GPU) with `time` the longest operating time in minutes
    and the pollutants in grams per operation (plus, as a diagnostic,
    `fuel_kg` and `co2_kg`, None when a factor row has no fuel
    consumption), and the list of the
    assigned items that could not be calculated, each as
    'category: item: reason'. Items of an electric fuel, with power or
    load factor 0, or with time 0 emit nothing and are not problems.

    Raises ValueError if the factor table has problems
    (`validate_factor_table`).
    """
    table_problems = validate_factor_table(ef_list)
    if table_problems:
        raise ValueError(
            "The emission factor table cannot be used:\n" + "\n".join(table_problems)
        )
    rows = {}
    problems = []
    for movement_code, gse_list in assignments.items():
        if not gse_list:
            continue
        ac_group, gate_type, op_type = movement_code.split("/")
        for assign in gse_list:
            if not getattr(assign, "assigned", False):
                continue
            gse_obj = getattr(assign, "gse_obj", None)
            if gse_obj is None:
                problems.append(
                    f"{movement_code}: assigned item without equipment data"
                )
                continue
            item = equipment_properties(gse_obj)
            minutes = _assignment_value(assign, "time", 0)
            count = _assignment_value(assign, "count", 1)
            deterioration = _assignment_value(assign, "deterioration_factor", 1.0)
            label = f"{movement_code}: {item['description']}"
            problem = assignment_problem(item, minutes, count, deterioration)
            if problem:
                problems.append(f"{label}: {problem}")
                continue
            if (
                item["fuel"] in NO_EXHAUST
                or item["power"] == 0
                or item["load"] == 0
                or minutes == 0
            ):
                continue
            if item["fuel"] == "Hybrid":
                problems.append(
                    f"{label}: hybrid equipment is not supported; enter the "
                    "engine as Diesel or Gasoline with its share of the time"
                )
                continue
            ef_row = emission_factor_row(
                ef_list, item["stage"], item["power"], item["fuel"]
            )
            if ef_row is None:
                problems.append(
                    f"{label}: no emission factor for {item['fuel']}, "
                    f"{item['stage']}, {item['power']:g} kW"
                )
                continue
            grams = grams_per_operation(
                item, ef_row, minutes, int(count), deterioration
            )
            if not all(math.isfinite(v) for v in grams.values()):
                problems.append(f"{label}: emissions too large to compute")
                continue
            emis_type = "GPU" if item["type"] == "GPU" else "GSE"
            key = (gate_type, ac_group, op_type, emis_type)
            row = rows.setdefault(
                key,
                {
                    "gate_type": gate_type,
                    "ac_group": ac_group,
                    "op_type": op_type,
                    "emis_type": emis_type,
                    "time": 0.0,
                    **{name: 0.0 for name, _ in POLLUTANT_FACTORS},
                    "fuel_kg": 0.0,
                    "co2_kg": 0.0,
                },
            )
            row["time"] = max(row["time"], minutes)
            for name in grams:
                row[name] += grams[name]
            # Diagnostic only (not written to default_gate_profiles): None
            # as soon as one item has no fuel consumption or CO2 factor.
            fuel = fuel_kg_per_operation(item, ef_row, minutes, int(count))
            co2 = CO2_G_PER_KG.get(item["fuel"])
            if fuel is None or row["fuel_kg"] is None:
                row["fuel_kg"] = None
            else:
                row["fuel_kg"] += fuel
            if fuel is None or co2 is None or row["co2_kg"] is None:
                row["co2_kg"] = None
            else:
                row["co2_kg"] += fuel * co2 / 1000.0
            for name in ("fuel_kg", "co2_kg"):
                if row[name] is not None and not math.isfinite(row[name]):
                    row[name] = None
    return [rows[key] for key in sorted(rows)], problems


def fuel_blind_items(assignments, ef_list):
    """Assigned non-diesel combustion items that get diesel factors because
    the table has no fuel column (as shipped up to 5.4.4), as
    'category: item (fuel)'."""
    if _has_fuel_column(ef_list):
        return []
    out = []
    for movement_code, gse_list in assignments.items():
        for assign in gse_list or ():
            gse_obj = getattr(assign, "gse_obj", None)
            if not getattr(assign, "assigned", False) or gse_obj is None:
                continue
            item = equipment_properties(gse_obj)
            if item["fuel"] not in ("Diesel",) + NO_FACTOR_FUELS:
                out.append(f"{movement_code}: {item['description']} ({item['fuel']})")
    return out


def categories(codes):
    """(gate type, aircraft group, operation) of 'ac_group/gate_type/A|D' codes."""
    out = set()
    for code in codes:
        ac_group, gate_type, op_type = code.split("/")
        out.add((gate_type, ac_group, op_type))
    return out


def gate_profile_rows(rows, source="GSE Application", scope=(), incomplete=()):
    """`default_gate_profiles` rows from `calculate` rows.

    The time is written with TIME_DECIMALS decimals and the rate derived
    from the time as written (grams per operation / (time / 60)), so that
    OpenALAQS gets back the grams per operation. For each category in
    `scope` ((gate type, aircraft group, operation) tuples) without a
    calculated row of a class, a zero row is added (time 0, rates 0): the
    category was set to no equipment of that class, and the zero row
    replaces any earlier profile. Rows of a category in `incomplete` say
    so in their source.
    """
    by_key = {
        (r["gate_type"], r["ac_group"], r["op_type"], r["emis_type"]): r for r in rows
    }
    for gate_type, ac_group, op_type in scope:
        for emis_type in CLASSES:
            by_key.setdefault(
                (gate_type, ac_group, op_type, emis_type),
                {
                    "gate_type": gate_type,
                    "ac_group": ac_group,
                    "op_type": op_type,
                    "emis_type": emis_type,
                    "time": 0.0,
                    **{name: 0.0 for name, _ in POLLUTANT_FACTORS},
                },
            )
    out = []
    for idx, key in enumerate(sorted(by_key), start=1):
        entry = by_key[key]
        time = round(entry["time"], TIME_DECIMALS)
        row = {
            "oid": idx,
            "gate_type": entry["gate_type"],
            "ac_group": entry["ac_group"],
            "emis_type": entry["emis_type"],
            "time_unit": "minutes",
            "op_type": entry["op_type"],
            "time": time,
            "emis_unit": "grams/hour",
        }
        for name, _ in POLLUTANT_FACTORS:
            row[name] = entry[name] / (time / 60.0) if time > 0 else 0.0
        row["source"] = source
        if key[:3] in incomplete:
            row["source"] = f"{source} (incomplete: items left out)"
        out.append(row)
    return out
