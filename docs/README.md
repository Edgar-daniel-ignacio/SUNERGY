---
title: Mapa de documentación de SUNERGY
role: Índice general de documentos y referencias del repositorio
retrieve_when: Cuando no esté claro qué documento mantiene una decisión o un contrato
read_scope: Este índice y los documentos directamente relacionados con la pregunta
authority: Orienta la consulta de las fuentes, los contratos y las evidencias
verify: Contrastar las afirmaciones con el documento responsable, el código o la captura citada
---

# Mapa de documentación de SUNERGY

Empieza por la [guía del proyecto](../AGENTS.md#context-routing). Si ya tienes
un ID, abre su criterio o el documento responsable y comprueba la evidencia
citada. Para investigar una capacidad original, consulta el [capítulo de la GIU](legacy-refactorizacion/README.md)
y su [auditoría de cobertura](legacy_backend_coverage.md).

Para explorar el motor, abre el [mapa interactivo](mapas/backend.html).
La [guía de consulta](mapas/README.md) enlaza cada magnitud con sus fuentes,
su implementación y sus pruebas. Para la decisión de modelo D-02, sigue
[IV-05](assumptions.md#iv-05--cec-translation-and-the-alpha-audit) y la
[evidencia del ajuste](evidence.md#d-02-fit-and-source-evidence).

Registra aquí la ruta y el propósito de los documentos que se mantienen.
Los planes de tarea y los borradores temporales quedan fuera de ese requisito.

## Documentos del proyecto

El inventario omite entornos, dependencias, cachés, archivos locales ignorados, las guías de subdirectorio y `CLAUDE.md`.

| Ruta | Para qué sirve | Quién lo lee | Estado |
|---|---|---|---|
| [`README.md`](../README.md) | Presenta SUNERGY y explica cómo ejecutar Temixco y las comprobaciones. | persona nueva | vigente |
| [`AGENTS.md`](../AGENTS.md) | Define las reglas de trabajo, los límites de edición y las comprobaciones por cambio. | agente | vigente |
| [`ROADMAP.md`](../ROADMAP.md) | Fija el alcance de V1, las fases y sus criterios de salida. En las auditorías históricas figura como `PLAN.md`. | agente | vigente |
| [`KANBAN.md`](../KANBAN.md) | Registra los hitos, las marcas por tarea, el alcance de cada dictamen y las comparaciones pendientes. | agente | vigente |
| [`docs/README.md`](README.md) | Localiza la documentación, su público y su estado. | persona nueva | vigente |
| [`docs/architecture.md`](architecture.md) | Asigna responsabilidades a módulos, contratos, configuración y artefactos. | mantenedor | vigente |
| [`docs/assumptions.md`](assumptions.md) | Registra convenciones, unidades y decisiones de modelado por operación. | mantenedor | vigente |
| [`docs/evidence.md`](evidence.md) | Ubica las fuentes científicas y empíricas y delimita lo que sustentan. | auditor | vigente |
| [`docs/flowcharts.md`](flowcharts.md) | Traza cómo se transforman y transfieren los datos entre etapas. | mantenedor | vigente |
| [`docs/implicaciones.md`](implicaciones.md) | Conserva los efectos y dictámenes de cada revisión. Para el requisito vigente del DOM de S8, consultar F3-002 en la hoja de ruta. | auditor | vigente |
| [`docs/legacy_backend_coverage.md`](legacy_backend_coverage.md) | Contrasta la investigación original con el código y delimita la cobertura del motor. | auditor | vigente |
| [`docs/reproduction.md`](reproduction.md) | Define qué debe conservar una reproducción y cómo demostrarlo con capturas independientes. | auditor | vigente |
| [`docs/tolerancias.md`](tolerancias.md) | Registra los umbrales de comparación por salida y su justificación. | auditor | vigente |
| [`docs/mapas/README.md`](mapas/README.md) | Explica cómo leer, consultar y regenerar el mapa del backend. | mantenedor | vigente |
| [`docs/mapas/backend.html`](mapas/backend.html) | Muestra las rutas de cálculo, sus entradas, resultados y fuentes en Archify. | persona nueva | vigente |
| [`docs/mapas/ontologia.json`](mapas/ontologia.json) | Relaciona etapas, magnitudes, unidades, ramas, propietarios y pruebas del backend. | agente | vigente |
| [`scripts/backend_map.py`](../scripts/backend_map.py) | Comprueba referencias, consulta el índice y prepara la entrada de Archify. | mantenedor | vigente |
| [`docs/mapas/discrepancias.md`](mapas/discrepancias.md) | Localiza diferencias entre la documentación original y el análisis AST del código. | auditor | vigente |
| [`docs/mapas/f3-002-controles-legacy.md`](mapas/f3-002-controles-legacy.md) | Ubica cada control de la GIU por etapa y su equivalente en Dash o Python. | mantenedor | vigente |
| [`docs/mapas/llamadas.json`](mapas/llamadas.json) | Registra el grafo estático de llamadas AST de los archivos Python de `legacy/`. | auditor | vigente |
| [`docs/auditorias/2026-12-02-plan-agy.md`](auditorias/2026-12-02-plan-agy.md) | Conserva el dictamen de AGY sobre el plan del 2 de diciembre de 2026. | auditor | histórico |
| [`docs/auditorias/2026-12-02-plan-codex.md`](auditorias/2026-12-02-plan-codex.md) | Conserva el dictamen de Codex sobre el plan del 2 de diciembre de 2026. | auditor | histórico |
| [`docs/auditorias/2026-12-29-agent-framework-agy.md`](auditorias/2026-12-29-agent-framework-agy.md) | Conserva el dictamen independiente de AGY (`REVISE`) sobre la propuesta de colaboración. | revisor | histórico |
| [`docs/evidence/pv_physics_engine_evidence_summary_for_agent_research_equations_fixed.md`](evidence/pv_physics_engine_evidence_summary_for_agent_research_equations_fixed.md) | Preserva la síntesis secundaria suministrada sobre física fotovoltaica. | auditor | histórico |
| [`plans/PLAN-capture-s5-s6.md`](../plans/PLAN-capture-s5-s6.md) | Registra el plan y los resultados de la captura S5–S6 de Temixco. | agente | histórico |
| [`plans/PLAN-pe-cross-platform-tolerance.md`](../plans/PLAN-pe-cross-platform-tolerance.md) | Registra el análisis multiplataforma de tolerancias de PE. | agente | histórico |
| [`legacy/README.md`](../legacy/README.md) | Identifica los archivos preservados de la aplicación original. | mantenedor | vigente |
| [`tests/fixtures/README.md`](../tests/fixtures/README.md) | Explica el uso y la selección de referencias de regresión. | auditor | vigente |
| [`tests/fixtures/legacy/thermal/README.md`](../tests/fixtures/legacy/thermal/README.md) | Describe la captura puntual de Faiman y NOCT. El estado actual de Sandia se consulta en [cobertura](legacy_backend_coverage.md). | auditor | histórico |

## Material de trabajo de los agentes

| Ruta | Para qué sirve | Quién lo lee | Estado |
|---|---|---|---|
| [`plans/`](../plans/) | Único destino de nuevos planes de ejecución. La [plantilla](../.agents/PLANS.md) incluye trabajo sin puntos V1. | agente | interno |
| [`.agents/plans/`](../.agents/plans/) | Conserva los registros 001–010 para consultas históricas. | mantenedor | histórico |
| [`.claude/skills/`](../.claude/skills/) | Conserva las copias para Windows de las cuatro habilidades de [skills-lock.json](../skills-lock.json). Al actualizarlas, comparar sus bytes con las de [`.agents/skills/`](../.agents/skills/). | agente | interno |
| [`docs/legacy-refactorizacion/`](legacy-refactorizacion/README.md) | Conserva la investigación original de la GIU: 12 capítulos, índice y diagramas; enlaza a su README. | auditor | histórico |

## Artefactos de referencia

- [`tests/fixtures/legacy`](../tests/fixtures/legacy/) reúne entradas, salidas y manifiestos. El [registro puntual](../tests/fixtures/legacy/capture_status.json) cubre IV_R, Faiman y NOCT. Consulta los `meta.json` separados desde la [ontología](mapas/ontologia.json) para la cadena anual y los callbacks.
- [`config/`](../config/) declara las [rutas de artefactos](../config/paths.yaml), las [fuentes](../config/sources.yaml) y las [dependencias fijadas para las capturas originales](../config/legacy-capture/requirements.txt).
- [`scripts/capture/`](../scripts/capture/) y los ejecutores [I–V](../scripts/capture_legacy_iv.py), [térmico](../scripts/capture_legacy_thermal.py) y [placa manual](../scripts/capture_legacy_s0_insert.py) obtienen referencias del sistema original. Los manifiestos identifican los insumos y el alcance de cada ejecución.
- El [índice de funciones y estados](legacy-refactorizacion/index.json) y los [diagramas originales](legacy-refactorizacion/diagrams/) permiten seguir los identificadores y flujos de la investigación.
- La [procedencia de la síntesis](evidence/provenance.json) y el [inventario de fuentes originales](evidence/legacy_inventory.json) fijan las identidades y huellas de los materiales preservados. La [comparación I–V por plataforma](evidence/iv_r_platform_comparison.json) registra las diferencias observadas entre capturas de Windows y Linux.

## Qué no está en el repositorio y por qué

- El libro privado de 30 curvas medidas se suministra por separado para preservar la confidencialidad de las mediciones.
- Las credenciales NREL permanecen en el entorno del servidor para proteger el acceso. El TMY congelado permite ejecutar el MVP sin ellas.
- Las notas de sesión quedan fuera del repositorio. Las decisiones se documentan en la hoja de ruta y en los registros de evidencia.
