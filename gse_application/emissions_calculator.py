import csv
import sqlite3

from model import emissions as gse_emissions
from model import profiles as gse_profiles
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
        scope=None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Emissions Calculator")
        self.resize(1100, 650)
        self.db = db
        self.assignments = assignments
        self.movements_df = movements_df
        self.ef_list = ef_list
        self.emissions_output = []
        self.missing_factors = []
        # Movement codes ('ac_group/gate_type/A|D') whose profiles the
        # export replaces: the codes edited in the movement editor, and in
        # any case the codes with at least one assigned item.
        self.scope = set(scope or ())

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
                self.emissions_output = []
                self.btn_export_csv.setEnabled(False)
                self.btn_export_alaqs.setEnabled(False)
                self._warn_missing_factors()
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
            self._warn_missing_factors()
            self._warn_fuel_blind()
            self.btn_export_csv.setEnabled(True)
            self.btn_export_alaqs.setEnabled(True)

        except Exception as err:
            QMessageBox.critical(self, "Calculation Error", str(err))
        finally:
            QApplication.restoreOverrideCursor()

    def _problem_text(self):
        missing = getattr(self, "missing_factors", [])
        shown = missing[:30]
        more = f"\n... and {len(missing) - 30} more" if len(missing) > 30 else ""
        return "\n".join(shown) + more

    def _warn_missing_factors(self):
        if getattr(self, "missing_factors", []):
            QMessageBox.warning(
                self,
                "Items left out",
                "These assigned items cannot be calculated and are left out of "
                "the emissions:\n\n" + self._problem_text(),
            )

    def _warn_fuel_blind(self):
        items = gse_emissions.fuel_blind_items(self.assignments, self.ef_list)
        if items:
            shown = "\n".join(items[:30])
            if len(items) > 30:
                shown += f"\n... and {len(items) - 30} more"
            QMessageBox.warning(
                self,
                "Diesel factors for other fuels",
                "The emission factor table has no fuel column, so its factors "
                "(diesel engines) are used for every fuel, as in earlier "
                "versions. These items are not diesel; their emissions, CO "
                "above all, are likely too low:\n\n" + shown,
            )

    def _confirm_incomplete_export(self):
        """True if nothing was left out, or the user exports anyway."""
        if not getattr(self, "missing_factors", []):
            return True
        reply = QMessageBox.question(
            self,
            "Export incomplete emissions?",
            "These assigned items cannot be calculated:\n\n"
            + self._problem_text()
            + "\n\nThe emissions of their movement categories would be too "
            "low. Export anyway? The exported rows of these categories are "
            "marked as incomplete in their source.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return reply == QMessageBox.StandardButton.Yes

    def _existing_rows(self, cursor, categories):
        """The GSE and GPU rows of the study for these categories."""
        wanted = {(g.upper(), a.upper(), o.upper()) for g, a, o in categories}
        cursor.execute(
            "SELECT gate_type, ac_group, emis_type, time_unit, op_type, time, "
            "emis_unit, co, hc, nox, sox, pm10, source FROM default_gate_profiles"
        )
        rows = [dict(zip(gse_profiles.COLUMNS, r)) for r in cursor.fetchall()]
        return [
            r
            for r in rows
            if (gse_profiles.key(r)[0], gse_profiles.key(r)[1], gse_profiles.key(r)[3])
            in wanted
            and gse_profiles.key(r)[2] in gse_emissions.CLASSES
        ]

    @staticmethod
    def _row_set(rows):
        return sorted(
            tuple("" if r[c] is None else str(r[c]) for c in gse_profiles.COLUMNS)
            for r in rows
        )

    def replacement_notes(self, existing, emissions):
        """Replacements that need the user's confirmation, as text: rows
        of the user's own (not shipped, not exported by the application)
        and rows with emissions that become zero."""
        shipped = gse_profiles.shipped_rows()
        new = {gse_profiles.key(e): e for e in emissions}
        notes = []
        for old in sorted(existing, key=gse_profiles.key):
            k = gse_profiles.key(old)
            label = "/".join((k[1], k[0], k[3])) + f" {k[2]}"
            entry = new.get(k)
            before = gse_profiles.grams(old, "nox")
            after = gse_profiles.grams(entry, "nox") if entry else 0.0
            change = f"NOx {before:.3g} g -> {after:.3g} g per operation"
            had = any(gse_profiles.grams(old, p) > 0 for p in gse_profiles.POLLUTANTS)
            has = entry is not None and any(
                gse_profiles.grams(entry, p) > 0 for p in gse_profiles.POLLUTANTS
            )
            if gse_profiles.origin(old, shipped) == "user":
                notes.append(
                    f"{label}: your row (source '{old['source']}') replaced, {change}"
                )
            elif had and not has:
                notes.append(f"{label}: emissions set to zero, {change}")
        return notes

    def _confirm_replacement(self, existing, emissions):
        """True if the export may replace the existing rows: nothing to
        confirm, or the user confirms (default No)."""
        notes = self.replacement_notes(existing, emissions)
        missing = getattr(self, "missing_factors", [])
        if not notes and not missing:
            return True
        text = []
        if missing:
            text.append(
                "These assigned items cannot be calculated; the emissions of "
                "their categories would be too low and their rows are marked "
                "as incomplete:\n" + self._problem_text()
            )
        if notes:
            shown = "\n".join(notes[:30])
            if len(notes) > 30:
                shown += f"\n... and {len(notes) - 30} more"
            text.append("These rows of the study change:\n" + shown)
        text.append(
            "Movement categories whose GSE and GPU rows are replaced: "
            f"{len(emissions) // 2}. Update the study anyway?"
        )
        reply = QMessageBox.question(
            self,
            "Update the OpenALAQS database?",
            "\n\n".join(text),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return reply == QMessageBox.StandardButton.Yes

    def _emission_factor_row(self, stage, power, fuel="Diesel"):
        return gse_emissions.emission_factor_row(self.ef_list, stage, power, fuel)

    def in_power_range(self, power, power_range_str):
        return gse_emissions.in_power_range(power, power_range_str)

    def calculate_emissions_from_assignments(self):
        """Grams per operation for each movement category and equipment class.

        See `model.emissions.calculate`. The assigned items that cannot be
        calculated are kept in `self.missing_factors`. An emission factor
        table with problems stops the calculation.
        """
        rows, self.missing_factors = gse_emissions.calculate(
            self.assignments, self.ef_list
        )
        return rows

    def replacement_scope(self):
        """(gate type, aircraft group, operation) of the categories the
        export replaces: the codes in `self.scope` and the codes with at
        least one assigned item."""
        codes = set(self.scope)
        for code, assigns in (self.assignments or {}).items():
            if any(getattr(a, "assigned", False) for a in assigns or ()):
                codes.add(code)
        return gse_emissions.categories(codes)

    def incomplete_categories(self):
        codes = {p.split(": ", 1)[0] for p in getattr(self, "missing_factors", [])}
        return gse_emissions.categories(codes)

    def reconfigure_emissions_table(self):
        """The rows of `default_gate_profiles` for the categories in scope.

        One row per category and class (GSE, GPU); a class with nothing
        emitting gets a zero row, so that the export replaces its earlier
        profile. OpenALAQS computes the grams of an operation as
        rate x time / 60 (see `model.emissions.gate_profile_rows`).
        """
        try:
            rows = self.calculate_emissions_from_assignments()
            return gse_emissions.gate_profile_rows(
                rows,
                scope=self.replacement_scope(),
                incomplete=self.incomplete_categories(),
            )
        except Exception as e:
            QMessageBox.critical(self, "Calculation Failed", str(e))
            return []

    def export_emissions_table_alaqs(self):
        # Export to OpenALAQS format only if the database imported is in that format
        if self.backend != "sqlite":
            QMessageBox.critical(
                self,
                "Cannot save in OpenALAQS Format",
                "Either import a valid .alaqs file or save as .csv",
            )
        else:
            conn = None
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

                # Replace the GSE and GPU rows of the categories in scope
                # (a category set to no emitting equipment gets zero rows);
                # the profiles of the other categories stay as they are.
                categories = {
                    (e["gate_type"], e["ac_group"], e["op_type"]) for e in emissions
                }
                existing = self._existing_rows(cursor, categories)
                conn.commit()
                conn.close()
                if not self._confirm_replacement(existing, emissions):
                    self.export_completed = False
                    return

                # Write in one transaction that holds the write lock, and only
                # if the rows confirmed are still the rows of the study.
                conn = sqlite3.connect(self.path, isolation_level=None)
                cursor = conn.cursor()
                cursor.execute("BEGIN IMMEDIATE")
                if self._row_set(self._existing_rows(cursor, categories)) != (
                    self._row_set(existing)
                ):
                    cursor.execute("ROLLBACK")
                    conn.close()
                    QMessageBox.warning(
                        self,
                        "Study changed",
                        "The gate profiles of the study changed while the update "
                        "was being confirmed. Nothing was written; update again.",
                    )
                    self.export_completed = False
                    return
                for gate_type, ac_group, op_type in sorted(categories):
                    cursor.execute(
                        "DELETE FROM default_gate_profiles "
                        "WHERE lower(trim(gate_type)) = ? "
                        "AND lower(trim(ac_group)) = ? AND lower(trim(op_type)) = ? "
                        "AND upper(trim(emis_type)) IN ('GSE', 'GPU')",
                        (
                            gate_type.strip().lower(),
                            ac_group.strip().lower(),
                            op_type.strip().lower(),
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

                cursor.execute("COMMIT")
                conn.close()
                QMessageBox.information(
                    self,
                    "Update Successful",
                    "Emissions table was successfully updated in the database.",
                )
                self.export_completed = True

                self.close()  # Close the window

            except Exception as e:
                if conn is not None:
                    # Closing without COMMIT rolls back and releases the lock.
                    try:
                        conn.close()
                    except sqlite3.Error:
                        pass
                QMessageBox.critical(self, "Update Failed", str(e))
                self.export_completed = False

    def export_emissions_table_csv(self):
        if not self._confirm_incomplete_export():
            self.export_completed = False
            return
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
