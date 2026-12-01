"""AUSTAL's own rules for the meteorology of a time series (series.dmna).

AUSTAL reads an explicit series.dmna literally, "als umgesetzte AKTerm"
(program description 3.5.2): it expects the conversion it applies to an
AKTerm to have been done already. This module applies that conversion to
hourly wind and stability so that the series OpenALAQS writes is what AUSTAL
itself would make of the same data. It is used by both series writers (the
plugin's AUSTALOutputModule and austal_prep, i.e. the standalone pipeline and
the Dataiku library) and by scripts/metar_to_alaqs_meteo.py. Standard library
only.

Steps, in the order of TalAKT.c (AUSTAL 3.3.0, header lines 32 to 37) and the
program description 3.5.1 ("Umsetzung"):

  2. spread reported values within their reporting step: done by the METAR
     converter only (the writers do not know the reporting step);
  3. variable winds ("umlaufend", direction > 360 with wind): uniformly random
     direction (TalAKT.c line 377);
  4. per stability class, the direction distribution of low winds,
     0 < u <= 1.25 m/s (lines 447 to 467);
  5. gaps of 1 or 2 hours (invalid hours) interpolated: speed, direction and
     class (lines 469 to 512); longer gaps stay invalid;
  6. calms (speed 0, whatever the direction; line 522): 1 or 2 hours between
     hours with wind interpolated (lines 525 to 550), longer calms drawn from
     the low-wind distribution of the hour's class (lines 551 to 560);
  7. speed below 0.75 m/s becomes 0.7 m/s (line 572);
  8. direction rounded to 1 degree with 0 written as 360, speed rounded to
     0.1 m/s (lines 576 to 583).

An hour that stays invalid is written with Obukhov length 0: AUSTAL's code for
a missing hour (program description, the "-z" paragraph after 3.5.1). AUSTAL
drops it from the run and from the averages (TalBlm.c line 1303, TalWrk.c
lines 1360 and 1883) and reports the availability; TA Luft asks for at least
90 % valid hours in a year (program description, section on evaluation).

Two details are kept as AUSTAL has them: a 1-hour calm gets the mean of its
neighbours plus 0.5 degree before the final rounding (line 532), and a long
calm drawn from low-wind sector ir is placed around 10*(ir+1) degrees
(line 557), one sector clockwise of the sector it was counted in.

The random numbers come from random.Random(seed); AUSTAL also starts from a
fixed seed (TalAKT.c line 68, Seed = 11111, option -s), so a run is
reproducible. The generator differs from AUSTAL's, so the draws are not the
same numbers.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import List, Optional, Sequence

# TalAKT.c lines 99 to 101 and 112.
U_MIN = 0.70  # TatUmin: speed written for winds below U_LOW
U_LOW = 0.75  # TatUlow
U_REF = 1.25  # TatUref: upper limit of "low wind" for the calm distribution
DR = 5.0  # half width (degrees) of the spread of a drawn calm direction
DEFAULT_SEED = 11111  # TalAKT.c line 68
# Not AUSTAL's: a speed above U_MAX is no data. AUSTAL sets no upper limit;
# this one lies above any measured hourly mean wind and above the METAR
# converter's own bound (250 kt, 128.6 m/s), and keeps absurd values (1e308)
# from failing in the rounding.
U_MAX = 150.0
# An Obukhov length written as 0.0 (lm%7.1f) is AUSTAL's code for an hour
# without data, so a length that rounds to it is no data already as input.
LM_WRITTEN_ZERO = 0.05
# Mixing height written when none is given: AUSTAL then computes its own from
# u* and L (TalBlm.c, BlmParam: "if (hma <= 0) hm = getHm(ust, lmo)"), as it
# does for an AKTerm, whose mixing height it never reads.
HM_NOT_GIVEN = 0.0
# |L| above LM_NEUTRAL is neutral and written as LM_NEUTRAL: 1/L is then below
# 1e-5 1/m, neutral in every column of the Klug/Manier table (class III/1),
# and the value fits lm%7.1f (1e308 would be written with 311 characters).
LM_NEUTRAL = 99999.0
# Mixing heights OpenALAQS writes as given (m): from the smallest value that
# hm%7.1f does not write as 0.0 up to a bound of OpenALAQS (not of AUSTAL),
# far above any convective boundary layer. Outside it a height is not given.
HM_MIN = 0.05
HM_MAX = 10000.0

# TA Luft roughness classes and Obukhov lengths per Klug/Manier class
# (TalInp.c lines 155 to 162). Rows: class 1 (I, very stable) to 6 (V, very
# unstable); columns: the z0 classes.
Z0_TAL = (0.01, 0.02, 0.05, 0.10, 0.20, 0.50, 1.0, 1.5, 2.0)
LM_TAL = (
    (5, 7, 9, 13, 17, 28, 44, 60, 77),
    (25, 31, 44, 59, 81, 133, 207, 280, 358),
    (354, 448, 631, 842, 1160, 1893, 2951, 4000, 5107),
    (-37, -47, -66, -88, -122, -199, -310, -420, -536),
    (-15, -19, -27, -36, -49, -80, -125, -170, -217),
    (-6, -8, -11, -15, -20, -33, -52, -70, -89),
)

# Pasquill-Gifford classes (METAR converter) to Klug/Manier classes: F -> I,
# E -> II, D -> III/1, C -> III/2, B -> IV, A -> V.
PG_TO_KM = {"F": 1, "E": 2, "D": 3, "C": 4, "B": 5, "A": 6}
KM_TO_PG = {v: k for k, v in PG_TO_KM.items()}

# Kinds of hour.
DIRECTION = "direction"  # wind with a direction
CALM = "calm"  # speed 0 (any direction given is not used)
VARIABLE = "variable"  # wind all the way round: uniformly random direction
LIGHT_VARIABLE = "light_variable"  # light wind without a direction (METAR VRB
# below 3 kt): handled like a calm, as decided for the METAR converter


def z0_index(z0: float) -> int:
    """TipZ0index (TalInp.c line 243)."""
    for i in range(len(Z0_TAL) - 1):
        if z0 < 0.5 * (Z0_TAL[i] + Z0_TAL[i + 1]):
            return i
    return len(Z0_TAL) - 1


def km_class(z0: float, lm: float) -> int:
    """Klug/Manier class 1 to 6 of an Obukhov length (TipKMclass, TalInp.c
    line 253); 0 for lm == 0 (invalid hour)."""
    if not lm:
        return 0
    iz = z0_index(z0)
    rlm = 1.0 / lm
    for k in range(5):
        if rlm > 0.5 * (1.0 / LM_TAL[k][iz] + 1.0 / LM_TAL[k + 1][iz]):
            return k + 1
    return 6


def lm_of_class(z0: float, k: int) -> float:
    """Obukhov length of class k (TipMOvalue, TalInp.c line 265)."""
    ik = k - 1 if 1 <= k <= 6 else 2
    return float(LM_TAL[ik][z0_index(z0)])


@dataclass
class Hour:
    """One hour of meteorology, as given (before the conversion).

    ua: speed in m/s (None if missing); ra: direction in degrees (None if
    missing or not reported); valid: False for an hour without data (the
    gap rule applies); cls: Klug/Manier class 1 to 6 (0 if invalid); kind:
    DIRECTION, CALM, VARIABLE or LIGHT_VARIABLE; lm, hm: Obukhov length and
    mixing height as given (hm may be None); source, gap, raised: set by
    convert(). `source` says where the direction came from; `gap` is True
    for an hour filled by the gap rule (its speed, class, lm and hm are
    interpolated, hm only when both neighbours have one; the hour's own hm,
    if any, is dropped) whatever its direction then becomes; `raised` is True when
    the minimum-speed rule changed the speed.
    """

    ua: Optional[float]
    ra: Optional[float]
    valid: bool = True
    cls: int = 0
    kind: str = DIRECTION
    lm: Optional[float] = None
    hm: Optional[float] = None
    source: str = "given"  # given, gap_interpolated, calm_interpolated,
    # calm_drawn, variable_drawn, invalid
    gap: bool = False
    raised: bool = False


def kind_of(ua: Optional[float], ra: Optional[float]) -> str:
    """Kind of an hour from speed and direction, as AUSTAL reads an AKTerm:
    speed 0 is a calm whatever the direction; a direction above 360 with wind
    is a variable wind ("umlaufend")."""
    if ua is not None and ua <= 0:
        return CALM
    if ra is not None and ra > 360:
        return VARIABLE
    return DIRECTION


def _wrap(r: float) -> float:
    if r < 0:
        r += 360.0
    elif r >= 360:
        r -= 360.0
    return r


def _has_wind(h: Hour) -> bool:
    # AUSTAL's test for a neighbour of a calm: valid and UA > 0, i.e. an hour
    # with a usable direction.
    return h.valid and h.kind in (DIRECTION, VARIABLE) and (h.ua or 0) > 0


def _step3_variable(hours: List[Hour], rng: random.Random) -> None:
    """Variable winds: uniformly random direction (TalAKT.c line 377)."""
    for h in hours:
        if h.valid and h.kind == VARIABLE:
            h.ra = 360.0 * rng.random()
            h.source = "variable_drawn"


def _step4_low_wind_rose(hours: List[Hour]) -> List[List[float]]:
    """Cumulative low-wind (0 < u <= 1.25 m/s) direction distribution per
    class, 36 sectors; uniform for a class without low winds (TalAKT.c
    lines 447 to 467)."""
    frq = [[0.0] * 36 for _ in range(7)]
    for h in hours:
        if not h.valid or not (1 <= h.cls <= 6) or h.ra is None:
            continue
        if not 0 <= h.ra <= 360:
            continue  # not a direction (series_wind never passes one)
        if h.kind not in (DIRECTION, VARIABLE):
            continue
        if 0 < (h.ua or 0.0) <= U_REF:
            ir = int(0.5 + 0.1 * h.ra)
            frq[h.cls][0 if ir > 35 else ir] += 1
    for k in range(1, 7):
        for ir in range(1, 36):
            frq[k][ir] += frq[k][ir - 1]
        tot = frq[k][35]
        if tot == 0:
            frq[k] = [(ir + 1) / 36.0 for ir in range(36)]
        else:
            frq[k] = [f / tot for f in frq[k]]
    return frq


def _gap_directions(h1: Hour, h2: Hour):
    """Directions of the two neighbours of a gap, as TalAKT.c takes them: a
    calm (or a neighbour without a direction) takes the other's; the shorter
    way round."""
    r1, r2 = h1.ra, h2.ra
    if (h1.ua or 0.0) == 0 or r1 is None:
        r1 = r2
    elif (h2.ua or 0.0) == 0 or r2 is None:
        r2 = r1
    if r1 is None or r2 is None:
        return None, None
    if r2 - r1 > 180:
        r1 += 360
    elif r1 - r2 > 180:
        r2 += 360
    return r1, r2


def _fill_gap_hour(g: Hour, h1: Hour, h2: Hour, w1: float, w2: float, z0: float):
    w = w1 + w2
    g.ua = (w1 * (h1.ua or 0.0) + w2 * (h2.ua or 0.0)) / w
    r1, r2 = _gap_directions(h1, h2)
    g.ra = None if r1 is None else _wrap((w1 * r1 + w2 * r2) / w)
    g.cls = int(0.5 + (w1 * h1.cls + w2 * h2.cls) / w)
    g.lm = lm_of_class(z0, g.cls)
    # A gap hour takes everything from its neighbours: its own mixing height
    # (often a placeholder of a row added to fill the period) is not kept.
    g.hm = (
        (w1 * h1.hm + w2 * h2.hm) / w
        if h1.hm is not None and h2.hm is not None
        else None
    )
    if g.ua <= 0:
        g.kind = CALM
    elif g.ra is None:
        g.kind = LIGHT_VARIABLE
    else:
        g.kind = DIRECTION
    g.valid = True
    g.source = "gap_interpolated"
    g.gap = True


def _step5_gaps(hours: List[Hour], z0: float) -> None:
    """Gaps of 1 or 2 invalid hours interpolated: speed, direction and class
    (TalAKT.c lines 469 to 512); longer gaps stay invalid."""
    n = len(hours)
    i = 1
    while i < n - 1:
        if not hours[i].valid and hours[i - 1].valid:
            if hours[i + 1].valid:
                _fill_gap_hour(hours[i], hours[i - 1], hours[i + 1], 1.0, 1.0, z0)
            elif i < n - 2 and hours[i + 2].valid:
                h1, h2 = hours[i - 1], hours[i + 2]
                _fill_gap_hour(hours[i], h1, h2, 2.0, 1.0, z0)
                _fill_gap_hour(hours[i + 1], h1, h2, 1.0, 2.0, z0)
                i += 1
        i += 1


def _shorter_way(r1: float, r2: float):
    if r2 - r1 > 180:
        r1 += 360
    elif r1 - r2 > 180:
        r2 += 360
    return r1, r2


def _is_calm(h: Hour) -> bool:
    return h.valid and h.kind in (CALM, LIGHT_VARIABLE)


def _step6_calms(hours: List[Hour], frq, rng: random.Random) -> None:
    """Calm directions: 1 or 2 hours between hours with wind interpolated
    (TalAKT.c lines 515 to 550), otherwise drawn from the low-wind
    distribution of the hour's class (lines 551 to 560)."""
    n = len(hours)
    i = 0
    while i < n:
        h = hours[i]
        if not _is_calm(h):
            i += 1
            continue
        prev_ok = i > 0 and _has_wind(hours[i - 1])
        if prev_ok and i < n - 1 and _has_wind(hours[i + 1]):
            r1, r2 = _shorter_way(hours[i - 1].ra, hours[i + 1].ra)
            h.ra = _wrap(0.5 + (r1 + r2) / 2.0)  # + 0.5 as TalAKT.c line 532
            h.source = "calm_interpolated"
        elif prev_ok and i < n - 2 and _has_wind(hours[i + 2]):
            r1, r2 = _shorter_way(hours[i - 1].ra, hours[i + 2].ra)
            h.ra = _wrap((2 * r1 + r2) / 3.0)
            h.source = "calm_interpolated"
            nxt = hours[i + 1]
            nxt.ra = _wrap((r1 + 2 * r2) / 3.0)
            if _is_calm(nxt):
                nxt.source = "calm_interpolated"
            i += 1
        else:
            cum = frq[h.cls] if 1 <= h.cls <= 6 else frq[3]
            w = rng.random()
            ir = next((k for k in range(36) if cum[k] >= w), 35)
            h.ra = _wrap(10.0 * (ir + 1) + DR * (2.0 * rng.random() - 1.0))
            h.source = "calm_drawn"
        i += 1


