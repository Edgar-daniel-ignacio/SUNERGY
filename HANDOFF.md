# HANDOFF — SUNERGY V1

**Fecha:** 2026-12-03 · **Sesión:** `20261203-020949-e466` · **Punto de guardado:** cierre documental F1-004 y F2-001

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
- `F0-002` (`[I][E][P]`): reproducibilidad verificada con dos corridas independientes en directorios aislados (`/tmp/sunergy-mvp-runs/f003` y `/tmp/sunergy-mvp-runs/f003b`), 2 artefactos cada una (`g_2019_8760.csv` sha256 `439b366b564b21860e6afd89f66771b3f72cd68f55f89c205db6827c85f65ed4` y `PE_2019_8760.csv` sha256 `487ba78017900eba084c9972c7f7145e73cbdc43b24a89c50c3c68a1932e88d0`), 4 hashes comparados idénticos, `cmp` byte a byte idéntico y coincidencia exacta con `tests/fixtures/legacy/mvp/`.
- `F0-003` (`[I][E][ ]`, clase `estructural`, brazo AGY arch + Hermes al panel): la app legacy se
  arrancó en copias aisladas (`/tmp/sunergy-mvp-runs/f003` y `/tmp/sunergy-mvp-runs/f003b`) y respondió 200 en el puerto 8050. Se
  condujo el caso MVP por navegador: preset `Prueba(Temixco)`, latitud 18.84045, longitud -99.23625,
  método Feinman, posición específica (inclinación 18.84045, azimut 180) y año TMY. Quedaron dos
  artefactos reales en `tests/fixtures/legacy/mvp/`: `g_2019_8760.csv` (8 760 filas, 20 columnas
  nombradas) y `PE_2019_8760.csv` (8 760 filas, 12 columnas), con manifiesto (`meta.json` con ambas corridas `f003` y `f003b`) y prueba
  `backend/tests/test_capture_mvp.py`. Sus artefactos S1–S4 ya son reproducibles; denominador: 2 de 5 fronteras en disco (S1–S4); S0/S5/S6 no
  capturadas; 0 comparadas contra motor. F0-003 no está completo.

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

**F2-002 — Fixture del catálogo CEC** y después **F2-003 — Paridad del preset**. F2-001 (placa con orígenes preset, manual y catálogo) está en auditoría por Codex astra. F1-004 queda implementada y ejecutable, sin `xfail`, con 277 pruebas; la Fase A queda cerrada. F2-001 suma 3 orígenes y 9 pruebas propias; la suite completa cuenta 278 pruebas aprobadas y 16 omitidas. F0-004 queda cerrada con el resultado aportado por Edgar: `2 manifiestos validados · 0 rechazados · 1 passed`. F0-003 conserva su alcance parcial: artefactos S1–S4 reproducibles, faltan S0, S5 y S6 (callbacks de Curva IV) y la comparación contra el motor.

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
