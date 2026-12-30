---
title: Backend architecture and ownership
role: Current layer, interface, configuration and artifact ownership
retrieve_when: Changing an owner, application use case, integration seam or storage boundary
read_scope: Relevant boundary and its direct producers and consumers
authority: Maintained design; code and tests establish implemented behavior
verify: Check named modules and contracts; use the coverage map for reproduction status
---

# Backend architecture and ownership

Start with the [interactive Archify map](mapas/backend.html) for the main paths,
the [scientific index](mapas/ontologia.json) for a stage or quantity ([query guide](mapas/README.md)), or the
[coverage map](legacy_backend_coverage.md) for evidence by branch.

## Entry points

**Annual module workflow.** [Dash](../frontend_dash/app.py) presents the active
interface. Its [callbacks](../frontend_dash/callbacks.py) collect inputs and call
[`adapter.run_end_to_end_pipeline`](../frontend_dash/adapter.py). The adapter
resolves `run_pipeline` with `getattr`, builds a `PipelineRequest` and calls
[Python directly](../backend/src/sunergy/application.py). The same use case
works without Dash, HTTP, disk access or a network connection. It processes
S0–S6 in memory and runs S7 when enabled. `PipelineResult` carries completed
stages and intermediate results. Handled failures identify the stage and
distinguish invalid inputs or calculation errors from unavailable functionality.
S8 projects the results into Dash stores, tables and figures. See the
[control map](mapas/f3-002-controles-legacy.md).

