# SUNERGY agent guidance

Build an accessible, scientifically defensible PV application for technical,
economic and financial analysis by small and large developers. The application
needs no LLM. Shared work uses repository files and Git review threads.
Skills, private wikis and scheduling tools are optional.

## Mission and sequence

Reproduce named capabilities with equivalent inputs and assumptions. Capture
independent references before numerical replacement and audit the science
separately. New UI functionality waits for full intended backend reproduction
except for [dated, owner-approved work](ROADMAP.md#L317-L324). Early work
earns no acceptance. Systems, finance and layout retain their prerequisites.

## Protected guidance and working scope

- Before editing, inspect the worktree, branch, revision, `git status`, affected files, imports
  and dependencies. Read applicable [backend](backend/AGENTS.md),
  [active UI](frontend_dash/AGENTS.md) or [frozen client](frontend/AGENTS.md)
  guidance. Scoped rules must respect root safeguards.
- Edit an `AGENTS.md` or `plans/PLANS.md` only on explicit user request
  for that file. General cleanup, inconsistencies and skills grant no permission.
  Otherwise record the proposed fix in the handoff and continue unaffected work.
- For multi-file, risky or staged work maintain one editable
  [task plan](plans/PLANS.md) in [plans/](plans/). For a small isolated edit
  give the diff and checks in the task thread.
- Preserve unrelated changes. Use the assigned branch. Create branches or PRs
  only on request. Follow explicit Git permissions for commits, pushes and
  merges independently of review. Leave global harness settings alone.

## Coordination and authority

- [ROADMAP](ROADMAP.md) owns V1 scope, exceptions and acceptance.
  [KANBAN](KANBAN.md) records post-merge milestones, marks and formal verdicts,
  linking accepted and rejected gate reviews. Plans record work. Tests and
  manifests show behavior. Only authorized decisions change policy.
  When sources disagree, document the scope, preserve prior results and hold
  only the disputed conclusion for a ruling. Recheck affected claims.
- Share task, branch, writer and paths in an authorized issue or PR before
  parallel work. Resolve overlaps first. Without a shared thread, agree on
  disjoint work directly or work sequentially. Delegate independent tasks with
  exclusive paths. The lead verifies integration.
- Only the author updates the branch. A qualified non-author human or
  independent agent session reviews the revision. Record reviewer, revision, scope,
  evidence and verdict in the review thread. Retain rejected attempts and link
  fixes to re-review. Integration requires acceptance of the corrected revision.
  Missing review leaves the gate open. Keep results local until sharing is authorized.
- Record approvals and exceptions in a commit or permanent PR or issue link with approver,
  date, explicit decision, scope and exclusions. Preserve attribution. A merge
  alone establishes no approval.

## Context routing

Start with the task ID or [document catalogue](docs/README.md). Read the
relevant section and its direct evidence. For original behavior start with
the author's [investigation](docs/legacy/README.md) or [function index](docs/legacy/index.json).
Check the [coverage audit](docs/legacy_backend_coverage.md), named source,
callers and captures. Preserve the author's terminology and links. Distinguish
intent, implementation and scientific support. Use history only for unresolved
rationale. Never recursively load plans or `legacy/` by default. Reserve
broad reading for a requested audit.

## Documentation maintenance and review

Give each durable fact one owner. Link to it. Register maintained documents
in the catalogue with purpose, retrieval scope, authority and verification
in frontmatter. Metadata guides reading and grants no authority. Keep setup
recipes in README and task logs in the plan. Retain observations and their
limits in the relevant evidence document.

Use `#to-review` only for a material change from prior evidence in a claim,
assumption, equation, unit, behavior, data contract, provenance or validity
assessment. Explain the change and reason beside the smallest coherent passage.
Group related edits. Skip restatements, confirmations, wording, formatting,
links and routing. Keep tags out of frontmatter, headings, equations, code and
rendered diagram labels. Use adjacent notes or Mermaid comments.

Only explicit human authorization permits removal of substantive markers.
Requested cleanup may consolidate duplicates while retaining uncertainty.
Continue unaffected work. Editing and passing checks confer no
human review or scientific acceptance. Preserve supplied documents and
captures byte for byte. Describe them through provenance metadata.

## Ownership

- Python owns deterministic science, finance and use cases independently of
  HTTP, plots and browser state. The [release UI](ROADMAP.md#L20-L22)
  owns forms and presentation. Thin FastAPI routes call the Python use cases.
  Regenerate and check TypeScript consumers against FastAPI OpenAPI. Never edit
  generated clients by hand. Use Pydantic at external, API and configuration
  boundaries and ordinary typed scientific structures internally.
- Separate source metadata, paths, runtime settings, requests and model choices.
  Keep UI and duplicate schemas out of YAML. Fetchers preserve original identities and
  immutable snapshots before explicit normalization. Refresh explicitly and
  retain prior hashes. Models own interpretation, conversion, defaults,
  imputation, aggregation and fitting.
- Keep secrets server-side and out of logs. Isolate uploads, temporary files,
  caches and generated runs. Commit only selected redistributable fixtures.
  Do not add speculative schemas, auth, databases, queues or deployment systems.
  Unimplemented operations must fail explicitly.

## Evidence safeguards

- Keep [original sources](legacy/README.md) read-only. Never reorganize,
  format or repair them. Never import the legacy UI in production. Inspect imports and
  side effects before isolated runs. Retirement requires V1 parity, separate
  authorization and [restoration checks](docs/reproduction.md#source-retirement).
- Distinguish schema validity, reproduction, scientific verification, measurement
  comparison and calibration. Preserved defects need separate reviewed versions
  for corrections. Distinguish measurements, normalized values and fitted
  parameters. Retain the uncalibrated baseline, parameter identities, provenance and
  held-out evaluation status. Fit and same-library agreement cannot validate a model.
- Never derive expected output from its replacement. Match IDs, structure,
  order, units and all records exactly. Use `sunergy.regression` and justified
  quantity-specific limits. No hidden rounding, resampling, dropped records or
  relaxed thresholds. Declare coefficient conversions, irradiance, temperature, time zone,
  model, solver, grid and provenance choices. Leave disputed equations,
  coefficient meanings, correction forms, residuals and grids open for review.

## Checks by changed boundary

Classify each change as structural (behavior preserved), behavioral
(contract changed) or mathematical (equation, unit, solver or grid).
Evaluate mixed changes separately. Name comparators and justify new ones before use.

Use [portable commands](README.md#tests-y-comprobaciones) proportionately.
Keep default tests and replay offline after setup. Exclude original sources
from new-code checks and change lockfiles deliberately with manifests.

- Python changes need focused tests, Ruff, formatting and strict mypy.
  Broaden tests for integration.
- Check integrity, metadata and both maps. Use repository-relative Markdown
  links with forward slashes. Verify historical citations and links outside
  the maintained catalogue separately. Review any changes to meaning.
  For graph edits, check the [index, HTML and SVG](docs/mapas/README.md#actualización).
  Keep local Archify analyses out of Git. They can include source text.
- For captured boundaries, run [supported replay](README.md#reproducción-y-diagnósticos).
  Report missing platform references. Never substitute another platform or
  regenerate an oracle during regression testing. Before a separate capture,
  inspect the selected bodies and wrapper, isolate output and verify manifests
  and raw hashes against same-platform evidence.
- Interfaces need [contract checks](README.md#mantenimiento-del-contrato-http)
  and affected client checks.

Inspect the complete diff and exercise the affected interface. Report implemented
and placeholder scope, OS, architecture, dependency versions, cases collected and
run, passes, failures, omissions with reasons, gaps and next reproduction milestone.
