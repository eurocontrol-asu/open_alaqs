"""Put a shipped set of default gate profiles into an existing study.

New studies get the profiles of `open_alaqs/database/data/
default_gate_profiles.csv` from the template; existing studies keep the
ones they were made with. This script replaces, in one study, the rows that
came with OpenALAQS (their `source` is one of the shipped sources) by a
shipped set, and keeps every other row: profiles exported by the GSE
application or entered by hand.

    python gse_application/model/database/apply_gate_profiles.py STUDY.alaqs
    python .../apply_gate_profiles.py STUDY.alaqs --profiles legacy
    python .../apply_gate_profiles.py STUDY.alaqs --dry-run

`--profiles default` (the default) is the current set; `legacy` is the set
shipped up to 5.4.4 (`data/legacy/default_gate_profiles_5.4.4.csv`), to
reproduce a study made with it; a path is any CSV with the same columns.
Without `--dry-run` the study is first copied to `STUDY.alaqs.bak-<time>`.
The script prints the categories added, replaced, kept and removed. A
category with a row of its own (not shipped) is kept as it is.
"""

import argparse
import csv
import shutil
import sqlite3
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
DATA = REPO / "open_alaqs" / "database" / "data"
PROFILE_SETS = {
    "default": DATA / "default_gate_profiles.csv",
    "legacy": DATA / "legacy" / "default_gate_profiles_5.4.4.csv",
}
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
NUMBERS = {"time", "co", "hc", "nox", "sox", "pm10"}


def _key(row):
    return tuple(
        str(row[c]).strip().upper()
        for c in ("gate_type", "ac_group", "emis_type", "op_type")
    )


def read_profiles(path):
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    for row in rows:
        for name in NUMBERS:
            row[name] = float(row[name])
    return rows


def shipped_sources():
    return {
        row["source"] for path in PROFILE_SETS.values() for row in read_profiles(path)
    }


def plan(study_rows, new_rows, shipped):
    """(rows to write, report) for replacing the shipped rows of a study."""
    new = {_key(r): r for r in new_rows}
    own = {_key(r): r for r in study_rows if r["source"] not in shipped}
    old_shipped = {_key(r): r for r in study_rows if r["source"] in shipped}
    report = {"added": [], "replaced": [], "unchanged": [], "kept": [], "removed": []}
    out = list(own.values())
    for key, row in new.items():
        if key in own:
            report["kept"].append(key)
            continue
        out.append(row)
        if key not in old_shipped:
            report["added"].append(key)
        elif all(old_shipped[key][c] == row[c] for c in COLUMNS):
            report["unchanged"].append(key)
        else:
            report["replaced"].append(key)
    report["removed"] = sorted(k for k in old_shipped if k not in new and k not in own)
    return out, report


def apply(study, profiles, dry_run=False):
    new_rows = read_profiles(profiles)
    conn = sqlite3.connect(study)
    conn.row_factory = sqlite3.Row
    try:
        study_rows = [
            dict(r)
            for r in conn.execute(
                f"SELECT {', '.join(COLUMNS)} FROM default_gate_profiles"
            )
        ]
        rows, report = plan(study_rows, new_rows, shipped_sources())
        if not dry_run:
            backup = Path(f"{study}.bak-{time.strftime('%Y%m%d%H%M%S')}")
            conn.close()
            shutil.copyfile(study, backup)
            report["backup"] = str(backup)
            conn = sqlite3.connect(study)
            with conn:
                conn.execute("DELETE FROM default_gate_profiles")
                conn.executemany(
                    f"INSERT INTO default_gate_profiles (oid, {', '.join(COLUMNS)}) "
                    f"VALUES ({', '.join('?' * (len(COLUMNS) + 1))})",
                    [
                        (oid, *(row[c] for c in COLUMNS))
                        for oid, row in enumerate(sorted(rows, key=_key), start=1)
                    ],
                )
        return report
    finally:
        conn.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("study", type=Path)
    parser.add_argument(
        "--profiles",
        default="default",
        help="'default', 'legacy' or the path of a profiles CSV",
    )
    parser.add_argument("--dry-run", action="store_true", help="report only")
    args = parser.parse_args(argv)
    profiles = PROFILE_SETS.get(args.profiles, Path(args.profiles))
    if not profiles.is_file():
        parser.error(f"no profiles file {profiles}")
    report = apply(args.study, profiles, args.dry_run)
    for name in ("added", "replaced", "unchanged", "kept", "removed"):
        print(f"{name}: {len(report[name])}")
        if name in ("kept", "removed"):
            for key in report[name]:
                print("   ", " / ".join(key))
    if "backup" in report:
        print(f"backup: {report['backup']}")
    elif args.dry_run:
        print("dry run: nothing written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
