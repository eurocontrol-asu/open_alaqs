"""GSE application: the gate profiles it writes give OpenALAQS its own grams.

The application computes the grams of GSE and GPU emissions per operation
and writes them to `default_gate_profiles`, where OpenALAQS reads a rate in
grams/hour and a time in minutes and computes rate x time / 60. Two faults
made OpenALAQS compute other values:

- arrival and departure of a category were summed in one row, written once
  with the arrival time and once with the departure time, so the arrival
  got the departure's grams with time 0 (no emissions at all);
- the grams per operation were written as grams/hour, so OpenALAQS
  multiplied them again by time / 60.

These tests export assignments to a copy of the training study and compute
the gate emissions with the plugin's own `GateEmissionCalculator`.
"""

import shutil
import sqlite3
import sys
from pathlib import Path

import pytest
from qgis.testing import start_app

start_app()

REPO = Path(__file__).resolve().parents[1]
GSE_APP = REPO / "gse_application"
sys.path.insert(0, str(GSE_APP))

import pandas as pd  # noqa: E402
from emissions_calculator import EmissionsCalculatorDialog  # noqa: E402
from model.database import GSEDatabase  # noqa: E402
from movement_editor import GSEAssignment  # noqa: E402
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
DEFAULT_GSE = GSE_APP / "model" / "database" / "default_gse.csv"
EXAMPLE_DB = GSE_APP / "tests" / "example_db.alaqs"


class _Aircraft:
    def getGroup(self):
        return "JET SMALL"


@pytest.fixture(autouse=True)
def _fresh_singletons():
    # GateStore is a singleton: each test reads its own study.
    Singleton.reset_all()
    yield
    Singleton.reset_all()


@pytest.fixture(autouse=True)
def _no_message_boxes(monkeypatch):
    ok = QtWidgets.QMessageBox.StandardButton.Ok
    for kind in ("warning", "critical", "information"):
        monkeypatch.setattr(
            QtWidgets.QMessageBox, kind, staticmethod(lambda *a, **k: ok)
        )
    # Confirm the export (it sets shipped GPU rows to zero).
    yes = QtWidgets.QMessageBox.StandardButton.Yes
    monkeypatch.setattr(
        QtWidgets.QMessageBox, "question", staticmethod(lambda *a, **k: yes)
    )


@pytest.fixture(scope="module")
def gse_db():
    db = GSEDatabase(str(DEFAULT_GSE))
    db.open()
    return db


@pytest.fixture
def study(tmp_path):
    path = tmp_path / "study.alaqs"
    shutil.copy(TRAINING_OUT, path)
    return path


def _item(db, description):
    return next(g for g in db.gse if g.description == description)


def _dialog(db, assignments, path):
    return EmissionsCalculatorDialog(
        db=db,
        assignments=assignments,
        movements_df=pd.DataFrame(),
        ef_list=db.emission_factors,
        backend="sqlite",
        path=str(path),
    )


def _grams_per_operation(dialog, gse_obj, minutes):
    """CO grams of one item in one operation: power x load x hours x
    factor x transient adjustment of the factor row."""
    from model import emissions

    power = float(gse_obj.power)
    ef = emissions.emission_factor_row(
        dialog.ef_list, gse_obj.Stage, power, gse_obj.fuel
    )
    taf = emissions.transient_factors(ef, float(gse_obj.load))["co"]
    return ef["CO_g_per_kWh"] * taf * power * float(gse_obj.load) * minutes / 60


def _plugin_co_grams(path, op_type, source_type):
    gates = GateStore(str(path)).getObjects().values()
    gate = next(g for g in gates if g.getType().upper() == "REMOTE")
    calc = GateEmissionCalculator(gate, _Aircraft(), op_type)
    out = calc._calculate_ground_equipment_emissions(source_type)
    if not out:
        return 0.0
    return out["emissions"][0].get_value(PollutantType.CO, PollutantUnit.GRAM)