**Point workflows.** [FastAPI](../backend/src/sunergy/api.py) serves `GET /health`,
`GET /api/v1/capabilities` and `POST /api/v1/compatibility/iv-r`. The last
route calls `reproduce_legacy_iv` with conditions supplied by the caller.
A valid `POST /api/v1/module-iv` still returns 501. The [capabilities response](../backend/src/sunergy/contracts.py#L95-L103)
lists the IV_R, Faiman and NOCT point profiles. It omits the annual workflow
and Sandia support. The Python thermal point use case `request_thermal` and
the annual pipeline both run without an HTTP route in this API.

The [V1 roadmap](../ROADMAP.md#L20-L22) and running application use Dash and keep
Next.js frozen. The Next.js ownership statement in [root guidance](../AGENTS.md)
still differs from the implementation. The plan's sequencing exception covers
the first Dash slice and leaves its acceptance criteria in place.

## Current owners

The following modules live in [`backend/src/sunergy/`](../backend/src/sunergy/).

| Owner | Responsibility and boundary |
|---|---|
| `application.py`, `contracts.py` | Application requests, orchestration, stage outcomes and shared typed records. The [integration tests](../backend/tests/test_application_pipeline.py) demonstrate both successful and failed calls. |
| `fetcher.py`, `catalog.py`, `plate.py` | S0. Verify snapshot bytes, normalize the legacy point input, and build typed module records from the preset, manual entries or selected CEC CSV rows. The separate workbook resolver remains unavailable. |
| `nsrdb.py`, `weather.py` | S1. The optional NSRDB client acquires climate data outside the pipeline. Both downloaded and uploaded records pass through weather validation, including timestamp and cadence checks. |
| `poa.py`, `thermal.py`, `thermal_contracts.py` | S2–S3. Resolve orientation, transpose irradiance and compute selected Faiman, Sandia or NOCT series without mutating caller frames. Thermal point calculations return ordered immutable values. |
| `electrical.py`, `summary.py` | S4–S5. Calculate a time series per module and thermal selection. Build extrema and curve conditions from a filtered view, retaining the original series for S8. |
| `model.py`, `compatibility.py` | Point IV_R. Validate requests and results, fit module parameters, translate with De Soto and evaluate the Lambert W grid, solver metrics and error table. |
| `iv.py` | S6. PE uses S5 conditions. VE uses a supplied grid or an explicitly requested default. Uncorrected CI takes irradiance, temperature and a measurement book. A second CI module also needs its own curve, selection and electrical series. |
| `iv.py` · [IV-05](assumptions.md#iv-05--cec-translation-and-the-alpha-audit) | Part II comparison only. `calculate_cec_iv_v1(placa, grid)` returns the fit, signed STC residuals and curves. Python callers invoke it directly. V1, Dash and HTTP retain their calculation paths. |
| `measurements.py`, `iv.py`, `correction.py` | S6–S7. Read workbook records, check identity by default, derive temperature and prepare measured and simulated curves. After S6 succeeds, S7 starts from the selected plate and workbook. It applies M2 or M2N and optionally computes a representative curve and statistics. |
| `api.py`, `physics.py` | Thin HTTP transport and the separate, unavailable general simulator. The Python `module_iv` branch also reports unavailable. |
| `configuration.py` | Explicit loading of typed repository path/source declarations and isolated run-directory allocation. No import-time configuration or network acquisition. |
| `regression.py`, `replay.py` | Capture integrity and per-quantity comparisons, with platform selection for IV_R point replay. The [reproduction contract](reproduction.md) distinguishes point replay from stage tests. |

## Acquisition versus modeling

Keep original records, normalized inputs, fitted parameters and comparison
targets distinct. Normalization preserves values, units, order and identity.
Model owners choose conversions, defaults, fits and grids. For example,
`plate.load_cec_catalog_csv` reads the catalogue and reports rejected rows.
`build_cec_plate` then assigns Average NOCT to the
electrical fit reference temperature. The thermal NOCT parameter has a separate
source. [IN-02 and IV-01](assumptions.md) explain this interpretation and the
different uses of temperature coefficients in fitting and translation. The
point IV_R request retains the original percentage coefficients so those
choices remain visible.

The in-memory boundary matters when tracing dependencies. The Dash adapter
reads uploads and can invoke `download_nsrdb_weather`. The pipeline accepts
weather frames, `WeatherSeries` or records and, where needed, workbook bytes
or a `LoadedMeasurementBook`. It rejects file paths. Only an all-preset request
can omit the thermal profiles and inherit Faiman parameters from the preset.

For CI and S7 the [identity check](../backend/src/sunergy/measurements.py#L783-L925)
compares workbook and module information. A caller can request strict identity,
or explicitly confirm a match when identifiers are missing and the other
checks pass. That confirmation leaves the identity unverified. Python callers
can also disable the check.

#to-review — The second CI curve and the S7 workbook have separate identities. A slot selection alone cannot establish the measurement source.

[CI2](../backend/src/sunergy/iv.py#L1528-L1562) takes a second measured curve
and shares the first measurement's irradiance and temperature. The workbook
check here covers the primary module. [S7](../backend/src/sunergy/application.py#L602-L616)
selects a plate by slot, reads `request.measurement_book` for either slot
and applies its own identity options. The [adapter](../frontend_dash/adapter.py#L1057-L1059)
passes the second CI curve separately. The [two-book test](../backend/tests/test_application_pipeline.py#L1025-L1061)
holds ratings equal and varies specimen IDs. S6 succeeds, then strict S7
rejects the mismatched workbook with `PlateIdentityError`.

## Configuration and contract authority

| Concern | Authoritative home | Consumer / limit |
|---|---|---|
| Artifact paths | `config/paths.yaml`, validated by `configuration.py` | Repository integrity and isolated run allocation. It does not select equations or user inputs. |
| Source identity, availability and refresh | `config/sources.yaml`, validated by `configuration.py` | Declares evidence availability. Check the consuming code for live acquisition and the manifests for snapshot identity. |
| Runtime settings | Server environment where consumed | `nsrdb.py` reads `NREL_API_KEY` and `NREL_API_EMAIL` for live acquisition. The frozen Next.js health proxy uses `SUNERGY_API_URL`. |
| Requests and results | Pydantic input contracts and typed Python results | FastAPI OpenAPI governs the HTTP subset. Dash calls the Python use cases directly. |
| Modeling behavior | Python implementation for each branch | Assumptions record meaning and evidence. Compatibility alone does not establish an accepted scientific default. |

FastAPI and Pydantic own [OpenAPI](../contracts/openapi.json). The frozen
Next.js client uses generated TypeScript types. See [README](../README.md)
for launch and synchronization commands.

## Storage and provenance

| Artifact class | Location and ownership |
|---|---|
| Original source evidence | `legacy/` remains byte-preserved and read-only. Curated investigation and supplied evidence have distinct authority described in [evidence](evidence.md). |
| Software references | [Selected fixtures](../tests/fixtures/README.md) include point outputs, Temixco captures and a CEC catalogue extract. [Evidence](evidence.md) records provenance and limitations. |
| Runtime CEC dependency | The default [Dash layout](../frontend_dash/layout.py) loads the [catalogue asset](../tests/fixtures/legacy/cec/meta.json) through the adapter, which checks its CSV hash and caches by repository root. The weather and measurement stores start empty. |
| Private uploads and caches | Ignored `.local/private/` and `.local/cache/` reserve paths. The in-memory pipeline does not archive uploads or live weather responses there. |
| Generated runs | Ignored `.local/runs/run-*`; `create_run_directory` allocates separate destinations. Reference snapshots must not be replaced by refresh or cache reuse. |

The application uses `uv.lock`. The [separate capture lock](../config/legacy-capture/requirements.txt)
supports the point-capture recipes. Check each manifest for the environment
that produced its outputs. A reconstructed environment does not establish the
unknown historical runtime.

## Extension boundaries

S4 produces module power by timestamp. The current MVP does not integrate
annual energy or model complete PV systems, finance or layout. Those features
require their own contracts after the prerequisite gates.
