"""Stability classification timing in scripts/metar_to_alaqs_meteo.py.

A row labelled hh:00 averages the reports of hh:00 to hh:59, so the solar
elevation used for its Pasquill-Gifford class must be taken at mid-hour,
not at hh:00.  Regression for hours around sunrise and sunset that were
classified with the sun of the previous half hour.

The day/night switch itself follows Pasquill (1961) by default (night from one
hour before sunset to one hour after sunrise, D in the hour either side); the
tests of the switch at the horizon use --day-night horizon.
"""

import datetime as dt
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import metar_to_alaqs_meteo as M  # noqa: E402

LAT, LON = 51.95, 4.44


def _row(t, wind=1.5, oktas=0):
    return {"datetime": t, "wind_speed_ms": wind, "oktas": oktas}


def _first_hour_where_sun_crosses(day, rising=True):
    """First hour hh where the sun at hh:00 and at hh:30 are on opposite sides."""
    for h in range(24):
        t = dt.datetime(day.year, day.month, day.day, h)
        e0 = M.solar_elevation_deg(t.replace(tzinfo=dt.timezone.utc), LAT, LON)
        e30 = M.solar_elevation_deg(
            (t + dt.timedelta(minutes=30)).replace(tzinfo=dt.timezone.utc), LAT, LON
        )
        if (rising and e0 <= 0 < e30) or (not rising and e30 <= 0 < e0):
            return t, e30
    return None, None


def test_class_uses_mid_hour_sun():
    t = dt.datetime(2025, 7, 15, 10)
    e30 = M.solar_elevation_deg(
        (t + dt.timedelta(minutes=30)).replace(tzinfo=dt.timezone.utc), LAT, LON
    )
    L, MH, pg = M._per_row_l_and_mh(_row(t), LAT, LON, None)
    assert pg == M.pasquill_gifford(1.5, 0, e30)


def test_sunrise_hour_is_day_when_mid_hour_sun_is_up():
    # Search a few dates for an hour whose sun is down at hh:00 and up at hh:30.
    for day in range(1, 29):
        t, e30 = _first_hour_where_sun_crosses(dt.date(2025, 3, day), rising=True)
        if t is not None:
            break
    assert t is not None
    _, _, pg = M._per_row_l_and_mh(
        _row(t, wind=1.5, oktas=0), LAT, LON, None, day_night="horizon"
    )
    # Night with 0 oktas and 1.5 m/s would be F; the day table never gives F.
    assert pg != "F"
    assert pg == M.pasquill_gifford(1.5, 0, e30)


def test_sunset_hour_is_night_when_mid_hour_sun_is_down():
    for day in range(1, 29):
        t, e30 = _first_hour_where_sun_crosses(dt.date(2025, 3, day), rising=False)
        if t is not None:
            break
    assert t is not None
    _, _, pg = M._per_row_l_and_mh(
        _row(t, wind=1.5, oktas=0), LAT, LON, None, day_night="horizon"
    )
    assert pg == "F"


def _hour_at(day, minutes_from_event, rising):
    """The hour whose middle lies `minutes_from_event` after sunrise (rising)
    or before sunset (not rising), to the nearest 5 minutes."""
    base = dt.datetime(day.year, day.month, day.day, tzinfo=dt.timezone.utc)
    ev = None
    prev = M.solar_elevation_deg(base, LAT, LON) > M.SUN_HORIZON_DEG
    for k in range(1, 24 * 60):
        t = base + dt.timedelta(minutes=k)
        now = M.solar_elevation_deg(t, LAT, LON) > M.SUN_HORIZON_DEG
        if now != prev and now == rising:
            ev = t
            break
        prev = now
    mid = ev + dt.timedelta(
        minutes=minutes_from_event if rising else -minutes_from_event
    )
    return (mid - dt.timedelta(minutes=30)).replace(tzinfo=None)


def test_pasquill_night_extends_one_hour_past_sunrise_and_before_sunset():
    day = dt.date(2025, 3, 20)
    for rising in (True, False):
        t = _hour_at(day, 30, rising)  # mid-hour 30 min after sunrise / before sunset
        _, _, pg = M._per_row_l_and_mh(_row(t, wind=1.5, oktas=0), LAT, LON, None)
        assert pg == "F"  # night table, clear, light wind
        _, _, pg_h = M._per_row_l_and_mh(
            _row(t, wind=1.5, oktas=0), LAT, LON, None, day_night="horizon"
        )
        assert pg_h != "F"  # the old switch used the day table