def test_arrival_and_departure_keep_their_own_grams(gse_db, study):
    loader = _item(gse_db, "Baggage Belt loader")
    assignments = {
        "JET SMALL/REMOTE/A": [GSEAssignment(True, loader, 10.0)],
        "JET SMALL/REMOTE/D": [GSEAssignment(True, loader, 20.0)],
    }
    dialog = _dialog(gse_db, assignments, study)
    dialog.export_emissions_table_alaqs()

    expected_a = _grams_per_operation(dialog, loader, 10.0)
    expected_d = _grams_per_operation(dialog, loader, 20.0)
    assert _plugin_co_grams(study, "A", "gse") == pytest.approx(expected_a, rel=1e-4)
    assert _plugin_co_grams(study, "D", "gse") == pytest.approx(expected_d, rel=1e-4)


def test_several_items_and_a_gpu(gse_db, study):
    gpu = _item(gse_db, "400 Hz Ground Power Unit")
    loader = _item(gse_db, "Baggage Belt loader")
    truck = _item(gse_db, "Catering Truck")
    assignments = {
        "JET SMALL/REMOTE/D": [
            GSEAssignment(True, gpu, 15.0),
            GSEAssignment(True, loader, 10.0, count=2),
            GSEAssignment(True, truck, 30.0),
            GSEAssignment(False, truck, 99.0),
        ],
    }
    dialog = _dialog(gse_db, assignments, study)
    dialog.export_emissions_table_alaqs()

    expected_gse = 2 * _grams_per_operation(
        dialog, loader, 10.0
    ) + _grams_per_operation(dialog, truck, 30.0)
    expected_gpu = _grams_per_operation(dialog, gpu, 15.0)
    assert _plugin_co_grams(study, "D", "gse") == pytest.approx(expected_gse, rel=1e-4)
    assert _plugin_co_grams(study, "D", "gpu") == pytest.approx(expected_gpu, rel=1e-4)

    rows = (
        sqlite3.connect(study)
        .execute(
            "SELECT emis_type, time FROM default_gate_profiles "
            "WHERE source = 'GSE Application' AND op_type = 'D' ORDER BY emis_type"
        )
        .fetchall()
    )
    # One row per class; the time is the longest operating time.
    assert rows == [("GPU", 15.0), ("GSE", 30.0)]


def test_other_categories_keep_their_profiles(gse_db, study):
    con = sqlite3.connect(study)
    before = con.execute("SELECT COUNT(*) FROM default_gate_profiles").fetchone()[0]
    loader = _item(gse_db, "Baggage Belt loader")
    dialog = _dialog(
        gse_db, {"JET SMALL/REMOTE/D": [GSEAssignment(True, loader, 10.0)]}, study
    )
    dialog.export_emissions_table_alaqs()

    rows = con.execute(
        "SELECT gate_type, ac_group, emis_type, op_type, source "
        "FROM default_gate_profiles"
    ).fetchall()
    assert len(rows) == before
    replaced = sorted(r[:4] for r in rows if r[4] == "GSE Application")
    # Both classes of the exported category: the GPU row is a zero row.
    assert replaced == [
        ("REMOTE", "JET SMALL", "GPU", "D"),
        ("REMOTE", "JET SMALL", "GSE", "D"),
    ]
    # The arrival rows of the same category are the shipped ones.
    assert ("REMOTE", "JET SMALL", "GSE", "A") in [r[:4] for r in rows]


def test_example_db_has_the_movement_columns_the_application_needs():
    from gse import MOVEMENTS_HEADERS

    con = sqlite3.connect(EXAMPLE_DB)
    columns = {r[1] for r in con.execute("PRAGMA table_info(user_aircraft_movements)")}
    assert set(MOVEMENTS_HEADERS) <= columns
    gate_types = {r[0] for r in con.execute("SELECT gate_type FROM shapes_gates")}
    assert gate_types == {g.strip() for g in gate_types}
