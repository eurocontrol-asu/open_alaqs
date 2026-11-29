"""Put a shipped set of default gate profiles into an existing study.

New studies get the profiles of `open_alaqs/database/data/
default_gate_profiles.csv` from the template; existing studies keep the
ones they were made with. This script replaces, in one study, the rows
that are shipped rows (their whole content equals a row of a set shipped
with OpenALAQS, current or in `data/legacy/`) by the rows of a chosen set,
and keeps every other row: profiles exported by the GSE application,
entered by hand, or shipped rows edited afterwards.

    python gse_application/model/database/apply_gate_profiles.py STUDY.alaqs --dry-run
    python .../apply_gate_profiles.py STUDY.alaqs
    python .../apply_gate_profiles.py STUDY.alaqs --profiles legacy

`--profiles default` (the default) is the current set; `legacy` is the set
shipped up to 5.4.4, to reproduce a study made with it; a path is any CSV
with the same columns. `--dry-run` lists each category and class that
would be added, replaced, kept or removed, with NOx and CO per operation
before and after, and writes nothing. Otherwise the study is first backed
up with SQLite's backup API to `STUDY.alaqs.bak-<time>-<id>`, and the
changes are made in one transaction that holds the study's write lock
from the first read to the commit (another program writing to the study
makes the script stop after a few seconds, with nothing changed). Replaced rows keep their oid.

The script stops before changing anything if the profiles file is empty
or has a problem (columns, categories, units, numbers that are not finite
or are negative, two rows for one category and class), or if the study
has two rows for one category and class. `--replace-modified` also
replaces rows that kept a shipped `source` but were edited.
"""

import argparse
import sqlite3
import sys
import time
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from model import profiles  # noqa: E402

PROFILE_SETS = {
    "default": profiles.DATA / "default_gate_profiles.csv",
    "legacy": profiles.DATA / "legacy" / "default_gate_profiles_5.4.4.csv",
}


class ProfileError(Exception):
    """The profiles file or the study cannot be used; nothing was changed."""


def read_profiles(path):
    rows = profiles.read_csv(path)
    if not rows:
        raise ProfileError(f"{path}: no profiles")
    problems = profiles.validate(rows)
    if problems:
        raise ProfileError(f"{path}:\n" + "\n".join(problems))
    for row in rows:
        for name in profiles.NUMBERS:
            row[name] = float(row[name])
    return rows


def _study_rows(conn):
    cur = conn.execute(
        f"SELECT oid, {', '.join(profiles.COLUMNS)} FROM default_gate_profiles"
    )
    rows = [dict(zip(("oid",) + profiles.COLUMNS, r)) for r in cur.fetchall()]
    seen = {}
    duplicates = []
    for row in rows:
        k = profiles.key(row)
        if k in seen:
            duplicates.append(f"{'/'.join(k)}: oid {seen[k]} and {row['oid']}")
        seen.setdefault(k, row["oid"])
    if duplicates:
        raise ProfileError(
            "the study has two rows for one category and class; resolve them "
            "first:\n" + "\n".join(duplicates)
        )
    return rows


def plan(study_rows, new_rows, shipped, replace_modified=False):
    """Changes as a list of (action, key, old row or None, new row or None).

    Actions: added, replaced, unchanged, kept (a row of the user's own, or
    an edited shipped row), removed (a shipped row of a category the new
    set does not have)."""
    sources = {r["source"] for rows in shipped.values() for r in rows}
    old = {profiles.key(r): r for r in study_rows}
    new = {profiles.key(r): r for r in new_rows}
    changes = []
    for k in sorted(set(old) | set(new)):
        o, n = old.get(k), new.get(k)
        replaceable = o is not None and (
            profiles.is_shipped(o, shipped)
            or (replace_modified and o["source"] in sources)
        )
        if o is None:
            changes.append(("added", k, None, n))
        elif not replaceable:
            changes.append(("kept", k, o, n))
        elif n is None:
            changes.append(("removed", k, o, None))
        elif profiles.same_content(o, n):
            changes.append(("unchanged", k, o, n))
        else:
            changes.append(("replaced", k, o, n))
    return changes


