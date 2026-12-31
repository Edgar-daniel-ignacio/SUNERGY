# Execution plans

[Root guidance](../AGENTS.md#protected-guidance-and-working-scope) defines
when to write a plan. Create one `plans/NNN_description.md` for the task.
Choose the next unused number across [current work](../plans/) and the
[archive](../plans/archive/). Reserve the path with other writers first.
Continue the same record across handoffs.

## What to record

| Field | Minimum useful detail |
|---|---|
| Scope | V1 ID, case and criterion, or an unscored maintenance or Part II question and success check. Include change class, inputs, exclusions and separate criteria for mixed changes. Unscored tasks need no points or board entry. |
| Starting state | Branch, worktree, revision, pending changes, relevant owners, side effects and unavailable evidence. |
| Work | Writer, paths, ordered steps, decisions and unresolved assumptions. Mark proposals clearly. |
| Checks | Exact commands, OS, architecture, dependency versions, comparator, expected artifacts and observed results. Give collected, run, passed, failed and skipped counts with reasons. Include failed attempts that affect interpretation. |
| Handoff | Diff and review links where available, implemented and deferred scope, limitations and next action. |

Update the record when scope or evidence changes. Continue reversible work
within authorization. Pause only the affected step for a missing decision or
evidence. Keep [coordination and review](../AGENTS.md#coordination-and-authority)
in the shared thread when available.

## Close

Promote durable findings to their [document owner](../docs/README.md).
Once integrated or explicitly closed, move the plan to `plans/archive/`.
Preserve the filename and historical results. Update its relative links and
incoming references in the same change. No separate index or second copy.
