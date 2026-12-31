# Backend documentation and architecture reconciliation

## Scope and baseline

At 272d49d7918968808267ae7b5df499a7a37425a4 the clean SUNERGY-main worktree matched remote main. Created the requested frzs/docs-architecture-recon branch there. The other checkout on docs/legacy-refactorizacion has 25 pending deletions and stays untouched. The pre-edit comparison and ontology proposal were presented to the user before switching. The deliverables are reconciled documentation and board, a small searchable scientific map of S0–S8, and an Archify overview that distinguishes branches, evidence and unresolved meaning. No runtime, captures, historical investigations, protected guidance, dependencies, new approvals, commits or remote changes.

## Evidence and decisions

Read root and scoped guidance, execution plan policy, README, the V1 roadmap, KANBAN, docs catalogue, architecture, coverage, flowcharts, assumptions, reproduction, implications and control map. Traced the Dash adapter, Python entrypoints, API, calculation code, capture metadata and comparisons. The annual Dash path and point API coexist. The board mixes historical results with tasks. Preserve phase criteria, owner decisions and the narrow scope of the local MVP pass. Keep the authored scientific relationships independent of diagram layout, and use the renderer outside the checkout. Record any proposed guidance updates in this handoff only.

## Steps and ownership

1. Lead verifies baseline, issues and branch. Board reviewer owns KANBAN and current-status annotations in the V1 roadmap. Coverage reviewer owns architecture, capability coverage and reproduction documentation. Science reviewer owns assumptions, flowcharts and the F3-002 control map. Lead owns integration, all other edits, ontology, renderer source, validation and handoff.
2. Link stages to quantities, branches, assumptions, evidence and Python owners. Separate execution order, consumption and comparison. Keep supplied evidence and versioned captures intact.
3. Generate and visually inspect the offline Archify diagram. Check branch and evidence links, compare the graph to its source, reject broken references, check repository integrity and run relevant offline tests without regenerating captures.
4. Inspect all diffs and new files, including review markers, then record checks, deviations and outstanding issues.

## Progress

- Completed the audit and branch creation. Reconciled the board with the accepted Temixco scope, the plan, owner docs, source declarations and tests. Kept all 35 original task IDs, weights, checkboxes and I/E/P marks. Separate point totals are 88, 88 and 35. The 28 checked rows total 77. No gates were promoted.
- The main distinctions are S0 panel fields versus C-06 constants, S4 power versus S6 curve maximum, raw versus absolute alpha, gamma in the S6 GUI argument versus the preset, and S7 reported versus derived temperature. The CI guard, B-10, S7 order and S8 callback boundary are separate. The F0 tolerance matrix is historical. No tolerance, comparison, supplied document, original source or captured byte changed.
- Added the curated index and query/validation script, a short reading guide, and an offline Archify artifact. All 22 Python modules with implementation or contracts are represented. The HTML shows 16 components and 20 primary connections. The index retains 30 relationships in all, 37 transformations, 30 evidence entries and four reading paths. Archify 3.3.5 accepts but ignores the retired `meta.views` setting. The script exposes those paths via `--view`. The HTML uses native node search, Route, source links and Explain.
- The frozen thermal fixture README describes its original scope and remains unchanged. Its Sandia availability note predates the modern profile. The parent fixture README and docs catalogue explain this boundary. Source registry edits describe existing consumers and distinguish the planned raw weather archive from the mapped TMY. Source IDs, availability states, actual paths and refresh rules are unchanged.

## Checks and results

Commands ran from SUNERGY-main unless specified. The environment used the existing locked dependencies with permission to read the uv cache.

```text
git worktree list
git status --short --branch
git switch -c frzs/docs-architecture-recon main
uv run --locked --offline python scripts/backend_map.py
uv run --locked --offline python scripts/check_repository.py
uv run --locked --offline python scripts/check_llamadas.py
uv run --locked --offline python scripts/replay_backend.py
uv run --locked --offline ruff check .
uv run --locked --offline ruff format --check .
uv run --locked --offline mypy
uv run --locked --offline python -m pytest -q backend/tests/test_application_pipeline.py backend/tests/parity frontend_dash/tests/test_s8_parity.py backend/tests/test_api.py backend/tests/test_manifest_conformance.py backend/tests/test_integrity.py backend/tests/test_cec_catalog_fixture.py backend/tests/test_iv_executable.py frontend_dash/tests/test_adapter.py backend/tests/test_nsrdb.py backend/tests/test_correction.py backend/tests/test_bootstrap.py -k "not exact_recapture and not capture_manifest_provenance_and_isolation and not test_run_correction_on_local_measurements" --tb=short -rs
git diff --check
```

