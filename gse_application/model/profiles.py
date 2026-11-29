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
SHIPPED_FILES = (DATA / "default_gate_profiles.csv",)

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


def is_application(row):
    return str(row["source"] or "").startswith(APPLICATION_SOURCE)


def origin(row, index):
    """'shipped', 'application' or 'user'."""
    if is_shipped(row, index):
        return "shipped"
    if is_application(row):
        return "application"
    return "user"
