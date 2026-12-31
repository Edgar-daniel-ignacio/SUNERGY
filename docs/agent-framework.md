---
title: SUNERGY collaboration framework proposal
role: Historical reconciliation of the independent AGY review
retrieve_when: Reconstructing the December 2026 decisions
read_scope: Original findings, approved ballot and migration rationale
authority: Historical proposal. Consult current project guidance and release criteria.
verify: Compare plan 011, current owners and the preserved AGY audit
---

# SUNERGY collaboration framework proposal

**Historical record · 2026-12-29.** [AGY returned REVISE](auditorias/2026-12-29-agent-framework-agy.md#L10-L16)
on the earlier draft identified in [plan 010](../plans/archive/010_alpha_sc.md#L152-L159).
The user approved the [eight decisions](#decision-ballot) for local implementation
in [plan 011](../plans/archive/011_collaboration.md). The findings below describe the
pre-implementation tree at `272d49d` plus pending changes. Line numbers for
revised owners refer to that snapshot. This record is retired from active guidance.

**Location update · 2026-12-30.** The owner superseded the freeze in decision 2.
The [plan archive](../plans/archive/) now holds 001–011 and the two unnumbered
plans. The [investigation](legacy/README.md#8-índice-de-documentos) moved to
`docs/legacy/`, superseding item 5 below. For the unchanged AGY audit, look up
moved files by basename in these directories. The former plan index is available
with `git show ca50ad9:plans/INDEX.md`. The [protected template](../plans/PLANS.md)
moved from `.agents/PLANS.md` after `c8e8197`. For the original line numbers
use `git show 272d49d:.agents/PLANS.md`. See the [catalogue](README.md) for current owners.

## Disposition of the seven disagreements

The numbers follow [AGY §7](auditorias/2026-12-29-agent-framework-agy.md#L237-L245).
The recommendations below replace the earlier proposal.

| # | Disposition | Evidence and consequence |
|---|---|---|
| 1 · Plan location · P0-1 | AGREE | The [capture](../plans/archive/PLAN-capture-s5-s6.md#L24-L29) and [tolerance](../plans/archive/PLAN-pe-cross-platform-tolerance.md#L16-L18) records landed in `plans/` after denial in `.agents/plans/`. A patch relay makes an otherwise capable writer wait for a second writer on every update. Both assignments barred Git, so neither demonstrates PR access. |
| 2 · Claims and rejections · P0-2 | AGREE | A branch-local [path declaration](../KANBAN.md) (original L52) is invisible to another checkout until shared. Merge `4af4385` records a board conflict after a squash. Unrelated changes can merge cleanly, but shared logs create avoidable overlap. Reviewer edits to the author's branch break single-writer ownership. Keep claims, small tasks and routine rejections off the board. |
| 3 · Dash scope | AGREE | [V1](../ROADMAP.md) (original L20-L22) uses Dash. The [frozen guide](../frontend/AGENTS.md) (original L1-L3) still cites deleted `PLAN.md` and a vault. No `frontend_dash/AGENTS.md` exists. Add one for the [adapter boundary](../frontend_dash/adapter.py#L1715-L1733). |
| 4 · Rubric | AGREE | [Root guidance](../AGENTS.md) (original L54-L76) already covers ownership and selective review. Preserve substantive review markers. Drop the per-section rubric and exception bookkeeping. Check maintained links, metadata and the ontology automatically. |
| 5 · Archive | AGREE | Drop the [seven mandatory readings](../ROADMAP.md) (original L26-L36) (13,942 words). Link relevant IDs from criteria. Keep the [investigation](legacy/README.md) in place. Its [declared path](../config/sources.yaml#L4-L9) is [checked](../scripts/check_repository.py#L15-L20) and the [map reads its contracts](../scripts/backend_map.py#L91-L103). |
| 6 · Missed conflicts and consumers | PARTIAL | The omissions stand. [Review authorization and DOM wording](#what-the-evidence-establishes) need qualification. The [retirement inventory](#source-retirement-is-separate) includes all four additional consumers and both point checks. |
| 7 · Skill copies | AGREE | All 25 regular files in [.claude/skills/](../.claude/skills/) match their [counterparts](../.agents/skills/). Git reports mode `100644` and `core.symlinks=false`. [skills-lock.json](../skills-lock.json#L1-L30) records four upstream sources and hashes. It does not establish automatic synchronization. Preserve the Windows-safe copies and lock. |

## One owner for each decision

[Root guidance](../AGENTS.md) (original L14-L43) routes the task. Use the
[catalogue](README.md) (original L40-L76) for a full lookup when the route is unclear.
Two active instructions name `.agents/plans/` directly, the [history route](../AGENTS.md) (original L42)
and [plan template](../plans/PLANS.md) (original L13). The [catalogue entry](README.md) (original L82)
describes the parent directory. Update all three for discovery.
Keep [architecture](architecture.md) for interfaces, [assumptions](assumptions.md)
and [flowcharts](flowcharts.md) for calculations, [evidence](evidence.md) for sources,
[reproduction](reproduction.md) and [tolerances](tolerancias.md) for comparisons,
[coverage](legacy_backend_coverage.md) for tested capabilities and
[implications](implicaciones.md) for dated effects and verdicts.
The [ontology](mapas/README.md) helps find those owners.

**Disagree with [AGY's universal precedence order](auditorias/2026-12-29-agent-framework-agy.md#L251-L255).**
Tests and captures establish observed behavior within their scope. They cannot
authorize edits, choose the release contract or establish scientific validity
([evidence safeguards](../AGENTS.md) (original L45-L52), [defects](../AGENTS.md) (original L103-L113)).
Root safeguards constrain scoped additions. The roadmap owns acceptance and
dated exceptions. The board reports outcomes. Plans and history supply context.
For conflicts within or between owners, preserve prior results and hold only
the disputed claim for an explicit ruling. Recheck the affected evidence after
changes, even for a task already marked P.

**One handoff in [the existing template](../plans/PLANS.md) (original L12-L28).**
For multi-file, risky or staged work, record the task, case, criterion, writer,
paths, revision and pending changes. An unscored Part II or maintenance task
uses a question and success check without requiring a V1 ID, points or board row.
Include inputs, exclusions, diff, checks, environment, results, review link,
risks and next action. A small isolated edit needs only its diff and checks
in the task or review thread.

- Extract [the rules now tied to the code-refactoring skill](../ROADMAP.md) (original L98-L106)
  into plain project guidance. Classify each task as structural, behavioral or
  mathematical and give mixed work separate criteria for each class.
  Physics corrections stay in Part II. Report totals, cases run, passes, failures and skips with
  a reason for each omission. Name the comparator and justify any new one
  before use. Retain [quantity-specific comparison](../backend/src/sunergy/regression.py)
  and record [OS, architecture](../backend/src/sunergy/replay.py#L54-L64) and
  [dependency versions](reproduction.md#L119-L121). Drop mandatory skill
  scripts, auditor readings and seven workflow states. Keep
  [I/E/P](../KANBAN.md) (original L44-L50), scientific verification, measurement
  comparison and calibration distinct.
- Share the task, branch, writer and paths in an authorized issue or PR.
  Check overlaps and reserve unique plan names before parallel work. Without
  a shared channel, agree on disjoint scopes directly or work sequentially.
  Read-only reviewers return comments.
- Record [each attempt](../ROADMAP.md) (original L50) in the PR or issue with the
  reviewer, revision, evidence, verdict and any later fix. Only the author
  updates the working branch. Rejection blocks integration and survives PR closure.
  A post-merge milestone entry in [KANBAN](../KANBAN.md) (original L122-L128) links to
  formal APTO or NO APTO verdicts in reviews or [dated audits](auditorias/).
  The [implications log](implicaciones.md#L3-L7) excludes rejected modules.
- Future human approvals need the approver, date, scope, exclusions and a
  commit or permanent PR/issue link recording the explicit decision. A merge
  alone proves no approval. Preserve [historical relay IDs](tolerancias.md#L281-L289),
  [test attribution](../backend/tests/parity/test_summary_parity.py#L223-L232)
  and [signed history](../KANBAN.md) (original L120-L135). Private logs cannot be a prerequisite.

## What the evidence establishes

**Guidance and review (P1-1, P1-3).** The [backend gate](../AGENTS.md) (original L8-L12)
is repeated at [line 135](../AGENTS.md) (original L133-L135). The [Next.js statement](../AGENTS.md) (original L90-L94)
starts at line 90. [Architecture](architecture.md) (original L38-L41) confirms the V1 mismatch.
The [Dec 10 exception](../ROADMAP.md) (original L317-L324) allowed only the first Dash
slice to start early. It granted no E or P. [Lines 24–26](../AGENTS.md) (original L24-L26)
limit Git actions and the creation of new review workflows. They leave existing
review requirements intact. Separate permission to publish from eligibility to close.
[Three closures and an eight-item list omitting B8](../ROADMAP.md) (original L61-L76) conflict with
[four phase criteria](../ROADMAP.md) (original L347-L353). Only C explicitly names another
provider. B requires a cross-review and APTO F2.

**Dash checks (P1-2).** [CI runs pytest](../.github/workflows/ci.yml) (original L25-L33)
with [both test roots](../pyproject.toml#L44-L46), including
[Dash layout and callbacks](../frontend_dash/tests/test_flask_inprocess.py#L322-L345). The
[negative graph test](../backend/tests/test_llamadas.py#L11-L40) calls the validator.
CI lacks a direct check of the intact graph and backend map. Its [frontend job](../.github/workflows/ci.yml) (original L35-L59)
[launches Next.js](../scripts/smoke_test.py#L160-L176). There is no dedicated
Dash launch check. [Strict mypy](../pyproject.toml#L68-L71) omits Dash from its
targets. A separate run found 26 errors in seven files, including
[adapter types](../frontend_dash/adapter.py#L1092-L1096) and [untyped imports](../frontend_dash/layout.py#L8-L12).

**Rule 7 (P1-4).** [The rule](../ROADMAP.md) (original L52-L57) requires corrections for B-05 and B-09.
[F2-016](../ROADMAP.md) (original L264-L265) requires the B-05 label “Temperatura Minima”
on the row with the highest `Vmax`. [S5 tests](../backend/tests/test_summary.py#L492-L496)
preserve it and [F2-016 already has P](../KANBAN.md) (original L99-L100). For B-09, [CI2](../backend/src/sunergy/iv.py#L1435-L1440)
and its [test](../backend/tests/test_iv_executable.py#L581-L620) preserve success
for float64 and a `TypeError` for Python floats in object columns.
[The record cites Rule 7 for reproduction](implicaciones.md#L79-L85).
[The board flags both](../KANBAN.md) (original L106-L112). [F2-020](../ROADMAP.md) (original L289-L290)
requires characterization. CI2 workbook parity remains open.

**S7 and S8 (P1-4).** The [MVP skips S7](../ROADMAP.md) (original L110-L113) but
[phase B](../ROADMAP.md) (original L351-L352) asks for S0–S7. The [Dec 10 verdict](implicaciones.md#L111-L117)
covers only Temixco, one module, hourly TMY, Faiman, PE without correction.
[Measurements and R-04](../KANBAN.md) (original L22-L25) remain open.

The [local verdict](implicaciones.md#L137-L139) says GIU DOM is unnecessary.
The roadmap requires an [independent screen reference](../ROADMAP.md) (original L364-L368)
without specifying DOM and [allows presentation changes](../ROADMAP.md) (original L96).
[The board](../KANBAN.md) (original L25) and [screen criterion](tolerancias.md#L105)
explicitly leave DOM pending. The latter also requires structure, labels and
order. Seven [callback outputs](mapas/f3-002-controles-legacy.md#L33) precede
rendering ([DOM flag](../tests/fixtures/legacy/s8/meta.json#L138)).
[Chromium exercised the new Dash UI](implicaciones.md#L145-L149). The
[browser test](../frontend_dash/tests/test_s8_parity.py#L667-L677) checks only
driver availability. It never renders a page. No screen tolerance or
cross-provider closure follows from these checks.

**Identifiers (P1-6).** The [model decisions](legacy/10-decisiones-pendientes.md#L162-L171)
and [AST discrepancies](mapas/discrepancias.md#L24-L41) reuse D-01–D-08.
Qualify active references by source. Use [model D-02](legacy/10-decisiones-pendientes.md#L41-L43)
for alpha/beta and [AST D-02](mapas/discrepancias.md#L25) for SmartNDH.
Include model [D-08](mapas/f3-002-controles-legacy.md) (original L49),
AST [D-16](mapas/f3-002-controles-legacy.md) (original L87) and AST [D-11](mapas/f3-002-controles-legacy.md) (original L131).
Replace [DEC-06](mapas/f3-002-controles-legacy.md) (original L75) with the
[POA contract](../backend/src/sunergy/poa.py#L133-L140) and
[DEC-10](mapas/f3-002-controles-legacy.md) (original L119) with the
[unavailable/501 test](../backend/tests/test_simulation.py#L223-L236).
Neither DEC label has a definition or proven private origin in this tree. [EX-01](mapas/f3-002-controles-legacy.md) (original L34)
already links to [the actual exception](../ROADMAP.md) (original L324). Replace the
unregistered label there and in the [map header](mapas/f3-002-controles-legacy.md) (original L14)
with the date and task ID. Preserve historical identifiers.

**Part II (P2-1).** Route model D-02 through [IV-05](assumptions.md#iv-05--cec-translation-and-the-alpha-audit),
[fit evidence](evidence.md#d-02-fit-and-source-evidence), [the test](../backend/tests/test_cec_iv.py#L76-L87)
and the [unscored queue](../KANBAN.md#d-02-y-revisiones-pendientes).
The terminal Isc mismatch and [20,538-row count](evidence.md) (original L116-L121) are already
documented. Promote the missing [provenance and catalogue search](../plans/archive/010_alpha_sc.md#L89-L101)
and [16-case refit](../plans/archive/010_alpha_sc.md#L103-L134) to evidence
after approval. Keep the retry count an inference. Matching ratings cannot
identify the specimen. Leave the run log in the plan.

## Decision ballot

The user approved all eight [AGY decision topics](auditorias/2026-12-29-agent-framework-agy.md#L287-L296)
as recommended below, for local Steps 0–4 only.

1. **Authorize the local changes in Steps 0–4.** Explicitly authorize editing
   [AGENTS.md](../AGENTS.md), [frontend/AGENTS.md](../frontend/AGENTS.md)
   and [.agents/PLANS.md](../plans/PLANS.md), and creating `frontend_dash/AGENTS.md`
   under the [protected-file rule](../AGENTS.md) (original L15-L19). Make root UI-neutral,
   preserve the backend gate with named, dated sequencing exceptions, distinguish
   review from Git permission and fix the freeze reference. Keep [backend guidance](../backend/AGENTS.md)
   unchanged. No commit, push, publication, model, fixture or tolerance changes.
2. **Use [plans/](../plans/) for all mutable ExecPlans.** Freeze 001–010
   in place once complete. Start at `011_description.md`, preserve both visible
   historical plans and retire the `plans/INDEX.md` redirect (original L1-L6) after repointing
   its consumers. No historical move or routine patch relay.
3. **Make two narrow V1 exceptions to Rule 7.** Preserve B-05 labels for
   exact compatibility and the B-09 `TypeError` as a characterized failure.
   Reserve corrections for separately versioned, reviewed behavior. Award no new P.
4. **Split S7 acceptance.** Require S0–S6 and proof that correction is off
   for the MVP. Require independent enabled-path evidence, the verified 30-curve
   workbook and [R-04 identity](../backend/tests/test_correction.py#L744-L765)
   for S7. Keep both scopes visible at phase B.
5. **Require a GIU DOM reference for F3-002 screen parity.** Keep screen
   acceptance open until independent rendered values, structure, labels, order,
   formatting and per-quantity limits are reviewed. Allow layout differences.
   Callback parity plus new-UI Chromium would require an explicit waiver.
6. **Use four formal gates, F0, FA, FB and FC.** B1–B8 are module checks.
   Require a qualified non-author human or independent agent session for reviews.
   FB requires independent APTO F2. Only FC also requires a different provider.
   An unavailable reviewer leaves the gate open.
7. **Retain Next.js CI.** Add an offline Dash launch smoke test, explicit
   `backend_map.py` and `check_llamadas.py` runs and documentation checks.
   Report Dash mypy separately without blocking CI. Require it once the errors
   are resolved in a dedicated change. Keep current strict checks.
8. **Defer `legacy/` retirement until V1 parity closes.** Require a separate
   decision and [restoration proof](#source-retirement-is-separate).
   This vote grants no authority to delete sources.

## Steps after approval

0. **Checkpoint.** Recheck root, branch, HEAD, index, status and pending bytes.
   Isolate a verified local rollback copy of affected files, including untracked
   work and absent paths. Record baseline pytest, repository and map results.
   Preserve unrelated work. Coordinate overlapping edits before writing.
1. **Guidance.** Apply decisions 1–2 and 6 to the four authorized paths.
   Keep [CLAUDE delegation](../CLAUDE.md#L1) and [API ownership](../frontend/AGENTS.md) (original L8-L13).
   Route Dash to `run_pipeline` through the adapter. Keep arithmetic out of
   callbacks and UI imports out of the engine. Document offline Dash pytest.
   Check root and scoped routing.
2. **Roadmap, board and catalogue (P2-2/3).** Apply decisions 3–6. Remove
   blanket reading, private wiki and scheduler rules, model assignments and
   skill prerequisites. Keep [capture, tolerance, fixture and rejection safeguards](../ROADMAP.md) (original L372-L382).
   Retire the resolved [architecture warning](architecture.md) (original L38-L41). Replace the
   [superseded Dec 9 status and duplicate exception](../ROADMAP.md) (original L355-L368) with links to
   [dated outcomes](../KANBAN.md) (original L122-L128) and the single F3-002 exception.
   Correct [B7](../ROADMAP.md) (original L270-L291) to 14 including F2-021 and
   [B8](../ROADMAP.md) (original L293-L306) to 7 by displayed grouping. Verify 35 IDs,
   100 points, every checkbox and I/E/P mark against Step 0. In the
   [catalogue](README.md) (original L1-L8) use `title`, `role`, `retrieve_when`, `read_scope`,
   `authority`, `verify` without translating prose. Limit [registration](README.md) (original L25)
   to maintained documents. Exempt temporary drafts and task plans. Replace
   the [opening](README.md) (original L27-L34) and [closing](README.md) (original L100-L106)
   summaries with one board link.
3. **Plans and references.** Apply decision 2, the control-map fixes and
   evidence promotion above. Verify two clients can create and update separate
   plans, including one denied dot-directory writes. Simulate overlapping claims
   and rejection without reviewer edits. Recheck hidden paths, bare IDs,
   inbound links, line ranges and generated views. Keep immutable history intact.
4. **Verification.** Apply decision 7 in CI, Python checks and [README](../README.md) (original L60-L89).
   Document `uv run --locked --offline` commands after sync on Windows, macOS and
   Linux. The [POSIX helper](../scripts/check_local.sh#L1-L39) runs only pytest,
   Ruff and mypy. Include `export_openapi.py --check`, `check_repository.py`,
   both graph checks and supported `replay_backend.py` runs.
   Test maintained links and metadata against good and broken examples.
   Trace model D-02, F2-016 and F3-002 without private context. Prefer direct
   links to the owner and check over [a fixed file limit](auditorias/2026-12-29-agent-framework-agy.md#L310)
   when [verification needs primary evidence](../AGENTS.md) (original L36-L40).
   Run the suite, report omissions and inspect the diff. Roll back only the
   affected step on lost access, evidence or checks. Retire this proposal
   from navigation once decisions land. Retain the review trail.

## Source retirement is separate

**P1-5 · future Step 5 only.** [Source declarations](../config/sources.yaml#L22-L27),
[CRLF preservation](../.gitattributes#L4-L5) and the
[25-file inventory](../scripts/check_repository.py#L26-L33) protect `legacy/`.
[The integrity test](../backend/tests/test_integrity.py#L54-L61) invokes that check.

- Eleven manifests require [repository-local source hashes](../backend/src/sunergy/regression.py#L70-L89).
  [Repository verification](../scripts/check_repository.py#L45-L55) follows
  [five point manifests](../tests/fixtures/legacy/capture_status.json#L4-L10).
  [Four IV_R cases](../backend/tests/test_legacy_capture.py#L20-L42) and
  [one thermal case](../backend/tests/test_thermal.py#L100-L123) separately check
  wrapper and lock bytes.
- [Schema checks](../backend/tests/test_manifest_conformance.py#L32-L52)
  cover six stage captures and two assets. Follow hash checks for
  [S0 INSERT](../backend/tests/parity/test_insert_b06_parity.py#L63-L67),
  [TMY, MVP and S5](../backend/tests/parity/test_summary_parity.py#L463-L466),
  [S6](../backend/tests/parity/test_pe_curve_parity.py#L278-L281) and
  [S8](../frontend_dash/tests/test_s8_parity.py#L210-L217). CEC and S0 preset
  assets are outside the eleven.
- [Bootstrap](../backend/tests/test_bootstrap.py#L82-L106) and
  [correction](../backend/tests/test_correction.py#L71-L101) execute three and
  eight extracted functions respectively.
  [S8 recapture](../frontend_dash/tests/test_s8_parity.py#L234-L245)
  reads [both originals](../scripts/capture/capture_s8.py#L174-L198).
  [Isolation](../backend/tests/test_capture_isolation.py#L84-L120) invokes
  [source discovery](../scripts/capture/capture_mvp.py#L55-L75) even in
  [plan mode](../scripts/capture/capture_mvp.py#L436-L441).
  [Call-graph validation](../scripts/check_llamadas.py#L134-L150) reads the tree.

Before any retirement, re-inventory capture producers and all consumers.
Demonstrate clean-checkout offline restoration with identical bytes,
repository and graph checks, affected tests and supported replay. Otherwise
retain the sources unless owners explicitly retire each affected claim and
its dependents. Preserve the original evidence and comparison limits.
