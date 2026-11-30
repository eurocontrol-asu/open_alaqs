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


GARBLED_ALK = (
    "KALK 160756 NO CARRIER RING CONNECT 12345 METAR PHNG 160757Z "
    "05008KT 10SM FEW030 22/17 A3002"
)


def test_report_must_start_with_its_header():
    """A garbled record carrying another station's report further on (found
    in IEM data for ALK, Nov 2026) is not used: before, its time and weather
    were taken from the embedded PHNG report and filed under KALK."""
    assert M.report_problem(GARBLED_ALK, "KALK") == "no header"
    assert M.report_problem(GARBLED_ALK) == "no header"
    assert M.parse_metar(GARBLED_ALK, dt.date(2021, 3, 16)) is None
    ok = "KALK 160756Z AUTO 22017KT 10SM CLR 12/M02 A2992"
    assert M.report_problem(ok, "KALK") is None
    assert M.report_problem("METAR " + ok, "KALK") is None
    assert M.report_problem("SPECI COR " + ok, "kalk") is None
    obs = M.parse_metar(ok, dt.date(2021, 3, 16))
    assert (
        obs.station == "KALK" and obs.time_utc.hour == 7 and obs.time_utc.minute == 56
    )


def test_two_reports_in_one_record_and_other_station():
    two = "KALK 160756Z 22017KT 12/M02 A2992 KALK 160856Z 22015KT 13/M02 A2991"
    assert M.report_problem(two) == "several reports"
    phng = "PHNG 160757Z 05008KT 10SM FEW030 22/17 A3002"
    assert M.report_problem(phng, "KALK") == "other station"
    assert M.report_problem(phng) is None  # no --station: not checked


def test_filter_runs_before_dedup_so_a_garbled_record_cannot_replace_a_report():
    t = dt.datetime(2021, 3, 16, 7, 56, tzinfo=dt.timezone.utc)
    good = "KALK 160756Z AUTO 22017KT 10SM CLR 12/M02 A2992"
    stats = {}
    kept = list(
        M.dedup_stream(
            M.filter_reports([(t, good), (t, GARBLED_ALK)], "KALK", stats), stats
        )
    )
    assert kept == [(t, good)]
    assert stats["n_rejected_no_header"] == 1
    stats = {}
    list(M.filter_reports([(t, "PHNG 160757Z 05008KT 22/17 A3002")], "KALK", stats))
    assert stats["n_rejected_other_station"] == 1
    assert stats["rejected_stations"] == {"PHNG": 1}


def test_valid_records_that_the_header_check_must_keep():
    """Found in the IEM files of the METAR evaluation (26 Nov 2026): records
    rebuilt from GHCNh name the station by its 3-character code (at EDU 7 % of
    the hours have no other record); Canadian part-time stations put the time
    of the next report in the remarks; runway-state groups end in Z; COR may
    precede METAR."""
    ghcnh = "METAR CYS 061801Z AUTO 27011KT 05/M05 A2980 RMK AO2 T00501050 IEM_GHCNH"
    assert M.report_problem(ghcnh) is None
    assert M.report_problem(ghcnh, "KCYS") is None
    assert M.report_problem(ghcnh, "KDEN") == "other station"
    last = (
        "CWEU 020300Z 08004KT 15SM SKC M37/M42 A2967 RMK IC LAST OBS/NEXT "
        "020600Z SLP049"
    )
    assert M.report_problem(last, "CWEU") is None
    runway = "ULLI 162130Z 00000MPS 2500 BR BKN008 OVC015 10/10 Q1021 R28L/090060Z"
    assert M.report_problem(runway, "ULLI") is None
    cor = "COR METAR SEGU 061600Z 19005KT 160V220 9999 FEW020 25/20 Q1010"
    assert M.report_problem(cor, "SEGU") is None
    obs = M.parse_metar(ghcnh, dt.date(2023, 8, 6))
    assert obs.station == "CYS" and obs.time_utc.hour == 18


def test_second_reports_are_still_rejected():
    embedded = (
        "WAMM 052130Z VRB01KT 5000 -TSRA FEW018CB 25/25 Q1009 RMK CB IN APCH "
        "METAR WIBB 052130Z 00000KT 8000 FEW013 27/26 Q1006"
    )
    assert M.report_problem(embedded, "WAMM") == "several reports"
    spliced = (
        "K1P1 101855Z AUTO 7SM CL 437 SPUS80 KWBC 101912 SPECI KDBQ 101909Z "
        "25019G30KT 2SM +TSRA 19/19 A3002"
    )
    assert M.report_problem(spliced) == "several reports"
    assert M.report_problem(GARBLED_ALK) == "no header"


