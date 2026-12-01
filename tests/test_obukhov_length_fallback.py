"""Obukhov length of a meteo row without one, in the three readers.

A row without an Obukhov length (column absent, cell empty or NaN) is
neutral, 99999 m: a deliberate compatibility fallback, meteo files made
without stability have always been read as neutral. An explicit 0 or an
infinite value is kept by the readers and is no data for the series writer
(lm = 0 is AUSTAL's code for that): the gap rule applies, interpolated in a
gap of 1 or 2 hours, otherwise invalid. Text that is not
a number is neutral in the plugin (AmbientCondition, the dialog's CSV path)
and stops the standalone loader with an error.
"""

import math
from datetime import datetime, timedelta

import pytest

from austal_prep.io.meteo import load_meteo
from austal_prep.writers.series_dmna import _series_wind_fields
from open_alaqs.core.interfaces.AmbientCondition import (
    METEO_CSV_HEADERS,
    NEUTRAL_OBUKHOV_LENGTH_M,
    AmbientCondition,
)
from open_alaqs.core.tools import austal_series_meteo as A

NEUTRAL = 99999.0
T0 = datetime(2025, 1, 1, 1)


def test_neutral_constant():
    assert NEUTRAL_OBUKHOV_LENGTH_M == NEUTRAL


@pytest.mark.parametrize(
    "val, expected",
    [
        ({}, NEUTRAL),  # column absent
        ({"ObukhovLength": None}, NEUTRAL),  # NULL in the database
        ({"ObukhovLength": ""}, NEUTRAL),
        ({"ObukhovLength": "abc"}, NEUTRAL),
        ({"ObukhovLength": "nan"}, NEUTRAL),
        ({"ObukhovLength": float("nan")}, NEUTRAL),
        ({"ObukhovLength": "99999"}, NEUTRAL),  # explicit neutral
        ({"ObukhovLength": "-50"}, -50.0),
        ({"ObukhovLength": "200,5"}, 200.5),  # decimal comma
        ({"ObukhovLength": "0"}, 0.0),  # kept: invalid hour for AUSTAL
        ({"ObukhovLength": "inf"}, math.inf),  # kept: invalid hour for AUSTAL
    ],
)
def test_ambient_condition_obukhov_length(val, expected):
    assert AmbientCondition(val).getObukhovLength() == expected


def _series(lms):
    n = len(lms)
    return A.series_wind([240.0] * n, [3.0] * n, lms, 0.1, mixing_heights=[800.0] * n)


@pytest.mark.parametrize(
    "lm, valid",
    [(NEUTRAL, True), (-50.0, True), (0.0, False), (math.inf, False)],
)
def test_series_writer_lm(lm, valid):
    """The hour in the middle of four with wind: a valid L is written as
    given; 0 and infinity make it an hour without data (a 1-hour gap,
    interpolated) or, for four such hours, invalid (lm = 0)."""
    _, _, lms, _, stats = _series([NEUTRAL, lm, NEUTRAL, NEUTRAL])
    if valid:
        assert lms[1] == lm
        assert stats["gap_interpolated"] == 0
    else:
        assert stats["gap_interpolated"] == 1
        assert lms[1] != 0.0 and math.isfinite(lms[1])
    _, _, lms, _, stats = _series([lm] * 4)
    if valid:
        assert lms == [lm] * 4
    else:
        assert lms == [0.0] * 4
        assert stats["availability"] == 0.0


def _write_dialog_csv(path, cells):
    cols = list(METEO_CSV_HEADERS)
    lines = [",".join(cols)]
    for i, cell in enumerate(cells):
        row = {c: "" for c in cols}
        row.update(
            {
                "Scenario": "default",
                "DateTime(YYYY-mm-dd hh:mm:ss)": (T0 + timedelta(hours=i)).strftime(
                    "%Y-%m-%d %H:%M:%S"
                ),
                "Temperature(K)": "280",
                "SeaLevelPressure(Pa)": "101325",
                "WindSpeed(m/s)": "3",
                "WindDirection(degrees)": "240",
                "ObukhovLength(m)": cell,
                "MixingHeight(m)": "800",
            }
        )
        lines.append(",".join(row[c] for c in cols))
    path.write_text("\n".join(lines) + "\n")


