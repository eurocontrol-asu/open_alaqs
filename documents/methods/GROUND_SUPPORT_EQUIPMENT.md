# Ground support equipment

How OpenALAQS calculates the emissions of ground support equipment (GSE) and ground power units (GPU) at the gate, what the default data shipped with OpenALAQS contain, which assumptions they rest on, and how to replace them with the data of the airport studied.

Contents:

- [Summary](#summary)
- [Calculation](#calculation)
- [Scope](#scope)
- [Relation to ICAO Doc 9889](#relation-to-icao-doc-9889)
- [Default gate profiles](#default-gate-profiles)
- [Defaults of the GSE application](#defaults-of-the-gse-application)
- [Assumptions and their effect](#assumptions-and-their-effect)
- [Sensitivity](#sensitivity)
- [Recommendations for a study](#recommendations-for-a-study)
- [How the data were checked](#how-the-data-were-checked)
- [References](#references)

## Summary

- Every new study gets a table `default_gate_profiles` with one GSE and one GPU emission rate and operating time per gate type (PIER, REMOTE, CARGO), aircraft group and operation (arrival, departure).
- The shipped table describes an **illustrative turnaround, not an airport**. It combines operating times from surveys at US airports (ACRP Report 149), equipment and stand types as described in ICAO Doc 9889, and emission factors of engines in service (EMEP/EEA Guidebook 2023) for an engine technology scenario: the stage in force in 2016 for each item's power, not a measured fleet.
- Per turnaround it gives 0.10 to 0.11 kg NOx for a narrow-body jet and 0.15 to 0.16 kg for a wide-body jet at a pier or remote stand. ICAO's example for Zurich Airport is 0.150 and 0.400 kg.
- The fuel they burn gives 1.7 to 2.5 times the CO2 of Zurich's example, while their NOx per kg of fuel is lower: 6 to 10 g, against about 28 to 31 g inferred for Zurich and 32.8 g in ICAO's European average. Similar NOx per turnaround therefore goes with about twice the fuel; which assumptions cause this is not established ([Fuel and CO2 check](#fuel-and-co2-check)).
- The defaults are reproducible and documented scenarios. They are **not validated** against measured emissions or fuel use of any airport, and are not European average GSE emissions; lower values than the old table do not by themselves mean more accurate ones. The [Sensitivity](#sensitivity) section shows how much the result moves with the main assumptions.
- GSE emissions depend on the airport: which stands have fixed power and pre-conditioned air, how much of the fleet is electric, its age, and the handling procedures. For a study, replace the defaults with the airport's own equipment and times with the [GSE application](../../gse_application/README.md) (see [Recommendations](#recommendations-for-a-study)).

## Calculation

For each movement with `gate_emissions_code` 1 at a gate (helicopters excluded), OpenALAQS looks up the rows of `default_gate_profiles` for the gate's type, the aircraft's group and the operation, one for GSE and one for GPU, and computes per pollutant (CO, HC, NOx, SOx, PM10):

    grams = rate [g/h] x time [min] / 60

The emissions are placed on the gate polygon. An aircraft group without a row of its own takes the closest group name; when no name is close enough, it gets no GSE or GPU emissions (details in [Aircraft emissions: GSE and GPU](AIRCRAFT_EMISSIONS.md#gse-and-gpu)).

The GSE application computes the grams of each item of equipment in one operation, as in the sophisticated approach of ICAO Doc 9889 (Appendix 2 to Chapter 3, Eq. 3-A2-5):

    grams = power [kW] x load factor x emission factor [g/kWh] x hours x count x deterioration factor

The deterioration factor applies to CO, HC, NOx and PM10, not to SOx, which follows the fuel burnt and its sulphur content. Diesel factors from the Guidebook are also multiplied by its transient adjustment factor (see [Emission factors](#emission-factors)).

The application writes, per category and class (GSE, GPU), the longest operating time of the items as `time` and the sum of their grams divided by `time` / 60 as the rate, so that OpenALAQS gets back the grams the application computed. The rate is derived from `time` as stored (2 decimals). The longest time is a device to carry the mass per operation; it is not an observed schedule of which items run at the same moment.

**Time of the emissions.** OpenALAQS puts all GSE and GPU emissions of a movement into the inventory period (usually one hour) that contains the movement's runway time, as for its other gate emissions; `time` changes the mass, not when it is emitted. The total over a study is that of the movements whose runway time lies in the study period, whatever the handling time before or after it. This follows ICAO's advice that the time course of GSE, GPU and APU emissions can follow that of the air traffic (Doc 9889, Chapter 4, 4.3.4). In reality the handling of an arrival continues after the landing hour and that of a departure starts before the take-off hour, so for a turnaround across an hour boundary (an arrival at 23:55, a night stop) part of the emissions falls into another hour than the one OpenALAQS uses. Annual means are hardly affected; hourly maxima can be, at hours with many arrivals or departures (Chapter 4, 4.3.2).

When the application updates a study, it replaces the GSE and GPU rows of every category edited in its Assign GSE window or with at least one assigned item; a class with nothing emitting there (electric equipment, time 0, nothing assigned) gets a zero row, so that an earlier profile does not remain. Assigned items that cannot be calculated (no emission factor for their stage, power and fuel, invalid input, or hybrid fuel, which is not supported) stop the export unless the user confirms; rows exported anyway are marked "incomplete" in their `source`. The application also asks before it replaces a row of the user's own (not identical to a shipped row and not written by the application) or sets a row with emissions to zero. Details: [GSE application: Updating a study](../../gse_application/README.md#updating-a-study).

## Scope

The gate profiles hold the exhaust of the equipment at the stand, per arrival and per departure (ICAO Doc 9889, Appendix 2 to Chapter 3, section 2). They do not include:

- airside vehicle traffic on the service roads, including the travel of tractors and trucks to and from the stand (section 3 of that appendix; ICAO treats it like road traffic);
- maintenance operations (ICAO's Eq. 3-A2-5 includes them as a third type of operation);
- evaporative VOC of aircraft refuelling and de-icing (sections 4 and 5), and fuel farms (Appendix 3);
- the APU and main engine start, calculated separately ([Aircraft emissions](AIRCRAFT_EMISSIONS.md#apu-gse-and-engine-start)); see [Assumptions](#assumptions-and-their-effect), item 12, for the overlap of APU and GPU;
- piston aircraft (PROPELLER) and helicopters, which get no gate profile: this is a gap of the defaults, not a statement that they use no equipment;
- non-volatile particle number (nvPM), which ICAO's Zurich example gives and which the PM10 mass here does not provide;
- CO2, which `default_gate_profiles` has no column for. The calculation module of the GSE application computes fuel and CO2 as a check, available from `build_default_gate_profiles.py --fuel-check` and to scripts; the application window and its CSV export do not show them ([Fuel and CO2 check](#fuel-and-co2-check)).

Electric equipment counts as zero: no exhaust at the stand, which is the boundary of a local air quality inventory, not the emissions of producing the electricity. Vehicles with on-road certified engines (cars, buses, many catering, lavatory and fuel trucks; Table 3-A2-1) get the non-road factors here; ICAO notes that on-road engines are regulated differently (Chapter 2, 2.4.11 to 2.4.13), so their factors are an approximation.

## Relation to ICAO Doc 9889

The latest edition is the third (2023), with Corrigendum 1 of 1 March 2024. The GSE application follows its sophisticated approach (Appendix 2 to Chapter 3, 2.18 to 2.20): emissions per item and per aircraft operation from power, load factor, emission factor, time and deterioration factor (Eq. 3-A2-5). Differences:

| ICAO Doc 9889 | Here | Reason |
|---|---|---|
| Eq. 3-A2-5 per unit | times `count` units | several units of a type at one aircraft |
| Emission factor by engine type, fuel, age and technology (2.8); no source given for the sophisticated approach | EMEP/EEA Guidebook 2023 Tier 3 factors, with its transient adjustment for low load (Table 3-14) | GSE run at low and varying load; the Guidebook is the source ICAO cites for its fuel-based factors (Table 3-A2-5, 2013 edition) |
| Deterioration factor on all pollutants | not on SOx | SOx follows the fuel sulphur |
| Operations: arrival, departure, maintenance | arrival and departure | `default_gate_profiles` has no maintenance operation |
| Stand properties as separate attributes: boarding bridge, fixed 400 Hz, pre-conditioned air, hydrant, self-powered breakaway (Table 3-A2-3) | three gate types (PIER, REMOTE, CARGO), each a bundle of these properties | the gate type is the only stand attribute OpenALAQS has; see [Assumptions](#assumptions-and-their-effect), item 11 |
| Aircraft groups: wide-body, narrow-body, small commuter, cargo, general aviation (Table 3-A2-2) | OpenALAQS aircraft groups; cargo is a gate type | see [Assumptions](#assumptions-and-their-effect), items 10 and 11 |

The test suite reproduces ICAO's two worked examples with the application's formula: passenger stairs over a year (2.17), 513 712.5 g NOx as printed; one stair operation (2.20), 11.59 g NOx, where ICAO prints 11.61 g (45 x 0.25 x 6.0 x 1.03 x 10/60 = 11.5875).

## Default gate profiles

### Result per turnaround

Grams per turnaround (arrival and departure, GSE and GPU) from the shipped `default_gate_profiles`:

| Gate type | Aircraft group | NOx | CO | HC | PM10 | SOx |
|---|---|---|---|---|---|---|
| PIER | JET SMALL, JET REGIONAL | 102 | 94 | 14.5 | 9.8 | 0.21 |
| PIER | JET MEDIUM, JET LARGE | 150 | 179 | 24.7 | 13.9 | 0.44 |
| PIER | TURBOPROP | 45 | 39 | 6.3 | 4.5 | 0.08 |
| PIER | JET BUSINESS | 1 | 2 | 0.2 | 0.0 | 0.01 |
| REMOTE | JET SMALL | 106 | 113 | 16.4 | 10.0 | 0.27 |
| REMOTE | JET REGIONAL | 106 | 109 | 16.0 | 10.0 | 0.26 |
| REMOTE | JET MEDIUM | 158 | 210 | 27.6 | 14.4 | 0.54 |
| REMOTE | JET LARGE | 158 | 213 | 28.0 | 14.4 | 0.55 |
| REMOTE | TURBOPROP | 50 | 58 | 8.0 | 4.8 | 0.15 |
| REMOTE | JET BUSINESS | 7 | 27 | 2.3 | 0.4 | 0.09 |
| CARGO | JET MEDIUM, JET LARGE | 82 | 171 | 21.2 | 7.5 | 0.46 |
| CARGO | JET SMALL, JET REGIONAL | 37 | 98 | 11.0 | 3.1 | 0.28 |
| CARGO | TURBOPROP, JET BUSINESS | 36 | 93 | 10.5 | 3.0 | 0.26 |

PROPELLER (piston aircraft) and helicopters have no rows and get no GSE or GPU emissions.

### Comparison with published values

| Source | Narrow-body | Wide-body |
|---|---|---|
| Shipped defaults, PIER and REMOTE | 0.10 to 0.11 kg NOx, 0.09 to 0.11 kg CO | 0.15 to 0.16 kg NOx, 0.18 to 0.21 kg CO |
| ICAO Doc 9889 Table 3-A2-4, Zurich Airport, GSE technology 2005 to 2020 (fleet of gasoline, diesel, CNG and electric equipment) | 0.150 kg NOx, 0.100 kg CO | 0.400 kg NOx, 0.240 kg CO |
| Same, GSE technology 1995 to 2010 | 0.270 kg NOx, 0.900 kg CO | 0.440 kg NOx, 0.160 kg CO |
| Buenos Aires Aeroparque times (Sznajderman et al. 2021) applied to the narrow-body REMOTE turnaround | 0.06 to 0.12 kg NOx, depending on how their times are read (per operation or per turnaround) and whether their engine powers and load factors are used | not measured |

These comparisons are not a validation. The Zurich values are not independent of the defaults, since the GPU load factors are derived from Zurich's fuel data (item 7 below), and they rest on another fleet, other stands and other times. The Buenos Aires line applies that airport's activity data to the default equipment and factors: a sensitivity exercise, not measured emissions. A validation would need, for one airport, the same scope (stands, equipment counts, fuel, technology and times) and independent fuel records, telematics or emission measurements, with errors reported per class and pollutant.

The wide-body values are below Zurich's (about 40 % of its NOx); see [Assumptions](#assumptions-and-their-effect), item 3. The defaults were not adjusted to agree with Zurich or any other airport.

### Fuel and CO2 check

The calculation module of the GSE application (`model/emissions.py`) also computes the fuel the equipment burns (energy x the Guidebook's fuel consumption of the factor row x its transient adjustment for fuel) and the CO2 (3.16 kg per kg of diesel, 3.197 for gasoline; ICAO Table 3-A2-5). They are a check for scripts and maintainers: the application window, its CSV export and `default_gate_profiles` do not carry them, and they are unknown (empty) for a category when a factor row has no fuel consumption. Per turnaround (arrival and departure, GSE and GPU), against Zurich's CO2 and NOx (ICAO Table 3-A2-4, GSE technology 2005 to 2020). Zurich's fuel is not published; it is inferred here as its CO2 / 3.16, which is only approximate for its fleet of gasoline, diesel, CNG and electric equipment:

| Gate type, aircraft group | Fuel (kg) | CO2 (kg) | Zurich CO2 (kg) | CO2 / Zurich | NOx (g) | NOx per kg fuel (g) | Zurich NOx per kg fuel (g) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Pier, Jet Small | 10.5 | 33.3 | 17.2 | 1.93 | 102 | 9.7 | 27.6 |
| Remote, Jet Small | 13.4 | 42.3 | 17.2 | 2.46 | 106 | 7.9 | 27.6 |
| Pier, Jet Large | 22.0 | 69.6 | 41.5 | 1.68 | 150 | 6.8 | 30.5 |
| Remote, Jet Large | 27.3 | 86.1 | 41.5 | 2.08 | 158 | 5.8 | 30.5 |

Reproduce with `python gse_application/model/database/build_default_gate_profiles.py --fuel-check`. The defaults burn about twice the fuel of Zurich's example, and emit 3 to 5 times less NOx per kg of fuel than inferred for Zurich. The table shows the arithmetic, not its cause. Possible reasons, not resolved without matched data: more combustion equipment and fewer electric units than Zurich, longer engine-on times or higher load factors than Zurich's operations, and emission factors (Stage IIIB to V) that assume the after-treatment works at low load: the Guidebook gives no transient adjustment from Stage IIIB on. For comparison, ICAO's European average for diesel GSE (Table 3-A2-5, from the Guidebook 2013) is 32.8 g NOx per kg of fuel. Where the airport's handlers report their fuel use, this check is the most direct test of a study's assumptions: compare the fuel of the assigned equipment over a year with the fuel records, for the same equipment and stands.

The profiles shipped with 5.4.4 and earlier (54 rows, labelled "ALAQS GSE application combined with airports data for operating times (Zurich Bucharest Warsaw..)"; the data behind them are not in the repository) gave 0.4 to 2.4 kg NOx per turnaround at pier and remote stands, and no GSE or GPU emissions for cargo widebodies.

### Turnarounds

The shipped profiles are computed from the turnarounds in [`default_turnarounds.csv`](../../gse_application/model/database/default_turnarounds.csv). Operating times are the default times per turnaround that ACRP Report 149 proposes (Table 7 for passenger aircraft, Table 8 for cargo aircraft), one unit per equipment type as in those tables, except the passenger stairs at REMOTE stands: two units (front and rear door), three for JET LARGE. Equipment that works at arrival and at departure gets half of the time at each (an allocation assumption, item 9 below). Minutes per turnaround:

| Equipment | Narrow-body (JET SMALL, JET REGIONAL) | Wide-body (JET MEDIUM, JET LARGE) | Small-body (TURBOPROP) | Cargo, wide-body | Cargo, other groups |
|---|---|---|---|---|---|
| GPU (REMOTE, CARGO only) | 35 | 55 (wide-body unit) | 35 | 55 (wide-body unit) | 66 |
| Belt loader | 47 | 42 | 22 | 23 | 4 |
| Baggage tractor | 28 | 53 | 13 | | |
| Cargo or container loader | | 50 | | 91 (main deck loader) | 47 |
| Cargo tractor | | | | 29 | 13 |
| Lavatory truck (arrival) | 8 | 17 | 4 | 6 | |
| Cabin service (arrival) | 9 | 11 | | 3 (maintenance truck) | |
| Water truck (departure) | 5 | 5 | | | |
| Catering truck (departure) | 21 | 28 | 6 | | |
| Fuel truck (departure) | 17 | 37 | 9 | 24 | 25 |
| Pushback (departure; PIER and CARGO) | 7 | 12 | 9 | 7 | 5 |
| Passenger stairs (REMOTE) | 2 x 6 | 2 x 6 (JET LARGE 3 x 6) | built-in | | |

JET BUSINESS gets only a fuel truck (9 min), plus the GPU at REMOTE stands and the narrow-body cargo set at CARGO stands (ICAO Table 3-A2-2: general aviation has limited handling). The stairs take ICAO's typical 2 to 10 minutes per turn (Table 3-A2-1); ACRP did not observe stairs.

Two times lie outside ICAO's typical service times (Table 3-A2-1, 10 to 50 minutes for loaders): the wide-body cargo main deck loader (91 min) and the belt loader of narrow-body cargo aircraft (4 min). Both are ACRP's Table 8 values and are kept as published; ICAO's ranges are typical values, not limits. CARGO JET BUSINESS and TURBOPROP take the narrow-body cargo set: it applies only to the movements at CARGO gates, not to all such aircraft.

### Turnaround times for comparison

The operating times of the equipment fit within the time an aircraft spends at the stand:

| Source | Narrow-body or Medium | Wide-body or Heavy |
|---|---|---|
| EUROCONTROL CODA, ECAC area, 2022, actual turnaround (off-block minus previous in-block; Standard Inputs for Economic Analyses, chapter 18) | median 52 min (10th to 90th percentile 31 to 93); average 59 min (scheduled 50) | median 106 min (67 to 168); average 134 min (scheduled 119) |
| Madrid-Barajas, July and August 2016, scheduled turnaround of B737 and A319 to A321 (Rodríguez-Sanz and Herrera de la Cruz, ICAS 2020) | low-cost airline: mean 49 min, median 35; network airline: mean 58 min, median 50 | |
| Airbus, A320 planning manual, as quoted by Picchi Scardaoni et al. (2021) | full servicing 44 min, outstation 22 min | |
| Defaults here, longest item per turnaround | belt loader 47 min, GPU 35 min | GPU 55 min, belt loader 42 min |

CODA's averages use cut-offs of 150 min (Medium) and 180 min (Heavy) to leave out night stops. Medium and Heavy are ICAO wake turbulence categories: Medium includes the regional jets and turboprops above 7 t, Heavy the wide-body jets.

## Defaults of the GSE application

The application's own data are in `gse_application/model/database/`; how to rebuild them is in its [maintainer notes](../../gse_application/model/database/README.md).

### Emission factors

- **Source:** EMEP/EEA Guidebook 2023, chapter 1.A.4, Tier 3 base factors for diesel machinery (Table 3-6, per power band and technology level) and for non-handheld 4-stroke gasoline engines (Table 3-8, classes SN3 and SN4). These are emissions of engines in service, not the type-approval limits; for example, CO of a 130 to 560 kW Stage I diesel engine is 1.5 g/kWh, against a limit of 5.0.
- **Rows:** one per stage (Pre-Stage I, Stage I, II, IIIA, IIIB, IV, V), power band and fuel (Diesel, Gasoline). Where a stage did not apply at a power, the row holds the technology that was required there at the time:
  + diesel below 19 kW, and Stage I from 19 to 37 kW: not regulated before Stage V, the Guidebook's "1991-Stage I" level;
  + diesel 19 to 37 kW at Stage IIIB and IV: Stage IIIA;
  + diesel 37 to 56 kW at Stage IV: Stage IIIB;
  + diesel above 560 kW before Stage V: not regulated, the 130 to 560 kW "1991-Stage I" level;
  + gasoline at the diesel stages IIIA to IV: the gasoline Stage II level.
- **Low load:** diesel factors from the Guidebook are multiplied by its transient operation adjustment factor (Table 3-14), chosen by technology level and load factor (above 0.45, 0.25 to 0.45, below 0.25): for a Stage IIIA engine at load factor 0.25, CO x 2.05, NOx x 1.125, HC x 1.67, PM x 1.92. From Stage IIIB on the factor is 1.
- **Species:** the Guidebook's VOC factor is used for HC, and for gasoline its TSP factor for PM10 (for diesel the PM factor); both are approximations of the species OpenALAQS reports.
- **SOx:** 2 x sulphur content x fuel consumption (the Guidebook's method: all fuel sulphur emitted as SO2), with 10 mg/kg sulphur, the EU limit for diesel and petrol (Directive 98/70/EC) and for non-road gas oil since 2011 (Directive 2009/30/EC). For another fuel, `build_emission_factors.py --sulphur <mg/kg> --output <file>` writes a table to load in the application.
- **Gasoline class:** the Guidebook gives gasoline factors by displacement, not power; SN3 (100 to 225 cm3) is used below 19 kW and SN4 (225 cm3 or more) from 19 kW. Portable generators of the default list's size fall in SN3 (Honda EU2200i: 2.2 kW, 121 cm3; EU3000iS: 3.0 kW, 196 cm3); a larger small engine may be SN4, whose CO factor is 25 % higher (438 against 350 g/kWh).
- **Items without a factor** (an unknown stage, or a fuel such as CNG) are listed and stop the export unless the user confirms; Hybrid is not supported (enter the engine as Diesel or Gasoline with its share of the time).
- The EU type-approval limits (Stages I to V) are kept as a reference file (`gse_application/model/database/sources/eu_nonroad_diesel_limits.csv`); the application does not read it. Limits are not guaranteed upper bounds for engines in service, and a combined HC+NOx limit does not give a split between the two.
- The factors of the 5.4.4 application (type-approval limits of Stages I to IV, applied to every fuel) are in the history of `default_emission_factors.csv`; the profiles shipped with 5.4.4 are kept in `open_alaqs/database/data/legacy/default_gate_profiles_5.4.4.csv` (see [Recommendations](#recommendations-for-a-study), item 6).

### Equipment

- Power, load factor and fuel per item as in ICAO Doc 9889 Table 3-A2-1, or as in the earlier default list where an item was already there. The GPU load factor is derived from Zurich's fuel data (see [Assumptions](#assumptions-and-their-effect), item 7): 0.2 for the GPU of narrow-body, small-body and business aircraft, 0.3 for the wide-body GPU (same 142 kW unit, a separate item). Towbarless tugs are not in ICAO's table; their power (275 and 450 kW) lies within the manufacturer range for such tugs (Goldhofer: 231 to 291 kW up to 352 t, 390 to 520 kW up to 600 t).
- Stage: the stage in force in 2016 for each item's power, a scenario of a fleet about ten years old in 2026, not a measured distribution (transition provisions, exemptions and second-hand equipment mean that the stage in force at purchase need not be the engine installed): diesel below 19 kW not regulated (Pre-Stage I), 19 to 37 kW Stage IIIA, 37 to 56 kW Stage IIIB, from 56 kW Stage IV; gasoline below 19 kW Stage II, from 19 kW not regulated before Stage V (Pre-Stage I).
- Fuel: diesel for all engines except the cars and two small cleaning generators (gasoline); the baggage cart tractor is electric. ICAO lists diesel or gasoline for belt loaders and stairs; diesel is a scenario choice, not a fleet count. The gasoline factors are much higher for CO (438 g/kWh for SN4 against 1.5 to 2.2 for diesel): with gasoline belt loaders and stairs, CO per narrow-body remote turnaround rises from about 0.1 to 4 kg ([Sensitivity](#sensitivity)).
- Default time of a new assignment (minutes per operation): for a narrow-body aircraft, from ACRP Table 7 (half of the time per turnaround for equipment that works at arrival and at departure); otherwise ICAO's typical time or 10 min.
- Deterioration factor: 1 (a new engine), a no-deterioration scenario; the application accepts 1 or more.

## Assumptions and their effect

The assumptions are choices for an illustrative default, to be replaced by the airport's data; none is a general fact about airports and none is prescribed by ICAO.

| # | Assumption | Effect | What to do in a study |
|---|---|---|---|
| 1 | The fleet is diesel, at the stage in force in 2016, with no electric equipment except the baggage cart tractor. | In the Guidebook, a Stage I or II diesel engine of 56 to 560 kW emits 13 to 19 times more NOx per kWh than a Stage IV one; an electric item emits nothing at the gate. | Set stage, fuel and power of each item from the operators' equipment lists. |
| 2 | Operating times are ACRP 149's averages at US airports, at the gate only. The travel of tractors and trucks to and from the gate (ACRP Table 13: 5 minutes on average at a medium airport) is not included; it belongs to the airside vehicle traffic. | Times vary much between turnarounds (ACRP Table 5: belt loader 44 min on average with a standard deviation of 26 min). | Use observed times (ACRP 149 Chapter 4 gives a survey protocol). ACRP Tables 10 and 11 give times for medium and large airports. |
| 3 | One unit per equipment type, as in ACRP's tables. ACRP's observation form records each unit and each trip separately (its Appendix B; the example form lists six baggage tractor trips and two catering trucks for one MD-82 turnaround), but the report does not say whether its default time adds up the units of a type or averages them. If its times are equipment-minutes summed over the units, one unit is right; if they are per unit, one unit underestimates. ACRP's narrow-body times rest mostly on its own observations (up to 52 turnarounds per item); its wide-body times on earlier studies (2 to 7 turnarounds per item) and a 2004 survey at Philadelphia (11), with no observation of its own; its small-body times mostly on the Philadelphia survey (18) (its Appendix D, Table D-1). | Where several loaders or tractors serve an aircraft at once, one unit underestimates the emissions; the wide-body result (0.15 to 0.16 kg NOx) is below Zurich's 0.400 kg. | Set `count` and time from the airport's handling data; do not double by default. The [Sensitivity](#sensitivity) table shows the effect of doubling the equipment-minutes. |
| 4 | PIER stands have fixed 400 Hz power and pre-conditioned air: no GPU and no air climate unit. Fixed power is required: the EU Alternative Fuels Infrastructure Regulation (EU) 2023/1804, Article 12, requires electricity supply to stationary aircraft at all contact stands of TEN-T airports used for commercial air transport from 31 December 2024; this is a requirement on the supply, not evidence that it is used for every turnaround. Pre-conditioned air is not required by that regulation; it is installed at all 53 pier stands of Zurich (Flughafen Zürich 2018) and its use is mandatory where available at Amsterdam Schiphol (APU rules, 2024), but ACRP observed a mobile air conditioner for 41 min per narrow-body turnaround at US gates. | Without pre-conditioned air, an air climate unit would add about 21 g NOx and 77 g CO per turnaround (150 kW, load 0.5, Stage IV). | Check which pier stands have pre-conditioned air; assign the air climate unit to the PIER categories of the gates that lack it, and the GPU where fixed power is missing (outside the TEN-T airports). |
| 5 | REMOTE stands allow self-powered breakaway (no pushback) and passengers walk or are bused; buses are not included. | Pushback would add 7 to 12 min of tug time per departure. | Add the pushback tug or buses where they are used. |
| 6 | GPU at REMOTE and CARGO stands is a diesel unit; time: ACRP's 35 min (narrow-body, small-body), 55 min (wide-body cargo) and 66 min (narrow-body cargo). ACRP has no GPU time for wide-body passenger aircraft; 55 min is used. | The GPU gives about 6 % of the NOx and 22 % of the CO of a narrow-body REMOTE turnaround. A GPU at a remote stand can run for most of the turnaround: Buenos Aires measured 78 min, and the median turnaround in Europe is 52 min for Medium and 106 min for Heavy aircraft (see [Turnaround times](#turnaround-times-for-comparison)), against 35 and 55 min here. The same EU regulation requires electricity supply at the remote stands of TEN-T airports from 31 December 2029 (Member States may exempt airports with fewer than 10 000 commercial movements a year), produced without fossil fuels on site from 2030; its scope and exemptions at a given airport, and whether diesel GPUs are still used, have to be checked. | Use the airport's GPU times and type; where GPUs serve the whole turnaround, the time at the stand (less the minutes the APU runs before departure) is the upper bound; set the GPU to Electric (no emissions) where fixed power or electric units serve the remote stands, or remove it where the aircraft use the APU (calculated separately). |
| 7 | Load factors are ICAO's typical values (Table 3-A2-1) or those of the earlier default list: mostly 0.25; air climate unit and baggage tractor 0.5; fuel trucks and cabin cleaning 0.1. The GPU's are derived from Zurich's fuel data: 0.2 (narrow-body, small-body, business) and 0.3 (wide-body). | Published load factors differ by more than ten times for the same equipment (ACRP Table 19: baggage tractor 0.02 to 0.55). The lowest (NESCAUM 2003) were computed from the fuel the equipment used over its hours of use, idling included, which is how ACRP's times are counted (engine on). Zurich's GPU figures point the same way: 19.1 kg CO2 per hour for short-haul aircraft (Flughafen Zürich 2018, Table 10) is 6.0 kg diesel per hour, about 20 to 24 kW, or a load factor of 0.14 to 0.17 for the 142 kW default GPU (0.29 to 0.34 for long-haul, 38.2 kg CO2/h); the rating of Zurich's GPUs is not stated. ICAO's 0.5, the top of its 15 to 50 % range, would give the GPU of a narrow-body REMOTE turnaround 17 g NOx instead of 7 g. The 0.2 and 0.3 are provisional: the derivation is indirect (unknown rating and specific fuel consumption of Zurich's GPUs) and is not a calibration. Load factors and times must share one basis: ACRP's engine-on times include idling, so load factors from productive work only would overestimate. | Use load factors from fuel records or data loggers of the airport's equipment; for the GPU, the fuel used per hour of operation gives it directly. |
| 8 | Emission factors are European averages for engines in service; no deterioration (factor 1). | The Guidebook gives deterioration factors as a function of engine age and life (Table 3-11); old engines emit more. | Set the deterioration factor of old equipment. |
| 9 | Equipment that works at arrival and at departure gets half of its time at each. | The total per turnaround does not change; the split between the arrival and the departure hour does. | Split the time as observed where hourly results matter. |
| 10 | Cargo groups other than wide-body take ACRP's narrow-body cargo set; JET BUSINESS gets minimal service. JET MEDIUM and JET LARGE share the wide-body set, JET REGIONAL the narrow-body set. | Extrapolations, not observations. | Use the airport's handling of these groups. |
| 11 | The gate type stands for a set of stand properties (ICAO Table 3-A2-3): PIER has a boarding bridge, fixed 400 Hz power and pre-conditioned air, and needs pushback; REMOTE has none of these, allows self-powered breakaway and gets stairs and a GPU; CARGO is a stand for freighters with a GPU and pushback. | A stand that differs (a remote stand with fixed power, a pier stand without pre-conditioned air) gets the wrong equipment. | Give such stands the gate type whose equipment they need, or assign the equipment of each gate type to match its stands; ICAO's properties are listed in [Recommendations](#recommendations-for-a-study), item 2. |
| 12 | At REMOTE stands both the APU (OpenALAQS default times from `default_apu_times`: 19 min at arrival and 22 min at departure for jets other than JET BUSINESS, 41 min per turnaround) and the GPU (17.5 or 27.5 min per operation) run. | APU and GPU can both run during a turnaround (the APU at start-up, before departure and for air conditioning), so running both is not by itself double counting; but the default APU time is that of a stand without gate power. ICAO's APU estimates are 0.23 to 0.26 h per cycle (14 to 16 min) with gate power and 0.87 h (narrow-body) or 1.0 to 1.5 h (wide-body) without (Doc 9889, Appendix 1 to Chapter 3, Table 3-A1-4). For an A320neo (APU 131-9 in `default_aircraft_apu_ef`: 0.768 kg NOx/h, 0.564 kg CO/h), 41 min of APU give 525 g NOx and 386 g CO per turnaround, 14 to 16 min give 177 to 200 g NOx and 130 to 147 g CO; the GPU of the REMOTE JET SMALL profile gives 7 g NOx and 25 g CO. The APU time decides far more than the GPU. At PIER stands the defaults are consistent: no GPU, and APU times of at most 3 min at arrival and 8 min at departure. | Decide per stand whether the aircraft use gate power (GPU or fixed) or the APU, and set the APU times (`default_apu_times`, or `apu_code`) and the GPU consistently, from the airport's rules on APU use. The defaults are not changed here. |

## Sensitivity

Grams per turnaround (arrival plus departure, GSE plus GPU) when one assumption changes and the others stay at the defaults. Electric items stay electric. Reproduce with `python gse_application/model/database/build_default_gate_profiles.py --sensitivity`.

| Case | Remote Jet Small NOx | Remote Jet Small CO | Remote Jet Small PM10 | Remote Jet Large NOx | Remote Jet Large CO | Remote Jet Large PM10 |
|---|---:|---:|---:|---:|---:|---:|
| Defaults | 106 | 113 | 10.0 | 158 | 213 | 14.4 |
| All combustion items Stage IIIA | 236 | 191 | 21.6 | 454 | 369 | 38.3 |
| All combustion items Stage V | 69 | 90 | 0.8 | 107 | 185 | 1.6 |
| Load factors x 0.5 | 57 | 64 | 6.2 | 84 | 118 | 8.9 |
| Load factors x 1.5 (at most 1) | 159 | 169 | 15.1 | 237 | 320 | 21.6 |
| Equipment-minutes x 2 (two units, or time doubled) | 212 | 225 | 20.1 | 316 | 427 | 28.8 |
| Deterioration factor 1.2 (not SOx) | 127 | 135 | 12.0 | 190 | 256 | 17.3 |
| Belt loaders and stairs on gasoline (Pre-Stage I) | 85 | 4156 | 5.7 | 143 | 4580 | 10.7 |
| GPU replaced by fixed electrical power | 100 | 88 | 9.6 | 143 | 155 | 13.4 |

The engine technology and the fuel of the belt loaders and stairs move the result most. The gasoline case changes the technology too (gasoline engines from 19 kW were not regulated before Stage V), so it is not a fuel-only comparison; its 21 to 37 times higher CO is a model uncertainty to resolve with the airport's fleet, not a sign that gasoline equipment is absent. The effect on an inventory depends on the airport's traffic mix and is not shown here.

## Recommendations for a study

1. **Equipment.** Get the equipment lists of the ground handlers and operators: type, engine power, fuel, emission stage (or year of manufacture) and whether electric. Enter them in the GSE tab of the [GSE application](../../gse_application/README.md).
2. **Stands.** For each gate type, find which stands have fixed 400 Hz power, pre-conditioned air, a hydrant system and a boarding bridge (ICAO Doc 9889 Table 3-A2-3); they decide which equipment is needed.
3. **Times and counts.** Observe a sample of turnarounds per aircraft size, or ask the handlers, for the operating time and number of units of each item at arrival and at departure. ACRP Report 149 Chapter 4 describes how to collect them and how many observations are needed (its Table 5).
4. **Assign and export.** In the GSE application, assign the equipment to each category (aircraft group, gate type, arrival or departure) with its time and count, calculate, and update the study's `default_gate_profiles`. Categories you do not edit keep their rows; an edited category with nothing emitting gets zero rows. The application lists, before writing, any row of your own it would replace and any emissions it would set to zero.
5. **Check.** Compare the result per turnaround with the table [above](#result-per-turnaround) and with ICAO's values; a large difference should be explained by the airport's equipment or procedures.
6. **Existing studies.** A study made with 5.4.4 or earlier keeps its old table, so its results can be reproduced. To take the new defaults while keeping the rows you added or exported: `python gse_application/model/database/apply_gate_profiles.py study.alaqs --dry-run` lists what would change, with NOx and CO per operation before and after, and without `--dry-run` the script writes a backup and replaces only rows that are exactly as shipped with OpenALAQS (compared on their whole content, so a shipped row you edited is kept; `--replace-modified` replaces it too). It stops, with nothing changed, if the study has two rows for one category and class, or if the profiles file is empty or invalid. `--profiles legacy` puts back the 5.4.4 set. Profiles exported by an earlier version of the GSE application must be recalculated (see [Upgrading](../user/UPGRADING.md)).

## How the data were checked

- The source tables were compared cell by cell with the text of the published PDFs: Guidebook Table 3-6 (550 cells, pages 37 to 38), Table 3-8 rows SN3 and SN4 (108 cells, pages 39 to 40), Table 3-14 (45 cells, page 46); ICAO Doc 9889 Tables 3-A2-1 (page 3-A2-3) and 3-A2-4 (page 3-A2-6); ACRP Report 149 Tables 6 to 8 (pages 36 to 45). No differences.
- The equipment powers and load factors were compared with ICAO Doc 9889 Table 3-A2-1: they match its values or lie within its ranges, except the cargo loaders (62 and 59 kW against 60), cargo delivery (33 against 30) and the lavatory and water trucks (110 against 120), all values of the 5.4.4 list; the towbarless tugs (not in the table; manufacturer data); and items without a row in the table, with the values of the 5.4.4 list: cabin cleaning truck, van and vehicle, gear-mounted pushback tractor, line maintenance truck and the cleaning generators.
- The shipped profiles are rebuilt from the data by a script, and the test suite checks that the shipped table equals its output, that every stage has a factor at every power and fuel, that the factor table has no overlapping or incomplete rows, that SOx follows the fuel sulphur, the grams of one item computed by hand from the Guidebook's printed values, the ACRP times of the turnarounds, ICAO's two worked examples, the fuel and CO2 check table above, and that OpenALAQS (plugin) computes from the exported profiles the grams the application computed.

## References

- ICAO (2023). *Airport Air Quality Manual*, Doc 9889, 3rd edition, with Corrigendum 1 (1 March 2024). Chapter 2 (2.4.11 to 2.4.13), Appendix 1 to Chapter 3 (APU, Table 3-A1-4), Appendix 2 to Chapter 3 (Aircraft handling emissions), Chapter 4 (4.2.9, 4.3). [PDF](https://www.icao.int/sites/default/files/environmental-protection/Documents/Publications/9889_cons_en.pdf)
- KB Environmental Sciences (2015). *Improving Ground Support Equipment Operational Data for Airport Emissions Modeling*. ACRP Report 149, Transportation Research Board. [doi:10.17226/22084](https://doi.org/10.17226/22084)
- EEA (2023). *EMEP/EEA air pollutant emission inventory guidebook 2023*, chapter 1.A.4 Non-road mobile machinery. [Chapter](https://www.eea.europa.eu/en/analysis/publications/emep-eea-guidebook-2023/part-b-sectoral-guidance-chapters/1-energy/1-a-combustion/1-a-4-non-road)
- Sznajderman, L., Ramírez-Díaz, G., Di Bernardi, C. A. (2021). Influence of the Apron Parking Stand Management Policy on Aircraft and Ground Support Equipment (GSE) Gaseous Emissions at Airports. *Aerospace* 8(3), 87. [doi:10.3390/aerospace8030087](https://doi.org/10.3390/aerospace8030087)
- Directive 97/68/EC and Regulation (EU) 2016/1628 (emission limits of non-road engines); Directive 98/70/EC and Directive 2009/30/EC (fuel sulphur).
- Goldhofer, brochures of the »PHOENIX« AST-2 and AST-1X towbarless tractors (engine power).
- Regulation (EU) 2023/1804 on the deployment of alternative fuels infrastructure (AFIR), Article 12, electricity supply to stationary aircraft.
- Flughafen Zürich AG (2018). *Aircraft Ground Energy Systems at Zurich Airport*, version 3. [PDF](https://media.flughafen-zuerich.ch/-/jssmedia/airport/portal/dokumente/das-unternehmen/politics-and-responsibility/environmental-protection/technische-berichte/2018_zrh_aircraft-ground-energy-system.pdf)
- Royal Schiphol Group (2024). *Follow the APU rules*, factsheet.
- NESCAUM and CCAP (2003). *Controlling Airport-Related Air Pollution*, Table II-16, adjusted load factors.
- EUROCONTROL. *Standard Inputs for Economic Analyses*, chapter 18 Turnaround time. [Web](https://ansperformance.eu/economics/cba/standard-inputs/chapters/turnaround_time.html)
- Rodríguez-Sanz, Á., Herrera de la Cruz, J. A novel approach for turnaround time allocation based on reinforcement learning. ICAS 2020. [PDF](https://www.icas.org/icas_archive/ICAS2020/data/papers/ICAS2020_1015_paper.pdf)
- Picchi Scardaoni, M., Magnacca, F., Massai, A., Cipolla, V. (2021). Aircraft turnaround time estimation in early design phases. *Journal of Air Transport Management* 96, 102122.
