"""Wind direction handling in scripts/metar_to_alaqs_meteo.py.

Regression for two defects: hourly directions were averaged arithmetically
(010 and 360 gave 185), and 360 (north) was rejected by validation, so
northerly hours became variable (999) or kept only the other report.
"""

import datetime as dt
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import metar_to_alaqs_meteo as M  # noqa: E402

DAY = dt.date(2024, 1, 6)


def _obs(line, minute):
    o = M.parse_metar(line, DAY)
    o.time_utc = dt.datetime(2024, 1, 6, 0, minute)
    return o


def test_360_is_north():
    o = M.parse_metar("EHRD 060055Z AUTO 36005KT 9999 NSC 06/04 Q1004", DAY)
    assert o.wind_dir_deg == 0.0


def test_calm_and_vrb_have_no_direction():
    for line in (
        "EHRD 060055Z AUTO 00000KT 9999 NSC 06/04 Q1004",
        "EHRD 060055Z AUTO VRB02KT 9999 NSC 06/04 Q1004",
    ):
        assert M.parse_metar(line, DAY).wind_dir_deg is None


def test_hourly_direction_is_circular_mean():
    obs = [
        _obs("EHRD 060025Z AUTO 01009KT 9999 NSC 06/04 Q1004", 25),
        _obs("EHRD 060055Z AUTO 36005KT 9999 NSC 06/04 Q1004", 55),
    ]
    start = dt.datetime(2024, 1, 6, 0, 0)
    (row,) = list(M.hourly_average(obs, start, start))
    assert abs(row["wind_dir_deg"] - 5.0) < 1e-6


def test_circular_mean_across_north():
    assert round(M._circular_mean_deg([350.0, 10.0])) % 360 == 0
    assert abs(M._circular_mean_deg([80.0, 100.0]) - 90.0) < 1e-9


def test_direction_format_writes_north_as_360():
    # AUSTAL's own conversion writes 0 as 360 (TalAKT.c: if (r == 0) r = 360)
    assert M._format_direction(0.0) == "360"
    assert M._format_direction(359.6) == "360"
    assert M._format_direction(359.4) == "359"
    assert M._format_direction(None) == "360"


def _rows(spec, start_hour=0):
    """Hourly records as hourly_average makes them: (speed m/s, direction)
    per hour; speed None = no report in the hour."""
    rows = []
    for k, (ua, ra) in enumerate(spec):
        r = {
            "datetime": dt.datetime(2024, 1, 6) + dt.timedelta(hours=start_hour + k),
            "temp_c": 6.0,
            "dew_c": 4.0,
            "rh": 0.87,
            "qnh_hpa": 1004.0,
            "wind_dir_deg": ra,
            "wind_speed_ms": ua,
            "oktas": 8,
            "_source": "observed",
            "_station": "EHRD",
        }
        if ua is None:
            r["_wind_missing"] = True
            r["_source"] = "forward_fill"
        rows.append(r)
    return rows


def test_observed_values_are_spread_within_the_reporting_step():
    # AUSTAL's step 2: +-5 deg for directions in tens, +-0.5 kt for speeds
    u10 = M.wind_kt_to_ms(10.0)
    out = M.austal_wind_rows(_rows([(u10, 240.0)] * 200))
    dirs = [w["ra"] for w in out]
    spd = [w["ua"] for w in out]
    assert all(235 <= d <= 245 for d in dirs) and len(set(dirs)) > 5
    half_kt = M.wind_kt_to_ms(0.5)
    assert all(abs(u - u10) <= half_kt + 0.05 for u in spd) and len(set(spd)) > 3


def test_means_of_several_reports_are_spread_over_the_full_step():
    """The mean of two reports (240 and 250 deg, 9 and 10 kt) lies on a 5 deg
    and half-knot lattice; the full-step spread (+-5 deg, +-0.5 kt) covers
    the 10 deg around it evenly and leaves no 1-kt periodic component, so
    the lattice lines vanish (AUSTAL spreads by the original resolution)."""
    import cmath
    import math

    u = M.wind_kt_to_ms(9.5)
    out = M.austal_wind_rows(_rows([(u, 245.0)] * 4000))
    dirs = [int(w["ra"]) for w in out]
    assert min(dirs) >= 240 and max(dirs) <= 250
    counts = [dirs.count(d) for d in range(241, 250)]
    assert min(counts) > 0.7 * max(counts)  # flat inside the step
    kt = [w["ua"] / M.wind_kt_to_ms(1.0) for w in out]
    ripple = abs(sum(cmath.exp(2j * math.pi * (k % 1.0)) for k in kt)) / len(kt)
    assert ripple < 0.1  # 1.0 without spreading