def _step7_8_minimum_and_rounding(hours: List[Hour]) -> None:
    """Speed below 0.75 m/s becomes 0.7 m/s (TalAKT.c line 572); direction
    rounded to 1 degree with 0 written as 360, speed to 0.1 m/s (lines 576
    to 583)."""
    for h in hours:
        if not h.valid:
            h.source = "invalid"
            continue
        u = h.ua or 0.0
        if u < U_LOW:
            h.raised = abs(u - U_MIN) > 1e-9
            u = U_MIN
        h.ua = round(0.1 * int(0.5 + 10.0 * u), 1)
        r = int(0.5 + (h.ra if h.ra is not None else 0.0))
        h.ra = float(360 if r % 360 == 0 else r % 360)


def convert(
    hours: List[Hour],
    z0: float,
    rng: Optional[random.Random] = None,
) -> List[Hour]:
    """Apply steps 3 to 8 to `hours` (in place; returns the list).

    After the call every valid hour has a direction in 1..360 and a speed of
    at least U_MIN; invalid hours keep valid == False (write them with
    Obukhov length 0). An interpolated gap hour gets the class interpolated
    as AUSTAL does and lm = lm_of_class(z0, cls); hm is interpolated
    linearly when both neighbours have one, otherwise None.
    """
    rng = rng or random.Random(DEFAULT_SEED)
    _step3_variable(hours, rng)
    frq = _step4_low_wind_rose(hours)
    _step5_gaps(hours, z0)
    _step6_calms(hours, frq, rng)
    _step7_8_minimum_and_rounding(hours)
    return hours


