"""GSE application: what an export replaces, and what it refuses.

- The export replaces the GSE and GPU profiles of every movement category
  the user edited or assigned equipment to. A category whose equipment
  emits nothing (electric, time 0, nothing left assigned) gets zero rows,
  so that its earlier profile does not survive.
- Categories the user did not touch keep their profiles.
- Assigned items that cannot be calculated (no emission factor, invalid
  input, hybrid) stop the export unless the user confirms; the rows of
  the affected categories are then marked as incomplete. Replacing a row
  of the user's own, or setting emissions to zero, also needs a
  confirmation (default No).
- Opening another study drops the assignments of the previous one; a
  failed or cancelled open, and a cancelled editor, change nothing.
- The stored rate is derived from the stored (rounded) time.
- Non-finite or out-of-range inputs and inconsistent factor tables are
  rejected; the deterioration factor does not apply to SOx.
"""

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

import pandas as pd  # noqa: E402
from emissions_calculator import EmissionsCalculatorDialog  # noqa: E402
from model import emissions  # noqa: E402
from model.database import GSEDatabase  # noqa: E402
from movement_editor import GSEAssignment, MovementEditor  # noqa: E402
from qgis.PyQt import QtWidgets  # noqa: E402

from open_alaqs.core.interfaces.Emissions import (  # noqa: E402
    PollutantType,
    PollutantUnit,
)
from open_alaqs.core.interfaces.Gate import GateStore  # noqa: E402
from open_alaqs.core.MovementEmissionCalculator import (  # noqa: E402
    GateEmissionCalculator,
)
from open_alaqs.core.tools.Singleton import Singleton  # noqa: E402

TRAINING_OUT = REPO / "example" / "training" / "training_out.alaqs"
CODE = "JET SMALL/REMOTE/D"
COLUMNS = (
    "gate_type, ac_group, emis_type, op_type, time, co, hc, nox, sox, pm10, source"
)
Yes = QtWidgets.QMessageBox.StandardButton.Yes
No = QtWidgets.QMessageBox.StandardButton.No


class _Aircraft:
    def getGroup(self):
        return "JET SMALL"


@pytest.fixture(autouse=True)
def _fresh_singletons():
    Singleton.reset_all()
    yield
    Singleton.reset_all()


@pytest.fixture(autouse=True)
def messages(monkeypatch):
    """Records the message boxes; `question` answers `messages.answer`
    (Yes unless a test sets No) and records its default button."""

    class Log(list):
        answer = Yes
        defaults = []
        texts = []

    log = Log()
    ok = QtWidgets.QMessageBox.StandardButton.Ok
    for kind in ("warning", "critical", "information"):
        monkeypatch.setattr(
            QtWidgets.QMessageBox,
            kind,
            staticmethod(lambda *a, _k=kind, **k: log.append(_k) or ok),
        )

    def question(parent, title, text, buttons=None, default=None):
        log.append("question")
        log.defaults.append(default)
        log.texts.append(text)
        return log.answer

    monkeypatch.setattr(QtWidgets.QMessageBox, "question", staticmethod(question))
    return log


@pytest.fixture(scope="module")
def gse_db():
    db = GSEDatabase(str(DATA / "default_gse.csv"))
    db.open()
    return db


@pytest.fixture
def study(tmp_path):
    path = tmp_path / "study.alaqs"
    shutil.copy(TRAINING_OUT, path)
    return path


def _item(db, description):
    return next(g for g in db.gse if g.description == description)


def _odd(**kw):
    item = {
        "type": "GSE",
        "description": "odd",
        "power": 50.0,
        "load": 0.25,
        "fuel": "Diesel",
        "Stage": "Stage I",
    }
    item.update(kw)
    return item


def _export(db, assignments, path, scope=(), ef_list=None):
    dialog = EmissionsCalculatorDialog(
        db=db,
        assignments=assignments,
        movements_df=pd.DataFrame(),
        ef_list=db.emission_factors if ef_list is None else ef_list,
        backend="sqlite",
        path=str(path),
        scope=set(scope),
    )
    dialog.export_emissions_table_alaqs()
    return dialog


def _profiles(path):
    con = sqlite3.connect(path)
    rows = con.execute(
        f"SELECT {COLUMNS} FROM default_gate_profiles "
        "ORDER BY gate_type, ac_group, emis_type, op_type"
    ).fetchall()
    con.close()
    return rows


