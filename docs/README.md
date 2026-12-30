---
título: Mapa de documentación de SUNERGY
función: Índice general de documentos y referencias del repositorio
consultar_cuando: Al empezar una tarea o buscar quién mantiene un dato o contrato
alcance_de_lectura: Este índice y los documentos directamente relacionados con la pregunta
autoridad: Orienta la consulta de las fuentes, los contratos y las evidencias
verificar: Contrastar las afirmaciones con el documento responsable, el código o la captura citada
---

Para explorar el motor, abre el [mapa interactivo](mapas/backend.html) en el navegador.
La [guía de consulta](mapas/README.md) permite seguir una magnitud en la
[ontología S0–S8](mapas/ontologia.json) hasta su implementación y su prueba.
Para revisar `alpha_sc`, sigue [IV-05](assumptions.md#iv-05--cec-translation-and-the-alpha-audit)
desde los coeficientes de placa hasta la comparación reproducible.

# Mapa de documentación de SUNERGY

## Si eres un agente, empieza aquí

1. Lee [las reglas del repositorio](../AGENTS.md) y las instrucciones del encargo.
2. Consulta la [hoja de ruta de V1](../ROADMAP.md) y el [tablero](../KANBAN.md) para ubicar la fase, los criterios de salida y los bloqueos.
3. Usa la tabla de **Documentos del proyecto** para elegir el documento responsable. Para una capacidad de la GIU, empieza por el [capítulo pertinente de la investigación original](legacy-refactorizacion/README.md) y sigue su [auditoría de cobertura](legacy_backend_coverage.md).
4. Contrasta las afirmaciones que afecten al encargo con el código, los manifiestos o la evidencia original que cite ese documento. Para ejecutar el MVP y las comprobaciones, sigue el [README principal](../README.md).

Ningún documento nuevo se admite sin añadir a este índice su ruta y su propósito.

## Qué está probado y qué queda pendiente

| Alcance | Probado | Pendiente |
|---|---|---|
| **MVP Temixco** | **APTO** en el alcance documentado de un módulo, TMY a 60 min, Faiman y `PE` sin corrección. Reproducción acotada S0–S6, comparación offline de callbacks S8 y comprobación local de la UI nueva en Chromium. | S8 legacy cuenta con una referencia de callbacks obtenida por AST. La captura de su DOM queda fuera de esa evidencia y el criterio `S8 · Pantalla` sigue pendiente en la tabla de tolerancias. |
| **CEC de dos módulos** | Las [pruebas por posición](../frontend_dash/tests/test_flask_inprocess.py#L680-L790) cotejan cada módulo con su corrida individual. | Referencias independientes para PE de dos módulos en S4–S6 y callbacks S8. Las comparaciones de VE y CI también siguen abiertas. |
| **Ampliación S7** | El mapa registra el cableado opcional de mediciones, corrección M2/M2N y Bootstrap. | **Bajo prueba.** Comparación contra el libro real de 30 curvas y verificación del alcance ampliado. |
| **Ciencia y evaluación empírica** | La cobertura describe qué entradas, ramas y salidas se han ejecutado o comparado contra GIU. | La validez de ecuaciones, supuestos y resultados frente a mediciones se evalúa por separado. |

[Registro del MVP y comprobaciones de S8](implicaciones.md) ·
[Mapa de controles y brechas](mapas/f3-002-controles-legacy.md) ·
[Evidencia y procedencia científica](evidence.md).

## Documentos del proyecto

El inventario omite entornos, dependencias, cachés, archivos locales ignorados, las guías de subdirectorio y `CLAUDE.md`.

| Ruta | Para qué sirve | Quién lo lee | Estado |
|---|---|---|---|
| [`README.md`](../README.md) | Presenta SUNERGY y explica cómo ejecutar Temixco y las comprobaciones. | persona nueva | vigente |
| [`AGENTS.md`](../AGENTS.md) | Define las reglas de trabajo, los límites de edición y las comprobaciones por cambio. | agente | vigente |
| [`ROADMAP.md`](../ROADMAP.md) | Fija el alcance de V1, las fases y sus criterios de salida. En las auditorías históricas figura como `PLAN.md`. | agente | vigente |
| [`KANBAN.md`](../KANBAN.md) | Registra avance, evidencias por tarea y bloqueos. | agente | vigente |
| [`docs/README.md`](README.md) | Localiza la documentación, su público y su estado. | persona nueva | vigente |
| [`docs/agent-framework.md`](agent-framework.md) | Audita la recuperación de contexto y propone cómo coordinar agentes y consolidar instrucciones. Solo para revisión independiente. | revisor | propuesta |
| [`docs/architecture.md`](architecture.md) | Asigna responsabilidades a módulos, contratos, configuración y artefactos. | mantenedor | vigente |
| [`docs/assumptions.md`](assumptions.md) | Registra convenciones, unidades y decisiones de modelado por operación. | mantenedor | vigente |
| [`docs/evidence.md`](evidence.md) | Ubica las fuentes científicas y empíricas y delimita lo que sustentan. | auditor | vigente |
| [`docs/flowcharts.md`](flowcharts.md) | Traza cómo se transforman y transfieren los datos entre etapas. | mantenedor | vigente |
| [`docs/implicaciones.md`](implicaciones.md) | Registra el efecto de los defectos y la evidencia de las comprobaciones. | auditor | vigente |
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
| [`docs/auditorias/2026-12-29-agent-framework-agy.md`](auditorias/2026-12-29-agent-framework-agy.md) | Conserva el dictamen independiente de AGY (`REVISE`) sobre `docs/agent-framework.md`. | revisor | propuesta |
| [`docs/evidence/pv_physics_engine_evidence_summary_for_agent_research_equations_fixed.md`](evidence/pv_physics_engine_evidence_summary_for_agent_research_equations_fixed.md) | Preserva la síntesis secundaria suministrada sobre física fotovoltaica. | auditor | histórico |
| [`plans/INDEX.md`](../plans/INDEX.md) | Remite al plan y al tablero vigentes desde la carpeta de planes puntuales. | mantenedor | interno |
| [`plans/PLAN-capture-s5-s6.md`](../plans/PLAN-capture-s5-s6.md) | Registra el plan y los resultados de la captura S5–S6 de Temixco. | agente | histórico |
| [`plans/PLAN-pe-cross-platform-tolerance.md`](../plans/PLAN-pe-cross-platform-tolerance.md) | Registra el análisis multiplataforma de tolerancias de PE. | agente | histórico |
| [`legacy/README.md`](../legacy/README.md) | Identifica los archivos preservados de la aplicación original. | mantenedor | vigente |
| [`tests/fixtures/README.md`](../tests/fixtures/README.md) | Explica el uso y la selección de referencias de regresión. | auditor | vigente |
| [`tests/fixtures/legacy/thermal/README.md`](../tests/fixtures/legacy/thermal/README.md) | Describe la captura puntual de Faiman y NOCT. El estado actual de Sandia se consulta en [cobertura](legacy_backend_coverage.md). | auditor | histórico |

## Material de trabajo de los agentes

| Ruta | Para qué sirve | Quién lo lee | Estado |
|---|---|---|---|
| [`.agents/`](../.agents/) | Agrupa guías de planes de ejecución (`.agents/PLANS.md`), planes históricos y habilidades de agente. | agente | interno |
| [`.claude/skills/`](../.claude/skills/) | Reúne habilidades de herramientas (`ast-grep`, `marimo-notebook`, `marimo-pair`, `pydantic`). | agente | interno |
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
- Las notas de sesión se conservan fuera del repositorio por su carácter operativo. Las decisiones de proyecto se consultan en el plan, el tablero y los registros de evidencia.

## Estado actual

1. Dash es la interfaz activa y Next.js está congelado.
2. El dictamen local **APTO** cubre Temixco con un módulo, TMY a 60 min, Faiman y `PE` sin corrección.
3. S0–S6 tienen reproducción acotada al MVP. S8 cuenta con comparación de callbacks y una comprobación local de Dash en Chromium.
4. Siguen pendientes la paridad de dos módulos CEC, la ampliación de S7 con mediciones y la comparación del DOM de la GIU.
5. El cierre local está firmado solo para ese MVP. La paridad general, la auditoría cruzada y la evaluación científica y empírica tienen criterios propios y siguen abiertas.