def _finite(x) -> Optional[float]:
    """A finite float, or None (missing, text, NaN or infinite)."""
    if x is None:
        return None
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def series_wind(
    directions: Sequence,
    speeds: Sequence,
    obukhov: Sequence,
    z0: float,
    missing: Optional[Sequence[bool]] = None,
    mixing_heights: Optional[Sequence] = None,
    seed: int = DEFAULT_SEED,
):
    """Wind and stability to write into series.dmna, from the meteorology as
    given. Used by both series writers.

    An hour is without data (gap rule: interpolated in a gap of 1 or 2
    hours, otherwise invalid) when `missing` says so, when its speed is
    missing, not finite, negative or above U_MAX, when its direction is
    missing, not finite or negative while the speed is not 0, or when its
    Obukhov length is missing, not finite or would be written as 0.0
    (|L| < 0.05 m; 0 is AUSTAL's own code for a missing hour). An |L| above
    LM_NEUTRAL is written as LM_NEUTRAL (neutral). A speed of 0
    is a calm whatever the direction (AUSTAL reads no direction for a calm).
    Direction 999 (or any value above 360) with wind is a variable wind. A
    mixing height outside HM_MIN to HM_MAX (0.05 m to 10 km), or not a
    number, is treated as not given. Raises ValueError for a roughness length z0 that is not a finite
    positive number.

    Returns (directions, speeds, obukhov, mixing_heights, stats) where the
    first four are the lists to write as they are (obukhov 0 for an invalid
    hour; mixing height HM_NOT_GIVEN, 0, where none is given or the hour is
    invalid, so AUSTAL computes its own) and stats counts the hours by what
    was done to them.
    """
    z0 = _finite(z0)
    if z0 is None or z0 <= 0:
        raise ValueError(f"roughness length z0 must be a positive number, not {z0!r}")
    n = len(speeds)
    missing = list(missing) if missing is not None else [False] * n
    hms = list(mixing_heights) if mixing_heights is not None else [None] * n
    hours: List[Hour] = []
    for i in range(n):
        ua, ra, lm = _finite(speeds[i]), _finite(directions[i]), _finite(obukhov[i])
        hm = _finite(hms[i])
        if hm is not None and not HM_MIN <= hm <= HM_MAX:
            hm = None
        if ua is not None and not 0 <= ua <= U_MAX:
            ua = None  # a negative speed is no data, not a calm
        if ra is not None and ra < 0:
            ra = None  # not a direction (0 to 360, or above 360: variable)
        if lm is not None and abs(lm) > LM_NEUTRAL:
            lm = LM_NEUTRAL  # neutral, class III/1 either way
        no_data = (
            missing[i]
            or ua is None
            or (ra is None and ua != 0)
            or lm is None
            or abs(lm) < LM_WRITTEN_ZERO
        )
        if no_data:
            hours.append(Hour(ua=None, ra=None, valid=False, hm=hm))
            continue
        hours.append(
            Hour(
                ua=ua,
                ra=ra,
                valid=True,
                cls=km_class(z0, lm),
                kind=kind_of(ua, ra),
                lm=lm,
                hm=hm,
            )
        )
    convert(hours, z0, random.Random(seed))
    stats = {
        "hours": n,
        "invalid": sum(1 for h in hours if not h.valid),
        # gap hours, whatever their direction then became (a gap between
        # calms is a calm with a drawn direction)
        "gap_interpolated": sum(1 for h in hours if h.gap),
        "calm_interpolated": sum(1 for h in hours if h.source == "calm_interpolated"),
        "calm_drawn": sum(1 for h in hours if h.source == "calm_drawn"),
        "variable_drawn": sum(1 for h in hours if h.source == "variable_drawn"),
        # hours whose speed the minimum rule changed (below 0.75 m/s and not
        # already 0.7 m/s), gap hours included
        "speed_raised": sum(1 for h in hours if h.raised),
    }
    stats["availability"] = (n - stats["invalid"]) / n if n else 1.0
    dirs = [h.ra if h.valid else 0.0 for h in hours]
    spd = [h.ua if h.valid else 0.0 for h in hours]
    lms = [h.lm if h.valid else 0.0 for h in hours]
    hm_out = [h.hm if h.valid and h.hm is not None else HM_NOT_GIVEN for h in hours]
    stats["hm_not_given"] = sum(
        1 for h in hours if h.valid and h.hm is None
    )  # valid hours whose mixing height AUSTAL computes
    return dirs, spd, lms, hm_out, stats


