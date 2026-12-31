# 013 · Portable maps and proposed corrections

Unscored maintenance and Part II, 2026-12-30. Clean start at `8c2bd01`
on `frzs/docs-architecture-recon` in SUNERGY-main. The owner requested a
local follow-up commit including README and root AGENTS changes. No push.

- Lead owns the map, reproduction commands, guidance, integration and local
  PR draft. Verify a detached HTML file, the SVG and a fresh import scan.
- Separate writers own the STC comparison, the versioned S5/CI2 corrections
  and the parity checks respectively. Exercise mathematical changes against
  the original calculations and independent constraints. Keep original V1
  defaults, references, thresholds and acceptance unchanged.
- Identify unavailable evidence explicitly. Test supported cases offline,
  inspect the diff and verify the committed tree.

## Results and checks

Windows x64, Python 3.12.16, pvlib 0.13.1, PySAM 7.1.0, Node 24.24.0,
Archify 3.3.5 at `d72ce31100bec34a8531c5f9b4c194054b8bf5ee`.
Used `uv run --locked --offline` before each Python tool below.

- `python scripts/diagnose_backend.py --out DIR` and a separate run with
  `--dash` matched 24 and 29 production files, 58 and 74 import pairs.
  Both reported zero errors, with 5 and 11 warnings respectively.
  The first scan without a diagram lacked Atlas 3D. Including the local
  diagram and owners restored it. The sandbox blocked the delivery journal
  and Edge startup. Both passed with scoped permission. Verified Atlas and
  rotation, offline HTML routing and the embedded SVG with Chrome and Edge.
  The original HTML is unchanged. Verified all 48 pinned source anchors,
  the [regeneration commands](../docs/mapas/README.md#actualización)
  and the actual SVG Light export with trailing spaces removed.
- Repeated the [16 input combinations](archive/010_alpha_sc.md#L103-L134)
  with [IV-06](../docs/assumptions.md#iv-06--constrained-stc-fit).
  All met the three imposed constraints within 1e-9 in native units.
  Imp residuals ranged from −0.14805 to −0.14542 A, Vmp from +0.53763
  to +0.54750 V. The comparison retains the unconstrained baseline.
  Independent code review led to a CI2 overflow rejection and an explicit
  B-02 crossed-call control.
- `python scripts/check_two_module_pe.py` matched both modules under
  the [same-runtime protocol](../docs/reproduction.md#two-module-comparison).
  `python scripts/replay_backend.py` matched 600 I–V and 20 thermal points.
  `python scripts/check_repository.py`, `python scripts/check_docs.py`,
  `python scripts/backend_map.py`, `python scripts/check_llamadas.py`,
  `python scripts/export_openapi.py --check`, `python scripts/smoke_dash.py`,
  `ruff check .`, `ruff format --check .` and required `mypy` passed.
- `pytest -q --disable-warnings --tb=short` collected 811, ran and passed
  808, failed 0, skipped 3, with 175 warnings. Two skips need the private
  workbook and one checks Python browser drivers. The separate Node browser
  run exercised maps only. The [input checks](../docs/reproduction.md#measurement-and-screen-inputs)
  used synthetic cases. Original GIU DOM, private measurements and
  independently captured two-module S8 comparisons remain outstanding.

## Review

The [local alternatives](../docs/assumptions.md#iv-06--constrained-stc-fit)
are for review only. No change to V1 defaults, acceptance marks, reference
data or thresholds. Next compare both CEC slots against independent GIU
outputs and review the model trade-offs before any adoption.
