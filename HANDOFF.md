# HANDOFF — SUNERGY V1

**Fecha:** 2026-12-03 · **Rama:** `docs/legacy-refactorizacion` · **Punto de guardado:** Fase B (F2) cerrada

## Cómo retomar

```
Resume from HANDOFF.md
```

## Contexto en una frase

Se cerró la Fase B (24 tareas de capas) en una sesión por lotes con dos brazos en paralelo, sin tocar
`legacy/` ni la física, y quedan solo las tres tareas de cierre de la Fase C.

## Estado del repo

- Ruta: `/Users/edgar/desarrollo/SUNERGY` · rama `docs/legacy-refactorizacion`
- **Gate local en verde:** `634 passed, 17 skipped` · ruff check, ruff format --check y mypy limpios
- **7 commits locales desde `784f3d7`, sin push.** El `push` está bloqueado por el guard de delegación
  (`GIT_DESTRUCTIVE`), no por falta de permiso: hay que empujarlo desde la terminal del dueño.
- `legacy/` intacto (0 ficheros modificados).

## Qué está hecho

- **F2 implementada (24 de 24), cierre NO APTO por auditoría.** 85 de 100 puntos, 32 de 35 tareas.
- **Ocho tareas con comparación numérica contra captura:** F2-003, F2-004, F2-006, F2-008, F2-010, F2-013,
  F2-016 y F2-019. Codex astra dictaminó **12 APTO y 12 NO APTO**; su tabla completa y sus hallazgos están
  en `~/.hermes/relay/20261203-190503-192c/last_message.md` y resumidos en `KANBAN.md`.
- Módulos nuevos: `thermal.py` (reescrito), `electrical.py`, `measurements.py`, `iv.py`, `summary.py`,
  `correction.py`.
- Capturas nuevas con manifiesto: **S5** (tabla de extremos) y **S6** (PE y VE, tabla y figura), obtenidas
  por AST con las funciones congeladas del legacy, pvlib 0.15.0 y NREL-PySAM 7.1.1, sin arrancar Dash.
- Captura de **B-06** (`INSERT` del legacy) que demuestra que el legacy descarta las entradas manuales y
  devuelve siempre el preset de 250 W.
- Tolerancias nuevas derivadas y documentadas en `docs/tolerancias.md` (S2 POA `rtol=1e-13`; S4 `PE_`
  `rtol=1e-13` con peor caso medido 6,07e-16), marcadas `#to-review`.
- Defectos documentados en `docs/implicaciones.md`: B-01, B-02, B-03, B-04, B-05, B-06 (corregido),
  B-07, B-08 y B-09.

## Decisiones tomadas en esta sesión

1. **Reparto por forma, no por talla:** Neon solo donde hay que diseñar un contrato o un algoritmo
   (F2-012, F2-018, F2-023); Hydrogen high en todo lo demás, incluida una paridad de 5 puntos (F2-013).
   Resultado: 3 de 18 tareas en Neon, ninguna volvió roja a la primera.
2. **El libro de 30 curvas no se versiona.** Vive en `~/PycharmProjects/Proyecto_GIU/Edi_GIu/Uploaded_.xlsx`;
   el test lo lee de `SUNERGY_MEASUREMENTS_BOOK` y se salta con motivo declarado si no está. Ni el fichero
   ni sus valores entran al repo.
3. **El libro es entrada, no oráculo.** En Fase 1 el juez es la salida del legacy; comparar contra las
   curvas medidas es Fase 2.
4. **Las capturas que no se pueden hacer se declaran.** La rama CI de S6 sigue bloqueada por datos
   medidos; no se fabricó ningún valor.

## Siguiente paso exacto

**Corregir los cuatro defectos estructurales que bloquean el cierre**, en este orden:

1. `plate.py:383` — el resolvedor CEC rechaza el catálogo real: de 20 538 filas, ninguna tiene un valor
   bruto de `Technology` admitido por `CellType`. Normalizar la tabla de tecnologías, no relajar el filtro.
2. `measurements.py:718` — R-04 devuelve `passed=True` con `module_identity_checked=False` en la vía por
   defecto. La identidad placa-libro debe comprobarse por defecto o el consumidor debe declararla opcional
   de forma explícita.
3. `correction.py:2430` — `Simu_Med` reinicia el generador en la rama simulada: diferencia medida
   **0,00637429 V** en `V3` frente a la secuencia legacy.
4. `physics.py:16` — la simulación general devuelve 501 con una petición válida; además B-09 se corrige
   cuando el plan pide reproducirlo.

Después: `PE_table` y la captura S6 no traen parámetros de ajuste (0/6) ni De Soto (0/25), así que F2-019 no
puede certificar esas comparaciones; hace falta ampliar la captura o declarar la exclusión en el plan.

## Bloqueos conocidos

- **Push:** bloqueado por el guard para Hermes en todos los modos. Los commits están en local.
- **Rama CI de S6:** sin capturar; exige irradiancia y temperatura medidas que la GUI no trae por defecto.
- **`Libro1.xlsx` y el libro de 30 curvas:** locales, nunca versionados. `Libro1.xlsx` está dentro de
  `tests/fixtures/legacy/cec/` pero ignorado por git; el libro de medidas se queda fuera del repo.
- **16 pruebas de IV_R** se saltan en Darwin arm64 por falta de referencia capturada en esa plataforma.
- **F0-003** sigue parcial por diseño: S1–S4 capturadas entonces; S5 y S6 quedaron capturadas ahora.

## Evidencia

- `docs/implicaciones.md` — defectos con doble cita.
- `docs/tolerancias.md` — tolerancias derivadas con peor caso medido.
- `tests/fixtures/legacy/{s0,s5,s6}/meta.json` — provenance de cada captura.
- `plans/PLAN-capture-s5-s6.md` — plan de la captura que se atascó y cómo se desbloqueó.
- Dictámenes del plan: `docs/auditorias/2026-12-02-plan-agy.md`, `docs/auditorias/2026-12-02-plan-codex.md`

## Cómo hablarle al dueño (obligatorio)

Edgar es ingeniero en energía, no programador. En cada reporte:

1. **Para qué** en dos líneas, y dónde encaja en el proyecto.
2. **Mapa visual**: lista jerárquica o diagrama de texto, nunca un muro de prosa.
3. **Analogía de ingeniería** cuando haya un concepto abstracto.
4. **Fundamentos sin jerga**: explicar el término antes de usarlo.
5. **Top-down**: la conclusión primero, el detalle después.

Prohibido: asumir que entiende un término, hablar en jerga sin traducir, o entregar un volcado técnico
sin explicación. Si algo no consta, se dice «no consta», no se rellena con memoria.
