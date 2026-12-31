# 011 · Collaboration and acceptance criteria

## Scope and decisions

Unscored maintenance, 2026-12-29. On `frzs/docs-architecture-recon` in
`SUNERGY-main` at `272d49d`, the user approved [decisions 1–8](../../docs/agent-framework.md#decision-ballot)
after [AGY's review](../../docs/auditorias/2026-12-29-agent-framework-agy.md#L287-L296).
The local instruction explicitly authorizes root and frozen-client guidance,
the plan template and a new Dash guide. No commit, push, publication or change
to backend guidance, models, legacy, captures, tolerances or earned marks.
This records the local instruction. No Git approval permalink exists yet.

Lead owns guidance, this record, roadmap, board, reference updates, README,
workflow and integration. Separate contributors own the documentation
checker and its tests, the offline Dash launcher check, and a disposable
restricted-client trial. No application or skill edits.

## Execution and verification

0. Inspected the linked tree, scoped guidance, template, proposal, review,
   plan 010, manifests, workflow, existing checks, Dash factory, owners and
   inbound references. Preserved 41 pending paths, including the prior
   deletion of `PLAN.md`. Verified pre-edit bytes and absent paths under
   `.local/framework-011-1798580163528/` (ignored, local rollback only).
   Baseline `uv run --locked --offline` with `python scripts/check_repository.py`,
   `python scripts/backend_map.py` (16 components) and
   `pytest -q --disable-warnings --tb=short` passed on Windows x64, Python
   3.12.16. Of 748 collected, 745 passed and three skipped (two private
   workbook cases, one browser-driver check). 175 warnings.
1. Reconcile ownership, permissions, review, plan routing and scope discovery.
2. Apply release rulings, preserve all task IDs, weights, marks, history
   and signed limits. Check the existing line references from frozen evidence.
3. Verify portable plans, model and AST IDs, and D-02 evidence routes. Keep
   immutable records and source bytes in place.
4. Add CI and portable commands. Validate links and rejection cases, maps,
   integrity, pytest, Ruff, mypy, API drift, smoke checks, replay and final
   diff. Compare pending files against the checkpoint. Record unsupported
   checks without treating them as passes.

## Initial implementation and handoff

1. Updated the four authorized guides. Root guidance separates review from
   permission and routes work by client. A shared thread coordinates claims
   and rejections. The board records milestones after integration. The plan
   template covers scored and unscored work.
2. Applied the two Rule 7 exceptions, separate S7 criteria, independent GIU
   screen requirement and four formal gates. The roadmap separates Edgar's
   earlier layout decision from the new DOM requirement. Recomputed all
   eight module totals (B7 = 14, B8 = 7). Compared with the checkpoint,
   all 35 tasks retain their order, weights (100 total), checkboxes and
   I/E/P marks (88/88/35 points). No gate or parity award changed.
3. Retired the proposal from navigation and the plan redirect from active
   use. Kept the historical `plans/INDEX.md` to preserve pending work and
   the audit link. Left 001–010 in place. Updated the catalogue, control
   map and evidence, including the limits of the refit and module identity.
   A non-author review traced model D-02, F2-016 and F3-002 to their public
   owners and checks. It prompted the attribution and verification clarifications.
   The review covered this change only.
4. Added documentation and Dash checks to CI alongside both graph checks.
   The frozen Next.js job matches the checkpoint. Only Dash typing is
   nonblocking. Documented portable commands and retained existing gates.

The lead created and updated this plan. A second local Python process with
a process-only audit hook denied writes to hidden plans, then created,
updated, read back and removed a separate trial in `plans/`. In a simulated
overlap the second writer deferred the shared path and worked only on
the independent one. The first writer revised the rejected version and
requested review again. The rejection stayed in the thread, with no board
or reviewer edits. No OS policy changed and no remote review was opened.

### Local checks

First Windows run after implementation in the baseline environment. Used
`uv run --locked --offline` before each command below and isolated temporary
files and caches per run.

- `pytest -q --disable-warnings --tb=short` collected 759, ran and passed
  756, failed 0 and skipped the same 3 cases as baseline. The 11 added
  documentation tests include negative examples. 175 warnings remain.
  Two cases require `SUNERGY_MEASUREMENTS_BOOK`. The skipped browser check
  probes driver availability only.
- `python scripts/check_docs.py` passed 721 local links and 14 frontmatter
  blocks. Separately checked paths, line bounds and anchors in the retired
  proposal and visible plans. `python scripts/check_repository.py` and
  `python scripts/backend_map.py` passed (16 components).
  `python scripts/check_llamadas.py` reported 609 nodes, 4,069 edges and
  nine MVP roots with existing legacy escape warnings.
- `python scripts/export_openapi.py --check` matched the API.
  `python scripts/smoke_dash.py` returned HTTP 200 for the index, layout
  and dependencies and verified the pipeline callback. An early subprocess
  trial timed out during Windows cleanup. The final loopback server shuts
  down in process, including when a missing callback fails the check.
  This establishes startup and registration only.
- `python scripts/replay_backend.py` compared three supported manifests,
  600 IV points and 20 thermal points with no differences or tolerated
  deviations. This leaves general parity and scientific validation open.
- `ruff check .`, `ruff format --check .` (96 files) and required `mypy`
  (86 files) passed. Separate `mypy frontend_dash` reported 26 errors
  in seven of ten files. Resolve those before making that job required.
- Inspected the local diff, including untracked files, and checked
  `git diff --check` and `git diff --cached --check`. Compared bytes and
  status against Step 0. The 21 intended paths include five additions.
  All original pending entries remain. The index, HEAD, AGY audit,
  backend guidance, existing tests, legacy, fixtures and tolerances are
  unchanged. Retain the ignored rollback copy until integration.

No hosted CI, macOS or Linux run, frozen Next.js build or browser rendering
was performed here. The next comparison is the two-module CEC `PE` case
against independent S4–S6 and S8 callback references, checking B-02.
Screen acceptance still requires the legacy DOM. Source retirement remains
a separate decision after V1 parity.

## Independent pre-commit review · 2026-12-30

AGY reviewed the local implementation on `272d49d` plus 50 pending paths.
The reviewer compared the live files with all 67 saved files and seven
recorded absences. The author verified that the index, HEAD and working
bytes were unchanged by the review before making corrections.

**Attempt 1 · REVISE.** AGY passed decisions 1, 3–6 and 8, qualified the
trial for decision 2 and requested changes to the checks for decision 7.
The review was read-only. The author ran the suite and launch checks.

- **CB-1 · Commit scope.** The framework depends on the earlier work.
  Reconstructed on HEAD alone, even the revised 23 paths give 27
  documentation errors and lack `scripts/backend_map.py`. The framework
  already includes `ROADMAP.md` and `docs/mapas/README.md`. Additional
  dependencies include plan 010, its CEC implementation and tests, the
  architecture maps, the original audit and documentation changes.
- **CB-2 · Documentation.** Added rejection cases for literal and encoded
  backslashes, empty fragments, local-only destinations, broken titled
  links and ambiguous frontmatter. Verified code spans, opening and
  closing fences, repeated headings and frontmatter at end of file.
  Three backticks inside a four-backtick fence already worked. The actual
  failures involved a suffix on a closing fence and inline code at the
  beginning of a line. Kept regression coverage for both situations.
- **CB-3 · Dash.** Checked the Dash HTML, actual component IDs, exact
  callback target and bounded thread join. Added nine offline tests.
  The supported script invocation uses its sibling HTTP helper and
  Werkzeug from the locked Dash and Flask dependency tree.
- **NB-1–3.** Linked all three standalone capture scripts and the CI
  call-graph check. Clarified independent FB review and historical
  authority. Retained dated verdicts, model and AST identifiers and
  stable heading targets. The earlier restricted-client trial used a
  separate Python process with a simulated denial. Real client restrictions
  and shared-thread conflict handling still need observation on a future
  multi-contributor PR.
- Kept the changes structural for references and behavioral for checks.
  Corrected the catalogue and contract references and selected OpenAPI
  check mode. Enabled UTF-8 in backend CI and enforced the existing UI
  import restriction across the engine. The guard in `scripts/check_repository.py`
  was clean at Step 0 and matched HEAD. Its original bytes are recoverable
  from Git. No application, existing test, sealed source, tolerance or fixture changed.

### Proposed commit order

No staging, commits or publication authorized. Recheck the reviewed file
set before any later Git action. Keep the checkpoint and review materials
under ignored `.local/` outside the commit.

1. Base the first proposed revision on the 41 pending Step 0 entries,
   using the saved versions for the 12 overlapping documents. Include
   the 009/010 work, map and validator, rename from
   `PLAN.md` to `ROADMAP.md`, original proposal and immutable audit.
   Preserve the current worktree while preparing that revision.
2. Apply the 23 framework paths on top, including the 12 revised documents,
   five previously clean paths and six additions. The combined set has 52
   pending paths. Confirm this scope with the owner before committing.

### Verification after reconciliation

On Windows x64, Python 3.12.16, reran the commands listed above with the
same locked offline environment. Pytest collected 779, ran and passed 776,
failed 0 and skipped the same three tests. 175 warnings remain. The 31
focused tests include 22 documentation checks and nine Dash cases.
Ruff passed, formatting covered 97 files and strict mypy passed on 87.
Separate Dash mypy still reported 26 errors in seven of ten files.
The 746 local links and 14 frontmatter blocks, 160 historical proposal
links, integrity, both maps, Dash launch, OpenAPI, three supported replays
and Git whitespace checks passed. The 35 task IDs, weights, boxes and marks
match Step 0. All 21 legacy file references in 11 manifests matched hashes.
The 16 D-02 fits and 32 fixed-alpha probes reproduced the recorded results.

Reconstructed each proposed file set outside Git in a disposable directory
using checkout line endings and the existing locked interpreter. Excluded
ignored local files, checked the import location and removed the copies.
The prerequisite set (326 files) passed 745 tests and the combined set
(332 files) passed 776. Each skipped the same three and had 175 warnings.
Both passed integrity, both maps and OpenAPI drift checks. The combined
copy also passed the documentation and Dash launch checks and rejected
three injected UI imports. These trials verify the file sets on Windows.
Hosted CI and installation in a fresh environment remain untested.

All 41 original status entries remain. Of these, 28 files match byte for
byte, the deletion of `PLAN.md` remains pending, and 12 documents contain
intentional revisions. HEAD and the index are unchanged. The author kept
the prompt and path comparison under ignored `.local/framework-011-review-20261230/`.

### Independent re-review

**Attempt 2 · PASS.** AGY re-read the revised files against decisions 1–8
and found no technical blocker in the combined 52-path change. The
two-revision proposal addresses CB-1 provided the owner confirms scope
and order before staging. AGY closed CB-2, CB-3 and NB-1 through NB-3.
The second pass inspected files only. The author ran the commands and
hash comparisons. This verdict covers the framework and its checks.
It grants no Git permission, release verdict or scientific acceptance.

The author also ran `uv run --locked --offline python scripts/smoke_test.py`.
The HTTP assertions passed in the sandbox, where Windows then timed out
stopping the child process. The same check passed including cleanup on
the host. The sandbox could not lock the host build cache. With that cache
available, `uv build --offline --python .venv/Scripts/python.exe --out-dir <temp>`
passed on Windows with uv 0.13.14. Inspected 28 source archive entries
and 26 wheel entries and removed the temporary artifacts. The frozen
Next.js build, hosted runners and real multi-client trial remain outside
this local result.