- Repository integrity, Ruff, format (92 files), mypy (82 files), index and whitespace checks passed. The legacy AST check confirmed 609 nodes, 4,069 edges and 9 MVP roots with existing invalid-escape warnings. Three point manifests replayed with zero differences and zero tolerated deviations, covering 600 I–V pairs and 20 thermal points.
- Focused pytest passed 180 with one skip and three deselections. The S8 browser availability check skipped because the project Python environment lacks its optional browser stack. Excluded two S8 capture-runner tests and the local private-book opt-in. Observed Dash DataTable deprecation warnings and legacy pandas slice warnings. This was a focused run without live downloads or capture generation.
- Local Python checks compared all task IDs and marks to HEAD, resolved Markdown links and line ranges, parsed metadata, checked table widths and preserved review notes. Exercised every node, all four views and the S7 dependency distinction. Rejected 15 invalid graph mutations and three invalid CLI combinations. Re-emitted JSON matched the candidate after JSON serialization of coordinate tuples. A first comparison of tuples to parsed JSON lists was a test harness error.
- Archify was used at d72ce31100bec34a8531c5f9b4c194054b8bf5ee, outside the project. The exact generation procedure is in docs/mapas/README.md. For the final run, with the renderer at `$env:ARCHIFY_CLI` and the project root in `$root`, the commands were equivalent to the following.

```powershell
$build = ".local/.archify/architecture-backend-20261218-133757"
.\.venv\Scripts\python.exe -B scripts/backend_map.py --emit "$build/candidate4.json"
Copy-Item -LiteralPath "$build/candidate4.json" -Destination "$build/candidate.json"
Push-Location $build
node $env:ARCHIFY_CLI finalize architecture candidate.json backend.html --repo-root $root --quality showcase --json --out-dir review-4
node $env:ARCHIFY_CLI visual-check backend.html --out-dir review-4 --summary --require-provenance
Pop-Location
Copy-Item -LiteralPath "$build/backend.html" -Destination docs/mapas/backend.html
```

- Fixed the initial dependency source locator. The sandbox blocked a receipt hard link, so the renderer ran with scoped approval. The first auto-layout had two crossings and pushed key stages below the fold. Reflowed the branches and inspected light and dark desktop renders. The final layout has zero crossings. Kept the three-bend S4 → S8 path around S5 because it makes the unfiltered bypass visible.
- Finalize and automated visual checks passed, including 48 repository source links pinned to 272d49d. Local Playwright opened all 16 explanations offline, checked the source anchors, search and route controls and sampled a 400 px layout. Desktop is preferable for the full diagram and source panel. This browser check covered the diagram only. SHA-256 of the delivered file matches the receipt, `044fa47144a91dec9c48f3dc60a5bae390243ba27414db8d865037ea25745ee4`. Reviewed the generated HTML for local paths and inspected the final changes and worktree status.

## Handoff

Proposed guidance correction for separate authorization: align root AGENTS.md with ROADMAP.md and the scoped frontend guidance on active Dash, frozen Next.js and the narrow exception to start the Dash slice before complete acceptance. Keep general gates intact. Protected guidance was not changed. No approval of new scientific claims follows from these edits.

The next independent comparison should hold Temixco weather and Faiman fixed and use two distinct CEC modules through S4–S6 and S8 callbacks, including the slot pairing risk B-02. VE numerical parity, real-book R-04 identity and CI/S7 comparison, browser DOM evidence for the original GIU, the general simulator and wider scientific and empirical review remain open. Changes are local and uncommitted on the requested branch.

## Follow-up · Archify Architecture Diagnosis · 2026-12-23

The user requested the radial graph, rotatable model and a comparison to the existing map. Rechecked worktrees, branch, status and hashes. The 272d49d production sources and reviewed map candidate were unchanged. Lead ran Archify 3.3.5 locally, checked the results against source and tested one shared solver dependency. No changes to application code, models, acceptance decisions, distributed diagrams or captured files.

