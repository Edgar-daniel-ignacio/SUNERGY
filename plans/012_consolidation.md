# 012 · Consolidate project guidance and historical references

Unscored maintenance, 2026-12-30. Clean start at `ca50ad9` on
`frzs/docs-architecture-recon` in SUNERGY-main. The owner superseded
the location freeze in [decision 2](../docs/agent-framework.md#decision-ballot)
and authorized [root guidance](../AGENTS.md) and the [template](PLANS.md).
The lead owned the consolidation. The two earlier commits remain intact.
The owner later authorized local commits only. No publication, scientific
change, acceptance award or source retirement.

## Unfinished business resolution

- **One plan location.** Moved 001–011 and both earlier records to
  [the archive](archive/), retired the index and rebased links.
  The [historical proposal](../docs/agent-framework.md) maps citations
  in the unchanged AGY audit to the current paths and original revisions.
- **Current and original documentation.** Moved all 22 investigation files
  to [docs/legacy](../docs/legacy/README.md#8-índice-de-documentos).
  Chapters 09 and 11 now distinguish the proposal from the current UI.
  The chapter index identifies candidates for archival after the MVP and
  dependencies that continue into Part II. Original sources stay sealed.
- **One route per question.** The [catalogue](../docs/README.md) serves both
  collaborators and optional tools. Root guidance, template and catalogue
  went from 3,198 to 1,973 words by whitespace count. The
  [board](../KANBAN.md#próximas-comparaciones) owns comparison order.
  Coverage keeps evidence by stage. Private workflows remain optional.
- **Checks.** Updated source and map references. Extended the documentation
  checker to the chapter index and its linked chapters. Added three negative
  tests. No change to formulas, captures, tolerances or runtime behavior.

## Local verification

Windows x64, Python 3.12.16, `uv run --locked --offline` with the commands below.

- `pytest backend/tests/test_check_docs.py -q --disable-warnings --tb=short`
  passed 25/25. `python scripts/check_docs.py` initially exposed four old links
  in coverage. After fixing those and finishing the catalogue, 836 links
  and 27 frontmatter blocks passed. Separately checked the proposal, plans
  and optional project adapter, including line spans and heading targets.
- `python scripts/check_repository.py`, `python scripts/backend_map.py`
  (16 components), `python scripts/check_llamadas.py` (609 nodes, 4,069 edges,
  nine roots, existing escape warnings), `python scripts/export_openapi.py --check`
  and `python scripts/smoke_dash.py` passed. `python scripts/replay_backend.py`
  matched 600 IV and 20 thermal points across three manifests without deviations.
- `ruff check .`, `ruff format --check .` and required `mypy` passed.
  `pytest -q --disable-warnings --tb=short` collected 782, ran and passed 779,
  failed 0 and skipped 3 with 175 warnings. Two need a private measurement
  workbook and one probes browser drivers. The same results held in a
  disposable 332-file copy without ignored content using the locked interpreter.
- Rechecked `git blame -w -L 989,991 HEAD -- legacy/Input_File_DIV_Mac_Informe.py`
  and the [catalogue search and refit](archive/010_alpha_sc.md#L89-L134)
  with pvlib 0.13.1 and PySAM 7.1.0. All 16 fits and 32 probes reproduced the
  [D-02 evidence](../docs/evidence.md#d-02-fit-and-source-evidence).
  The specimen and internal retry count remain unverified.
- `git diff --check`, `git diff --cached --check` and a separate diff including
  untracked files confirmed 35 moves, 21 other edits, this plan and the retired
  index. Of the moves, 28 match byte for byte. Preserved 35 task IDs, 100
  points, all boxes and I/E/P marks, the audits, original sources and fixtures.

Independent read-only review of the local revision over `ca50ad9` passed,
including model D-02, F2-016 and F3-002. Clarified the secondary source and
preserved RNG draw order in the board. Follow-up review passed. Hosted CI
and browser rendering were outside this run. The next V1 comparison remains
the two-module CEC PE case. Integration and publication remain with the owner.

## Template move after the third commit

The owner authorized the local commit `c8e8197` and then a separate local
commit to keep the subsequent move of the protected template to [PLANS.md](PLANS.md).
The first 35 moves were verified against the committed tree. The new template
path retains the same Git blob and edit protection. Updated the live routes,
the historical proposal links and the offline checker. The 14 citations to
seven prior paths in the immutable review resolve against `ca50ad9`.

Re-ran the offline checks above for the affected boundary. The documentation
suite passed 26/26 with no skips, including a broken link in the protected
template. The 836 links, 27 headers, both maps, repository, OpenAPI, replay,
Dash startup, Ruff and required mypy passed. Separately verified all 163
proposal links and the plan links, including line spans and headings.