def test_station_aliases():
    hto = "KHTO 010015Z AUTO 33009G15KT 10SM CLR M12/M20 A3026"
    assert M.report_problem(hto, "KJPX") == "other station"
    assert M.report_problem(hto, "KJPX,KHTO") is None
    assert M.report_problem(hto, "kjpx, khto") is None


def _iem_csv(tmp_path, rows):
    p = tmp_path / "iem.csv"
    lines = ["station,valid,metar"]
    for stn, valid, metar in rows:
        lines.append(f"{stn},{valid},{metar}")
    p.write_text("\n".join(lines) + "\n")
    return p


def test_iem_station_code_stands_for_the_station(tmp_path):
    """Records rebuilt from GHCNh carry IEM's identifier (FAI for PAFA),
    which is also the file's station column: kept with --station PAFA, also
    when such a record comes before the first real report."""
    p = _iem_csv(
        tmp_path,
        [
            (
                "FAI",
                "2023-08-06 17:00",
                "METAR FAI 061700Z 27011KT 05/M05 A2980 RMK IEM_GHCNH",
            ),
            ("FAI", "2023-08-06 17:53", "PAFA 061753Z 27011KT 10SM 05/M05 A2980"),
            (
                "FAI",
                "2023-08-06 18:00",
                "METAR FAI 061800Z 27012KT 05/M05 A2980 RMK IEM_GHCNH",
            ),
        ],
    )
    stats = {}
    kept = list(M.filter_reports(M.iter_observations(str(p), "iem-csv"), "PAFA", stats))
    assert len(kept) == 3
    assert stats["n_kept_iem_code"] == 2 and stats["iem_codes"] == ["FAI"]
    assert stats["n_rejected_other_station"] == 0


def test_iem_code_of_another_station_is_not_learned(tmp_path):
    """A multi-station IEM download: the other station's rows, GHCNh or not,
    stay rejected (its code never carries a PAFA report)."""
    p = _iem_csv(
        tmp_path,
        [
            ("FAI", "2023-08-06 17:53", "PAFA 061753Z 27011KT 10SM 05/M05 A2980"),
            ("ANC", "2023-08-06 17:53", "PANC 061753Z 18008KT 10SM 12/08 A2990"),
            (
                "ANC",
                "2023-08-06 18:00",
                "METAR ANC 061800Z 18008KT 12/08 A2990 RMK IEM_GHCNH",
            ),
            (
                "FAI",
                "2023-08-06 18:00",
                "METAR ANC 061800Z 18008KT 12/08 A2990 RMK IEM_GHCNH",
            ),
        ],
    )
    stats = {}
    kept = list(M.filter_reports(M.iter_observations(str(p), "iem-csv"), "PAFA", stats))
    assert [str(k[1]).split()[0] for k in kept] == ["PAFA"]
    assert stats["rejected_stations"] == {"PANC": 1, "ANC": 2}


def test_iem_code_end_to_end(tmp_path):
    """Hour 01 has only a GHCNh record (from 180 deg): kept, the hour is
    observed at about 180 deg; rejected, it would be interpolated from its
    neighbours (270 deg)."""
    p = _iem_csv(
        tmp_path,
        [
            ("FAI", "2023-08-06 00:53", "PAFA 060053Z 27011KT 10SM 05/M05 A2980"),
            (
                "FAI",
                "2023-08-06 01:00",
                "METAR FAI 060100Z 18011KT 05/M05 A2980 RMK IEM_GHCNH",
            ),
            ("FAI", "2023-08-06 02:53", "PAFA 060253Z 27011KT 10SM 05/M05 A2980"),
        ],
    )
    out = tmp_path / "m.csv"
    rc = M.main(
        [
            "--station",
            "PAFA",
            "--input",
            str(p),
            "--output",
            str(out),
            "--start",
            "2023-08-06T00:00",
            "--end",
            "2023-08-06T02:00",
        ]
    )
    assert rc == 0
    rows = out.read_text().splitlines()[1:]
    dirs = [int(r.split(",")[7]) for r in rows]
    assert len(dirs) == 3 and abs(dirs[1] - 180) <= 5


@pytest.mark.parametrize(
    "line, fmt",
    [
        ("EHRD 010055Z 20019KT 9999 07/05 Q0995", "raw"),
        ("METAR EHRD 010025Z 20022G32KT 8000 08/05 Q0995", "raw"),
        ("COR METAR SEGU 061600Z 19005KT 9999 25/20 Q1010", "raw"),
        ("METAR CYS 061801Z AUTO 27011KT 05/M05 A2980 RMK IEM_GHCNH", "raw"),
        ("202501010025 METAR EHRD 010025Z 20022G32KT 08/05 Q0995=", "ogimet"),
        ("station,valid,metar", "iem-csv"),
        ("KALK 160756 NO CARRIER RING CONNECT", None),
    ],
)
def test_sniff_uses_the_report_header(line, fmt):
    assert M.sniff_format(line) == fmt


