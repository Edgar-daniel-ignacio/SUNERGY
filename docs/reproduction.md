---
title: Legacy reproduction contract
role: Independent-reference requirements and compatibility comparison boundaries
retrieve_when: Capturing, porting or comparing a named legacy capability
read_scope: Relevant profile, environment, preservation boundary and comparison policy
authority: Software reproduction contract; separate from scientific or empirical acceptance
verify: Check manifests and actual assertions for every claimed branch and record
---

# Legacy reproduction contract

Reproduction compares a named original implementation with a modern implementation
under equivalent effective inputs. The [coverage map](legacy_backend_coverage.md)
owns current capability status. A representative point calculation does not close
the full backend gate, and a reproduced defect is not an accepted scientific
choice.

## Separate acceptance questions

| Assessment | Required evidence |
|---|---|
| Boundary validity | Explicit fields, units, domains, identity, missing-value and cross-field checks. Parsing success alone is not numerical validity. |
| Reproduction | Independent original-source outputs, exact boundary/environment identity, complete structure/record checks and justified per-quantity comparison. |
| Scientific verification | Applicable primary formulations, unit/parameter coherence and independent numerical/physical checks. |
| Empirical comparison | Original observations, conditions, uncertainty, exclusions and normalization lineage. |
| Calibration | Uncalibrated baseline, fitted identities/values, objective/bounds/method and separate fitting versus held-out evaluation evidence. |

## Independent reference contract

Use [`CaptureManifest`](../backend/src/sunergy/regression.py) for independently
executed legacy captures. [`AssetManifest`](../backend/src/sunergy/contracts.py)
describes a snapshot by origin, bytes, hash and consumer. The
[manifest test](../backend/tests/test_manifest_conformance.py) checks the schema
of each `meta.json` by kind. Numerical agreement requires separate assertions.

Generate references from unchanged legacy code independently of the replacement.
Inspect import dependencies and called-function side effects first. Isolated
runners must make any extraction, interception or compatibility intervention
inspectable without changing the numerical body.

Each capture identifies source revision/files/hashes, exact entrypoint/branch,
wrapper, dependency environment, supplied and effective inputs, raw outputs and
hashes. Record source snapshots/permissions where applicable, units/conversions,
model/fit/solver/settings, grids/endpoints/order, time conventions, missing/nonfinite
behavior, and RNG algorithm/state/draw order for stochastic paths. Unknown
historical metadata remains a limitation, not a license to infer it.

Preserve original upload bytes and source identity separately from normalized or
fitted data. Capture-time review metadata is historical; do not edit frozen
manifests to report later progress. Current coverage assessment belongs in the
maintained map. New captures use new isolated destinations and deliberately
selected redistributable inputs.

## Existing reference boundaries

### Point replay

The [point registry](../tests/fixtures/legacy/capture_status.json) lists five
`manifest.json` files. Its remaining-work list describes the inspected revision.
[`check_repository.py`](../scripts/check_repository.py) checks artifacts for all
five registered manifests. [Default replay](../scripts/replay_backend.py) selects
two IV_R manifests for the current OS and architecture plus one thermal manifest.

| Profile | Compared output | Scope |
|---|---|---|
| `legacy-iv-r-v1` | Two separate module cases per Windows/Linux x86-64 environment, six ordered conditions and 600 voltage/current pairs in total. Includes fit inputs and six parameters, De Soto inputs and five parameters, seven solver metrics and exact rounded table. | Each request supplies conditions directly for one module and requires positive irradiance. S5 condition selection and two-module operation need separate comparisons. Plot styling and the discarded reverse grid fall outside the returned result. |
| `legacy-faiman-v1`, `legacy-noct-v1` | Two parameter cases per model, each with five ordered synthetic points. Checks temperatures, identities and output-column meanings. | Immutable results replace legacy frame mutation. See TH-02 in [assumptions](assumptions.md) for the explicit domain. Annual series and Sandia have separate tests. |

[Replay](../backend/src/sunergy/replay.py) checks the entry point and selected
dependency versions. IV_R selection is deterministic and fails on unsupported
platforms. The original Windows/Linux differences remain visible. The thermal
reference is shared. These captures document reconstructed environments. The
original historical environment remains unknown.

### Stage comparisons

