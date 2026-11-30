"""GSE application: default emission factors, equipment and gate profiles.

The factors are the EMEP/EEA Guidebook 2023 (1.A.4) Tier 3 values per EU
stage and power band, with the Guidebook's transient adjustment for
diesel; every stage has a factor at every power; SOx follows from the
fuel sulphur. The default equipment carries the stage in force in 2016
for its power, and the shipped default_gate_profiles are computed from it
by `build_default_gate_profiles.py`.
"""

import csv
import importlib.util
import math
import shutil
import sqlite3
import sys
from pathlib import Path

import pytest
from qgis.testing import start_app

start_app()

REPO = Path(__file__).resolve().parents[1]
GSE_APP = REPO / "gse_application"
DATA = GSE_APP / "model" / "database"
sys.path.insert(0, str(GSE_APP))

from model import emissions  # noqa: E402
from model.database import GSEDatabase  # noqa: E402
from qgis.PyQt import QtWidgets  # noqa: E402

STAGES = (
    "Pre-Stage I",
    "Stage I",
    "Stage II",
    "Stage IIIA",
    "Stage IIIB",
    "Stage IV",
    "Stage V",
)


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _read(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


@pytest.fixture(autouse=True)
def _no_message_boxes(monkeypatch):
    ok = QtWidgets.QMessageBox.StandardButton.Ok
    for kind in ("warning", "critical", "information"):
        monkeypatch.setattr(
            QtWidgets.QMessageBox, kind, staticmethod(lambda *a, **k: ok)
        )


@pytest.fixture(scope="module")
def factors():
    return _read(DATA / "default_emission_factors.csv")


@pytest.mark.parametrize(
    "power, power_range, inside",
    [
        (75, "75 <= P < 130", True),
        (130, "75 <= P < 130", False),
        (560, "130 <= P <= 560", True),
        (560.5, "560 < P", True),
        (560, "560 < P", False),
        (7.9, "P < 8", True),
        (18.5, "18.5 <= P < 37", True),
        (19, "19 <= P", True),
        (10, "", False),
        (10, "P", False),
    ],
)
def test_power_ranges(power, power_range, inside):
    assert emissions.in_power_range(power, power_range) is inside


@pytest.mark.parametrize("fuel", ["Diesel", "Gasoline", "Petrol"])
@pytest.mark.parametrize("stage", STAGES)
def test_every_stage_has_a_factor_at_every_power(factors, stage, fuel):
    for power in (1, 10, 18.9, 19, 25, 37, 40, 56, 60, 75, 100, 130, 300, 560, 600):
        assert emissions.emission_factor_row(factors, stage, power, fuel), (
            stage,
            power,
            fuel,
        )


def test_factor_table_is_built_from_the_guidebook_tables(factors):
    builder = _load(DATA / "build_emission_factors.py", "build_emission_factors")
    built = builder.diesel_rows() + builder.gasoline_rows()
    assert [{k: str(v) for k, v in r.items()} for r in built] == factors


def test_guidebook_values_not_the_limits(factors):
    # EMEP/EEA Guidebook 2023, 1.A.4, Table 3-6, 130-560 kW Stage I.
    row = emissions.emission_factor_row(factors, "Stage I", 300, "Diesel")
    assert (row["CO_g_per_kWh"], row["HC_g_per_kWh"]) == ("1.50", "0.30")
    assert (row["NOx_g_per_kWh"], row["PM_g_per_kWh"]) == ("7.60", "0.200")
    # Stage IIIA 19-37 kW: no 50/50 split of a combined HC+NOx limit.
    row = emissions.emission_factor_row(factors, "Stage IIIA", 30, "Diesel")
    assert (row["HC_g_per_kWh"], row["NOx_g_per_kWh"]) == ("0.60", "6.08")
    # Stage IV did not apply below 56 kW: the Stage IIIB level.
    row = emissions.emission_factor_row(factors, "Stage IV", 40, "Diesel")
    assert row["technology"] == "Stage IIIB"


def test_sox_from_fuel_sulphur(factors):
    for row in factors:
        assert float(row["SOx_g_per_kWh"]) == pytest.approx(
            2 * 10e-6 * float(row["FC_g_per_kWh"]), abs=1e-5
        )


def test_transient_adjustment_by_stage_and_load(factors):
    loader = {
        "type": "GSE",
        "description": "belt loader",
        "power": 33.0,
        "load": 0.25,
        "fuel": "Diesel",
        "Stage": "Stage IIIA",
    }
    item = emissions.equipment_properties(loader)
    row = emissions.emission_factor_row(factors, "Stage IIIA", 33.0, "Diesel")
    grams = emissions.grams_per_operation(item, row, 30.0)
    # Table 3-6 (19-37 kW, Stage IIIA) x Table 3-14 (Stage IIIA, middle load).
    kwh = 33.0 * 0.25 * 0.5
    assert grams["co"] == pytest.approx(2.20 * 2.05 * kwh)
    assert grams["nox"] == pytest.approx(6.08 * 1.125 * kwh)
    assert grams["hc"] == pytest.approx(0.60 * 1.67 * kwh)
    assert grams["pm10"] == pytest.approx(0.400 * 1.92 * kwh)

    item["stage"] = "Stage V"
    row = emissions.emission_factor_row(factors, "Stage V", 33.0, "Diesel")
    assert emissions.grams_per_operation(item, row, 30.0)["co"] == pytest.approx(
        2.20 * kwh
    )
    # Gasoline: no transient adjustment.
    row = emissions.emission_factor_row(factors, "Stage II", 3.5, "Gasoline")
    assert emissions.transient_factors(row, 0.1) == {
        name: 1.0 for name, _ in emissions.POLLUTANT_FACTORS
    }
    # A table without the Guidebook columns (limits): no adjustment.
    assert emissions.transient_factors({"stage": "Stage I"}, 0.1)["co"] == 1.0


def test_missing_factor_is_reported_not_silent(factors):
    class A:
        assigned = True
        time = 10.0
        count = 1
        deterioration_factor = 1.0
        gse_obj = {
            "type": "GSE",
            "description": "odd",
            "power": 50.0,
            "load": 0.25,
            "fuel": "Diesel",
            "Stage": "Stage VI",
        }

    rows, missing = emissions.calculate({"JET SMALL/PIER/D": [A()]}, factors)
    assert rows == []
    assert missing == [
        "JET SMALL/PIER/D: odd: no emission factor for Diesel, Stage VI, 50 kW"
    ]


def test_shipped_factor_table_is_valid(factors):
    assert emissions.validate_factor_table(factors) == []


def _stage_in_force_2016(fuel, power):
    if fuel == "Gasoline":
        return "Stage II" if power < 19 else "Pre-Stage I"
    if power < 19:
        return "Pre-Stage I"
    if power < 37:
        return "Stage IIIA"
    if power < 56:
        return "Stage IIIB"
    return "Stage IV"


def test_default_equipment(factors):
    db = GSEDatabase(str(DATA / "default_gse.csv"))
    db.open()
    assert "Description" not in [g.description for g in db.gse]
    for g in db.gse:
        assert g.time > 0 and g.deterioration_factor >= 1.0
        if g.fuel == "Electric":
            continue
        assert g.Stage == _stage_in_force_2016(g.fuel, g.power), g.description
        assert emissions.emission_factor_row(
            db.emission_factors, g.Stage, g.power, g.fuel
        ), g.description


def test_shipped_gate_profiles_are_the_builder_output():
    builder = _load(DATA / "build_default_gate_profiles.py", "build_profiles")
    built = builder.build()
    shipped = _read(
        REPO / "open_alaqs" / "database" / "data" / "default_gate_profiles.csv"
    )
    assert len(built) == len(shipped)
    for b, s in zip(built, shipped):
        assert {k: str(v) for k, v in b.items()} == s
    assert (GSE_APP / "tests" / "default_gate_profiles.csv").read_text() == (
        REPO / "open_alaqs" / "database" / "data" / "default_gate_profiles.csv"
    ).read_text()
    keys = {(r["gate_type"], r["ac_group"], r["emis_type"]) for r in shipped}
    for gate in ("CARGO", "PIER", "REMOTE"):
        for group in (
            "JET REGIONAL",
            "JET SMALL",
            "JET MEDIUM",
            "JET LARGE",
            "TURBOPROP",
        ):
            assert (gate, group, "GSE") in keys
    for gate in ("CARGO", "REMOTE"):
        assert (gate, "JET LARGE", "GPU") in keys


def test_new_assignment_takes_the_item_time_and_deterioration():
    from movement_editor import _default_time_and_deterioration

    class Item:
        time = 25.0
        deterioration_factor = 1.03

    assert _default_time_and_deterioration(Item()) == (25.0, 1, 1.03)
    Item.time = 0.0
    Item.deterioration_factor = 0.0
    assert _default_time_and_deterioration(Item()) == (10.0, 1, 1.0)


def test_deterioration_factor_is_one_or_more():
    from views.gse_table_model import GSETableModel

    model = GSETableModel([])
    assert model._validate_input("deterioration_factor", "1.03")
    assert not model._validate_input("deterioration_factor", "0.9")
    assert model._validate_input("fuel", "Petrol")
    assert model._validate_input("Stage", "Pre-Stage I")


def test_aircraft_groups_come_from_the_study(tmp_path, monkeypatch):
    import gse

    study = tmp_path / "study.alaqs"
    shutil.copy(REPO / "example" / "training" / "training_out.alaqs", study)
    con = sqlite3.connect(study)
    con.execute(
        "INSERT INTO default_aircraft (oid, icao, ac_group) VALUES (99999, 'ZZZZ', 'JET SMALL')"
    )
    con.commit()
    con.close()
    monkeypatch.setattr(
        QtWidgets.QFileDialog,
        "getOpenFileName",
        staticmethod(lambda *a, **k: (str(study), "")),
    )
    mc = gse.MainController(str(DATA / "default_gse.csv"), "csv")
    mc.open_database_dialog()
    assert mc.icao_to_group["ZZZZ"] == "JET SMALL"
    aircraft = set(mc.movements_df["aircraft"])
    assert aircraft <= set(mc.icao_to_group)
    mc.deleteLater()


def test_turnaround_times_are_acrp_149_per_turnaround():
    """ACRP Report 149 Table 7 (narrow-body) and Table 8 (wide-body cargo)
    give minutes per turnaround; arrival and departure share them."""
    rows = _read(DATA / "default_turnarounds.csv")

    def per_turn(gate, group, item):
        return sum(
            float(r["time"]) * int(r["count"])
            for r in rows
            if (r["gate_type"], r["ac_group"], r["description"]) == (gate, group, item)
        )

    assert per_turn("REMOTE", "JET SMALL", "Baggage Belt loader") == 47
    assert per_turn("REMOTE", "JET SMALL", "Baggage Tractor (diesel)") == 28
    assert per_turn("REMOTE", "JET SMALL", "400 Hz Ground Power Unit") == 35
    assert per_turn("REMOTE", "JET SMALL", "Catering Truck") == 21
    assert per_turn("PIER", "JET SMALL", "Narrowbody Towbarless aircraft tug") == 7
    assert per_turn("CARGO", "JET LARGE", "Cargo Loader large (B747 Main Deck)") == 91
    assert per_turn("CARGO", "JET LARGE", "400 Hz Ground Power Unit (wide-body)") == 55


def test_one_item_by_hand_from_the_guidebook():
    """100 kW Stage IIIA diesel, load factor 0.3, two units for 30 min,
    deterioration factor 1.2. Guidebook 2023, 1.A.4: Table 3-6, row
    75<=P<130 Stage IIIA (NOx 3.24, VOC 0.30, CO 1.50, PM 0.200 g/kWh,
    FC 255 g/kWh); Table 3-14, Stage IIIA, load 0.25 to 0.45 (NOx 1.125,
    VOC 1.67, CO 2.05, TSP 1.92, FC 1.095). Energy 100 x 0.3 x 0.5 x 2 =
    30 kWh; SOx 2 x 10 mg/kg x 255 g/kWh, no deterioration."""
    factors = _read(DATA / "default_emission_factors.csv")
    item = emissions.equipment_properties(
        {
            "type": "GSE",
            "power": 100.0,
            "load": 0.3,
            "fuel": "Diesel",
            "Stage": "Stage IIIA",
        }
    )
    ef = emissions.emission_factor_row(factors, "Stage IIIA", 100.0, "Diesel")
    grams = emissions.grams_per_operation(item, ef, 30.0, 2, 1.2)
    assert grams["nox"] == pytest.approx(3.24 * 1.125 * 30 * 1.2)  # 131.22
    assert grams["hc"] == pytest.approx(0.30 * 1.67 * 30 * 1.2)  # 18.036
    assert grams["co"] == pytest.approx(1.50 * 2.05 * 30 * 1.2)  # 110.7
    assert grams["pm10"] == pytest.approx(0.200 * 1.92 * 30 * 1.2)  # 13.824
    assert grams["sox"] == pytest.approx(2 * 10e-6 * 255 * 1.095 * 30)  # 0.1675


def test_sulphur_content_is_a_parameter(tmp_path):
    builder = _load(DATA / "build_emission_factors.py", "build_emission_factors")
    out = tmp_path / "s50.csv"
    builder.main(["--sulphur", "50", "--output", str(out)])
    shipped = _read(DATA / "default_emission_factors.csv")
    rows = _read(out)
    assert len(rows) == len(shipped)
    for new, old in zip(rows, shipped):
        assert float(new["SOx_g_per_kWh"]) == pytest.approx(
            2 * 50e-6 * float(old["FC_g_per_kWh"]), abs=1e-5
        )
        assert new["NOx_g_per_kWh"] == old["NOx_g_per_kWh"]
    with pytest.raises(SystemExit):
        builder.main(["--sulphur", "-1", "--output", str(out)])
    with pytest.raises(SystemExit):
        builder.main(["--sulphur", "inf", "--output", str(out)])


def test_documented_sensitivity_table_is_the_builder_output():
    builder = _load(DATA / "build_default_gate_profiles.py", "build_profiles")
    doc = (REPO / "documents" / "methods" / "GROUND_SUPPORT_EQUIPMENT.md").read_text()
    assert builder.sensitivity() in doc


def _profiles(path):
    con = sqlite3.connect(path)
    rows = con.execute(
        "SELECT gate_type, ac_group, emis_type, op_type, time, co, nox, source "
        "FROM default_gate_profiles ORDER BY gate_type, ac_group, emis_type, op_type"
    ).fetchall()
    con.close()
    return rows


REMOTE_SMALL_GSE_D = (
    "gate_type = 'REMOTE' AND ac_group = 'JET SMALL' AND emis_type = 'GSE' "
    "AND op_type = 'D'"
)


def _apply_module():
    return _load(DATA / "apply_gate_profiles.py", "apply_gate_profiles")


def _study(tmp_path, *statements):
    study = tmp_path / "study.alaqs"
    shutil.copy(REPO / "example" / "training" / "training_out.alaqs", study)
    con = sqlite3.connect(study)
    for statement in statements:
        con.execute(statement)
    con.commit()
    con.close()
    return study


def _oids(path):
    con = sqlite3.connect(path)
    rows = dict(
        con.execute(
            "SELECT gate_type || '/' || ac_group || '/' || emis_type || '/' || op_type, "
            "oid FROM default_gate_profiles"
        ).fetchall()
    )
    con.close()
    return rows


def test_apply_shipped_profiles_keeps_own_rows(tmp_path):
    apply = _apply_module()
    study = _study(
        tmp_path,
        f"UPDATE default_gate_profiles SET co = 1, source = 'mine' WHERE {REMOTE_SMALL_GSE_D}",
    )
    current = _profiles(study)
    oids = _oids(study)

    changes, backup = apply.apply(study, apply.PROFILE_SETS["legacy"], dry_run=True)
    assert backup is None and _profiles(study) == current  # dry run writes nothing
    actions = {k: a for a, k, _, _ in changes}
    assert actions[("REMOTE", "JET SMALL", "GSE", "D")] == "kept"
    text = apply.report(changes)
    assert "REMOTE/JET SMALL/GSE/D: NOx" in text and "kept: source 'mine'" in text

    changes, backup = apply.apply(study, apply.PROFILE_SETS["legacy"])
    assert backup.is_file()
    legacy = _profiles(study)
    mine = [r for r in current if r[7] == "mine"]
    assert len(mine) == 1 and mine[0] in legacy
    legacy_csv = _read(apply.PROFILE_SETS["legacy"])
    assert {r[7] for r in legacy} == {"mine", legacy_csv[0]["source"]}
    # Replaced rows keep their oid.
    after = _oids(study)
    replaced = ["/".join(k) for a, k, _, _ in changes if a == "replaced"]
    assert replaced and all(after[k] == oids[k] for k in replaced)

    # Back to the current set: the same table as before, own row kept.
    apply.apply(study, apply.PROFILE_SETS["default"])
    assert _profiles(study) == current


def test_apply_keeps_an_edited_shipped_row(tmp_path):
    apply = _apply_module()
    # The reviewer's case: a shipped row edited by hand, source kept.
    study = _study(
        tmp_path,
        f"UPDATE default_gate_profiles SET co = 123456 WHERE {REMOTE_SMALL_GSE_D}",
    )
    apply.apply(study, apply.PROFILE_SETS["legacy"])
    con = sqlite3.connect(study)
    assert con.execute(
        "SELECT count(*) FROM default_gate_profiles WHERE co = 123456"
    ).fetchone() == (1,)
    con.close()
    apply.apply(study, apply.PROFILE_SETS["legacy"], replace_modified=True)
    con = sqlite3.connect(study)
    assert con.execute(
        "SELECT count(*) FROM default_gate_profiles WHERE co = 123456"
    ).fetchone() == (0,)
    con.close()


def test_apply_refuses_duplicate_study_rows(tmp_path):
    apply = _apply_module()
    study = _study(
        tmp_path,
        "INSERT INTO default_gate_profiles (oid, gate_type, ac_group, emis_type, "
        "time_unit, op_type, time, emis_unit, co, hc, nox, sox, pm10, source) "
        "VALUES (9001, 'REMOTE', 'JET SMALL', 'GSE', 'minutes', 'D', 5, 'grams/hour', "
        "1, 1, 1, 0, 1, 'other')",
    )
    before = _profiles(study)
    with pytest.raises(apply.ProfileError, match="two rows for one category"):
        apply.apply(study, apply.PROFILE_SETS["default"])
    assert _profiles(study) == before
    assert not list(tmp_path.glob("study.alaqs.bak-*"))


def _profiles_csv(tmp_path, change):
    rows = _read(
        DATA.parents[2]
        / "open_alaqs"
        / "database"
        / "data"
        / "default_gate_profiles.csv"
    )
    rows = change(rows)
    path = tmp_path / "profiles.csv"
    with open(path, "w", newline="") as f:
        fields = list(rows[0]) if rows else ["oid", "gate_type"]
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    return path


def _with(index, **values):
    def change(rows):
        rows[index].update(values)
        return rows

    return change


@pytest.mark.parametrize(
    "change, message",
    [
        (lambda rows: [], "no profiles"),
        (_with(0, co="nan"), "co must be a number of 0 or more"),
        (_with(0, nox="-1"), "nox must be a number of 0 or more"),
        (_with(0, time="inf"), "time must be a number of 0 or more"),
        (_with(0, op_type="X"), "op_type must be A or D"),
        (_with(0, emis_type="APU"), "emis_type must be GSE or GPU"),
        (_with(0, emis_unit="kg/hour"), "emis_unit must be grams/hour"),
        (_with(0, ac_group=""), "gate type or aircraft group missing"),
        (lambda rows: rows + [dict(rows[0])], "same category and class"),
        (
            lambda rows: [{k: v for k, v in r.items() if k != "pm10"} for r in rows],
            "missing columns pm10",
        ),
    ],
)
def test_apply_refuses_a_bad_profiles_file(tmp_path, change, message):
    apply = _apply_module()
    study = _study(tmp_path)
    before = _profiles(study)
    with pytest.raises(apply.ProfileError, match=message):
        apply.apply(study, _profiles_csv(tmp_path, change))
    assert _profiles(study) == before
    assert apply.main([str(study), "--profiles", str(tmp_path / "profiles.csv")]) == 1


def test_apply_backs_up_a_wal_study_with_its_last_changes(tmp_path):
    apply = _apply_module()
    study = _study(tmp_path)
    con = sqlite3.connect(study)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA wal_autocheckpoint=0")
    con.execute(f"UPDATE default_gate_profiles SET co = 777 WHERE {REMOTE_SMALL_GSE_D}")
    con.commit()  # committed to the -wal file, not to the main file
    _, backup = apply.apply(study, apply.PROFILE_SETS["legacy"])
    con.close()
    copy = sqlite3.connect(backup)
    assert copy.execute(
        f"SELECT co FROM default_gate_profiles WHERE {REMOTE_SMALL_GSE_D}"
    ).fetchone() == (777,)
    copy.close()


def test_apply_waits_for_no_other_writer(tmp_path):
    apply = _apply_module()
    study = _study(tmp_path)
    before = _profiles(study)
    other = sqlite3.connect(study, isolation_level=None)
    other.execute("BEGIN IMMEDIATE")  # another program is writing
    with pytest.raises(sqlite3.OperationalError, match="locked"):
        apply.apply(study, apply.PROFILE_SETS["legacy"], timeout=0.1)
    other.execute("ROLLBACK")
    other.close()
    assert _profiles(study) == before


def test_backup_names_do_not_collide(tmp_path):
    apply = _apply_module()
    study = _study(tmp_path)
    _, first = apply.apply(study, apply.PROFILE_SETS["legacy"])
    _, second = apply.apply(study, apply.PROFILE_SETS["default"])
    assert first != second and first.is_file() and second.is_file()


def _icao_row():
    """A factor row with the ICAO examples' 6.0 g NOx/kWh and no
    transient adjustment (no technology), so Eq. 3-A2-5 applies as printed."""
    return {
        "stage": "Stage I",
        "power_range": "0 <= P",
        "fuel": "Diesel",
        "CO_g_per_kWh": 0.0,
        "HC_g_per_kWh": 0.0,
        "NOx_g_per_kWh": 6.0,
        "PM_g_per_kWh": 0.0,
        "SOx_g_per_kWh": 0.0,
    }


def test_icao_9889_example_2_17_advanced_approach():
    """Doc 9889 (3rd ed.), Appendix 2 to Chapter 3, 2.17: passenger stairs,
    95 kW, load 0.25, 6.0 g NOx/kWh, 3 500 h, deterioration 3 %:
    513 712.5 g NOx as printed."""
    item = emissions.equipment_properties(
        {
            "type": "GSE",
            "power": 95.0,
            "load": 0.25,
            "fuel": "Diesel",
            "Stage": "Stage I",
        }
    )
    grams = emissions.grams_per_operation(item, _icao_row(), 3500 * 60, 1, 1.03)
    assert grams["nox"] == pytest.approx(513712.5)


def test_icao_9889_example_2_20_sophisticated_approach():
    """2.20: stairs, 45 kW, load 0.25, 6.0 g/kWh, deterioration 3 %, 10 min
    at arrival. The formula gives 11.5875 g; ICAO prints 11.61 g."""
    item = emissions.equipment_properties(
        {
            "type": "GSE",
            "power": 45.0,
            "load": 0.25,
            "fuel": "Diesel",
            "Stage": "Stage I",
        }
    )
    grams = emissions.grams_per_operation(item, _icao_row(), 10.0, 1, 1.03)
    assert grams["nox"] == pytest.approx(11.5875)
    assert round(grams["nox"], 1) == round(11.61, 1)


def test_fuel_and_co2_of_one_item_by_hand():
    """100 kW Stage IIIA diesel, load 0.3, two units for 30 min: 30 kWh x
    FC 255 g/kWh x Table 3-14 FC factor 1.095 (load 0.25 to 0.45) =
    8.37675 kg fuel; CO2 3.16 kg/kg (ICAO Table 3-A2-5)."""
    factors = _read(DATA / "default_emission_factors.csv")

    class A:
        assigned = True
        time = 30.0
        count = 2
        deterioration_factor = 1.0
        gse_obj = {
            "type": "GSE",
            "description": "x",
            "power": 100.0,
            "load": 0.3,
            "fuel": "Diesel",
            "Stage": "Stage IIIA",
        }

    rows, problems = emissions.calculate({"JET SMALL/REMOTE/D": [A()]}, factors)
    assert problems == []
    assert rows[0]["fuel_kg"] == pytest.approx(30 * 255 * 1.095 / 1000)
    assert rows[0]["co2_kg"] == pytest.approx(30 * 255 * 1.095 / 1000 * 3.16)


def test_no_fuel_without_fuel_consumption():
    class A:
        assigned = True
        time = 30.0
        count = 1
        deterioration_factor = 1.0
        gse_obj = {
            "type": "GSE",
            "description": "x",
            "power": 50.0,
            "load": 0.25,
            "fuel": "Diesel",
            "Stage": "Stage I",
        }

    rows, _ = emissions.calculate({"JET SMALL/REMOTE/D": [A()]}, [_icao_row()])
    assert rows[0]["fuel_kg"] is None and rows[0]["co2_kg"] is None


def test_documented_fuel_check_is_the_builder_output():
    builder = _load(DATA / "build_default_gate_profiles.py", "build_profiles_fuel")
    doc = (REPO / "documents" / "methods" / "GROUND_SUPPORT_EQUIPMENT.md").read_text()
    table = builder.fuel_check()
    assert table in doc
    # The reviewer's independent recomputation (2026-11-30): fuel per
    # turnaround 10.523, 13.400, 22.010 and 27.259 kg.
    assert [line.split("|")[2].strip() for line in table.splitlines()[2:]] == [
        "10.5",
        "13.4",
        "22.0",
        "27.3",
    ]


# --- pre-push review -----------------------------------------------------


def _fc_row(fc):
    row = dict(_icao_row(), stage="Stage IIIA", technology="Stage IIIA")
    row["FC_g_per_kWh"] = fc
    return row


class _Assign:
    assigned = True
    time = 60.0
    count = 1
    deterioration_factor = 1.0

    def __init__(self, fuel="Diesel", power=100.0):
        self.gse_obj = {
            "type": "GSE",
            "description": "x",
            "power": power,
            "load": 0.25,
            "fuel": fuel,
            "Stage": "Stage IIIA",
        }


@pytest.mark.parametrize("fc", [-250.0, float("nan"), float("inf"), "abc"])
def test_invalid_fuel_consumption_is_refused(fc):
    # The reviewer's case: FC -250 gave fuel -6.25 kg and CO2 -19.75 kg.
    assert emissions.validate_factor_table([_fc_row(fc)]) == [
        "row 1 (Stage IIIA, Diesel, 0 <= P): FC_g_per_kWh invalid"
    ]
    with pytest.raises(ValueError, match="FC_g_per_kWh invalid"):
        emissions.calculate({"JET SMALL/REMOTE/D": [_Assign()]}, [_fc_row(fc)])


@pytest.mark.parametrize("fc", [None, ""])
def test_missing_fuel_consumption_gives_no_fuel(fc):
    rows, problems = emissions.calculate(
        {"JET SMALL/REMOTE/D": [_Assign()]}, [_fc_row(fc)]
    )
    assert problems == [] and rows[0]["nox"] > 0
    assert rows[0]["fuel_kg"] is None and rows[0]["co2_kg"] is None


def test_loader_keeps_a_missing_fuel_consumption_unknown():
    from model.database import EmissionFactor

    row = {k: v for k, v in _icao_row().items() if k != "fuel"}
    assert EmissionFactor.from_dict(row).FC_g_per_kWh is None
    assert EmissionFactor.from_dict(dict(row, FC_g_per_kWh="")).FC_g_per_kWh is None
    assert EmissionFactor.from_dict(dict(row, FC_g_per_kWh="255")).FC_g_per_kWh == 255
    bad = EmissionFactor.from_dict(dict(row, FC_g_per_kWh="abc"))
    assert emissions.validate_factor_table([bad])[0].endswith("FC_g_per_kWh invalid")


def test_fuel_of_a_category_with_and_without_fuel_consumption_is_unknown():
    table = [_fc_row(255.0), dict(_fc_row(None), stage="Stage IV", technology="")]
    a, b = _Assign(), _Assign()
    b.gse_obj = dict(b.gse_obj, Stage="Stage IV")
    rows, _ = emissions.calculate({"JET SMALL/REMOTE/D": [a, b]}, table)
    assert rows[0]["fuel_kg"] is None and rows[0]["co2_kg"] is None


def test_all_electric_category_has_no_diagnostic_row():
    rows, problems = emissions.calculate(
        {"JET SMALL/REMOTE/D": [_Assign(fuel="Electric")]}, [_fc_row(255.0)]
    )
    assert rows == [] and problems == []
    # The export writes zero rows for it, without fuel or CO2 columns.
    out = emissions.gate_profile_rows(rows, scope={("REMOTE", "JET SMALL", "D")})
    assert {r["emis_type"] for r in out} == {"GSE", "GPU"}
    assert all("fuel_kg" not in r and r["nox"] == 0 for r in out)


def test_fuel_totals_that_overflow_are_unknown():
    a = _Assign(power=1e306)
    a.count = 10
    rows, problems = emissions.calculate({"JET SMALL/REMOTE/D": [a]}, [_fc_row(1e10)])
    # NOx stays finite (about 1.5e307 g); the fuel overflows to infinity.
    assert problems == [] and math.isfinite(rows[0]["nox"])
    assert rows[0]["fuel_kg"] is None and rows[0]["co2_kg"] is None


def test_training_study_has_no_gate_emissions():
    """The validation workbook example/training/training_validation_reference.xlsx
    and the pinned plugin outputs do not depend on default_gate_profiles: the
    training movements have gate_emissions_code 0 (no GSE, GPU or engine
    start). A plugin run of the training study gives the same per-movement
    and per-source results with the 5.4.4 profiles and with these (checked
    with regenerate_plugin_csvs.py, 2026-11-30)."""
    for name in ("training.alaqs", "training_out.alaqs"):
        con = sqlite3.connect(REPO / "example" / "training" / name)
        codes = {
            r[0]
            for r in con.execute(
                "SELECT DISTINCT gate_emissions_code FROM user_aircraft_movements"
            )
        }
        con.close()
        assert codes <= {0}, name  # training.alaqs has no movements yet
    with open(REPO / "example" / "training" / "training_movements.csv") as f:
        rows = list(csv.DictReader(f, delimiter=";"))
    assert rows and {r["gate_emissions_code"] for r in rows} == {"0"}