def test_wind_in_mps_and_kmh_is_read():
    o = M.parse_metar(
        "UUEE 061800Z 27005MPS 9999 BKN030 05/M02 Q1012", dt.date(2023, 8, 6)
    )
    assert (
        abs(M.wind_kt_to_ms(o.wind_speed_kt) - 5.0) < 1e-6 and o.wind_dir_deg == 270.0
    )
    assert abs(M.wind_kt_to_ms(o.wind_step_kt) - 1.0) < 1e-6
    g = M.parse_metar("ZBAA 061800Z 18003G08MPS CAVOK 25/18 Q1005", dt.date(2023, 8, 6))
    assert abs(M.wind_kt_to_ms(g.wind_speed_kt) - 3.0) < 1e-6
    k = M.parse_metar("XXXX 061800Z 09018KMH 9999 05/M02 Q1012", dt.date(2023, 8, 6))
    assert abs(M.wind_kt_to_ms(k.wind_speed_kt) - 5.0) < 1e-4
    c = M.parse_metar("UUEE 061800Z 00000MPS 9999 05/M02 Q1012", dt.date(2023, 8, 6))
    assert c.wind_speed_kt == 0.0 and c.wind_dir_deg is None
    v = M.parse_metar("UUEE 061800Z VRB01MPS 9999 05/M02 Q1012", dt.date(2023, 8, 6))
    assert v.wind_dir_deg is None and abs(M.wind_kt_to_ms(v.wind_speed_kt) - 1.0) < 1e-6
    o_kt = M.parse_metar("EHRD 061800Z 27010KT 9999 05/M02 Q1012", dt.date(2023, 8, 6))
    assert o_kt.wind_speed_kt == 10.0 and o_kt.wind_step_kt == 1.0


def test_mps_speed_is_spread_by_half_a_metre_per_second():
    rows = _rows([(5.0, 240.0)] * 400)
    for r in rows:
        r["_wind_step_kt"] = 1.0 / 0.514444
    spd = [w["ua"] for w in M.austal_wind_rows(rows)]
    assert max(spd) <= 5.5 + 0.05 and min(spd) >= 4.5 - 0.05
    assert max(spd) - min(spd) > 0.7  # wider than the half-knot spread


# --- gap hours whose direction is drawn (pre-push review of v13) ----------


def test_gap_between_calms_gets_the_class_values_of_a_gap_hour():
    # Night at Rotterdam: calm, no report, calm. The gap hour becomes a calm
    # with a drawn direction but keeps the L and MH of its interpolated class
    # (the restoration was skipped when its source became calm_drawn).
    spec = [(0.0, None), (None, None), (0.0, None)]
    out = M.austal_wind_rows(_rows(spec), lat=51.9, lon=4.4)
    assert out[1]["source"] == "gap_interpolated"
    pg = out[1]["pg"]
    assert pg == out[0]["pg"] and pg in "EF"  # stable night class
    assert out[1]["L"] == M.PG_TO_L[pg] and out[1]["MH"] == M.PG_TO_MH[pg]


def test_gap_hour_mixing_height_is_capped():
    spec = [(0.0, None), (None, None), (0.0, None)]
    out = M.austal_wind_rows(_rows(spec), lat=51.9, lon=4.4, mixing_height_cap_m=80.0)
    assert out[1]["MH"] == 80.0


def test_gap_hour_without_coordinates_is_neutral():
    spec = [(0.0, None), (None, None), (0.0, None)]
    out = M.austal_wind_rows(_rows(spec))
    assert out[1]["source"] == "gap_interpolated"
    assert out[1]["L"] == M._OBUKHOV_NEUTRAL_M
    assert out[1]["MH"] == M._DEFAULT_MIXING_HEIGHT_M


def test_gap_between_light_variable_hours():
    # VRB02KT is a light variable wind (no direction); a 1-hour gap between
    # two of them is a gap hour without a direction, drawn like a calm.
    u2 = M.wind_kt_to_ms(2.0)
    spec = [(u2, None), (None, None), (u2, None)]
    out = M.austal_wind_rows(_rows(spec), lat=51.9, lon=4.4)
    assert out[1]["source"] == "gap_interpolated"
    assert 1 <= out[1]["ra"] <= 360 and out[1]["L"] == M.PG_TO_L[out[1]["pg"]]


