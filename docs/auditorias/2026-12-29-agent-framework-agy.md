---
title: Independent audit of SUNERGY collaboration framework proposal
role: Second-opinion audit verdict, counterexamples, and revision recommendations for docs/agent-framework.md
retrieve_when: Reconciling docs/agent-framework.md before implementing governance, retrieval, or workflow changes
read_scope: Verdict, prioritized findings, stress-test traces, disagreements, unresolved decisions, and migration sequence
authority: Independent review verdict (REVISE). Does not modify policies, protected guidance, tolerances, or acceptance gates.
verify: Cross-check every cited file, line range, count, and test consumer against frzs/docs-architecture-recon (base 272d49d + working tree)
---

# Independent Audit Verdict — `docs/agent-framework.md` (AGY)

- **Overall verdict:** **REVISE**
- **Audit date:** `2026-12-29`
- **Target document:** [`docs/agent-framework.md`](../agent-framework.md)
- **Repository / Branch / Base:** `C:/workspace/SUNERGY-main` · `frzs/docs-architecture-recon` · base `272d49d` (with 40 uncommitted/untracked working-tree paths)
- **Method:** Independent read-only baseline assessment of the repository, Git worktree, instructions, docs, planning directories, skills, CI, and test consumers performed *before* reading `docs/agent-framework.md`, followed by critical evaluation against `D-02`, `F2-016`, `F3-002`, and four operational stress scenarios.

---

## 1. Executive Summary