def _outside(rows, categories):
    return [r for r in rows if (r[0], r[1], r[3]) not in categories]


def _plugin_co_grams(path, op_type, source_type):
    Singleton.reset_all()
    gates = GateStore(str(path)).getObjects().values()
    gate = next(g for g in gates if g.getType().upper() == "REMOTE")
    calc = GateEmissionCalculator(gate, _Aircraft(), op_type)
    out = calc._calculate_ground_equipment_emissions(source_type)
    if not out:
        return None
    return out["emissions"][0].get_value(PollutantType.CO, PollutantUnit.GRAM)


# --- scope: replaced, zeroed, kept -------------------------------------


def test_electrified_category_gets_zero_rows(gse_db, study):
    diesel = _item(gse_db, "Catering Truck")
    _export(gse_db, {CODE: [GSEAssignment(True, diesel, 30.0)]}, study)
    assert _plugin_co_grams(study, "D", "gse") > 0

    electric = _item(gse_db, "Baggage Cart Tractor")
    _export(gse_db, {CODE: [GSEAssignment(True, electric, 30.0)]}, study)
    assert _plugin_co_grams(study, "D", "gse") == 0
    assert _plugin_co_grams(study, "D", "gpu") == 0
    rows = [
        r
        for r in _profiles(study)
        if (r[0], r[1], r[3]) == ("REMOTE", "JET SMALL", "D")
    ]
    assert [(r[2], r[4], r[5], r[7]) for r in rows] == [
        ("GPU", 0.0, 0.0, 0.0),
        ("GSE", 0.0, 0.0, 0.0),
    ]


def test_removing_the_last_item_zeroes_an_edited_category(gse_db, study):
    truck = _item(gse_db, "Catering Truck")
    _export(gse_db, {CODE: [GSEAssignment(True, truck, 30.0)]}, study)
    _export(gse_db, {CODE: [GSEAssignment(False, truck, 30.0)]}, study, scope={CODE})
    assert _plugin_co_grams(study, "D", "gse") == 0


def test_time_zero_zeroes_the_category(gse_db, study):
    truck = _item(gse_db, "Catering Truck")
    _export(gse_db, {CODE: [GSEAssignment(True, truck, 0.0)]}, study)
    assert _plugin_co_grams(study, "D", "gse") == 0


def test_exporting_gse_only_replaces_the_shipped_gpu_row(gse_db, study, messages):
    assert _plugin_co_grams(study, "D", "gpu") > 0  # shipped profile
    truck = _item(gse_db, "Catering Truck")
    _export(gse_db, {CODE: [GSEAssignment(True, truck, 30.0)]}, study)
    assert _plugin_co_grams(study, "D", "gpu") == 0
    # Setting the shipped GPU row to zero was confirmed.
    assert messages == ["question", "information"]
    assert "JET SMALL/REMOTE/D GPU: emissions set to zero" in messages.texts[0]


def test_setting_emissions_to_zero_needs_a_confirmation(gse_db, study, messages):
    messages.answer = No
    before = _profiles(study)
    truck = _item(gse_db, "Catering Truck")
    dialog = _export(gse_db, {CODE: [GSEAssignment(True, truck, 30.0)]}, study)
    assert messages.defaults == [No]
    assert not dialog.export_completed
    assert _profiles(study) == before


def _set_row(
    path,
    values,
    where="gate_type = 'REMOTE' AND ac_group = 'JET SMALL' "
    "AND emis_type = 'GSE' AND op_type = 'D'",
):
    con = sqlite3.connect(path)
    sets = ", ".join(f"{k} = ?" for k in values)
    con.execute(
        f"UPDATE default_gate_profiles SET {sets} WHERE {where}", tuple(values.values())
    )
    con.commit()
    con.close()


def test_replacing_a_row_of_the_user_needs_a_confirmation(gse_db, study, messages):
    _set_row(study, {"source": "measured at our airport"})
    messages.answer = No
    before = _profiles(study)
    truck = _item(gse_db, "Catering Truck")
    gpu = _item(gse_db, "400 Hz Ground Power Unit")
    assignments = {
        CODE: [GSEAssignment(True, truck, 30.0), GSEAssignment(True, gpu, 20.0)]
    }
    _export(gse_db, assignments, study)
    assert _profiles(study) == before
    assert "your row (source 'measured at our airport') replaced" in messages.texts[0]
    # The shipped GPU row, replaced by a non-zero one, needs no confirmation.
    assert "D GPU:" not in messages.texts[0]


