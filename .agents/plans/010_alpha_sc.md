# D-02 · Short-circuit temperature coefficient

## Scope and baseline

Start on 2026-12-29 in SUNERGY-main, frzs/docs-architecture-recon at 272d49d.
Preserve the pending 009 documentation, board, index, map and tooling. No branch
switch, commit, capture generation, private workbook or changes to protected guidance.
Read the project and backend guidance, `.agents/PLANS.md`, `ROADMAP.md` rules 4–7 and Part II, D-02,
C-06, IV-01–03, AN-01, IN-02, EV-01, coverage, flowcharts, the Python callers,
locked dependencies and original sources. The two read-only reviews covered
structure and the numerical evidence. The lead owns edits and verification.

## Decisions and checks

1. Keep V1 numbers and references fixed. Correct misleading provenance and the
   optional reference label. Add a Python-only CEC calculation with explicit
   units and signed STC residuals for Part II review. No new UI or API model.
2. Check cold, hot and reference behavior against the analytic current law and
   pvlib, plus original point and annual references. Keep fit disagreement visible.
3. Connect the assumptions, provenance, scientific index and unscored board items.
   Keep the 272d49d overview pinned. Verify queries, source links, scores and diff.
4. Run focused tests, static checks, repository integrity and offline replay.
   Record results and pending decisions here before handoff.

## Outcome on 2026-12-29

