# Dash scope

Read [root guidance](../AGENTS.md) and [F3-002](../ROADMAP.md#L317-L324).
Dash and Plotly own V1 presentation. Keep [Next.js](../frontend/AGENTS.md) frozen.
Route inputs through `adapter.py` to `sunergy.application.run_pipeline`. Keep
arithmetic out of callbacks and Dash and Plotly imports out of the engine.
Keep credentials server-side. Surface unavailable results explicitly.
Run `uv run --locked --offline pytest frontend_dash/tests` and
`uv run --locked --offline python scripts/smoke_dash.py` after relevant changes.
Callback JSON and launch checks cannot establish legacy screen parity.