def test_edited_shipped_row_counts_as_the_users(gse_db, study, messages):
    _set_row(study, {"co": 123456})  # shipped source text kept
    truck = _item(gse_db, "Catering Truck")
    gpu = _item(gse_db, "400 Hz Ground Power Unit")
    assignments = {
        CODE: [GSEAssignment(True, truck, 30.0), GSEAssignment(True, gpu, 20.0)]
    }
    _export(gse_db, assignments, study)
    assert "JET SMALL/REMOTE/D GSE: your row" in messages.texts[0]


def test_replacing_shipped_and_application_rows_asks_nothing(gse_db, study, messages):
    truck = _item(gse_db, "Catering Truck")
    gpu = _item(gse_db, "400 Hz Ground Power Unit")
    assignments = {
        CODE: [GSEAssignment(True, truck, 30.0), GSEAssignment(True, gpu, 20.0)]
    }
    _export(gse_db, assignments, study)  # replaces shipped rows
    _export(gse_db, assignments, study)  # replaces its own rows
    assert "question" not in messages


def test_untouched_categories_keep_their_profiles(gse_db, study):
    before = _profiles(study)
    truck = _item(gse_db, "Catering Truck")
    assignments = {
        CODE: [GSEAssignment(True, truck, 30.0)],
        # Listed in the editor, nothing assigned, never edited: kept.
        "JET SMALL/PIER/D": [GSEAssignment(False, truck, 30.0)],
    }
    _export(gse_db, assignments, study)
    after = _profiles(study)
    replaced = {("REMOTE", "JET SMALL", "D")}
    assert _outside(after, replaced) == _outside(before, replaced)
    assert len(after) == len(before)


def test_repeated_export_gives_the_same_table(gse_db, study, messages):
    loader = _item(gse_db, "Baggage Belt loader")
    gpu = _item(gse_db, "400 Hz Ground Power Unit")
    assignments = {
        CODE: [GSEAssignment(True, loader, 12.3), GSEAssignment(True, gpu, 20.0)],
        "JET SMALL/REMOTE/A": [GSEAssignment(True, loader, 7.0, count=2)],
    }
    _export(gse_db, assignments, study)  # zeroes the shipped arrival GPU row
    first = _profiles(study)
    messages.clear()
    _export(gse_db, assignments, study)
    assert _profiles(study) == first
    assert "question" not in messages
    written = [r for r in first if r[10] == "GSE Application"]
    # GSE A and D, GPU D; the arrival has no GPU: zero row.
    assert sorted((r[3], r[2], r[7] > 0) for r in written) == [
        ("A", "GPU", False),
        ("A", "GSE", True),
        ("D", "GPU", True),
        ("D", "GSE", True),
    ]


# --- the export guard ----------------------------------------------------


def _mixed(gse_db):
    truck = _item(gse_db, "Catering Truck")
    no_factor = _odd(description="unknown stage", Stage="Stage VI")
    return {
        CODE: [GSEAssignment(True, truck, 30.0), GSEAssignment(True, no_factor, 10.0)],
        "JET SMALL/REMOTE/A": [GSEAssignment(True, truck, 20.0)],
    }


def test_items_left_out_stop_the_export_by_default(gse_db, study, messages):
    messages.answer = No
    before = _profiles(study)
    dialog = _export(gse_db, _mixed(gse_db), study)
    assert messages.defaults == [No]
    assert not dialog.export_completed
    assert _profiles(study) == before


def test_confirmed_incomplete_export_is_marked(gse_db, study, messages):
    messages.answer = Yes
    dialog = _export(gse_db, _mixed(gse_db), study)
    assert dialog.export_completed
    sources = {
        (r[3], r[2]): r[10]
        for r in _profiles(study)
        if (r[0], r[1]) == ("REMOTE", "JET SMALL")
    }
    assert sources[("D", "GSE")] == "GSE Application (incomplete: items left out)"
    assert sources[("D", "GPU")] == "GSE Application (incomplete: items left out)"
    assert sources[("A", "GSE")] == "GSE Application"


