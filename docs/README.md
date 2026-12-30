---
title: Mapa de documentación de SUNERGY
role: Localizar la fuente responsable de cada pregunta
retrieve_when: Al iniciar una tarea sin una ruta clara o mantener un documento
read_scope: La fila pertinente y la evidencia que cita
authority: Índice de consulta. Cada documento enlazado conserva su ámbito.
verify: Comprobar el criterio, la implementación y la evidencia para el caso concreto
---

# Mapa de documentación de SUNERGY

Busca la pregunta o el ID de tu tarea. Abre la sección correspondiente y
comprueba su fuente. Si vas a modificar el proyecto, consulta las
[reglas de colaboración](../AGENTS.md). Para ejecutarlo, usa el
[README](../README.md#arranque-reproducible-de-temixco).

## Trabajo actual

| Pregunta | Dónde se mantiene la respuesta |
|---|---|
| ¿Qué exige V1? | [Hoja de ruta](../ROADMAP.md). Busca el ID de tarea y su criterio de aceptación. |
| ¿Qué se ha comprobado y qué sigue pendiente? | [Tablero de hitos y próximas comparaciones](../KANBAN.md). |
| ¿Dónde se registra una tarea? | [Planes en curso](../plans/) según la [plantilla](../.agents/PLANS.md). Consulta [cuándo crear un plan](../AGENTS.md#protected-guidance-and-working-scope). |
| ¿Quién mantiene cada interfaz, configuración y artefacto? | [Arquitectura](architecture.md), [rutas](../config/paths.yaml) y [fuentes](../config/sources.yaml). |
| ¿Cómo se transforma una entrada en un resultado? | [Flujos](flowcharts.md) y [supuestos por operación](assumptions.md). Para D-02 del modelo, empieza en [IV-05](assumptions.md#iv-05--cec-translation-and-the-alpha-audit). |
| ¿Qué sustenta una afirmación científica? | [Evidencia y límites](evidence.md). Para D-02, consulta el [origen de los coeficientes y el ajuste](evidence.md#d-02-fit-and-source-evidence). |
| ¿Qué conecta las etapas S0–S8? | [Mapa interactivo](mapas/backend.html), [guía de consulta](mapas/README.md) y [ontología](mapas/ontologia.json). El [verificador](../scripts/backend_map.py) contrasta las referencias con sus fuentes. |

## Reproducción y pruebas

Estos documentos mantienen las comparaciones del motor actual. Siguen siendo
útiles mientras haya afirmaciones de compatibilidad que sustentar.

| Pregunta | Documento y comprobación |
|---|---|
| ¿Qué cubre cada etapa? | [Cobertura](legacy_backend_coverage.md#capability-to-implementation-coverage) vincula capacidades, implementación, pruebas y límites. |
| ¿Cómo demostrar paridad? | [Contrato de reproducción](reproduction.md), [tolerancias por magnitud](tolerancias.md) y [referencias congeladas](../tests/fixtures/README.md). |
| ¿Qué se aceptó y con qué alcance? | [Implicaciones y dictámenes fechados](implicaciones.md). Para la pantalla rige [F3-002](../ROADMAP.md#L317-L324). |
| ¿Qué control de la GIU corresponde a Dash? | [Mapa de controles](mapas/f3-002-controles-legacy.md). Conservar hasta resolver la comparación de pantalla y sus dependencias. |
| ¿Qué diferencias hay entre el texto y el código original? | [Discrepancias AST](mapas/discrepancias.md) y [grafo de llamadas](mapas/llamadas.json). Los ID D de este análisis son distintos de las [decisiones del modelo](legacy/10-decisiones-pendientes.md#resumen-para-decidir). El [verificador](../scripts/check_llamadas.py) depende de las fuentes originales. |

El [registro puntual](../tests/fixtures/legacy/capture_status.json) cubre IV_R,
Faiman y NOCT. Para una etapa anual o un callback, sigue su manifiesto desde
la ontología. Consulta la [comparación entre plataformas](evidence/iv_r_platform_comparison.json)
cuando cambie el entorno. Los [scripts de captura](../scripts/capture/) y las
[dependencias fijadas](../config/legacy-capture/requirements.txt) se usan para
capturas explícitas. El libro privado de 30 curvas y las credenciales de NREL
se suministran por separado. El MVP usa el TMY congelado.

## Referencia original y conservación

- [`docs/legacy/`](legacy/README.md) conserva la investigación del autor.
  Para una función, consulta el [índice](legacy/index.json). Para decidir qué
  puede archivarse después del MVP, usa el [inventario por capítulo](legacy/README.md#8-índice-de-documentos).
- [`legacy/`](../legacy/README.md) contiene solo el código y los archivos
  originales del [inventario sellado](evidence/legacy_inventory.json).
  [Retirar las fuentes](reproduction.md#source-retirement) requiere cerrar
  la paridad de V1 y una decisión posterior.
- Conserva la [síntesis suministrada](evidence/pv_physics_engine_evidence_summary_for_agent_research_equations_fixed.md)
  y su [procedencia](evidence/provenance.json) como fuente secundaria,
  incluso si se archiva la investigación.

## Historia y mantenimiento

Consulta los [planes cerrados](../plans/archive/) o las [auditorías](auditorias/)
solo para reconstruir una decisión. Las citas históricas usan las rutas y líneas
de su revisión. Para recuperar una ruta anterior a la consolidación usa
`git show ca50ad9:ruta`. El antiguo `PLAN.md` corresponde a la hoja de ruta.
Los nombres históricos de ramas se conservan.

Registra aquí cada documento mantenido con la pregunta que resuelve. Para
un dato nuevo, actualiza su fuente y enlázala desde los demás documentos.
Si el dato solo describe una tarea, consérvalo en el plan. Los borradores y
registros individuales quedan fuera del catálogo.

Las habilidades son opcionales. Al actualizar las cuatro fuentes de
[`skills-lock.json`](../skills-lock.json), verifica que las
[copias para Windows](../.claude/skills/) coincidan con los
[originales instalados](../.agents/skills/).
