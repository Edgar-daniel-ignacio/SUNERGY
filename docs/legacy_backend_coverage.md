---
title: Legacy audit and backend coverage
role: Reconcile the original investigation and map capabilities to implementation and references
retrieve_when: Recovering legacy behavior, checking a disputed claim or choosing the next backend slice
read_scope: Relevant audit finding or capability; follow the original chapter, symbol and capture
authority: Source-audited reconciliation; static findings and executed coverage remain distinct
verify: Inspect named source and actual reference assertions before extending a claim
---

# Legacy audit and backend coverage

Start with the collaborator's [overview](legacy-refactorizacion/README.md), its
[chapter catalogue](legacy-refactorizacion/README.md#8-índice-de-documentos) and
[index](legacy-refactorizacion/index.json). They preserve the original author's
understanding, terminology, implicit contracts and intended refactor. This document
owns the independent audit and legacy-to-modern coverage, not a replacement
function inventory. Modeling interpretation belongs in [assumptions](assumptions.md).

## Audit scope and confidence

The current audit reviewed chapters 00–11, the overview, index and four diagrams,
then checked consequential claims at their named functions, callbacks and data
consumers. Source identity is the frozen [inventory](evidence/legacy_inventory.json).
Static source findings below do not claim that the full dashboard, original
workbook or annual/correction branches executed.

| Evidence checked | Result and scope |
|---|---|
| All 109 indexed functions | Names, start/end lines and spans match the two main source files. This audit found no omitted top-level function in that pair. For the wider scope of 609 definitions and 598 unique IDs see [AST D-01](mapas/discrepancias.md#L24). |
| Callback/layout reachability | 23 decorated callbacks plus 22 distinct layout factories give 45 static roots. The trace reaches 103/109 functions and corroborates the six listed disconnected helpers. External callers remain possible. The [nine MVP roots](mapas/discrepancias.md#L26) answer a narrower question. |
| Counts and source spans | State counts/spans agree with the index. The six largest functions total 7,013/13,516 function-span lines (51.89%), or 47.08% of 14,896 raw lines. Denominators matter. |
| Repeated selector structure | The large curve callback has 84 `Metodo` branches, 28 `Seleccion` branches and 113 return statements of width 13. These are branches, not 113 distinct output ports. |
| Reported duplication/liveness metrics | The 91% duplication, 44 groups/166 blocks and 132 unused assignments remain collaborator-reported measurements; the originating benchmark tools/method artifacts are absent. Their source pointers remain useful, but the exact metrics were not independently reproduced. |
| External modules | Their indexed locations were checked separately. Top-level definitions include ten functions and one class outside the 109. The [call graph](mapas/discrepancias.md#L25) counts the class's two methods as separate nodes. |
| Numerical execution | This static audit added no numerical or empirical evidence. The [current comparisons](#capability-to-implementation-coverage) include both point and annual cases. |

## What the original chapters uniquely provide

Use 00 for conventions, 01–02 for the system/data story, 03 for implicit boundaries,
04/index for exact function locators, 05–07 for duplication/defects/missing work,
08 for the author's report-to-code account, and 09–11 for proposed organization,
unresolved decisions and historical implementation order. Proposals in the last
three chapters are valuable design input, not accepted contracts or proof of
scientific validity. Their own frontmatter narrows retrieval.

## Consequential findings and corrections

The original chapters retain local tagged corrections. This table is the compact
cross-chapter disposition; follow the cited source/operation for details.

| Claim or seam | Audited conclusion | Trace / consequence |
|---|---|---|
| Counts, IDs and overview language | The panel contains 24 functions but 23 callbacks. Some README ID examples are invalid; duplication percentages use differing denominators. Unsupported statements that the physics is sound are interpretations. | Original README/01/04/05 and the index; current audit preserves the valid locators and separates measured/reported/proposed claims. |
| Weather acquisition and length filtering | `Clima` returns `SmartNDH`, supports direct supplied arguments and creates keys for fetched lengths. TMY forces 60-minute requests. Downstream POA/Sandia/writers impose length gates; acquisition does not universally discard nonstandard lengths. Metadata describe the last fetched response, not every year. | `Primer_Funcion_Clima.Clima:64–183`, `SmartNDH:43–56`; C-01 and WX-01. Separate source records, temporal interpretation and downstream filtering. |
| Import versus execution side effects | Full helper import requires UI/plotting dependencies. CSV deletion and upload rewriting occur inside called helpers, not proven import-time deletion. | Helper top-level AST and writer/upload bodies; isolated capture must inspect both dependencies and selected call effects. |
| Catalog reference temperature | The catalogue selector places `Average NOCT` in slot 9; `Placa_D1/D2` name it `temp_ref`; annual PE consumes it as fit reference temperature. Detailed IV_R instead forces 25 °C. | Dashboard `render_content:969–1080`, helper `Placa_D1/D2:1017–1057`, `PE:1390`; IN-02. This semantic mismatch is not repaired by field normalization. |
| Preset versus discarded manual input | A displayed 250 W preset is legitimate behavior. The silent-input problem is the INSERT path's reuse of `Placa_Prueba`, which replaces the supplied fields. | B-06, preset defaults/callback branches and IN-01; keep preset identity separate from manual-input preservation. |
| Thermal contracts and reachability | Sandia has six a/b entries but four deltaT entries; the UI exposes 1–4. Direct helper/externally supplied selectors 5–6 remain an out-of-domain failure risk. Unsupported lengths are ignored; missing POA can fail immediately. Faiman/NOCT lack Sandia's length predicate. | `Temperature_sandia:785–800`, `Sandia_options:762–783`, thermal callback; TH-01/02. Capture exposed selectors and helper failure regimes separately. |
| Annual equations | `PE` already applies irradiance in current before multiplying Vmp×Imp. The wording of [model D-01](legacy-refactorizacion/10-decisiones-pendientes.md#L20-L40) does not justify another factor. Stored `nNsVth` and temperature-coefficient meanings need scientific review. | `PE:1488–1508`, AN-01 and IV-01; no corrected default selected. |
| Compound missing-column condition | Only the literal `NOCT` operand is always truthy; the complete condition still depends on Sandia/Faiman columns. The branch reading all three temperatures is normally supplied by thermal selection `[1,2,3]`; other PE_NOCT branches use different selections. | B-08; characterize missing-NOCT inputs and reachable callers instead of asserting unconditional application failure. |
| Float/list arithmetic | IV_CI2 reads pandas scalars. NumPy scalar subtraction can dispatch successfully over a list, unlike plain Python float subtraction. The asserted TypeError is dtype-dependent. | [B-09 in CI2](../backend/tests/test_iv_executable.py#L581-L620) is a [V1 compatibility exception](../ROADMAP.md#L52-L57). The dtype in the original workbook remains unverified. |
| UI failure/default scope | The malformed fallback is a real arity defect for cleared/unknown selection; the default is `SELEC`. Bootstrap table style defects affect five returns. Missing-correction zeroes are callback outputs, not initial store data. | B-11/12/13 and the actual callbacks; do not turn conditional symptoms into startup facts. |
| Correction method versus curve origin | Both `correction_IV` and `_s` support M2/M2N. `_s` identifies simulated-curve inputs, not the normalized method; their fitting grids/coefficient/k strategies differ. | Chapters 08–10, `correction_IV:7304–7534`, `correction_IV_s:7609…`; EV-01. Method, origin and fit strategy are separate axes. |
| Effective versus reported temperature | IV_CI_cor first uses sensor average for translation, then overwrites Tmod with a Voc-derived value for corrections/simulation, while output metadata retain the sensor average. | `IV_CI_cor:5957–6015` and repeated branches; EV-01 and the correction lineage diagram. Sensor averaging alone is not the effective correction contract. |
| Statistical/report linkage | Source bootstrap uses 3,000 × 12 and minimum-length truncation; the summary reports 4,000 × 15 and 255 positions. `Comprobacion` fixes n=30 / df=29. A displayed 95% label does not validate the statistic or historical method linkage. | Bootstrap/Bootstrap2/Comprobacion and summary §4.10; EV-01. Preserve RNG/sample/ordering rules before any controlled alternative. |
| Design equivalence and estimates | `Solar_pos_e(tilt=None)` equivalence is proposed, not current behavior; `float(None)` fails. Refactor line/function totals and coverage predictions are estimates. | Chapter 09; preserve dimensions-as-data intent without adopting hypothetical contracts/counts. |
| Workbook identity and preservation | Earlier workbook observations are collaborator-reported because originals are absent. Positional sheet consumption can misassociate or fail. `guardar_archivo` rewrites the workbook, so preserving original bytes is a deliberate modern safeguard. | C-05/R-03/R-04, upload helper and EV-01; retain author observations without inferring source availability or identity. |

## Capability-to-implementation coverage

**Temixco MVP.** The [F2 review](implicaciones.md#L111-L117) covers one preset
module, hourly TMY, Faiman and `PE` without correction. The [local F3-003 result](implicaciones.md#L135-L149)
adds offline S8 callback comparisons and a Chromium check of the new Dash UI.
[General F3-001 and F3-002 acceptance](../KANBAN.md) remains open.

| Stage / legacy boundary | Current behavior | What the tests establish | Remaining limit |
|---|---|---|---|
| S0 · `Placa_Prueba`, `Placa_D1/D2`, C-06 | `plate.py` builds preset, manual and CEC CSV plates. | [Preset](../backend/tests/parity/test_preset_parity.py) compares panel fields. [Manual INSERT](../backend/tests/parity/test_insert_b06_parity.py) preserves input where B-06 substituted 250 W. [CEC](../backend/tests/test_plate.py) checks row mapping and rejection. | The source workbook resolver remains unavailable. Catalogue identity, redistribution and fit reference temperature need separate evidence (IN-02). |
| S1 · `Clima` / `SmartNDH`, C-01 | `nsrdb.py` can fetch TMY or specified years (SY). `weather.py` validates in-memory records. | [Temixco weather](../backend/tests/parity/test_weather_columns_parity.py) compares timestamps, calendar and weather columns for 8,760 rows. [Client tests](../backend/tests/test_nsrdb.py) inject responses. | The [TMY snapshot](../tests/fixtures/legacy/tmy/raw/meta.json) records mapped data. Original provider bytes and per-year SY provenance remain gaps. |
| S2 · `Solar_pos`, `Solar_pos_e` | `poa.py` derives tilt from latitude with 180° azimuth or takes both angles explicitly. | [POA comparison](../backend/tests/parity/test_poa_parity.py) covers five columns in both modes at the same orientation. | Vary site, orientation and time series independently. |
| S3 · `Temperature_feinman`, `Temperature_sandia`, `Temperature_NOCT` | `thermal.py` supports point and series calculations. | [Annual Faiman](../backend/tests/parity/test_faiman_g_parity.py) compares the Temixco frame. [Sandia and NOCT](../backend/tests/test_thermal_models_executable.py) have execution checks. | Annual references for selectors 1–4 and NOCT, including legacy length gates, remain open. Separate [point references](reproduction.md#existing-reference-boundaries) cover Faiman and NOCT. |
| S4 · `Factor_Idealidad`, PE families, C-02/03 | `electrical.py` builds timestamped electrical outputs for one or two modules. | [Combination tests](../backend/tests/test_electrical.py) exercise seven thermal subsets. [PE comparison](../backend/tests/parity/test_pe_parity.py) checks 11 columns plus time for the MVP. | Preserve module identity, intermediate fit choices and branch-specific column order in further cases. S4 power is a series in W. |
| S5 · `resume_df`, `resume_IV` | `summary.py` computes extrema and I–V conditions from filtered S4 rows. It rounds the assembled frame safely (B-07). | [MVP tables](../backend/tests/parity/test_summary_parity.py) cover isolated S5 and S0–S5. [Structural tests](../backend/tests/test_summary.py) document the retained Faiman voltage mismatch (B-04) and misleading minimum-temperature labels (B-05). | The [Rule 7 exception](../ROADMAP.md#L52-L57) preserves B-05 for exact V1 comparison. Any correction requires separate review and versioning. |
| S6 · `IV_R` (F-058), `IV_R1/2`, VE, CI | `iv.py` builds PE curves from S5 conditions, VE curves on a selected grid or uncorrected CI curves from a workbook. | [MVP PE comparison](../backend/tests/parity/test_pe_curve_parity.py) checks curves, markers and table. [Other executable paths](../backend/tests/test_iv_executable.py) have a different scope from [point IV_R](reproduction.md#existing-reference-boundaries). | [VE files](../tests/fixtures/legacy/s6/meta.json) await comparison. CI needs linked measurements. Direct CI correction reports unavailable. S7 is a separate call. |
| S7 · C-05, `correction_IV`, `correction_IV_s` | `measurements.py` reads the book. `iv.py` prepares the measured and simulated inputs. `correction.py` applies M2 or M2N. | [Identity checks](../backend/tests/test_measurements.py), [temperature chain](../backend/tests/test_iv_chain.py) and [correction tests](../backend/tests/test_correction.py) exercise synthetic cases. | Establish original workbook permissions and module linkage, then compare sensor and inferred temperatures, fits and outputs (EV-01). |
| S7 · `Bootstrap`, `Bootstrap2`, `Comprobacion` | Optional representative curve and statistics in `correction.py`. | [Seeded comparisons](../backend/tests/test_bootstrap.py) execute selected legacy functions on synthetic inputs, including continued RNG state for `Simu_Med`. | Historical sample sizes, truncation and RNG provenance remain unresolved. |
| S8 · dashboard callbacks | [Dash](../frontend_dash/adapter.py) consumes Python results in memory. The [control map](mapas/f3-002-controles-legacy.md) traces inputs and outputs. | [Callback tests](../frontend_dash/tests/test_s8_parity.py) use seven legacy artifacts for the MVP. [Two-module tests](../frontend_dash/tests/test_flask_inprocess.py) compare each CEC position to its own single-module run. | The latter still needs an independent legacy comparison. Legacy browser rendering and the [screen criterion](tolerancias.md#L105) remain open. |

For producers and consumers see [architecture](architecture.md) and the
[scientific index](mapas/ontologia.json). The [reproduction contract](reproduction.md)
distinguishes independent comparisons, execution tests and asset checks.

## Ordered remaining reproduction work

Suggested sequence for the [open comparisons](../KANBAN.md), subject to the
[roadmap’s acceptance criteria](../ROADMAP.md#cierre-de-fase). Scientific review, empirical evaluation
and calibration have separate evidence requirements.

1. Hold the weather and Faiman choices fixed. Compare two distinct CEC modules
   against independent legacy S4–S6 and S8 outputs for PE. Check the plate,
   summary, curve and labels for each position, including B-02 crossovers.
2. Vary Sandia selectors, NOCT, orientation and SY chronology separately.
   Characterize legacy failures, summary filters and VE grids, retaining
   intermediate records and branch-specific coefficients.
3. Recover the original measurement evidence for CI and S7. Verify module and
   sensor identity before comparing normalization, M2/M2N and representative
   curves. Preserve RNG state and draw order for each origin.
4. Resolve the remaining screen criteria and cross-review each intended branch
   or record an explicit reviewed exclusion. Local MVP closure is scoped to the
   case above.