def test_missing_gpu_factor_stops_the_export(gse_db, study, messages):
    messages.answer = No
    before = _profiles(study)
    gpu = _odd(type="GPU", description="GPU", Stage="Stage VI")
    truck = _item(gse_db, "Catering Truck")
    dialog = _export(
        gse_db,
        {CODE: [GSEAssignment(True, truck, 30.0), GSEAssignment(True, gpu, 30.0)]},
        study,
    )
    assert dialog.missing_factors == [
        f"{CODE}: GPU: no emission factor for Diesel, Stage VI, 50 kW"
    ]
    assert _profiles(study) == before


def test_csv_export_has_the_same_guard(gse_db, study, messages, monkeypatch, tmp_path):
    out = tmp_path / "out.csv"
    monkeypatch.setattr(
        QtWidgets.QFileDialog,
        "getSaveFileName",
        staticmethod(lambda *a, **k: (str(out), "")),
    )
    dialog = EmissionsCalculatorDialog(
        db=gse_db,
        assignments=_mixed(gse_db),
        movements_df=pd.DataFrame(),
        ef_list=gse_db.emission_factors,
        backend="sqlite",
        path=str(study),
    )
    messages.answer = No
    dialog.fill_output_table()
    dialog.export_emissions_table_csv()
    assert not out.exists()
    messages.answer = Yes
    dialog.export_emissions_table_csv()
    assert "incomplete" in out.read_text()


def test_invalid_factor_table_stops_the_calculation(gse_db, study, messages):
    before = _profiles(study)
    broken = [dict(e.__dict__) for e in gse_db.emission_factors]
    broken[0]["NOx_g_per_kWh"] = float("nan")
    truck = _item(gse_db, "Catering Truck")
    _export(gse_db, {CODE: [GSEAssignment(True, truck, 30.0)]}, study, ef_list=broken)
    assert "critical" in messages
    assert _profiles(study) == before


# --- the rows written ----------------------------------------------------


@pytest.mark.parametrize("minutes", [1.234, 1.235, 0.014, 10.0, 59.996])
def test_rate_comes_from_the_stored_time(minutes):
    grams = {"co": 1.7, "hc": 0.3, "nox": 2.9, "sox": 0.01, "pm10": 0.11}
    row = dict(
        gate_type="REMOTE",
        ac_group="JET SMALL",
        op_type="D",
        emis_type="GSE",
        time=minutes,
        **grams,
    )
    (out,) = emissions.gate_profile_rows([row])
    assert out["time"] == round(minutes, 2)
    for name, value in grams.items():
        # OpenALAQS: grams = rate x stored time / 60
        assert out[name] * out["time"] / 60 == pytest.approx(value, rel=1e-12)


@pytest.mark.parametrize("minutes", [0.004, 0.006, 0.0099])
def test_time_below_the_stored_resolution_is_rejected(minutes):
    a = GSEAssignment(True, _odd(), minutes)
    rows, problems = emissions.calculate({CODE: [a]}, [_row()])
    assert rows == []
    assert problems == [f"{CODE}: odd: time below 0.01 min cannot be stored"]


def test_shortest_time_accepted():
    a = GSEAssignment(True, _odd(), 0.01)
    rows, problems = emissions.calculate({CODE: [a]}, [_row()])
    assert problems == [] and rows[0]["time"] == 0.01


def test_assigned_item_without_equipment_is_reported():
    a = GSEAssignment(True, None, 10.0)
    rows, problems = emissions.calculate({CODE: [a]}, [_row()])
    assert problems == [f"{CODE}: assigned item without equipment data"]


def test_results_that_overflow_are_reported():
    a = GSEAssignment(True, _odd(power=1e306, load=1.0), 999.0, count=99)
    rows, problems = emissions.calculate({CODE: [a]}, [_row(power_range="0 <= P")])
    assert rows == []
    assert problems == [f"{CODE}: odd: emissions too large to compute"]


def test_calculate_refuses_an_invalid_factor_table():
    with pytest.raises(ValueError, match="cannot be used"):
        emissions.calculate({CODE: [GSEAssignment(True, _odd(), 10.0)]}, [])
    with pytest.raises(ValueError, match="contains no power"):
        emissions.calculate({}, [_row(power_range="100 <= P < 10")])


@pytest.mark.parametrize(
    "text, fuel",
    [
        ("DIESEL", "Diesel"),
        ("petrol", "Gasoline"),
        (" Electric ", "Electric"),
        ("hybrid", "Hybrid"),
        ("cng", "CNG"),
        ("", ""),
    ],
)
def test_fuel_names(text, fuel):
    assert emissions.normalise_fuel(text) == fuel


