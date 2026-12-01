# Changelog

All notable changes to Open-ALAQS are listed here. Format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) loosely; dates are
ISO 8601.

## [5.5.0] - 2026-12-01

Upgrading a 5.4.4 study: see
[Upgrading from 5.4.4](documents/user/UPGRADING.md#upgrading-from-544).
Results change: AUSTAL runs (meteorology written by AUSTAL's own rules),
gate emissions of new studies (new default gate profiles) and profiles
exported by the GSE application. METAR meteo files written by earlier
versions of the converter must be regenerated.

### Fixed

- GSE application, Emissions Calculator: the gate profiles written to
  `default_gate_profiles` gave OpenALAQS other GSE and GPU emissions than the
  ones calculated. Arrival and departure of a category were summed into one row
  and written twice, once with the arrival time and once with the departure
  time, so with both assigned the arrival got time 0 (no emissions in
  OpenALAQS). The values were grams per operation but written as `grams/hour`,
  and OpenALAQS multiplies the rate by `time` / 60, so a departure with
  equipment running 20 minutes got a third of its grams. Each category now has
  its own arrival and departure rows (one for GSE, one for GPU), `time` is the
  longest operating time of the items and the pollutants are the rate that
  gives back the calculated grams. The export no longer empties the table:
  categories without assignments lost their profiles, and OpenALAQS then
  computed no GSE or GPU emissions for them (no other aircraft group name is
  close enough for its fallback match); which rows it replaces is in the next
  entry. The dialog states the units under the output table. Profiles written
  by earlier versions of the application should be recalculated.
- GSE application, export to `default_gate_profiles`: the export replaces the
  GSE and the GPU row of every category edited in the Assign GSE window or with
  at least one assigned item, and writes a zero row (time 0, rates 0) for a
  class with nothing emitting, so that a category set to time 0, to electric
  equipment or to nothing assigned, or a category exported with GSE only, does
  not keep an earlier profile. Categories not edited keep their profiles.
- GSE application, Emissions Calculator: assigned items without an emission
  factor for their stage and power were left out without a message. Such
  items, and items with invalid input (power not a number or negative, load
  factor outside 0 to 1, time negative or too short to store, count not a
  whole number of 1 or more, deterioration factor below 1), are now listed
  and stop both exports unless the user confirms; the rows of the affected
  categories then say "incomplete" in their `source`. Hybrid equipment is
  reported as not supported.
- GSE application: opening another study kept the assignments, edited
  categories and aircraft groups of the previous one, so they could be
  exported to the new study; Cancel in the Assign GSE window kept the edits
  made before it (Modify) or dropped all assignments (Reset). Opening a study
  now starts from a clean state, a failed open keeps the previous study, and
  Cancel changes nothing. The database export asks for confirmation before
  replacing a row of the user's own (compared on its whole content with the
  shipped defaults) or setting the emissions of any pollutant to zero, and
  lists the rows with their NOx before and after; it then writes in one
  transaction under the study's write lock, and writes nothing if the rows
  changed after the confirmation. Rows are matched to their category
  whatever their spacing or case, so padded or duplicate rows are replaced
  too. With a factor table without a fuel column, the
  calculator lists the non-diesel items that get diesel factors.
- GSE application: the stored rate was derived from the time before rounding
  it to 2 decimals, so OpenALAQS computed slightly other grams (1.234 min at
  100 g/h: 2.05 g instead of 2.06 g; 0.004 min: 0 g). The rate is now derived
  from the stored time, unrounded, and a time below 0.01 min is rejected.
- GSE application: the deterioration factor multiplied SOx too; SOx follows
  the fuel burnt and its sulphur content, so the factor now applies to CO, HC,
  NOx and PM10 only.
- GSE application: an emission factor table that is empty, or has a row
  without a stage, with fuel Electric or Hybrid, with an unreadable or empty
  power range (such as `100 <= P < 10`), with a pollutant value missing, not a
  number or negative, or with two rows of the same stage and fuel covering the
  same power now stops the calculation with a list of the rows; missing
  pollutant columns were read as 0. The lookup takes the item's fuel when the
  table has a `fuel` column (a row without a fuel is a diesel row; fuel names
  are compared without case, `Petrol` is `Gasoline`); a table without one, as
  shipped, applies to every combustion fuel, as before. An assigned item
  without equipment data, or with emissions too large to compute, is listed
  instead of skipped. The movement editor's count starts at 1 (untick "Assigned"
  for none), the deterioration factor at 1, and new assignments take the
  item's own time and deterioration factor. The aircraft groups come from the
  study's `default_aircraft` when it has one; the application's
  `default_aircraft.csv` now carries the 1972 types of the plugin template
  (711 before, same groups), and movements of unknown types are listed. The
  placeholder equipment row "GPU, Description" is removed from
  `default_gse.csv`. The GSE table refused a deterioration factor above 1.0
  and the fuel `Petrol` of the shipped list; in Modify mode, items added to
  the list since the last assignment were left out unless no item of their
  type (GPU or GSE) was assigned. Two unused modules that could not be
  imported were removed.
- GSE application: the test database `gse_application/tests/example_db.alaqs`
  had no `gate_emissions_code` column, so the application refused its movements
  ("missing columns"); a gate type also ended with a line break.
- GSE application, default emission factors: the old table had no factor for
  every Stage IV item below 56 kW, every Stage IIIB item below 37 kW and every
  item above 560 kW, and split the combined HC+NOx limit of Stage IIIA and of
  Stage IIIB 37 to 56 kW 50/50 (HC 2.0, NOx 2.0 g/kWh), 15 % (4.7) and 47 %
  (7.5) below the limit for three rows. The table now holds Guidebook factors
  for every stage and power band, for diesel and gasoline (see Changed).

- AUSTAL meteorology (`series.dmna`), plugin, standalone and Dataiku alike:
  AUSTAL reads an explicit time series literally, "als umgesetzte AKTerm"
  (program description 3.5.2), but the series was written as it came. Calm
  hours reached AUSTAL as 0 m/s (no transport, no turbulence for the hour),
  calm, variable and missing directions as 999 (used by AUSTAL as 279 deg),
  true-north hours as 999 too, and hours without meteorology as a neutral
  hour at 0.7 m/s from 999 deg. Both series writers now apply AUSTAL's own
  AKTerm conversion, ported from its source (`TalAKT.c`, AUSTAL 3.3.0; not
  yet compared run by run with the AUSTAL program), in the new shared module
  `open_alaqs/core/tools/austal_series_meteo.py`:
  - a calm is speed 0, whatever the direction; calms of 1 or 2 hours between
    hours with wind get the direction interpolated, longer calms one drawn
    from the site's low-wind (up to 1.25 m/s) directions of the hour's
    stability class;
  - a variable wind (direction above 360, e.g. 999, with wind) gets a random
    direction;
  - an hour without meteorology (no meteo row for the hour, an empty speed,
    or an empty direction with wind) is interpolated in a gap of 1 or 2
    hours and otherwise written as an invalid hour, Obukhov length 0,
    AUSTAL's code for a missing hour: AUSTAL leaves it out of the run and of
    the averages and reports the availability. The hours added to complete
    the first and last day are invalid hours too;
  - speeds below 0.75 m/s are written as 0.7 m/s; north as 360;
  - a negative or infinite speed, a speed above 150 m/s, a negative or
    infinite direction with wind and an Obukhov length that is infinite or
    would be written as 0.0 are no data (an hour without meteorology), not a
    calm or a variable wind; a row without an Obukhov length (or with NaN)
    stays neutral, 99999 m, in all three readers;
  - the mixing height column (with Include Mixing Height) is written as
    given when between 0.05 m and 10 km and as 0 otherwise, so AUSTAL
    computes its own (and `hm ?` is left out of austal.txt when no hour has
    one, since AUSTAL stops on a declared column without a positive value); a
    gap hour takes it from its two neighbours only; invalid hours get 0.
    Before, a row without one gave 914.4 m (3000 ft), and the hours added
    to complete a day 914.4 m.
  Random choices use a fixed seed (11111, AUSTAL's own), so the same input
  gives the same file. Both writers log the hours changed and warn below
  90 % valid hours (TA Luft).
- METAR converter: the same rules, plus AUSTAL's spreading within the
  reporting step (directions +-5 deg, speeds +-0.5 kt; `--seed`) for every
  hourly value, also the mean of several reports, whose finer lattice (5 deg,
  half knots) the full-step spread removes too. VRB "all the
  way round" (3 kt or more, WMO; above 6 kt at US stations) gets a random
  direction; a light VRB hour is handled like a calm (a deliberate
  difference from AUSTAL, explained in the README). The wind is no longer
  carried forward into hours without a report. The stability class, L and
  mixing height of an hour with a report do not change. The wind rose uses
  observed hours only and counts calms from the raw speed (the calm share
  shown was always 0 %). The reports of the last hour after hh:00 are kept
  (`--end` is inclusive of the last hour; they were dropped and the hour
  forward-filled).
- METAR converter: the night-time humidity correction is an option; the default
  is now `--night-rule baseline` (the classical Pasquill-Turner night table).
  Against measured stability at flux towers near airports, `sky_eps` (the
  previous default) moved the class away from the measurements where it acted,
  also on humid nights, and lowered ground-level concentration peaks further.
- METAR converter: wind reported in metres per second (`MPS`) or km/h (`KMH`) is
  read and converted (only knots were read: stations in Russia, China and other
  former Soviet countries had no wind and, with AUSTAL's gap rule, every hour
  invalid). The spreading within the reporting step uses the unit's step.
  A wind group with a direction above 360 (`37005KT`) or a speed above 250 kt
  now leaves the report without wind; the direction was wrapped (370 read as
  10 deg) or kept without its speed, which read as a variable wind.
- METAR converter: day and night as Pasquill (1961) defines them (night from one
  hour before sunset to one hour after sunrise, class D in the hour either
  side; `--day-night pasquill`, the default). The script switched between its
  day and night tables at the horizon, so hours with the sun just above it
  got day classes, where measured stability (126 flux tower-airport pairs,
  pooled by solar elevation) was stable on average up to about 10°.
  `--day-night horizon` keeps the old switch. Classes, Obukhov
  length and mixing height change in the hours around sunrise and sunset.
- METAR converter: the station and time of a report come from its header
  (station code followed by the `DDHHMMZ` group), which must start the
  record; a record holding more than one report is not used, and with
  `--station` neither is a report of another station. Before, the time
  group and the first four-letter word were taken from anywhere in the line,
  so a garbled record carrying another station's report was used as the
  station's own (IEM data for ALK: a modem transmission with an embedded
  PHNG report gave 22 degC and 050 deg 8 kt for KALK). The check runs before
  the de-duplication, so such a record cannot replace a valid report of the
  same minute. The coverage report counts the rejected records. Kept as
  valid: records rebuilt from GHCNh with a 3-character station code, time
  groups in the remarks (`LAST OBS/NEXT`) and runway-state groups; `--station`
  takes a comma-separated list for a station whose identifier changed. With
  an IEM CSV, GHCNh records filed under IEM's own identifier of the station
  (`FAI` for PAFA, `HNL` for PHNL, `YYZ` for CYYZ) are kept: the identifier is
  learned from the file's `station` column where it carries the station's
  reports and no other station's.
- Plugin meteo: an empty wind direction is NaN (no data) instead of 0.0
  (written as north), and an empty wind speed is no longer taken for a calm
  by the AUSTAL writer (also in the dispersion dialog's CSV path,
  `austal_csv_generation`), as in the standalone loader; the two writers give
  the same `series.dmna` for the same meteo.

Results change for AUSTAL runs whose meteorology has calms, speeds below
0.75 m/s, variable or missing directions, or gaps, and for every run in the
hours added to complete a day (now invalid). A study whose meteo file does not
cover its period now gets invalid hours there instead of the nearest row's
weather.

**METAR CSVs written before this version must be regenerated** before an
AUSTAL run: they used `999` for calms, variable winds and missing directions
alike and forward-filled the wind, so with the new rules a missing direction
becomes a variable wind (see "Upgrading from 5.4.4" in
`documents/user/UPGRADING.md`).

### Changed

- GSE application, default data (`gse_application/model/database/`, see its
  README):
  + Emission factors: the EMEP/EEA Guidebook 2023 (1.A.4) Tier 3 factors per
    stage, power band and fuel, instead of the EU type-approval limits applied
    to every fuel, with Stage V and gasoline factors added, the Guidebook's
    transient adjustment for diesel by load factor, and SOx from 10 mg/kg fuel
    sulphur (was 0.1 g/kWh, about 200 mg/kg). `build_emission_factors.py
    --sulphur` writes a table for another sulphur content. The corrected
    limits ship as a reference file (`sources/eu_nonroad_diesel_limits.csv`).
  + Equipment list: each item has the stage in force in 2016 for its power (a
    technology scenario; it was Stage I for all), a default operating time per
    operation from ACRP Report 149 (narrow-body) or ICAO Doc 9889, and diesel
    for the belt loader, passenger stairs and cabin cleaning vehicles (was
    petrol). Added: air starter, diesel baggage tractor, conventional
    pushback tractor, de-icing truck, passenger bus, bobtail and maintenance
    lift.
- Default gate profiles (`default_gate_profiles`, in the study template and the
  training example): rebuilt by the GSE application from an illustrative
  turnaround per gate type and aircraft group, with the operating times per
  turnaround that ACRP Report 149 (2015, five US airports) proposes as
  defaults (`build_default_gate_profiles.py`). 58 rows instead of 54; CARGO
  now has profiles for all aircraft groups (cargo JET LARGE had no GSE or GPU
  emissions at all). The GPU load factor is 0.2, and 0.3 for a separate
  wide-body GPU, provisionally derived from Zurich Airport's GPU fuel data
  (was 0.5). Per turnaround at PIER and REMOTE stands, NOx is 4 to 15 times
  lower than before and CO 3 to 13 times lower for jets other than JET
  BUSINESS and for turboprops (narrow-body 0.10 to 0.11 kg NOx, wide-body
  0.15 to 0.16 kg); at CARGO stands NOx is 3 to 16 times lower, and CO is
  higher for JET BUSINESS; SOx is no longer 0. These are scenarios, not
  validated airport emissions. Existing studies keep their table; the 5.4.4
  table is kept as `open_alaqs/database/data/legacy/default_gate_profiles_5.4.4.csv`.
  `gse_application/model/database/apply_gate_profiles.py` puts either set into
  a study: it replaces only rows exactly as shipped (whole content compared,
  so edited rows are kept), refuses invalid profile files and studies with
  two rows for one category and class, shows each change in a dry run, and
  makes a backup with SQLite's backup API inside one locked transaction.

- GSE application: the calculation also gives, per category, the fuel burnt
  and its CO2 (fuel consumption of the Guidebook factors, CO2 per kg of fuel
  from ICAO Doc 9889 Table 3-A2-5), as a check against an airport's fuel
  records; they are not written to `default_gate_profiles` nor shown in the
  application window or its CSV export, and are left empty when a factor
  row has no fuel consumption. An invalid fuel consumption (negative, not a
  number) in a factor table is refused like an invalid pollutant value.
  `build_default_gate_profiles.py --fuel-check` prints them per turnaround
  against ICAO's Zurich example.

### Documentation