def test_pasquill_transition_hour_is_neutral():
    day = dt.date(2025, 3, 20)
    for rising in (True, False):
        t = _hour_at(day, 90, rising)  # 60 to 120 min from the event: transition
        _, _, pg = M._per_row_l_and_mh(_row(t, wind=1.5, oktas=0), LAT, LON, None)
        assert pg == "D"


def test_pasquill_day_and_night_away_from_transitions():
    t_day = dt.datetime(2025, 7, 15, 11)
    t_night = dt.datetime(2025, 7, 15, 0)
    _, _, d = M._per_row_l_and_mh(_row(t_day, wind=1.5, oktas=0), LAT, LON, None)
    _, _, n = M._per_row_l_and_mh(_row(t_night, wind=1.5, oktas=0), LAT, LON, None)
    assert d == "A" and n == "F"
    assert (
        M.pasquill_period(
            dt.datetime(2025, 7, 15, 11, 30, tzinfo=dt.timezone.utc), LAT, LON
        )
        == "day"
    )


def test_polar_night_and_day():
    assert (
        M.pasquill_period(
            dt.datetime(2025, 12, 21, 12, 30, tzinfo=dt.timezone.utc), 78.2, 15.6
        )
        == "night"
    )
    assert (
        M.pasquill_period(
            dt.datetime(2025, 6, 21, 0, 30, tzinfo=dt.timezone.utc), 78.2, 15.6
        )
        == "day"
    )


def test_unknown_day_night_mode_is_rejected():
    import pytest

    with pytest.raises(ValueError):
        M._per_row_l_and_mh(
            _row(dt.datetime(2025, 7, 15, 11)), LAT, LON, None, day_night="noon"
        )


def _synthetic_sun(monkeypatch, up_from, up_to):
    """Sun above the horizon from up_from to up_to (datetimes) only."""

    def elev(t, lat, lon):
        return 10.0 if up_from < t < up_to else -10.0

    monkeypatch.setattr(M, "solar_elevation_deg", elev)


_D = dt.datetime(2025, 6, 1)


def _at(h, m=0):
    return _D + dt.timedelta(hours=h, minutes=m)


@pytest.mark.parametrize(
    "mid, expected",
    [
        ((10, 30), "night"),  # 30 min after sunrise
        ((11, 0), "night"),  # 60 min after sunrise
        ((11, 30), "transition"),  # 90 after sunrise, 150 before sunset
        ((12, 30), "transition"),  # 150 after sunrise, 90 before sunset
        ((13, 30), "night"),  # 30 before sunset
    ],
)
def test_short_day_four_hours(monkeypatch, mid, expected):
    """A 4-hour day (high latitude in winter): night and transition overlap
    from both ends; the nearest crossing decides, so an hour within the
    window of either sunrise or sunset is night."""
    _synthetic_sun(monkeypatch, _at(10), _at(14))
    assert M.pasquill_period(_at(*mid), 70.0, 20.0) == expected


@pytest.mark.parametrize("mid", [(10, 30), (11, 0), (11, 30)])
def test_day_shorter_than_two_windows_is_night_throughout(monkeypatch, mid):
    """A 1.5-hour day: every hour is within an hour of sunrise or sunset."""
    _synthetic_sun(monkeypatch, _at(10, 15), _at(11, 45))
    assert M.pasquill_period(_at(*mid), 70.0, 20.0) == "night"


@pytest.mark.parametrize(
    "mid, expected",
    [
        ((22, 0), "transition"),  # 90 before sunset
        ((22, 45), "night"),  # 45 before sunset
        ((23, 45), "night"),  # sun down
        ((24, 30), "night"),  # 30 after sunrise
        ((25, 30), "transition"),  # 90 after sunrise
        ((26, 30), "day"),  # 150 after sunrise
    ],
)
def test_short_night_half_an_hour(monkeypatch, mid, expected):
    """A 30-minute night (high latitude in summer): night still covers an
    hour either side of it, then a transition hour."""

    def elev(t, lat, lon):
        return -10.0 if _at(23, 30) < t < _at(24) else 10.0

    monkeypatch.setattr(M, "solar_elevation_deg", elev)
    assert M.pasquill_period(_at(*mid), 70.0, 20.0) == expected