def test_other_fuels_match_rows_of_the_same_name():
    table = [_row(fuel="Diesel"), _row(fuel="cng")]
    assert emissions.emission_factor_row(table, "Stage I", 33, "CNG")["fuel"] == "cng"


def test_items_given_diesel_factors_are_listed(gse_db, messages):
    loader = _item(gse_db, "Baggage Belt loader")  # petrol in the 5.4.4 list
    truck = _item(gse_db, "Catering Truck")
    assignments = {
        CODE: [GSEAssignment(True, loader, 10.0), GSEAssignment(True, truck, 10.0)]
    }
    assert emissions.fuel_blind_items(assignments, gse_db.emission_factors) == [
        f"{CODE}: Baggage Belt loader (Gasoline)"
    ]
    assert emissions.fuel_blind_items(assignments, [_row(fuel="Diesel")]) == []
    dialog = EmissionsCalculatorDialog(
        db=gse_db,
        assignments=assignments,
        movements_df=pd.DataFrame(),
        ef_list=gse_db.emission_factors,
        backend="sqlite",
        path="unused",
    )
    dialog.fill_output_table()
    assert "warning" in messages


def _row(**kw):
    row = {
        "stage": "Stage I",
        "power_range": "0 <= P < 75",
        "CO_g_per_kWh": 6.5,
        "HC_g_per_kWh": 1.3,
        "NOx_g_per_kWh": 9.2,
        "PM_g_per_kWh": 0.85,
        "SOx_g_per_kWh": 0.1,
    }
    row.update(kw)
    return row


@pytest.mark.parametrize(
    "change, reason",
    [
        ({"power": float("nan")}, "power must be a number of 0 kW or more"),
        ({"power": math.inf}, "power must be a number of 0 kW or more"),
        ({"power": -1.0}, "power must be a number of 0 kW or more"),
        ({"power": "x"}, "power must be a number of 0 kW or more"),
        ({"load": 1.5}, "load factor must be between 0 and 1"),
        ({"load": float("nan")}, "load factor must be between 0 and 1"),
    ],
)
def test_invalid_equipment_is_reported(change, reason):
    a = GSEAssignment(True, _odd(**change), 10.0)
    rows, problems = emissions.calculate({CODE: [a]}, [_row()])
    assert rows == []
    assert problems == [f"{CODE}: odd: {reason}"]


@pytest.mark.parametrize(
    "time, count, det, reason",
    [
        (float("nan"), 1, 1.0, "time must be a number of 0 minutes or more"),
        (-1.0, 1, 1.0, "time must be a number of 0 minutes or more"),
        (10.0, 0, 1.0, "count must be a whole number of 1 or more"),
        (10.0, 1.5, 1.0, "count must be a whole number of 1 or more"),
        (10.0, 1, 0.5, "deterioration factor must be 1 or more"),
        (10.0, 1, math.inf, "deterioration factor must be 1 or more"),
    ],
)
def test_invalid_assignment_is_reported(time, count, det, reason):
    a = GSEAssignment(True, _odd(), time, count=count, deterioration_factor=det)
    rows, problems = emissions.calculate({CODE: [a]}, [_row()])
    assert rows == []
    assert problems == [f"{CODE}: odd: {reason}"]


def test_nan_power_matches_no_band():
    assert not emissions.in_power_range(float("nan"), "75 <= P < 130")
    assert emissions.emission_factor_row([_row()], "Stage I", float("nan")) is None


def test_deterioration_does_not_multiply_sox():
    item = emissions.equipment_properties(_odd())
    new = emissions.grams_per_operation(item, _row(), 60.0, 1, 1.0)
    old = emissions.grams_per_operation(item, _row(), 60.0, 1, 1.5)
    for name in ("co", "hc", "nox", "pm10"):
        assert old[name] == pytest.approx(1.5 * new[name])
    assert old["sox"] == new["sox"] == pytest.approx(50 * 0.25 * 0.1)


def test_hybrid_is_reported_as_unsupported():
    a = GSEAssignment(True, _odd(fuel="Hybrid"), 10.0)
    rows, problems = emissions.calculate({CODE: [a]}, [_row()])
    assert rows == []
    assert problems[0].startswith(f"{CODE}: odd: hybrid equipment is not supported")


# --- emission factor tables ---------------------------------------------