- New page [Ground support equipment](documents/methods/GROUND_SUPPORT_EQUIPMENT.md):
  how GSE and GPU emissions are calculated, the default gate profiles and the
  GSE application's default data with their sources, what the profiles
  include and leave out, how the method relates to ICAO Doc 9889 (3rd
  edition with Corrigendum 1), twelve assumptions with their effect (among
  them the gate type as a bundle of stand properties, and APU and GPU both
  running at remote stands), a fuel and CO2 check against ICAO's Zurich
  example, a sensitivity table (engine stage, load factors, equipment-minutes,
  deterioration, gasoline belt loaders and stairs, electric GPU),
  recommendations for replacing the defaults in a study, and how the data
  were checked. It states that OpenALAQS puts the gate emissions of a
  movement in the period of its runway time. [Upgrading from 5.4.4](documents/user/UPGRADING.md#upgrading-from-544)
  lists what changes for existing studies.

### Tests

- New: `test_gse_application_gate_profiles` (export through the dialog,
  emissions computed by the plugin) and `test_gse_application_export`
  (export scope and zero rows, the export guard, rounding, input and factor
  table validation, deterioration and SOx, the movement editor).
- New: `test_gse_application_default_data` (default factors, equipment and
  profiles against their sources and builders, one item by hand from the
  Guidebook, ICAO Doc 9889's worked examples 2.17 and 2.20, fuel and CO2 by
  hand and the documented fuel check, sulphur parameter, sensitivity table,
  `apply_gate_profiles`).
- New: `test_austal_series_meteo` (each rule with AUSTAL's expected values,
  e.g. 200, calm, calm, 230 gives 200, 210, 220, 230) and
  `test_series_wind_parity` (plugin and standalone write the same wind).
  Converter and writer tests updated. `test_dispersion_dialog_generation`:
  new `series.dmna` checksums; only the hours without meteorology change
  (now invalid).

## [5.4.4] - 2026-11-24

Upgrading a 5.4.3 study: see
[Upgrading from 5.4.3](documents/user/UPGRADING.md#upgrading-from-543). No
migration and no change in results.

### Fixed

- Calculate Emissions Inventory: the period row of `tbl_InvPeriod` (`min_time`,
  `max_time`, the airport elevation, vertical limit and the method flags) was
  never written. The inventory template ships the table empty and
  `inventory_update_tbl_inv_period` ran an UPDATE on it, which affects no row,
  so every inventory made with 5.x has an empty `tbl_InvPeriod`. The row is now
  inserted (replacing any earlier one). The plugin reads nothing from the table,
  so results do not change; the Dataiku recipe of the standalone, which derives
  the study year from `min_time` when `year` is not set, no longer stops with
  "tbl_InvPeriod is empty" on a new inventory. Existing inventories keep their
  empty table; the Dataiku recipe of build v5.4.3 takes their period from
  `tbl_InvTime`, earlier recipes need `year` set or a regenerated inventory.
- Emissions Inventory Analysis, AUSTAL tab: ticking "Is Enabled" (or changing an
  AUSTAL setting) after a table, time series or map had been shown did nothing:
  the dialog reused the emission calculation cached by that earlier result, and
  AUSTAL runs only inside the calculation, so no output folder was asked for and
  no AUSTAL input file was written. The AUSTAL settings now drop the cached
  calculation, as the emission settings already did; the next table, time series
  or map runs the calculation with AUSTAL. Present since 5.0.

### Tests

- New: `test_inventory_period_row` (one period row with the dialog's dates and
  settings after Calculate Emissions Inventory).
- New: `test_results_analysis_austal_cache` (enabling AUSTAL after a table
  drops the cached calculation and writes `austal.txt` and `series.dmna`).

## [5.4.3] - 2026-11-23

Upgrading a 5.4.2 study: see
[Upgrading from 5.4.2](documents/user/UPGRADING.md#upgrading-from-542). No
migration. Plugin results change only for the parking lot and the roadway of
the training example; standalone results only for receptor files that carry a
height column.

### Added

- Study Setup, custom airport: an airport code that is not in the plugin's
  airport list (a fictional airport, or a real one the list lacks) is now
  announced as a custom airport in the dialog, with the fields to fill in;
  its country may stay empty (it is informational). The code must be 1 to 8
  letters or digits. New **Zoom to coordinates** button; the map also moves
  when the latitude or longitude is edited. **Import OSM data** skips the
  Nominatim lookup for a custom code (a fuzzy match could return another
  aerodrome) and searches the airport features within 3 km of the study's
  coordinates (roads within their own radius), logged. No change in results.
  (User Guide, *Setup a new study*.)

### Fixed

- Training example: the parking and roadway emission factors stored in
  `example/training/training.alaqs` and `training_out.alaqs` were computed
  before the 5.1.2 parking travel-distance fix and the COPERT 5 data review,
  so **Recalculate** in the tutorial gave different values from the ones it
  quoted (parking CO 0.174 instead of 54.66 g/vehicle, roadway CO 0.601
  instead of 0.181 g/km). Both files now store the factors Recalculate gives;
  no other value in the files changed. **Results change** for the
  `ParkingLot` and `Roadway` of the training example: parking CO
  0.000397 kg instead of 0.1248 kg per hour. The example workbook
  (`training_validation_reference.xlsx`, sheets ParkingSources and
  RoadwaySources), `documents/user/TUTORIAL_ROTTERDAM.md` and the standalone
  README are updated. Aircraft, point and area source results are unchanged.
- Standalone: receptor heights. `adapt_receptors` (and so
  `python -m openalaqs_standalone austal --receptor-input`) wrote every
  receptor at 1.5 m, whatever height the receptor CSV gave. It now reads the
  height from the first column named `z`, `height`, `altitude` or `hp`
  (case-insensitive; `height` and `altitude` are the plugin's names), or from
  the column given by the new option `--receptor-z-col` (`--z-col` of
  `adapt_receptors`). Rows without a height, and files without a height
  column, take `--receptor-z-default` (1.5 m, as before); a height of 0 or
  below stops the run. A receptor dropped at the grid edge now also drops its
  height. **Results change** only for receptor files with a height column:
  `austal_prep` writes each receptor's height as its `hp` in `austal.txt`.

### Tests

- New: `test_training_example_copert_efs` (stored factors of both example
  files equal Recalculate).
- New: `test_adapt_receptors_height` (height column, empty cells, no column,
  height of 0, clipped receptor, option names).
- New: `test_study_setup_custom_airport` (status line, zoom, save without a
  country, code validation, OSM import without Nominatim).

## [5.4.2] - 2026-11-02

Upgrading a 5.4.1 study: see
[Upgrading from 5.4.1](documents/user/UPGRADING.md#upgrading-from-541). Results
of the shipped examples and of the validation fixtures do not change (plugin,
standalone and CAEP14 reference outputs identical to 5.4.1). The fixes below
change results only for the cases they name.

### Fixed

- Calculate Dispersion, Generate from OpenALAQS output: the emission settings
  (Method, Apply NOx Corrections, Atmosphere Aloft, BFFM2 Fuel-Flow Source,
  Source Dynamics) can be set as on the Configuration tab of Visualize Emission
  Calculation. The emissions were always recalculated with bymode, no NOx
  correction and no source dynamics, which stay the defaults. With BFFM2, all
  ticked pollutants are calculated as in any BFFM2 run, so CO2, SOx and PM10
  change too (BFFM2 fuel flow).
- Calculate Dispersion: Roughness Length, Displacement Height and Anemometer
  Height can be set in both Generate options; they were always 0.1 / 0.6 /
  10.6 m. The defaults (0.1 m, 0, 0; 0 derives the value from z0) write the
  same austal.txt as before.
- Calculate Dispersion, Generate from OpenALAQS output: flight segments and
  roadways are clipped to the calculation grid, as in the Dispersion Models
  tab; the emissions of segments beyond the grid were counted in the AUSTAL
  source rates. **Results change** for studies whose flight paths or roadways
  extend beyond the grid (for example NOx 1.775 to 1.770 g/s in one hour of the
  AIRPORT_A test study).
- Calculate Dispersion: the receptor height (Receptors CSV column `height`, or
  the height stored with the inventory's receptor points) is passed to AUSTAL;
  every receptor was placed at 1.5 m. The receptor points stored in a study
  are now written to austal.txt; reading them failed for every study, so
  none were written.
- Calculate Dispersion, Generate from CSV: a PM10 fine fraction field
  (default 0.9, as before).
- Calculate Dispersion: with NOTALUFT ticked, the options string keeps
  SCINOTAT (`NOSTANDARD;NOTALUFT;SCINOTAT;Kmax=1`), as the standalone writes
  it. Output files of NOTALUFT runs are written in scientific notation (format
  only); the result windows read both notations.
- Taxi: with only `set_time_of_main_engine_start_before_takeoff_in_s` set,
  single-engine taxi was applied to the end of the taxi, after the main
  engines start; it now applies before that point. **Results change** for
  movements that set this field (no shipped example does).
- Taxi: with single-engine taxi set and no taxi segment inside the
  single-engine window, the start emissions of the single-engine-taxi engines
  were not counted; every engine now starts once per departure.
- Taxi: with `gate_emissions_code` 0, the start emissions of the
  single-engine-taxi engines were still added; they are now left out, like the
  other start, GSE and GPU emissions.
- Taxi: the queue of a departure with single-engine taxi was counted on the
  engine count of the last route segment, even when the main engines start
  during the queue. It is now split at the main engine start: before it on
  `taxi_engine_count` engines with `taxi_fuel_ratio`, as a single-engine
  segment, after it on all engines. **Results change** for departures with
  `taxi_engine_count`, a main engine start time and a queue (no shipped
  example sets these times).
- Standalone (and the Dataiku library): single-engine taxi as in the plugin.
  The standalone ran all taxi on all engines and multiplied the whole route
  by `taxi_fuel_ratio`. It now reads `taxi_engine_count` and the three main
  engine start/off times, runs the route segments and the part of a
  departure's queue on the single-engine side of those times on
  `taxi_engine_count` engines with `taxi_fuel_ratio`, and everything else on
  all engines without the ratio; the taxi emission is placed on the route
  segments accordingly. `taxi_fuel_ratio` without a main engine time no longer
  has an effect, as in the plugin. **Results change** for movements with a
  main engine start/off time or a `taxi_fuel_ratio` other than 1 (none in the
  shipped examples); with them, plugin and standalone movement totals now
  agree to 1e-8 or better (they differed by up to 68 %).
- Taxi with BFFM2: an engine without an emission index at the taxi thrust
  stopped the calculation with an error; the movement now gets no taxi
  emissions and the log names the missing index.
- Engine tests with the BFFM2 thrust mode: the meteo row is the one nearest to
  the event midpoint; the plugin always used the last row of the meteo table.
  **Results change** for BFFM2 engine tests when the meteo table has more than
  one row. The standalone looks up the exact midpoint too; it rounded it down
  to the second, which picked the other row at a tie.
- Movements file with a missing, misspelt or unknown header name: rows with
  20 fields are read in the documented column order (with
  `gate_emissions_code` after `apu_code`) instead of being shifted from column
  13 on, and the log names the unknown and missing headers. A header that
  ends with `domestic` (old files) keeps the old order: the 19 legacy columns,
  then `gate_emissions_code` when present. Files with a correct header are
  read as before.
- Movements file without a header line: the first line was taken as the
  header, so the first movement was lost; the file check also left it out of
  the movement count and the study period. A first line that starts with a
  date is now read and checked as a movement, by position, with a warning.
- Calculation settings: choosing a pollutant no longer resets **Method** from
  BFFM2 to bymode; after a pollutant without BFFM2, selecting CO, HC or NOx
  brings BFFM2 back. Loading a configuration replaces that remembered choice.
- Standalone and CAEP14 reference: the meteo row of a movement is the one
  nearest to the start of its hourly period, and the LTO ceiling is 914.4 m
  when the row has no mixing height. This matches the plugin for a study
  with hourly periods: the standalone and the reference always use hourly
  periods starting on the hour, while the plugin uses the study's time
  interval. They took the latest row at or before the runway time and fell
  back to the study's vertical limit. Results change only with missing or
  off-hour meteo rows, movements before the first meteo row, or an empty
  mixing height with a study vertical limit other than 914.4 m.
- Standalone: BFFM2 segments that fall back (ADS-B fuel flow above the
  plausibility ceiling, or no power and no fuel flow) are reported with one
  warning per movement, as in the plugin.
- `python -m austal_prep` reads `source_aggregation`, `source_offset_cells`
  and `max_receptors` from config.json; the defaults always applied.
- Gate emissions: the log warning for an aircraft group matched to a near
  gate profile group named the two groups the wrong way round.
- Movements calculated together: the flight emissions are calculated once
  per group of movements with the same engine, profile, runway and taxi
  route, the taxi emissions once per group with the same engine, route and
  taxi settings, and the gate emissions once per gate, aircraft group and
  direction. Each group used the aircraft, the `tow_ratio` or the
  `gate_emissions_code` of its first movement. The aircraft type and
  `tow_ratio` are now part of the flight key, the aircraft type of the taxi
  key and `gate_emissions_code` of the gate key. **Results change** for a
  movement whose aircraft type shares an engine and a profile with another
  type of a different engine count in the same hour (in the default data
  86 engine and profile pairs are shared by types with different engine
  counts, for example A4 with one engine and A6 with two on `07P05GE220`
  and `JET-MEDIUM-D-1`), for movements with different
  `tow_ratio` with the NOx correction, and for movements with different
  `gate_emissions_code` at one gate.
- Movements calculated together, tracks: the flight key did not hold the
  movement's track (`track_id`, `shapes_tracks`) or its runway direction,
  both of which shape the trajectory at the runway, so a movement flown
  along a track took the trajectory of a group member without one (or the
  reverse). Both are now part of the key. **Results change** for studies
  with tracks: on the training study, an A20N departure along a turning
  track next to one without got 4.18 kg NOx (`bymode`) instead of its own
  4.32 kg. The standalone does not follow tracks (see its README,
  Limitations).
- BFFM2: a profile point with no power setting and a zero or negative fuel
  flow stopped the whole calculation (TypeError); the segment now takes the
  bymode index, as a point with neither value.
- BFFM2 taxi: an `engine_thrust_level_for_taxiing` outside the range of the
  twin-quadratic fit (for example 7 given for 7 %) stopped the whole
  calculation; the taxi now takes the TX mode values, with an error in the
  log.
- NOx correction: a `tow_ratio` of 0, a negative value or NaN is replaced by
  1 with a warning, in the plugin and the standalone; 0 made the plugin's
  correction factor negative (NOx −2.36 kg for a departure of the training
  study). The standalone already used 1 for 0 and negative values, without a
  warning, and gave NaN NOx for NaN.
- Standalone and CAEP14 reference aligned with the plugin on edge cases that
  the shipped fixtures do not reach: BFFM2 taxi at the movement's
  `engine_thrust_level_for_taxiing` (they used the idle fuel flow for any
  thrust), with the plugin's fallback for a thrust outside the fit; a flight
  segment with a power setting above 1.05 or below 0 and no supplied fuel
  flow takes the bymode index (the standalone kept the BFFM2 index, the
  reference extrapolated the fit and had no 1.0 to 1.05 clamp); a supplied
  fuel flow of 0 or below counts as none; a NaN `tow_ratio` counts as 1 in
  the standalone NOx correction.
- BFFM2: the log message for a power setting outside the twin-quadratic range
  said "falling back to mode-anchor EI"; the segment takes the bymode index,
  and the message now says so. The fit's own error said "between 0.07 and
  1.0", though 0 to 0.07 is accepted (extrapolated from the idle point); it
  now says "between 0 and 1.0".
- Taxiway Routes Editor: the log warning "No routes defined" was written
  whenever the route list was refreshed without selecting a route, also when
  the study has routes; it is now written only when the study has none.

### Changed

- Reference data, `default_airports` (airport list of the ICAO lookup in the
  study setup): 5,035 airports instead of 5,060. 25 airports removed; 6 change
  their ICAO code, with the same name and position (SLCH to SLHI, SVAJ to SVNJ,
  VAHB to VOHB, WAJW to WAVV, WAMP to WAFP, WRKO to WATO); 55 elevations
  updated. Other rows unchanged. The table is not used by the emission
  calculation; new studies get it from the project template, and an existing
  study gets it with `scripts/migrate_alaqs.py --refresh-reference-data` (the
  table is in the default refresh set).
- Study setup and calculation settings: the **Vertical Limit** fields are
  greyed out with a tooltip: they have no effect (the LTO ceiling is the hourly
  mixing height, or 914.4 m).
- Gate emissions: aircraft of the group PROPELLER get no GSE or GPU emissions
  by design; this is now explicit in the code and the documentation (no change
  in results).
- Documentation reorganised by reader (`documents/user`, `methods`,
  `validation`, `developer`), one page per topic, with an index, a glossary,
  input formats, troubleshooting, and a searchable site
  (`tools/docs_site/mkdocs.yml`); statements that disagreed with the code are
  corrected. `tools/check_doc_links.py` and `.github/workflows/docs.yaml` check
  the links on each pull request.
- Documentation site published on GitHub Pages
  (https://eurocontrol-asu.github.io/open_alaqs/), one version per release
  (`/<version>/`, and `/latest/` for the newest), built by
  `.github/workflows/docs.yaml` on each `v*` tag or when started by hand.
- Toolbar: new **Open ALAQS documentation** button, and the About dialog links
  to the documentation; both open the site version of the installed plugin
  (`/latest/` for a development version). The `homepage` in `metadata.txt`
  stays the EUROCONTROL page.
- Dialog and form screenshots of the documentation retaken from the current
  forms with `tools/docs_site/make_screenshots.py`.
- Aircraft emissions: a worked example runs one approach segment through
  bymode and the two BFFM2 fuel-flow sources, step by step
  (`documents/methods/AIRCRAFT_EMISSIONS.md`).
- Training course slides (March 2026): an errata page lists where they differ
  from 5.4.1 (`documents/user/TRAINING_COURSE_ERRATA.md`).
- Aircraft emissions documentation: where OpenALAQS differs from the published
  SAE methods, and by how much: the CO and HC curve between approach and
  climb-out (CAEP/14 rule, not SAE AIR 5715), no extrapolation below idle, the
  unscaled `mode_anchor` fuel flow (SAE AIR6183), the static conditions of the
  delta sqrt(theta) fuel scaling, the single NOx P3T3 exponent, and the taxi
  fuel flow (SAE AIR8035). The references to a "Doc 9889 Appendix 2"
  fuel-flow correction are replaced by SAE AIR 5715 (no change in results).
- External links updated (ICAO Doc 9889, FOCA engine emissions, COPERT,
  QGIS installer).

### Removed

- `scripts/update-strings.sh` and `scripts/compile-strings.sh`: translation
  helpers for an `i18n/` folder removed in 2021; the plugin has no
  translations.
- `scripts/run-env-linux.sh`: QGIS 2 environment helper.
- `documents/developer/design/FUEL_FLOW_OPTIONS.md`: design note based on
  non-public study material. What is implemented (the `δ √θ` fuel-flow
  scaling) is described in `documents/methods/AIRCRAFT_EMISSIONS.md`; the
  options not implemented are no longer documented.

### Tests

- Regression tests for each fix above, and
  `test_emission_calculation` passes on QGIS 3.34 (the minimum version), where
  QGIS's own unordered layer comparison mis-pairs the fields.

## [5.4.1] - 2026-10-24

Upgrading a 5.4.0 study: see
[Upgrading from 5.4.0](documents/user/UPGRADING.md#upgrading-from-540) in the
User Guide. Every BFFM2 inventory changes and should be recalculated; `bymode`
inventories change only in the PM10 of segments above 3,000 ft (MEEM V1).
No option gives 5.4.0 BFFM2 results back: `ground_held` restores the 5.4.0
ambient conditions only, the fuel-flow fix has no switch.

BFFM2 trajectory fuel flow and ambient conditions aloft. **Results change**
for the BFFM2 methods. The fuel-flow fix (Fixed) changes `bffm2_traj` with ANP
profiles (the fuel flow from the thrust share), the BFFM2 taxi fuel flow
(`bffm2_traj` and `bffm2_anchor`) and BFFM2 engine tests in every study whose
meteo is not ISA, and `bffm2_traj` in flight also at ISA (the `e^(-0.2 M^2)`
term goes: +3 % at Mach 0.4). The atmosphere aloft (Changed) changes the BFFM2
indices of flight segments, the `bffm2_traj` fuel flow, the BFFM2 taxi and
engine tests (station pressure) and, for every method including `bymode`, the
MEEM V1 nvPM of segments above 3,000 ft (local T and p). `bymode` fuel, NOx,
CO and HC are unchanged. Combined, on the example inventory
(`example/training`, 13 movements): `bffm2_traj` NOx -11.3 %, CO2 -5.3 %,
CO -1.7 %; `bffm2_anchor` NOx +0.3 %, CO -2.9 %, HC -4.9 %; `bymode` PM10
-0.01 %. Warm or windy studies should expect BFFM2 NOx changes above 10 %.

### Fixed

- `scripts/migrate_alaqs.py`: a 5.3.x study that had been edited in QGIS kept
  integer or text fields after the migration. QGIS writes per-column layer
  statistics (`geometry_columns_field_infos`) each time a layer is edited and,
  when they exist, types the fields from them rather than from the declared
  column types; the script rebuilt the `shapes_*` tables with `REAL` columns
  but left those rows, so the forms still refused a decimal with "Upgrade the
  study with scripts/migrate_alaqs.py" and the study still logged the
  unmigrated warning when opened. The rows of a rebuilt table are now
  removed, and a study retyped by the 5.4.0 script gets a `~ STATISTICS`
  plan step that removes them (run the script again). QGIS then types `REAL`
  as Double on 3.34 and 3.44 and recomputes the statistics on its next edit;
  the layer's extent and row count are kept (`tests/test_migrate_layer_statistics.py`).
  The bundled example and test studies carry no such rows, which is why the
  5.4.0 tests did not see it.
- The fuel flow read on the ICAO curve at the thrust share is scaled to
  ambient with `delta * sqrt(theta)`, the corrected-parameter scaling of
  gas-turbine performance (the corrected fuel flow, fuel flow /
  (delta sqrt(theta)), a function of the corrected thrust, thrust / delta, and
  Mach), in the plugin (`Engine.getEmissionIndexByEngineState`) and the
  standalone (`compute_aircraft`, taxi, `compute_engine_test`). It was
  `delta / theta^3.8 / exp(0.2 M^2)`, the inverse of the BFFM2 conversion of a
  known fuel flow to reference conditions (SAE AIR5715), which is an
  emission-index step, not a fuel-flow model: the fuel flow fell with rising
  temperature (-12 % at 25 C, where the scaling gives +1.7 %). The emission
  indices are the standard BFFM2 lookup at the new ambient fuel flow, as for
  a supplied (ADS-B / CUSTOM) fuel flow. Training fixture (280.5-295 K, 99 400 Pa), fix alone:
  `bffm2_traj` CO2 -2.5 %, NOx -6.6 %; `bffm2_anchor` (taxi) CO2 -0.7 %,
  NOx -0.3 %, CO -2.9 %, HC -4.1 %. The CAEP/14 BFFM2 reference cases (index step) are
  unchanged; the CAEP14 reference implementation, the pinned plugin outputs
  and the training validation workbooks are updated. In the standalone
  `austal` pipeline (and the Dataiku recipe) engine tests are computed with
  the ICAO mode values ("snap") as in 5.4.0, so neither this fix nor the
  atmosphere option reaches them there; it applies to engine tests in the
  plugin and to direct calls of `compute_engine_test_for_period` with a
  database connection.

### Changed

- AUSTAL site parameters: one default for the plugin's AUSTAL output module,
  the standalone (`aircraft` and `austal` subcommands), `austal_prep` and the
  Dataiku recipe (`open_alaqs/core/tools/surface_layer_atmosphere.site_parameters`):
  z0 0.1 m, the TA Luft (2021, Anhang 2) roughness length of airports;
  d0 6 z0 (0.6 m); ha 10 m + d0 (10.6 m), AUSTAL's own defaults. d0 and ha are
  derived from z0 whenever they are left empty (None, "", `null`; 0 in the
  plugin's spin boxes, which cannot be empty), so changing z0 alone keeps the
  three consistent. They were 0.2 / 1.2 / 11.2 m in the plugin (three
  independent fields) and 0.3 m / 4 z0 / 11.2 m in the standalone `austal`
  pipeline and `austal_prep`. **Results change** for the AUSTAL concentrations
  of studies that keep the defaults (dilution: AUSTAL derives its wind and
  turbulence profiles from z0, d0, ha and the hourly wind); studies with
  explicit values are unchanged. Emissions change only with the
  `surface_layer` atmosphere (not the default): on `training_v3`,
  `bffm2_traj` NOx -0.015 % against the old plugin defaults and -0.024 %
  against the old standalone defaults (CO2 -0.004 % / -0.007 %). How to
  choose the three values from the land cover (CORINE, TA Luft classes) and
  the anemometer site: user guide, "Roughness length, displacement height and
  anemometer height". The METAR converter still assigns the Obukhov length
  independently of z0 (a known limitation; a separate, later change).
- Ambient conditions aloft (`atmosphere_model`; `documents/ATMOSPHERE_ALOFT.md`,
  `open_alaqs/core/tools/surface_layer_atmosphere.py`). The temperature,
  pressure and humidity of each flight segment are those at its start height,
  carried up from the hourly meteo row; until 5.4.0 the row was used at every
  height, with its sea-level pressure (QNH) as the ambient pressure.
  - `standard_lapse` (default): the station pressure from QNH and the airport
    elevation and the 2 m temperature, carried up with the ISA lapse rate and
    the hydrostatic law; humidity ratio of the ground air kept.
  - `surface_layer` (option): the boundary-layer temperature profile of
    AUSTAL 3.3 (`BlmTemp`, `TalBlm.c`) from the hour's wind, Obukhov length
    and mixing height, T* from the hour's temperature, without AUSTAL's
    -30/+40 C limits, the stability term up to the mixing height (stable hours:
    at most AUSTAL's stable mixing height, `getHm`; a missing, NaN or
    non-positive mixing height keeps that cap), -8.5 K/km above. The surface
    sensible heat flux implied by the row's wind and Obukhov length is bounded
    at 600 W/m2 (unstable) and 100 W/m2 (stable), OpenALAQS engineering limits:
    above them L is replaced by the value that gives the bounded flux, with a
    warning (the AUSTAL time series keeps the row's L for those hours).
  - `ground_held`: the hourly row at every height, the 5.4.0 ambient
    conditions (the fuel-flow fix still applies).
  - Checked against the De Bilt radiosondes of 2025 (450 soundings; the
    hourly METAR-derived rows of an airport about 50 km away as input; within
    the emission ceiling): T(z) - T(surface)
    bias / RMS for `standard_lapse` -1.3 / 2.9 K at 100 m, +0.3 / 1.4 K at
    300 m, +2.0 / 3.1 K at 900 m; `surface_layer` -1.5 / 2.8, -1.2 / 1.7,
    -2.7 / 3.5 K (too cold, not more accurate). The fuel-flow factor
    delta sqrt(theta) at height is within 0.3 to 0.7 % RMS of the soundings for
    both, against 1.2 % (100 m) to 12.9 % (900 m) for the ground row held.
    `standard_lapse` is therefore the default (an earlier candidate had
    `surface_layer`). In summer the AUSTAL profile is the closer one above
    300 m (July and August, 600 m: 1.5 K RMS against 3.0 K, on 15 soundings);
    see `documents/ATMOSPHERE_ALOFT.md`, section 6.
  - Applies to the Mach number, the `bffm2_traj` fuel flow, the BFFM2 indices
    and the MEEM V1 non-LTO ambient (all methods, `bymode` included; MEEM V1
    then uses the local T and p instead of the method's ISA + delta T, and the
    delta T is not used) of flight segments; the BFFM2 taxi and BFFM2 engine
    tests use the station pressure. The ICCAIA NOx correction keeps the
    hourly row. ISA meteo (standalone `--isa-meteo`, or a period without a
    `tbl_InvMeteo` row) stays ISA at every height.
  - A temperature or sea-level pressure that is not a positive number, a
    profile temperature outside 180 to 340 K, or invalid site parameters
    (z0 <= 0, d0 < 0, ha <= d0) stop the run with an error naming the meteo
    row's date.
  - Limitations: the humidity ratio is kept aloft, so the relative humidity
    passed to BFFM2 can exceed 1 (in a layer that would be saturated, where
    the lapse rate also stays dry or ISA); not validated against measured
    fuel or NOx.
  - Options: GUI "Atmosphere Aloft"; standalone `--atmosphere-model`, `--z0`,
    `--d0`, `--ha` (`aircraft` and `austal` subcommands; `austal` uses one
    setting for the AUSTAL config and the emissions; both default to the
    shared site parameters above, z0 0.1 m, d0 6 z0, ha 10 m + d0; the site
    parameters matter for `surface_layer` only);
    headless runner (`scripts/emissions_austal`) keys `atmosphere_model`,
    `atmosphere_z0_m`, `atmosphere_d0_m`, `atmosphere_ha_m`, `bffm2_ff_source`;
    Dataiku recipe-config keys `atmosphere_model`,
    `z0`, `d0`, `ha`.
  - Training fixture (`training_v3`, MixingHeight 914.4 m), `standard_lapse`
    against the ground row: `bffm2_traj` CO2 -1.4 %, NOx -2.9 %, CO +1.0 %;
    `bffm2_anchor` NOx +1.2 % (per movement: `bffm2_traj` NOx down to -4.2 %,
    `bffm2_anchor` up to +4.3 %). The two BFFM2
    methods can move in opposite directions: `bffm2_anchor` keeps the ICAO
    anchor fuel flow and converts it to reference conditions with theta^3.8,
    so on a steep NOx curve colder air lowers the index more than the ambient
    factor raises it (with `surface_layer`, which is colder, `bffm2_anchor`
    NOx is -1.0 %). `bymode` totals unchanged on that fixture (no segment
    above 3,000 ft). Plugin, standalone and CAEP14 reference agree; the
    `surface_layer` formulas agree with AUSTAL's C code to 7e-5 K
    (`tests/test_surface_layer_atmosphere.py`; bounds and degenerate inputs in
    `tests/test_atmosphere_review_541.py`).

## [5.4.0] - 2026-10-22

Upgrading a 5.3.x study: see
[Upgrading from 5.3.x](documents/user/UPGRADING.md#upgrading-from-53x) in the
User Guide: which results change for which studies, and how to bring a
study's own engine, aircraft and profile tables up to date (a project
`.alaqs` keeps its own copies, which are copied into every new inventory).

Runway placement of flight profiles. **Results change** for every study with
ANP arrivals or block and runway times on arrivals: emissions move along the
runway, arrival rollouts that ran past their exit are shorter, and arrival
taxi times lose the landing roll. Plugin and standalone share the rules
(`open_alaqs/core/tools/runway_placement.py`).

### Changed

- `default_aircraft_engine_ei`: the 32 FOCA engines (P001 to P004, P011,
  P111, P121, P131, PF01 to PF14, B601 to B603, B004, B134, T601 to T603,
  T717, T790) come from ACT_PRF 2.6.3 (CAEP14 FOCA, 2026-10-09), `source`
  "ACT_PRF 2.6.3 (CAEP14 FOCA 2026-10-09)": fuel, gases, `pm10_ei` and
  `pm10_nonvol` unchanged; `nvpm_number_ei` within 0.42 % (3 significant
  digits in the file); B004 and B134 get the file's sulphate (0.04896 g/kg)
  and organic vPM, which were 0 (`pm10_sul_kg` and `pm10_organic_kg` output
  columns); for B601, B602 and B603 the file's parts do not sum to its
  PMtotal (0.84 to 1.60 times, by mode), and they take the parts with
  `pm10_ei` (and `p1_ei`, `p2_ei`) = nvPM + volatile + sulphate (B601
  approach 0.24 to 0.385 g/kg, taxi 0.23 to 0.294; B602 taxi 0.35 to
  0.295). For the other FOCA engines `pm10_ei` is the FOCA total (the file
  has no parts for the pistons and turboprops). No bundled movement uses them,
  so no pinned output changes. In the CSV and the bundled `.alaqs` files
  (the old test fixtures `tests/data/generic/generic_out.alaqs` and
  `gse_application/tests/example_db.alaqs` have no FOCA rows).
  **Results change** for movements with B601, B602 or B603 (PM10; the
  default engine of 49 aircraft types, among them C25B, C56X and E55P)
  and with B004 or B134 (`pm10_sul_kg`, `pm10_organic_kg`), in a study
  whose engine table is refreshed (an existing study keeps its own copy).
- `default_aircraft_engine_ei`: the FOCA turboprops T601, T602, T603, T717
  and T790 had `fuel_type` AvGas; they are now Jet Fuel, so `sox_ei`
  0.75834 g/kg instead of 0.2 (no turboprop of the table is AvGas any
  more). In the CSV and the bundled `.alaqs` files (not in
  `generic_out.alaqs` and `example_db.alaqs`, which have no FOCA rows); no
  bundled movement uses them. **Results change** (SOx) for movements with
  these engines (the default engine of 30 aircraft types), in a study
  whose engine table is refreshed.
- Training example ADS-B tracks (`example/training/training_ads_b_data.csv`
  and its copy in `validation/data/source_csvs`, the CUSTOM profiles of
  `training_out.alaqs` and `training_v3*.alaqs`): `fuel_flow` was 0.083 to
  0.119 kg/s for PHBBA at power 0.40 to 0.92, below the A20N's idle; it is
  now 2 × the ICAO fuel flow of 01P20CM128 interpolated at the row's
  `power_setting` (0.65 to 1.57 kg/s; PHRTM, unused, the same curve with
  its power raised to idle, 0.18 to 0.21 kg/s). **Example results change**
  for `bffm2_traj` only, movement 11: NOx 0.244 to 1.504 kg (13 movements
  17.461 to 18.721 kg), `training_v3` 15.2745 to 16.8743 kg; pinned
  `bffm2_traj` CSV and both validation workbooks regenerated.
- ANP arrivals touch down at the landing threshold plus the runway's
  Touchdown Offset for that end, else the profile's own distance from its
  50 ft (15.24 m) threshold crossing (Doc 29 approach profiles have x = 0 at
  the touchdown). They were placed with the touchdown on the taxi route's
  runway exit, which put approaches 60 to 90 m too high at a 2.2 km runway
  and rollouts past the runway end.
- The arrival rollout ends at the taxi route's exit when the exit comes
  first: the first crossing past the touchdown at or below 50 kt (ICAO Doc
  9157 Part 2, rapid-exit reference speed), else the first past the
  touchdown. An exit past the rollout end leaves a runway stretch that is
  taxied (all engines; 2 L / (v_end + v_x), v_x = min(v_end, 18 kt)); it
  shares the movement's taxi time with the route, queuing shrinks first.
- Arrival runway time is the touchdown (A-CDM ALDT): the profile's landing
  roll is taken out of block time minus runway time. Departure runway time
  is the start of the take-off roll (unchanged).
- ANP departures brake-release where the taxi route last meets the runway
  (line-up point), not at the centroid of the route/runway overlap; a route
  that backtracks along the runway lines up where it leaves it.
- Taxi routes are read in the direction of travel whatever the listing order
  of their taxiways (turned by the stand).
- ADS-B (CUSTOM) profiles and tracks are placed as before.
- The plugin's runway trajectory cache moves to
  `cache_runway_trajectories_v5`; older cache tables are no longer read.
- MEEM V2 is implemented in `meem_v2.py` but not used; its
  adoption is to be decided. The emission calculation runs MEEM V1 for any
  `meem_version` value and logs a warning when another one is requested
  (`MovementSourceModule`).
- UI field names harmonised: one name per field in the forms, the attribute
  table and the documentation, Title Case with units as "Name [unit]" (for
  example **Touchdown Offset, Runway 1 [m]**, **Vehicles per Year** for
  parkings and roadways, **Runway Direction** and **Operation Type** for
  tracks, **Hourly Profile**, **Heat Flux [MW]**). The names are set as
  attribute-table aliases from the new per-layer `fields` map in
  `alaqs_config.py`, applied each time a study opens
  (`openalaqsuitoolkit.apply_layer_field_config`); database column names
  are unchanged. New features get defaults (heights and touchdown offsets
  0, profiles `default`, gate type PIER, in study 1); the attribute table
  hides the OID column and lists **In Study** last, as a check box ("1" /
  "0") on parkings, roadways, point sources and area sources, and hidden on
  the layers that do not use it (runways, taxiways, gates, tracks,
  buildings). OID and **Heat Flux [MW]** are read-only; the taxiway `time`
  column, which no calculation reads, is hidden and not in the form; the
  emission factors filled in by Recalculate and **Method** are no longer
  editable in the forms. **Activity Unit** (point sources) is
  filled in from the selected Type and can be overridden per source; an
  existing source keeps its stored unit. Validation messages
  of the parking and roadway forms use the field names. Typos fixed
  ("Buiding", "Mw", the building name tooltip).

### Added

- `default_aircraft_engine_ei`: 28 ACT_PRF engines that were missing and
  have no twin in the table (08P28CM141 to 08P28CM156, 08P28RR154 to
  08P28RR163, EEA-J9, EEA-J10; 112 rows, composed as the other ACT_PRF
  rows, OPR and 5th nvPM point from ACT_PRF), so 1065 engines; with them
  890 jet engines carry an OPR. EEA-J9 has no PM data in ACT_PRF (all PM
  values 0 there) and is kept as in the source: its PM10, nvPM and
  sulphate PM are 0, so a study that uses it reports no PM for it (no
  default aircraft uses it). The other 48 ACT_PRF engines missing from
  the table duplicate rows under other ids (FOCA-n, EEA-*, 01P21RR124) or,
  for EEA-J6, differ from 1RR016 only by a zero nvPM, and are not added.
  EEA-J10 (ACT_PRF "E190-A") is selectable for the E190; the E190's
  default engine in `default_aircraft` stays 11GE144 (EEDB CF34-10E, as in
  5.3.6), in the CSV, the templates and every bundled study.
- CAEP14 validation: the BFFM2 index step is pinned to two CAEP/14 BFFM2
  reference cases, non-LTO lean burn and LTO
  (`validation/tests/test_caep14_bffm2_reference_case.py`).
- CAEP14 reference tool: helicopter active mode cut at the mixing height
  and the grid on the FOCA flight path, as the plugin and the standalone do
  since 5.3.2 (`validation/tests/test_helicopter_caep14_reference.py`).
- CAEP14 validation: pinned plugin outputs re-exported from the plugin of
  this version, headlessly (`validation/tools/regenerate_plugin_csvs.py`:
  the four method targets, the stationary sources); plugin = reference =
  standalone on 15 of 15 training movements for the three methods and for
  bymode with the NOx correction, study meteo applied
  (`validation/tests/test_plugin_csv_vs_reference.py`). The validation
  workbooks `validation/data/training_validation_reference.xlsx` and
  `example/training/training_validation_reference.xlsx` are rebuilt from
  them by the new `regenerate_training_validation_xlsx.py` (plugin beside
  reference per movement, hourly plugin emissions, helicopters);
  `compare_inventory_to_reference.py` reads it from its new location and no
  longer carries hard-coded helicopter values. See
  `validation/tools/CAEP14_VALIDATION.md`, "October 2026".
- `documents/FUEL_FLOW_OPTIONS.md`: what an ADS-B comparison showed about the
  fuel-flow step of the BFFM2 trajectory method, and proposed changes, none
  implemented in this release (speed correction and similarity scaling of
  the ICAO-curve fuel flow, reduced take-off thrust, runway rule and
  plausibility floor for supplied fuel flows, fuel-flow source switch).
- Runway: Touchdown Offset per end (`touchdown` for the first-named end, new
  `touchdown_2` for the other; each independent, empty or 0 = the
  profile's own touchdown distance). Studies without the column still load
  (their second end uses the profile's own distance); `scripts/migrate_alaqs.py`
  adds it empty. The `touchdown` value was stored but not used before this
  release: check it in existing studies, since a non-zero value now moves
  every ANP arrival landing on the first-named end; for the same touchdown
  on both ends, enter it in `touchdown_2` too. The bundled studies carry
  250 m on both ends.
- Standalone: route and profile check report (`runway_checks`,
  `emissions_folder/runway_checks.csv`): exit before the touchdown, exit
  above 50 kt, exit after the rollout end, rollout or lift-off past the
  runway end, intersection line-up, ADS-B start of roll or exit away from
  the route, each with the input change that fixes it. Never blocks the
  run. The plugin logs the exit findings.
- ADS-B import: one warning per flight whose `fuel_flow` points are below
  the ICAO idle fuel flow of its engine (aircraft total), with the number
  of points; the values are imported unchanged.
- OSM import: a log line with the number of buildings added and where
  their heights come from (OSM `height` column, else the layer default,
  0 m; with the bundled `osmconf.ini` the tag is not a column, so 0 m).
- `rebuild_training_example_inventory.py`: `--input-dir` and `--end`
  (defaults: `example/training`, `2025-12-03 09:00:00`).
- OSM import: one warning listing the imported gate names already in the
  Gates layer or repeated in the import; the features are kept as
  imported. With a duplicate name the movements use one of the gates only.
- Gates: the gate form colours the name when another gate has the same
  name, with a tooltip saying why; advisory only (OK and the saved values
  are unchanged).

### Fixed

- Standalone `austal` receptor clipping (since 5.3.6): receptors were
  clipped to 75 x 250 m around the grid reference whatever the study grid
  (`--grid-size`/`--grid-step` defaults), so receptors inside a larger
  AUSTAL grid were dropped (training example: grid 100 x 100 x 20 cells of
  250 x 250 x 50 m, receptors
  9.4 to 12.5 km out); every run also printed a "grid_size / grid_step_m
  ignored" warning. Receptors are now clipped to the study grid
  (`grid_3d_definition`, as the AUSTAL grid); `--grid-size`/`--grid-step`
  (and the recipe keys `grid_size`/`grid_step`, now null in
  `recipe_config.example.json`) only override that square. Bundled outputs
  unchanged. **Results change** for standalone `austal` runs with
  receptors outside that 75 x 250 m square and inside the study grid:
  they are now kept.
- UTM zone and AUSTAL reference point (since 5.3.6): the standalone (`geometry`, both `make_config`,
  `orchestrate`, the CAEP14 reference script) chose the UTM zone by formula, `make_config` always in the
  northern hemisphere and with 32631 when the longitude was 0.0 (`orchestrate --receptor-input` then stopped),
  while the plugin's Grid3D queries the PROJ database; they disagreed in the southern hemisphere and on zone
  boundaries (Sydney 32656 against 32756, lon 0.0 32631 against 32630). All now call one QGIS-free helper,
  `open_alaqs/core/tools/utm.py` `utm_epsg(lat, lon)`, the plugin's query (first result; no Norway 32V or
  Svalbard exceptions, the Grid3D docstring said otherwise); a missing coordinate is checked with `is None`.
  Both `make_config` and `orchestrate` took the AUSTAL config reference from the airport of
  `user_study_setup` while the emission grid is centred on `grid_3d_definition` reference_latitude/longitude,
  so with the two apart aircraft cells were shifted against stationary sources and receptors (1374 m for a
  reference 0.02 deg east of Rotterdam); they now use the grid reference (the airport only when the grid
  definition has none, with a warning). No bundled result changes: the training studies have both points
  equal, in zone 32631 either way. **Results change** for standalone runs (`make_config`, `orchestrate`,
  the CAEP14 reference) in the southern hemisphere, on a UTM zone boundary or at longitude 0.0, and for
  the standalone's AUSTAL inputs of studies whose grid reference differs from the airport position.
- Aircraft SOx was zero: `sox_ei` was 1.0 g/kg in every row of
  `default_aircraft_engine_ei` until the 5.0.0 rebuild, which set it to 0.0
  without a note. SOx (as SO2) now comes from the fuel sulphur,
  1000 × FSC × (1 − ε) × 64/32 (`open_alaqs/core/tools/fuel_sulphur.py`):
  0.758 g/kg for jet fuel (FSC 0.000383, ε 0.01, the ICAO vPM
  parameterisation example;
  the stored `pm10_sul` stays at the FOA3 value, FSC 680 ppm) and 0.2 g/kg
  for AvGas (FSC 0.01 %, no sulphate),
  by the row's `fuel_type`. The shipped table and the bundled `.alaqs`
  files carry these values, except the old test fixtures
  `tests/data/generic/generic_out.alaqs` and
  `gse_application/tests/example_db.alaqs`, whose AEM-era rows keep
  `sox_ei` 1.0 (only their 112 rows of the 28 added engines have 0.75834;
  the tests that read them do not check SOx); a 0 or empty `sox_ei` in an existing study is
  replaced by the fuel's value at run time. Helicopters (FOCA gives no
  SOx) get mode fuel × the value (PISTON: AvGas). Plugin, standalone and
  CAEP14 reference alike; the plugin/reference gate now compares SOx.
  APU and GSE keep their own tables. **Results change**: aircraft SOx
  goes from 0 to 0.758 g per kg of jet fuel (training example:
  1.849 kg for the 13 movements, `bymode`). Docs: `pm10_sul` corresponds
  to FSC 680 ppm with SO4/S = 96/32 (the docs said 667 ppm).
- MEEM V1 nvPM now follows the MEEM V1 method (ICAO CAEP/13-MDG) and
  reaches the output. Its result went to `nvpm_g_kg` /
  `nvpm_number_kg`, which no output column reads, and it interpolated
  log-log at the segment's ANP power setting below 3000 ft, used the
  ground ambient and a pressure-ratio thrust mapping above it, and a T3
  ratio as enrichment factor. Now (`open_alaqs/core/tools/meem_v1.py`,
  `Engine.getEmissionIndexByModeWithMEEM`): at or below 3000 ft (914.4 m)
  above the aerodrome (segment start height, the ICAO LTO cycle) the nvPM
  EI is the certification value of the mode, unchanged; above, the MEEM V1
  chain (ISA at the segment altitude above MSL, i.e. start height plus
  airport elevation, Mach from the segment TAS, phase "CLIMB TO
  CRUISE" for departures and "DESCENT TO APPROACH" for arrivals, P3/T3,
  ground-reference thrust from T3, linear interpolation of the EEDB nvPM
  points, × (P3/P3_GR)^1.35 × 1.1^2.5). The mass EI replaces
  `pm10_nonvol` and `pm10`, `p1`, `p2` move by the same amount, so
  pm10 = nonvol + sul + organic still holds; nothing else changes. OPR is
  `press_ratio`, 30 when empty (the EEDB has no value for this case);
  the climb pressure coefficient uses a default cruise altitude of
  38000 ft. The implementation matches a MEEM V1 reference example
  (0.944536653843135 mg/kg, 2.58597485320693e13 #/kg) and seven further
  reference cases to 1e-15 (`tests/test_meem_v1.py`).
  The standalone (shared module) and the CAEP14 reference (its own copy
  of the formulas) do the same (`validation/tests/test_meem_v1_reference.py`).
  **Results change** only for segments more than 3000 ft above the
  aerodrome, i.e. in hours whose mixing height (height above the airport,
  like the segment heights) is above 3000 ft (914.4 m).
  Training example (`example/training`, 1500 m on 2 December): the two
  departures of 2 December, one segment each (start 1285 m and 1251 m above
  the airport, 1280 m and 1246 m above MSL, CL): nvPM EI 1.235 to 1.524 mg/kg (A20N, id 6) and 53.30 to
  66.64 mg/kg (E190, id 8); `bymode` pm10_nonvol +1.24 % and +1.69 %, pm10
  +0.031 % and +0.81 %; 13-movement totals pm10_nonvol 31.456 to 31.724 g
  (+0.85 %), pm10 321.741 to 322.010 g (+0.084 %) (BFFM2 trajectory: +0.76 %
  and +0.060 %). `training_v3`, AIRPORT_A and ANP references: no change
  (no segment above 3000 ft).
- `nvpm_number_ei` of `default_aircraft_engine_ei` held the ACT_PRF
  nvPM number rate of the mode (#/s) while the code
  reads it as #/kg; it is now #/kg (ACT_PRF rate / fuel flow, equal to the
  EEDB v31 nvPM number EI in #/kg; for the FOCA piston and ECTL engines,
  which are in neither, the stored value / fuel flow). In the shipped table
  and the bundled `.alaqs` files. No output column carries nvPM number, so
  no output changes; the MEEM V1 number EI and the 5th number point now
  have consistent units (training example nvPM number, bymode, computed
  internally: 2.01e17 to 4.61e17).
- `default_aircraft_engine_ei`: 1ZM001 (D-36) TX had fuel flow 0 and all
  EIs 0 (EEDB v31 FF_ID is 0); it now has the ACT_PRF idle values (fuel
  0.092 kg/s, NOx 5.5, CO 20.7, HC 5.4 g/kg, nvPM 0.0767 g/kg,
  3.87e15 #/kg), composed as the engine's other modes. **Results change**
  for the taxi of movements with 1ZM001 (the default engine of A124,
  A225, A743, AN72 and YK42), in a study whose engine table is
  refreshed.
- MEEM V1 inputs: `press_ratio` and the 5th nvPM point
  (`meem_nvpm_m_i_f00_avg`, `meem_nvpm_n_i_f00_avg`, `nvpm_m_max_mgkg`,
  `nvpm_n_max_nkg`) were empty in every row; they now come from ICAO
  EEDB v31, ACT_PRF for engines not in it:
  OPR for 863 jet engines at this step, 5th point for the 51 EEDB 5-point
  engines; with the ACT_PRF engines (see Added) the table now
  has an OPR for 890 jet engines (the others keep 30) and a 5th point for
  77 engines (mass) and 75 (number). The bundled `.alaqs` files get the
  columns where they lacked them. **Results change** for segments more
  than 3000 ft above the aerodrome (hours whose mixing height is above
  914.4 m), in a study whose engine table is refreshed (a 5.3.x engine
  table has no `press_ratio`, so MEEM V1 uses OPR 30).
- MEEM V1 LTO / non-LTO cut: at 3000 ft (914.4 m) above the aerodrome
  (ICAO LTO cycle) in the plugin (`Engine._meem_v1`, new
  `airport_elevation_m` argument of `getEmissionIndexByModeWithMEEM`), the
  standalone (`compute_aircraft._meem_v1_segment_ei`) and the CAEP14
  reference (`_meem_non_lto`); a development build compared the altitude
  above MSL, so at an airport above 914 m every segment, the take-off roll
  included, went through the non-LTO chain (01P20CM128 approach at 1655 m:
  nvPM 1.189 instead of the certified 2.989 mg/kg). The airport elevation
  still sets the ISA altitude of the chain. Bundled studies (about −5 m):
  no pinned output changes.
- MEEM V1 above 3000 ft used ISA; it now uses ISA + ΔT, ΔT the
  temperature of the movement's meteo period (the one BFFM2 uses) minus
  ISA at the airport elevation (288.15 K − 0.0065 K/m × elevation),
  constant aloft (the temperature offset at 0 ft MSL). Without
  meteo the temperature is ISA sea level (288.15 K), so ΔT = 0.0065 K/m ×
  elevation (10.76 K at 1655 m), 0 only at sea level. Plugin
  (`Engine.getEmissionIndexByModeWithMEEM(delta_t=...)`), standalone and
  CAEP14 reference alike; checked against two more MEEM V1 reference
  cases. **Results change** above
  3000 ft only. Training example (283 K at −5 m, ΔT −5.18 K, with the OPR
  above): `bymode` pm10_nonvol id 6 +0.86 %, id 8 −0.20 %, 13-movement
  totals pm10_nonvol 31.724 to 31.695 g (−0.09 %), pm10 322.010 to
  321.981 g (−0.009 %); BFFM2 trajectory pm10 291.630 to 291.611 g. The
  OPR alone moves pm10 by less than 1e-5. `training_v3`: no change.
- Plugin: the ICCAIA NOx ambient correction (bymode, "Apply NOx
  corrections") was applied to every flight segment, approach included;
  it is defined for take-off and climb-out, which is what its module and
  the standalone do. Now gated on the segment mode
  (`MovementEmissionCalculator.NOX_CORRECTION_MODES`). **Results change**
  for arrivals with the correction on: their NOx is no longer scaled by the
  correction factor (1 to 6 % higher than before on the training fixture's
  days); departures unchanged.
- ADS-B import: with heights taken above the airport elevation (5.3.4), a
  take-off roll reported a fraction of an altitude step above the field
  (e.g. −15 ft at a −5 m field, +0.43 m) became climb-out (`CL`). The run of
  points within half an ADS-B altitude step (12.5 ft) of the field
  elevation at the start of a departure, or the end of an arrival, is now
  the ground: height 0, mode `TO` for departures
  (`ads_b._snap_ground_heights`, `tests/test_adsb_airport_elevation.py`).
  **Results change** only in the vertical position of those points for
  ADS-B tracks imported at airports with a non-zero elevation; re-import to
  apply.
- `scripts/migrate_alaqs.py --refresh-include-user-extensible` stopped with
  "CSVs missing" (it listed `default_helicopter_engine_ei`, removed in 5.x);
  it now refreshes `default_helicopter` and `default_helicopter_engines`.
- `tests/test_emission_calculation.py` (slow): the vector-layer comparison
  never compared emission values (QGIS `checkLayersEqual(unordered=True)`
  pairs the result's value with the expected layer's skipped `fid`), and
  the four source-type cases selected nothing (class names instead of the
  dialog's module names) and ran on all sources. The test now compares every
  cell's value and fails on an unknown source type; the 16 references are
  regenerated with `tools/test_fixtures/regenerate_emission_calculation_references.py`
  (output grid in UTM since #316, 5.1.0; ANP CO2 and NOx moved with the
  vertical-limit clipping of 5.3.1, ANP HC with release 5.2.0, whose notes
  name the start-emission keying; AIRPORT_A with the runway placement above).
- Example study: movement 11 flew `1677686160_DIETB`, a track carried in
  `training.alaqs`, while `training_ads_b_data.csv` held two other tracks
  that nothing used. Movement 11 now flies `1764584438_PHBBA` from that file
  (as `training_v3.alaqs` does), `DIETB` is removed from `training.alaqs`,
  and `training_out.alaqs` is rebuilt from `training.alaqs` and the CSVs
  with the settings of `documents/TEST_CASE_STUDY.md` (new
  `tools/test_fixtures/rebuild_training_example_inventory.py`). The shipped
  inventory had been made from an older `training.alaqs` (airport at
  51.96 / 4.44 and elevation 0 instead of 51.9574278 / 4.4417028 and −5 m,
  no `custom_hourly` profile) on a 40 x 40 x 20 grid of 10 m layers (200 m
  high); the tutorial's grid is 100 x 100 x 20 cells of 250 x 250 x 50 m. **Example results
  change** (bymode CO2 of the 13 movements, with this release's code: 5291 kg
  on the old inventory, 7703 kg on the rebuilt one, from the airport
  position, the PHBBA track and the tutorial's larger grid);
  `example/training/training_validation_reference.xlsx` is rebuilt.
- Tutorial study `example/training/training.alaqs` migrated to the current
  project schema with `scripts/migrate_alaqs.py` (`engine_test_events`,
  `shapes_area_sources.is_test_site`, and the three named point-source
  profiles the other bundled studies carry), so the "Engine Test Site" flag
  can be set and saved in the tutorial. No other table changes.
- Validation fixtures `training_v3*.alaqs` and `tests/data/AIRPORT_A/AIRPORT_A.alaqs`
  migrated to the current schema (`touchdown_2`, `engine_test_events`,
  `is_test_site`, ...; runway `capacity` dropped) and reference data
  (`scripts/migrate_alaqs.py`, profiles with
  `tools/test_fixtures/regenerate_default_aircraft_profiles.py`, which keeps
  study rows and now lists the three `training_v3` files); PHBBA and PHRTM
  re-imported into `training_v3*.alaqs` with the importer above. The pinned
  plugin outputs reproduce to 2e-14 on the migrated fixture.
- `documents/TEST_CASE_STUDY.md`: airport elevation −5 m (the form converts
  the database's −15 ft), coordinates as populated, the ADS-B import step,
  and the CUSTOM track of movement 11.
- BFFM2 segment Mach: the plugin, the standalone and the CAEP14 reference
  computed `(TAS / a) · √(288.15 / T)`, which is not a Mach number away from
  ISA; they now compute the flight Mach `TAS / a`, as SAE AIR-5715, the CAEP
  validation and `documents/BFFM2_validation/BFFM2.md` do
  (`validation/tests/test_segment_mach.py`). **Results change** slightly
  for `bffm2_anchor` and `bffm2_traj` away from ISA (Mach enters only through
  `exp(0.2 M²)`): on the training fixture's days, at most 0.08 % on NOx
  (`bffm2_anchor`) and 0.02 % on CO2 and NOx (`bffm2_traj`); `bymode`
  unchanged. Pinned plugin outputs and both validation workbooks re-exported.
- Speed of sound for that Mach: `a = √(γ R T)` (γ 1.4, R 287.05287 J/(kg K),
  ICAO Doc 7488), shared by the plugin and the standalone
  (`open_alaqs/core/tools/bffm2.py::speed_of_sound_m_s`) and written out
  independently in the CAEP14 reference, as in the CAEP/14 BFFM2
  formulation. The linear form `331.3 + 0.606 (T − 273.15)` was 0.03 % high at
  ISA and 0.16 % high at 243.6 K and at 307 K. **Results change** below 0.01 %
  for the BFFM2 methods; `bymode` unchanged.
- CAEP14 reference tool (`validation/tools/compute_caep14_reference.py`):
  engines are matched on `engine_name` exactly (or `engine_full_name` for
  rows without a name), as the plugin and the standalone do, instead of
  `engine_full_name LIKE %engine_name%`, which skipped every movement of a
  study whose engine table holds the real designation in `engine_full_name`
  and let short names match several rows; helicopters are the types listed in
  `default_helicopter`, not the movements without a `profile_id`. No change
  on the training fixture; see `CAEP14_VALIDATION.md`.
- Training example (EHRD) taxi routes: the six routes were drawn for runway
  24 but also used by the runway 06 movements, and taxiway V stopped 84 m
  short of the V1/V3/Y junction, so departures lined up 757 to 2116 m along
  the runway and lifted off up to 1.2 km past its end, and two arrival
  routes met the runway only before the touchdown. Taxiways V0 (closing the
  gap) and V1E (V1 to the 06 threshold) added; twelve routes, one per gate,
  operation and runway direction; movements 6, 8 and 13 use the 06 routes.
  The runway checks report no errors or warnings. Example NOx totals
  +0.1 % (`bymode`, `bffm2_anchor`) and +0.2 % (`bffm2_traj`), all from
  movement 13; the `training_v3` validation fixtures got the same routes
  (pinned outputs unchanged, 6e-13). `training_out.alaqs` and the example
  workbook rebuilt.
- Point sources: the **Type** was never saved (the form combo box was
  named `type`, the column is `point_type`).
- Taxiways: the form wrote the text "Calculated" into the DECIMAL `time`
  column; the Time field is removed from the form (the calculation takes
  the time from the taxiway length and speed). The value is cleared (NULL)
  in the bundled studies; it was not read by any calculation.
- Runways: a new runway left at the default selection (01) had no
  **Runway Name** (it was only built when a combo box changed); the form now
  builds it (01/19) when it opens empty.
- Runways: the touchdown offsets are INT columns but the form accepted
  decimals; it now accepts whole metres only.
- Point sources: "1000_m3 (legacy default)" was saved into `activity_unit`
  when the emission factor row has no unit; it is now placeholder text only
  and the field stays empty.
- OSM import: the attribute mappings of buildings, gates and parkings were
  written {ALAQS column: OSM attribute} while the import reads {OSM
  attribute: ALAQS column} (as runways, taxiways and roadways), so gate
  names from the OSM `ref` tag were never imported.
- Forms of existing features showed the first entry of their combo boxes
  instead of the stored value: the profiles (parkings, roadways, point and
  area sources), the point-source **Category** and **Type** and the
  **Gate Type** (shown as "(CARGO)", which blocked OK). The stored values
  are selected now; for point sources without changing the stored
  parameters and emission factors.
- A NULL name, shown by QGIS as "NULL" in a new feature's form, passed the
  validation; an empty or NULL name now blocks OK on every form.
- In Study on parkings, roadways, point sources and area sources: the form
  check box was hidden and disabled, and its form code wrote the flag after
  QGIS had saved, so it had no effect; on the previous version the check box
  also showed a stored 1 unticked and unticking it saved nothing, and a new
  source drawn through the form got a NULL flag (left out of the
  calculation). The check box is now shown under the name and bound to the
  column: it shows the stored value, saves what is set, and is ticked for a
  new source. The attribute table shows the flag as true / false.
  **Results change** for studies with sources created or edited through
  the form in 5.3.x: a source with an empty flag is still left out until
  its box is ticked and saved, and a source unticked in 5.3.x may still be
  in the study; check the flag.
- Area sources: ticking or unticking **Engine Test Site** in the form and
  pressing OK did not change `is_test_site` (written after QGIS had saved,
  like In Study); a stored value was shown correctly. The check box is now
  bound to the column ('1' / '0', '0' for a new source), and the blank
  Units per Year and emission rates are set to 0 when it is ticked, before
  the save (they were also filled after it). The other layers' forms no
  longer carry the ineffective in-study write. **Results change** for
  area sources whose **Engine Test Site** box was ticked or unticked in
  5.3.x: check the flag, which decides whether the source emits its
  rates or its engine-test events.
- Point sources: **Activity Unit** can be edited (per-source override of
  the emission factor row's unit); it is filled in when the **Type** changes
  and an existing source keeps its stored unit.
- Combo boxes of an existing feature (Gate Type, the profiles, the
  point-source Category and Type, the track Runway Direction and Operation
  Type, the roadway Scenario) showed the stored value as "(value)" whenever
  QGIS refreshed the form, for example when editing was toggled in the
  attribute table's form view. These fields now have a value map in the
  field configuration, built when the study opens (fixed lists, the study's
  profiles, stationary categories and types, runway directions, plus any
  value already stored), so QGIS fills the lists, shows the plain value
  and saves the choice; the forms no longer refill or write them. The
  point-source Type list shows the types of the selected category, and a
  type's defaults are only filled in when the user picks a category or
  type.
- The forms' OK button looked enabled while the form was invalid (the
  click was ignored); it is now greyed out until the form is valid, and
  its tooltip names the missing or invalid fields. New features start
  with an empty name instead of "NULL".
- Removed a debug `print` from the track form; the OSM import warning for
  an invalid feature no longer fails on layers without `full_id`.
- `scripts/emissions_austal`: `smooth & shift` spellings reach the module
  as `smooth & shift` (were `smooth_shift`, run without source dynamics)
  and unknown `source_dynamics` values are an error;
  `should_apply_nox_corrections` takes true/false, 1/0, yes/no in any case
  (only `True` enabled it) and errors otherwise; `austal_settings` is read
  as a JSON object (a txt value failed in `dict.update`). **Results
  change** for runs of the script with `smooth & shift` or with
  `should_apply_nox_corrections` given in another spelling than `True`:
  these settings are now applied.
- Standalone `austal --pollutants co2` stopped with `KeyError: 'co2'`; the
  stationary sources now contribute 0 (one info line) and the aircraft CO2
  is written.
- `compute_caep14_reference.py` puts the repository root
  (`parents[3]`, was `parents[1]`) on `sys.path`, so it runs from any
  working directory.
- OSM import: the building filter value "commerical" is now "commercial",
  so OSM commercial buildings are downloaded and imported.
- Forms under a German or Dutch locale: a decimal such as "0.125" was
  read as 125 by the field check (the locale reads "." as a group
  separator) while QGIS saves 0.125. Numbers are now read as QGIS saves
  them (see the next entry), and the parking and roadway Recalculate use
  the checked values (the fleet mix as "12,5" raised).
- Form number check: it still fell back to the tolerant reading of
  `convertToFloat` (and `int()`), so it accepted texts that QGIS saves
  differently or as NULL: German "1,234.5" checked as 1234.5 and saved as
  1.2345, French "1.234,5" and "1_000" saved as NULL, English "30,3"
  checked as 30.3 and saved as 303, "nan" and "inf" stored as such. The
  check now uses QGIS's own rule (`QgsField.convertCompatible`) and
  disables OK when it fails or gives a non-finite value, so the checked
  value (also the one Recalculate uses in parkings and roadways) is the
  saved one. Whole-number fields must also read as an integer with the
  locale (group separators as QGIS shows them, "20.000" German, "20,000"
  English); "12.5", which QGIS would round, is rejected.
- Decimals typed into the layer forms were rounded or stored as text: the
  numeric columns of the shapes layers (height, speed, distance,
  idle_time, temperature, diameter, velocity, the `*_percentage` columns,
  `vehicle_year`, the emission factors, `gate_height`, taxiway `speed` and
  `time`, receptor `xcoord`, `ycoord`, 65 columns of 8 tables) were
  declared `DECIMAL`, which the QGIS SpatiaLite provider does not map to
  Double: it types the column from its stored data, so a column of whole
  numbers was an integer field (a typed 2.5 was saved as 3, and as 25
  under a German locale) and an empty layer a text field (the text "30,3"
  was stored). The templates now declare these columns `REAL`, typed
  Double with or without data (2.5 is saved as 2.5). `instudy`, the
  touchdown offsets (whole metres) and the year/text columns are unchanged.
  `scripts/migrate_alaqs.py` converts existing studies (the tables are
  rebuilt with the reference definitions, rowids, keys and geometry
  triggers kept; text values that read as a number, "2.5" or "30,3",
  become numbers; other text is reported and left), and every bundled
  `.alaqs` with layers is converted (values unchanged; results of the
  training studies byte-identical). Opening a study whose layers still
  have the old columns logs one warning naming the migration. The form
  check converts a number with the layer's own field when the layer is
  known (`parse_number(text, integer, field)`, `validate_field(widget,
  type, layer)`, else the attribute form's layer), so it equals the save
  on an unmigrated study too (2.5 checked and saved as 3 in an integer
  column); without a numeric field it uses a Double field as before. The
  project template is a fresh rebuild: `default_vehicle_ef_copert5` and 17
  cells of `default_aircraft_engine_ei` now equal the CSVs exactly (up to
  1e-12 relative from the earlier values; the training studies carry their
  own tables and their results do not change).
- Form number check, decimal separator (rc6 review F2): `convertCompatible`
  falls back to the C locale, so under an English locale "30,3" passed the
  check silently as 303 (which QGIS saves) and "1,5" as 15. A text that is
  not a number for the current locale (`QLocale.toDouble` fails) is now
  refused even when QGIS would save a number from it: the field is red and
  the tooltip names the decimal separator of the locale ("use the decimal
  separator of your locale (.)"). "30,3" stays 30.3 under a German, Dutch
  or French locale, and "0.125" under a German locale stays 0.125 as QGIS
  saves it (GitHub #159).
- Form value lists on Windows: a study under an extended-length path
  (`\\?\C:\...`, as `Path.resolve` gives for a long path, or
  `\\?\UNC\server\share\...`) gave an SQLite URI with the "?" in the
  authority, so the runway and profile lists of the forms were empty. The
  prefix is now stripped before the URI is built.
- Taxi route without segments (rc6 review M7): queuing, APU, engine start,
  stop-and-go and brake wear are added to the last segment of the route,
  so a route none of whose taxiways exists added nothing and the movement
  lost them silently. They are now placed at the gate on a stand-in
  segment of 0 m and 0 s, with a warning. Not reachable with the bundled
  studies.
- Standalone, the same case (rc7 review R4): a route naming taxiways that
  do not exist in `shapes_taxiways` was treated as unresolved, so the
  movement's whole taxi time counted as natural taxiing (times
  `taxi_fuel_ratio`) and the mass went to the runway intersection, where
  the plugin counts the existing taxiways only, and with none the whole
  taxi time as queuing (no fuel ratio) at the gate. The standalone now does
  the same (`compute_movements._build_natural_taxi_times`, one warning per
  route naming the missing taxiways; `distribute_to_grid` puts the stand
  phases over the gate polygon). **Results change**, standalone only, for
  studies whose taxi routes name taxiways that do not exist; none of the
  bundled studies does.
- Forms, a study not yet migrated (rc7 review R1): on a 5.3.x study whose
  numeric layer columns are still `DECIMAL`, QGIS types a column of whole
  numbers as an integer and saves "2.5" as 3; rc7 made the form check agree
  with the save, so the rounding stayed silent. A decimal typed into such a
  column is now refused, the field red with a tooltip naming the value QGIS
  would save and the migration (`UnmigratedColumnError`); a whole number is
  accepted. Studies migrated to `REAL` columns are unaffected.
- Visualize Emission Calculation, Source type list (rc7 review R3): choosing
  "MovementSource" builds the movement store, which raises on the same input
  errors as the calculation (a runway designator matching several or no
  runway end, an unknown gate or engine); the slot let the exception out as
  a raw QGIS Python error. It is now reported in the message bar ("Invalid
  Study Input") with the names list left at "all".
- Runway designator messages (rc7 review N1, N2): a designator with a letter
  that matches no runway end ("24C" on 06L/24R and 06R/24L) is reported as
  unknown ("matches no runway end of the study"), no longer as ambiguous
  with the advice to add a letter; the end is echoed normalised ("6" as
  "06") in the plugin and the standalone alike.
- `scripts/migrate_alaqs.py` (rc7 review N4, N5): texts left in a retyped
  column are reported once per column with their count and three examples,
  not once per row; a text with a decimal comma and exactly three decimals
  ("1,234", which is also a grouped 1234) is left as text and reported
  instead of being read as 1.234. The migration also removes
  `geometry_columns_auth` rows of tables that no longer exist (an orphan
  `shapes_aircraft_tracks` row in three bundled fixtures), as it did for
  the other SpatiaLite metadata tables.
- Runway form: a NULL Touchdown Offset (touchdown_2 is added as NULL when
  a 5.3.6 study is migrated), shown as "NULL", kept OK disabled ("Missing
  or invalid: Touchdown Offset, Runway 2 [m]"); it now counts as empty,
  like "". The area source form treats a NULL heat flux the same way.
- An arrival whose block to runway time was no longer than its landing
  roll got a taxi time of 0 s and lost all its taxi emissions (queuing,
  stop-and-go, APU, brake wear) with the warning "taxi route not defined
  properly". The plugin now keeps a 0 s taxi time and these emissions,
  as the standalone does, with a warning naming the two times.
  **Results change** for such arrivals: APU, stop-and-go and brake wear
  are counted (movements whose block time equals their runway time: see
  below).
- Aircraft movements take the airport altitude (NOx ambient correction,
  MEEM V1 ISA temperature, LTO cut) from the study's airport elevation
  (`user_study_setup.airport_elevation`), as the standalone and the
  CAEP14 reference do; it came from the grid reference altitude of the
  Dispersion dialog, which can differ. The grid altitude is the fallback
  for a study without an elevation. **Results change** for studies where
  the two altitudes differ (NOx correction; MEEM V1 above 3000 ft).
- Runway placement: the taxi route is oriented by its own gate
  (`user_taxiroute_taxiways.gate`), as in the standalone and the CAEP14
  reference; it used the gate of the first movement of the route, while
  the runway trajectory is shared (and cached) by every movement of the
  route whatever its gate. **Results change** (placement on the runway)
  where the first movement of a route is at another gate than the
  route's own.
- Forms of a study whose path holds "#", "?" or "%" (since the value maps
  read from the study): the lists read from the study (point-source
  Category and Type, profiles, runway directions) were empty, because the
  read-only SQLite URI was not percent-encoded and opened the wrong file;
  the point-source Category and Type then offered only the values already
  stored. The URI is now built with `Path.as_uri()` (Windows drive and UNC
  paths included).
- **Results change** for studies with movements whose block time equals
  their runway time: the plugin dropped all their taxi emissions (APU,
  stop-and-go, brake wear) with "no taxi emissions", while the standalone
  kept them (training_v3 movement 1 with block = runway time: PM10 0.0030
  against 0.0320 kg). The plugin now keeps them. Rule (plugin and
  standalone): the taxi time is |block time - runway time|, less the
  landing roll for an arrival, not below 0 s; at 0 s the route segments
  and the queue get no time, while APU, stop-and-go and brake wear are
  counted as for any taxi time. A movement without a block time still
  stops the calculation in both.
- **Results change** for studies with a movement whose taxi route is
  flagged for the other operation (a departure on an arrival route or the
  reverse) and meets the runway more than once: the plugin oriented the
  route by the movement's D/A, the standalone by the route's own
  `user_taxiroute_taxiways.departure_arrival`, so they could pick a
  different line-up or exit crossing. The plugin now uses the route's flag
  too (the runway trajectory is cached per route); the movement's flag
  only when the route has none.
- `runway_placement.split_taxi_time` counts a negative total taxi time as
  0 s (it returned a negative route time; both callers already clamp, so
  not reachable), and `truncate_after` with the cut exactly on a profile
  row ends at that row instead of appending a duplicate end row (a 0 m
  last segment). Bundled outputs unchanged.
- **Results change** in the standalone for studies with parallel runways
  (06L/24R and 06R/24L): runways were keyed by the designator number, so
  both runways had the keys 6 and 24, the second row of `shapes_runways`
  won, and every movement was placed on it with its Touchdown Offsets.
  Runways are now keyed by the full designator (`movements.runway_of`),
  as in the plugin. The runway checks (`runway_checks`) use the same
  lookup.
- **Results change**, parallel runways with a plain designator (rc6 review
  F3): a movement naming a plain "24" on a study with 06L/24R and 06R/24L
  was computed on the first runway by the standalone, and dropped silently
  by the plugin (it matched the first runway whose name contained "24",
  then "24" was not an end of it: "Could not find runway direction", the
  movement absent from the results); a "24R" on a plain 06/24 study was
  dropped silently by the plugin and fell back to 06/24 in the standalone.
  Both now stop the calculation with an error naming the movement
  ("movement id 1: A20N A 2025-12-01 06:05: runway '24' matches 06L/24R
  and 06R/24L; name the runway end with its letter", or "matches no runway
  end of the study"); in the plugin it is the "Calculation Failed" message
  of the inventory dialog. Movements that were silently dropped now stop
  the calculation until the runway is named fully. The ADS-B import's
  runway lookup (`get_runway_by_direction`) gives no runway for an
  ambiguous end instead of the first, and falls back to the closest track
  point. The standalone's runway dict has no plain-number keys any more.
- Runway form: a negative Touchdown Offset was accepted, but the runway
  placement ignores values of 0 or less and silently used the profile's
  own touchdown distance. The form now rejects it (OK disabled); 0 or
  empty still means the profile's own distance.
- OSM import: a NULL OSM attribute (a NULL QVariant, not None) counted as
  a value: with an OSM source that has a `height` column (custom
  `osmconf.ini`) the import log counted every building as having an OSM
  height. NULL attributes are now skipped before the feature is created
  (the layer default applies, as it already did in a headless check) and
  the log counts only real heights.
- Plugin movement set-up (`MovementStore.initMovements`): the
  per-movement table was built with float64 columns, so every name or
  object put in it raised the pandas FutureWarning "Setting an item of
  incompatible dtype is deprecated" (an error in a future pandas), plus a
  "Downcasting object dtype arrays on .fillna" warning. The columns are
  now object columns; no warning, bundled outputs byte-identical.
- Standalone and `austal_prep` `make_config`, and `orchestrate`, stop
  with a ValueError ("no reference point") when the study has neither a
  grid reference (`grid_3d_definition` reference_latitude/longitude) nor
  airport coordinates (`user_study_setup`); 5.3.6 silently used (0, 0)
  and EPSG:32631. `orchestrate` stops even without a receptor CSV.
- Tutorial study `example/training/training.alaqs`: the area source's
  `is_test_site` is '0' (was NULL after the migration), as in the template
  and the other studies.
- `example/training/training_out.alaqs` rebuilt from the final
  `training.alaqs` and the example's CSVs
  (`tools/test_fixtures/rebuild_training_example_inventory.py`): it now
  carries the study's five day, hour and month profiles (heating_season,
  cooling_season and business_hours were missing) and E190 default engine
  11GE144; plugin results on it are byte-identical, and so is the content
  of `example/training/training_validation_reference.xlsx` (kept).
- Test fixtures `tests/data/AIRPORT_A/AIRPORT_A_out.alaqs` and
  `tests/data/ANP/ANP_out.alaqs` no longer carry runway trajectory caches
  (`cache_runway_trajectories`, `_v4`, `_v5`), and
  `tests/test_emission_calculation.py` and
  `tests/test_emission_calculator_service.py` run on copies of their
  studies, so a
  test run no longer writes into tracked files nor reads a committed
  trajectory back (`tests/test_bundled_fixture_hygiene.py`).
- `scripts/migrate_alaqs.py --drop-extra-columns` rebuilt the table from
  column names and types only, so PRIMARY KEY, NOT NULL and defaults were
  lost (dropping `capacity` left `shapes_runways.oid` without its key, and
  a runway added in QGIS then got no oid). It now uses `ALTER TABLE ...
  DROP COLUMN` (SQLite 3.35 or later); where SQLite refuses, the table is
  rebuilt with the reference definitions of the kept columns, rowids,
  indexes and triggers kept (`tests/test_migrate_drop_columns_keeps_keys.py`).
  `shapes_runways.oid INTEGER PRIMARY KEY NOT NULL` restored in
  `validation/data/training_v3.alaqs`, `training_v3_gatemovements.alaqs`,
  `training_v3_multisource.alaqs` and `tests/data/AIRPORT_A/AIRPORT_A.alaqs`
  (rows, geometry triggers and geometry registration unchanged).
- `openalaqs_standalone/validation/data/source_csvs/training_movements.csv`
  was the example's movement set plus the two helicopters, not the
  movements of the validation fixtures: it is now the movement table of
  `training_v3.alaqs` (15 movements; runways, gates and routes differ from
  the example on 7 rows), described in `openalaqs_standalone/USAGE.md` and
  checked by `validation/tests/test_source_csvs_match_fixture.py`. The
  study description of the three `training_v3*.alaqs` files says 15
  movements (was 13).
- Template build (`tools/template_build/generate_templates.py`) reads the
  CSVs with `float_precision="round_trip"`: a rebuild stores the CSV
  values exactly (the default parser was up to a few ulp off). The
  shipped templates are not rebuilt; `tools/template_build/README.md`
  lists what a rebuild changes (column order of `shapes_runways`, row order
  of the geometry metadata, timestamps, and in `project.alaqs` 1 to a few
  ulp in 26780 `default_vehicle_ef_copert5` rows and 17
  `default_aircraft_engine_ei` cells, where the shipped files are not the
  CSV text values).
- `validation/data/training_v3*.alaqs`: the unused CUSTOM profile
  `1677686160_DIETB` (9 rows, no movement uses it) removed. It stays in
  `tests/data/AIRPORT_A/AIRPORT_A.alaqs`, whose movement CSV
  (`AIRPORT_A_movements.csv`, row 12) and inventory use it.
- Docs: `scripts/emissions_austal/README.md` describes the AUSTAL demo
  `sample_data/Inventory.alaqs` as it is (an early training inventory: old
  airport position, runway table and routes, six movements
  naming profiles absent from the file), not as derived from the current
  `training_out.alaqs`; `example/training/training_engine_test_events.README.md`
  no longer asks to migrate the training study, which ships with the
  engine-test-site schema.

### Removed

- Runway Capacity (no code used it): removed from the form, the `Runway`
  object and the templates. Older studies keep the column; it is ignored.

## [5.3.6] - 2026-10-13

Aircraft profile catalogue (`default_aircraft_profiles.csv`) and default
profiles (`default_aircraft.csv`) corrected against ANP v2.2; BFFM2
plausibility limit on supplied fuel flows raised to 1.5 times the ICAO
take-off value; `pyarrow` pinned below 26. **Results change** for movements
without a `profile_id`, for the profiles listed below, for BFFM2 trajectory
runs on propeller aircraft, and for ADS-B / CUSTOM points between 1.0 and
1.5 times the take-off fuel flow. Details and checks for the profiles:
`documents/AIRCRAFT_PROFILES_PROVENANCE.md`.

### Fixed

- 47 ANP v2.2 type profiles were missing (every profile of GIIB, HS748A and
  PA30, and e.g. `A321-232-D-1`, `CNA441-D-1`, `A330-301-A-1`): commit
  `ab42da5` had renamed them into the group profiles. They are back, as
  copies of their group.
- `757300-A-1` had 4 points and started at 50 ft; restored to its 31 ANP
  fixed points.
- `power` of the 17 `CNT (%)` aircraft (C130, DHC8, CNA172, DC3, ...) was a
  percentage divided by the static thrust (departures 0.01 to 0.33); now
  thrust / static thrust. RPM aircraft (CNA206, CNA20T, PA28, PA31) carried
  RPM / static thrust (up to 6.25); their power is now empty. Values above
  1.0 are capped at 1.0. BFFM2 trajectory no longer falls back to the
  mode-anchor EI on 23 profiles.
- `CNA206-D-1` was the 3,600 lb departure; now the 3,000 lb one (stage-1
  weight), like `CNA20T-D-1`.
- Empty `weight_kgs` filled for 73 profiles (all 7378MAX and A350-941
  profiles among them).
- The ANP 2.1 profiles (COMJET, DHC-2FLT, GASEPF; 13 profiles) are removed:
  no type defaults to them and they had no weight or power. In a new study,
  a movement that names one of them gets the aircraft's default profile,
  with a warning. Existing studies keep their own copy.
- Groups of the wrong propulsion class: `PISTON-D-1` was a jet climb
  (ECLIPSE500), now CNA172; `PISTON-D-2` was a turboprop (CNA208), now PA31;
  `TURBOPROP-D-4` was a jet (IA1125), now EMB120.
- `requirements.txt`: `pyarrow<26`. pyarrow 26.0.0 (released 2026-10-09)
  requires NumPy 2, and `numpy` is pinned to 1.26.4, so pyarrow failed to
  import and every parquet step (standalone AUSTAL runs) failed.

### Changed

- `default_aircraft.csv`: 658 types now default to a type-specific ANP v2.2
  profile (stage-1 departure, `A-1` arrival) instead of a group: 184 through
  the ANP v2.2 substitution workbook, 474 through the nearest-MTOW ANP
  aircraft of the same propulsion and engine count. The other 1,261 types
  (mostly without an MTOW) keep their group. Mapping:
  `tools/anp22_profiles/output/default_aircraft_mapping.csv`.
- BFFM2 trajectory: a supplied (ADS-B / CUSTOM) fuel flow is now rejected only
  above 1.5 times the engine's ICAO take-off fuel flow
  (`ADSB_FF_CEILING_FACTOR`), instead of above the take-off value itself. The
  ICAO value is a static, sea-level test-bed figure: in flight, a high-thrust
  climb point can burn a few percent more, and such points were replaced by
  the mode anchor (the climb value for climb points). Above the take-off point
  the BFFM2 indices stay bounded (NOx at its take-off value, CO and HC at the
  mean of the climb-out and take-off values), so no other guard is needed. The
  limit still catches wrong units, a total fuel flow entered per engine and a
  wrong engine count. Plugin, standalone and the CAEP14 reference tool use the
  same factor. The log message for rejected points now says that the
  mode-anchor fuel flow is used.

### Added

- `tools/anp22_profiles/build_anp22_profiles.py`: reproduces both CSVs from
  the 5.3.5 tables and the ANP v2.2 tables.
- `tools/test_fixtures/regenerate_default_aircraft.py`.

### Tests

- New: `test_default_aircraft_profiles_anp22`, `test_adsb_ff_ceiling_factor`
  (standalone), `test_zz_adsb_ff_ceiling_factor_parity` (plugin and
  standalone around the limit).
- `tools/test_fixtures/regenerate_default_aircraft_profiles.py` keeps the
  study-specific rows of a fixture (CUSTOM, HELIPROF) instead of deleting
  them, and drops the removed ANP 2.1 profiles. Fixtures regenerated.

## [5.3.5] - 2026-10-08

METAR converter (`scripts/metar_to_alaqs_meteo.py`): wind direction and
stability fixes, and a night-time humidity correction. **Meteorology
files built with the converter change**; rebuild them to pick up the
fixes.

### Fixed

- Hourly wind direction was the arithmetic mean of the reports, so reports
  either side of north averaged to a southerly wind (010° and 360° gave
  185°). It is now the circular mean.
- A reported direction of 360 (north) failed the range check and was
  dropped, so a northerly hour became `999` or kept only its other report.
  360 is now stored as 0.
- Calm reports (`00000KT`) added a 0° direction to the hourly mean. They
  now carry no direction, like `VRB`.
- An hourly mean of 359.5° or more was written as `360`; it is now written
  as `0`.
- The stability class used the solar elevation at hh:00, although the row
  averages the reports of hh:00 to hh:59. It now uses the sun at hh:30.
  Hours around sunrise and sunset change class.

### Added

- `--night-rule {sky_eps,baseline,T20+Td15,T20}`: night-time correction of
  the stable classes E and F under warm or humid skies, never past D.
  The default `sky_eps` moves a class one step towards neutral when the
  clear-sky emissivity (Brutsaert, dewpoint by Magnus) exceeds 0.85, two
  when it exceeds 0.92. `--night-rule baseline` keeps the previous night
  table. **Results change** where night-time skies are humid.
- Documentation: AUSTAL 3.3.0 reads `ra = 999` in `series.dmna` as 279°
  and applies no minimum wind speed to an explicit series; replace 999 and
  floor low winds before an AUSTAL run.

## [5.3.4] - 2026-10-07

Bug fixes for the AUSTAL input, ADS-B imports, engine tests and the
standalone gridding, and compatibility with shapely 2.2. Results change
where noted.

### Fixed

- Engine test sites computed to zero in the normal workflow: Create Output
  did not carry `engine_test_events` into the `*_out.alaqs`, and the
  inventory template had no such table, so `EngineTestSourceModule` (which
  reads the events from the inventory being calculated) found none. Loading
  events while an `*_out.alaqs` was open failed with "no such table:
  engine_test_events". The inventory template now has the table, and Create
  Output copies the project's events by column name (creating the table in
  older output files; projects without the table are skipped with a log
  line). Results for studies without engine test events are unchanged.
- AUSTAL: `austal.txt` now declares `hm ?` when `series.dmna` has the
  mixing-height column and the options contain `NOSTANDARD` (austal_prep and
  the plugin). Without the line AUSTAL ignores the column in every hour and
  uses its own mixing height. **Concentrations change** for runs with a
  supplied mixing height.
- AUSTAL (plugin): emissions below 0 m go to the ground layer instead of
  being left out of the AUSTAL input.
- ADS-B import: profile heights are relative to the airport
  (`user_study_setup.airport_elevation` is subtracted). Studies with
  elevation 0 import as before; others now get correct heights.
- Standalone: flight segments at or below 0 m go to the ground AUSTAL
  layer, not the top one.
- Standalone: the taxi emission is split over the route's segments by time
  when the movement queues, as the plugin does (totals unchanged).
- Standalone: helicopter emissions are placed along the kept FOCA flight
  path (ground idle at the pad), as the plugin does (totals unchanged).
- Standalone: the per-pollutant GeoPackages include area, engine-test and
  other sources.
- `scripts/run_emissions_austal.py --austal` no longer reports a false
  failure.
- Compatibility with shapely 2.2: setting a constant height with
  `shapely.ops.transform` (runways, `spatial.addHeightToGeometryWkt`) returned
  a scalar Z, which shapely 2.2 rejects ("'float' object is not iterable"), so
  every calculation failed. New helper `spatial.constant_z`. Results are
  unchanged.

### Tests

- New: `test_engine_test_events_in_inventory`,
  `test_iz_layer_fractions_below_ground`, `test_adsb_airport_elevation`,
  `test_inventory_gpkg_all_source_kinds`, `test_taxi_split_by_segment_time`,
  `test_austal_txt_mixing_height`, `test_austal_txt_mixing_height_plugin`,
  `test_shapely_constant_z`.
- Changed: `test_austal_sk_overlap` (clamp instead of clip) and the
  helipad placement tests.

## [5.3.3] - 2026-10-05

Bug-fix release for the standalone. Plugin results are unchanged.

### Fixed

- Standalone: `gate_emissions_code = 0` now suppresses a departure's
  engine-start emissions, as the plugin does
  (`_apply_start_engine_emissions`). The standalone added them for every
  departure, so standalone HC was higher than the plugin's on such
  departures (start emissions are HC only). NULL, blank and unparseable
  codes count as 1, as in the plugin.

### Changed

- The standalone's version now follows the plugin release:
  `openalaqs_standalone.__version__` and `pyproject.toml` are both 5.3.3
  (they were 0.9.0 and 0.8.0).

### Tests

- New: `test_zz_gate_code_start_parity` (plugin = standalone with the code
  set to 0) and standalone `test_start_gate_code`.

## [5.3.2] - 2026-10-01

Bug-fix release for helicopter movements. Computed helicopter results
change: the climb or approach is now cut at the vertical limit (mixing
height) and the grid, as fixed-wing segments are since 5.3.1, and arrivals
are placed on the approach side. Fixed-wing movements and stationary
sources are unchanged.

### Fixed

- Helicopter movements with a gate no longer stop the calculation
  (`'Helicopter' object has no attribute 'getStartEmissions'`); helicopters
  never taxi and get no gate or APU emission. The FOCA half-LTO starts or
  ends at the gate centroid (the helipad) along the runway heading, and
  ground idle is released there as a point instead of being spread over the
  flight path. Without a gate the runway end is used as before. Helicopters
  at different gates or of different FOCA categories get their own
  trajectory; smooth & shift keeps point geometries.
- Helicopter arrivals come in along the approach; they were drawn from the
  touchdown point beyond the far end of the runway.
- Helicopter climb and approach keep only their part below the period's
  vertical limit (mixing height) and inside the grid; the FOCA mode mass is
  scaled by the share of the mode's time spent on that part. Ground idle is
  not affected.
- AUSTAL output keeps point emissions of movements: a point's cell
  efficiency was 0 (area ratio), so they were dropped from the AUSTAL input.
  Stationary point sources were not affected.
- Standalone: helicopter placement (gate centroid, else runway threshold),
  arrival direction and vertical cut as in the plugin. New QGIS-free module
  `open_alaqs.core.tools.foca_heli_trajectory`.

### Tests

- New: `test_zz_helicopter_helipad_regression`,
  `test_zz_helicopter_vertical_limit_regression`,
  `test_austal_point_emission_cell`, standalone
  `test_helicopter_helipad_standalone` and
  `test_helicopter_vertical_limit_standalone`.

## [5.3.1] - 2026-10-01

Bug-fix release. Computed results change for studies with trajectories
crossing the vertical limit (see the first item under Fixed).

### Fixed

- **Trajectory segments crossing the vertical limit (mixing height) now count
  only their part below it**, in the plugin (`apply_height_limits`), the
  standalone and the CAEP14 reference. Previously only the upper endpoint's
  altitude was capped and the whole segment was counted. This changes results
  for every study with trajectories crossing the limit (lower emissions;
  departures most affected). Re-baselined: `test_zz_bymode_analytical_regression`
  (NOx 23.4860 → 23.4703 kg) and the ANP expected CSV.
- Helicopter movements of different types sharing a profile, runway and taxi
  route no longer receive the first member's emissions
  (`MovementSourceModule` grouping key includes the aircraft type when the
  movement has no engine object).
- Movement names and log lines show the input (local) time; they were shifted
  by the machine's UTC offset (`conversion.convertSecondsToTime`). Numbers are
  unaffected.
- Standalone: engine lookup uses `engine_name` as the plugin does, falling back
  to `engine_full_name` only when `engine_name` is empty. Study databases whose
  `engine_full_name` differs from `engine_name` had their movements dropped.
- Standalone and CAEP14 reference: BFFM2 segments whose start point has no
  power and no fuel flow use Bymode indices, as the plugin does (Bug #22 guard).

### Tests

- ANP expected CSV regenerated with the current pipeline (HC column was stale
  since 5.1.2); the two strict xfails in `TestANPEmissions` are removed.
- New: `test_height_limit_crossing_segment`, `test_zz_helicopter_grouping_regression`,
  `test_time_conversion_timezone`, `test_zz_bffm2_missing_power_parity`,
  standalone `test_engine_lookup_regression` and `test_crossing_segment_standalone`.

## [5.3.0] - 2026-08-04

Engine-test emissions add-on. Adds a new mechanism for representing
aircraft engine test runs (run-ups) as stationary emission sources
with per-event fuel and per-pollutant computation matching the
regular movement path.

- **New schema on area sources.** `shapes_area_sources.is_test_site`
  TEXT column marks an area source as an engine-test site. Legacy
  studies migrate silently (NULL → not a test site). Fresh studies
  from the template have the column present with no default value.
- **New table `engine_test_events`.** One row per engine test run,
  with fields: `source_id`, `test_id`, `start_datetime`,
  `end_datetime`, `aircraft_type`, `engine_uid`, `engine_count`,
  `t_TX_s`, `t_AP_s`, `t_CL_s`, `t_TO_s`, `thrust_mode` (`snap` /
  `meem` / `bffm2`, default `snap`), and `instudy`. Migration via
  `scripts/migrate_alaqs.py` handles the new table on existing
  studies.
- **UI toggle on the area-source form.** New "Engine test site"
  checkbox in the QGIS area-source edit dialog. When enabled, the
  source's `*_kg_unit` emission-rate fields are ignored at compute
  time; per-mode emissions come from the event rows instead.
- **CSV import tool.** Two entry points share one core
  implementation in `open_alaqs.core.tools.engine_test_import`:
    - **Per-source dialog** *"Load engine test events CSV..."* on
      the area-source edit form (enabled when "Engine test site"
      is ticked). Scoped to the current source: the `source_id`
      column becomes optional in the CSV and rows for other
      sources are silently skipped (informational count shown).
      Insert modes: `append` and `replace-for-source`. This is the
      primary path.
    - **CLI** `scripts/import_engine_test_events.py` provides the
      same functionality from a terminal, for scripting and
      multi-source bulk-load. Dry run is the default; `--apply`
      writes. Extra `replace-all` mode available (requires
      `--i-mean-it` safety flag). `--tolerate-warnings` for the
      non-strict path.
  Eight row-level error codes and five warning codes surface at
  once from either entry point; both produce byte-identical
  INSERTs.
- **`is_test_site` UI toggle write guarded on pre-v1b studies.**
  Toggling the "Engine test site" checkbox on a study created by
  an older plugin version raised `KeyError` on save because the
  layer's schema had no `is_test_site` field. The write now catches
  the KeyError, logs a WARNING pointing at `scripts/migrate_alaqs.py`,
  and returns False. Other fields on the same feature are still
  saved normally. Users need to run the migration to gain the
  column.
- **Form UX for test sites.** When "Engine test site" is ticked,
  the Units per Year field disables (Parameters tab) and the
  Profiles and Emissions tabs are disabled entirely via
  `QTabWidget.setTabEnabled(False)`. Per-widget `setEnabled` had
  no visual effect on widgets nested inside tabs — QGIS' attribute
  form appears to override enabled state there — so the tab-level
  approach is the one that actually communicates the intent.
  Validation on the ignored fields is skipped; missing values
  auto-fill with `"0"` on save. Only Source Name and Height are
  required. Toggling back to a regular area source re-enables the
  tabs.
- **Source-name dropdown filter in Results Analysis.** Test-site
  sources (`is_test_site='1'`) only appear under `EngineTestSource`;
  regular area sources only appear under `AreaSource`. Prevents
  users from picking a test site under the wrong module and
  silently getting zero.
- **Cache invalidation after CSV import.** The dialog resets the
  `EngineTestEventsStore` Singleton after a successful `apply`,
  so a subsequent emission calc reads the freshly-imported events
  rather than a cached pre-import state.
- **Compute (plugin).** New `EngineTestSourceModule` computes each
  event's fuel and per-pollutant emissions from
  `Movement.defaultEmissions`, using
  `t_effective = t_mode_s × engine_count × period_window_fraction`
  seconds per mode. `AreaSourceWithTimeProfileModule` skips test-
  site sources so the two paths don't double-count.
- **Compute (standalone).** `openalaqs_standalone/compute_engine_test.py`
  is the QGIS-free twin, matching the plugin math bit-for-bit. Also
  ships `extract_engine_test_events.py` for the SQL side. Accepts
  an optional `conn` kwarg for BFFM2 meteo lookups; snap-only
  callers work with no signature change.
- **Standalone orchestrator integration.**
  `openalaqs_standalone/orchestrate.py` now calls
  `compute_engine_test_emissions` alongside road / parking /
  point / area, so a Dataiku recipe run against a study with
  engine test events produces `engine_test` rows in
  `emissions.parquet` and an `engine_test:<oid>` source row in
  `sources.parquet`, with no flag needed. Downstream `austal_prep`
  dispatches on `geometry_kind` (polygon), so engine-test sources
  are picked up as time-varying polygon emitters and appear as
  their own AUSTAL slot with per-hour g/s columns in
  `series.dmna`.
- **Plugin AUSTAL export labels engine-test sites as their own
  group.** `AUSTALDispersionModule._ti_type_label_for` returns
  `engine_test` for AreaSources instances with
  `isTestSite() == True` instead of the shared `area` label. In
  the by-type aggregation this keeps the sparse per-event g/s
  spikes distinct from constant regular-area rates instead of
  smearing them together.
- **Three thrust modes.** `snap` (raw ICAO EEDB), `meem` (nvPM
  correction; numerically identical to `snap` for engine-test
  events because mode = anchor thrust), and `bffm2` (gas-phase
  ambient correction on NOx / CO / HC via `tbl_InvMeteo`, with
  PM10 and SOx passed through from the EEDB per Design A). BFFM2
  looks up meteo at each event's midpoint and falls back to ISA
  with a one-per-run diagnostic if the table is empty.

New public API on `Engine`: `getEmissionIndexByModeWithBFFM2(mode,
ambient_conditions, mach=0.0)`. New public API on
`AmbientConditionStore`: `getNearestByTime(timestamp_s)`.

### Fixed

- **`_resolve_ei` called mode-lookup methods on the wrong object.**
  The helper was calling `engine.getEmissionIndexByMode(mode)` and
  the two thrust-corrected variants directly on the `Engine`
  instance. `Engine` doesn't define those methods; they live on the
  `EngineEmissionIndex` store returned by `engine.getEmissionIndex()`.
  The `AttributeError` was silently swallowed by an `except
  Exception:` catch-all, so every mode returned `None`, every event
  contributed nothing, and every test-site emission came out zero
  (with no warning). Fixed to extract `ei_store` once and call the
  mode methods on that. Also rewrote the phase-3 fake-engine tests
  which had reproduced the wrong API shape and so wouldn't have
  caught this regression.
- **Helicopter class missing `getEmissionDynamicsByMode`** (issue
  #340). Movement compute raised `AttributeError` on any helicopter
  because `Helicopter` didn't implement the accessor the
  fixed-wing path uses. Added a no-op that returns `{}`; the
  existing `KeyError` fallback then kicks in and zero-extension
  defaults are applied, matching the behaviour of a fixed-wing
  aircraft with no `default_emission_dynamics` entry.

### Diagnostics

- **SQLSerializable duplicate-key warning now names the offending
  table.** The message previously read `Already found entry with
  key 'X'. Replacing existing entry.` with no hint about which of
  the ~20 SQLSerializable-derived tables was producing the
  duplicates. Now it reads `Already found entry with key 'X' in
  table 'default_aircraft_engine_ei'. Replacing existing entry.`
  Same message shape, one more field. Useful for tracing NULL-PK
  corruption in customised `.alaqs` files (typical after an EEDB
  update that inserted rows without oid values).

## [5.2.4] - 2026-06-18

Patch release. AUSTAL writer bug fix. Generating AUSTAL input files from
the AUSTAL Dispersion Analysis window aborted with "The grid source
directory '.../05' is missing! AUSTAL terminated because of invalid
input." whenever a selected pollutant had zero total emissions and sat
before a non-zero pollutant in the selection (for example zero-SOx
selected together with CO2). The time-indexed writer numbered source
slots by pollutant position and created each slot directory lazily, so
a zero-emission pollutant left no directory; dropping its slot then left
an interior hole in the numbering (01,02,03,04,06), and AUSTAL, which
expects grid source directories numbered sequentially, aborted on the
missing 05. New `_ti_compact_legacy_slots()` renumbers the surviving
slots to a gap-free 01..N, renaming directories and remapping all
slot-keyed state so directories, austal.txt and series.dmna stay
consistent. No-op when slots are already contiguous, so runs with no
dropped slot remain byte-for-byte identical (AUSTAL bit-reproducibility
preserved). The standalone austal_prep writer was unaffected (it prunes
zero-emission sources before numbering). Adds
`tests/test_austal_slot_compaction.py`.

## [5.2.3] - 2026-06-05

Patch release. COPERT 5 / road-traffic review against EMEP/EEA
Guidebook 2023 Update 2025. Two methodology bug fixes (HDV diesel
cold-mileage formula; parking-source evaporation excluding Running
losses), one data integrity fix (PM10 ≥ PM2.5 enforced in 639 row
pairs / 2505 cells in `default_vehicle_ef_copert5.csv`), explanatory
comments, new dataset provenance documentation, and a "Known
limitations and future work" subsection in `AUXILIARY_MATERIAL.md`.
Inventory impact: zero on training_v3; 1–17% drop in parking VOC for
studies with non-zero `idle_time` (depends on Euro composition). Two
previously-failing `test_database` parity tests now pass.

COPERT 5 / road-traffic review. All Guidebook-derived design decisions
and fixes are cited inline with the uniform format
`EMEP/EEA Guidebook 2023 Update 2025, chapter <NFR-code>, §<section> (p.<page>)`,
covering chapters 1.A.3.b.i-iv and 1.A.3.b.v. Verbatim quotes are
included in code comments where the decision turns on exact wording.
This makes re-verification against future Guidebook updates a
chapter-by-chapter sweep of the cited references in `copert5.py`,
`copert5_utils.py`, and `documents/AUXILIARY_MATERIAL.md`.

### Fixed

- **HDV/Bus diesel cold-mileage fraction formula** (`copert5_utils.py:92`).
  Previous code computed `max(8.25 / trip_length, 1)`, which is the inverse
  of the formulation in EMEP/EEA Guidebook 2023 Update 2025 chapter
  1.A.3.b.i-iv §3.4 (p.77): `β = 8.25 / ltrip; if β > 1 then β = 1`.
  Corrected to `min(8.25 / trip_length, 1)`. Documentation in
  `documents/AUXILIARY_MATERIAL.md:263` updated to match.

  No inventory change is expected on the currently shipped
  `default_vehicle_ef_copert5.csv` (COPERT 5.4.52 data): all 5920 HDV+Bus
  diesel "Cold" rows are 0.0 across all 13 speed columns, so β multiplies
  zero either way. The fix becomes inventory-relevant on any future
  EF refresh to COPERT 5.8 / 5.9.1, where the EMEP/EEA Guidebook 2025
  Appendix 4 provides non-zero HDV diesel cold parameters for CO, VOC and
  NOx across Euro V through Euro VII. Regression test added at
  `tests/test_copert5_hdv_cold_mileage.py`.

- **Parking-source evaporation excludes Running losses**
  (`copert5_utils.py:calculate_evaporation`). Previous code summed
  Diurnal + Hot soak + Running losses into the per-vehicle parking
  evaporation EF. Per EMEP/EEA Guidebook 2023 Update 2025, chapter
  1.A.3.b.v "Gasoline evaporation" §4.7 (p.28-29):

  > "Running losses are proportional to the mileage driven by the
  > vehicles. Therefore, their allocation to urban areas, rural areas
  > and highways has to follow the mileage split assumed for the
  > calculation of exhaust emissions."

  Running losses are mileage-based and belong on driving sources, not
  parking. After the fix, parking evaporation sums only Diurnal + Hot
  soak. Numerical impact depends on the fleet's Euro mix and the parking
  source's `idle_time`:

  - Euro 1+ petrol (modern, canister-equipped): Running losses are
    0.3–4% of evaporation; parking VOC drops accordingly.
  - Pre-Euro 1 / Conventional petrol (no canister): Running losses are
    13–17% of evaporation; parking VOC drops accordingly.
  - Parking sources with `idle_time = 0` (e.g. the canonical training_v3
    dataset): zero impact.

  Running losses are NOT yet redistributed to road / movement sources;
  see `documents/AUXILIARY_MATERIAL.md` "Known limitations and future
  work" item 2. The related Hot-soak per-event scaling correction is
  also captured there. Regression test added at
  `tests/test_copert5_evaporation_excludes_running_losses.py`.

- **Data integrity fix: PM10 < PM2.5 in `default_vehicle_ef_copert5.csv`**.
  639 (vehicle_category, fuel, euro_standard, country, hot-cold-evaporation,
  evaporation_split) row pairs had at least one of 13 speed columns where the
  PM10 emission factor was less than the corresponding PM2.5 value, totalling
  2505 violating cells. This is physically impossible (PM10 includes the PM2.5
  fraction by definition) and is also inconsistent with EMEP/EEA Guidebook
  2023 Update 2025, chapter 1.A.3.b.i-iv §1.1 (p.4) which states PM10 = PM2.5
  = TSP for road transport exhaust (the coarse fraction is negligible).

  Fix: for each violating cell, PM10[speed] is set to max(PM10[speed],
  PM2.5[speed]). Mean undershoot in violating cells: 5%; max 28%. Primary
  concentration: PC Diesel and LCV Diesel across Euro 1 through Euro 6 d.
  Cells where PM10 was already >= PM2.5 are unchanged. Reproducible script
  at `tools/data_integrity_fixes/fix_pm10_at_least_pm25.py` (idempotent).

  The embedded SQLite copies of `default_vehicle_ef_copert5` in 7 .alaqs
  files (`open_alaqs/core/templates/project.alaqs`,
  `example/training/training.alaqs`, `example/training/training_out.alaqs`,
  `tests/data/generic/generic_out.alaqs`, `tests/data/ANP/ANP.alaqs`,
  `tests/data/ANP/ANP_out.alaqs`,
  `gse_application/tests/example_db.alaqs`) were synced via
  `tools/data_integrity_fixes/sync_csv_into_alaqs_caches.py`. Zero impact on
  training_v3 (its (cat, fuel, euro) combinations have no violations). Two
  previously-failing `test_database` parity tests now pass.

- **Verification: Switzerland 10× PM10 error not reproducible.** Earlier
  audit notes had flagged a suspected 10× scaling error on Switzerland PM10
  rows for PC Petrol/Diesel Conventional/Euro 1 and LCV Diesel Conventional.
  Re-verification 2026-06-05 found Switzerland PM10 values bit-identical to
  Germany, Italy, France, Austria and EU28 across the affected rows.
  Systematic outlier sweep (Switzerland vs other-country medians at speed=50)
  found no outliers above 5× ratio. Item closed as not reproducible.

### Documentation

- **Code comments thoroughly cite Guidebook source** for every COPERT-related
  design decision touched in this PR, with chapter, section, page, and
  verbatim quotes where the decision turns on exact wording. Citations
  use the uniform format
  `EMEP/EEA Guidebook 2023 Update 2025, chapter <NFR-code>, §<section> (p.<page>)`
  to support systematic re-verification when the next Guidebook update is
  published.

- **Explanatory comments added without behavioural change**:
  - `copert5_utils.py:28` POLLUTANTS: documents why PM10 is intentionally
    not in the list (Guidebook §1.1 p.4: PM10 ≡ PM2.5 ≡ TSP for road
    transport exhaust). Closes audit items B2 and B3 as not-a-bug.
  - `copert5.py:172, 228` `pm10_ef = ePM2.5`: documents that the
    assignment is correct per the Guidebook PM2.5=PM10=TSP convention.
  - `copert5.py:160-218` parking branch: corrected math claims for both
    the default and flag-enabled branches. The previous "~0.00035 of
    true value" claim was mathematically wrong (M=1000 km internal
    normalisation cancels in `average_emission_factors`). The previous
    "~35× undercount" claim conflated cold-only contribution ratio with
    total-emission ratio (real per-pollutant ratios for training_v3:
    2.6× NOx, 4.4× CO, 48× VOC). Added design-decision documentation
    for the single-value `cold_speed=30 km/h` and `L_trip=12.4 km`
    approximations in the flag branch.
  - `copert5.py:209-241` CO2/CH4/NH3 omission from output dict:
    documents that CO2 and CH4 are computed but not exposed because
    `shapes_roadways` and `shapes_parking` schemas lack `co2_gm_km` /
    `ch4_gm_km` columns. End-to-end exposure requires a schema change
    deferred to a future PR. NH3 is documented as out-of-scope for the
    aviation-focused emissions pipeline. Closes audit items B5 and B6.

- **Known limitations and future work** added as a subsection to
  `documents/AUXILIARY_MATERIAL.md` under COPERT. Captures three items
  for transparency and as reference targets for in-code comments:
  parking cold-emission single-value approximations
  (`parking_speed=20 km/h`, `cold_speed=30 km/h`, `L_trip=12.4 km`); the
  Hot-soak per-event scaling approximation and the Running-losses-on-
  roadway-sources gap (both deferred after the parking-evaporation
  fix); and the two unresolved data integrity items (EU27/EU28 labelling
  mismatch, NH3 magnitude). A "Guidebook citation discipline" note
  records the uniform citation format used throughout the code and
  documents.

- **Dataset provenance documentation** at
  `documents/DATASET_PROVENANCE.md` (new file) capturing what is known
  and unknown about the source COPERT version (5.4.52), the schema, the
  CSV ↔ SQLite cache relationship (7 .alaqs files), the data integrity
  state as of this PR, and the procedure for a future refresh.

## [5.2.2] - 2026-06-04

Patch release. Documentation audit (Tier 1–3) plus a small docstring
update in `foca_heli_trajectory.py` for the renamed reference file.
No behavioural code changes. Inventory totals are bit-identical to
5.2.1.

### Documentation

- **Tier 1 audit fixes (29 patches across BFFM2.md, USER_GUIDE.md,
  TEST_CASE_STUDY.md)**:
  - `BFFM2.md`: δ exponent 1.0 → 1.02 in NOx / CO / HC ambient
    corrections; Mach formula simplified to `TAS / SOS` (the extraneous
    `√(288.15/T_amb)` factor was double-correcting since SOS already
    depends on T); Step 2 rewritten to match the CAEP14 universal form
    the code actually applies; PM10 sulphate value corrected (~48.96
    mg/kg stored, FSC ≈ 667 ppm, not the 36.75 mg/kg / 500 ppm
    previously claimed); CO interpolation described using the actual
    code terminology (`lin_av`, CAEP/14 slope-to-mean-value rule for CO
    and HC); idle floor clamp behaviour clarified (only applied for
    P < 0.07); installation-correction attribution aligned with the
    code's CAEP14 reference.
  - `USER_GUIDE.md`: stop-and-go timing corrected (9 s at idle per
    engine, not the fictional 21 s + 11 s two-phase model);
    anemometer height default formula (`10 + 6·z0`); Stationary IC
    engine tiers corrected (diesel only, >600 hp / <600 hp threshold
    per AP-42 §3.4); named profile claim refined; PM10 sulphate value
    correction; RelativeHumidity unit fixed (0–1 fraction, not %);
    helicopter APU/gate suppression mechanism described accurately;
    new Activity Profiles "Worked example" subsection with concrete
    factor values for `heating_season`, `cooling_season`, and
    `business_hours` profiles.
  - `TEST_CASE_STUDY.md`: worked example rebuilt against the actual
    `example/training/training_movements.csv` (was describing
    aircraft, engines, and profile IDs that did not exist in the file);
    13 movements (not 6 or 12); A20N + E190 aircraft (not A21N + E75L);
    meteo file delimiter (comma, not semicolon), pressure unit (Pa,
    not mb), RH unit (0–1, not %), specific humidity (0.00446, not
    0.00634); 6 taxi routes referenced (not 3); EHRD elevation (-15
    m, not 0); Exercise 3 reworked as a per-aircraft method drift
    comparison.

- **Tier 2 audit fixes (7 patches across AUXILIARY_MATERIAL.md and
  the renamed HELICOPTER_TRAJECTORIES.md)**:
  - `AUXILIARY_MATERIAL.md`: PM10 sulphate and PM10 organic formula
    LHS units corrected (mg/kg, not g/kg); δ_k unit clarified
    (`mg/g_HC`); FSC ≈ 667 ppm; COPERT country count corrected to
    38 entries (was 37) with Slovakia gap and EU28 aggregate noted.
  - `HELICOPTER_TRAJECTORIES.md` (formerly `TRAJECTORY_DATA_SOURCES.md`):
    approach intermediate altitude corrected to 500 ft AGL (not 1500
    ft; matches `FINAL_BREAK_ALT_FT` in `foca_heli_trajectory.py`);
    `compute_lto()` file path corrected (`foca_heli_utils.py`, not
    `foca_heli.py`); APU/gate suppression mechanism described
    accurately.

- **Tier 3 audit fixes (10 patches across AUSTAL.md, AUSTAL_OPERATION.md,
  VALIDATION_GUIDE.md)**:
  - `AUSTAL.md`: Linux package extension (.zip, not .tar.gz); English
    language file names (`AST_en@latin1.nls`, `DIA_en@latin1.nls`)
    and their source (separate AUSTAL Sprachpakete download); file
    table expanded to include the two `.nls` files.
  - `AUSTAL_OPERATION.md`: "Files written" listing corrected
    (removed `zeitreihe.dmna` and `meta.txt` which the plugin never
    writes; added the per-source `eNNNN.dmna` subdirectories);
    receptor CSV `id` column claim dropped (the reader doesn't
    process it); module class names corrected in the View Results
    table (`QGISVectorLayerDispersionModule`, `TimeSeriesDispersionModule`,
    `ComplianceReportDispersionModule` — previously listed using file
    basenames as if they were class names).
  - `VALIDATION_GUIDE.md`: removed references to APU backfill files
    (`apu_tier1_backfill.sql`, `apu_tier2_backfill.sql`,
    `APU_TIER2_RESULTS.md`) that were cleaned out of `documents/` in
    the 5.2.0 release; EHRD elevation corrected (-15 m, not -4.57 m);
    helicopter row count corrected (60, not 61); removed the
    "Plugin baseline policy" section which described a workflow
    appropriate for an internal fork distribution, not the public
    release.

### Renamed

- `documents/TRAJECTORY_DATA_SOURCES.md` → `documents/HELICOPTER_TRAJECTORIES.md`.
  The file covers only helicopter (FOCA 2015) trajectories; the
  previous name was misleading. References updated in `README.md`,
  `documents/USER_GUIDE.md`, and the two docstrings in
  `open_alaqs/core/tools/foca_heli_trajectory.py`. The
  `CHANGELOG.md` [5.2.0] entry was left as-is (historical record).

### Plugin metadata

- `open_alaqs/metadata.txt`: version 5.2.1 → 5.2.2.

## [5.2.1] - 2026-06-04

Patch release. Plugin code unchanged from 5.2.0; standalone
`austal_prep` writer bug-fix plus a Point Sources documentation
extension. Inventory totals are bit-identical to 5.2.0.

### Fixed

- **`austal_prep` AUSTAL form-line type letters**: `series.dmna` and
  the per-source `eNNNN.dmna` grid files were emitted with format
  tokens missing the trailing AUSTAL type letter (e.g. `"ra%5.0"`
  instead of `"ra%5.0f"`). AUSTAL aborted at parse time with
  `IBJdmn.DmnAnaForm.11` ("Invalid format string") because the parser
  hit the next field's label where it expected a type indicator. The
  standalone writer now matches the plugin's AUSTAL output module
  (`open_alaqs/core/modules/AUSTALOutputModule.py:2016` and grid-file
  form line). Affected tokens: `ra`, `ua`, `lm`, `hm`, `iq`, `Eq`.
  Surfaced by a real-airport run on EHRD road traffic; not caught
  earlier because the 5.2.0 validation campaign compared file content
  against the plugin's output rather than running AUSTAL end-to-end
  on the standalone output.

### Tests

- New `tests/test_austal_form_line.py` (3 tests): generic guard that
  every quoted token in the `form` line ends with a valid AUSTAL type
  letter (one of `t`, `f`, `d`, `e`), plus exact-token pins on
  `te%20lt`, `ra%5.0f`, `ua%5.1f`, `lm%7.1f`, `hm%7.1f`, `01.iq%3.0f`
  for `series.dmna` and `Eq%5.1f` for the grid files. Each test
  individually catches one of the four reverted bug sites.

### Documentation

- `documents/USER_GUIDE.md` Point Sources section: added four worked
  examples covering each activity unit (`1000_m3`, `hr`, `1000_kg`,
  `1000_L`) clarifying how to enter `Activity per year` for natural
  gas heating plants, stationary IC engines, incinerators, and fuel
  storage tanks.

## [5.2.0] - 2026-06-02

Major release with two new top-level packages, helicopter dispatch (FOCA
2015), point sources v2 schema, and AUSTAL dispersion gap closure against
the QGIS plugin's reference output (correlation 0.823 → 0.9998 on a
144-hour campaign run). Plugin metadata 5.1.1 → 5.2.0; standalone
`__version__` 0.8.0 → 0.9.0. Inventory totals on unchanged study files
match 5.1.2 bit-for-bit (NOx = 29.884658 kg on the `training_v3`
reference study, unchanged across all release candidates).

### Added

#### New top-level packages

- **`openalaqs_standalone/`** — pip-installable Python package that runs
  the full emission calculation without QGIS, PyQt5, or SpatiaLite at
  runtime. Uses pyproj + shapely + numpy. Designed for headless / CI /
  cluster use. Subcommands `aircraft` (per-movement aircraft emission
  totals from an `.alaqs`) and `austal` (the orchestrate driver
  producing the six-folder austal_prep input structure). Optional
  `--apply-nox-corrections` flag for Reference A NOx ambient correction
  (default off; preserves bymode bit-identity with the plugin).
- **`austal_prep/`** — pure-Python package producing AUSTAL-ready inputs
  (e-files, series.dmna, austal.txt) from a standardized emissions CSV
  plus a meteo CSV. Three grid writer modes: hybrid (new default),
  time_indexed, legacy. Usable standalone or as a Dataiku recipe.

#### Helicopter dispatch (FOCA 2015)

- Helicopter-aware emission calculation dispatching to a four-category
  FOCA 2015 reference (PISTON, SINGLE_TURBOSHAFT, TWIN_TURBOSHAFT_LIGHT,
  TWIN_TURBOSHAFT_HEAVY). Category derivation: engine count plus an
  MTOM threshold at 3400 kg.
- New core tool `open_alaqs/core/tools/foca_heli_trajectory.py`
  generating per-category trajectories with LTO ceiling 3000 ft, hover
  altitude 5 ft, hover duration 18 s.
- New tables `default_helicopter` (60 rows) and
  `default_helicopter_engines` (86 rows) replacing the legacy
  `default_helicopter_engine_ei` table.
- Helicopter movements bypass APU and gate emissions; FOCA scope is
  airborne emissions only.

#### Point sources v2 schema

- New `activity_unit` column in `shapes_point_sources` to record
  emission-rate units explicitly per source.
- New Aircraft Profile builder for non-standard climb-out / approach
  profiles. Lookup via new `user_aircraft_profile` table.
- New `user_gate_profile` table for gate-specific occupancy schedules.
- Corresponding template-build SQL files in `tools/template_build/sql/`.

#### `migrate_alaqs.py` Phase 3

- New Phase 3 (point sources v2 schema) adds `activity_unit` column to
  existing `shapes_point_sources` tables and creates
  `user_aircraft_profile` / `user_gate_profile` tables.
- Writes a `.bak-<timestamp>` backup before any change and rolls back
  on error.

#### Aircraft and APU reference data

- Two new aircraft (`B731`, `B74D`) added to `default_aircraft.csv`
  with associated rows in `default_aircraft_engine_ei.csv`.
- Six example `.alaqs` files (training, EHRD, AIRPORT_A, training_v3,
  ...) refreshed to match.
- `default_aircraft_apu_ef.csv` reference values regenerated against
  the 5 jet-group + TURBOPROP APU schema (effective EFs averaged
  across the canonical APU model in each group).

#### Regression tests (8 new modules)

- `test_apu_code_2_distribution.py` — length-proportional APU
  distribution on `apu_code=2` movements (6 cases).
- `test_apu_code_loaded_from_db.py` — APU code propagation through
  the standalone pipeline (3 cases).
- `test_austal_date_normalization.py` — `te` field shifted to
  `yyyy-01-01 01:00:00` (4 cases).
- `test_austal_prep_hybrid_mode.py` — per-hour aircraft e-files,
  per-pollutant divergence, mass conservation through series.dmna
  (3 cases).
- `test_austal_sk_overlap.py` — true-sk overlap weighting for
  aircraft vertical layers (10 cases).
- `test_extract_sources_missing_tables.py` — defensive shapes_*
  extraction (7 cases).
- `test_orchestrate_empty_sources.py` — empty `sources_df` handling
  (3 cases).
- `test_runner_timestamp_derivation.py` — continuous-timeline helper
  (11 cases).

#### Documentation

- `documents/USER_GUIDE.md`: new **Helicopters (FOCA 2015)** section
  between Movements table and Meteorology, covering FOCA category
  derivation, dispatch behaviour, and what is suppressed (APU and
  gate emissions).
- `documents/TRAJECTORY_DATA_SOURCES.md`: per-category trajectory
  parameter sources for the four FOCA helicopter categories (R22 POH,
  FOCA Appendix A, EC135 / AS355 / AS332L1 corroboration).
- `documents/RELEASE_NOTES_5.2.0.md`: full user-facing release notes.
- Restructured `documents/AUSTAL/AUSTAL_OPERATION.md`.

#### METAR meteo script

- `scripts/metar_to_alaqs_meteo.py` rewritten with multi-format
  support: `--source {auto,iem-csv,ogimet,raw}`, `--anchor-year-month`
  for synthetic year remapping, `--plots-dir`, `--coverage-floor 70%`,
  per-row validation, dedup, time-window filter. Internal `_COLUMNS`
  unchanged; downstream consumers untouched.

### Changed

#### AUSTAL `grid_writer_mode` default flipped to `hybrid`

The default `grid_writer_mode` is now `"hybrid"` (was `"time_indexed"`).
In hybrid mode, aircraft sub-sources receive one per-hour e-file per
hour with per-pollutant spatial weights; stationary sources keep a
single time-invariant e-file. The previous default (`time_indexed`)
collapsed all aircraft activity over the study window into one shared
spatial distribution, biasing per-pollutant dispersion: a cross-check
on a 144-hour campaign run found correlation 0.823 against the QGIS
plugin's AUSTAL output and a 6.1% deficit in total in-grid annual
mean concentration. The bias was attributable entirely to the
time-invariant spatial pattern (Monte Carlo at `qs=3` vs `qs=4`
contributed correlation 0.9999, well inside noise).

Changes:
- `austal_prep/config.py`: `grid_writer_mode` field default flipped.
  Docstring rewritten to describe all three modes accurately.
- `openalaqs_standalone/orchestrate.py`: function default flipped;
  new `--grid-writer-mode {legacy,time_indexed,hybrid}` CLI flag
  with default `hybrid`.
- `openalaqs_standalone/make_config.py`: function default and
  docstring flipped.

The hybrid writer code path itself (`write_grid_per_hour_aircraft`
in `austal_prep/writers/grid_files.py`, plus the per-pollutant
expansion logic in `austal_prep/runner.py`) was already present in
5.1.2 but exercised only via explicit opt-in. This release flips
the default so it ships activated.

Validation against plugin AUSTAL output (144-hour campaign,
`qs=3` both sides):

| metric                        | hybrid (this release) | time_indexed (prior) |
|-------------------------------|----------------------:|---------------------:|
| correlation at shift (0, 0)   |              0.999830 |             0.823    |
| max per-cell \|Δ\| (µg/m³)    |                 2.770 |           156.93     |
| mean per-cell \|Δ\|           |                 0.115 |             0.883    |
| peak position offset          |             same cell |       1-cell shift   |
| sum ratio (std / plugin)      |            1.0157 (+1.57%) | 0.9391 (-6.09%) |

The remaining +1.57% sum ratio is at the noise floor of source
splitting differences between the pipelines (plugin aggregates to
4 AUSTAL sources, standalone to 22 via `by_type_per_pollutant`).
Correlation is at the AUSTAL Monte Carlo noise floor (qs=3 vs qs=4
self-comparison gives 0.99992).

#### Other interface changes

- `SourceModule` emission methods now return
  `Dict[datetime, List[Emission]]` indexed by hour, not a flat list.
  Callers that iterated movements directly must walk the dict
  values; in-tree callers are updated.
- Plugin Point Sources form: new **activity unit** combobox between
  the emission rates and the geometry editor.
- `openalaqs_standalone` CLI: new
  `--grid-writer-mode {legacy,time_indexed,hybrid}` flag (default
  `hybrid`).

### Fixed

#### AUSTAL writer (`core/modules/AUSTALOutputModule.py`)

- **Multi-source zero-rate crash**. AUSTAL aborts with "Quelle ist
  nicht definiert nach Stunde H" when two consecutive exact-zero
  rates are emitted per source. Defensive `1e-30` floor and phantom
  sentinel cell added.
- **Date normalization**. `te` (end-of-time) field now shifts so
  dispersion starts at `yyyy-01-01 01:00:00`, mirroring the plugin's
  `set_normalized_date`.
- **Aircraft vertical sk-overlap weighting** (standalone path; plugin
  retains uniform 50 m bins for bit-match continuity). True-sk
  overlap distributes aircraft emission mass per-layer proportional
  to ground-cell overlap, matching the AUSTAL convention.
- **Per-pollutant aggregation strategy** `by_type_per_pollutant`:
  multi-pollutant stationary sources are split into single-pollutant
  sub-sources to avoid cross-pollutant leak through the AUSTAL source
  table.
- **Cell apportionment for gates**: `_polygon_cell_fractions` performs
  proper area-weighted apportionment of gate GSE + GPU emissions
  (was 100% on the first cell touched).
- **SCINOTAT** added to AUSTAL `os_options` to close a 673-cell
  gray-halo border in the QGIS gpkg display (cosmetic).

#### COPERT 5 parking (`core/tools/copert5.py`)

- **Distance unit bug**: UI shows distance in metres but the model
  treated it as kilometres, inflating non-exhaust emissions by 1000×.
  Now correctly divided by 1000.
- **Airport temperature** lookup in the parking emission factor
  (prior versions silently used 15 °C ISA regardless of study
  airport).

#### ADS-B trajectory classification (`core/tools/ads_b.py`)

- Sub-mode classifier now respects ICAO mode-switch altitudes for
  AP / CL / TO / IDLE; short approach segments were occasionally
  misclassified as climbout.

#### Geodetic length on multi-line geometries (`core/tools/spatial.py`)

- `geodetic_length_m()` now correctly handles `MultiLineString` inputs
  by summing per-line lengths. Previously raised on non-LineString
  geometries.

#### BFFM2 robustness (`core/tools/bffm2.py`)

- Twin-quadratic fit no longer crashes on degenerate engine EI tables
  (fewer than 3 anchor modes, or non-monotonic FF anchors); falls
  back to `mode_anchor` with a one-line warning.
- ISA-meteo override (`--isa-meteo` CLI flag, `use_isa_meteo=True`
  API) for explicit ambient-corrected comparisons against the
  plugin's CSV path. Bymode and helicopters immune; BFFM2 shows
  5–34% spurious deltas vs the plugin without the flag.

#### Standalone defensive fixes (`openalaqs_standalone/`)

- **`apu_code=2` length-proportional placement** (`distribute.py`,
  `compute_movements.py`). Movements flagged `apu_code=2` (APU
  running both at gate and on taxi) now distribute APU emissions
  along the taxi trajectory in proportion to per-segment length
  rather than collapsing all mass into segment 0. Mass-conservative
  across all branches.
- **Defensive missing-table handling in `extract_sources`**. All
  five `_extract_*` functions (roadways, parking, gates,
  point_sources, area_sources) now wrap their initial `SELECT *
  FROM shapes_<table>` in `try/except sqlite3.OperationalError`,
  log a one-line warning, and return `[]`. Previously two of the
  five (roadways, parking) crashed the pipeline on missing tables.
- **Defensive empty-`sources_df` handling in `orchestrate`**. The
  line `f"({dict(sources_df.source_type.value_counts())})"` no
  longer crashes when `extract_sources` returns an empty DataFrame.
- **Continuous-timeline timestamp derivation in `runner`**. New
  `_derive_timestamps()` helper builds a continuous hourly range
  from `emissions_df.timestamp.min()..max()`. The previous inline
  derivation dropped internal gap-hours, causing AUSTAL to abort
  with "Quelle ist nicht definiert nach Stunde H" at the first
  uncovered hour. Downstream `build_emission_rates_fast` zero-fills
  missing rate cells; `load_meteo` substitutes AUSTAL-default
  sentinels for missing meteo hours.

#### Cross-platform template build

- `tools/template_build/generate_templates.py` uses
  `sqlalchemy.engine.URL.create()` to build the sqlite URI (was
  hand-rolled string concatenation). Fixes 36 OperationalError
  failures on Windows OSGeo4W pytest related to backslash-in-URI.

### CI / Test infrastructure

- `pyarrow>=14.0` added to `requirements.txt` (parquet I/O for the
  `openalaqs_standalone` subprocess in
  `tests/test_austal_prep_hybrid_mode.py`).
- `tests/data/AIRPORT_A/{AIRPORT_A,AIRPORT_A_out}.alaqs` migrated from
  v1 to v2 schema using `scripts/migrate_alaqs.py
  --refresh-reference-data`, with `shapes_point_sources` rebuilt in
  template column order.
- `open_alaqs/core/tools/create_output.py` `shapes_point_sources`
  copy refactored to use explicit column names in SELECT and INSERT
  (previously a hardcoded 22-placeholder `VALUES` list against an
  implicit-positional target, which broke after the v2 schema added
  `activity_unit`).
- Two ANP tests in `tests/test_emission_calculator_service.py` marked
  `@pytest.mark.xfail(strict=True)` pending regeneration of
  `ANP_emissions_table_by_aggregation_co.csv` against the 5.1.2
  start-emission keying fix. Tracked for 5.2.1.

### Removed

- Legacy `default_helicopter_engine_ei` table (replaced by
  `default_helicopter` + `default_helicopter_engines`). Affected
  studies are migrated automatically by `scripts/migrate_alaqs.py`.
- Stale `.DS_Store` committed in earlier releases under
  `open_alaqs/core/`.
- Per-movement and per-segment diagnostic parquets in
  `openalaqs_standalone/orchestrate.py` (`write_per_movement_diag`
  removed; cell-diag env-var gate retained as opt-in).

### Migration

To bring a 5.1.x study forward to 5.2.0:

```
python3 scripts/migrate_alaqs.py path/to/your.alaqs \
    --refresh-reference-data \
    --drop-extra-columns
```

The migrator detects whether `shapes_point_sources` already has
`activity_unit` and whether the `default_helicopter` /
`default_helicopter_engines` tables exist, applies the v2 changes in
place, and writes a `.bak-<timestamp>` backup. See the
**Helicopters (FOCA 2015)** section of `documents/USER_GUIDE.md` for
FOCA dispatch behaviour post-migration.

### Validation

- `training_v3` (15-movement reference study, 13 fixed-wing + 2
  helicopter): bymode NOx = 29.884658 kg, unchanged across all
  release candidates.
- Cross-method 90/90 bit-identical against the CAEP14 reference
  on a fresh build (training_v3, three methods).
- 144-hour LFSB v3 campaign: standalone-vs-plugin AUSTAL output
  correlation 0.9998 (was 0.823 in `time_indexed` default).
- 53 standalone tests pass on Linux; 402 QGIS-required tests pass on
  the CI docker matrix (1 known stale-fixture failure tracked for
  5.2.1, plus 2 xfailed ANP tests).

## [5.1.2] - 2026-05-30

### Data updates

- `database/data/default_aircraft.csv`: applied APU Tier 2 backfill for
  7 ICAOs (H25B, H25C, HA4T = Honeywell GTCP 36-150; BCS1, BCS3 =
  Honeywell 131-9; B731 = Garrett GTCP85-129; B74D = Garrett GTCP 660),
  reducing NULL `apu_id` count from 1764 to 1757 rows. Each backfilled
  ICAO maps to an existing row in `default_aircraft_apu_ef` with full
  fuel/CO/HC/NOx/SOx/PM10 emission factors. Decision rules + per-ICAO
  citations in `documents/APU_TIER2_RESULTS.md`. The same backfill is
  baked into `core/templates/project.alaqs`.

### Documentation

- `documents/USER_GUIDE.md` Point sources section refreshed for v2:
  describes `annual_activity` + `activity_unit` (replacing
  `units_per_year`), the 7 default categories (added Stationary IC
  Engine), the three named profiles (`heating_season`,
  `cooling_season`, `business_hours`), and the v2 emission formula.
- `documents/VALIDATION_GUIDE.md` new: complete validation runbook
  (V1-V5) for CAEP14 reference and campaign-study targets, including
  a Known regression patterns section that documents the 8 regression
  modes observed during the build cycle.
- `documents/APU_ASSIGNMENT_WORK.md`, `documents/APU_TIER2_RESULTS.md`,
  `documents/apu_tier2_backfill.sql`: APU research record now part of
  the package (was session-local).

### Build baseline
This release is built directly on top of the validated ASU plugin tree
(commit working state with helicopter FOCA 2015 dispatch, AUSTAL series.dmna
fixes for zero-rate sources, COPERT 5 parking distance unit fix, ADS-B
sub-MSL handling, BFFM2 power overshoot tolerance, MultiLineString
geodetic length, aircraft-keyed start emissions, helicopter table guards
in the standalone). Every file in `open_alaqs/` is byte-identical to the
validated tree except for the v2 point-source schema additions
(`PointSources.py`, `SourceModule.py`, `default_stationary_*.csv`,
`ui_point_sources.{ui,py}`, `metadata.txt`, the two template `.alaqs`
files, the `default_aircraft.csv` B731/B74D backfill) and the removal of
the internal `core/diag.py` debug module and its two import hooks. The
upstream `eurocontrol-asu/open_alaqs` 5.1.1 release is the long-term
target for upstreaming these v2 additions; this build ships the
validated state intact so existing users see the same calculation
outputs they have already validated.

Point-sources v2 schema additions, an integrated `openalaqs_standalone`
QGIS-free pipeline as a top-level sibling of `open_alaqs/`, and quality
fixes for `default_aircraft`. Backward compatible: legacy v1 studies
continue to load and calculate; existing rows are flagged
`deprecated=1` for opt-in migration.

### Added

- `openalaqs_standalone/` top-level package: QGIS-free emission
  pipeline (30 Python modules, ~46 MB including CAEP14 validation
  fixtures and reference data). Same emission math as the plugin
  (bymode, BFFM2, MEEM); runs without QGIS or PyQt5. Suitable for
  headless / CI / cluster use, batched campaigns, and validation
  against the canonical CAEP14 reference (`training_v3.alaqs`).
  Opt-in Reference A NOx ambient correction via
  `--apply-nox-corrections` (default off; preserves existing
  std-vs-plug bit-identity).
- `austal_prep/` top-level package: writer/helper modules for
  generating AUSTAL `series.dmna`, `austal.txt`, and meteorological
  inputs from a standalone emissions run.
- Point-sources v2 schema columns on `default_stationary_ef`:
  `activity_unit`, `reference`, `deprecated`,
  `recommended_month_profile`, `recommended_day_profile`,
  `recommended_hour_profile`. Surfaced in the plug Point Sources
  form as a read-only "Activity unit" line and pre-selected
  temporal profile dropdowns.
- Point-sources v2 schema column on `shapes_point_sources`:
  `activity_unit` (per-source override; NULL = inherit from EF row).
- New `Stationary IC Engine` source category (`category=6`) in
  `default_stationary_category`. Pairs with `activity_unit='hr'`.
- 11 new AP-42 1.4-1 natural-gas combustion emission factor rows
  in `default_stationary_ef` (oids 51-61, category=2, types 100-110)
  covering large wall-fired (uncontrolled pre-NSPS / post-NSPS /
  low-NOx / FGR), tangential-fired (uncontrolled / FGR), small
  boilers (uncontrolled / low-NOx / LNB+FGR), residential, and
  EMEP 1.A.4 commercial cross-reference. All carry
  `activity_unit='1000_m3'` and
  `recommended_month_profile='heating_season'`.
- 3 new AP-42 3.3 / 3.4 stationary internal combustion engine rows
  in `default_stationary_ef` (oids 62-64, category=6, types 1-3):
  Diesel >600 hp Prechamber, Diesel >600 hp Open-Chamber, Diesel
  <600 hp. All carry `activity_unit='hr'` and `recommended_day_profile`
  / `recommended_hour_profile='business_hours'`.
- 3 named temporal profiles shipped in `project.alaqs` and
  `inventory.alaqs` templates and INSERT-OR-IGNORE'd into existing
  studies by Phase 3 of `scripts/migrate_alaqs.py`:
  `heating_season` (winter-peaked month, flat day/hour),
  `cooling_season` (summer-peaked month, flat day, afternoon-peaked
  hour for AC load), `business_hours` (flat month, weekday-weighted
  day, 07-19 active hour). Idempotent on profile_name.
- `scripts/migrate_alaqs.py` Phase 3: point-sources v2 hooks
  (temporal-profile INSERT-OR-IGNORE + optional deprecated-pin
  report). Two new CLI flags:
  - `--skip-point-sources-v2` (default off; skip the profile insert).
  - `--report-deprecated-pins [PATH]` (off by default; emit a CSV
    identifying in-study `shapes_point_sources` rows whose EF
    fingerprint matches a `deprecated=1` row in
    `default_stationary_ef`, with warnings for the misnamed
    "Industrial" natural-gas row and the unit-incompatible legacy
    diesel row).
- `scripts/migrate_alaqs_gui.py` Phase 3 group box: two checkboxes
  exposing the new flags with tooltips.
- B731 (Boeing 737-100) and B74D (Boeing 747-400D Domestic)
  reference data backfilled in `default_aircraft.csv`: name,
  manufacturer, mtow per ICAO Doc 8643.

### Changed

- `core/interfaces/SourceModule.py`: parameter
  `annual_total_operating_hours` renamed to `annual_activity` in
  `getEmissionsForTimePeriod` and `getRelativeActivityPerHour`.
  Mechanical rename; all internal callers pass positionally. The
  unit pairing now lives explicitly on the EF row's
  `activity_unit` column. The arithmetic is unchanged.
- Plug Point Sources form (`ui/ui_point_sources.{ui,py}`): the
  "Units Per Year" label is now "Activity per year"; a new read-only
  "Activity unit" field surfaces the EF row's unit. When an EF is
  selected, the form pre-selects the recommended month / day / hour
  profiles in the corresponding dropdowns (user can override).
- 50 legacy `default_stationary_ef` rows are flagged `deprecated=1`
  with `activity_unit` and `reference` backfilled by a category /
  substance / description heuristic. The rows remain functional and
  no calculation changes; the flag is informational only and drives
  the new migration report.

### Fixed

- `core/tools/copert5.py`: COPERT 5 parking emission factors were
  applied with the `travel_distance` field treated as km, but the UI
  labels it in metres. Pre-fix, every stored `*_gm_vh` was ~1000x too
  high. Distance is now divided by 1000 before the lookup.
- `core/tools/ads_b.py`: ADS-B trajectory mode classification used
  literal equality `z_m == 0` to decide TO vs CL, which silently
  failed at airports below MSL (e.g. Rotterdam EHRD at z=-4.57 m
  classified every ground-roll point as CL). Changed to `z_m <= 0`.
- `core/tools/twin_quadratic_fit_method.py`: small floating-point
  overshoots in power_setting (e.g. 1.01 from BFFM2 derivation under
  non-ISA conditions) raised `ValueError`, aborting the whole
  movement. The function now accepts up to 1.05 and clamps to 1.0
  with a logged warning; >1.05 still raises.
- `core/MovementEmissionCalculator.py`: two fixes:
  (1) start emissions are now keyed by aircraft (which carries the
  group) instead of engine (which can be shared across groups);
  (2) BFFM2 `ValueError` from the twin-quadratic fit is caught and the
  calculation falls back to the mode-anchor EI path instead of
  aborting the whole study.
- `core/EmissionCalculation.py`: warning when `tbl_InvMeteo` is empty,
  to make it clear why BFFM2 output reverts to ISA defaults instead
  of the configured meteo.
- `core/tools/spatial.py`: geodetic length computation now handles
  MultiLineString and GeometryCollection inputs (previously returned
  zero length for any clipped polyline that re-entered the same cell,
  silently dropping mass for affected segments).
- AUSTAL multi-source `series.dmna` writer (`core/modules/AUSTALOutputModule.py`)
  regressed against upstream 5.1.1 — three battle-tested fixes restored:
  - **Zero-rate floor**: per-source rates of exactly `0.000e+00` mid-run
    triggered `*** Grid source "NN" not available! (TalSrc.SrcCrtPtl.14)`
    abort the next hour. Rates are now floored at `1.0e-30` (~3.2e-26 g
    per slot over a year of zeros, below numerical precision).
  - **Back-filled e-files**: zero-mass hours now write phantom single-cell
    Eq weights with per-file `_start_time` / `_end_time` derived from the
    hour index (avoids `*** File "...e0001.dmna" [...] not valid at 00:00:00!`).
  - **Wind direction sentinel**: `WindDirection == 0` with `WindSpeed > 0`
    is re-encoded to AUSTAL's "missing" sentinel `999`, suppressing the
    AUSTAL warning *"Datenzeilen mit Windrichtung gleich 0 und
    Windgeschwindigkeit groesser 0"*.
- `openalaqs_standalone.movements.get_helicopter` and
  `get_helicopter_engine_type` now treat absence of
  `default_helicopter` / `default_helicopter_engines` as "no
  helicopters in this study" (every aircraft is fixed-wing) rather
  than crashing with `OperationalError: no such table`. Lets the
  standalone run cleanly against the upstream `example/training`
  fixture, which ships without helicopter tables.
- `openalaqs_standalone aircraft --gpkg-out` removed. The argument
  was unused (a previous module rename had left a broken import) and
  its output duplicated what the `austal` subcommand already
  produces under `<out>/inventory_gpkgs/` via the
  `inventory_gpkg.write_pollutant_gpkgs` API. Users wanting
  gpkg outputs should run `austal`.

### Migration

For an existing study, run:

```bash
python3 scripts/migrate_alaqs.py study.alaqs --refresh-reference-data --report-deprecated-pins
```

The script adds the v2 columns, refreshes the 9 safe reference
tables from CSV, inserts the 3 named profiles, and writes
`migration_<basename>.csv` listing every in-study point source
pinned to a deprecated EF row with a recommended replacement.

Tested end-to-end against a multi-source legacy study fixture
(thousands of movements, dozens of in-study point sources): 7 schema
additions, 14 new EF rows, 3 profiles per `user_*_profile` table
inserted, every in-study source flagged in the migration report with
its recommended replacement, including the LOW-NOX-BURNER warning on
sources pinned to the misnamed legacy Industrial Natural Gas row.
Idempotent re-run: 0 changes.

## [5.1.1] - 2026-05-10

Hotfix release from EHRD (Rotterdam) integration testing. Adds per-receptor compliance evaluation against EU Directive 2024/2881 (binding from 1 January 2030) and fixes several AUSTAL writer/reader correctness issues, plus UX improvements around result-button gating and error reporting.

### Added

- New `ComplianceReportOutputModule`. Reads `<substance>-tmpa.dmna` files from the AUSTAL work directory and produces a per-receptor PASS/FAIL table against EU Directive 2024/2881 limit values applicable from 1 January 2030. Reportable substances: PM10, PM2.5, NO2, NOx (ecosystem), SO2. Threshold values verified against the official directive (Annex I, Section 1) and the EEA Air Quality Status Report 2025. CSV export available. CO/HC/CO2 are explicitly excluded with an explanatory note in the dialog header.
- Receptor CSV picker in both ALAQS and "Generate from CSV" input modes. ALAQS mode uses a 3-tier priority chain: CSV -> `shapes_receptor_points` table in the .alaqs database (filtered to `instudy != 'N'`) -> empty. CSV mode uses the receptor CSV picker only.
- NOTALUFT (per-hour series) checkbox on the Output Mode row. Required to produce per-receptor `-tmpa.dmna` files that the new Compliance Report and rewritten Plot Time
## [5.1.0] - 2026-05-09

Performance and correctness refactor of the calculation and AUSTAL
output paths. Inventory totals match prior versions bit-for-bit; AUSTAL
output now correctly includes stationary-source contributions that the
previous writer silently dropped (validated against
`example/training/training_validation_reference.xlsx`).

### Added

- Vectorised emission API. `Source.getHourlyActivityVector` produces
  the full year of per-hour activity in one numpy operation; stationary
  source modules pre-compute the cache once per run and read it with
  O(1) lookups during the time-major loop. Replaces 8760 scalar
  `getRelativeActivityPerHour` calls per source.
- Time-indexed AUSTAL writer (`AUSTALOutputModule`). Stationary sources
  are aggregated by type and emitted as four AUSTAL source slots in a
  hybrid `series.dmna` alongside the existing per-hour movement slot.
  Per-source spatial weights are computed once via
  `core/tools/austal_helpers.compute_cell_weights`.
- DataFrame data layer (`core/tools/sources_df.py`) backing the
  AUSTAL writer.
- Leap-year sanity warning when `[start_dt, end_dt]` does not cover a
  full calendar year.

### Changed

- AUSTAL calc grid is now the em grid plus
  `DEFAULT_CONCENTRATION_GRID_FACTOR` cells of halo on every side
  (44×44 for a 40×40 em grid). Sources sit centred inside the calc
  grid with symmetric 2-cell buffer. The em grid sits exactly inside
  the conc raster.
- Emission and concentration QGIS layers are now exported in the
  project UTM zone instead of EPSG:3857. Cells render as true
  `dd × dd` m squares; the cos(lat) distortion at high latitudes is
  gone.
- `EmissionsQGISVectorLayerOutputModule` and
  `ConcentrationsQGISVectorLayerOutputModule` keep working data in
  EPSG:3857 / UTM respectively and project at output time only.
- `ContourPlotVectorLayer` accepts an optional `epsg=` argument.

### Fixed

- Stationary contributions (especially `PointSources`) reach the AUSTAL
  output. The previous writer's `getEfficiencyXY` returned 0 for
  zero-area geometries (points), silently dropping those sources from
  `series.dmna` while keeping them in the inventory CSV. Validated
  against the training reference: stationary totals match within
  rounding (<0.025%); inventory CSV grand totals match exactly.

### Removed

- `_grid_writer_mode` setting and the legacy per-hour AUSTAL writer
  path (`writeInputFile` / `writeTimeSeriesFile`). Time-indexed mode
  is now the only writer.
- `_use_vectorised_path` flag. The vectorised activity-vector cache
  is the only path.

## [5.0.1] - 2026-05-06

Patch release covering two correctness bugs in the AUSTAL dispersion
output of 5.0.0 and a set of documentation corrections. No file-format
or API changes; existing 5.0.0 `.alaqs` files are loaded unchanged.

> **Action required for 5.0.0 dispersion users:** any AUSTAL run made
> with 5.0.0 has a vertical-grid mismatch that produced ~7x-too-low
> ground concentrations. Re-run with 5.0.1 before reporting numbers.

### Fixed

- **AUSTAL vertical grid mismatch** in `AUSTALOutputModule.py`. The
  per-source `e000N.dmna` files were written with a uniform 50 m
  first cell (`sk` from `Grid3D.getResolutionZ()`), while the calc
  grid declared in `austal.txt` omitted `sk` and therefore used the
  AUSTAL built-in default
  `0 3 6 10 16 25 40 65 100 150 200 300 400 500 600 700 800 1000 1200 1500`
  (3 m first cell). Ground-level road and parking emissions were
  released uniformly into the first 50 m of atmosphere instead of
  0–3 m, suppressing near-source ground concentrations by roughly a
  factor of 7. The per-source `sk` is now written from the AUSTAL
  default explicitly.
- **Concentration GPKG spatial alignment** in
  `ConcentrationsQGISVectorLayerOutputModule.py`. Three connected
  issues caused the QGIS-built GPKG of `y00a` output to disagree
  with the underlying AUSTAL grid: `_data_cells` was built from the
  `.alaqs` DB grid plus a hardcoded halo and ignored the y00a
  header; `process()` iterated y00a cells with `delta = 250` in raw
  EPSG:3857 units while polygons were ~413 raw units wide,
  producing Point-in-polygon binning that summed multiple y00a
  cells into one polygon; and the contains() lookup was
  unnecessary. Fixed by reading `xmin/ymin/delta/hghb` from the
  y00a header, building `_data_cells` in absolute UTM, mapping y00a
  cells 1:1 to data_cells via direct array assignment, and
  reprojecting to EPSG:3857 only at the final `endJob()` step.
  Verified on a synthetic single-source test: 19 nonzero polygons,
  cell-by-cell match against the y00a DMNA.

### Documentation

- **Activity Profiles section** in `documents/USER_GUIDE.md` rewritten.
  The previous description claimed profile values were [0, 1] activity
  multipliers and that zeroing a period deactivated the source. Both
  are wrong: profiles are non-negative shape factors, and the internal
  calendar-weighted normalisation redistributes mass to non-zero
  periods, leaving the annual total unchanged. The new section gives
  the multiplicative formula explicitly and points users at
  `unit_year` / `ops_year` for actual reductions.
- **BFFM2 limitations** in `documents/BFFM2_validation/BFFM2.md`:
  the straight-line trajectory limitation applies only to standard
  ANP profiles. ADS-B `course = CUSTOM` profiles can describe
  arbitrary curved trajectories.
- **User Guide Create Output File section** documents the ADS-B
  Data (Optional) widget and the ADS-B CSV column schema sourced
  from `open_alaqs/core/tools/ads_b.py:validate_adsb_file`.
- **CHANGELOG Compatibility subsection** added to the 5.0.0 entry.
  Lists primary CI targets (QGIS 3.40.15 LTR and 3.44.9) and notes
  QGIS 4.x as experimentally supported.

### Assets

- `emissions-calculation.png` and `generate-emissions-inventory.png`
  re-captured against the current 5.0.0 UI (the previous shots
  pre-dated the ADS-B Data widget and the reorganised
  Configuration tab).
- `gates.PNG` removed: byte-for-byte duplicate of `gates.png`,
  not referenced from any document.

## [5.0.0] - 2026-04-30

First stable release after the rebuild. The 5.0 line is not
backwards-compatible at the file-format level with the 4.x series — see the
**Migration** section below for how to bring an old `.alaqs` study forward.

### Compatibility

- **QGIS 3.x (LTR / latest)** — primary supported targets. The CI matrix
  runs the test suite against the QGIS Docker images
  `qgis/qgis:3.40.15-noble` (LTR) and `qgis/qgis:3.44.9-noble` (latest)
  for every PR.
- **QGIS 4.x (experimental)** — the plugin has been used end-to-end on
  QGIS 4.x development builds throughout 2026 and is functional there.
  QGIS 4.x is not yet covered by automated CI; users running on 4.x
  builds are invited to report issues against this repository.

### Added

- **`scripts/migrate_alaqs.py`** — CLI tool that rewrites a legacy 4.x-era
  `.alaqs` file in place against the current canonical schema. Supports two
  phases: (1) schema migration (add/drop tables and columns to match the
  reference template), (2) optional reference-data refresh (replace the
  contents of `default_*` tables with shipped CSVs). Handles the SpatiaLite
  metadata view and trigger dependencies that the legacy file format brings
  along, so files written with SpatiaLite 4.x or earlier migrate cleanly.

- **`scripts/migrate_alaqs_gui.py`** — PyQt5 wrapper around the CLI for users
  who prefer a graphical interface. Exposes every CLI flag, surfaces the
  migration log live, and runs the migration in a worker thread so the UI
  stays responsive.

- **`documents/AUSTAL/AUSTAL_OPERATION.md`** — operating guide for the
  in-plugin AUSTAL Dispersion Analysis dialog. Covers the executable
  selection, input-file strategy (existing files / from inventory / from
  CSV), grid configuration, execution, and result visualisation in step
  order.

- **CAEP/14 emission-index database** validated against ICAO EEDB v31.
  The bundled `default_aircraft_engine_ei` table now
  matches the EEDB v31 anchors to 0% drift for every engine that appears in the
  AIRPORT_A test fixture (see `tests/data/AIRPORT_A/AIRPORT_A_CAEP14_comparison.xlsx`).

- **`tests/data/AIRPORT_A/`** new test fixture (Rotterdam-shaped airport
  with two engines: 01P20CM128 LEAP-1A26/26E1 and 11GE144 CF34-10E5A1),
  used to lock the bymode and BFFM2 emission paths against external
  references.

- **`example/training/training_validation_reference.xlsx`** — paired-column
  reference spreadsheet validating the three plugin emission methods
  (bymode, BFFM2 trajectory, BFFM2 anchor) against equivalent CAEP/14
  computations. Drift is documented per-pair (~0% bymode, ~2-3% BFFM2 NOx,
  <1% BFFM2 CO/HC).

### Changed

- **Emissions vector layer output now reprojects the receptor grid to
  EPSG:3857** in `EmissionsQGISVectorLayerOutputModule.beginJob`. The grid
  is built in local UTM (so user-supplied resolutions are honoured to ~2%
  on the ground), then reprojected so source/emission geometries — which
  are stored in EPSG:3857 throughout the rebuild — can be intersected in
  matching CRS. As a side effect, individual cell sums shift by ~1.5%
  relative to the pre-rebuild output because emissions redistribute
  across the projected cell footprints; aggregate totals are unchanged.

- **Movements CSV legacy compatibility** — `inventory_insert_movements`
  now strips the trailing `domestic` column case-insensitively when it
  detects a 21-column header (the pre-rebuild export). Previously this
  silently dropped `gate_emissions_code` from column 13 onwards, which
  would inflate emissions because the default `gate_emissions_code=1`
  re-enabled GSE on every movement. Affects users importing CSVs from
  pre-5.0 exports.

- **`SQLSerializable._recreate_table` → `recreate_table`** (made public).
  Three call sites updated. Part of the schema-template registry work
  needed for `tools/template_build/generate_templates.py` to apply
  migrations consistently across all 24 SQLSerializable subclasses.

- **`default_aircraft.engine_count` is now `TEXT` (was `INTEGER`)** to
  accommodate non-numeric engine-count markers (e.g. `"C"` for combined
  rotorcraft entries) that appear in some EEDB rows.

- **`default_aircraft_engine_ei` schema realignment** — column count is 32
  (one fewer than the 33-column 4.x baseline) after dropping the legacy
  `pm10_prefoa3` field which was not used anywhere in the runtime. Column
  ordering was also realigned with the canonical template. Rows in
  legacy files are migrated transparently by `--drop-extra-columns`.

- **Dual-mode BFFM2** — the BFFM2 path accepts a `bffm2_ff_source` config
  field (`trajectory` default, or `mode_anchor`). Exposed in the Generate
  Emission Inventory dialog via a dropdown.

- **Create Output dialog "Advanced Options" group removed** — the Method
  dropdown (with "ALAQS" as the sole choice), Towing Speed, and Vertical
  Limit fields have been removed. Method was never routed to any consumer,
  Towing Speed was written to a dict key no downstream code read, and
  Vertical Limit wrote to a DB column nothing queried — the actual LTO
  ceiling is `EmissionCalculatorService.vertical_limit_m = 914.4` m (CAEP
  standard), hardcoded at the calculation boundary.

### Removed

- **18 legacy 4.x-era tables** are no longer part of the canonical schema
  and are dropped on migration with `--drop-extra-tables`. Listed for
  reference: `default_aircraft_registrations`, `default_apu_ef`,
  `default_change_log`, `default_class_break`,
  `default_cost319_vehicle_fleet`, `default_dictionary`,
  `default_grid_definition`, `default_layer_definition`,
  `default_merge_definition`, `default_pollutants`,
  `default_table_updates`, `default_vehicle_co_ef`,
  `default_vehicle_hc_ef`, `default_vehicle_nox_ef`,
  `default_vehicle_pm10_ef`, `shapes_aircraft_tracks`, `user_stand_ef`,
  `user_taxiroute_aircraft_group`. The COPERT5 vehicle EF data is now
  consolidated in the single `default_vehicle_ef_copert5` table.

- **Legacy columns** dropped on migration with `--drop-extra-columns`:
  `geometry_columns.type`, `virts_geometry_columns.type` (SpatiaLite 2.x
  metadata column), `shapes_point_sources.type`,
  `shapes_parking.{park_time, vehicle_heavy, vehicle_light, vehicle_medium}`,
  `shapes_roadways.{vehicle_heavy, vehicle_light, vehicle_medium}`,
  `user_aircraft_movements.{aircraft_registration, domestic}`,
  `default_aircraft_engine_ei.pm10_prefoa3`.

### Fixed

- **Migration of legacy SpatiaLite metadata** (`scripts/migrate_alaqs.py`)
  — pre-fix, a `--drop-extra-columns` run on a 4.x-era file would abort
  with `error in trigger ggi_<table>_geometry: no such table:
  main.geometry_columns` because SpatiaLite ships dependent views (`vector_layers`,
  `geom_cols_ref_sys`) and triggers (`ggi_*_geometry`,
  `geometry_columns_*_insert`) whose bodies reference the metadata
  tables. The migrator now snapshots and recreates the dependent views
  and triggers around the column-drop step. Stale rows in
  `geometry_columns` referencing dropped tables are also cleaned up so
  QGIS does not see phantom layers when opening the migrated file.
  Regression test:
  `tests/test_migrate_legacy_spatialite_metadata_regression.py`.

- **Profile product normalisation** —
  `SourceWithTimeProfileModule.getRelativeActivityPerHour` now divides by
  the calendar-weighted mean of (hour × weekday × month) over the inventory
  year. Profiles whose mean was not exactly 1.0 previously rescaled the
  annual emission silently away from `EF × unit_year`. Profiles authored to
  the OpenALAQS template convention (mean = 1.0) are unchanged byte-for-byte.

- **`instudy='0'` filter** — sources marked excluded from the study via the
  `instudy` column are now filtered out at calculation time. The column had
  been declared in the schema for roadways, parking, gates, point sources,
  area sources, and runways but was never read by any module — the rows
  were silently included in totals.

- **`Source.__init__` profile-name aliasing** — Source rows now correctly
  read `hourly_profile`, `daily_profile`, and `monthly_profile` from the
  database. A key mismatch had caused the loader to fall back to the
  default profile silently for any source where the user had set a
  non-default value.

- **AmbientCondition NULL handling + METAR VRB winds** —
  `AmbientCondition.__init__` now uses explicit numeric defaults for every
  field instead of returning `None` on empty cells. The METAR-to-meteo
  converter writes `999` (AUSTAL calm-variable convention) for VRB winds
  instead of empty string. Together these prevent a `TypeError: must be
  real number, not NoneType` crash in `AUSTALOutputModule` on inventories
  with VRB METAR observations.

- **Parking cold-start at trip scale** — the COPERT5 cold-start contribution
  is now applied once per parking trip rather than once per road segment
  when `parking_include_cold_start=True`. Default behaviour (cold start
  off) is unchanged.

- **Taxi Mach state-leak isolation** —
  `TaxiingEmissionCalculator.calculate_emissions` now forces
  `mach_number = 0.0` for taxi operations. The shared `method["config"]`
  dict was being mutated per flight segment by `FlightEmissionCalculator`,
  leaking the previous segment's terminal Mach (typically 0.15-0.40) into
  taxi BFFM2 lookups and producing 0.5-3% under-prediction on taxi fuel
  flow. The CAEP/14 BFFM2 formulation uses M=0 for ground operations.

- **Climbout installation correction** — `MovementSourceModule` CAEP/14
  installation correction for Climbout corrected from 1.012 to 1.013 (the
  1.012 override disagreed with the `bffm2.py` docstring, comment, and
  default).

- **MES double-count fix** — single-engine taxi main-engine-start emissions
  are now added exactly once per movement instead of once per taxi segment
  inside the MES window. Affects movements with `gate_emissions_code=1`
  AND a non-null `set_time_of_main_engine_start_after_block_off_in_s` (or
  the before-takeoff variant) AND multi-segment taxi routes.

- **Gate emissions gating** — `MovementSourceModule` now forwards the
  movement's `gate_emissions_code` to the gate emissions path, so `code=0`
  movements no longer leak POLYGON-geometry entries.

- **Stop-and-go engine count** — stop-and-go emissions now multiply by
  `number_of_engines`, matching the convention used for taxi and queuing
  time. Affects movements with `number_of_stop_and_gos > 0`; no effect on
  engine-only validation scope where stops are zeroed out.

- **CO/HC interpolation alignment with CAEP/14** — in the standard
  SL/HL-intersection case, EI now snaps to the horizontal mean value for
  any segment fuel flow above the APP anchor (SAE AIR-5715 slope-to-mean-value
  rule). The previous smoothed step disagreed with CAEP/14 by up
  to 8× EI at warm-humid AP-anchor conditions.

- **Log-noise suppression** — `OutputModule`,
  `TableViewWidgetOutputModule`, and `AUSTALOutputModule` no longer log
  ERROR for zero-valued placeholder emissions synthesised for empty
  periods. Real missing-geometry bugs still surface.

- **AUSTAL diagnostic level + day-window correction** —
  `checkTimeIntervalinResults` now logs at ERROR level (was DEBUG) when
  `series.dmna` and `austal.txt` files disagree. `checkHoursinResults`
  warning text and `end_date` assignment are now consistent at start +
  23 h (AUSTAL convention: a day is 24 inclusive timestamps from
  01:00..00:00).

- **Below-MSL airport elevation entry** — `spinBoxAirportElevation` and
  `spinBoxAirportTemperature` now declare explicit `minimum` properties.
  Below-MSL airports (EHRD, EHAM, LLEY, etc.) and cold-climate annual
  means now round-trip correctly. Without the minimum, Qt clamped any
  negative value to 0 silently.

- **CSV receptor altitude optional** — the receptor CSV loader now accepts
  a 3-column file (`id, longitude, latitude`) without silently producing
  an empty GeoDataFrame. Default receptor breathing height (1.5 m) is
  applied downstream by `AUSTALOutputModule.getGridXYFromReferencePoint`.

### Migration

To bring a 4.x-era `.alaqs` file forward:

```
python scripts/migrate_alaqs.py path/to/your.alaqs \
    --drop-extra-tables \
    --drop-extra-columns \
    --refresh-reference-data \
    --refresh-include-user-extensible
```

`--refresh-include-user-extensible` overwrites `default_aircraft`,
`default_aircraft_engine_ei`, and 5 other "user-extensible" tables with
the shipped reference data; drop this flag if your study has bespoke
entries you want to preserve. The migrator writes a `.bak-<timestamp>`
backup before any change and rolls back on error, so the source file is
safe.
