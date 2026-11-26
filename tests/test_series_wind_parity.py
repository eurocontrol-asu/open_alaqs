"""Plugin and standalone write the same wind into series.dmna.

Both writers apply AUSTAL's AKTerm rules through
open_alaqs.core.tools.austal_series_meteo.series_wind; what can differ is how
each reads the meteorology. An empty cell is no data in both (AmbientCondition:
NaN direction, speed not given; load_meteo: None), and an hour without a meteo
row is a missing hour in both (plugin: the nearest row is another hour;
standalone: the hour is absent from the CSV).
"""

import math
from datetime import datetime, timedelta

import pytest

from austal_prep.io.meteo import load_meteo
from austal_prep.writers.series_dmna import _series_wind_fields
from open_alaqs.core.interfaces.AmbientCondition import (
    MISSING_WIND_DIRECTION,
    AmbientCondition,
)
from open_alaqs.core.modules.AUSTALOutputModule import _meteo_row_missing
from open_alaqs.core.tools import austal_series_meteo as A

T0 = datetime(2025, 1, 1, 1)


def _plugin(cells):
    """Series columns as AUSTALOutputModule builds them (process + endJob).
    A cell None means: no meteo row for that hour."""
    dirs, speeds, lms, missing = [], [], [], []
    for i, cell in enumerate(cells):
        start = T0 + timedelta(hours=i)
        if cell is None:
            # nearest row is the previous hour
            ac = AmbientCondition({"WindDirection": "200", "WindSpeed": "3.0"})
            ac._id = 1
            ac.setDate((start - timedelta(hours=1)).timestamp())
        else:
            d, s = cell
            ac = AmbientCondition({"WindDirection": d, "WindSpeed": s})
            ac._id = 1
            ac.setDate(start.timestamp())
        dirs.append(ac.getWindDirection())
        speeds.append(ac.getWindSpeed() if ac.isWindSpeedGiven() else None)
        lms.append(ac.getObukhovLength())
        missing.append(_meteo_row_missing(ac, start))
    d, s, lm, _, _ = A.series_wind(dirs, speeds, lms, 0.1, missing=missing)
    return d, s, lm


def _standalone(cells, tmp_path):
    csv = tmp_path / "meteo.csv"
    lines = ["timestamp,wind_direction_deg,wind_speed_ms,obukhov_length_m"]
    stamps = [T0 + timedelta(hours=i) for i in range(len(cells))]
    for ts, cell in zip(stamps, cells):
        if cell is None:
            continue  # hour absent from the CSV
        d, s = cell
        lines.append(f"{ts:%Y-%m-%d %H:%M},{d},{s},99999")
    csv.write_text("\n".join(lines) + "\n")
    meteo = load_meteo(csv, stamps, False)
    d, s, lm, _, _ = _series_wind_fields([meteo[ts] for ts in stamps], 0.1)
    return d, s, lm


CASES = {
    # empty direction with wind = no data: a 1-hour gap, interpolated
    "empty direction": [("240", "3.0"), ("", "2.0"), ("260", "3.0")],
    # empty speed = no data
    "empty speed": [("240", "3.0"), ("250", ""), ("260", "3.0")],
    # calms (speed 0, any direction): 2 hours interpolated in thirds
    "calms": [("200", "3.0"), ("0", "0"), ("240", "0"), ("210", "3.0")],
    # north with wind stays north
    "north": [("200", "3.0"), ("0", "0.3"), ("210", "3.0")],
    # no meteo row for 3 hours: invalid (lm = 0); for 1 hour: interpolated
    "missing rows": [
        ("200", "3.0"),
        None,
        None,
        None,
        ("230", "3.0"),
        None,
        ("250", "3.0"),
    ],
    # 999 with wind: variable, uniformly random (same seed, same value)
    "variable": [("200", "3.0"), ("999", "3.0"), ("210", "3.0")],
}


@pytest.mark.parametrize("name", sorted(CASES))
def test_plugin_and_standalone_write_the_same_wind(name, tmp_path):
    assert _plugin(CASES[name]) == _standalone(CASES[name], tmp_path)


def test_expected_values(tmp_path):
    d, s, lm = _plugin(CASES["empty direction"])
    # the hour without a direction is no data: speed from the neighbours too
    assert d == [240.0, 250.0, 260.0] and s == [3.0, 3.0, 3.0]
    d, s, lm = _plugin(CASES["calms"])
    assert d == [200.0, 203.0, 207.0, 210.0] and s == [3.0, 0.7, 0.7, 3.0]
    d, s, lm = _plugin(CASES["north"])
    assert d == [200.0, 360.0, 210.0] and s == [3.0, 0.7, 3.0]
    d, s, lm = _plugin(CASES["missing rows"])
    assert lm[1:4] == [0.0, 0.0, 0.0]
    assert d[5] == 240.0 and lm[5] == A.lm_of_class(0.1, 3)


def test_missing_markers():
    assert math.isnan(MISSING_WIND_DIRECTION)
    assert math.isnan(AmbientCondition({"WindDirection": ""}).getWindDirection())
    assert not AmbientCondition({"WindSpeed": ""}).isWindSpeedGiven()
    assert AmbientCondition({"WindSpeed": "0"}).isWindSpeedGiven()


def test_meteo_row_missing():
    start = datetime(2025, 1, 1, 5)
    ac = AmbientCondition({})
    ac._id = None
    assert _meteo_row_missing(ac, start)  # empty meteo table
    ac._id = 3
    ac.setDate(start.timestamp())
    assert not _meteo_row_missing(ac, start)
    ac.setDate((start + timedelta(minutes=30)).timestamp())
    assert not _meteo_row_missing(ac, start)
    ac.setDate((start - timedelta(hours=1)).timestamp())
    assert _meteo_row_missing(ac, start)


def test_csv_generation_reads_an_empty_speed_as_no_data(tmp_path):
    """The dialog's CSV path (austal_csv_generation.parse_meteo_csv) reads an
    empty WindSpeed cell as no data, as the plugin loader and the standalone
    do; before, it became 0.0, i.e. a calm."""
    from open_alaqs.core.tools.austal_csv_generation import parse_meteo_csv
    from open_alaqs.core.interfaces.AmbientCondition import METEO_CSV_HEADERS

    cols = list(METEO_CSV_HEADERS)
    row = {c: "" for c in cols}
    row.update(
        {
            "Scenario": "default",
            "DateTime(YYYY-mm-dd hh:mm:ss)": "2025-01-01 01:00:00",
            "Temperature(K)": "280",
            "SeaLevelPressure(Pa)": "101325",
            "WindDirection(degrees)": "240",
            "ObukhovLength(m)": "99999",
            "MixingHeight(m)": "800",
        }
    )
    p = tmp_path / "meteo.csv"
    p.write_text(",".join(cols) + "\n" + ",".join(row[c] for c in cols) + "\n")
    (ac,) = parse_meteo_csv(str(p)).values()
    assert not ac.isWindSpeedGiven()
    assert ac.getWindDirection() == 240.0