def test_shipped_factor_table_is_valid(gse_db):
    assert emissions.validate_factor_table(gse_db.emission_factors) == []


@pytest.mark.parametrize(
    "rows, problem",
    [
        ([_row(), _row(power_range="70 <= P < 130")], "overlaps"),
        ([_row(), _row(power_range="75 <= P < 130")], None),
        ([_row(power_range="P < 75"), _row(power_range="75 <= P")], None),
        ([_row(power_range="P <= 75"), _row(power_range="75 <= P")], "overlaps"),
        ([_row(power_range="between 1 and 2")], "power range not readable"),
        ([_row(HC_g_per_kWh=None)], "HC_g_per_kWh missing or invalid"),
        ([_row(SOx_g_per_kWh=-0.1)], "SOx_g_per_kWh missing or invalid"),
        # Same range, different fuels: no overlap.
        ([_row(fuel="Diesel"), _row(fuel="Gasoline")], None),
        ([_row(fuel="Diesel"), _row(fuel="")], "overlaps"),
        ([_row(power_range="100 <= P < 10")], "contains no power"),
        ([_row(power_range="75 < P < 75")], "contains no power"),
        ([_row(power_range="75 <= P <= 75")], None),
        ([_row(stage="")], "no stage"),
        ([_row(fuel="Electric")], "cannot have a factor"),
        ([], "empty"),
    ],
)
def test_factor_table_validation(rows, problem):
    problems = emissions.validate_factor_table(rows)
    if problem is None:
        assert problems == []
    else:
        assert len(problems) == 1 and problem in problems[0]


def test_table_without_fuel_applies_to_every_combustion_fuel():
    # As shipped up to 5.4.4: the application ignored the fuel.
    assert emissions.emission_factor_row([_row()], "Stage I", 33, "Petrol")
    assert emissions.emission_factor_row([_row()], "Stage I", 33, "Diesel")


def test_table_with_fuel_matches_the_fuel():
    table = [_row(fuel="Diesel"), _row(fuel="", stage="Stage II")]
    assert emissions.emission_factor_row(table, "Stage I", 33, "Petrol") is None
    assert emissions.emission_factor_row(table, "Stage I", 33, "Diesel")
    # A row without a fuel is a diesel row.
    assert emissions.emission_factor_row(table, "Stage II", 33, "Diesel")
    assert emissions.emission_factor_row(table, "Stage II", 33, "Gasoline") is None


# --- the movement editor ------------------------------------------------


def test_editor_records_the_edited_categories(gse_db):
    movements = pd.DataFrame(
        {
            "aircraft": ["A320", "A320"],
            "ac_group": ["JET SMALL", "JET SMALL"],
            "gate_type": ["REMOTE", "REMOTE"],
            "departure_arrival": ["A", "D"],
        }
    )
    editor = MovementEditor(gse_db, movements, {}, gse_list=gse_db.gse)
    assert editor.touched_codes == set()
    editor.movement_combo.setCurrentIndex(editor.movement_codes.index(CODE))
    editor.toggle_assigned(0, True)
    editor.toggle_assigned(0, False)
    assert editor.touched_codes == {CODE}
    count_spin = editor.table.cellWidget(0, 2 + len(editor.gse_columns))
    assert count_spin.minimum() == 1
    editor.deleteLater()


def test_editor_cancel_and_reset_keep_the_assignments(gse_db, monkeypatch):
    import gse

    controller = gse.MainController(str(DATA / "default_gse.csv"), "csv")
    controller.movements_df = pd.DataFrame(
        {
            "aircraft": ["A320"],
            "ac_group": ["JET SMALL"],
            "gate_type": ["REMOTE"],
            "departure_arrival": ["D"],
        }
    )
    truck = _item(gse_db, "Catering Truck")
    controller.movement_assignments = {CODE: [GSEAssignment(True, truck, 30.0)]}
    controller.touched_codes = {CODE}
    keep = controller.movement_assignments[CODE][0]

    class Box:
        """QMessageBox stand-in that clicks the button named `choice`."""

        choice = "Modify"

        def __init__(self, *a):
            self.buttons = {}

        def setWindowTitle(self, *a):
            pass

        setText = setDefaultButton = setWindowTitle

        def addButton(self, label, role):
            self.buttons[label] = object()
            return self.buttons[label]

        def exec(self):
            pass

        def clickedButton(self):
            return self.buttons[Box.choice]

    Box.ButtonRole = QtWidgets.QMessageBox.ButtonRole
    monkeypatch.setattr(gse, "QMessageBox", Box)

    def cancel(editor):
        editor.toggle_assigned(0, False)  # an edit, then Cancel
        return 0

    monkeypatch.setattr(MovementEditor, "exec", cancel)
    for choice in ("Modify", "Reset"):
        Box.choice = choice
        controller.open_movement_editor()
        assert controller.movement_assignments[CODE][0] is keep
        assert keep.assigned is True
        assert controller.touched_codes == {CODE}
    controller.deleteLater()