Implemented [IV-05](../../docs/assumptions.md#iv-05--cec-translation-and-the-alpha-audit)
with shared conversion, fitting and curve solver. A final read-only review
identified two S5 labels at the same G and Tc. The comparison takes ordered
`VECondition` objects so those names survive. No V1 calculation was switched.
IV_sim now names absolute alpha and reports both reference temperatures.
The S7 plot label shows its actual conditions, including 950 W/m² at 40 °C.
The [two-book case](../../backend/tests/test_application_pipeline.py#L1025-L1061)
exercises the existing identity guard. No workbook routing was changed.

The earlier exploratory comparison isolated the legacy functions and used
the five S5 rows. With the annual fit fixed, exchanging only the translation
alpha on the frozen Temixco POA and Faiman columns changed IL in 4,407 of
8,760 records and nNsVth in zero. This is a sensitivity check only. Four
initial guesses failed to give a preset fit with `fit_desoto`. The [independent
necessary condition](../../docs/evidence.md#d-02-fit-and-source-evidence)
explains the exact-input conflict without relying on solver convergence.
No exploratory output was promoted to a fixture or a scientific tolerance.

## Verification from the repository root

```sh
uv run --locked --offline python -m pytest -q -s backend/tests/test_cec_iv.py backend/tests/test_iv_chain.py::test_iv_sim_preserves_legacy_temp_ref_alpha_grid_and_origin frontend_dash/tests/test_adapter.py::test_parse_measurement_book_thermal_s4_s8_ve_ci_and_s7 backend/tests/test_application_pipeline.py::test_s7_slot_two_checks_request_book_even_when_ci_has_second_curve --tb=short
uv run --locked --offline python -m pytest -q backend/tests/test_cec_iv.py backend/tests/test_model.py backend/tests/test_iv.py backend/tests/test_iv_chain.py backend/tests/test_iv_executable.py backend/tests/test_electrical.py backend/tests/test_correction.py backend/tests/test_bootstrap.py backend/tests/test_application_pipeline.py backend/tests/parity frontend_dash/tests/test_adapter.py frontend_dash/tests/test_s8_parity.py -k "not exact_recapture and not capture_manifest_provenance_and_isolation and not test_run_correction_on_local_measurements" --tb=short -rs --disable-warnings
uv run --locked --offline ruff check .
uv run --locked --offline ruff format --check .
uv run --locked --offline mypy
uv run --locked --offline python scripts/replay_backend.py
uv run --locked --offline python scripts/check_repository.py
uv run --locked --offline python scripts/backend_map.py
uv run --locked --offline python scripts/backend_map.py --view alpha
git diff --check
```

- The sandbox initially denied access to the uv interpreter cache. Repeated
  the locked offline checks with cache access. Fixed one long test line.
  Ruff and format passed (93 files), mypy passed (83 files).
- Six focused tests passed, including the final nNsVth assertion. The wider
  selection passed 289 before that assertion, with 58 warnings. One S8 DOM
  check skipped for unavailable browser tooling. Three exclusions avoid the
  S8 capture CLI, exact recapture and local private measurements.
- Replay returned APTO without differences or tolerated deviations across
  two IV_R manifests (600 points) and the thermal manifest (20 points).
  Repository checks passed, including preserved hashes and import boundaries.
- The map checker resolved 16 components. The alpha query returned S0, S4,
  S6, S7, S8 and points. Inspected the diff and checked frontmatter, 320 local
  links including line spans and headings, and retention of review notes.
  The 35 task IDs, weights and marks are unchanged (I 88, E 88, P 35).
  No captures, new dependencies or generated HTML. Temporary run folders removed.

The [unscored board](../../KANBAN.md#d-02-y-revisiones-pendientes) owns the
remaining decisions. First verify the specimen and coefficient source, then
assess the +2.01% Isc residual. No empirical approval. The next V1 comparison
is two-module CEC PE against independent GIU outputs.

## Follow-up · 2026-12-29 · same branch and revision

Reuse this record for the read-only refit and the ensuing [framework audit](../../docs/agent-framework.md).
Preserve all 27 pending paths. The lead owns the report, catalogue link and
this handoff. Independent readers checked provenance, portability and retirement.
Verify the refit, audit counts, links, existing guards and exact edit scope.
Defer model, policy, status and file moves to separate decisions.

### D-02 provenance and controlled refit

#to-review — Substituting the candidate sheet changes power while the terminal Isc mismatch persists.

`git blame -w -L 989,991 HEAD -- legacy/Input_File_DIV_Mac_Informe.py` traces
the literals to `34f5aab` under `Edi_GIu/`, the sole root of 75 local commits.
Compare the [duplicate UI values](../../legacy/GIU_Final_Presetacion.py#L92-L102),
[discarded arguments](../../legacy/GIU_Final_Presetacion.py#L675-L679) and
[captured values](../../tests/fixtures/legacy/s0/s0_placa_temixco.json#L30-L41).
No earlier source was established. The hash-checked CEC extract has 20,538
rows, no matching Solartec/S60PC entry or exact preset triple, and
[two JA Solar rows](../../tests/fixtures/legacy/cec/catalog.csv#L6470-L6471)
with all five STC ratings and 60 cells. Ratings alone cannot identify a specimen.

Reproduce in the locked Python environment from the root. The [sheet and SSC
source](../../docs/evidence.md#d-02-fit-and-source-evidence) identify the two
coefficient sets and retry rule. Keep absolute alpha fixed during the Isc probe.

```python
from itertools import product
from pvlib.ivtools.sdm import fit_cec_sam
from sunergy.iv import VECondition, calculate_cec_iv_v1
from sunergy.plate import build_preset_plate

grid = [VECondition(1000, 25), VECondition(980.7964383061844, 66.56185601046238)]
plate = build_preset_plate()
for tech, a, b, g in product(("monoSi", "polySi"), (.01, .062), (-.31, -.33), (-.50, -.45)):
    values = dict(plate.model_dump(), cell_type=tech, alpha_sc_percent_per_c=a,
                  beta_voc_percent_per_c=b, gamma_pmp_percent_per_c=g)
    r = calculate_cec_iv_v1(type(plate).model_validate(values), grid)
    target = plate.i_sc_a
    for _ in range(2):
        target *= 1.01
        assert fit_cec_sam(**dict(r.fit_inputs, i_sc=target)) == tuple(r.fit_parameters.values())
    print(tech, a, b, g, r.curves[0].i_sc_a, r.fit_parameters["Adjust"], r.curves[1].p_mp_w)
```

All 16 combinations returned 8.823865 A to six decimals. Within each case
both additional inputs reproduced all six fit parameters exactly on Windows
(pvlib 0.13.1, PySAM 7.1.0, SSC 303). For polySi the preset and sheet gave
194.7244 and 198.6242 W at the hot point, both 249.996 W at STC.
Evaluating [SSC's first equation](https://github.com/NatLabRockies/ssc/blob/2025.4.16.r1.ssc.303/shared/6par_solve.h#L89-L102)
for the sheet gave +0.173957 A at 8.65 A and below 10⁻¹² A in magnitude
at 8.823865 A. This is an equation residual. Terminal current differs by
+0.173865 A. The two 1% retries explain that displacement. No internal
error code or specimen-specific sheet revision was observed.

### Review handoff

The draft and its catalogue entry are the only edits outside this record.
The baseline scan found 21 files outside the two legacy trees with 66 lines
mentioning `legacy-refactorizacion` before these edits. Count tracked and
nonignored working files including hidden paths (md, json, yaml, yml, py,
html and toml). No references were migrated. Await agy's independent verdict.

`uv run --locked --offline python` passed with `scripts/check_repository.py`,
`scripts/backend_map.py` (16 components), `scripts/check_llamadas.py`
(609 nodes, 4,069 edges, existing legacy escape warnings), `scripts/replay_backend.py`
(three manifests, zero deviations) and `-m pytest -q backend/tests/test_llamadas.py backend/tests/test_cec_iv.py`
(4/4). Checked frontmatter, 132 local links in the three files, board marks,
pending file hashes and `git diff --check`. Isolated scratch removed.
Next V1 comparison remains two-module PE.

## Phase 1 · Reconcile the AGY review · 2026-12-29

[AGY returned REVISE](../../docs/auditorias/2026-12-29-agent-framework-agy.md#L10-L16).
The earlier request for a verdict is complete. Reuse this plan on
`frzs/docs-architecture-recon` at `272d49d`. The 41 pending paths now include
the immutable review. The reviewed draft was untracked, SHA-256
`5095e872f4b560773a0efebc9cda2e99baa265fa8a0e759e5ea5109aeb17610f`.
AGY's draft line numbers refer to that version.

One writer checks the two permission reports, merge history, guidance, gates,
CI, control IDs, scientific evidence and source consumers against this tree.
Revise only the [proposal](../../docs/agent-framework.md) and this record.
Verify local destinations, spans, headings, repository integrity, backend map,
whitespace and the pre-edit file inventory. Leave all eight rulings to the owners.
No policy edits, moves, commits or pushes.

### Reconciliation and checks

The [seven disagreements](../../docs/agent-framework.md#disposition-of-the-seven-disagreements)
yield six agreements and one partial agreement. Propose visible `plans/`, a
single template for scored and unscored work, one branch writer, review threads
for routine rejections and a post-merge milestone board. Keep the skill copies
and investigation in place. Drop the standing rubric. The [eight rulings](../../docs/agent-framework.md#decision-ballot)
remain open. Future Steps 0–4 require explicit authorization. No change to
the original verdict, protected files, approval history, gates or tolerances.

- `git worktree list`, `git rev-parse HEAD`, `git status --short --branch --untracked-files=all`
  and `git show --no-patch 4af4385` confirmed the linked checkout and the
  squash-related conflict. A local claim cannot coordinate two branches.
  Both denied-write accounts also prohibited Git. This was an inspection,
  without a new permission trial, concurrent writers or publication.
- Recounted from `git ls-files -co --exclude-standard` and parsed local owners.
  Seven readings total 13,942 words. Both task lists agree on 35 IDs and
  100 points. I/E/P totals are 88/88/35, with 28 checked rows worth 77.
  Printed B7/B8 groups sum to 14/7. Verified 25 regular mirror files by hash,
  11 capture source lists against local bytes and two separate asset records.
  The earlier reference scan gave 22 files and 67 lines when also excluding
  the new audit. That count includes history.
- At this cut `docs/` has 30 Markdown files. Of these, 25 have exactly the
  six English keys and one has those keys plus historical metadata. The
  catalogue has Spanish keys and three preserved records lack frontmatter.
  The catalogue names the parent `.agents/` at line 82. Its task-plan link
  at line 71 points to the visible index. The exact active hidden path
  occurs in root line 42 and the template at line 13.
- Corrected the review's locators against the live tree. Root lines 90 and
  135 cover Next.js and the repeated gate. The review clause at 24–26
  addresses Git authority. The mypy targets are at line 69, B-09 is at
  `implicaciones.md` lines 79–85, the board's S8 row is line 25 and D-11
  is at control-map line 131. EX-01 has a dated target. The roadmap requests
  an independent screen reference without naming DOM. The browser test only
  probes imports. A passing test cannot resolve a policy dispute.
- Repeated the blame command and controlled refit above using the existing
  Windows x64 Python 3.12.16 environment. All 16 cases and 32 parameter
  comparisons reproduced the reported results. The hash-checked CSV had
  20,538 rows, no whole-word Solartec or S60PC match, two rating matches
  and no exact preset triple among 20,518 finite numeric triples.
  No solver trace, specimen identity or independent validation was obtained.
  Promotion to `docs/evidence.md` remains proposed.

From the worktree root, the two focused tests passed (2 run, 0 skipped).
The additional Dash typing diagnostic failed with 26 errors across 7 of
10 files, outside the configured mypy targets. Stage enforcement separately.

```powershell
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider backend/tests/test_summary.py::test_mvp_fixture_summary_smoke_and_legacy_b04_b05 backend/tests/test_iv_executable.py::test_ci2_reproduces_b09_pandas_dtype_sensitivity_across_float64_and_object_frames
.\.venv\Scripts\python.exe -B -m mypy frontend_dash
uv run --locked --offline python scripts/check_repository.py
uv run --locked --offline python scripts/backend_map.py
git diff --check
```

The last three checks passed (16 map components). The original 58 links and
all 160 revised links resolved, including 133 line spans and eight heading
anchors. Checked YAML, case-sensitive paths and whitespace directly because
both edited files are untracked. Compared status, index and 327 tracked or
nonignored paths including the prior deletion. Only the proposal and this
handoff changed. AGY's report retained SHA-256
`4ee9fc4bbf52c475bb702db24be3e0db76bfd96e38c586775e975e1b8e3f982b`.
Removed isolated scratch. No full suite or recapture in Phase 1.
Next V1 comparison remains [two-module CEC PE](../../docs/legacy_backend_coverage.md#L93-L101).