def availability_message(stats: dict) -> Optional[str]:
    """A log line for the series writers, or None when nothing was changed."""
    changed = (
        stats["invalid"]
        + stats["gap_interpolated"]
        + stats["calm_interpolated"]
        + stats["calm_drawn"]
        + stats["variable_drawn"]
        + stats["speed_raised"]
    )
    if not changed:
        return None
    return (
        "series.dmna meteorology (AUSTAL's AKTerm rules): "
        f"{stats['invalid']} invalid hour(s) written with lm = 0, "
        f"{stats['gap_interpolated']} gap hour(s) interpolated, "
        f"{stats['calm_interpolated']} calm direction(s) interpolated, "
        f"{stats['calm_drawn']} calm direction(s) drawn, "
        f"{stats['variable_drawn']} variable direction(s) drawn, "
        f"{stats['speed_raised']} speed(s) set to {U_MIN} m/s; "
        f"availability {100.0 * stats['availability']:.1f} %"
    )


def mixing_height_written(mixing_heights) -> bool:
    """True when at least one hour of the hm column (as series_wind returns
    it) is a mixing height. AUSTAL stops when austal.txt declares `hm ?` and
    no hour of the column is positive ("no valid values of HM found",
    TalInp.c error 250, checked with AUSTAL 3.3.0), so the writers declare
    `hm ?` only then; without it AUSTAL computes the height in every hour,
    which is what an hm column of zeros asks for."""
    return any(h > 0 for h in mixing_heights)


NO_MIXING_HEIGHT_MESSAGE = (
    "series.dmna: no hour has a mixing height between 0.05 m and 10 km, so "
    "'hm ?' is left out of austal.txt and AUSTAL computes the mixing height "
    "in every hour (AUSTAL stops when the hm column has no positive value)"
)


def mixing_height_message(stats: dict) -> Optional[str]:
    """A log line for a series with an hm column, or None."""
    n = stats.get("hm_not_given", 0)
    if not n:
        return None
    return (
        f"series.dmna: {n} valid hour(s) without a mixing height (missing, "
        "outside 0.05 m to 10 km, or a gap hour without two neighbours that "
        "have one) written as hm = 0; AUSTAL computes its own for them"
    )


AVAILABILITY_TA_LUFT = 0.90