def _backup(study, timeout):
    """Copy of the study with SQLite's backup API (it includes the changes
    still in a WAL file), read through its own connection: the caller holds
    the write lock but has not written yet, so the copy is the state the
    changes were planned on."""
    stamp = time.strftime("%Y%m%d%H%M%S")
    path = Path(f"{study}.bak-{stamp}-{uuid.uuid4().hex[:8]}")
    if path.exists():
        raise ProfileError(f"backup {path} exists")
    src = sqlite3.connect(study, timeout=timeout)
    dst = sqlite3.connect(path)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    return path


def apply(study, profiles_path, dry_run=False, replace_modified=False, timeout=5.0):
    """Apply a profile set to a study; returns (changes, backup path or None)."""
    new_rows = read_profiles(profiles_path)
    conn = sqlite3.connect(study, timeout=timeout, isolation_level=None)
    try:
        conn.execute("BEGIN IMMEDIATE")
        try:
            changes = plan(
                _study_rows(conn),
                new_rows,
                profiles.shipped_rows(),
                replace_modified,
            )
            if dry_run:
                conn.execute("ROLLBACK")
                return changes, None
            backup = _backup(study, timeout)
            columns = ", ".join(f"{c} = ?" for c in profiles.COLUMNS)
            next_oid = (
                conn.execute("SELECT MAX(oid) FROM default_gate_profiles").fetchone()[0]
                or 0
            )
            for action, _, o, n in changes:
                if action == "replaced":
                    conn.execute(
                        f"UPDATE default_gate_profiles SET {columns} WHERE oid = ?",
                        (*(n[c] for c in profiles.COLUMNS), o["oid"]),
                    )
                elif action == "removed":
                    conn.execute(
                        "DELETE FROM default_gate_profiles WHERE oid = ?", (o["oid"],)
                    )
                elif action == "added":
                    next_oid += 1
                    conn.execute(
                        f"INSERT INTO default_gate_profiles (oid, "
                        f"{', '.join(profiles.COLUMNS)}) VALUES "
                        f"({', '.join('?' * (len(profiles.COLUMNS) + 1))})",
                        (next_oid, *(n[c] for c in profiles.COLUMNS)),
                    )
            conn.execute("COMMIT")
            return changes, backup
        except BaseException:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
    finally:
        conn.close()


def _grams(row):
    if row is None:
        return "-"
    return (
        f"NOx {profiles.grams(row, 'nox'):.4g} g, CO {profiles.grams(row, 'co'):.4g} g"
    )


def report(changes):
    lines = []
    for action in ("added", "replaced", "removed", "kept", "unchanged"):
        selected = [c for c in changes if c[0] == action]
        lines.append(f"{action}: {len(selected)}")
        if action == "unchanged":
            continue
        for _, k, o, n in selected:
            lines.append(f"    {'/'.join(k)}: {_grams(o)} -> {_grams(n)} per operation")
            if action == "kept":
                lines.append(f"        kept: source '{o['source']}'")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("study", type=Path)
    parser.add_argument(
        "--profiles",
        default="default",
        help="'default', 'legacy' or the path of a profiles CSV",
    )
    parser.add_argument("--dry-run", action="store_true", help="report only")
    parser.add_argument(
        "--replace-modified",
        action="store_true",
        help="also replace edited rows that kept a shipped source",
    )
    args = parser.parse_args(argv)
    profiles_path = PROFILE_SETS.get(args.profiles, Path(args.profiles))
    if not profiles_path.is_file():
        parser.error(f"no profiles file {profiles_path}")
    if not args.study.is_file():
        parser.error(f"no study {args.study}")
    try:
        changes, backup = apply(
            args.study, profiles_path, args.dry_run, args.replace_modified
        )
    except (ProfileError, sqlite3.Error) as e:
        print(f"Nothing changed: {e}", file=sys.stderr)
        return 1
    print(report(changes))
    print(f"backup: {backup}" if backup else "dry run: nothing written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
