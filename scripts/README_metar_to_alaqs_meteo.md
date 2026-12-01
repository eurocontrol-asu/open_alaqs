# METAR to meteo.csv converter

`scripts/metar_to_alaqs_meteo.py` converts a stream of METAR weather
observations into the `meteo.csv` file Open-ALAQS reads during *Calculate
Emissions Inventory*. This page is for users who build that file from
airport weather reports. The script needs no external Python packages
(standard library only) and no QGIS. Run it from an OpenALAQS repository
checkout: it loads AUSTAL's rules for the wind from
`open_alaqs/core/tools/austal_series_meteo.py` by file path (the plugin
package itself is not imported), so a copy of the script on its own stops with
an error naming that file.

Contents:

- [What the plugin expects in meteo.csv](#what-the-plugin-expects-in-meteocsv)
- [What this script does](#what-this-script-does)
- [AUSTAL's rules for the wind](#austals-rules-for-the-wind)
- [Supported input formats](#supported-input-formats)
- [Source-quality checks](#source-quality-checks)
- [Stability classification (Pasquill-Gifford)](#stability-classification-pasquill-gifford)
- [What this script does NOT do](#what-this-script-does-not-do)
- [Usage](#usage)
- [Limitations](#limitations)
- [Swapping in python-metar](#swapping-in-python-metar)

## What the plugin expects in meteo.csv

The plugin reads an hourly CSV with fixed header names that carry the units
(temperature in K, pressure in Pa, relative humidity as a fraction 0-1);
the columns, units and an example are in
[INPUT_FORMATS.md](../documents/user/INPUT_FORMATS.md#meteorology). This
script writes exactly that format.

## What this script does

1. Reads METAR observations from stdin or a file in one of three auto-detected
   formats (see *Supported input formats* below).
2. Checks that each record is a single report of the station (see
   `--station` under [Usage](#usage)): it must start with its header
   (station code and `DDHHMMZ`), hold no second report, and, with
   `--station`, name that station. The station and time come from the
   header. Then parses wind, temperature, dewpoint, QNH and sky condition
   (cloud cover in oktas). A reported direction of `360` (north) is stored
   as 0; `VRB` and calm (`00000KT`) reports carry no direction.
3. Field-by-field plausibility check: temperature within [-90, +60] °C, QNH
   within [870, 1085] hPa, wind speed within [0, 250] kt, wind direction
   within [0, 360) °. Out-of-range fields are nulled (the row is kept); a
   wind group with its speed or direction out of range, or a direction
   above 360 (`37005KT`), is nulled whole, so the report has no wind (it is
   not read as a variable wind).
4. Filters records to the study window, from `--start` to the end of the
   hour labelled `--end` (the last hour's reports after hh:00 are kept).
   The report checks of step 2 run before the de-duplication, so a garbled
   record cannot replace a valid report of the same minute. Deduplicates
   exact `(timestamp, METAR text)` pairs. On `(timestamp, different text)`
   collisions (e.g. METAR + amendment at the same minute) keeps the last
   record in input order.
5. Computes:
   * Temperature in Kelvin (T_C + 273.15)
   * Specific humidity from T, Td, P via Magnus-Tetens saturation vapour
     pressure: `e = RH * 611.2 * exp(17.625 * T_C / (243.04 + T_C))`,
     then `w = 0.622 * e / (p - e)` (WMO/AMS convention)
   * Relative humidity as a fraction 0-1 from T and Td (Magnus)
   * Pressure in Pascals (QNH × 100)
   * Wind speed in m/s (knots × 0.514444)
6. Buckets observations into hourly averages across the study window. The
   row labelled hh:00 averages the reports of hh:00 to hh:59. Wind
   directions are averaged on the circle (mean of the unit vectors), so
   reports either side of north average to north (010° and 350° give 0°,
   not 180°).
7. Carries the temperature, humidity, pressure and cloud of the most recent
   good hour forward into an hour with no observation, but not the wind
   (step 9).
8. When `--lat` and `--lon` are provided, classifies each hour into a
   Pasquill-Gifford stability class A-F using the hourly mean wind speed
   (before the spreading and the minimum speed of step 9), oktas and the
   solar elevation at mid-hour, applies the night-time humidity correction
   (`--night-rule`, default `baseline`, i.e. none), then emits the corresponding
   `ObukhovLength` and `MixingHeight`. Without `--lat/--lon` the script emits a constant
   neutral atmosphere.
9. Writes the CSV in the plugin's meteo.csv format, with the wind and
   stability of every hour as AUSTAL's own conversion of an AKTerm would make
   them (see [AUSTAL's rules for the wind](#austals-rules-for-the-wind)).
10. Prints a coverage report to stderr: source used, records retained,
    observed vs. forward-filled hours, per-field presence. Warns if
    coverage falls below `--coverage-floor` (default 70%).

## AUSTAL's rules for the wind

AUSTAL reads an explicit time series literally, "als umgesetzte AKTerm"
(program description 3.5.2): it expects the conversion it applies to an
AKTerm to have been done already. The script therefore applies that
conversion itself, step by step as `TalAKT.c` (AUSTAL 3.3.0) does. The rules
are in `open_alaqs/core/tools/austal_series_meteo.py`, shared with both
`series.dmna` writers (the plugin and the standalone/Dataiku pipeline), which
apply them again to a meteo file from any other source.

| Step | AUSTAL (AKTerm) | This script |
|---|---|---|
| Reporting step | every value spread at random within its reporting step, the width set by the original resolution (a direction stored in degrees but reported in tens is spread by +-5 degrees) | every hourly value spread by the full step: directions +-5 degrees, speeds +-0.5 kt (above half a knot), also when the hour averages several reports; such a mean lies on a finer lattice (5 degrees and half knots for two reports), whose lines a spread over the full step removes as well; the stability class is taken before the spreading |
| Variable wind | DD > 360: uniformly random direction | VRB "all the way round" (3 kt or more under WMO rules; above 6 kt at US stations, FAA JO 7900.5E): uniformly random direction |
| Gaps | 1 or 2 hours interpolated (speed, direction, class); longer gaps invalid | the same; an invalid hour is written with `ObukhovLength` 0, AUSTAL's code for a missing hour, which AUSTAL leaves out of the run and of the averages |
| Calms | speed 0, any direction; 1 or 2 hours between hours with wind interpolated, longer calms drawn from the site's low-wind (up to 1.25 m/s) directions of the hour's class | the same; a light VRB hour (below 3 kt, or 6 kt or less at US stations) is handled like a calm, a deliberate difference: AUSTAL would draw a uniformly random direction, but such a wind did not go all the way round |
| Minimum speed | below 0.75 m/s becomes 0.7 m/s | the same |
| Rounding | 1 degree, north written as 360; 0.1 m/s | the same |

The random numbers come from a fixed seed (`--seed`, default 11111, AUSTAL's
own), so a run is reproducible. The stability class, `ObukhovLength` and
`MixingHeight` of an hour with a report do not depend on these rules; a gap
hour that is interpolated gets the class interpolated as AUSTAL does.

## Supported input formats

The script auto-detects the format by inspecting the first non-blank line.
You can also force a specific adapter with `--source`.

### IEM ASOS CSV (`--source iem-csv`)

Sniff signal: first line starts with `station,valid,`.

The format returned by `https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py`.
Timestamp comes from the `valid` column (`YYYY-MM-DD HH:MM`), independent of
the METAR's own DDHHMM Z group. Multi-month windows are handled natively.

```
station,valid,metar
EHRD,2025-01-01 00:25,EHRD 010025Z 20022G32KT 8000 FEW015CB SCT024 BKN030 08/05 Q0995
EHRD,2025-01-01 00:55,EHRD 010055Z 20019KT 9999 FEW015CB SCT030 BKN041 07/05 Q0995
```

> **Warning**: the IEM endpoint treats `day2`/`month2`/`year2` as an
> EXCLUSIVE upper bound. To fetch through 31 December 2025 inclusive, set
> the upper bound to 2026/1/1. Setting it to 2025/12/31 silently truncates
> at 2025-12-30 23:59 UTC.

### Ogimet text (`--source ogimet`)

Sniff signal: first line starts with 12 digits followed by `METAR` or `SPECI`.

The format returned by `https://www.ogimet.com/cgi-bin/getmetar`. Each line
begins with the issue time in `YYYYMMDDHHMM` format. Multi-month windows
are handled natively. Trailing `=` is stripped.

```
202501010025 METAR EHRD 010025Z 20022G32KT 8000 FEW015CB SCT024 BKN030 08/05 Q0995=
202501010055 METAR EHRD 010055Z 20019KT 9999 FEW015CB SCT030 BKN041 07/05 Q0995=
```

Be polite when fetching: Ogimet documents 5 s minimum between requests.

### Raw METAR (`--source raw`)

Sniff signal: first line is a METAR string with no leading timestamp that
starts with a report header: optional `METAR`/`SPECI` and `COR` (in either
order), a 3- or 4-character station code, the `DDHHMMZ` group.

One METAR per line. No leading external timestamp, so the script
constructs the year/month from `--anchor-year-month` (or `--start` if the
anchor is omitted) and reads the day-of-month / time from each METAR's
DDHHMM Z group. The script walks the stream and advances the anchor month
whenever the day-of-month decreases sharply, so multi-month inputs work as
long as the file is chronologically ordered.

```
METAR EHRD 010025Z 20022G32KT 8000 FEW015CB SCT024 BKN030 08/05 Q0995
EHRD 010055Z 20019KT 9999 FEW015CB SCT030 BKN041 07/05 Q0995
SPECI EHRD 010125Z 21021KT 9999 -DZRA FEW015CB SCT024 BKN029 08/06 Q0995
```

> **Note**: the raw-METAR adapter relies on chronological ordering and the
> month-rollover heuristic. For best results with multi-month windows
> across out-of-order files, prefer one of the timestamped formats above.

## Source-quality checks

Every run emits a coverage report on stderr. Example:

```
--- Coverage report ---
  source:                 auto (sniffed)
  input records:          17513
  dropped (outside window): 1
  exact duplicates:       0
  collisions kept latest: 0
  rejected (no header):   0
  rejected (2+ reports):  0
  rejected (other stn):   0
  parse failures:         0
  parsed observations:    17513
  hourly rows total:      8760
  hourly observed:        8760 (100.0%)
  hourly forward-filled:  0 (0.0%)
  temperature present:    8760 (100.0%)
  wind present:           8758 (100.0%)
  pressure present:       8760 (100.0%)
```

If any of three indicators (observed-hours, temperature presence, wind
presence) drops below `--coverage-floor` (default 70%), a `[coverage]
WARNING:` line is appended and the script exits with status 0 but logs
which indicator failed. Use this to spot sparse sources before you feed
the meteo.csv into Open-ALAQS.

The `rejected` lines count the records that are not used (step 2): no
report header, more than one report in the record, or a report of another
station; the last line lists those stations, e.g. `rejected (other stn): 3
(PHNG 3)`. With an IEM CSV, a line `kept (IEM code): 412 (FAI)` counts the
records filed under IEM's own identifier of the station (see `--station`).

## Stability classification (Pasquill-Gifford)

When `--lat` and `--lon` are supplied:

* **Solar elevation** is computed analytically from the airport coordinates
  using declination and the equation of time, at the middle of the hour
  (hh:30 UTC), since the row hh:00 averages the reports of hh:00 to hh:59.
* **Day and night** (`--day-night`, default `pasquill`) as Pasquill (1961)
  defines them in the notes to his table: night is the period from one hour
  before sunset to one hour after sunrise, and class D is used for the hour
  before and the hour after night, whatever the sky. Sunrise and sunset are
  the times the sun's upper limb crosses the horizon (−0.833° with refraction).
  Until November 2026 the script switched at the horizon instead (night = sun
  at or below 0° at mid-hour). In the flux-tower evaluation made for this
  change in 2026 (126 towers near airports, morning and evening hours
  pooled by solar elevation), the measured surface layer was stable on
  average up to a solar elevation of about 10°, so the horizon switch turned
  the classes stable too late in the evening and unstable too early in the
  morning. The pooled evidence does not separate the morning from the
  evening. The one-hour offsets are Pasquill's definition, not fitted to
  these towers, and the pooled evidence does not fix them to the hour at a
  given site. `--day-night horizon` keeps the old switch, to reproduce
  earlier classes.
* **Cloud cover** in oktas is the maximum coverage among the METAR sky
  groups (FEW=2, SCT=4, BKN=6, OVC=8, VV=8). Absence of cloud groups is
  treated as 0 oktas (clear).
* **Daytime** uses the Pasquill (1961) insolation
  table: strong (>60°), strong/moderate (35-60°), moderate/slight (15-35°),
  or slight (0-15°, low sun). Heavy cloud (6-7 oktas) downgrades insolation
  one step; total overcast (8 oktas) forces class D.
* **Night-time** uses the cloud-dependent table:
  ≥4 oktas → D or E depending on wind; <4 oktas → F (wind <3 m/s), E (3-5),
  or D (≥5).
* **Night-time humidity correction** (`--night-rule`, default `baseline`:
  no correction).
  The classical night table over-states stability where a humid sky
  radiates strongly back to the ground. The correction acts only on
  night-time E and F, moves the class towards neutral and never past D:

  | rule | action |
  | --- | --- |
  | `sky_eps` | clear-sky emissivity ε = 1.24·(e/T)^(1/7) (Brutsaert 1975), e in hPa from the dewpoint (Magnus, e = 6.112·exp(17.625·Td/(243.04+Td))), T in K; one class if ε > 0.85, two if ε > 0.92 |
  | `T20+Td15` | one class if T > 20 °C and Td > 15 °C, two if also Td > 20 °C |
  | `T20` | one class if T > 20 °C (not advised) |
  | `baseline` (default) | no correction (classical Pasquill-Turner) |

  Hours without temperature or dewpoint keep their class. Because of the
  floor at D, the two-class tier only matters for F. The rules were
  compared against 00 UTC radiosonde stability at six warm-climate stations
  (804 night-time pairs, May to September 2025): `sky_eps` had the highest
  exact agreement (59.3 %, against 58.1 % for `T20+Td15` and 50.2 % for
  `baseline`) and was the only rule first or second in every climate
  regime. Against measured stability at flux towers near airports (171 pairs
  where the rule acts, including 142 on humid nights with a dewpoint of 20 °C
  or more), `sky_eps` moved the class away from the measured stability in
  most hours (closer in 27 %) and lowered ground-level concentration peaks
  further below a tower-driven reference (20 of 23 pairs), so `baseline` is
  the default since November 2026. The tropical case (6 pairs) is open.
  These figures come from the evaluations made for these choices in 2025
  and 2026 (the radiosonde comparison, then the flux-tower comparison); the
  station and tower sets are those evaluations' own and are not
  necessarily the sets of any later publication.
* PG class → Obukhov length: A=−10, B=−30, C=−100, D=99999, E=+200,
  F=+50 m.
* PG class → mixing height: A=1500, B=1000, C=600, D=400, E=200, F=100 m.
* The two tables above are the script's values since its first version.
  The code attributes the lengths to van Ulden & Holtslag (1985), as used
  in OPS, and the heights to Nieuwstadt (1981); these attributions have not
  been checked against the sources. The lengths do not depend on z0;
  AUSTAL's own class-to-L table does (see
  [Site parameters, step 3](../documents/user/DISPERSION_AUSTAL.md#step-3-keep-the-meteo-file-consistent)).
* When `--mixing-height` is also passed on the command line, the
  PG-derived mixing height is **capped** at that value (useful for LTO
  studies that want to retain the CAEP14 3000 ft / 914.4 m ceiling).

If `--lat` and `--lon` are omitted, `ObukhovLength` is fixed at 99999
(effectively neutral) and `MixingHeight` is fixed at the value of
`--mixing-height` (default 914.4 m). This matches the legacy behaviour
of the script and the plugin's own training data. In both modes an hour
left without wind by AUSTAL's gap rule is written with `ObukhovLength` 0,
AUSTAL's code for a missing hour (see
[AUSTAL's rules for the wind](#austals-rules-for-the-wind)).

## What this script does NOT do

It does not fetch METAR data. The caller is responsible for obtaining the
observations. Recommended sources:

- **Iowa Environmental Mesonet ASOS archive**: year-long pulls, includes
  raw METAR text in the `metar` column, anonymous, rate-limited.
  Watch the exclusive end-date convention noted above.
- **NOAA Aviation Weather Center** Data API
  https://aviationweather.gov/data/api/ (replaces the retired ADDS text
  data server); anonymous, rate-limited.
- **ogimet.com** METAR archive: good for historical dates, rate-limited
  (≥5 s between requests).
- **metar-taf.com API**: requires an API key, near-real-time.
- **pymetar** / **python-metar** pip packages: thin wrappers over the
  above.

Keeping fetch and parse decoupled lets sites with restrictive network
policies use the parse half offline, and lets users plug in whichever
network stack they already trust.

## Usage

```bash
# Auto-detect format. Works for IEM CSV, Ogimet text, or raw METAR.
python3 scripts/metar_to_alaqs_meteo.py \
    --station EHRD --lat 51.95 --lon 4.44 \
    --start 2025-01-01T00:00 \
    --end   2025-12-31T23:00 \
    --scenario "EHRD_2025" \
    --input  ehrd_2025_iem.csv \
    --output EHRD_2025_meteo.csv

# Force a specific adapter
python3 scripts/metar_to_alaqs_meteo.py \
    --source ogimet \
    --station EHRD --lat 51.95 --lon 4.44 \
    --start 2025-01-01T00:00 --end 2025-12-31T23:00 \
    --input  ehrd_ogimet.txt --output EHRD_2025_meteo.csv

# Raw METARs, no embedded timestamp. Anchor falls back to --start.
python3 scripts/metar_to_alaqs_meteo.py \
    --source raw \
    --anchor-year-month 2025-06 \
    --station EHRD --lat 51.95 --lon 4.44 \
    --start 2025-06-01T00:00 --end 2025-06-30T23:00 \
    --input ehrd_jun_raw.txt --output EHRD_jun_meteo.csv

# Mixing height capped at the CAEP14 LTO ceiling
python3 scripts/metar_to_alaqs_meteo.py \
    --station EHRD --lat 51.95 --lon 4.44 \
    --mixing-height 914.4 \
    --start 2025-12-01T06:00 --end 2025-12-03T09:00 \
    --input metar_rotterdam_dec_1_3.txt --output AIRPORT_A_meteo.csv

# Legacy fixed-neutral mode (no PG classification)
python3 scripts/metar_to_alaqs_meteo.py \
    --station EHRD \
    --start 2025-12-01T06:00 --end 2025-12-03T09:00 \
    --input metar_rotterdam_dec_1_3.txt --output AIRPORT_A_meteo.csv

# Piped from curl
curl "https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py?station=EHRD&data=metar&year1=2025&month1=1&day1=1&year2=2026&month2=1&day2=1&tz=UTC&format=onlycomma" \
  | python3 scripts/metar_to_alaqs_meteo.py \
        --station EHRD --lat 51.95 --lon 4.44 \
        --start 2025-01-01T00:00 --end 2025-12-31T23:00 \
        --output EHRD_2025_meteo.csv

# CSV plus stability/windrose plots in one invocation
python3 scripts/metar_to_alaqs_meteo.py \
    --station EHRD --lat 51.95 --lon 4.44 \
    --start 2025-01-01T00:00 --end 2025-12-31T23:00 \
    --scenario "EHRD_2025" \
    --input  ehrd_2025_iem.csv \
    --output EHRD_2025_meteo.csv \
    --plots-dir plots/
# writes plots/ehrd_2025_stability.html and plots/ehrd_2025_windrose.html
```

Options:

- `--station <ICAO>` the station, or a comma-separated list of codes for a
  station whose identifier changed (IEM serves the reports of the old
  identifier under the new one, e.g. `--station KJPX,KHTO`). A report whose
  header names another station is not used; a 3-character code (records
  rebuilt from GHCNh, `METAR CYS 061801Z ... IEM_GHCNH`) matches the same code
  with the US prefix K. With an IEM CSV, a report whose header names the
  row's own `station` code is kept too when that code carries reports of the
  station, and of no other station, in the same file: IEM files the GHCNh records under its identifier,
  which outside the contiguous US is not the ICAO code without a prefix
  (`METAR FAI ...` for PAFA, `HNL` for PHNL, `YYZ` for CYYZ). The codes
  learned this way are listed in the coverage report; the other stations of
  a multi-station download stay rejected. Whatever `--station`, a record
  must start with a report header (optional `METAR`/`SPECI` and `COR`, the station code, the
  `DDHHMMZ` time group) and hold one report only: a second time group before
  the remarks, or a second report header anywhere (`METAR WIBB 052130Z ...`
  in the remarks), rejects it; time groups in the remarks (`LAST OBS/NEXT
  020600Z`) and runway-state groups (`R34L/290155Z`) do not. Garbled records,
  such as a modem transmission carrying another station's report further on,
  are not used. The coverage report counts the rejected records by reason,
  and the stations of the rejected reports.
- `--lat <deg>` / `--lon <deg>` airport coordinates. Both required together
  to enable PG-based stability classification.
- `--mixing-height <m>` mixing height. Without `--lat/--lon` it is the
  constant value used for every row (default 914.4 m). With `--lat/--lon`
  it caps the PG-derived value.
- `--day-night {pasquill,horizon}` when the night table applies: Pasquill's
  night and transition hours (default) or the switch at the horizon used until
  November 2026 (see *Stability classification*).
- `--night-rule {sky_eps,baseline,T20+Td15,T20}` night-time humidity
  correction of the stable classes (see *Stability classification*).
  Default `baseline` (the classical table).
- `--seed <int>` seed of the random numbers of AUSTAL's rules (default
  11111, AUSTAL's own); see
  [AUSTAL's rules for the wind](#austals-rules-for-the-wind).
- `--source {auto,iem-csv,ogimet,raw}` input format. Default `auto`.
- `--anchor-year-month YYYY-MM` anchor year/month for `--source raw`.
  Defaults to the year/month of `--start`.
- `--coverage-floor <fraction>` warn if observed-hours, temperature or
  wind presence drops below this fraction (default 0.7).
- `--plots-dir <path>` if set, write the stability and windrose HTML plots
  into this directory after the CSV.  The stability plot loads Chart.js
  from a CDN (cdnjs.cloudflare.com), so it needs network access when
  opened; the windrose is plain SVG.  Files are named
  `{station}_{year}_stability.html` and `{station}_{year}_windrose.html`
  (station code in lower case; year is the year of `--start`).  Stability requires `--lat/--lon` for
  PG classification; without them only the windrose is produced and a
  notice is logged to stderr.
- `--input -` (default) read from stdin.
- omit `--output` and the file will be written to `meteo.csv` in the CWD.

## Limitations

* **Raw-METAR adapter assumes chronological ordering** and uses a
  month-rollover heuristic (day-of-month decreasing by more than 5 days
  triggers a month advance). For out-of-order files, prefer the IEM CSV
  or Ogimet adapters which carry an authoritative timestamp.
* **Temperature, humidity, pressure and cloud are forward-filled without
  limit** into hours with no observation (the emission calculation needs
  them). The wind is not: such hours follow AUSTAL's gap rule.
* **Wind units.** Speeds in knots (`KT`), metres per second (`MPS`, e.g. in
  Russia, China and other former Soviet countries) and km/h (`KMH`) are read
  and converted; the spreading within the reporting step uses the unit's step
  (half a knot, 0.5 m/s or 0.5 km/h). Before November 2026 only `KT` was read.
* **CSVs written before November 2026 should be regenerated** before an
  AUSTAL run. They carried `999` for calm, VRB and missing directions
  (AUSTAL reads an explicit `series.dmna` literally and used 999 as 279
  degrees) and `0.00` m/s for calms (AUSTAL then derives u* of order
  0.0004 m/s and no turbulence; tested with 3.3.0-WI-x and the `-p` profile
  output), and they forward-filled the wind. The series writers of the
  plugin and the standalone apply AUSTAL's rules to such files too (999 with
  wind is a variable wind, 999 with 0 m/s a calm), but the reporting-step
  spreading and the VRB distinction need the METARs.
* **The night-time humidity corrections are options, not the default.** They
  were chosen on warm-climate radiosondes (May to September, six stations);
  at flux towers they did not improve the class (see *Stability
  classification*).
* **Specific humidity is approximated** from RH and saturation vapour
  pressure, not directly measured. This is the standard convention but
  introduces a small bias (~0.1% RH equivalent) versus a direct
  observation.

## Swapping in python-metar

The in-house parser is minimal. If you prefer the `python-metar` package,
replace the body of `parse_metar()` with:

```python
from metar.Metar import Metar
m = Metar(line)

# Sky cover -> oktas (max over reported layers)
SKY_TO_OKTAS = {"CLR":0,"SKC":0,"NSC":0,"NCD":0,"CAVOK":0,
                "FEW":2,"SCT":4,"BKN":6,"OVC":8,"VV":8}
oktas = 0
for layer in m.sky:           # list of (cover, height, type) tuples
    cover = layer[0]
    oktas = max(oktas, SKY_TO_OKTAS.get(cover, 0))

obs = MetarObs(
    time_utc=m.time.replace(tzinfo=dt.timezone.utc),
    station=m.station_id,
    wind_dir_deg=None if m.wind_dir is None else m.wind_dir.value(),
    wind_speed_kt=None if m.wind_speed is None else m.wind_speed.value("KT"),
    temp_c=None if m.temp is None else m.temp.value("C"),
    dewpoint_c=None if m.dewpt is None else m.dewpt.value("C"),
    qnh_hpa=None if m.press is None else m.press.value("HPA"),
    oktas=oktas,
)
return _validate(obs)
```

The rest of the pipeline stays the same; the script will still emit
Kelvin, Pa, kg/kg, fraction-RH, PG-classified L/MH and AUSTAL's rules for
the wind, because the unit conversions, the stability logic and the wind
rules live in `write_alaqs_meteo_csv` and `austal_wind_rows`, not in
`parse_metar`. Keep the first lines of the in-house `parse_metar` (the
`report_problem` check); the station and report checks of `filter_reports`
run before `parse_metar` and are not affected. `python-metar` also reads
winds in `MPS` and `KMH`, as the in-house parser does since November 2026.

See also:

- [INPUT_FORMATS.md](../documents/user/INPUT_FORMATS.md#meteorology): the meteo.csv format
- [scripts/README.md](README.md): the other command-line scripts
- [WITHOUT_QGIS.md](../documents/user/WITHOUT_QGIS.md): which tool to run without the QGIS GUI
