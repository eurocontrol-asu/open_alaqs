# GSE application

A desktop application to assign Ground Support Equipment (GSE) to aircraft
movements and to calculate their emissions, which can be exported as .csv
or written back to an OpenALAQS database (`.alaqs`). This guide is for users
who prepare gate (GSE) emission profiles for a study. The application runs
with the Python of a QGIS installation (see [Installation](#installation)).

Contents:

- [OpenALAQS description](#openalaqs-description)
- [Key components](#key-components)
- [Installation](#installation)
- [Quick start](#quick-start)
- [User guide](#user-guide)
  - [Main tables](#main-tables)
  - [Assign GSE window](#assign-gse-window)
  - [Emissions calculator window](#emissions-calculator-window)
    - [Updating a study](#updating-a-study)
- [Notes](#notes)
- [Contact and license](#contact-and-license)

## OpenALAQS description
OpenALAQS is a [`EUROCONTROL`](https://www.eurocontrol.int/) open-source tool designed to model and analyze emissions from aircraft operations and various airport sources. It can calculate emission inventories, visualize data, and perform dispersion modeling with the help of [`AUSTAL`](https://www.umweltbundesamt.de/en/topics/air/air-quality-control-in-europe/overview).

It is developed as a plugin for the open-source geographic information system [`QGIS`](https://qgis.org/), simplifying the definition of various airport elements (such as runways, taxiways, and buildings) and enabling the visualization of the spatial distribution of emissions and concentrations. It is fully based on an open architecture, making it easily adaptable to other GIS platforms and databases.

## Key components
- `gse.py` - Main application entry point and UI controller (Qt through `qgis.PyQt`). Loads GSE list, emission standards and movements and exposes the tabs: GSE, Emission Standards and Movements.
- `movement_editor.py` - Dialog to assign GSE to movement categories (ac_group / gate_type / arrival-or-departure). Produces assignment objects used by the calculator.
- `emissions_calculator.py` - Dialog that calculates emissions from assignments and allows export to .csv or update of an OpenALAQS SQLite database table `default_gate_profiles`.
- `views/` - Qt Designer generated views (UI layout files and generated Python modules).
- `model/` - Database abstraction layer used to load/save GSE, emission factors and other resources.

## Installation
The application imports `qgis.core` and `qgis.PyQt` (`gse.py` and the modules it loads), so it must run with the Python interpreter of a QGIS installation, for example from the OSGeo4W Shell on Windows. A plain virtual environment with only `requirements.txt` installed cannot run it, since `qgis` is not a pip package.

1. Open a shell that uses the QGIS Python and check that the QGIS modules can be imported:

   ```powershell
   python -c "import qgis.core"
   ```

2. Install pandas into that environment if it is missing (`requirements.txt` lists PyQt5 and pandas; Qt itself is provided by QGIS):

   ```powershell
   python -m pip install pandas
   ```

## Quick start

From this folder (i.e. gse_application), in the QGIS Python shell described in [Installation](#installation), run:

  ```powershell
  python gse.py
  ```

The command opens the main window. The application defaults to using .csv backend files (default_gse.csv inside `model/database`), but an OpenALAQS database .alaqs file can be opened via the "Open Database" action button in the UI to work directly against a database backend.
![alt text](images/gse.png)

## User guide

This User Guide summarises the main application functionality, purpose and behaviour of each feature.

### Main tables

Below are short descriptions for each main tab/section in the application and what users can do in each one.

- GSE (Ground Support Equipment)
![alt text](images/gse_column.png)
  - Purpose: This table lists the GSE inventory (type, description, power, load factor, fuel, Stage, default operating time and deterioration factor). It is the list used when assigning equipment to movement categories and when calculating emissions. A new assignment starts with the item's `time` and `deterioration_factor`.
  - Defaults: the shipped list carries, for each item, the stage in force in 2016 for its power: a scenario of engine technology, not a measured fleet. Set the stages, fuels and times to the study's fleet. Fuel is `Diesel`, `Gasoline` (or `Petrol`), `Electric` (no emissions) or `Hybrid` (not supported: the calculator lists the item). The deterioration factor is 1 for a new engine and more for an older one. Where the values come from: [Ground support equipment](../documents/methods/GROUND_SUPPORT_EQUIPMENT.md).
  - Editing: Rows can be added, removed or modified directly in the GSE tab. Changes are saved back to the existing GSE source (.csv or .alaqs) when the "Save Changes" button is used. The application updates the underlying backends.
  - Validation / checks: The UI performs basic checks to ensure input validity before saving.
  - Behavioural note: Edits are applied to the in-memory model immediately but are only persisted to disk/database when the user presses "Save Changes"; unsaved edits will be lost if the application exits or a different database is opened without saving.

- Emission Standards
![alt text](images/emissions_standards_column.png)
  - Purpose: Holds the emission factors used to convert GSE power and operating time into emissions (CO, HC, NOx, PM, SOx), per `stage`, `power_range` and `fuel`, in g/kWh. The shipped factors are the EMEP/EEA Guidebook 2023 Tier 3 values for engines in service (not the type-approval limits), with SOx from a fuel sulphur content of 10 mg/kg; see [Ground support equipment](../documents/methods/GROUND_SUPPORT_EQUIPMENT.md).
  - How they are used: When calculating emissions the app matches the item's `Stage`, power and fuel with a factor row and computes the grams per operation as power x load factor x factor x hours x count, times the deterioration factor for CO, HC, NOx and PM10. For diesel factors from the Guidebook (rows with a `technology`), the factor is multiplied by the Guidebook's transient adjustment for the item's load factor. Items with no matching row are listed and stop the export unless confirmed.

- Movements
![alt text](images/movements_column.png)
  - Purpose: Movements data defines which aircraft groups operate at which gate types and whether the movement is an arrival (`A`) or departure (`D`). Calculations aggregate GSE consumption/emissions per movement category (ac_group / gate_type / A|D).
  - Aircraft groups: with an `.alaqs` study the groups come from the study's `default_aircraft` table, as OpenALAQS uses them; with a movements CSV, from `model/database/default_aircraft.csv`. Aircraft types without a group are listed in a warning and go to the group `UNKNOWN`, which OpenALAQS never matches.
  - Input formats: The application reads movements from the `user_aircraft_movements` table of an OpenALAQS SQLite database (.alaqs / .db) or from a movements CSV. When a .csv file is chosen with "Open Database", the application does not read that file itself: it looks in the same folder for `user_aircraft_movements.csv`, then `movements.csv`, and reads the first one found with `;` as the separator.
  - Required columns: the movements CSV, or the `user_aircraft_movements` table, must contain all 20 movement headers listed in `MOVEMENTS_HEADERS` in `gse.py` (`runway_time`, `block_time`, `aircraft`, `gate`, `departure_arrival`, `runway`, `engine_name`, `profile_id`, `track_id`, `taxi_route`, `tow_ratio`, `apu_code`, `gate_emissions_code`, `taxi_engine_count`, the three `set_time_of_main_engine_...` columns, `engine_thrust_level_for_taxiing`, `taxi_fuel_ratio`, `number_of_stop_and_gos`); otherwise a warning lists the missing columns and no movements are loaded. An `ac_group` column is not accepted in place of `aircraft`.
  - Editing: Movements are typically edited outside the application (.csv or .alaqs); however, a new movements .csv can be loaded via the "Open Database" action and then the "Assign GSE" flow can be re-run. The Movement Editor dialog allows assigning GSE per movement code and adjusting time, count and deterioration factor per assignment.
  - Opening another study: "Open Database" with another file drops the assignments and the list of edited categories of the previous study (they belong to its movements) and rebuilds the aircraft groups from `model/database/default_aircraft.csv` and the new study. If no movements can be loaded from the file, the previous study stays open with its assignments.

### Assign GSE window
![alt text](images/assign_gse.png)
  - Purpose: The Assign GSE window (Movement Editor) presents a list of movement codes (ac_group/gate_type/A|D) and the available GSE list. It allows toggling assignment status and editing the time, count and deterioration factor for each assignment.
  - Reset vs Modify: When existing assignments are present the dialog prompts to either "Reset" (start from no assignments) or "Modify" (keep existing assignments and allow additions/removals). A "Cancel" option aborts the operation.
  - Behaviour: the window works on a copy of the assignments. OK stores them in the main application (and, after Reset, replaces the previous ones); Cancel leaves the assignments as they were, also after Reset. A new assignment starts with the item's own time and deterioration factor; the count is at least 1 (untick "Assigned" for none) and the deterioration factor at least 1. The movement summary table shows active assignments and their parameters.
  - Edited categories: every category (aircraft group, gate type, arrival or departure) in which an item was ticked, unticked or changed is remembered until a Reset or until another study is opened. The database export replaces the profiles of these categories, also when nothing is left assigned in them (see [Updating a study](#updating-a-study)).

### Emissions calculator window
![alt text](images/emissions_calculator.png)
  - Purpose: The Emissions Calculator computes emissions from the assigned GSE per movement category. The dialog shows the detailed GSE-by-movement list and the calculated output table with columns for CO, HC, NOx, PM and other fields.
  - Output rows: one row per gate type, aircraft group, arrival or departure (`op_type` A or D) and class (`emis_type` GSE or GPU; all GPUs of a category share one row, all other equipment another), as in `default_gate_profiles`. `time` is the longest operating time of the assigned items, in minutes. `co`, `hc`, `nox`, `sox` and `pm10` are the average emission rate over that time in grams/hour: the grams of all items in one operation divided by `time` / 60. OpenALAQS computes the grams of an operation as rate x `time` / 60, so it gets back the grams computed here.
  - Export options: Calculation results can be exported to:
    - a new .csv file (via the "Export table to CSV" button), or
    - the currently opened OpenALAQS SQLite database (the dialog will update the `default_gate_profiles` table) when the application was opened from a `.alaqs` / `.db` file.
  - Warnings and save prompts: If calculation results exist and were not exported, closing the Emissions Calculator dialog triggers a prompt asking whether to export the results. The prompt offers exporting to .csv or updating the OpenALAQS DB (if applicable); choosing Cancel leaves the dialog open. If an export is performed successfully the dialog closes automatically.

#### Updating a study

"Update OpenALAQS DB" writes to the study's `default_gate_profiles`:

1. **Which rows.** For every category edited in the Assign GSE window or with at least one assigned item, the GSE row and the GPU row are replaced (both, since the window assigns both classes of a category). A class with nothing emitting (electric equipment, time 0, nothing assigned) gets a zero row: time 0, rates 0. All other rows stay as they are.
2. **Confirmation.** The application asks before it writes (default answer: No) when:
   - an assigned item cannot be calculated (no emission factor, invalid input, hybrid fuel); the rows of its category are then written with `source` "GSE Application (incomplete: items left out)";
   - it would replace a row of your own: one that is neither a shipped default (compared on its whole content, so a shipped row you edited counts as yours) nor written by the application;
   - it would set a row with emissions (of any pollutant) to zero.

   The message lists these rows with their NOx per operation before and after. Replacing shipped rows or rows written by the application with non-zero rows asks nothing. A row counts as written by the application when its `source` starts with "GSE Application"; a row the application wrote and you then edited by hand, keeping that source, is not recognised as yours.
3. **Writing.** After the confirmation the application takes the study's write lock and reads the rows again; if they changed in the meantime (another program wrote to the study), it writes nothing and asks you to update again. Rows of the same category and class are replaced whatever their spacing or case (` remote `, `Remote`), duplicates included.
4. **Afterwards.** Run the emissions inventory again: OpenALAQS reads the table when it calculates.

To put the profiles shipped with OpenALAQS (current or 5.4.4) back into a study, use `model/database/apply_gate_profiles.py`; see [Ground support equipment: Recommendations](../documents/methods/GROUND_SUPPORT_EQUIPMENT.md#recommendations-for-a-study), item 6.

The CSV export writes the same rows to a file; it asks only about items that cannot be calculated.

## Notes

- Movement .csv parsing is defensive: missing or empty files will trigger user-facing warnings. The expected columns are defined in `gse.py` (see `MOVEMENTS_HEADERS`).
- When exporting emissions back to the OpenALAQS DB the code creates the `default_gate_profiles` table if missing; which rows it replaces and when it asks first is in [Updating a study](#updating-a-study).
- With a factor table without a `fuel` column (as shipped up to 5.4.4), the diesel factors are used for every fuel; the calculator lists the non-diesel items that get them.
- An emission factor table that is empty, or has a row without a stage, with fuel Electric or Hybrid, with an unreadable or empty power range (e.g. `100 <= P < 10`), with a missing, non-numeric or negative pollutant value, or with power ranges overlapping another row of the same stage and fuel, stops the calculation. Fuel names are compared without case; `Petrol` is `Gasoline`. Times between 0 and 0.01 min are rejected (times are stored with 2 decimals). With a `fuel` column, factors are looked up by fuel (rows without a fuel are diesel rows); a table without one applies to every combustion fuel.
- The deterioration factor applies to CO, HC, NOx and PM10, not to SOx.
- The `doc/GSE-documentation.docx` file is the 2016 description of the first version of the application (deliverable W16.06.03-D3): background, interdependencies and a demonstration. Its tables of default profiles and its export behaviour are those of that version; this README describes the current application.

## Contact and license

This code is part of OpenALAQS. See top-level `LICENSE` and `AMENDMENT_TO_EUPL_license.md` for licensing information.

See also:

- [WITHOUT_QGIS.md](../documents/user/WITHOUT_QGIS.md): which tool to run without the QGIS GUI
- [APU, GSE and engine start](../documents/methods/AIRCRAFT_EMISSIONS.md#apu-gse-and-engine-start): how the plugin uses the gate profiles
