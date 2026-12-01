"""AUSTAL's AKTerm rules for series.dmna (open_alaqs.core.tools.austal_series_meteo).

Expected values are AUSTAL's own (TalAKT.c, AUSTAL 3.3.0): AUSTAL reads an
explicit series.dmna literally, "als umgesetzte AKTerm" (program description
3.5.2), so the series must already carry what its AKTerm conversion would
produce.
"""

import math
import random

import pytest

from open_alaqs.core.tools import austal_series_meteo as A


def _hours(spec, cls=3):
    out = []
    for ua, ra, valid in spec:
        out.append(
            A.Hour(
                ua=ua,
                ra=ra,
                valid=bool(valid),
                cls=cls if valid else 0,
                kind=A.kind_of(ua, ra) if valid else A.DIRECTION,
                lm=99999.0,
            )
        )
    return out


def _convert(spec, cls=3):
    hs = A.convert(_hours(spec, cls), 0.1, random.Random(A.DEFAULT_SEED))
    return [(h.ra, h.ua) if h.valid else None for h in hs], [h.source for h in hs]


def test_two_hour_calm_is_interpolated_in_thirds():
    # TalAKT.c lines 537 to 550
    vals, src = _convert([(3, 200, 1), (0, None, 1), (0, None, 1), (3, 230, 1)])
    assert vals == [(200.0, 3.0), (210.0, 0.7), (220.0, 0.7), (230.0, 3.0)]
    assert src[1:3] == ["calm_interpolated", "calm_interpolated"]


def test_one_hour_calm_gets_the_mean_plus_half_a_degree():
    # TalAKT.c line 532: r = 0.5 + (r1 + r2)/2, then rounded
    vals, _ = _convert([(3, 200, 1), (0, None, 1), (3, 230, 1)])
    assert vals[1] == (216.0, 0.7)


def test_calm_interpolation_crosses_north():
    vals, _ = _convert([(3, 350, 1), (0, None, 1), (0, None, 1), (3, 20, 1)])
    assert [v[0] for v in vals] == [350.0, 360.0, 10.0, 20.0]


def test_a_calm_is_speed_zero_whatever_the_direction():
    # "Das Programm identifiziert Kalmen anhand der Windgeschwindigkeit 0"
    vals, src = _convert([(3, 200, 1), (0, 0, 1), (0, 240, 1), (3, 210, 1)])
    assert [v[0] for v in vals] == [200.0, 203.0, 207.0, 210.0]
    assert src[1:3] == ["calm_interpolated", "calm_interpolated"]


def test_north_with_wind_stays_north():
    vals, _ = _convert([(0.3, 0, 1), (2, 0, 1), (2, 359.6, 1)])
    assert vals == [(360.0, 0.7), (360.0, 2.0), (360.0, 2.0)]


def test_long_calm_is_drawn_from_the_low_wind_distribution():
    # low-wind hours of class 2 all from 90 deg (sector 9): a long calm of
    # class 2 is drawn around 10*(9+1) = 100 deg +- 5 (TalAKT.c line 557)
    spec = [(1.0, 90, 1)] * 5 + [(0, None, 1)] * 4 + [(1.0, 90, 1)] * 5
    vals, src = _convert(spec, cls=2)
    for v, s in zip(vals[5:9], src[5:9]):
        assert s == "calm_drawn"
        assert 95.0 <= v[0] <= 105.0
        assert v[1] == 0.7


def test_long_calm_without_low_winds_of_its_class_is_uniform():
    spec = [(5.0, 90, 1)] * 3 + [(0, None, 1)] * 30 + [(5.0, 90, 1)] * 3
    vals, src = _convert(spec)
    drawn = [v[0] for v, s in zip(vals, src) if s == "calm_drawn"]
    assert len(drawn) == 30
    assert len({round(d, -1) for d in drawn}) > 10  # spread over the circle


def test_variable_wind_gets_a_uniformly_random_direction():
    vals, src = _convert([(3, 999, 1)] * 50)
    assert set(src) == {"variable_drawn"}
    assert all(1 <= v[0] <= 360 for v in vals)
    assert len({round(v[0], -1) for v in vals}) > 15