The [coverage map](legacy_backend_coverage.md#capability-to-implementation-coverage)
links the assertions for each stage, including branches with execution tests
only. The stage files use `meta.json` outside the point registry. They include
six captures and two assets.

- **S0.** The [preset test](../backend/tests/parity/test_preset_parity.py) compares
  14 fields captured from the running legacy panel. Eleven are nameplate fields.
  The remaining three are thermal controls. The 14-key [C-06 record](../backend/src/sunergy/contracts.py#L113-L128)
  combines the eleven nameplate fields with area and two physical constants. A separate asset is the
  [CEC CSV snapshot](../tests/fixtures/legacy/cec/meta.json). The separate
  [B-06 capture](../tests/fixtures/legacy/s0/insert_b06/meta.json) demonstrates
  the legacy loss of manual input and supports a test for the deliberate fix.
- **S1–S6.** [Stage tests](../backend/tests/parity/) use mapped TMY data and
  compare the annual `g_` and `PE_` columns for the Temixco case. S5 and S6
  include runs starting from the captured S4 file alongside runs from S0.
  [S6 PE](../backend/tests/parity/test_pe_curve_parity.py) compares five curves
  of 100 pairs, five maximum-power markers and a five-row, eight-column table.
  Its capture lacks numerical fit and translation intermediates. The VE files
  in the same folder await a separate comparison.

  #to-review — The [S6 PE manifest](../tests/fixtures/legacy/s6/meta.json#L115-L116)
  records the [panel argument](../legacy/GIU_Final_Presetacion.py#L677)
  of −0.34 %/°C for the power coefficient. [`Placa_Prueba`](../legacy/Input_File_DIV_Mac_Informe.py#L982-L1012)
  overrides it with −0.5 %/°C. Using the recorded argument as the effective
  value [fails the curve and table comparisons](../backend/tests/parity/test_pe_curve_parity.py#L790-L815).

- **S7.** [Bootstrap tests](../backend/tests/test_bootstrap.py) compare selected
  original functions using synthetic inputs and controlled random state. The
  measurement campaign still lacks an independent end-to-end reference.
- **S8.** [Offline tests](../frontend_dash/tests/test_s8_parity.py) compare Dash
  callback results with [seven legacy artifacts](../tests/fixtures/legacy/s8/meta.json)
  produced by executing extracted callback code. The original browser DOM was
  outside that capture. [Chromium observations](implicaciones.md#L135-L149)
  concern the new UI. The [screen criterion](tolerancias.md#L105) remains open.

[`verify_capture_artifacts`](../backend/src/sunergy/regression.py) checks hashes
of source files, inputs, outputs and named snapshots. It validates the wrapper
record without requiring today's wrapper and lockfile bytes to match. Separate
[IV_R](../backend/tests/test_legacy_capture.py#L26-L42) and
[thermal](../backend/tests/test_thermal.py#L100-L123) tests check those two
hashes for the point captures.

The TMY, annual, S5 and S6 manifests record pvlib 0.15.0. The [application](../pyproject.toml) pins
0.13.1. Check the applicable comparison and its documented limits before
attributing a numerical difference to a version change.

## Comparison policy

Compare branch/model identity, names, units, identifiers, count/order, shapes,
columns, timestamps and declared grids. Account for every record and failure
boundary. Point replay uses each manifest's quantity-specific tolerances.
Stage entries such as `csv_integrity` or `artifact_integrity` concern the files.
Use the [quantity limits and review status](tolerancias.md) with the numerical
assertions for the exact path under test. The usual condition is
`abs(actual-reference) <= atol + rtol*abs(reference)`. Near-zero floors need a
scale in the stated units.

Do not round, sort, resample, mask numbers, drop records or weaken thresholds to
obtain agreement. Original table rounding is preserved behavior, not comparator
rounding. Unexplained missing/nonfinite values fail. Diagnose source defects,
implementation drift, platform behavior and intentional versioned corrections
separately. Manufacturer tolerance and campaign percentage errors do not supply
software limits.

Reference-integrity and discrepancy-injection tests establish that the comparison
can reject changed values/units/records/branches. Equation checks and developer
precision diagnostics remain separate assessments. In particular, the selected
MPP audit target and its unmet observation are not an approved scientific
acceptance contract; IV-04 records that limitation.

## Operation and completion

The [README](../README.md#reproducción-y-diagnósticos) gives offline point replay
commands. Use the checked-in references for comparisons.
The dedicated S8 recapture test writes into a temporary directory to exercise
the capture tool and its integrity checks. It leaves the reference intact.

Full backend reproduction requires each intended capability to have a supported
input domain, provenance, independent intermediate/final references and successful
numerical/structural/failure comparisons, or an explicit reviewed scope exclusion.
No skipped comparison or unexplained discrepancy counts as complete. Follow the
[open comparisons](../KANBAN.md#próximas-comparaciones).
The [V1 roadmap](../ROADMAP.md#L317-L324) records a sequencing exception for the first
Dash slice. The [local MVP result](../KANBAN.md) leaves the wider acceptance
criteria in force. Scientific, empirical and calibration decisions remain separate.

## Two-module comparison

[Run the diagnostic](../scripts/check_two_module_pe.py) with
`uv run --locked --offline python scripts/check_two_module_pe.py`. It checks the
hashes of the original bodies, CEC catalogue and 8,760-row Faiman input.
It compares two different modules against the original S4–S6 helpers, in order,
including plate fields, hourly rows, extrema, PE conditions, curve labels,
all 1,000 I–V points, ten MPPs and both error tables. The shared runtime
permits exact comparisons. The modern technology label canonicalizes
`Mono-c-Si` to `monoSi`.

#to-review — B-02 uses the second module's own inputs for its table.
The diagnostic also makes the [original crossed call](../legacy/GIU_Final_Presetacion.py#L5535)
and verifies it can distinguish the tables. This isolates the numerical
routines. An independent, manifested GIU run including S8 is still needed.

## Measurement and screen inputs

[Check inputs](../scripts/check_parity_inputs.py) offline using the expected
SHA-256 from the independent evidence record. Keep originals and identifiers
private. A successful preflight establishes input consistency only.

- **S7.** Set `SUNERGY_MEASUREMENTS_BOOK` and
  `SUNERGY_MEASUREMENTS_PLATE_IDENTITY` for the Temixco specimen. If the file
  lacks an ID, supply the independently documented
  `SUNERGY_MEASUREMENTS_BOOK_IDENTITY`. Require 30 distinct curve IDs and
  strict R-04 identity before running the correction test. Sensor provenance,
  sampling order and comparison with the original correction remain separate.
- **S8.** Capture matching tables for the same inputs, sort, page size and
  page in the original GIU and Dash. Select the rendered `table` in browser
  developer tools and use the [export expression](../scripts/check_parity_inputs.py#L3-L8)
  for each. Save separate UTF-8 JSON files. Repeat for all pages. Exact
  comparisons include cell types, order and displayed strings. Missing pages,
  chart rendering and [screen criteria](tolerancias.md#L105) need separate review.

```sh
uv run --locked --offline python scripts/check_parity_inputs.py s7 --sha256 WORKBOOK_SHA256
uv run --locked --offline pytest backend/tests/test_correction.py::test_run_correction_on_local_measurements
uv run --locked --offline python scripts/check_parity_inputs.py s8 GIU.json Dash.json --sha256 GIU_SHA256
```

## Fresh point captures

Fresh original-source capture is a separate operation. Create the hash-locked capture
environment once (Windows commands below; on Unix use `bin/python` in place of
`Scripts/python.exe`):

```text
uv venv .local/legacy-iv-env --python 3.12
uv pip sync --python .local/legacy-iv-env/Scripts/python.exe config/legacy-capture/requirements.txt --require-hashes
.local/legacy-iv-env/Scripts/python.exe scripts/capture_legacy_iv.py --inputs tests/fixtures/legacy/iv_r/captured/inputs.json --output .local/runs/iv-r-replay
.local/legacy-iv-env/Scripts/python.exe scripts/capture_legacy_iv.py --inputs tests/fixtures/legacy/iv_r/captured_alternate/inputs.json --output .local/runs/iv-r-alternate-replay
.local/legacy-iv-env/Scripts/python.exe scripts/capture_legacy_thermal.py --inputs tests/fixtures/legacy/thermal/captured/inputs.json --output .local/runs/thermal-replay
```

Use a new output directory for each execution; runners refuse replacement. Initial
installation needs network; sync can add `--offline` after dependencies are cached.
Wrappers execute selected unchanged AST bodies in isolated subprocesses
with Python networking blocked. Timestamps and paths vary. These kernel
captures do not reconstruct the original runtime or field measurements.

## Source retirement

Keep `legacy/` sealed through V1 parity. Retirement then requires a separate
owner decision and an updated inventory of all dependent claims and consumers.
Check the [declared source](../config/sources.yaml#L22-L27), [line endings](../.gitattributes#L4-L5)
and [25-file seal](../scripts/check_repository.py#L26-L33) exercised by
[the integrity test](../backend/tests/test_integrity.py#L54-L61).
Review [chapter dependencies](legacy/README.md#8-índice-de-documentos) separately after the MVP.
Preserve the [comparison records](README.md#reproducción-y-pruebas) needed to interpret retained claims.

- Account for all eleven source-dependent manifests. The [point registry](../tests/fixtures/legacy/capture_status.json#L4-L10)
  lists four IV_R and one thermal capture. Keep their additional wrapper and lock
  checks described [above](#stage-comparisons). [Conformance](../backend/tests/test_manifest_conformance.py#L32-L52)
  also covers six stage captures (TMY, MVP, S0 INSERT, S5, S6, S8) and two
  separate assets (CEC and preset). Preserve the hashes checked by stage tests.
- Preserve the [bootstrap](../backend/tests/test_bootstrap.py#L82-L106) and
  [correction](../backend/tests/test_correction.py#L71-L101) AST comparisons,
  [MVP source discovery](../backend/tests/test_capture_isolation.py#L84-L120),
  [call graph test](../backend/tests/test_llamadas.py#L11-L40) and
  [S8 recapture](../frontend_dash/tests/test_s8_parity.py#L234-L245).
- Include the [call graph validator](../scripts/check_llamadas.py#L209-L220)
  run directly by [CI](../.github/workflows/ci.yml#L39), the
  [two-module diagnostic](../scripts/check_two_module_pe.py),
  [stage capture tools](../scripts/capture/) and the standalone
  [IV_R](../scripts/capture_legacy_iv.py#L31),
  [thermal](../scripts/capture_legacy_thermal.py#L27) and
  [S0 INSERT](../scripts/capture_legacy_s0_insert.py#L27-L28) scripts.

For each retained claim, demonstrate offline restoration from a clean checkout
with matching bytes, paths and hashes. Run repository and documentation checks,
both graph validators, all affected tests and supported replay. If a dependency
cannot be restored, retain the source unless the owner explicitly retires the
claim and its dependents. Preserve historical evidence and numerical limits.