def _study_with(tmp_path, name, icao, group):
    path = tmp_path / name
    shutil.copy(TRAINING_OUT, path)
    con = sqlite3.connect(path)
    con.execute(
        "INSERT INTO default_aircraft (oid, icao, ac_group) VALUES (99999, ?, ?)",
        (icao, group),
    )
    con.commit()
    con.close()
    return path


def test_opening_another_study_drops_the_previous_state(gse_db, tmp_path):
    import gse

    a = _study_with(tmp_path, "a.alaqs", "ZZZA", "JET SMALL")
    b = _study_with(tmp_path, "b.alaqs", "ZZZB", "JET LARGE")
    controller = gse.MainController(str(DATA / "default_gse.csv"), "csv")
    assert controller.open_study(str(a), "sqlite")
    assert controller.icao_to_group["ZZZA"] == "JET SMALL"
    truck = _item(gse_db, "Catering Truck")
    controller.movement_assignments = {CODE: [GSEAssignment(True, truck, 30.0)]}
    controller.touched_codes = {CODE}

    assert controller.open_study(str(b), "sqlite")
    assert controller.movement_assignments == [] and controller.touched_codes == set()
    assert "ZZZA" not in controller.icao_to_group  # A's own type is gone
    assert controller.icao_to_group["ZZZB"] == "JET LARGE"
    assert controller.db_source == str(b)
    controller.deleteLater()


def test_failed_or_cancelled_open_keeps_the_study(gse_db, tmp_path, monkeypatch):
    import gse

    a = _study_with(tmp_path, "a.alaqs", "ZZZA", "JET SMALL")
    empty = tmp_path / "empty.alaqs"
    sqlite3.connect(empty).close()
    controller = gse.MainController(str(DATA / "default_gse.csv"), "csv")
    controller.open_study(str(a), "sqlite")
    truck = _item(gse_db, "Catering Truck")
    controller.movement_assignments = {CODE: [GSEAssignment(True, truck, 30.0)]}
    controller.touched_codes = {CODE}
    movements = controller.movements_df

    assert not controller.open_study(str(empty), "sqlite")
    monkeypatch.setattr(
        QtWidgets.QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: ("", ""))
    )
    controller.open_database_dialog()  # cancelled
    assert controller.db_source == str(a) and controller.backend == "sqlite"
    assert controller.movements_df is movements
    assert controller.icao_to_group["ZZZA"] == "JET SMALL"
    assert list(controller.movement_assignments) == [CODE]
    assert controller.touched_codes == {CODE}
    controller.deleteLater()


# --- pre-push review ------------------------------------------------------


def test_zeroing_any_pollutant_needs_a_confirmation(gse_db, study, messages):
    # A shipped GPU row with CO only: it is set to zero by a GSE-only export.
    _set_row(
        study,
        {"nox": 0, "hc": 0, "sox": 0, "pm10": 0, "co": 50.0, "source": "co only"},
        where="gate_type = 'REMOTE' AND ac_group = 'JET SMALL' "
        "AND emis_type = 'GPU' AND op_type = 'D'",
    )
    truck = _item(gse_db, "Catering Truck")
    _export(gse_db, {CODE: [GSEAssignment(True, truck, 30.0)]}, study)
    assert "JET SMALL/REMOTE/D GPU: your row (source 'co only')" in messages.texts[0]


def test_application_row_with_co_only_set_to_zero_is_listed(gse_db, study, messages):
    _set_row(
        study,
        {
            "nox": 0,
            "hc": 0,
            "sox": 0,
            "pm10": 0,
            "co": 50.0,
            "source": "GSE Application",
        },
        where="gate_type = 'REMOTE' AND ac_group = 'JET SMALL' "
        "AND emis_type = 'GPU' AND op_type = 'D'",
    )
    truck = _item(gse_db, "Catering Truck")
    _export(gse_db, {CODE: [GSEAssignment(True, truck, 30.0)]}, study)
    assert "JET SMALL/REMOTE/D GPU: emissions set to zero, NOx 0 g" in messages.texts[0]


