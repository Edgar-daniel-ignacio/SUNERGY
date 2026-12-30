# Bounded execution plans

Root `AGENTS.md` explicitly routes here. Use an ExecPlan for multi-file, risky,
or staged work. Small isolated edits need only proportionate verification.

## Begin with inspection
1. Read applicable instructions and `git status`; identify unrelated changes.
2. Trace actual owners, entrypoints, inputs, outputs, dependencies, and side effects.
3. Retrieve only relevant architecture/evidence/configuration and primary docs.
4. Record unavailable evidence. Continue independent work without inventing it.

## Write one plan
Create one [visible plan](../plans/) per task as `plans/NNN_description.md`.
Reserve the next free number and a unique path before parallel work.
Keep 001–010 in [historical storage](plans/). Visible numbering began at 011.
A small isolated change needs only a diff and checks in the task or review
thread. Use these fields for an ExecPlan.

- **Scope.** V1 ID, case and criterion, or an unscored Part II or maintenance
  question and success check. Unscored work needs no V1 ID, points or board row.
  State change class, inputs, exclusions and separate criteria for mixed work.
- **Baseline.** Worktree, branch, revision, pending changes and evidence inspected.
- **Work.** Writer, paths, ordered steps, decisions and unresolved questions.
- **Checks.** Commands, OS, architecture, versions, comparator and expected
  artifacts. Record total, run, passed, failed and omitted cases with reasons.
- **Handoff.** Link the diff and review where available. Summarize outcomes,
  risks and next action. Keep live claims and review attempts in the shared
  thread under the [coordination rules](../AGENTS.md#coordination-and-authority).

## Execute
Keep decisions revisable when evidence contradicts them. Update the plan when
scope or findings change; record consequential assumptions as proposals needing
evidence and review. Preserve unrelated changes and evidence.
Use isolated run/temp paths. Delegate only independent bounded work with exclusive
write ownership; the lead owns integration and final checks.

Routine reversible implementation choices within the user's scope do not require
permission. Stop only dependent work at genuine authorization/evidence blockers;
continue safe independent work and describe the precise gap.

## Verify and hand off
Test observable behavior and failure modes, not just file existence. Reproduction,
scientific verification, and empirical evaluation have separate evidence gates.
Record exact commands and results, including failed/unavailable checks and why.
Check the diff for scope creep, secrets, generated/private data, and legacy edits.
Finish with implemented/deferred behavior, evidence limitations, and a bounded
next step. Promote durable findings to their specialist owner with provenance.
A plan records work and cannot change an acceptance criterion.