def test_gaps_of_one_or_two_hours_are_interpolated():
    # TalAKT.c lines 469 to 512: speed, direction and class
    vals, src = _convert([(3, 200, 1), (None, None, 0), (5, 220, 1)])
    assert vals[1] == (210.0, 4.0) and src[1] == "gap_interpolated"
    vals, src = _convert([(3, 200, 1), (None, None, 0), (None, None, 0), (6, 230, 1)])
    assert vals[1:3] == [(210.0, 4.0), (220.0, 5.0)]


def test_longer_gaps_stay_invalid():
    vals, src = _convert(
        [(3, 200, 1), (None, None, 0), (None, None, 0), (None, None, 0), (3, 230, 1)]
    )
    assert vals[1:4] == [None, None, None]
    assert src[1:4] == ["invalid"] * 3


def test_gap_class_is_interpolated_and_rounded_up():
    hs = _hours([(3, 200, 1), (None, None, 0), (3, 200, 1)])
    hs[0].cls, hs[2].cls = 2, 3
    A.convert(hs, 0.1, random.Random(1))
    assert hs[1].cls == 3  # int(0.5 + 2.5)
    assert hs[1].lm == A.lm_of_class(0.1, 3) == 842.0


@pytest.mark.parametrize(
    "ua, expected", [(0.72, 0.7), (0.749, 0.7), (0.75, 0.8), (0.0, 0.7), (1.23, 1.2)]
)
def test_minimum_speed_below_0_75(ua, expected):
    ra = None if ua == 0 else 200
    vals, _ = _convert([(3, 200, 1), (ua, ra, 1), (3, 200, 1)])
    assert vals[1][1] == expected


def test_km_class_follows_the_ta_luft_table():
    for k in range(1, 7):
        for z0 in A.Z0_TAL:
            assert A.km_class(z0, A.lm_of_class(z0, k)) == k
    assert A.km_class(0.1, 99999.0) == 3
    assert A.km_class(0.1, 0.0) == 0


def test_series_wind_writes_lm_zero_for_hours_without_data():
    dirs, spd, lms, hms, stats = A.series_wind(
        [200, None, None, None, 230, 240],
        [3.0, None, None, None, 3.0, 4.0],
        [99999.0] * 6,
        0.1,
        mixing_heights=[800.0] * 6,
    )
    assert lms == [99999.0, 0.0, 0.0, 0.0, 99999.0, 99999.0]
    assert stats["invalid"] == 3
    assert stats["availability"] == pytest.approx(0.5)
    assert "availability 50.0 %" in A.availability_message(stats)


def test_series_wind_missing_direction_with_wind_is_no_data():
    # QDD = 9 in an AKTerm: an invalid hour, gap rule (here interpolated)
    dirs, spd, lms, _, stats = A.series_wind(
        [200, float("nan"), 220], [3.0, 4.0, 5.0], [99999.0] * 3, 0.1
    )
    assert dirs[1] == 210.0 and lms[1] == A.lm_of_class(0.1, 3)
    assert stats["gap_interpolated"] == 1


def test_series_wind_obukhov_zero_is_an_invalid_hour():
    _, _, lms, _, stats = A.series_wind(
        [200, 210, 220, 230, 240],
        [3.0] * 5,
        [99999.0, 0.0, 0.0, 0.0, 99999.0],
        0.1,
    )
    assert lms[1:4] == [0.0, 0.0, 0.0] and stats["invalid"] == 3


def test_same_seed_same_series():
    spec = [(3, 999, 1)] * 5 + [(0, None, 1)] * 5 + [(2, 100, 1)]
    assert _convert(spec) == _convert(spec)


def test_speed_count_only_counts_changed_speeds():
    # 0.7 m/s is already the minimum (converter output): not counted; a calm
    # and 0.72 m/s are set to 0.7 m/s: counted
    *_, stats = A.series_wind(
        [200, 210, 220, 230], [0.7, 0.0, 0.72, 3.0], [99999.0] * 4, 0.1
    )
    assert stats["speed_raised"] == 2
    assert "2 speed(s) set to 0.7 m/s" in A.availability_message(stats)


# --- malformed input and gap provenance (pre-push review of v13) ----------

INF = float("inf")


