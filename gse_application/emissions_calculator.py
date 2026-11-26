import csv
import re
import sqlite3

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

# Output column and emission factor field of each pollutant.
POLLUTANT_FACTORS = (
    ("co", "CO_g_per_kWh"),
    ("hc", "HC_g_per_kWh"),
    ("nox", "NOx_g_per_kWh"),
    ("sox", "SOx_g_per_kWh"),
    ("pm10", "PM_g_per_kWh"),
)
# Decimals of the rates written to default_gate_profiles.
RATE_DECIMALS = 4


class EmissionsCalculatorDialog(QDialog):
    def __init__(
        self,
        db,
        assignments,
        movements_df,
        ef_list,
        backend,
        path,
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Emissions Calculator")
        self.resize(1100, 650)
        self.db = db
        self.assignments = assignments
        self.movements_df = movements_df
        self.ef_list = ef_list
        self.emissions_output = []

        # Get the type of backend to know how to solve the db
        self.backend = backend

        # Get the path to the imported database to update it directly when saving the emissions
        self.path = path

        # Handler to catch the export status(T/F)
        self.export_completed = False

        layout = QVBoxLayout(self)

        # Top: GSE List by Movement
        lbl_gse = QLabel("GSE List by Movement")
        layout.addWidget(lbl_gse)
        self.table_gse = QTableWidget()
        layout.addWidget(self.table_gse)
        self.fill_gse_table()

        # Center: Calculate button
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        self.btn_calculate = QPushButton("Calculate Emissions")
        btn_row.addWidget(self.btn_calculate)
        btn_row.addStretch()
        layout.addLayout(btn_row)

        # Bottom: Output Emissions table
        lbl_emis = QLabel("Output Emissions")
        layout.addWidget(lbl_emis)
        self.table_output = QTableWidget()
        self.table_output.setMaximumHeight(200)  # Make it shorter
        layout.addWidget(self.table_output)
        lbl_units = QLabel(
            "time: longest operating time of the assigned equipment (minutes). "
            "co, hc, nox, sox, pm10: average emission rate over that time "
            "(grams/hour), as stored in default_gate_profiles. "
            "Grams per operation = rate x time / 60."
        )
        lbl_units.setWordWrap(True)
        layout.addWidget(lbl_units)

        # Export button csv, bottom right
        export_row_csv = QHBoxLayout()
        export_row_csv.addStretch()
        self.btn_export_csv = QPushButton("Export table to CSV")
        self.btn_export_csv.setEnabled(False)
        export_row_csv.addWidget(self.btn_export_csv)
        layout.addLayout(export_row_csv)

        # Export button OpenALAQS, bottom right
        export_row_alaqs = QHBoxLayout()
        export_row_alaqs.addStretch()
        self.btn_export_alaqs = QPushButton("Update the OpenALAQS database")
        self.btn_export_alaqs.setEnabled(False)
        export_row_alaqs.addWidget(self.btn_export_alaqs)
        layout.addLayout(export_row_alaqs)

        # Connections
        self.btn_calculate.clicked.connect(self.fill_output_table)
        self.btn_export_csv.clicked.connect(self.export_emissions_table_csv)
        self.btn_export_alaqs.clicked.connect(self.export_emissions_table_alaqs)

    def closeEvent(self, event):

        # Only show prompt if there are calculated emissions to save and they were not saved before
        if self.emissions_output and not self.export_completed:
            reply = QMessageBox.question(
                self,
                "Warning",
                "You have calculated emission results. Would you like to export them before closing?",
                QMessageBox.StandardButton.Yes
                | QMessageBox.StandardButton.No
                | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Yes,
            )

            if reply == QMessageBox.StandardButton.Yes:
                # Show export format choice dialog
                format_choice = QMessageBox()
                format_choice.setWindowTitle("Choose Export Format")
                format_choice.setText("Which export format would you like to use?")

                csv_button = format_choice.addButton(
                    "CSV Format", QMessageBox.ButtonRole.ActionRole
                )
                alaqs_button = format_choice.addButton(
                    "Update OpenALAQS database", QMessageBox.ButtonRole.ActionRole
                )
                _ = format_choice.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)

                format_choice.setDefaultButton(csv_button)
                format_choice.exec()

                if format_choice.clickedButton() == csv_button:
                    self.export_emissions_table_csv()
                    # Only close if export was successful (user didn't cancel file dialog)
                    if hasattr(self, "_export_completed") and self.export_completed:
                        event.accept()  # Close dialog
                    else:
                        event.ignore()  # Keep dialog open if export was cancelled
                elif format_choice.clickedButton() == alaqs_button:
                    self.export_emissions_table_alaqs()
                    # Only close if export was successful (user didn't cancel file dialog)
                    if hasattr(self, "_export_completed") and self.export_completed:
                        event.accept()  # Close dialog
                    else:
                        event.ignore()  # Keep dialog open if export was cancelled
                else:  # Cancel
                    event.ignore()  # Keep dialog open
            elif reply == QMessageBox.StandardButton.No:
                event.accept()  # Close without saving
            else:  # Cancel
                event.ignore()  # Keep dialog open
        else:
            # No emissions calculated, just close
            event.accept()

    def fill_gse_table(self):
        rows = []
        for movement_code, gse_list in self.assignments.items():
            for assign in gse_list:
                if not getattr(assign, "assigned", False):
                    continue  # Only show assigned
                row = {"movement_code": movement_code}

                gse_obj = getattr(assign, "gse_obj", None)
                if gse_obj is not None:
                    if isinstance(gse_obj, dict):
                        row.update(gse_obj)
                    else:
                        for attr in ["type", "description", "power", "load", "fuel"]:
                            row[attr] = getattr(gse_obj, attr, "")
                row["time"] = getattr(assign, "time", "")
                row["count"] = getattr(assign, "count", "")
                row["deterioration_factor"] = getattr(
                    assign, "deterioration_factor", 1.0
                )
                rows.append(row)
        if not rows:
            self.table_gse.setRowCount(0)
            self.table_gse.setColumnCount(0)
            return
        # --- Remove unwanted columns ---
        unwanted = {"stage", "oid"}
        headers = [k for k in rows[0].keys() if k not in unwanted]
        self.table_gse.setColumnCount(len(headers))
        self.table_gse.setHorizontalHeaderLabels(headers)
        self.table_gse.setRowCount(len(rows))
        for i, row in enumerate(rows):
            for j, col in enumerate(headers):
                self.table_gse.setItem(i, j, QTableWidgetItem(str(row.get(col, ""))))
        self.table_gse.resizeColumnsToContents()

    def fill_output_table(self):
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            emissions = self.reconfigure_emissions_table()
            if not emissions:
                self.table_output.setRowCount(0)
                self.table_output.setColumnCount(0)

                # Change events for the exoport buttons to not be pressable
                self.btn_export_csv.setEnabled(False)
                self.btn_export_alaqs.setEnabled(False)
                return
            headers = list(emissions[0].keys())
            self.table_output.setColumnCount(len(headers))
            self.table_output.setHorizontalHeaderLabels(headers)
            self.table_output.setRowCount(len(emissions))
            for i, row in enumerate(emissions):
                for j, col in enumerate(headers):
                    self.table_output.setItem(
                        i, j, QTableWidgetItem(str(row.get(col, "")))
                    )
            self.table_output.resizeColumnsToContents()
            self.emissions_output = emissions

            # Change events for the export buttons to be pressable
            self.btn_export_csv.setEnabled(True)
            self.btn_export_alaqs.setEnabled(True)

        except Exception as err:
            QMessageBox.critical(self, "Calculation Error", str(err))
        finally:
            QApplication.restoreOverrideCursor()

    def _equipment_properties(self, gse_obj):
        """Type, stage, power and load factor of one item of equipment."""
        if isinstance(gse_obj, dict):
            get = gse_obj.get
        else:

            def get(name, default=None):
                return getattr(gse_obj, name, default)

        return {
            "type": get("type", "") or "",
            "stage": get("Stage", "") or "Stage IIIA",
            "power": float(get("power", 0) or 0),
            "load": float(get("load", 1.0) or 1.0),
        }

    def _emission_factor_row(self, stage, power):
        for ef in self.ef_list:
            ef = ef.__dict__ if hasattr(ef, "__dict__") else dict(ef)
            if ef.get("stage") == stage and self.in_power_range(
                power, ef.get("power_range", "")
            ):
                return ef
        return None

    def calculate_emissions_from_assignments(self):
        """Grams per operation for each movement category and equipment class.

        Returns one dict per (gate type, aircraft group, arrival or
        departure, GSE or GPU), the key of a row of
        `default_gate_profiles`. `time` is the longest operating time of
        the items in minutes; the pollutants are the grams emitted by all
        the items in one operation:

            grams = g/kWh x power x load factor x hours x count x deterioration
        """
        rows = {}
        for movement_code, gse_list in self.assignments.items():
            if not gse_list:
                continue
            ac_group, gate_type, op_type = movement_code.split("/")
            for assign in gse_list:
                if not getattr(assign, "assigned", False):
                    continue
                gse_obj = getattr(assign, "gse_obj", None)
                if gse_obj is None:
                    continue
                item = self._equipment_properties(gse_obj)
                minutes = float(getattr(assign, "time", 0) or 0)
                if minutes <= 0:
                    continue
                ef_row = self._emission_factor_row(item["stage"], item["power"])
                if ef_row is None:
                    continue  # no emission factor for this stage and power
                energy_kwh = (
                    item["power"]
                    * item["load"]
                    * minutes
                    / 60.0
                    * int(getattr(assign, "count", 1))
                    * float(getattr(assign, "deterioration_factor", 1.0))
                )
                emis_type = "GPU" if item["type"] == "GPU" else "GSE"
                key = (gate_type, ac_group, op_type, emis_type)
                row = rows.setdefault(
                    key,
                    {
                        "gate_type": gate_type,
                        "ac_group": ac_group,
                        "op_type": op_type,
                        "emis_type": emis_type,
                        "time": 0.0,
                        **{name: 0.0 for name, _ in POLLUTANT_FACTORS},
                    },
                )
                row["time"] = max(row["time"], minutes)
                for name, factor in POLLUTANT_FACTORS:
                    row[name] += float(ef_row.get(factor, 0) or 0) * energy_kwh
        return [rows[key] for key in sorted(rows)]

    def in_power_range(self, power, power_range_str):
        # Example: '75 <= P < 130'
        match = re.match(r"(\d+)\s*<=\s*P\s*<\s*(\d+)", power_range_str)
        if match:
            low, high = float(match.group(1)), float(match.group(2))
            return low <= power < high
        match = re.match(r"(\d+)\s*<=\s*P\s*<=\s*(\d+)", power_range_str)
        if match:
            low, high = float(match.group(1)), float(match.group(2))
            return low <= power <= high
        return False

    def reconfigure_emissions_table(self):
        """The rows of `default_gate_profiles`, one per category and class.

        OpenALAQS stores a rate and a time and computes the grams of an
        operation as rate x time / 60. The rate written is therefore the
        grams per operation divided by the operating time, so that
        OpenALAQS gets back the grams per operation computed here.
        """
        try:
            reconfigured_emissions = []
            for idx, entry in enumerate(self.calculate_emissions_from_assignments()):
                hours = entry["time"] / 60.0
                row = {
                    "oid": idx + 1,
                    "gate_type": entry["gate_type"],
                    "ac_group": entry["ac_group"],
                    "emis_type": entry["emis_type"],
                    "time_unit": "minutes",
                    "op_type": entry["op_type"],
                    "time": round(entry["time"], 2),
                    "emis_unit": "grams/hour",
                }
                for name, _ in POLLUTANT_FACTORS:
                    row[name] = round(entry[name] / hours, RATE_DECIMALS)
                row["source"] = "GSE Application"
                reconfigured_emissions.append(row)
            return reconfigured_emissions

        except Exception as e:
            QMessageBox.critical(self, "Converting to OpenALAQS Format Failed", str(e))

    def export_emissions_table_alaqs(self):
        # Export to OpenALAQS format only if the database imported is in that format
        if self.backend != "sqlite":
            QMessageBox.critical(
                self,
                "Cannot save in OpenALAQS Format",
                "Either import a valid .alaqs file or save as .csv",
            )
        else:
            try:
                # Get the emissions data in OpenALAQS format
                emissions = self.reconfigure_emissions_table()
                if not emissions:
                    self.export_completed = False
                    return

                # Connect to the database
                conn = sqlite3.connect(self.path)
                cursor = conn.cursor()

                # Check if the table exists, create if not
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS default_gate_profiles (
                        oid INTEGER PRIMARY KEY,
                        gate_type TEXT,
                        ac_group TEXT,
                        emis_type TEXT,
                        time_unit TEXT,
                        op_type TEXT,
                        time REAL,
                        emis_unit TEXT,
                        co REAL,
                        hc REAL,
                        nox REAL,
                        sox REAL,
                        pm10 REAL,
                        source TEXT
                    )
                """
                )

                # Replace only the rows calculated here; the profiles of
                # the other categories stay as they are.
                for entry in emissions:
                    cursor.execute(
                        "DELETE FROM default_gate_profiles WHERE lower(gate_type) = ? "
                        "AND lower(ac_group) = ? AND lower(emis_type) = ? "
                        "AND lower(op_type) = ?",
                        (
                            entry["gate_type"].lower(),
                            entry["ac_group"].lower(),
                            entry["emis_type"].lower(),
                            entry["op_type"].lower(),
                        ),
                    )

                # Get the current max oid in the table
                cursor.execute("SELECT MAX(oid) FROM default_gate_profiles")
                result = cursor.fetchone()
                last_oid = result[0] if result and result[0] is not None else 0

                # Shift all oids in emissions by last_oid
                for entry in emissions:
                    entry["oid"] = entry["oid"] + last_oid

                # Insert emissions data
                for entry in emissions:
                    cursor.execute(
                        """
                        INSERT INTO default_gate_profiles (
                            oid, gate_type, ac_group, emis_type, time_unit, op_type, time, emis_unit,
                            co, hc, nox, sox, pm10, source
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                        (
                            entry["oid"],
                            entry["gate_type"],
                            entry["ac_group"],
                            entry["emis_type"],
                            entry["time_unit"],
                            entry["op_type"],
                            entry["time"],
                            entry["emis_unit"],
                            entry["co"],
                            entry["hc"],
                            entry["nox"],
                            entry["sox"],
                            entry["pm10"],
                            entry["source"],
                        ),
                    )

                conn.commit()
                conn.close()
                QMessageBox.information(
                    self,
                    "Update Successful",
                    "Emissions table was successfully updated in the database.",
                )
                self.export_completed = True

                self.close()  # Close the window

            except Exception as e:
                QMessageBox.critical(self, "Update Failed", str(e))
                self.export_completed = False

    def export_emissions_table_csv(self):
        filename, _ = QFileDialog.getSaveFileName(
            self, "Export Emissions Table", "", "CSV Files (*.csv)"
        )
        if not filename:
            self.export_completed = False
            return
        try:
            with open(filename, "w", newline="") as csvfile:
                writer = csv.writer(csvfile)
                # Get data from output table
                headers = [
                    self.table_output.horizontalHeaderItem(i).text()
                    for i in range(self.table_output.columnCount())
                ]
                writer.writerow(headers)
                for row in range(self.table_output.rowCount()):
                    writer.writerow(
                        [
                            (
                                self.table_output.item(row, col).text()
                                if self.table_output.item(row, col)
                                else ""
                            )
                            for col in range(self.table_output.columnCount())
                        ]
                    )
            QMessageBox.information(
                self, "Export Successful", "Emissions table was successfully exported."
            )
            self.export_completed = True

            self.close()  # Close the window
        except Exception as e:
            QMessageBox.critical(self, "Export Failed", str(e))
            self.export_completed = False
