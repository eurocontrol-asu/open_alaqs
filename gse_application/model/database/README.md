# GSE application default data

Maintainer notes: the files the GSE application reads and how to rebuild
them and the shipped `default_gate_profiles` of OpenALAQS. What the data
contain, where they come from, their assumptions and how a study should
replace them are described in the documentation:
[Ground support equipment](../../../documents/methods/GROUND_SUPPORT_EQUIPMENT.md).

| File | Content | Read by |
|---|---|---|
| `default_gse.csv` | Equipment list: type (GPU or GSE), description, power (kW), load factor, fuel, emission stage, default operating time (min) and deterioration factor | the application |
| `default_emission_factors.csv` | Emission factors (g/kWh) per stage, power band and fuel; built by `build_emission_factors.py` | the application |
| `default_aircraft.csv` | Aircraft types and groups, used for movement CSVs; with an `.alaqs` study the study's own `default_aircraft` table is used and wins | the application |
| `default_turnarounds.csv` | The equipment of an illustrative turnaround per gate type, aircraft group and operation; used only to build the shipped profiles | `build_default_gate_profiles.py` |
| `sources/eea_2023_table_3_6_diesel.csv` | EMEP/EEA Guidebook 2023, 1.A.4, Table 3-6 (diesel, Tier 3 base factors, g/kWh), as published | `build_emission_factors.py` |
| `sources/eea_2023_table_3_8_gasoline_4stroke.csv` | Same chapter, Table 3-8, rows SN3 and SN4 (4-stroke gasoline, non-handheld) | `build_emission_factors.py` |
| `sources/eu_nonroad_diesel_limits.csv` | EU type-approval limits for non-road diesel engines, Stages I to V (Directive 97/68/EC, Regulation (EU) 2016/1628), with HC+NOx where the limit is combined. Reference only: not read by the application | nobody |

## Rebuilding

From the repository root.

Emission factors, after editing the tables in `sources/` or the mapping
of stages and power bands in `build_emission_factors.py` (its docstring
lists the rules):

```bash
python gse_application/model/database/build_emission_factors.py
```

`--sulphur <mg/kg> --output <file>` writes a table for another fuel
sulphur content (default 10 mg/kg) without touching the shipped one.

Shipped gate profiles, after editing `default_gse.csv`,
`default_emission_factors.csv` or `default_turnarounds.csv`:

```bash
python gse_application/model/database/build_default_gate_profiles.py --sync
```

It writes `open_alaqs/database/data/default_gate_profiles.csv` and its copy
`gse_application/tests/default_gate_profiles.csv`; `--sync` also replaces
the table in `open_alaqs/core/templates/project.alaqs`,
`example/training/training.alaqs`, `example/training/training_out.alaqs`
and `gse_application/tests/example_db.alaqs`, which the tests require to
equal the CSV. The test fixtures under `tests/data` and the standalone
validation databases keep the profiles they were made with.

Rates are written with 10 significant digits and derived from the time as
stored, so OpenALAQS gets back the computed grams. `--sensitivity` and
`--fuel-check` print the sensitivity table and the fuel and CO2 check of the
documentation instead.

Then update the tables of
[Ground support equipment](../../../documents/methods/GROUND_SUPPORT_EQUIPMENT.md)
(result per turnaround, turnarounds, sensitivity, fuel and CO2 check) and run
`tests/test_gse_application_default_data.py`, which checks that the
shipped table is the builder's output.

## Existing studies

`apply_gate_profiles.py STUDY.alaqs [--profiles default|legacy|FILE]
[--dry-run] [--replace-modified]` replaces, in a study, the rows that are
exactly as shipped (whole content equal to a row of the current or a legacy
set, `model/profiles.py`) by a chosen set and keeps all other rows. It
validates the profiles file and the study (one row per category and class)
before changing anything, takes the study's write lock for the whole
change, backs up with SQLite's backup API (unique name; includes WAL
content) and keeps the oid of replaced rows. The dry run lists each change
with NOx and CO per operation before and after.
The set shipped up to 5.4.4 is kept in
`open_alaqs/database/data/legacy/default_gate_profiles_5.4.4.csv`, outside
the folder level that `tools/template_build` reads.

## Source tables

`sources/` holds the published tables the factors are built from, copied
as published (column names as in the source):

- `eea_2023_table_3_6_diesel.csv`: EMEP/EEA Guidebook 2023, 1.A.4,
  Table 3-6, pages 37 to 38 (all 50 rows);
- `eea_2023_table_3_8_gasoline_4stroke.csv`: same chapter, Table 3-8,
  pages 39 to 40 (rows SN3 and SN4);
- `eu_nonroad_diesel_limits.csv`: EU limits, Stages I to V; reference only.

The transient adjustment factors (Table 3-14, page 46) are constants in
`model/emissions.py`. All were compared cell by cell with the text of the
PDFs (`pdftotext -layout`), with no differences.
