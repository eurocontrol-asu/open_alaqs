"""The hm and lm columns of series.dmna, as both writers serialize them.

A mixing height that is missing, not finite or not positive is written as
0: AUSTAL then computes its own from u* and L (TalBlm.c, BlmParam: "if (hma
<= 0) hm = getHm(ust, lmo)"). The row's raw value is never written. A gap
hour takes its height from its two neighbours or has none, and an invalid
hour is written with hm 0. An Obukhov length that would be written as 0.0
is no data.
"""

import datetime as dt
import shutil
import sqlite3

import numpy as np
import pytest

from austal_prep.writers.series_dmna import write_series

T0 = dt.datetime(2025, 1, 1, 1)


def _rows(text):
    lines = text.splitlines()
    i = next(k for k, ln in enumerate(lines) if ln.strip() == "*") + 1
    return [ln.split() for ln in lines[i:] if ln and not ln.startswith("*")]


def _standalone(tmp_path, hms, lms=None, ws=None):
    n = len(hms)
    lms = lms or [-50.0] * n
    ws = ws or [3.0] * n
    ts = [T0 + dt.timedelta(hours=i) for i in range(n)]
    meteo = {
        t: dict(
            wind_direction_deg=240.0,
            wind_speed_ms=w,
            obukhov_length_m=lm,
            mixing_height_m=hm,
        )
        for t, hm, lm, w in zip(ts, hms, lms, ws)
    }
    out = tmp_path / "series.dmna"
    write_series(
        out,
        ts,
        meteo,
        np.full((n, 1, 1), 0.5),
        ["s1"],
        ["nox"],
        np.array([[True]]),
        z0=0.1,
    )
    return _rows(out.read_text())


def test_standalone_hm_column(tmp_path):
    inf, nan = float("inf"), float("nan")
    rows = _standalone(tmp_path, [800.0, None, -5.0, 0.0, inf, nan, 600.0])
    assert [r[4] for r in rows] == ["800.0", "0.0", "0.0", "0.0", "0.0", "0.0", "600.0"]
    for r in rows:
        assert float(r[4]) >= 0 and "inf" not in r[4] and "nan" not in r[4]


def test_standalone_gap_hour_takes_hm_from_neighbours(tmp_path):
    # hour 2 has no wind: a 1-hour gap; its own 999 is not written
    rows = _standalone(tmp_path, [800.0, 999.0, 600.0], ws=[3.0, None, 3.0])
    assert [r[4] for r in rows] == ["800.0", "700.0", "600.0"]
    rows = _standalone(tmp_path, [None, 999.0, 600.0], ws=[3.0, None, 3.0])
    assert [r[4] for r in rows] == ["0.0", "0.0", "600.0"]


def test_standalone_invalid_hours_hm_zero(tmp_path):
    rows = _standalone(
        tmp_path, [800.0, 914.4, 914.4, 914.4, 600.0], ws=[3.0, None, None, None, 3.0]
    )
    assert [(r[3], r[4]) for r in rows[1:4]] == [("0.0", "0.0")] * 3


@pytest.mark.parametrize("lm", [0.01, -0.04])
def test_standalone_tiny_obukhov_length_is_an_invalid_hour(tmp_path, lm):
    rows = _standalone(tmp_path, [800.0] * 4, lms=[lm] * 4)
    assert {r[3] for r in rows} <= {"0.0", "-0.0"}
    assert {r[4] for r in rows} == {"0.0"}


# --- plugin writer, through the emission calculation -----------------------


@pytest.fixture
def _plugin_env():
    qgis_testing = pytest.importorskip("qgis.testing")
    qgis_testing.start_app()
    yield
    from open_alaqs.core.alaqsdblite import ProjectDatabase

    try:
        ProjectDatabase().path = None
    except Exception:
        pass
    try:
        from open_alaqs.core.tools.Singleton import Singleton

        Singleton.reset_all()
    except Exception:
        pass


