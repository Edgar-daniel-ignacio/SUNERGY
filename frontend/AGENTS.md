> **CONGELADO (2026-12-02).** Durante la refactorización V1 la interfaz activa es Dash + Plotly.
> Conserva este cliente sin integrarlo en V1. Consulta [la decisión de interfaz](../ROADMAP.md#L20-L22).
> No mover la presentación a este directorio.

# Frontend scope
Read root AGENTS.md and relevant routing documents first.

Next.js owns presentation/forms only. Scientific, energy, and financial
calculations belong in Python. Use generated OpenAPI TypeScript from
`src/lib/api.generated.ts`; never maintain competing hand-written API schemas.
Keep secrets server-side; do not prefix credentials with NEXT_PUBLIC_. Builds
must not require the API or live weather/catalog services. Clearly label
unimplemented capabilities and do not display example numbers as simulation.