def test_two_calm_hours_are_interpolated_and_longer_calms_drawn():
    spec = [(5.0, 200.0), (0.0, None), (0.0, None), (5.0, 230.0)]
    out = M.austal_wind_rows(_rows(spec))
    assert [w["source"] for w in out[1:3]] == ["calm_interpolated"] * 2
    # between the spread neighbours (200 +- 5, 230 +- 5), in thirds
    assert 200 <= out[1]["ra"] <= 220 and 210 <= out[2]["ra"] <= 230
    assert out[1]["ua"] == out[2]["ua"] == 0.7
    spec = [(5.0, 200.0)] + [(0.0, None)] * 4 + [(5.0, 230.0)]
    out = M.austal_wind_rows(_rows(spec))
    assert [w["source"] for w in out[1:5]] == ["calm_drawn"] * 4


def test_hours_without_report_gap_rule():
    spec = [(5.0, 200.0), (None, None), (5.0, 220.0)]
    out = M.austal_wind_rows(_rows(spec), lat=51.9, lon=4.4)
    assert out[1]["source"] == "gap_interpolated" and out[1]["L"] != 0
    spec = [(5.0, 200.0)] + [(None, None)] * 3 + [(5.0, 220.0)]
    out = M.austal_wind_rows(_rows(spec), lat=51.9, lon=4.4)
    assert [w["L"] for w in out[1:4]] == [0.0, 0.0, 0.0]


@pytest.mark.parametrize(
    "station, kt, kind",
    [
        ("EHRD", 2, "light"),
        ("EHRD", 3, "round"),
        ("KJFK", 6, "light"),
        ("KJFK", 7, "round"),
    ],
)
def test_vrb_light_or_all_the_way_round(station, kt, kind):
    ua = M.wind_kt_to_ms(kt)
    spec = [(5.0, 200.0), (ua, None), (5.0, 220.0)]
    rows = _rows(spec)
    for r in rows:
        r["_station"] = station
    out = M.austal_wind_rows(rows)
    expected = "calm_interpolated" if kind == "light" else "variable_drawn"
    assert out[1]["source"] == expected


def test_same_seed_same_csv(tmp_path):
    spec = [(5.0, 200.0), (0.0, None), (1.0, None)] * 10
    a, b = tmp_path / "a.csv", tmp_path / "b.csv"
    M.write_alaqs_meteo_csv(_rows(spec), "t", str(a), seed=7)
    M.write_alaqs_meteo_csv(_rows(spec), "t", str(b), seed=7)
    assert a.read_text() == b.read_text()


def test_calm_hour_keeps_raw_speed_writes_floor_and_keeps_class(tmp_path):
    """The hourly record keeps the raw mean (0.0 for a calm hour) so the
    coverage report and the wind rose see it; the CSV writer applies the
    0.7 m/s floor; the stability class is the same for 0 and 0.7 m/s (all
    class thresholds are at 2 m/s or above)."""
    obs = [
        _obs("EHRD 060025Z AUTO 00000KT 9999 NSC 06/04 Q1004", 25),
        _obs("EHRD 060055Z AUTO 00000KT 9999 NSC 06/04 Q1004", 55),
    ]
    rows = list(
        M.hourly_average(obs, dt.datetime(2024, 1, 6, 0), dt.datetime(2024, 1, 6, 0))
    )
    assert rows[0]["wind_speed_ms"] == 0.0
    out = tmp_path / "m.csv"
    M.write_alaqs_meteo_csv(rows, "t", str(out))
    assert out.read_text().splitlines()[1].split(",")[6] == "0.70"
    assert M.MIN_WIND_SPEED_MS == 0.7
    for se in (-10.0, 20.0, 50.0, 70.0):
        for okt in (0, 4, 8):
            assert M.pasquill_gifford(0.7, okt, se) == M.pasquill_gifford(0.0, okt, se)


def test_window_includes_the_reports_of_the_last_hour():
    """--end labels the last hour, whose row averages hh:00 to hh:59: its
    reports after hh:00 are kept (they were dropped, and the hour forward-
    filled, until November 2026; with AUSTAL's gap rule it became invalid)."""
    utc = dt.timezone.utc
    t = [
        dt.datetime(2025, 12, 1, 22, 55, tzinfo=utc),
        dt.datetime(2025, 12, 1, 23, 55, tzinfo=utc),
        dt.datetime(2025, 12, 2, 0, 0, tzinfo=utc),
    ]
    kept = list(
        M.filter_window(
            [(x, "m") for x in t],
            dt.datetime(2025, 12, 1, 0, 0),
            dt.datetime(2025, 12, 1, 23, 0),
            {},
        )
    )
    assert [k[0] for k in kept] == t[:2]