[`docs/agent-framework.md`](../agent-framework.md) accurately diagnoses several genuine operational defects in SUNERGY's documentation and coordination layer:
- the **13,942-word** mandatory reading bundle in [`ROADMAP.md`](../../ROADMAP.md#L26-L36),
- private-wiki, named-model, and custom-scheduler coupling in [`ROADMAP.md`](../../ROADMAP.md#L61-L76) and [`ROADMAP.md`](../../ROADMAP.md#L372-L382),
- duplicated status summaries across [`ROADMAP.md`](../../ROADMAP.md), [`KANBAN.md`](../../KANBAN.md), and [`docs/README.md`](../README.md),
- the dual planning directories (`.agents/plans/` vs. `plans/`) triggered by write denials to `.agents/plans/`, and
- the hard reproducibility coupling protecting `legacy/`.

It also makes two sound structural choices: preserving the specialist scientific documents (`architecture.md`, `assumptions.md`, `evidence.md`, `reproduction.md`, `tolerancias.md`, `legacy_backend_coverage.md`, `implicaciones.md`, `flowcharts.md`, `mapas/ontologia.json`) and retiring `docs/agent-framework.md` itself after migration so it does not become a second `AGENTS.md`.

However, the proposal **requires revision before implementation** because:
1. **It fails three of its own operational stress tests** — denied writes to `.agents/plans/`, concurrent multi-branch Git work, and rejected reviews.
2. **It misses consequential contradictions, leaks, and active code consumers** — `B-09` under Rule 7, the `S8` GIU DOM contradiction for `F3-002`, mandatory skill coupling in `ROADMAP.md:98-106`, missing `frontend_dash/` scoped guidance and CI coverage, stale `frontend/AGENTS.md` and `ROADMAP.md:355-362`, orphan private-vault IDs (`DEC-06`, `DEC-10`, `EX-01`), `D-02` namespace collision, and four additional direct `legacy/` test/script consumers.
3. **It introduces unnecessary maintenance overhead** — a section-level rubric with a formal exception registry and a premature `docs/archive/` relocation suggestion.

---

## 2. Verified Working Tree & Quantitative Baseline

### 2.1 Git & Worktree State

- **Worktree topology:** Linked worktree at `C:/workspace/SUNERGY-main` (`.git` is a gitfile pointing to `C:/workspace/SUNERGY/.git/worktrees/SUNERGY-main`); sibling checkout `C:/workspace/SUNERGY` is at `16f1a1d` on `docs/legacy-refactorizacion`.
  - *Operational implication:* Because `.git` points outside the active workspace, sandboxed agents restricted to the workspace root fail `git` commands with `fatal: gitfile does not point to a valid repository` unless granted external-path access.
- **Branch & base revision:** `frzs/docs-architecture-recon` at `272d49d` (*Ordena la documentación y retira las notas de sesión (#8)*).
- **Pending working-tree changes (40 paths total, before writing this audit report):**
  - **31 tracked paths (1 deletion + 30 modifications):** `PLAN.md` deleted; modified: `KANBAN.md`, `README.md`, `backend/src/sunergy/iv.py`, `backend/tests/parity/{test_faiman_g_parity,test_pe_curve_parity,test_pe_parity,test_poa_parity,test_weather_columns_parity}.py`, `backend/tests/{test_application_pipeline,test_iv_chain,test_iv_executable}.py`, `config/sources.yaml`, `docs/{README,architecture,assumptions,evidence,flowcharts,implicaciones,legacy_backend_coverage,reproduction,tolerancias}.md`, `docs/legacy-refactorizacion/09-refactor-propuesto.md` (line 159 `PLAN.md` → `ROADMAP.md`), `docs/mapas/f3-002-controles-legacy.md`, `frontend_dash/adapter.py`, `frontend_dash/tests/{test_adapter,test_s8_parity}.py`, `plans/{INDEX,PLAN-capture-s5-s6,PLAN-pe-cross-platform-tolerance}.md`, `tests/fixtures/README.md`.
  - **9 untracked paths:** `ROADMAP.md` (renamed from `PLAN.md`), `docs/agent-framework.md`, `.agents/plans/009_docs_architecture_recon.md`, `.agents/plans/010_alpha_sc.md`, `backend/tests/test_cec_iv.py`, `docs/mapas/{README.md,backend.html,ontologia.json}`, `scripts/backend_map.py`.

### 2.2 Verification of Quantitative Claims in `docs/agent-framework.md`

| Claim in `docs/agent-framework.md` | Verified Value | Exact Breakdown / Notes |
|---|---:|---|
| 7 mandatory readings in [`ROADMAP.md:26-36`](../../ROADMAP.md#L26-L36) = **13,942 words** ([`L26`](../agent-framework.md#L26)) | **Confirmed (13,942)** | `01-el-sistema-en-una-pagina.md` (942), `03-contratos.md` (1,402), `04-inventario.md` (2,088), `06-lo-que-esta-roto.md` (1,197), `09-refactor-propuesto.md` (1,313), `10-decisiones-pendientes.md` (1,326), `docs/implicaciones.md` (5,674). |
| `docs/` held **28 Markdown files**, **13** under `legacy-refactorizacion/` ([`L32-L33`](../agent-framework.md#L32-L33)) | **Confirmed** | 28 pre-audit (`29` with `agent-framework.md`), 13 in `docs/legacy-refactorizacion/`. |
| **10** records in `.agents/plans/`; **2 + index** in `plans/` ([`L33-L34`](../agent-framework.md#L33-L34)) | **Confirmed** | `.agents/plans/001..010`; `plans/{INDEX,PLAN-capture-s5-s6,PLAN-pe-cross-platform-tolerance}.md`. |
| **25** files under `.claude/skills/` match `.agents/skills/` byte-for-byte ([`L30`](../agent-framework.md#L30)) | **Confirmed (25/25)** | All 25 are **regular files (not symlinks)** matching the 4 skills pinned in [`skills-lock.json`](../../skills-lock.json) (`ast-grep`, `marimo-notebook`, `marimo-pair`, `pydantic`). `.agents/skills/` also holds SUNERGY-local `code-refactoring` and `code-simplifier`. |
| **11** capture manifests require repo-local source hashes ([`L156-L157`](../agent-framework.md#L156-L157)) | **Confirmed (with nuance)** | 13 total manifests under `tests/fixtures/legacy/`: **5** point `manifest.json` (`iv_r` ×4 + `thermal` ×1) + **6** stage `meta.json` (`mvp`, `s0/insert_b06`, `s5`, `s6`, `s8`, `tmy/raw`) = **11** capture manifests citing `legacy/*.py`, plus **2** `asset` manifests (`cec/meta.json`, `s0/meta.json`). Nuance: [`scripts/check_repository.py`](../../scripts/check_repository.py#L45-L55) checks only the **5** manifests in `capture_status.json`; the **6** stage captures are schema-checked in [`test_manifest_conformance.py`](../../backend/tests/test_manifest_conformance.py) and hash-checked across individual parity tests. |
| `legacy/` sealed at **25 files** ([`L146-L147`](../agent-framework.md#L146-L147)) | **Confirmed (25)** | Verified against [`docs/evidence/legacy_inventory.json`](../evidence/legacy_inventory.json) and [`.gitattributes`](../../.gitattributes#L4-L5) (`legacy/** text eol=crlf`). |
| Inbound `legacy-refactorizacion` mentions ([`010_alpha_sc.md:139`](../../.agents/plans/010_alpha_sc.md#L139): 21 files / 66 lines pre-edit) | **22 files / 67 lines** | Excludes `legacy/`, `docs/legacy-refactorizacion/`, `docs/agent-framework.md`, and `docs/mapas/backend.html`; the +1 file/line is `010_alpha_sc.md` itself. Notably includes [`config/sources.yaml`](../../config/sources.yaml#L6) and [`scripts/backend_map.py`](../../scripts/backend_map.py#L84). |
| Link integrity inside `docs/agent-framework.md` | **58/58 links valid** | All file paths, line ranges, and GFM heading anchors resolve cleanly in the working tree. |

---

## 3. Independent Repository Assessment Across the Six Audit Axes

1. **Instruction hierarchy, conflicts, and ownership:**
   - Core governance is split across [`AGENTS.md`](../../AGENTS.md) (141 lines, English), [`CLAUDE.md`](../../CLAUDE.md) (`@AGENTS.md`), [`backend/AGENTS.md`](../../backend/AGENTS.md) (10 lines, English), [`frontend/AGENTS.md`](../../frontend/AGENTS.md) (13 lines, Spanish freeze banner + English body), [`ROADMAP.md`](../../ROADMAP.md) (407 lines, Spanish), [`.agents/PLANS.md`](../../.agents/PLANS.md) (40 lines, English), [`KANBAN.md`](../../KANBAN.md) (139 lines, Spanish), and [`docs/README.md`](../README.md) (105 lines, Spanish).
   - **No scoped `frontend_dash/AGENTS.md` exists**, despite `frontend_dash/` being the active V1 UI.
   - Major normative conflicts exist between `AGENTS.md` and `ROADMAP.md` (UI stack, backend reproduction gate, review workflow), *inside* `ROADMAP.md` itself (`Rule 7` vs. `F2-016`/`B-05` and `B-09`; 3 vs. 8 gates; B7/B8 subtotal mismatch), and between `docs/implicaciones.md:139` and `ROADMAP.md`/`KANBAN.md`/`docs/tolerancias.md` (`S8` GIU DOM requirement).
   - Protected-guidance freeze ([`AGENTS.md:15-19`](../../AGENTS.md#L15-L19)) prevented earlier tasks (`009`, `010`, roadmap rename) from correcting stale rules in `AGENTS.md` and `frontend/AGENTS.md`.
   - Status and pending decisions are duplicated across at least six locations: `ROADMAP.md` (stale Dec 9 status + Part II list), `KANBAN.md` (live board + `D-02` queue + verdicts), `docs/README.md` (two separate status summaries), `docs/implicaciones.md` (top PR status + defect entries + review verdicts), `docs/legacy_backend_coverage.md` (capability coverage + remaining work), and `docs/legacy-refactorizacion/10-decisiones-pendientes.md`.

2. **Retrieval efficiency, mandatory reading, and redundancy:**
   - Reading entry files alone (`AGENTS.md` 10.6 KB + `ROADMAP.md` 28.4 KB + `KANBAN.md` 15.9 KB + `docs/README.md` 11.4 KB = **66.3 KB**) precedes any domain lookup.
   - [`ROADMAP.md:26-36`](../../ROADMAP.md#L26-L36) adds **13,942 words** of mandatory reading across 7 documents, directly contradicting [`AGENTS.md:28-33,55-56`](../../AGENTS.md#L28-L56) (*read only the relevant section; broad ingestion is reserved for requested audits*).
   - Two competing entry routers coexist: [`AGENTS.md:31-45`](../../AGENTS.md#L31-L45) (8-row task routing table) and [`docs/README.md:44-81`](../README.md#L44-L81) (33-row catalogue).
   - Frontmatter keys are consistent (English 6-key schema) across 26 core docs, except [`docs/README.md:1-8`](../README.md#L1-L8) (Spanish keys), [`docs/legacy-refactorizacion/README.md:1-13`](../legacy-refactorizacion/README.md#L1-L13) (12 mixed keys), and [`plans/PLAN-capture-s5-s6.md:1-6`](../../plans/PLAN-capture-s5-s6.md#L1-L6) (4 keys).

3. **Dependencies on private systems, specific agents/models, skills, and schedulers:**
   - **Private wiki/vault:** [`ROADMAP.md:63`](../../ROADMAP.md#L63) delegates task sizing to `LLM-Brain-Wiki/00_Meta/ARQUITECTURA.md`; [`frontend/AGENTS.md:2`](../../frontend/AGENTS.md#L2) cites `PLAN.md` and `el vault`; [`KANBAN.md:135`](../../KANBAN.md#L135) cites `00_Meta/` and vault (historical).
   - **Named models & two-arm scheduler:** [`ROADMAP.md:65-76`](../../ROADMAP.md#L65-L76), [`L138-L327`](../../ROADMAP.md#L138-L327), and [`L378-L382`](../../ROADMAP.md#L378-L382) hardcode `codex sol`, `codex luna`, `codex astra`, `agy hydrogen-high`, `agy neon-high`, quota stops, and a non-existent `ledger`.
   - **Opaque private approval/session IDs:** [`docs/tolerancias.md:182,194,283`](../tolerancias.md#L182), [`docs/implicaciones.md:114,139,141,146,149`](../implicaciones.md#L114), and [`backend/tests/parity/test_summary_parity.py:30,230`](../../backend/tests/parity/test_summary_parity.py#L30) rely on private `relay`/`encargo` IDs (`20261210-105433-6316`, `20261210-114202-d775`, `20261210-153504-7878`, `20261210-120140-00b3`) and `Hermes` / `:8051` / `PID 3903` without in-repo verifiable commit/PR/issue links.
   - **Orphan private-vault IDs:** [`docs/mapas/f3-002-controles-legacy.md`](../mapas/f3-002-controles-legacy.md) cites `DEC-06` (`L75`), `DEC-10` (`L119`), and `EX-01` (`L14, L34`), none of which are defined in the repository.
   - **Skill hard-coupling:** [`ROADMAP.md:98-106`](../../ROADMAP.md#L98-L106) treats `.agents/skills/code-refactoring/` (its 7 states, helper scripts, and `references/verification.md` + `tooling.md`) as mandatory project law and auditor prerequisites.
   - **OS/shell coupling:** [`scripts/check_local.sh`](../../scripts/check_local.sh) is POSIX-only (`.venv/bin/...`), incompatible with Windows PowerShell, and omits `check_repository.py`, `export_openapi.py --check`, and `backend_map.py`.

4. **Portable handoff, independent review, permissions fallback, and decision traceability:**
   - [`.agents/PLANS.md`](../../.agents/PLANS.md) is already concise (40 lines) and agent-agnostic; the main blocker is its target path (`.agents/plans/`) living inside a protected dot-directory.
   - `docs/agent-framework.md`'s proposed handoff overloads `KANBAN.md` with live claims, small-task logs, and multi-attempt rejections—breaking concurrent Git workflows and single-writer review boundaries.
   - Unscored work (`D-02`, docs, tooling) has no path in the `Task ID`-centric handoff table.

5. **Legacy documentation separation, eventual retirement, reference integrity, and reproducibility safeguards:**
   - `docs/legacy-refactorizacion/` is actively referenced by **22 files (67 lines)** including [`config/sources.yaml:6`](../../config/sources.yaml#L6) (enforced by `check_repository.py`) and [`scripts/backend_map.py:84`](../../scripts/backend_map.py#L84) (which parses `03-contratos.md` to validate `C-##` concept IDs in `ontologia.json`). Removing the mandatory reading table in `ROADMAP.md` already removes it from default retrieval without breaking a single path.
   - `legacy/` source code is far more tightly coupled to default tests than `docs/agent-framework.md:156-160` states: **11 capture manifests** + **7 distinct test/script consumers** (including default CI `pytest` and `check_repository.py`).

6. **Complexity, duplication, and maintenance obligations of the proposed framework:**
   - The section-level 5-rule rubric with a formal exception registry ([`L101-L103`](../agent-framework.md#L101-L103)), the 4-step handoff layer on top of `.agents/PLANS.md`, the `derived` catalogue taxonomy, and a premature `docs/archive/` relocation add governance burden without automation.

---

## 4. Prioritized Findings with File and Line Evidence

### P0 — Critical / Blocking Proposal Flaws

#### P0-1 · Consolidating plans into `.agents/plans/` + "patch to designated writer" breaks collaborator autonomy
- **Evidence:** [`plans/PLAN-capture-s5-s6.md:27-29`](../../plans/PLAN-capture-s5-s6.md#L27-L29) (*"El sandbox rechazó escribir en `.agents/plans/`; este registro está en `plans/`."*), [`plans/PLAN-pe-cross-platform-tolerance.md:16-18`](../../plans/PLAN-pe-cross-platform-tolerance.md#L16-L18), [`docs/agent-framework.md:86-88`](../agent-framework.md#L86-L88), [`docs/agent-framework.md:137-L141`](../agent-framework.md#L137-L141).
- **Analysis:** `.agents/` is a hidden dot-directory containing protected instructions (`.agents/PLANS.md`) and installed skills (`.agents/skills/`). Security-hardened agent sandboxes legitimately block writes to hidden config dot-directories to prevent prompt/skill tampering. Moving plans back *into* `.agents/plans/` perpetuates this block and forces affected contributors to hand patches to a human/designated writer, failing independent PR submission and violating the proposal's own **Portability** test.
- **Simpler alternative:** Keep `.agents/` strictly for protected instructions/skills and designate visible **`plans/`** as the sole home for mutable ExecPlans. Only **3 active files** outside the audit reference `.agents/plans/` ([`AGENTS.md:42`](../../AGENTS.md#L42), [`.agents/PLANS.md:13`](../../.agents/PLANS.md#L13), [`docs/README.md:70-78`](../README.md#L70-L78)). Only genuinely read-only reviewers return review text/patches without writing files.

#### P0-2 · Using `KANBAN.md` for live claims, small-task records, and append-only rejections fails concurrent Git work and rejected reviews
- **Evidence:** [`docs/agent-framework.md:80-82`](../agent-framework.md#L80-L82); historical merge conflict commit `4af4385` (*"Fusionar main en la rama de trabajo: resolver conflicto de HANDOFF, KANBAN y placa"*); [`docs/implicaciones.md:5`](../implicaciones.md#L5) (*"Se excluyen los módulos rechazados"*); [`ROADMAP.md:50,382`](../../ROADMAP.md#L50).
- **Analysis:**
  - *Concurrency:* In asynchronous multi-branch Git collaboration, Branch A cannot observe Branch B's unmerged `KANBAN.md` claim, and two PRs editing disjoint backend modules both mutate `KANBAN.md`, guaranteeing merge conflicts on every parallel PR.
  - *Rejected reviews:* Requiring a *different reviewer* to append rejections to the *same record* violates `Claim`'s *"one writer"* rule if the reviewer commits to the author's PR branch, or forks/pollutes `main` if committed separately. Appending multi-attempt rejection logs to a single bullet row in `KANBAN.md` (for small tasks) makes the board unreadable.
- **Simpler alternative:** Use **Git branches + Pull Requests / Issues** for live task claims, affected-path visibility, and routine rejected review iterations; use one-file-per-task `plans/NNN_description.md` (conflict-free by design) for multi-file work; keep `KANBAN.md` strictly as a **post-merge milestone board** plus concise links to formal phase/gate verdicts (in PRs or dated files under [`docs/auditorias/`](.)).

---

### P1 — High-Impact Contradictions & Omissions Missed by `docs/agent-framework.md`

#### P1-1 · Missed root `AGENTS.md` conflicts (backend gate, review workflow, protected-guidance deadlock) and stale `frontend/AGENTS.md`
- **Evidence:**
  - [`AGENTS.md:10`](../../AGENTS.md#L10) & [`L134`](../../AGENTS.md#L134) (*"New frontend functionality waits for the full intended backend reproduction gate"*) conflict with [`ROADMAP.md:324,364-368`](../../ROADMAP.md#L324).
  - [`AGENTS.md:91-94`](../../AGENTS.md#L91-L94) (*"Next.js owns forms/presentation/visualization... FastAPI OpenAPI is the API authority"*) conflicts with [`ROADMAP.md:20-22`](../../ROADMAP.md#L20-L22) and [`docs/architecture.md:36-38`](../architecture.md#L36-L38).
  - [`AGENTS.md:25`](../../AGENTS.md#L25) (*"follow the user's existing commit, push and merge authorization without inventing a separate review workflow"*) conflicts with [`ROADMAP.md:50,61-76,347-353`](../../ROADMAP.md#L50).
  - [`frontend/AGENTS.md:1-3`](../../frontend/AGENTS.md#L1-L3) still cites deleted `PLAN.md` and `el vault`.
  - [`AGENTS.md:15-19`](../../AGENTS.md#L15-L19) blocks editing any `AGENTS.md` or `.agents/PLANS.md` without explicit authorization, leaving these contradictions unfixed across plans `009` and `010`.
- **Gap in original audit:** [`docs/agent-framework.md:115-117`](../agent-framework.md#L115-L117) flags only Next.js vs. Dash; it misses the backend gate rule (`L10, L134`), the review-workflow conflict (`L25`), and stale `frontend/AGENTS.md:2`.

#### P1-2 · Active V1 UI (`frontend_dash/`) has zero scoped guidance, no `mypy` coverage, and no CI smoke test
- **Evidence:** [`docs/agent-framework.md:49`](../agent-framework.md#L49) lists only `AGENTS.md`, `backend/AGENTS.md`, and frozen `frontend/AGENTS.md`; `frontend_dash/` has no `AGENTS.md`. [`pyproject.toml:67`](../../pyproject.toml#L67) restricts `mypy` to `["backend/src", "backend/tests", "scripts"]`. [`.github/workflows/ci.yml:36-59`](../../.github/workflows/ci.yml#L36-L59) runs full `npm ci` / `lint` / `typecheck` / `build` / `smoke_test.py --frontend` for frozen Next.js while omitting `frontend_dash/` smoke checks, `scripts/backend_map.py`, and `scripts/check_llamadas.py`.
- **Fix:** Add a concise (~10-line) `frontend_dash/AGENTS.md` mirroring `backend/AGENTS.md`, and explicitly decide CI/`mypy` scope for `frontend_dash/` vs. frozen `frontend/`.

#### P1-3 · `ROADMAP.md:98-106` hard-couples project policy and auditor gates to `.agents/skills/code-refactoring/`
- **Evidence:** [`ROADMAP.md:98-106`](../../ROADMAP.md#L98-L106) embeds skill-specific mechanics into V1 rules: 7 states (`L102`), `.agents/skills/code-refactoring/scripts/` (`L105`), and mandatory auditor pre-reading of `.agents/skills/code-refactoring/references/verification.md` and `tooling.md` (`L106`).
- **Gap in original audit:** [`docs/agent-framework.md:30`](../agent-framework.md#L30) states *"No required project rule should exist only in a skill"* yet never flags `ROADMAP.md:98-106`.
- **Fix:** Extract the three genuinely useful project rules—change classes (`estructural`/`conductual`/`matemático`), explicit run/skip denominators (`L103`), and comparator justification (`L105`)—directly into `AGENTS.md`/`ROADMAP.md` as plain text and drop the skill dependency.

#### P1-4 · Missed acceptance contradictions: `B-09` under Rule 7 and `S8` GIU DOM under `F3-002`
- **`B-09` evidence:** [`ROADMAP.md:55-56`](../../ROADMAP.md#L55-L56) explicitly declares `B-05` and `B-09` (*`dtype` pandas*) non-physical software defects that are *always corrected and never reproduced*. Yet [`docs/implicaciones.md:78`](../implicaciones.md#L78) marks `B-09` **Reproducido** (citing Rule 7!), [`backend/tests/test_iv_executable.py:581-621`](../../backend/tests/test_iv_executable.py#L581-L621) asserts that `calculate_ci2_iv` raises `TypeError` on `object`-dtype frames, and [`KANBAN.md:111-113`](../../KANBAN.md#L111-L113) flags **both** `B-05` and `B-09`. [`docs/agent-framework.md:121-123`](../agent-framework.md#L121-L123) catches only `B-05`.
- **`S8` DOM evidence:** [`ROADMAP.md:324,367-368`](../../ROADMAP.md#L324), [`KANBAN.md:23`](../../KANBAN.md#L23), [`docs/tolerancias.md:105`](../tolerancias.md#L105), and [`docs/README.md:31`](../README.md#L31) keep legacy GIU DOM / `S8 · Pantalla` pending before accepting `F3-002` parity. Yet [`docs/implicaciones.md:139`](../implicaciones.md#L139) claims *"el dictamen establece que el criterio no exige DOM GIU"* (citing private audit IDs `20261210-111740-e716` / `20261210-153504-7878`). Completely missed by `docs/agent-framework.md`.

#### P1-5 · Incomplete inventory of direct `legacy/` code consumers in Migration Step 5
- **Evidence:** [`docs/agent-framework.md:156-160`](../agent-framework.md#L156-L160) cites only 11 capture manifests, [`backend/tests/test_bootstrap.py:82-106`](../../backend/tests/test_bootstrap.py#L82-L106), and [`backend/tests/test_llamadas.py:12-28`](../../backend/tests/test_llamadas.py#L12-L28).
- **Four additional active consumers in default `pytest` / CI missed by the audit:**
  1. [`backend/tests/test_correction.py:71-101`](../../backend/tests/test_correction.py#L71-L101) — parses and AST-executes 8 functions (`Rs_e`, `find_k_sweep`, `Temperature_coeffs`, `linear_fit`, `correction_IV`, `correction_IV_s`, `minimos`, `minimos_s`) directly from `legacy/Input_File_DIV_Mac_Informe.py`.
  2. [`frontend_dash/tests/test_s8_parity.py:233-246`](../../frontend_dash/tests/test_s8_parity.py#L233-L246) — invokes `scripts/capture/capture_s8.py` against `legacy/Input_File_DIV_Mac_Informe.py` and `legacy/GIU_Final_Presetacion.py` during default `pytest`.
  3. [`backend/tests/test_capture_isolation.py:90`](../../backend/tests/test_capture_isolation.py#L90) — sets `PYTHONPATH = ROOT / "legacy"` and checks `EXPECTED_LEGACY_SCRIPTS` via `scripts/capture/capture_mvp.py --plan`.
  4. [`scripts/check_repository.py:26-33`](../../scripts/check_repository.py#L26-L33) (also invoked by [`backend/tests/test_integrity.py:55-61`](../../backend/tests/test_integrity.py#L55-L61)) — enforces exact 25-file SHA-256 identity of `legacy/` against `docs/evidence/legacy_inventory.json`.
  - Additionally, [`backend/tests/test_legacy_capture.py:26-42`](../../backend/tests/test_legacy_capture.py#L26-L42) and [`backend/tests/test_thermal.py:100-123`](../../backend/tests/test_thermal.py#L100-L123) directly check `source_files`, wrapper, and lockfile hashes for the 5 point manifests.

#### P1-6 · Private-system provenance leaks, orphan IDs, and `D-##` namespace collision
- **Orphan IDs:** [`docs/mapas/f3-002-controles-legacy.md`](../mapas/f3-002-controles-legacy.md) cites `DEC-06` (`L75`), `DEC-10` (`L119`), and `EX-01` (`L14, L34`), none of which exist anywhere in the repo.
- **`D-##` collision:** `D-01`–`D-08` in [`docs/legacy-refactorizacion/10-decisiones-pendientes.md`](../legacy-refactorizacion/10-decisiones-pendientes.md) (modeling decisions, e.g., `D-02` = `alpha`/`beta` units) collide verbatim with `D-01`–`D-16` in [`docs/mapas/discrepancias.md`](../mapas/discrepancias.md) (AST audit discrepancies, e.g., `D-02` = `SmartNDH` method/class count). `f3-002-controles-legacy.md:127` cites `D-11` from `discrepancias.md` without qualification.
- **Opaque approval provenance:** Historical signed approvals and verdicts cite private `relay`/`encargo` IDs (`20261210-105433-6316`, `20261210-114202-d775`, `20261210-153504-7878`, `20261210-120140-00b3`) across [`docs/tolerancias.md:182,194,283`](../tolerancias.md#L182), [`docs/implicaciones.md:114,141,149`](../implicaciones.md#L114), and [`backend/tests/parity/test_summary_parity.py:30,230`](../../backend/tests/parity/test_summary_parity.py#L30). Preserve historical IDs as attribution, but establish Git commits/PRs/issues as the verifiable provenance format for all future approvals.

---

### P2 — Structural Drift, Over-Engineering & Portability Gaps

#### P2-1 · Audit's own `D-02` example violates its ownership rule; handoff omits unscored work
- **Evidence:** [`docs/agent-framework.md:53`](../agent-framework.md#L53) says scientific facts must be promoted out of ExecPlans to specialist owners, yet [`L92-L97`](../agent-framework.md#L92-L97) routes `D-02` directly into [`.agents/plans/010_alpha_sc.md:88-137`](../../.agents/plans/010_alpha_sc.md#L88-L137) because the 16-case controlled refit, `git blame` trace to `34f5aab`, and 20,538-row CEC scan were never promoted to [`docs/evidence.md`](../evidence.md).
- Furthermore, the `Select / Claim` table ([`L79-L80`](../agent-framework.md#L79-L80)) assumes every unit has a V1 `Task ID`, a `ROADMAP.md` criterion, and a `KANBAN.md` row—leaving unscored Part II/scientific/maintenance tasks (`D-02` marked *"Sin puntos V1"* in [`KANBAN.md:29`](../../KANBAN.md#L29), plus plans `007`–`010`) undefined.

#### P2-2 · Stale status, subtotal drift, frontmatter mismatch, and POSIX-only local checks
- [`ROADMAP.md:355-362`](../../ROADMAP.md#L355-L362) retains a superseded `2026-12-09` `NO APTO (12/12)` block stating F2 has *"sin nuevo dictamen"* and Ruff `I001`/`E501` remain open, right above the duplicate `EX-01` copy (`L364-L368`) that the audit caught.
- [`ROADMAP.md:76`](../../ROADMAP.md#L76) omits `B8` from its module-closure list; `B7` (`11`, `L270`) and `B8` (`10`, `L293`) headers disagree with their actual task weights (`F2-021(3)+F2-018(7)+F2-019(2)+F2-020(2)=14` and `F2-022(2)+F2-023(3)+F2-024(2)=7`; total remains `100`).
- [`docs/README.md:1-8`](../README.md#L1-L8) is the sole core document using Spanish YAML frontmatter keys (`título, función, consultar_cuando, alcance_de_lectura, autoridad, verificar`), and [`docs/README.md:24`](../README.md#L24) imposes a blanket manual registration rule without automated enforcement or scope exemption for plans/drafts.
- [`scripts/check_local.sh`](../../scripts/check_local.sh) is POSIX-only (`.venv/bin/...`), unusable on Windows PowerShell, and omits `check_repository.py`, `export_openapi.py --check`, and `backend_map.py`.

#### P2-3 · Unnecessary complexity introduced by `docs/agent-framework.md`
- **Section-level rubric + exception registry ([`L101-L103`](../agent-framework.md#L101-L103)):** Applying 5 tests per section and maintaining an owner + drift-detector entry for every cross-reference is heavy governance theater. Keep short editorial rules in `AGENTS.md` and automate real invariants (links, frontmatter, ontology) in Python.
- **Premature `docs/archive/` relocation ([`L145`](../agent-framework.md#L145)):** Moving `docs/legacy-refactorizacion/` creates high blast radius (22 files, `config/sources.yaml:6`, `scripts/backend_map.py:84`, pinned `backend.html` links) with zero retrieval benefit once `ROADMAP.md:26-36` is removed.
- **Four overlapping workflow vocabularies:** Keep one compact template in `.agents/PLANS.md` (or `plans/README.md`) plus `KANBAN.md`'s `[I][E][P]`; drop `ROADMAP.md:102`'s 7 states and avoid adding a separate 4-step handoff spec.

### Genuine Problems vs. Hypothetical Risks

| Classification | Items | Disposition |
|---|---|---|
| **Genuine operational problems** | 13,942-word mandatory reading list; `AGENTS.md` vs. `ROADMAP.md` UI/gate/review conflicts; `LLM-Brain-Wiki`/named-model/`code-refactoring` skill coupling; `.agents/plans/` dot-dir write denials; `KANBAN.md` merge conflicts; missing `frontend_dash/` guidance; `B-05`/`B-09` & `S8` DOM contradictions; orphan `DEC-06`/`DEC-10` & `D-02` collision. | Fix in minimal, authorized, reversible steps. |
| **Hypothetical / low-ROI risks** | Moving `docs/legacy-refactorizacion/` into `docs/archive/`; replacing Windows-safe `.claude/skills/` mirror (managed by `skills-lock.json`) with symlinks that break when `core.symlinks=false`; unifying English/Spanish prose across existing docs; maintaining a section-level exception registry; retiring `legacy/` before V1 parity closes. | Leave intact or defer; avoid churn. |

---

## 5. Trace & Stress-Test Results

### 5.1 Task & Investigation Traces (`D-02`, `F2-016`, `F3-002`)

1. **`D-02` (Short-circuit temperature coefficient / Part II scientific audit) — PARTIAL / REVISE**
   - *Route without private wiki:* [`AGENTS.md:37`](../../AGENTS.md#L37) / [`docs/README.md:11`](../README.md#L11) → [`docs/assumptions.md#iv-05`](../assumptions.md#iv-05--cec-translation-and-the-alpha-audit) → [`docs/evidence.md#d-02-fit-and-source-evidence`](../evidence.md#d-02-fit-and-source-evidence) → [`backend/tests/test_cec_iv.py`](../../backend/tests/test_cec_iv.py) + `scripts/backend_map.py --view alpha` → [`KANBAN.md#d-02-y-revisiones-pendientes`](../../KANBAN.md#d-02-y-revisiones-pendientes).
   - *What works:* Completely self-contained in the repository; no private wiki needed.
   - *Friction exposed:*
     - Searching `D-02` collides with [`docs/mapas/discrepancias.md:25`](../mapas/discrepancias.md#L25).
     - `docs/agent-framework.md:94` relies on unpromoted scientific evidence sitting inside [`.agents/plans/010_alpha_sc.md:88-137`](../../.agents/plans/010_alpha_sc.md#L88-L137), contradicting [`L53`](../agent-framework.md#L53) and [`AGENTS.md:42`](../../AGENTS.md#L42).
     - Unscored (`KANBAN.md:29`: *"Sin puntos V1"*), so it has no `Task ID` or `ROADMAP.md` criterion in the proposed handoff table.

2. **`F2-016` (S5 extrema parity) — BLOCKED ON RULING**
   - *Route without private wiki:* [`ROADMAP.md:264-265`](../../ROADMAP.md#L264-L265) → [`KANBAN.md:95`](../../KANBAN.md#L95) → [`backend/tests/parity/test_summary_parity.py:1-32`](../../backend/tests/parity/test_summary_parity.py#L1-L32) → [`docs/tolerancias.md:173-203,281-289`](../tolerancias.md#L173-L203) → [`docs/implicaciones.md:87-102,111-117`](../implicaciones.md#L87-L102).
   - *Friction exposed:*
     - Intra-file contradiction inside `ROADMAP.md` between Rule 7 (`L55`: always correct `B-05`) and `F2-016` (`L264-L265`: retain erroneous labels), while `KANBAN.md:95` already marks `F2-016` as `[I][E][P]`. [`docs/agent-framework.md:44-45`](../agent-framework.md#L44-L45) covers inter-owner conflicts (*"if two owners disagree"*), not intra-owner contradictions on already-passed items.
     - Tolerance approval (`rtol=7e-11`) cites unverifiable private `relay 20261210-105433-6316` (numeric limit is clear, but provenance cannot be verified outside Edgar's system).
     - `ROADMAP.md:26-36` demands 13,942 words of mandatory reading; `L265` hardcodes `build agy · audita codex astra`; `L63` points to inaccessible `LLM-Brain-Wiki`.

3. **`F3-002` (Dash UI & S8) — BLOCKED ON RULING**
   - *Route without private wiki:* [`AGENTS.md`](../../AGENTS.md) → [`frontend/AGENTS.md`](../../frontend/AGENTS.md) → [`ROADMAP.md:20-22,96,317-324,355-368`](../../ROADMAP.md#L317-L324) → [`KANBAN.md:23,118-120`](../../KANBAN.md#L118-L120) → [`docs/mapas/f3-002-controles-legacy.md`](../mapas/f3-002-controles-legacy.md) → [`frontend_dash/tests/test_s8_parity.py`](../../frontend_dash/tests/test_s8_parity.py).
   - *Friction exposed:*
     - Immediate three-way clash with [`AGENTS.md:10,91-94,134`](../../AGENTS.md#L10) (Next.js ownership & backend gate).
     - Zero scoped guidance in `frontend_dash/`; stale `PLAN.md` + `vault` in [`frontend/AGENTS.md:2`](../../frontend/AGENTS.md#L2); `frontend_dash/` excluded from `mypy` (`pyproject.toml:67`).
     - Unresolved acceptance contradiction on whether legacy GIU DOM is required ([`docs/implicaciones.md:139`](../implicaciones.md#L139) vs. [`ROADMAP.md:324,367-368`](../../ROADMAP.md#L324), [`KANBAN.md:23`](../../KANBAN.md#L23), and [`docs/tolerancias.md:105`](../tolerancias.md#L105)).
     - Stale Dec 9 `NO APTO` block (`ROADMAP.md:355-362`), duplicate `EX-01` copy (`L364-L368`), hardcoded `build-agy hydrogen-high · audita codex astra`, and orphan IDs (`DEC-06`, `DEC-10`, `EX-01`).

### 5.2 Four Operational Stress Scenarios

| Scenario | Verdict under `docs/agent-framework.md` | Root Cause & Required Fix |
|---|---|---|
| **Collaborator without private wiki** | **PARTIAL** | Fixes `LLM-Brain-Wiki`/named-model scheduler in `ROADMAP.md`, but leaves `ROADMAP.md:98-106` (`code-refactoring` skill), `frontend/AGENTS.md:2` (`vault`), orphan `DEC-06`/`DEC-10`, and opaque future approval provenance unresolved. |
| **Agent denied writes to `.agents/plans/`** | **FAIL** | Moves plans back *into* `.agents/plans/` (`L137-L138`) and uses a patch-to-designated-writer relay (`L86-L88`), preventing autonomous PRs. Fix: store mutable plans in visible `plans/`. |
| **Concurrent work** | **FAIL** | Uses `KANBAN.md` as live writer/path claim lock and small-task record (`L80-L82`), which is invisible across branches and forces merge conflicts (cf. `4af4385`). Fix: coordinate live claims via Git branches/PRs/issues and per-task files in `plans/`. |
| **Rejected review** | **FAIL** | Appending reviewer rejections into the author's record (`L82`) breaks single-writer branch ownership, pollutes `main` or loses abandoned-PR history, and bloats `KANBAN.md`. Fix: routine rejections live in PR review threads; formal phase/gate verdicts (APTO or NO APTO) live in `KANBAN.md` + `docs/auditorias/`. |

---

## 6. Assessment of Each Proposed Rubric Criterion

Reference: [`docs/agent-framework.md:99-111`](../agent-framework.md#L99-L111).

| Criterion | Verdict | Assessment, Counterexample & Revision |
|---|---|---|
| **Authority** (*One editable answer to one question, with scope and approval status*) | **REVISE** | Targets real drift, but (1) misses **intra-document contradictions** (`ROADMAP.md:55` vs. `L264-L265`), (2) lacks an explicit **precedence hierarchy** when owners conflict, and (3) false-triggers on legitimate derived indexes (`ontologia.json`, `docs/README.md`). Drop the section-level exception registry; codify precedence in `AGENTS.md`. |
| **Retrieval** (*Newcomer finds owner and check from an ID or one catalogue lookup without unrelated history*) | **REVISE** | Strong operational test against the 13,942-word bundle, but fails under **ID collisions** (`D-02` in `10-decisiones-pendientes.md` vs. `discrepancias.md`) and undefined IDs (`DEC-06`, `DEC-10`), and blurs `AGENTS.md:31-45` vs. `docs/README.md:44-81`. Add a unique prefixed-ID requirement and designate `AGENTS.md` as fast router + `docs/README.md` as full catalogue. |
| **Portability** (*Two workflows can take and return the task without private path, vendor skill, or shared chat*) | **REVISE** | Right goal, but **violated by the proposal itself** (`.agents/plans/` + patch-relay) and misses Windows/POSIX check portability (`check_local.sh`) and Git-native human approvals. Revise pass condition: *"a contributor can submit a self-contained PR on Windows, macOS, or Linux without dot-directory write privileges, vendor skills, or private approval logs."* |
| **Evidence** (*Reviewer can reproduce/bound claim and distinguish the six verification levels*) | **PASS (with 2 additions)** | Faithfully preserves SUNERGY's scientific separation. Add explicit requirements for (1) **executed/skipped denominators** (currently trapped inside `ROADMAP.md:103`) and (2) **OS/architecture & dependency-version boundaries** (`replay.py:53-63`, `reproduction.md:114-116`). |
| **Lifetime** (*Active consumer or preservation reason named; all surviving references resolve*) | **REVISE** | Protects `legacy/` well, but *"All surviving references resolve"* conflicts with **immutable historical records** (`docs/auditorias/2026-12-02-plan-*.md` citing `PLAN.md`/`.local/reviews/BRIEF.md`; `tolerancias.md:67` citing `/Users/edgar/...`; `legacy-refactorizacion/` citing author-only `docs/13-bugs-y-soluciones.md`). Scope Lifetime to retirement/move decisions only, and exempt immutable historical logs from link rewriting. |

---

## 7. Explicit Disagreements with the Original Audit

1. **Plan consolidation target (`.agents/plans/` vs. `plans/`):** Disagree with [`L28`](../agent-framework.md#L28), [`L86-L88`](../agent-framework.md#L86-L88), and [`L137-L141`](../agent-framework.md#L137-L141). Consolidating into `.agents/plans/` leaves the dot-directory sandbox barrier intact and creates a designated-writer bottleneck. Consolidate active/new plans into visible `plans/`.
2. **`KANBAN.md` as live claim lock & append-only rejection log:** Disagree with [`L80-L82`](../agent-framework.md#L80-L82). Fails multi-branch concurrency and rejected-review ownership. Use Git branches/PRs/issues for live coordination and routine rejections; keep `KANBAN.md` post-merge and milestone-scoped.
3. **Omitting `frontend_dash/AGENTS.md`:** Disagree with [`L49`](../agent-framework.md#L49) enumerating only `backend/AGENTS.md` and frozen `frontend/AGENTS.md`. The active V1 UI needs its own ~10-line scoped guide.
4. **Section-level rubric & formal exception registry:** Disagree with [`L101-L103`](../agent-framework.md#L101-L103). Replace ongoing manual exception bookkeeping with concise rules in `AGENTS.md` plus automated checks in Python.
5. **Relocating legacy investigation to `docs/archive/`:** Disagree with [`L145`](../agent-framework.md#L145). Removing `ROADMAP.md:26-36`'s mandatory bundle solves retrieval bloat immediately with zero link breakage across 22 files, `config/sources.yaml`, and `scripts/backend_map.py`.
6. **Incomplete conflict and `legacy/` consumer inventory:** Disagree with the completeness of [`L113-L128`](../agent-framework.md#L113-L128) and [`L156-L163`](../agent-framework.md#L156-L163), which miss `B-09`, `S8` DOM conflict, `ROADMAP.md:98-106` skill coupling, `AGENTS.md:10/25/134` conflicts, stale Dec 9 status (`ROADMAP.md:355-362`), orphan `DEC-06`/`DEC-10`, `D-02` collision, and four direct `legacy/` consumers (`test_correction.py`, `test_s8_parity.py`, `test_capture_isolation.py`, `check_repository.py`).
7. **`.claude/skills/` mirror disposition:** Disagree with suggesting replacement by a reference ([`L30`](../agent-framework.md#L30)) without noting that all 25 files are Windows-safe regular copies managed by [`skills-lock.json`](../../skills-lock.json). Replacing them with symlinks risks breaking Windows checkouts (`core.symlinks=false`). Document `skills-lock.json` ownership and leave the mirror untouched.

---

## 8. Recommended Additions, Removals, Mergers, Corrections & Practices to Preserve

### Additions
- Add **`frontend_dash/AGENTS.md`** (~10 lines: Dash/Plotly active V1 presentation, no physics/arithmetic in callbacks, invoke `sunergy.application.run_pipeline` via `adapter.py`, keep `frontend/` frozen, offline pytest command).
- Add an **explicit precedence ladder** to `AGENTS.md`: executable contracts/tests & signed manifests > scoped `AGENTS.md` > root `AGENTS.md` > `ROADMAP.md` > `KANBAN.md` > task ExecPlans > historical investigations.
- Add a **Git-native approval & gate-verdict rule**: future human exceptions/tolerance approvals cite a commit/PR/issue link; routine PR review rejections live in PR threads; formal phase/gate verdicts (APTO or NO APTO) are recorded in `KANBAN.md` and/or dated files under `docs/auditorias/`.
- Add **unscored/Part II task handling** to `.agents/PLANS.md` (no V1 `F#-###` ID required for scientific/maintenance work).
- Provide cross-platform **`uv run --locked --offline`** check commands (supplementing or replacing POSIX-only `scripts/check_local.sh`) and wire `scripts/backend_map.py` + automated link/frontmatter checks into CI or `scripts/check_repository.py`.

### Removals
- Remove [`ROADMAP.md:26-36`](../../ROADMAP.md#L26-L36) (`## Lecturas obligatorias` 7-doc bundle); link specific chapters/IDs inline from affected criteria.
- Remove [`ROADMAP.md:61-76`](../../ROADMAP.md#L61-L76), [`L378-L382`](../../ROADMAP.md#L378-L382), and per-task model/arm labels (`codex sol/luna/astra`, `agy hydrogen-high/neon-high`) from active criteria (preserve historical attribution in `KANBAN.md:120-139` and `docs/implicaciones.md`).
- Remove [`ROADMAP.md:98-106`](../../ROADMAP.md#L98-L106) (`code-refactoring` skill dependency and 7-state vocabulary) after extracting change classes, run/skip denominators, and comparator discipline as plain project rules.
- Remove [`ROADMAP.md:355-368`](../../ROADMAP.md#L355-L368) (stale Dec 9 `NO APTO` block and duplicate `EX-01` copy; keep the single exception at `L324`).
- Remove duplicated status blocks in [`docs/README.md:26-34,99-105`](../README.md#L26-L34); link [`KANBAN.md`](../../KANBAN.md) once.
- Retire [`docs/agent-framework.md`](../agent-framework.md) from active navigation once accepted changes land in their owners.

### Mergers
- Consolidate active/new ExecPlans into **`plans/`** (either migrate `001`–`010` once with updated links, or freeze `.agents/plans/001..010` as historical and place `011_*.md` onward in `plans/`); remove redirecting [`plans/INDEX.md`](../../plans/INDEX.md) once consolidated.
- Fold the compact handoff fields (change class, baseline rev, run/skip denominator, exclusions, review summary) directly into [`.agents/PLANS.md`](../../.agents/PLANS.md) (40 lines) rather than maintaining a separate handoff spec.
- Promote the verified 16-case refit and `git blame` provenance from [`.agents/plans/010_alpha_sc.md:88-137`](../../.agents/plans/010_alpha_sc.md#L88-L137) into [`docs/evidence.md`](../evidence.md).

### Corrections
- Under explicit file authorization, update [`AGENTS.md`](../../AGENTS.md) (UI-framework-neutral root ownership, dated-exception-aware gate wording, independent-review alignment) and [`frontend/AGENTS.md:2`](../../frontend/AGENTS.md#L2) (`PLAN.md` + `el vault` → `ROADMAP.md`).
- Standardize [`docs/README.md:1-8`](../README.md#L1-L8) frontmatter keys to the English schema (`title, role, retrieve_when, read_scope, authority, verify`) and scope `L24`'s catalogue rule to *maintained* docs (exempting ExecPlans and temporary drafts).
- Replace/define orphan `DEC-06`, `DEC-10`, and `EX-01` in [`docs/mapas/f3-002-controles-legacy.md`](../mapas/f3-002-controles-legacy.md#L14), and disambiguate `discrepancias.md` IDs from `10-decisiones-pendientes.md`'s `D-01`–`D-08`.
- Fix `ROADMAP.md` `B7` (`14`) / `B8` (`7`) header subtotals (`L270, L293`).

### Existing Practices to Preserve
- All 35 V1 task IDs, weights (summing to 100), checkboxes, and `[I][E][P]` marks.
- All 9 specialist `docs/*` files, [`docs/mapas/ontologia.json`](../mapas/ontologia.json), and [`scripts/backend_map.py`](../../scripts/backend_map.py).
- Selective `#to-review` discipline ([`AGENTS.md:60-76`](../../AGENTS.md#L60-L76)).
- `docs/legacy-refactorizacion/` kept at its current path.
- `.claude/skills/` mirror maintained via `skills-lock.json`.
- Bilingual English/Spanish coexistence (harmonizing frontmatter keys only, without translation churn).

---

## 9. Unresolved Decisions Requiring Collaborator Agreement

1. **Protected-guidance authorization ([`AGENTS.md:15-19`](../../AGENTS.md#L15-L19)):** Explicit human approval to edit `AGENTS.md`, `frontend/AGENTS.md`, and `.agents/PLANS.md` (and create `frontend_dash/AGENTS.md`) to make root guidance UI-agnostic, allow dated sequencing exceptions, and reconcile the review-workflow clause (`AGENTS.md:25`).
2. **Single task-plan directory (`plans/` vs. `.agents/plans/`):** Confirm visible `plans/` as the active destination for ExecPlans, and decide whether to migrate historical `001`–`010` once or leave them archived in `.agents/plans/`.
3. **Rule 7 vs. `B-05` (`F2-016`) and `B-09` (`IV_CI2`):** Decide whether V1 compatibility officially preserves both `B-05` labels and `B-09` `object`-dtype `TypeError` (updating Rule 7 to match implemented parity tests) or corrects them under a separate versioned behavior.
4. **S7 requirement in Fase B closure ([`ROADMAP.md:110-113`](../../ROADMAP.md#L110-L113) vs. [`L347-L353`](../../ROADMAP.md#L347-L353)):** Confirm separate acceptance gates for S7-disabled (MVP) vs. S7-enabled (blocked on verified 30-curve workbook / `R-04` identity).
5. **`S8` GIU DOM criterion for `F3-002`:** Resolve whether legacy GIU DOM capture is required ([`ROADMAP.md:324,367-368`](../../ROADMAP.md#L324), [`KANBAN.md:23`](../../KANBAN.md#L23), [`docs/tolerancias.md:105`](../tolerancias.md#L105)) or waived in favor of AST callback parity + new-UI Chromium verification ([`docs/implicaciones.md:139`](../implicaciones.md#L139)).
6. **Reviewer independence & gate count:** Decide whether any independent reviewer (different human or independent agent session/PR review) suffices, or whether cross-provider review remains mandatory for formal phase closes, and fix the exact gate list (`F0`, `FA`, `FB` or `B1`–`B8`, `FC`).
7. **CI & typing scope:** Decide whether to add `frontend_dash/` to `mypy` (`pyproject.toml:67`), add `scripts/backend_map.py` and `scripts/check_llamadas.py` to `.github/workflows/ci.yml`, and retain or slim the frozen `frontend/` Next.js CI job.
8. **Future `legacy/` retirement precondition:** Confirm deferring any removal of `legacy/` until V1 parity closes, and confirm that any future retirement must explicitly migrate or retire all 11 capture manifests, `check_repository.py`, `test_bootstrap.py`, `test_correction.py`, `test_llamadas.py`, `test_capture_isolation.py`, `test_s8_parity.py`, `test_legacy_capture.py`, and `test_thermal.py`.

---

## 10. Minimal, Reversible Implementation Sequence

Execute only after collaborator agreement on Decisions 1–6 and after checkpointing the current 40-file dirty tree.

| Step | Scope | Acceptance Checks | Rollback Condition |
|---|---|---|---|
| **0. Checkpoint baseline** | Commit or isolate the existing `009`/`010`/roadmap working-tree changes on `frzs/docs-architecture-recon` before governance edits. | Clean `git status`; `uv run --locked --offline python scripts/check_repository.py`, `scripts/backend_map.py`, and baseline `pytest` pass. | N/A (establishes clean revert point). |
| **1. Authorized guidance update** | Edit `AGENTS.md` (UI-neutral ownership, precedence ladder, independent-review rule, plain-text change classes/denominators, route plans to `plans/`); fix `frontend/AGENTS.md:2`; add `frontend_dash/AGENTS.md`; merge compact handoff & unscored-work fields into `.agents/PLANS.md`. | Zero contradictions across `AGENTS.md`, `backend/AGENTS.md`, `frontend/AGENTS.md`, `frontend_dash/AGENTS.md`, and `ROADMAP.md`; `CLAUDE.md` still delegates cleanly. | Revert commit if any agent client loses root/scoped instruction discovery or misroutes backend/UI boundaries. |
| **2. Clean `ROADMAP.md`, `KANBAN.md`, `docs/README.md`** | Remove `ROADMAP.md:26-36` mandatory bundle, `L61-L76`/`L378-L382` private-wiki/model scheduler rules, `L98-L106` skill coupling, `L355-L368` stale status/duplicate exception, and per-task model assignments; apply agreed rulings for `B-05`/`B-09`/S7/`S8` DOM; fix `B7`/`B8` subtotals; remove duplicate status summaries from `docs/README.md` and harmonize its YAML frontmatter keys; preserve all 35 IDs/weights/`[I][E][P]` marks. | All 35 IDs, weights (100), and marks match Step 0; grep confirms zero active policy refs to `LLM-Brain-Wiki`, `00_Meta`, `vault`, `PLAN.md`, or named models outside historical logs; `scripts/check_repository.py` and `scripts/backend_map.py` pass. | Revert if any acceptance criterion, signed tolerance, or historical attribution is unintentionally changed or lost. |
| **3. Consolidate plans in `plans/` & clean IDs** | Standardize new ExecPlans in `plans/` (optionally migrate `001`–`010` once and remove `plans/INDEX.md`); promote `010_alpha_sc.md` refit/provenance facts to `docs/evidence.md`; resolve orphan `DEC-06`/`DEC-10`/`EX-01` in `f3-002-controles-legacy.md` and disambiguate `D-##` collisions. | Two agent clients—including one with `.agents/` read-only—create and update a test plan in `plans/` without write denial; all active local Markdown links resolve; `scripts/backend_map.py` passes. | Revert plan move if an existing tool strictly requires `.agents/plans/` (keep `plans/` primary and document fallback). |
| **4. Automate checks & retire draft** | Wire link/frontmatter checks and `scripts/backend_map.py` into CI or `scripts/check_repository.py`; document cross-platform `uv run --locked --offline` check commands in `README.md`; remove `docs/agent-framework.md` from active navigation (or delete upon merge) and update `docs/README.md`. | Fresh agent dry-run without private wiki routes `D-02`, `F2-016`, and `F3-002` to one owner with zero conflicts and <3 files read before opening code/tests; full `pytest`, `ruff`, `mypy`, `check_repository.py`, `backend_map.py`, and `replay_backend.py` pass. | Keep `docs/agent-framework.md` marked `historical` if any decision remains open; revert CI additions if they break offline or Windows/Linux CI runs. |

---

## 11. Reproducible Verification Notes

Every count and citation in this audit was verified read-only from `C:/workspace/SUNERGY-main` on `2026-12-29` against `frzs/docs-architecture-recon` (base `272d49d`):
- `git worktree list`, `git status -sb --untracked-files=all`, `git log -n 10 --oneline`, `git diff --stat 272d49d`.
- Python offline scans over tracked/working-tree Markdown, YAML, JSON, TOML, and Python files verifying: 7-doc word count (`13,942`), `docs/` counts (`28` pre-audit / `13` under `legacy-refactorizacion/`), 25/25 byte-identical non-symlink `.claude/skills/` files, 13 manifests under `tests/fixtures/legacy/` (11 capture + 2 asset), 25 sealed `legacy/` files, 58/58 links in `docs/agent-framework.md`, inbound refs to `.agents/plans/`, `plans/`, `legacy-refactorizacion`, `legacy/`, `DEC-##`, `EX-##`, and `verify_capture_artifacts`.
- Direct file inspections of `AGENTS.md`, `CLAUDE.md`, `backend/AGENTS.md`, `frontend/AGENTS.md`, `ROADMAP.md`, `KANBAN.md`, `.agents/PLANS.md`, `.agents/plans/{007,009,010}_*.md`, `plans/*`, `README.md`, `docs/{README,architecture,assumptions,evidence,flowcharts,implicaciones,legacy_backend_coverage,reproduction,tolerancias,agent-framework}.md`, `docs/auditorias/2026-12-02-plan-{agy,codex}.md`, `docs/legacy-refactorizacion/{README,06-lo-que-esta-roto,10-decisiones-pendientes}.md`, `docs/mapas/{README,discrepancias,f3-002-controles-legacy}.md`, `.agents/skills/code-refactoring/{SKILL.md,references/sunergy.md}`, `config/{paths,sources}.yaml`, `.gitattributes`, `.gitignore`, `pyproject.toml`, `skills-lock.json`, `.github/workflows/ci.yml`, `scripts/{check_repository,backend_map,smoke_test}.py`, `scripts/check_local.sh`, and affected tests.