Results and screenshots are local in `.local/.archify/diagnosis-272d49d-20261223/` (see its README.md). A repository-root trial classified 62 local imports as external. The backend scan instead used the project's actual Python source root. The supplemental Dash scan used a byte-verified projection of 28 Python files at their import paths in the ignored output directory. The scopes use explicit file groups, main component owners and presentation boundary checks. The original authored source links still refer to the pinned repository revision. Rebuild the projection before comparing a later checkout.

Representative commands from the project root, with the same external Archify CLI as above and the saved configuration files in the ignored directory:

```powershell
$dir = ".local/.archify/diagnosis-272d49d-20261223"
$ir = ".local/.archify/architecture-backend-20261218-133757/candidate.json"
$engine = @("backend/src", "--language", "py", "--config", "$dir/backend.json", "--ir", $ir, "--map", "$dir/backend-map.json")
node $env:ARCHIFY_CLI code-analysis prepare @engine --out "$dir/engine" --locale en --quality showcase
node $env:ARCHIFY_CLI code-analysis prepare "$dir/import-root" --language py --config "$dir/runtime.json" --ir $ir --map "$dir/runtime-map.json" --out "$dir/app" --locale en --quality showcase
node $env:ARCHIFY_CLI code-analysis check @engine --out "$dir/verify" --json
node $env:ARCHIFY_CLI start @engine --out "$dir/live" --locale en --quality showcase
uv run --locked --offline python -m pytest -q backend/tests/test_weather.py backend/tests/test_summary.py backend/tests/test_iv_chain.py backend/tests/parity/test_pe_curve_parity.py backend/tests/test_correction.py::test_correction_module_architectural_isolation backend/tests/test_correction.py::test_m2n_measured_and_simulated_preserve_legacy_grid_and_k_distinction --tb=short -rs
.\.venv\Scripts\python.exe -B "$dir/compare_shared_solver.py"
```

- The sandbox blocked the first receipt journal and loopback check. Both succeeded after scoped approval. Preparation took 2.09 s for the backend and 2.19 s with Dash. The live server binds to loopback. Browser checks opened both offline reports and live analysis, inspected Atlas, selected modules and rotated the 3D view.
- Python AST and file hashes confirmed the official results. The 23 backend files (including the initializer) contain 353 functions and 56 distinct import pairs across seven dependency layers. No cycles were detected. The default warning gate exited 1 with zero errors, four warnings (weather and summary complexity, correction and IV file lengths) and 21 informational findings. No warnings were waived. The 25 additional mapped component import pairs measure a different relationship from the scientific data flow. The 28-file view shows 449 functions and 72 file relationships.
- All 43 focused tests passed. The local diagnostic compared S6 PE and S7 IV_sim on five S5 rows and one synthetic control. After confirming exact fit equality and a single difference in De Soto inputs (alpha), the 25 °C control matched exactly. At the hottest captured condition the two maximum powers differed by 7.92 W. This isolates a caller convention and does not run measured correction or establish scientific accuracy. Keep both callers in scope when reviewing the shared helpers. The next independent reproduction milestone above is unchanged.

## V1 roadmap rename and review handoff · 2026-12-29

Same branch and base. Inspected the pending files, scoped guidance, planning
rules and consumers. Preserved the four pending roadmap edits and all criteria.
Renamed the release document to `ROADMAP.md`, clarified its scope and updated
live references, including stale S0/S5 and comparison links. Kept dated audits
as written. For separate authorization, update the former filename in
`frontend/AGENTS.md` line 2. The catalogue maps the historical name.
The independent audit prompt was supplied in chat. No revamp or acceptance change.

`git diff --check` passed. Verified 532 local links, including 40 to the roadmap,
35 matching IDs and unchanged executable ASTs in seven tests. With
`uv run --locked --offline`, `python scripts/check_repository.py`,
`python scripts/backend_map.py`, `ruff check .`, `ruff format --check .` and
`mypy` passed. The following selection passed 40 tests with 54 warnings.
One DOM test skipped without browser tooling. Two capture checks were excluded.

```sh
uv run --locked --offline python -m pytest -q backend/tests/parity/test_faiman_g_parity.py backend/tests/parity/test_pe_curve_parity.py backend/tests/parity/test_pe_parity.py backend/tests/parity/test_poa_parity.py backend/tests/parity/test_weather_columns_parity.py backend/tests/test_iv_executable.py frontend_dash/tests/test_s8_parity.py -k "not exact_recapture and not capture_manifest_provenance_and_isolation" --tb=short -rs --disable-warnings
```
