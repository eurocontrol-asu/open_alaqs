"""Rows of `default_gate_profiles`: keys, content and the shipped sets.

A row is "shipped" when its whole content (category, class, units, time,
rates and source) equals a row of a profile set shipped with OpenALAQS;
a row edited by hand stays a row of the user even if it kept the shipped
source text. Rows exported by the GSE application have a source starting
with APPLICATION_SOURCE.
"""

import csv
import math
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DATA = REPO / "open_alaqs" / "database" / "data"
# The current set and the earlier sets kept in data/legacy/.
SHIPPED_FILES = (DATA / "default_gate_profiles.csv",) + tuple(
    sorted((DATA / "legacy").glob("default_gate_profiles_*.csv"))
)
CLASSES = ("GSE", "GPU")
OPERATIONS = ("A", "D")
TIME_UNIT = "minutes"
EMIS_UNIT = "grams/hour"

APPLICATION_SOURCE = "GSE Application"
COLUMNS = (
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
NUMBERS = ("time", "co", "hc", "nox", "sox", "pm10")
POLLUTANTS = ("co", "hc", "nox", "sox", "pm10")
_REL = 1e-9


def key(row):
    """(gate type, aircraft group, class, operation), in capitals."""
    return tuple(
        str(row[c] or "").strip().upper()
        for c in ("gate_type", "ac_group", "emis_type", "op_type")
    )


def grams(row, pollutant):
    """Grams per operation: rate [g/h] x time [min] / 60."""
    return float(row[pollutant] or 0) * float(row["time"] or 0) / 60.0


def same_content(a, b):
    """Whether two rows have the same category, units, numbers and source."""
    if key(a) != key(b):
        return False
    for c in ("time_unit", "emis_unit", "source"):
        if str(a[c] or "").strip() != str(b[c] or "").strip():
            return False
    for c in NUMBERS:
        x, y = float(a[c] or 0), float(b[c] or 0)
        if not math.isclose(x, y, rel_tol=_REL, abs_tol=1e-12):
            return False
    return True


def read_csv(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def shipped_rows(files=None):
    """{key: [rows]} of the shipped profile sets that exist."""
    index = {}
    for path in SHIPPED_FILES if files is None else files:
        if Path(path).is_file():
            for row in read_csv(path):
                index.setdefault(key(row), []).append(row)
    return index


def is_shipped(row, index):
    return any(same_content(row, s) for s in index.get(key(row), ()))


def validate(rows):
    """Problems of a set of profile rows, as text (empty if none): every
    column present, a gate type and aircraft group, class GSE or GPU,
    operation A or D, units minutes and grams/hour, finite non-negative
    numbers, and one row per category and class."""
    problems = []
    seen = {}
    for idx, row in enumerate(rows, start=1):
        missing = [c for c in COLUMNS if c not in row]
        if missing:
            problems.append(f"row {idx}: missing columns {', '.join(missing)}")
            continue
        k = key(row)
        label = f"row {idx} ({'/'.join(k)})"
        if not k[0] or not k[1]:
            problems.append(f"{label}: gate type or aircraft group missing")
        if k[2] not in CLASSES:
            problems.append(f"{label}: emis_type must be GSE or GPU")
        if k[3] not in OPERATIONS:
            problems.append(f"{label}: op_type must be A or D")
        if str(row["time_unit"] or "").strip() != TIME_UNIT:
            problems.append(f"{label}: time_unit must be {TIME_UNIT}")
        if str(row["emis_unit"] or "").strip() != EMIS_UNIT:
            problems.append(f"{label}: emis_unit must be {EMIS_UNIT}")
        for c in NUMBERS:
            try:
                value = float(row[c])
            except (TypeError, ValueError):
                value = math.nan
            if not math.isfinite(value) or value < 0:
                problems.append(f"{label}: {c} must be a number of 0 or more")
        if k in seen:
            problems.append(f"{label}: same category and class as row {seen[k]}")
        else:
            seen[k] = idx
    return problems


def is_application(row):
    return str(row["source"] or "").startswith(APPLICATION_SOURCE)


def origin(row, index):
    """'shipped', 'application' or 'user'."""
    if is_shipped(row, index):
        return "shipped"
    if is_application(row):
        return "application"
    return "user"
