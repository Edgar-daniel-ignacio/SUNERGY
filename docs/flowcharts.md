---
title: Backend transformation lineage
role: Trace the annual pipeline, point calculations and observed legacy data chains
retrieve_when: Following a producer-consumer chain or changing a transformation boundary
read_scope: Relevant diagram and linked operation records; not the whole legacy inventory
authority: Diagrams explain named code paths, not execution coverage or scientific approval
verify: Check actual callers, branch conditions and the corresponding assumption and coverage entries
---

# Backend transformation lineage

Start with the [interactive Archify map](mapas/backend.html) or look up a
stage in the [scientific index](mapas/ontologia.json). Use the
[coverage map](legacy_backend_coverage.md) to check which branches have
independent comparisons and [assumptions](assumptions.md) for meanings and
equations. The diagrams below distinguish modern point calculations from the
frozen legacy chains.

## Modern annual module workflow

The [Dash adapter](../frontend_dash/adapter.py#L1715-L1749) calls
[`run_pipeline`](../backend/src/sunergy/application.py#L646-L796) in memory.
The sequence matters. A later stage may consume an earlier input directly.

1. **S0–S4.** S0 resolves one or two module nameplates and thermal settings.
   S1 checks the weather series. S2 takes coordinates and orientation from
   the request and computes irradiance in the plane of the module. S3 produces temperatures for the selected models.
   S4 combines those series with each nameplate to calculate annual electrical
   outputs.
2. **S5–S6.** A filtered view of S4 supplies extrema and PE curve conditions.
   [VE uses its own grid](../backend/src/sunergy/application.py#L483-L585).
   CI uses a measurement book and declared conditions. CI2 also uses the
   second module's measured curve and annual series after any SY year selection,
   before the S5 month and zero filters.
3. **S7.** After S6 succeeds, [optional correction](../backend/src/sunergy/application.py#L587-L644)
   takes the selected plate and workbook directly. It derives temperature,
   corrects measured or simulated curves and optionally computes representative
   curves. The S6 curve is not an input.
4. **S8.** [Dash](../frontend_dash/adapter.py#L1263-L1355) presents the S4
   series, S5 tables, S6 curves and any S7 results. The [control map](mapas/f3-002-controles-legacy.md)
   links selectors to the corresponding operations and tests.

## Implemented modern point calculations

```mermaid
flowchart LR
    snapshot["Local original snapshot<br/>source identity and expected hash"] --> fetch["fetcher.py<br/>verify bytes and map inspected fields<br/>retain source values and order"]
    fetch --> ivinput["compatibility.py<br/>explicit module, conditions and comparison inputs"]
    explicit["Direct supplied point request"] --> ivinput
    ivinput --> application["application.reproduce_legacy_iv"]
    subgraph iv["model.py — legacy-iv-r-v1"]
        application --> fit["IV-01 / IV-02<br/>CEC fit conversions and forced settings<br/>retain all six parameters"]
        fit --> translation["De Soto at supplied G / cell temperature<br/>raw-alpha behavior; Adjust omitted"]
        translation --> solver["IV-03<br/>seven solver metrics<br/>100 ordered voltage/current points"]
        solver --> errors["Five benchmark error metrics<br/>legacy denominator and table rounding"]
    end
    errors --> ivoutput["Validated result<br/>supplied/effective inputs, parameters, curves and table"]
    ivoutput --> api["Thin FastAPI compatibility endpoint"]
    thermalinput["thermal_contracts.py<br/>ordered points and explicit Faiman, Sandia or NOCT parameters"] --> thermalapp["application.request_thermal"]
    thermalapp --> thermal["thermal.calculate_thermal — TH-01 / TH-02<br/>immutable point temperatures"]
    thermal --> thermaloutput["Validated profile, unit, IDs and temperatures"]
```

Source mapping ends before coefficient interpretation. The model owns
fit conversions, overrides, solver/grid and error meaning. The thermal point
request is a direct Python call. [FastAPI](../backend/src/sunergy/api.py) exposes
the IV_R compatibility endpoint separately. The reserved general module I–V
endpoint still returns HTTP 501. [IV-05](assumptions.md#iv-05--cec-translation-and-the-alpha-audit)
traces the separate Python comparison from nameplate and explicit conditions
through a CEC fit to STC residuals and operating curves.

## Observed legacy weather-to-electrical chain

```mermaid
flowchart LR
    %% #to-review: corrected weather/POA lineage and catalogue NOCT-to-fit-reference mapping; see WX-01 and IN-02.
    response["Clima / SmartNDH — S1, C-01<br/>weather frames by fetched length<br/>last response metadata"] --> poa["Solar_pos / Solar_pos_e — S2<br/>downstream length gate<br/>pvlib position and explicit/default orientation"]
    poa --> irradiance["Mutated NDH with POA columns"]
    irradiance --> temperature["S3 — TH-01 / TH-02<br/>selected thermal columns<br/>Sandia length/selector rules differ"]
    preset["Preset or manual producer<br/>IN-01: INSERT can discard supplied values"] --> module["C-06 module record"]
    catalog["Catalogue Average NOCT"] --> reference["Slot 9 named temp_ref — IN-02<br/>annual fit reference meaning unresolved"]
    reference --> module
    module --> annual["PE families — S4, AN-01<br/>fit and electrical time series<br/>branch-specific coefficient/cleaning behavior"]
    temperature --> annual
    annual --> summaries["S5 summaries/extrema<br/>labels, selections and errors"]
    summaries --> curves["S6 detailed curve branch<br/>IV_R / VE / CI families<br/>distinct settings, grids and returns"]
    annual --> output["S8 tables, plots and file consumers"]
    curves --> output
```

This is source lineage, not modern annual reproduction. Acquisition
can retain lengths that downstream consumers ignore. Unused manual seasonal
calculations can still require fields/fail, but the returned POA chain consumes
pvlib position. The catalogue temperature mapping and upstream preset/manual
behavior must remain visible before sharing a numerical kernel.

## Observed measurement, correction and statistical chain

This diagram follows the legacy workbook and callback path. The modern reader
and random-state handling are described in [EV-01](assumptions.md#ev-01--measurements-correction-and-statistical-synthesis).

```mermaid
flowchart TD
    %% #to-review: corrected upload preservation, effective/reported temperature, method/origin and statistical lineage; see EV-01.
    upload["Original workbook supplied by user"] --> rewrite["guardar_archivo<br/>rewrites Uploaded_.xlsx via pandas<br/>not byte preservation"]
    rewrite --> workbook["Info rows and positional curve sheets<br/>module/sensor linkage must be established"]
    workbook --> sensors["Voc, Irrad1, Temp1, Temp2"]
    sensors --> mean["Sensor mean temperature"]
    mean --> desoto["De Soto translation<br/>initial parameters at sensor mean"]
    desoto --> inferred["Voc-derived Tmod overwrite<br/>uses nNsVth / beta / irradiance ratio<br/>dimensional interpretation unresolved"]
    sensors --> inferred
    inferred --> measured["Measured-origin correction_IV<br/>dispatch M2 or M2N"]
    inferred --> simulation["IV_sim at inferred Tmod"]
    simulation --> simulated["Simulated-origin correction_IV_s<br/>dispatch M2 or M2N<br/>different fit grid / k strategy"]
    workbook --> measured
    mean --> metadata["Reported temperature metadata<br/>retains sensor mean"]
    measured --> comparison["Corrected curves and comparison tables"]
    simulated --> comparison
    metadata --> comparison
    comparison --> aggregate["Promedio aggregates result tables<br/>not sensor selection"]
    comparison --> bootstrap["Bootstrap / Bootstrap2<br/>minimum-length truncation<br/>separate random draws; current 3000 × 12"]
    bootstrap --> intervals["Comprobacion<br/>fixed n=30 / df=29 and t-based interval label<br/>statistical applicability unresolved"]
```

This representative source chain preserves three different temperature
roles and separates correction method from curve origin/fit strategy. It does not
replace the branch-specific code or prove statistical validity. The supplied
summary's reported bootstrap method differs from current source. Original
measurements, historical algorithm identity, RNG state and calibration/evaluation
lineage are still needed; see EV-01 and the original chapters 03/08/10.

## Verification boundary

Independent original-source captures feed the compatibility comparisons described
in [reproduction](reproduction.md). Schema checks, numerical reproduction,
scientific formulation checks, observations and calibration have separate evidence
requirements. Neither these diagrams nor current tests approve a disputed modeling
choice or the full backend.
