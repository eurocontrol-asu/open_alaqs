# Upgrading from an earlier version

This page is for users who open a study made with an earlier version of OpenALAQS. It lists which results change and how to update the study file.

- [Upgrading from 5.4.4](#upgrading-from-544)
- [Upgrading from 5.4.3](#upgrading-from-543)
- [Upgrading from 5.4.2](#upgrading-from-542)
- [Upgrading from 5.4.1](#upgrading-from-541)
- [Upgrading from 5.4.0](#upgrading-from-540)
- [Upgrading from 5.3.x](#upgrading-from-53x)

## Upgrading from 5.4.4

The release after 5.4.4 changes the default gate (GSE and GPU) emissions, the GSE application and the meteorology written for AUSTAL. The full list is in the [`CHANGELOG`](../../CHANGELOG.md); the data and their assumptions are described in [Ground support equipment](../methods/GROUND_SUPPORT_EQUIPMENT.md).

- **Regenerate METAR meteo files before an AUSTAL run.** Files written by `scripts/metar_to_alaqs_meteo.py` before this version use `999` for a calm, a variable wind *and a missing direction*, and carry the last wind forward into hours without a report. The AUSTAL writers now read `999` with wind as a variable wind (a random direction) and an empty direction as an hour without data, so in an old file a missing direction becomes a variable wind and a forward-filled hour stays valid. Regenerate the file from the METARs with the new script; see [the converter's README](../../scripts/README_metar_to_alaqs_meteo.md). The new default night table (`--night-rule baseline`) and the Pasquill day and night (`--day-night pasquill`) also change the stability class in some hours; `--night-rule sky_eps --day-night horizon` keeps the night correction and day-night switch of 5.4.4; it reproduces those classification choices only, not the old files: the wind, the gaps and what is written for AUSTAL follow the new rules either way.
- **AUSTAL meteorology.** `series.dmna` is now written with AUSTAL's own rules for calms, variable winds, low winds and gaps (see [How the meteorology is written](DISPERSION_AUSTAL.md#how-the-meteorology-is-written)). Results change for runs whose meteorology has calms, speeds below 0.75 m/s, variable or missing directions, or gaps; hours without meteorology, including the hours added to complete the first and last day, are invalid hours that AUSTAL leaves out. An empty wind speed is no longer a calm, and an empty wind direction is no longer north. A row without an Obukhov length is still neutral. With **Include Mixing Height**, a row without a mixing height (or with one outside 0.05 m to 10 km) is written as hm = 0, so AUSTAL computes its own (and when no hour has one, `hm ?` is left out of `austal.txt`); before, 914.4 m (3000 ft) was written for such a row and for the hours added to complete a day, and an hour without its own meteo row got the nearest row's height.
- **Default gate profiles.** New studies get rebuilt `default_gate_profiles`: per turnaround at pier and remote stands, NOx is 4 to 15 times lower than with the old table for jets and turboprops, and cargo widebodies now have GSE and GPU emissions. An existing study keeps its table and its results. To take the new table and keep the rows you added or exported: `python gse_application/model/database/apply_gate_profiles.py study.alaqs` (run it first with `--dry-run`, which lists each change with NOx and CO before and after; it then writes a backup and replaces only rows exactly as shipped, keeping rows you added, exported or edited; `--profiles legacy` puts back the 5.4.4 table), then generate the inventory again. `scripts/migrate_alaqs.py study.alaqs --refresh-reference-data --refresh-tables default_gate_profiles` also works but replaces your own rows too.
- **Gate profiles written by the GSE application.** Profiles written by an earlier version of the application gave OpenALAQS other emissions than the application showed (arrival with no emissions when both arrival and departure were assigned; grams per operation read as grams per hour). Recalculate them with the new application and update the study again.
- **What an update now writes.** The application replaces the GSE and GPU rows of every category you edit (zero rows where nothing emits) and asks before it writes when an assigned item cannot be calculated, when it would replace a row of your own, or when it would set emissions to zero. Details: [GSE application: Updating a study](../../gse_application/README.md#updating-a-study).
- **Emission factor tables.** The application now refuses factor tables with an empty or overlapping power range, a missing stage or a missing, non-numeric or negative value, which it read before (a missing value as 0). A table without a `fuel` column, like the one shipped with 5.4.4, still applies to every fuel; the calculator lists the non-diesel items that get its diesel factors.
- **GSE application.** Its emission factors are now those of engines in service (EMEP/EEA Guidebook 2023) instead of the type-approval limits, and its equipment list carries the stage in force in 2016. Assignments made with the old list give different results.

## Upgrading from 5.4.3

OpenALAQS 5.4.4 is a fix release. Studies need no migration and results do not change. The full list is in the [`CHANGELOG`](../../CHANGELOG.md).

- **AUSTAL from the Emissions Inventory Analysis window.** Ticking **Is Enabled** on the AUSTAL tab after a table, time series or map had been shown did nothing. It now takes effect: the next table, time series or map runs the calculation with AUSTAL, asks for the output folder and writes the AUSTAL input files.
- **Inventory period.** Calculate Emissions Inventory now writes the period row of `tbl_InvPeriod` (study start and end, airport elevation, method flags); every inventory made with 5.x had the table empty. The plugin does not read it. Inventories made before 5.4.4 keep the empty table: for the Dataiku recipe of the standalone, use the package of build v5.4.3 or later (it takes the period from `tbl_InvTime`), set `year`, or regenerate the inventory.

## Upgrading from 5.4.2

OpenALAQS 5.4.3 is a small release. Studies need no migration. The full list is in the [`CHANGELOG`](../../CHANGELOG.md).

- **Training example.** The parking lot and the roadway of `example/training/training.alaqs` and `training_out.alaqs` now store the COPERT factors that **Recalculate** gives, and the tutorial quotes those values (parking CO 0.174 g/vehicle, roadway CO 0.601 g/km). If you follow the tutorial with a copy of the example downloaded before 5.4.3, click **Recalculate** on both sources, or download the example again. Aircraft, point and area source results are unchanged. Your own studies are not affected: their stored factors are what you recalculated.
- **Standalone pipeline and Dataiku recipes.** A receptor CSV with a column named `z`, `height`, `altitude` or `hp` now sets each receptor's height above ground (`hp` in `austal.txt`); before, every receptor was at 1.5 m. Rerun AUSTAL for standalone studies whose receptor file has such a column. Files without one give the same results as before.
- **Custom airport.** A study may now use an airport code that is not in the plugin's list; see [Setup a new study](USER_GUIDE.md#setup-a-new-study). Existing studies are not affected.

## Upgrading from 5.4.1

OpenALAQS 5.4.2 is a fix release. Studies need no migration, and the shipped examples give the same results as with 5.4.1. The full list is in the [`CHANGELOG`](../../CHANGELOG.md).

**Recalculate** only a study that falls under one of these cases:

- **AUSTAL runs made with Calculate Dispersion, "Generate from OpenALAQS output".** The emissions are recalculated with the emission settings chosen in the dialog (they were always bymode, without NOx correction or source dynamics), flight segments and roadways are clipped to the grid, and the receptor heights are passed to AUSTAL (every receptor was at 1.5 m).
- **Movements calculated together** (same engine, profile, runway and taxi route in one period) that differ in aircraft type with another engine count, in `tow_ratio` with the NOx correction, in `gate_emissions_code` at one gate, or in track or runway direction: each movement now gets its own result.
- **Single-engine taxi** with `set_time_of_main_engine_start_before_takeoff_in_s`, or a departure with a main engine start time and a queue.
- **Engine tests with the BFFM2 thrust mode** when the meteo table has more than one row.
- **Standalone pipeline and Dataiku recipes**: movements with a main engine start or off time or a `taxi_fuel_ratio` other than 1 (single-engine taxi now as in the plugin); BFFM2 taxi with an `engine_thrust_level_for_taxiing` other than 0.07; studies with missing or off-hour meteo rows, movements before the first meteo row, or an empty mixing height with a vertical limit other than 914.4 m.

**Re-import** a movements file whose header had a missing, misspelt or unknown name, or which had no header line: such files are now read in the documented column order, and a first line starting with a date is kept as a movement.

## Upgrading from 5.4.0

OpenALAQS 5.4.1 changes the BFFM2 fuel flow and the ambient conditions used at each flight segment's height. The full list is in the [`CHANGELOG`](../../CHANGELOG.md); the atmosphere models are described in [`ATMOSPHERE_ALOFT.md`](../methods/ATMOSPHERE_ALOFT.md).

**Recalculate:**

- **Every BFFM2 inventory** (`bffm2_traj` and `bffm2_anchor`). The fuel flow read on the ICAO curve at the thrust share is now scaled with delta sqrt(theta), and each segment uses the temperature and pressure at its height (default `standard_lapse`). On the example inventory, `bffm2_traj` NOx falls by 11 % and CO2 by 5 %; warm or windy studies can change by more than 10 % in NOx.
- **`bymode` inventories with segments above 3,000 ft** (hours whose mixing height exceeds 914.4 m), for PM10 only: MEEM V1 nvPM now uses the local temperature and pressure (-0.01 % on the example). Fuel, NOx, CO, HC and SOx of `bymode` are unchanged.
- **Engine tests computed with BFFM2** in the plugin (station pressure, fuel-flow scaling).
- **AUSTAL dispersion runs that kept the default site parameters.** The defaults of the AUSTAL module changed (they were 0.2 / 1.2 / 11.2 m); the new defaults are in [Site parameters](DISPERSION_AUSTAL.md#site-parameters). Studies that saved explicit values keep them.

**No setting gives 5.4.0 BFFM2 results back.** "Atmosphere Aloft" = `ground_held` restores the 5.4.0 ambient conditions (the hourly row at every height, the sea-level pressure as the ambient pressure) but not the old fuel-flow scaling, which was wrong and has no switch. Use `ground_held` to see how much of a change comes from the atmosphere.

The option "Atmosphere Aloft" is in the emission calculation dialog, see [Calculate emissions and query results](USER_GUIDE.md#calculate-emissions-and-query-results). Studies themselves need no migration.

**A 5.3.x study migrated with the 5.4.0 script** whose forms still refuse a decimal (field red, "Upgrade the study with scripts/migrate_alaqs.py"), or whose log still says "QGIS types the numeric columns ... as integer or text" when it is opened: run the script of this version on it once more (step 2 of [How to update a study](#how-to-update-a-study)).

## Upgrading from 5.3.x

This section covers a study made with OpenALAQS 5.3.x. A study made with 5.0.x to 5.2.x is updated the same way, see step 2 of [How to update a study](#how-to-update-a-study). The full list of changes is in the [`CHANGELOG`](../../CHANGELOG.md).

The changes of 5.4.1 apply too: a 5.3.x study opened in 5.4.1 also gets the BFFM2, atmosphere aloft and AUSTAL default changes listed there, so also read [Upgrading from 5.4.0](#upgrading-from-540).

### Results that change

Recalculate a study after the upgrade if any of these applies to it:

| Change | Studies affected |
|---|---|
| Runway placement of ANP profiles: arrivals touch down at the landing threshold plus the runway's **Touchdown Offset** (else the profile's own 50 ft crossing), departures start their take-off roll where the taxi route last meets the runway (see [Runways](USER_GUIDE.md#runways)) | every study with ANP arrivals or departures |
| The **Touchdown Offset** of the first-named runway end (`touchdown`) was stored but not used; it is now used, and the second end has its own offset (`touchdown_2`) | studies with a non-zero `touchdown` |
| Arrival `runway_time` is the touchdown (A-CDM ALDT); the landing roll of the profile is taken out of the arrival taxi time (block time minus runway time) | every study with arrivals; check how `runway_time` was filled in |
| A movement whose taxi time comes out at 0 s (block time equal to runway time, or an arrival whose block to runway time is no longer than its landing roll) keeps its APU, stop-and-go and brake-wear emissions; only the route and queuing get no time. It lost all its taxi emissions before | studies with such movements |
| Aircraft SOx comes from the fuel sulphur: 0.758 g/kg for jet fuel, 0.2 g/kg for AvGas (it was 0) | every study with aircraft |
| BFFM2 segment Mach is TAS / a, with a = √(γ R T) | `BFFM2` studies with meteo away from ISA |
| MEEM V1 nvPM above 3000 ft above the aerodrome follows the MEEM V1 method of ICAO CAEP/13-MDG (OPR from `press_ratio`, ISA + ΔT) | hours whose `MixingHeight` is above 914.4 m |
| The NOx ambient correction (**Apply NOx Corrections**, bymode) applies to take-off and climb-out segments only; it was applied to every flight segment | bymode with the correction on: arrival NOx goes up |
| **In Study** (parkings, roadways, point and area sources) is saved from the form; a source drawn through the form in 5.3.x got an empty flag and was left out of the calculation, and unticking the box saved nothing | studies with sources created or edited through the form |
| **Engine Test Site** (area sources) is saved from the form; ticking or unticking it had no effect | studies with engine test sites |
| The airport altitude of aircraft movements (NOx correction, MEEM V1) comes from the study's airport elevation (`user_study_setup`), not from the grid reference altitude | studies where the two differ |
| A taxi route is oriented by its own gate, not by the gate of the first movement that uses it | studies where movements use a route defined for another gate |
| Engine data (`default_aircraft_engine_ei`): FOCA engines from ACT_PRF 2.6.3 (B601 to B603 PM10; turboprops T601, T602, T603, T717 and T790 now jet fuel, SOx 0.758 g/kg), 1ZM001 taxi values (were 0), OPR and 5th nvPM point for MEEM V1 | studies with these engines, once the engine table is refreshed (see below) |
| Standalone `austal`: receptors are clipped to the study grid (they were clipped to a 75 x 250 m square, which dropped receptors inside a larger grid); the UTM zone is the plugin's; the AUSTAL reference point is the grid reference, not the airport | standalone runs with receptors outside that square, in the southern hemisphere or on a zone boundary, or with the grid reference away from the airport |
| `scripts/emissions_austal`: `smooth & shift` and `should_apply_nox_corrections` are read as documented (they could be ignored before) | runs of that script with these settings |

### A study keeps its own engine, aircraft and profile tables

A project `.alaqs` carries its own copies of the reference tables, among them `default_aircraft`, `default_aircraft_engine_ei` and `default_aircraft_profiles`. **Calculate Emissions Inventory** copies them from the open project into every new inventory; the inventory template has none. A study made with 5.3.6 therefore keeps the 5.3.6 engine data after the upgrade:

+ `press_ratio` and the 5th nvPM point are empty, so MEEM V1 uses OPR 30 above 3000 ft;
+ the old FOCA rows (B601 to B603 PM10, turboprops as AvGas) and 1ZM001 with fuel flow and EIs 0 in taxi;
+ `nvpm_number_ei` in #/s instead of #/kg (no output column carries nvPM number).

Only a 0 or empty `sox_ei` is replaced at run time (by 0.758 g/kg for jet fuel, 0.2 g/kg for AvGas, from the row's `fuel_type`).

A study made with 5.3.0 to 5.3.5 also lacks the 5.3.6 corrections of `default_aircraft` and `default_aircraft_profiles` (the ANP v2.2 type profiles and default profiles, see the 5.3.6 entry of the `CHANGELOG`): refreshing the engine table alone (step 2, second command) is enough only for a 5.3.6 study; a 5.3.0 to 5.3.5 study needs the full refresh (step 2, third command), or at least those three tables (`--refresh-reference-data --refresh-tables default_aircraft,default_aircraft_engine_ei,default_aircraft_profiles`).

### How to update a study

1. For a new study, create a new project (**Create an Open ALAQS project**): it is made from the template of this version and has the current tables.
2. For an existing study, update the `.alaqs` with `scripts/migrate_alaqs.py`. The script is not in the plugin zip: run it with Python 3 from a checkout of the repository at this version (it reads the templates and CSVs of that checkout). Close the study in QGIS first. The script writes a backup (`<name>.bak-<timestamp>.alaqs`) unless `--no-backup` is given.
   + Schema only (adds `touchdown_2`, `engine_test_events`, `is_test_site` and the other missing tables and columns, empty, and the three named point-source profiles `heating_season`, `cooling_season` and `business_hours` in the month, day and hour profile tables, with the script's own values, unless a profile of that name exists; a new project has none of them; converts the numeric columns of the layers to `REAL`, see below):
     ```bash
     python scripts/migrate_alaqs.py study.alaqs
     ```
     What the schema step does to the numeric columns of the layers (height, speed, fleet percentages, emission factors, ...):
     - In 5.3.x QGIS could round a decimal typed in a form (2.5 saved as 3) or store it as text ("30,3"). The script converts these columns to numbers. Values are kept; a text that reads as a number becomes that number.
     - Texts it cannot read are listed as `WARNING: <table>.<column>: <n> value(s) are not numbers and are left as text: ...`. Correct them in QGIS. A text such as "1,234" is left too, since it could mean 1.234 or 1234.
     - A study already migrated with the 5.4.0 script needs this step once more; the plan then shows `~ STATISTICS <layer>`.
     - Until the study is migrated, it opens and calculates as before, but the log says "Upgrade the study with scripts/migrate_alaqs.py", and a form refuses a decimal in such a field (field red, tooltip "QGIS would save this value as ...").
   + Schema and the engine table (replaces every row of `default_aircraft_engine_ei`, including rows you added or edited):
     ```bash
     python scripts/migrate_alaqs.py study.alaqs --refresh-reference-data --refresh-tables default_aircraft_engine_ei
     ```
   + Schema and all reference tables, including the user-extensible ones (`default_aircraft`, `default_aircraft_engine_ei`, `default_aircraft_profiles`, `default_aircraft_apu_ef`, `default_aircraft_start_ef`, `default_gate_profiles`, `default_helicopter`, `default_helicopter_engines`):
     ```bash
     python scripts/migrate_alaqs.py study.alaqs --refresh-reference-data --refresh-include-user-extensible
     ```
     This overwrites every row you added or edited in those tables, CUSTOM (ADS-B) profiles stored in the project's `default_aircraft_profiles` included (see [`scripts/README.md`](../../scripts/README.md#migrate_alaqspy)). Add `--dry-run` to see the plan first.
   + A study made with 5.0.x to 5.2.x is updated the same way. The schema step creates its missing tables and columns empty (`default_helicopter` and `default_helicopter_engines`, the 5.2.0 columns of `default_aircraft_engine_ei` and `default_stationary_ef`, `shapes_point_sources.activity_unit`), so such a study needs the full refresh (third command) to get the current helicopter catalog, engine, aircraft and profile data; without it helicopter movements find an empty catalog (the log says "default_helicopter table missing" or lists no helicopters). The refresh reports row counts only ("9243 rows -> 9218 rows (-25)"), not which rows go: a movement file that names a removed CUSTOM profile falls back to the aircraft's default profile with a "Lack of profile_id" warning in the log, so export the profiles you added before refreshing.
   + An existing inventory (`<name>_out.alaqs`) opens and calculates in **Visualize Emission Calculation** without migration (checked here for inventories made with 5.0.0 to 5.4.0; it keeps the engine and profile tables it was made with, and the results do not change with the migration). `python scripts/migrate_alaqs.py <name>_out.alaqs` updates it with the inventory template, selected from the `_out.alaqs` suffix; its `grid_3d_definition` and `cache_runway_trajectories` tables, which every inventory has and the template does not, are reported as extra and left in place.
3. Check **Touchdown Offset, Runway 1 [m]** and **Touchdown Offset, Runway 2 [m]** of each runway (`touchdown_2` is empty after the migration: each arrival profile's own distance), **In Study** of the stationary sources and **Engine Test Site** of the area sources.
4. Generate the inventory again (**Calculate Emissions Inventory**) with the ADS-B file, if any: the ADS-B tracks are imported into the new inventory, and at an airport with a non-zero elevation the points of the take-off roll and of the landing are now set to the ground (height 0).
5. Recalculate (**Visualize Emission Calculation**).

## See also

- [User guide](USER_GUIDE.md): the plugin windows named on this page.
- [`scripts/README.md`](../../scripts/README.md#migrate_alaqspy): all options of the migration script.
- [Ambient conditions aloft](../methods/ATMOSPHERE_ALOFT.md): the atmosphere models of 5.4.1.