@pytest.mark.parametrize(
    "direction, speed, obukhov",
    [
        (90, INF, 50),  # OverflowError before
        (90, -INF, 50),
        (INF, 1.0, 50),  # was a variable wind
        (-INF, 1.0, 50),
        (90, 1.0, INF),  # was a valid hour with L = inf
        (90, 1.0, float("nan")),
        (-400, 1.0, 50),  # IndexError before
        (-10, 1.0, 50),  # a wrong sector before
        (90, -1.0, 50),  # a calm at 0.7 m/s before
        ("x", 1.0, 50),
    ],
)
def test_malformed_values_are_hours_without_data(direction, speed, obukhov):
    dirs, spd, lms, hms, stats = A.series_wind([direction], [speed], [obukhov], 0.1)
    assert lms == [0.0] and stats["invalid"] == 1 and stats["availability"] == 0.0


def test_calm_with_any_direction_is_still_a_calm():
    # AUSTAL: speed 0 is a calm whatever the direction, also a negative one
    dirs, spd, lms, _, stats = A.series_wind([-400], [0.0], [50], 0.1)
    assert stats["invalid"] == 0 and spd == [0.7] and 1 <= dirs[0] <= 360


@pytest.mark.parametrize("hm", [INF, float("nan"), -5.0, 0.0, "x"])
def test_mixing_height_not_finite_positive_is_not_given(hm):
    """Written as 0 (A.HM_NOT_GIVEN): AUSTAL then computes its own."""
    *_, hms, stats = A.series_wind([90], [3.0], [50], 0.1, mixing_heights=[hm])
    assert hms == [A.HM_NOT_GIVEN] == [0.0] and stats["invalid"] == 0
    assert stats["hm_not_given"] == 1
    assert "hm = 0" in A.mixing_height_message(stats)


def test_mixing_height_given_is_written_and_invalid_hour_gets_zero():
    *_, hms, stats = A.series_wind(
        [90, None, None, None, 90],
        [3.0, None, None, None, 3.0],
        [50] * 5,
        0.1,
        mixing_heights=[800, 914.4, 914.4, 914.4, 600],
    )
    assert hms == [800, 0.0, 0.0, 0.0, 600]  # 3-hour gap: invalid hours
    assert stats["hm_not_given"] == 0 and A.mixing_height_message(stats) is None


@pytest.mark.parametrize(
    "neighbours, expected",
    [
        ([800, 600], 700.0),  # both given: interpolated
        ([None, 600], 0.0),  # one missing: not the gap row's own 999
        ([800, None], 0.0),
        ([None, None], 0.0),
    ],
)
def test_gap_hour_mixing_height_only_from_its_neighbours(neighbours, expected):
    """A gap hour takes its mixing height from its two neighbours or has
    none; the value on the gap row itself (here 999, a placeholder) is not
    kept."""
    _, spd, lms, hms, stats = A.series_wind(
        [90, None, 90],
        [2.0, None, 2.0],
        [50, 0, 50],
        0.1,
        mixing_heights=[neighbours[0], 999, neighbours[1]],
    )
    assert stats["gap_interpolated"] == 1 and spd[1] == 2.0
    assert hms[1] == expected
    assert stats["hm_not_given"] == (expected == 0.0) + sum(
        v is None for v in neighbours
    )


@pytest.mark.parametrize("lm", [0.01, -0.01, 0.049, -0.049])
def test_obukhov_length_written_as_zero_is_no_data(lm):
    """|L| < 0.05 m would be written as 0.0 (lm%7.1f), AUSTAL's code for an
    hour without data, so it is no data as input already."""
    _, _, lms, _, stats = A.series_wind([90] * 4, [3.0] * 4, [lm] * 4, 0.1)
    assert lms == [0.0] * 4 and stats["invalid"] == 4
    assert all(f"{v:7.1f}".strip() in ("0.0", "-0.0") for v in lms)


@pytest.mark.parametrize("lm", [0.05, -0.05, 0.1])
def test_smallest_obukhov_length_written_is_not_zero(lm):
    _, _, lms, _, stats = A.series_wind([90], [3.0], [lm], 0.1)
    assert stats["invalid"] == 0 and float(f"{lms[0]:7.1f}") != 0.0


@pytest.mark.parametrize("speed", [1e308, 150.1, 1e6])
def test_speed_above_maximum_is_no_data(speed):
    _, _, lms, _, stats = A.series_wind([90], [speed], [50], 0.1)
    assert lms == [0.0] and stats["invalid"] == 1


