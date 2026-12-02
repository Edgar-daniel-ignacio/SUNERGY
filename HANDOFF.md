# HANDOFF — SUNERGY V1

**Fecha:** 2026-12-03 · **Sesión:** `20261203-020949-e466`

## Cómo retomar

```
Resume from HANDOFF.md
```

## Contexto en una frase

Se planificó la refactorización completa de SUNERGY en 35 tareas y 100 puntos, auditada por dos
proveedores, y se dejó lista para ejecutar en cuanto el dueño apruebe el MVP y las tolerancias.

## Estado del repo

- Ruta: `/Users/edgar/desarrollo/SUNERGY`
- Rama: `docs/legacy-refactorizacion` · HEAD: `0071d3b`
- Sin commit. `PLAN.md`, `KANBAN.md`, `docs/implicaciones.md` son nuevos y sin seguimiento; `config/sources.yaml`, `KANBAN.md` y `HANDOFF.md` actualizados para el cierre documental de `F0-001`.
- **Nunca**: `push`, `reset`, `rebase`, `checkout`, `clean`.

## Qué está hecho

- `PLAN.md` v3 con las 35 tareas, cada una con: entregable, dependencia, ancla al legacy, prueba,
  criterio de aceptación, brazo, auditor y condición de cierre.
- `KANBAN.md` v3 con tres estados por tarea (I / E / P) y los ficheros que toca cada una.
- `docs/implicaciones.md` creado vacío, con su formato.
- Dos auditorías cruzadas del plan (AGY y Codex, a ciegas). Ambas dijeron **NO APTO** al plan v1;
  el v3 absorbe sus hallazgos. Dictámenes en `docs/auditorias/`.
- `F0-001` sigue en `[I][E][ ]`:
  fixture TMY del MVP (Temixco, 18.84045 / -99.23625) congelado en `tests/fixtures/legacy/tmy/raw/`
  (`tmy.csv` con 8 760 filas, `request.json`, `meta.json`), registrado como `legacy_tmy_frozen` en
  `config/sources.yaml`. Acreditado por
  `backend/tests/test_capture_integrity.py -k tmy_offline` (1 ejecutado, 0 omitidos, verificado con
  sockets bloqueados).
- `F0-002` (`[I][E][ ]`, clase `estructural`, brazo AGY hydrogen-high): el script existe y funciona;
  `--plan` genera todas las rutas dentro del directorio de corrida. Se ejecutaron dos corridas
  consecutivas (`run-a`, `run-b`), de 70 s cada una, en `/tmp/sunergy-mvp-runs`; el wrapper salió con
  código 124 por `--timeout`. Ambas produjeron 0 ficheros de salida: el legacy no escribe CSV hasta
  que alguien pulsa calcular en la interfaz. Por eso, la comparación de hashes es vacía: dos
  conjuntos vacíos coinciden, pero no acreditan identidad de artefactos. `[P]` queda sin marcar; la
  identidad de hashes sobre artefactos reales queda pendiente hasta F0-003.

## Decisiones tomadas en esta sesión

1. **Interfaz:** Dash + Plotly son la interfaz activa. Next.js queda congelado, sin tocar ni integrar.
   El motor científico no puede importar `dash` ni `plotly`.
2. **Alcance:** todas las capacidades del legacy se implementan desde la primera pasada. El MVP limita
   la validación, no la implementación.
3. **Tres estados:** implementado / ejecutable / paridad verificada. Una configuración válida que falla
   no cuenta como ejecutable.
4. **Refactor ≠ ciencia:** defecto técnico se corrige (`B-06`); defecto físico se reproduce y documenta.
5. **Captura aislada:** directorio nuevo por corrida; hashes estables entre corridas.
6. **Captura antes de serializar** cuando sea posible; si no, la tolerancia se ajusta a la precisión real.
7. **Auditorías fallidas van al ledger**, aunque el cambio no se acepte.
8. **Autonomía:** Hermes decide lo técnico, reversible y dentro de alcance. No decide sobre `legacy/`,
   historia de Git, resultados científicos ni el entorno del gateway.
9. **Coste:** `~/.hermes/bin/coste` se ejecuta desde la terminal del dueño, no desde el gateway.

## Siguiente paso exacto

**F0-003 — Captura de las siete fronteras:** conducir la aplicación legacy con el navegador y guardar
las salidas de S0 (placa efectiva), S1–S3 (`g_`), S4 (`PE_`), S5 (`resume_df`, `resume_IV`), S6
(tabla y figura de curva) y los valores mostrados en pantalla. Luego verificar conteo, columnas y
precisión de cada frontera; la comparación de hashes de corridas podrá evaluarse con artefactos reales.

## Bloqueos conocidos

- TMY (`F0-001`): resuelto; fixture congelado en `tests/fixtures/legacy/tmy/raw/` y verificado offline.
- `Libro1.xlsx`: ausente (`config/sources.yaml` → `missing`).
- Libro de 30 curvas medidas: ausente.
- La suite no colecciona en `Darwin arm64`.

## Cómo hablarle al dueño (obligatorio)

Edgar es ingeniero en energía, no programador, y está aprendiendo. En cada reporte:

1. **Para qué** en dos líneas, y dónde encaja en el proyecto.
2. **Mapa visual**: lista jerárquica o diagrama de texto, nunca un muro de prosa.
3. **Analogía de ingeniería** cuando haya un concepto abstracto.
4. **Fundamentos sin jerga**: explicar el término antes de usarlo.
5. **Top-down**: la conclusión primero, el detalle después.

Prohibido: asumir que entiende un término, hablar en jerga sin traducir, o entregar un volcado técnico
sin explicación. Si algo no consta, se dice «no consta», no se rellena con memoria.

## Evidencia

- Dictámenes: `docs/auditorias/2026-12-02-plan-agy.md`, `docs/auditorias/2026-12-02-plan-codex.md`
- Briefing de auditoría: `.local/reviews/BRIEF.md`
- Relay de las delegaciones: `~/.hermes/relay/`