def test_dialog_csv_path(tmp_path):
    from open_alaqs.core.tools.austal_csv_generation import parse_meteo_csv

    cells = ["", "nan", "abc", "99999", "-50", "0", "inf"]
    p = tmp_path / "meteo.csv"
    _write_dialog_csv(p, cells)
    got = [ac.getObukhovLength() for _, ac in sorted(parse_meteo_csv(str(p)).items())]
    assert got == [NEUTRAL, NEUTRAL, NEUTRAL, NEUTRAL, -50.0, 0.0, math.inf]


def _write_standalone_csv(path, cells, with_column=True):
    head = "timestamp,wind_direction_deg,wind_speed_ms"
    if with_column:
        head += ",obukhov_length_m"
    lines = [head + ",mixing_height_m"]
    for i, cell in enumerate(cells):
        ts = (T0 + timedelta(hours=i)).strftime("%Y-%m-%d %H:%M:%S")
        row = [ts, "240", "3"] + ([cell] if with_column else []) + ["800"]
        lines.append(",".join(row))
    path.write_text("\n".join(lines) + "\n")
    return [T0 + timedelta(hours=i) for i in range(len(cells))]


def test_standalone_loader(tmp_path):
    p = tmp_path / "m.csv"
    ts = _write_standalone_csv(p, ["", "nan", "99999", "-50", "0", "inf"])
    rows = load_meteo(p, ts, mixing_height_included=True)
    got = [rows[t]["obukhov_length_m"] for t in ts]
    assert got == [NEUTRAL, NEUTRAL, NEUTRAL, -50.0, 0.0, math.inf]


def test_standalone_loader_without_column(tmp_path):
    p = tmp_path / "m.csv"
    ts = _write_standalone_csv(p, ["", ""], with_column=False)
    rows = load_meteo(p, ts, mixing_height_included=True)
    assert [rows[t]["obukhov_length_m"] for t in ts] == [NEUTRAL, NEUTRAL]


def test_standalone_loader_stops_on_text(tmp_path):
    p = tmp_path / "m.csv"
    ts = _write_standalone_csv(p, ["50", "abc"])
    with pytest.raises(ValueError):
        load_meteo(p, ts, mixing_height_included=True)


def test_plugin_and_standalone_write_the_same_lm(tmp_path):
    """Same cells, both readers, then the shared writer: same lm column."""
    from open_alaqs.core.tools.austal_csv_generation import parse_meteo_csv

    cells = ["", "nan", "99999", "-50", "0", "0", "0", "inf", "200"]
    p1 = tmp_path / "dialog.csv"
    _write_dialog_csv(p1, cells)
    acs = [ac for _, ac in sorted(parse_meteo_csv(str(p1)).items())]
    plugin = A.series_wind(
        [ac.getWindDirection() for ac in acs],
        [ac.getWindSpeed() for ac in acs],
        [ac.getObukhovLength() for ac in acs],
        0.1,
        mixing_heights=[ac.getMixingHeight() for ac in acs],
    )
    p2 = tmp_path / "standalone.csv"
    ts = _write_standalone_csv(p2, cells)
    rows = load_meteo(p2, ts, mixing_height_included=True)
    standalone = _series_wind_fields([rows[t] for t in ts], 0.1)
    assert plugin[2] == standalone[2]
    assert plugin[2][:4] == [NEUTRAL, NEUTRAL, NEUTRAL, -50.0]
    assert plugin[2][4:8] == [0.0] * 4  # 0, 0, 0, inf: a 4-hour gap, invalid
    assert plugin[4]["invalid"] == standalone[4]["invalid"] == 4