def test_speed_at_maximum_is_kept():
    _, spd, _, _, stats = A.series_wind([90], [A.U_MAX], [50], 0.1)
    assert spd == [A.U_MAX] and stats["invalid"] == 0


@pytest.mark.parametrize("z0", [0.0, -0.1, INF, float("nan"), None])
def test_roughness_must_be_finite_positive(z0):
    with pytest.raises(ValueError, match="roughness length"):
        A.series_wind([90], [3.0], [50], z0)


def test_low_wind_rose_ignores_values_that_are_not_directions():
    # convert() called directly with an hour series_wind would not build
    hours = [
        A.Hour(1.0, -400.0, cls=3, kind=A.DIRECTION, lm=99999.0),
        A.Hour(0.0, None, cls=3, kind=A.CALM, lm=99999.0),
    ]
    A.convert(hours, 0.1)  # IndexError before
    assert 1 <= hours[1].ra <= 360


def test_gap_between_calms_keeps_its_gap_provenance():
    # The reviewer's case: the gap hour becomes a calm with a drawn direction
    # but is still a gap hour (speed, class, lm interpolated).
    dirs, spd, lms, hms, stats = A.series_wind(
        [None, None, None], [0, None, 0], [50, 0, 50], 0.1
    )
    assert stats["gap_interpolated"] == 1 and stats["calm_drawn"] == 3
    assert stats["invalid"] == 0
    hours = [
        A.Hour(0, None, cls=2, kind=A.CALM, lm=200, hm=200),
        A.Hour(None, None, valid=False),
        A.Hour(0, None, cls=2, kind=A.CALM, lm=200, hm=200),
    ]
    A.convert(hours, 0.1)
    assert [h.gap for h in hours] == [False, True, False]
    assert hours[1].source == "calm_drawn"
    assert hours[1].lm == A.lm_of_class(0.1, 2) and hours[1].hm == 200


def test_speed_count_includes_gap_hours():
    # neighbours 0.5 and 0.6 m/s (raised), gap 0.55 m/s (raised too)
    *_, stats = A.series_wind([100, None, 120], [0.5, None, 0.6], [50, 0, 50], 0.1)
    assert stats["gap_interpolated"] == 1 and stats["speed_raised"] == 3


@pytest.mark.parametrize("hm", [0.01, 0.049, 1e308, 10000.1])
def test_mixing_height_outside_range_is_not_given(hm):
    """Below 0.05 m hm%7.1f writes 0.0; above 10 km is OpenALAQS's bound."""
    *_, hms, stats = A.series_wind([90], [3.0], [50], 0.1, mixing_heights=[hm])
    assert hms == [0.0] and stats["hm_not_given"] == 1


@pytest.mark.parametrize("hm", [0.05, 10000.0])
def test_mixing_height_at_range_ends_is_written(hm):
    *_, hms, stats = A.series_wind([90], [3.0], [50], 0.1, mixing_heights=[hm])
    assert hms == [hm] and float(f"{hms[0]:7.1f}") > 0


def test_gap_height_between_absurd_heights_is_finite():
    """The review's case: neighbours of 1e308 are not given, so the gap hour
    has no height (no overflow to infinity)."""
    *_, hms, stats = A.series_wind(
        [90, None, 90],
        [2, None, 2],
        [50, 0, 50],
        0.1,
        mixing_heights=[1e308, 999, 1e308],
    )
    assert hms == [0.0, 0.0, 0.0] and stats["hm_not_given"] == 3
    assert all(math.isfinite(h) for h in hms)


@pytest.mark.parametrize("lm", [1e308, -1e308, 1e6, -100000.0])
def test_obukhov_length_beyond_neutral_is_written_neutral(lm):
    """|L| above 99999 m is neutral (class III/1 in every z0 column) and is
    written as 99999, which fits lm%7.1f (1e308 would take 311 characters)."""
    _, _, lms, _, stats = A.series_wind([90], [3.0], [lm], 0.1)
    assert lms == [A.LM_NEUTRAL] and stats["invalid"] == 0
    assert len(f"{lms[0]:7.1f}") == 7
    assert A.km_class(0.1, lm) == A.km_class(0.1, A.LM_NEUTRAL) == 3


def test_mixing_height_written():
    assert A.mixing_height_written([0.0, 800.0])
    assert not A.mixing_height_written([0.0, 0.0])
    assert not A.mixing_height_written([])