@pytest.mark.parametrize(
    "group",
    ["37005KT", "99905KT", "40010MPS", "36099KT", "180300KT", "VRB300KT"],
)
def test_wind_group_out_of_range_is_no_wind(group):
    """A direction above 360 or a speed above 250 kt makes the whole wind
    group unknown: no speed (not a variable wind) and no direction. 370 was
    read as 10 deg before. 36099KT is 99 kt, a valid speed: kept."""
    o = M.parse_metar(f"EHRD 061800Z {group} 9999 05/M02 Q1012", dt.date(2023, 8, 6))
    if group == "36099KT":
        assert o.wind_dir_deg == 0.0 and o.wind_speed_kt == 99.0
    else:
        assert o.wind_speed_kt is None and o.wind_dir_deg is None
    assert o.temp_c == 5.0  # the rest of the report is kept


def test_north_is_zero_and_360_is_a_direction():
    o = M.parse_metar("EHRD 061800Z 36010KT 9999 05/M02 Q1012", dt.date(2023, 8, 6))
    assert o.wind_dir_deg == 0.0 and o.wind_speed_kt == 10.0


def test_malformed_wind_group_is_not_read():
    """Groups that do not match DDDff(Gff)unit leave the report without wind."""
    for group in ("2701KT", "27005", "27005KTS", "27O05KT", "27005MS"):
        o = M.parse_metar(
            f"EHRD 061800Z {group} 9999 05/M02 Q1012", dt.date(2023, 8, 6)
        )
        assert o.wind_speed_kt is None and o.wind_dir_deg is None, group


def test_mixed_units_in_one_hour():
    """Reports of one hour in KT and MPS are converted before averaging; the
    spreading uses the coarser step (1 m/s)."""
    obs = [
        M.parse_metar_with_timestamp(
            dt.datetime(2023, 8, 6, 18, 0, tzinfo=dt.timezone.utc),
            "UUEE 061800Z 27010KT 9999 05/M02 Q1012",
        ),
        M.parse_metar_with_timestamp(
            dt.datetime(2023, 8, 6, 18, 30, tzinfo=dt.timezone.utc),
            "UUEE 061830Z 27005MPS 9999 05/M02 Q1012",
        ),
    ]
    (row,) = list(
        M.hourly_average(obs, dt.datetime(2023, 8, 6, 18), dt.datetime(2023, 8, 6, 18))
    )
    assert row["wind_speed_ms"] == pytest.approx((10 * 0.514444 + 5.0) / 2, abs=1e-3)
    assert row["_wind_step_kt"] == pytest.approx(1.0 / 0.514444)


def test_iem_code_with_a_misfiled_report_is_not_learned(tmp_path):
    """A multi-station download in which one row of ANC carries a PAFA
    report (misfiled): ANC also carries PANC reports, so it is not learned
    and ANC's GHCNh records stay rejected with --station PAFA."""
    p = _iem_csv(
        tmp_path,
        [
            ("FAI", "2023-08-06 17:53", "PAFA 061753Z 27011KT 10SM 05/M05 A2980"),
            ("ANC", "2023-08-06 17:54", "PAFA 061754Z 27011KT 10SM 05/M05 A2980"),
            ("ANC", "2023-08-06 17:53", "PANC 061753Z 18008KT 10SM 12/08 A2990"),
            (
                "ANC",
                "2023-08-06 18:00",
                "METAR ANC 061800Z 18008KT 12/08 A2990 RMK IEM_GHCNH",
            ),
        ],
    )
    stats = {}
    kept = list(M.filter_reports(M.iter_observations(str(p), "iem-csv"), "PAFA", stats))
    assert [str(k[1]).split()[0] for k in kept] == ["PAFA", "PAFA"]
    assert stats["iem_codes"] == ["FAI"]
    assert stats["rejected_stations"] == {"PANC": 1, "ANC": 1}


def test_iem_code_with_garbled_rows_is_still_learned(tmp_path):
    """Rows of the code that are not a single report (garbled, several
    reports) do not count against it."""
    p = _iem_csv(
        tmp_path,
        [
            ("FAI", "2023-08-06 17:53", "PAFA 061753Z 27011KT 10SM 05/M05 A2980"),
            (
                "FAI",
                "2023-08-06 17:55",
                "PAFA 061755Z 27011KT PHNG 061755Z 05008KT 22/18 A2990",
            ),
            (
                "FAI",
                "2023-08-06 18:00",
                "METAR FAI 061800Z 27012KT 05/M05 A2980 RMK IEM_GHCNH",
            ),
        ],
    )
    stats = {}
    kept = list(M.filter_reports(M.iter_observations(str(p), "iem-csv"), "PAFA", stats))
    assert len(kept) == 2
    assert stats["iem_codes"] == ["FAI"]
    assert stats["n_rejected_several_reports"] == 1