def test_padded_and_duplicate_keys_are_replaced(gse_db, study, messages):
    con = sqlite3.connect(study)
    con.execute(
        "UPDATE default_gate_profiles SET gate_type = ' REMOTE ', ac_group = 'jet small ' "
        "WHERE gate_type = 'REMOTE' AND ac_group = 'JET SMALL' AND emis_type = 'GSE' "
        "AND op_type = 'D'"
    )
    con.execute(
        "INSERT INTO default_gate_profiles (oid, gate_type, ac_group, emis_type, "
        "time_unit, op_type, time, emis_unit, co, hc, nox, sox, pm10, source) "
        "VALUES (9001, 'REMOTE', 'JET SMALL', 'GSE', 'minutes', 'D ', 5, "
        "'grams/hour', 1, 1, 1, 0, 1, 'duplicate')"
    )
    con.commit()
    con.close()
    truck = _item(gse_db, "Catering Truck")
    gpu = _item(gse_db, "400 Hz Ground Power Unit")
    dialog = _export(
        gse_db,
        {CODE: [GSEAssignment(True, truck, 30.0), GSEAssignment(True, gpu, 20.0)]},
        study,
    )
    assert dialog.export_completed
    rows = [
        r
        for r in _profiles(study)
        if r[0].strip().upper() == "REMOTE"
        and r[1].strip().upper() == "JET SMALL"
        and r[3].strip().upper() == "D"
    ]
    assert sorted((r[2], r[10]) for r in rows) == [
        ("GPU", "GSE Application"),
        ("GSE", "GSE Application"),
    ]
    # The duplicate is listed as a row of the user's; the padded row is a
    # shipped row (keys compared without spaces and case) and is not.
    assert messages.texts[0].count("JET SMALL/REMOTE/D GSE: your row") == 1
    assert "source 'duplicate'" in messages.texts[0]


def test_study_changed_during_confirmation_writes_nothing(
    gse_db, study, messages, monkeypatch
):
    def question(*a, **k):
        # Another program edits the study while the dialog is open.
        _set_row(study, {"co": 999.0})
        messages.append("question")
        return Yes

    monkeypatch.setattr(QtWidgets.QMessageBox, "question", staticmethod(question))
    truck = _item(gse_db, "Catering Truck")
    dialog = _export(gse_db, {CODE: [GSEAssignment(True, truck, 30.0)]}, study)
    assert not dialog.export_completed
    assert "warning" in messages
    con = sqlite3.connect(study)
    assert con.execute(
        # GLOB: case-sensitive, unlike LIKE.
        "SELECT count(*) FROM default_gate_profiles WHERE source GLOB 'GSE Application*'"
    ).fetchone() == (0,)
    assert con.execute(
        "SELECT count(*) FROM default_gate_profiles WHERE co = 999"
    ).fetchone() == (1,)
    con.close()


def test_failed_write_releases_the_study(gse_db, study, messages, monkeypatch):
    truck = _item(gse_db, "Catering Truck")
    gpu = _item(gse_db, "400 Hz Ground Power Unit")
    assignments = {
        CODE: [GSEAssignment(True, truck, 30.0), GSEAssignment(True, gpu, 20.0)]
    }
    dialog = EmissionsCalculatorDialog(
        db=gse_db,
        assignments=assignments,
        movements_df=pd.DataFrame(),
        ef_list=gse_db.emission_factors,
        backend="sqlite",
        path=str(study),
    )
    original = dialog.reconfigure_emissions_table

    def bad_rows():
        rows = original()
        rows[0]["time"] = object()  # cannot be stored: the INSERT fails
        return rows

    monkeypatch.setattr(dialog, "reconfigure_emissions_table", bad_rows)
    before = _profiles(study)
    dialog.export_emissions_table_alaqs()
    assert "critical" in messages and not dialog.export_completed
    assert _profiles(study) == before
    other = sqlite3.connect(study, timeout=0.1, isolation_level=None)
    other.execute("BEGIN IMMEDIATE")  # the write lock was released
    other.execute("ROLLBACK")
    other.close()