def _plugin_run(tmp_path, mixing_heights):
    """Plugin AUSTAL export through the emission calculation, one meteo row
    per hour from 2020-01-01 00:00 with these mixing heights (wind 5 m/s
    from 270, L -50). Returns (rows of series.dmna, text of austal.txt)."""
    from open_alaqs.core.alaqsdblite import ProjectDatabase
    from open_alaqs.core.EmissionCalculatorService import (
        EmissionCalculationConfig,
        EmissionCalculatorService,
    )
    from tests.utils import get_data_path

    db = tmp_path / "generic_out.alaqs"
    shutil.copy(get_data_path("generic") / "generic_out.alaqs", db)
    con = sqlite3.connect(db)
    con.execute("DELETE FROM tbl_InvMeteo")
    for i, mh in enumerate(mixing_heights):
        con.execute(
            "INSERT INTO tbl_InvMeteo (Scenario, DateTime, Temperature, Humidity,"
            " RelativeHumidity, SeaLevelPressure, WindSpeed, WindDirection,"
            " ObukhovLength, MixingHeight) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                "generic",
                f"2020-01-01 {i:02d}:00:00",
                288.15,
                0.008,
                0.7,
                101325,
                5,
                270,
                -50,
                mh,
            ),
        )
    con.commit()
    con.close()
    ProjectDatabase().path = str(db)
    out = tmp_path / "austal"
    grid = {
        "x_cells": 100,
        "y_cells": 100,
        "z_cells": 1,
        "x_resolution": 100,
        "y_resolution": 100,
        "z_resolution": 100,
        "reference_latitude": 51.96,
        "reference_longitude": 4.44,
        "reference_altitude": 0.0,
    }
    cfg = EmissionCalculationConfig(
        db_path=str(db),
        start_dt_inclusive=dt.datetime(2020, 1, 1),
        # periods are [t, t + 1 h) up to the end: one per meteo row
        end_dt_inclusive=dt.datetime(2020, 1, 1)
        + dt.timedelta(hours=len(mixing_heights)),
        time_interval=dt.timedelta(hours=1),
        pollutant="NOx",
        method="bymode",
        grid_config=grid,
    )
    cfg.dispersion_modules_config = {
        "AUSTAL": {
            "is_enabled": True,
            "output_path": str(out),
            "options_string": "NOSTANDARD;SCINOTAT;Kmax=1",
            "mixing_height_enabled": True,
        }
    }
    res = EmissionCalculatorService().calculate_emissions(cfg)
    assert res.success, res.error_message
    return (
        _rows((out / "series.dmna").read_text()),
        (out / "austal.txt").read_text(),
    )


def test_plugin_hm_column(tmp_path, _plugin_env):
    """Each meteo hour, matched by its time stamp (hour end in series.dmna):
    800 is written as given; NULL, -5, infinity, 0.01 (written 0.0 by
    hm%7.1f) and 1e308 (above HM_MAX) are written as 0 with the hour's own
    wind and L. The hours added to complete the day are invalid, hm 0."""
    mhs = [800.0, None, -5.0, 1e999, 0.01, 1e308]
    rows, austal_txt = _plugin_run(tmp_path, mhs)
    by_te = {r[0]: r for r in rows}
    for i, mh in enumerate(mhs):
        te, ra, ua, lm, hm = by_te[f"2020-01-01.{i + 1:02d}:00:00"][:5]
        assert (ra, ua, lm) == ("270", "5.0", "-50.0"), (i, ra, ua, lm)
        assert hm == ("800.0" if i == 0 else "0.0"), (i, mh, hm)
    meteo_te = {f"2020-01-01.{i + 1:02d}:00:00" for i in range(len(mhs))}
    added = [r for r in rows if r[0] not in meteo_te]
    assert added  # the rest of the day
    assert {(r[3], r[4]) for r in added} == {("0.0", "0.0")}
    assert "hm\t?" in austal_txt


def test_plugin_without_any_mixing_height_leaves_hm_undeclared(tmp_path, _plugin_env):
    """No hour with a mixing height: AUSTAL would stop on a declared hm
    column of zeros (TalInp.c error 250), so `hm ?` is left out and AUSTAL
    computes the mixing height in every hour."""
    rows, austal_txt = _plugin_run(tmp_path, [None, -5.0, 0.01])
    assert {r[4] for r in rows} == {"0.0"}
    assert "hm\t?" not in austal_txt


def test_ambient_condition_mixing_height_given():
    from open_alaqs.core.interfaces.AmbientCondition import AmbientCondition

    for val, given in [
        ({}, False),
        ({"MixingHeight": None}, False),
        ({"MixingHeight": ""}, False),
        ({"MixingHeight": "abc"}, False),
        ({"MixingHeight": "800"}, True),
    ]:
        ac = AmbientCondition(val)
        assert ac.isMixingHeightGiven() is given, val
        # the emission code keeps its 3000 ft default
        assert ac.getMixingHeight() == pytest.approx(800.0 if given else 914.4)


def test_dialog_csv_path_empty_mixing_height_is_not_given(tmp_path):
    from open_alaqs.core.interfaces.AmbientCondition import METEO_CSV_HEADERS
    from open_alaqs.core.tools.austal_csv_generation import parse_meteo_csv

    cols = list(METEO_CSV_HEADERS)
    lines = [",".join(cols)]
    for i, mh in enumerate(["800", ""]):
        row = {c: "" for c in cols}
        row.update(
            {
                "Scenario": "default",
                "DateTime(YYYY-mm-dd hh:mm:ss)": f"2025-01-01 0{i}:00:00",
                "WindSpeed(m/s)": "3",
                "WindDirection(degrees)": "240",
                "MixingHeight(m)": mh,
            }
        )
        lines.append(",".join(row[c] for c in cols))
    p = tmp_path / "m.csv"
    p.write_text("\n".join(lines) + "\n")
    acs = [ac for _, ac in sorted(parse_meteo_csv(str(p)).items())]
    assert [ac.isMixingHeightGiven() for ac in acs] == [True, False]


def test_standalone_hm_outside_range(tmp_path):
    rows = _standalone(tmp_path, [0.01, 1e308, 10000.0, 0.05])
    assert [r[4] for r in rows] == ["0.0", "0.0", "10000.0", "0.1"]


def test_plugin_and_standalone_readers_give_the_same_hm(tmp_path):
    """The same mixing-height cells through the dialog's CSV path (as the
    plugin passes them: None when not given) and the standalone loader give
    the same hm column. A missing cell was 800 m in the standalone loader."""
    from austal_prep.io.meteo import load_meteo
    from austal_prep.writers.series_dmna import _series_wind_fields
    from open_alaqs.core.interfaces.AmbientCondition import METEO_CSV_HEADERS
    from open_alaqs.core.tools import austal_series_meteo as A
    from open_alaqs.core.tools.austal_csv_generation import parse_meteo_csv

    cells = ["800", "", "-5", "0.01", "20000", "600"]
    ts = [T0 + dt.timedelta(hours=i) for i in range(len(cells))]
    cols = list(METEO_CSV_HEADERS)
    lines = [",".join(cols)]
    for t, mh in zip(ts, cells):
        row = {c: "" for c in cols}
        row.update(
            {
                "Scenario": "default",
                "DateTime(YYYY-mm-dd hh:mm:ss)": t.strftime("%Y-%m-%d %H:%M:%S"),
                "WindSpeed(m/s)": "3",
                "WindDirection(degrees)": "240",
                "ObukhovLength(m)": "-50",
                "MixingHeight(m)": mh,
            }
        )
        lines.append(",".join(row[c] for c in cols))
    p1 = tmp_path / "dialog.csv"
    p1.write_text("\n".join(lines) + "\n")
    acs = [ac for _, ac in sorted(parse_meteo_csv(str(p1)).items())]
    plugin = A.series_wind(
        [ac.getWindDirection() for ac in acs],
        [ac.getWindSpeed() for ac in acs],
        [ac.getObukhovLength() for ac in acs],
        0.1,
        mixing_heights=[
            ac.getMixingHeight() if ac.isMixingHeightGiven() else None for ac in acs
        ],
    )
    p2 = tmp_path / "standalone.csv"
    p2.write_text(
        "timestamp,wind_direction_deg,wind_speed_ms,obukhov_length_m,mixing_height_m\n"
        + "".join(f"{t:%Y-%m-%d %H:%M:%S},240,3,-50,{mh}\n" for t, mh in zip(ts, cells))
    )
    rows = load_meteo(p2, ts, mixing_height_included=True)
    assert rows[ts[1]]["mixing_height_m"] is None
    standalone = _series_wind_fields([rows[t] for t in ts], 0.1)
    assert plugin[3] == standalone[3] == [800.0, 0.0, 0.0, 0.0, 0.0, 600.0]
    assert plugin[:3] == standalone[:3]
