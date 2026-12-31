---
title: Tablero de SUNERGY V1
role: Registro de hitos tras la integración, dictámenes y bloqueos por caso
retrieve_when: Al elegir el próximo caso o comprobar el alcance de un cierre
read_scope: Dictamen vigente y filas de la etapa afectada
authority: Conserva resultados y revisiones. ROADMAP.md fija los criterios de aceptación.
verify: Contrastar la rama y el caso con sus pruebas, manifiestos y tolerancias
---

# KANBAN — SUNERGY V1

**APTO solo para el MVP de Temixco** · un módulo, TMY de 60 min, Faiman y `PE` sin corrección.
El [dictamen cruzado F2 del 2026-12-10](docs/implicaciones.md#L111-L117) cubre S0–S6 de ese caso.
El [cierre local F3-003](docs/implicaciones.md#L135-L149) incluye la comparación de callbacks de la GIU y una comprobación de Dash en Chromium. La [paridad de pantalla](ROADMAP.md#L317-L324) sigue pendiente del DOM de la GIU. Siguen abiertos el cierre cruzado de F3, la paridad general y la evaluación científica y empírica.

[Hoja de ruta y criterios](ROADMAP.md#L310-L368) · [Arquitectura](docs/architecture.md) · [Cobertura](docs/legacy_backend_coverage.md) · [Índice científico S0–S8](docs/mapas/ontologia.json)

## Próximas comparaciones

Orden propuesto para V1. Cada rama requiere revisión independiente o exclusión explícita según la [hoja de ruta](ROADMAP.md#cierre-de-fase).

| Caso | Evidencia disponible | Qué falta |
|---|---|---|
| 1 · CEC · dos módulos · `PE` | [Cada posición frente a su corrida individual](frontend_dash/tests/test_flask_inprocess.py#L680-L790) y [comparación S4–S6 con rutinas originales](docs/reproduction.md#two-module-comparison) | Con el mismo clima y Faiman, comparar placa, resumen, curva y rótulos de dos módulos distintos con capturas independientes de la GIU para S4–S6 y callbacks S8. Descartar cruces de posición (B-02). |
| 2 · Variantes fuera del MVP | Hay [salidas de VE](tests/fixtures/legacy/s6/meta.json) y pruebas de ejecución de otras ramas | Variar por separado selectores Sandia, NOCT, orientación y años SY (individuales o múltiples). Conservar valores intermedios y coeficientes por rama. Contrastar fallos, filtros y rejillas VE. |
| 3 · `CI` y S7 | [Ensayos con libros sintéticos](frontend_dash/tests/test_adapter.py#L711-L811) | Obtener el libro privado de 30 curvas, acreditar módulo (R-04) y sensor, conservar el estado del generador aleatorio y el orden de extracción por origen y contrastar normalización, M2/M2N y curvas representativas con la GIU. |
| 4 · S8 · pantalla | [Siete salidas de callbacks](tests/fixtures/legacy/s8/meta.json) y [comparación sin red](frontend_dash/tests/test_s8_parity.py#L1-L31) | Quedan pendientes el DOM de la GIU y el [criterio de pantalla](docs/tolerancias.md#L105). Chromium se usó sobre la interfaz nueva. |

## D-02 y revisiones pendientes

**Sin puntos V1.** La [prueba de la decisión de modelo D-02](backend/tests/test_cec_iv.py) separa
el efecto de las unidades y el de `Adjust`. [IV-05](docs/assumptions.md#iv-05--cec-translation-and-the-alpha-audit)
define `cec-sam-v1` para comparación en Python. Se corrigieron los metadatos
de IV_sim y la etiqueta de la curva de referencia en Dash. V1 conserva
sus cálculos. Consulta la [ruta `alpha`](docs/mapas/README.md) para seguirlos.

| Pendiente | Evidencia para decidir |
|---|---|
| 1 · Identificar la placa | Confirmar con el autor el ejemplar, la revisión de la ficha y el origen de los [tres coeficientes discrepantes](docs/evidence.md#d-02-fit-and-source-evidence). Mantener el preset original. |
| 2 · Evaluar el ajuste | Evaluar [IV-06](docs/assumptions.md#iv-06--constrained-stc-fit) frente al +2,01 % de IV-05 en Isc. Acordar límites por magnitud y contrastar las cinco salidas, incluidas Imp y Vmp, con mediciones independientes antes de adoptar un ajuste. |
| 3 · Aclarar temperaturas | Separar NOCT y la temperatura eléctrica nominal (IN-02). Revisar el divisor a 70 °C de M2N y la referencia opcional de S7 fuera de 25 °C (EV-01). |
| 4 · Vincular las mediciones | La [prueba con dos libros](backend/tests/test_application_pipeline.py#L1025-L1061) confirma el rechazo de identidades cruzadas en S7 estricto. Definir si CI2 y S7 deben aceptar libros distintos en una misma corrida. Exigir trazabilidad por ejemplar y reservar mediciones independientes para validar. |

## Registro de tareas

Se conservan las casillas y marcas del tablero de `272d49d`. Las notas de cada fila distinguen la ejecución observada de la aceptación formal. Las 35 tareas valen 100 puntos. El recuento de marcas por separado da **I 88 · E 88 · P 35** puntos. Las 28 casillas de seguimiento marcadas suman 77 puntos. Ninguna de estas cifras mide la validez física.

- **I** · Implementado conforme al contrato.
- **E** · Ejecutable hasta el consumidor con una configuración válida, según [las reglas de la hoja de ruta](ROADMAP.md#L45-L49).
- **P** · Paridad de la salida especificada contra una captura con manifiesto y dentro de la tolerancia por magnitud. En las tareas de infraestructura se conserva la marca del control estructural registrado.

Para asignaciones y revisiones en curso, usa el [hilo de la tarea](AGENTS.md#coordination-and-authority).

### F0 · Capturas y manifiestos · 12 puntos

- [x] **F0-001** (4) · `[I][E][P]` — [TMY congelado](tests/fixtures/legacy/tmy/raw/meta.json) · [integridad sin red](backend/tests/test_capture_integrity.py)
      · `tests/fixtures/legacy/tmy/raw/`, `config/sources.yaml`
- [x] **F0-002** (3) · `[I][E][P]` — Ejecución aislada por corrida
      · `scripts/capture/capture_mvp.py` · dos corridas independientes con hashes idénticos por archivo
- [ ] **F0-003** (3) · `[I][E][ ]` — Captura de las siete fronteras
      · `scripts/capture/capture_mvp.py`
      · `estructural` · [captura parcial S1–S4](tests/fixtures/legacy/mvp/meta.json) de `g_` y `PE_`. [S0](tests/fixtures/legacy/s0/meta.json), [S5](tests/fixtures/legacy/s5/meta.json), [S6](tests/fixtures/legacy/s6/meta.json) y [callbacks S8](tests/fixtures/legacy/s8/meta.json) tienen registros separados. Véanse las [comparaciones por etapa](backend/tests/parity/).

  > #to-review — F0-003 ya cuenta con referencias fuera del paquete inicial. La captura de callbacks no acredita el DOM de la GIU ni completa por sí sola la tarea.

- [x] **F0-004** (2) · `[I][E][P]` — [Conformidad](backend/tests/test_manifest_conformance.py#L32-L52) de los `meta.json` de `tests/fixtures/legacy/` · 6 capturas y 2 recursos en este corte
      · `backend/tests/test_manifest_conformance.py`

### F1 · Fundamentos · 8 puntos

- [ ] **F1-001** (2) · `[I][E][P]` — Grafo estático de `legacy/` · 609 nodos, 4 069 aristas y 9 raíces del MVP
      · `docs/mapas/llamadas.json`, `scripts/check_llamadas.py`
- [ ] **F1-002** (1) · `[I][E][ ]` — [16 discrepancias demostradas y 5 dudas](docs/mapas/discrepancias.md)
      · `docs/mapas/discrepancias.md`
- [ ] **F1-003** (4) · `[I][E][P]` — [Contratos reconciliados](backend/src/sunergy/contracts.py) · `Placa`, `WeatherSeries`, `AnnualSeries` y `MeasurementBook` conviven con los previos · APTO codex astra
      · `backend/src/sunergy/contracts.py`
- [ ] **F1-004** (1) · `[I][E][ ]` — [Validación en frontera](backend/tests/contracts/) · auditoría pendiente en el registro de cierre
      · `backend/tests/contracts/`

### F2 · Capas · 65 puntos

Las 24 tareas tienen I y E. Ocho tienen P para la comprobación indicada. Se conserva la decisión del 2026-12-03 de [devolver una serie nueva](backend/src/sunergy/poa.py#L133-L198) sin mutar la entrada y [usar la POA global como irradiancia efectiva](backend/src/sunergy/electrical.py#L638-L653) del cálculo eléctrico.

- [x] **F2-001** (2) · `[I][E][ ]` — [Placa predefinida, manual o CEC](backend/tests/test_plate.py#L251-L300) · uno y dos módulos
- [x] **F2-002** (1) · `[I][E][ ]` — [Catálogo CEC](tests/fixtures/legacy/cec/meta.json) · 20 538 filas · [20 335 admitidas y 203 rechazadas](frontend_dash/tests/test_adapter.py#L171-L193). El libro original sigue fuera del repositorio.
- [x] **F2-003** (1) · `[I][E][P]` — [14 campos del panel](backend/tests/parity/test_preset_parity.py#L10-L20) · 11 de placa, 2 de Faiman y NOCT. El [diccionario C-06](backend/src/sunergy/plate.py#L556-L575) tiene otras tres constantes además de los 11 campos.
- [x] **F2-004** (1) · `[I][E][P]` — [B-06 capturado y corregido](backend/tests/parity/test_insert_b06_parity.py#L143-L200) · el preset conserva sus valores. El modo manual respeta las entradas que la GIU sustituía por el módulo de 250 W.
- [x] **F2-005** (3) · `[I][E][ ]` — TMY 60 min · [SY por CSV](backend/src/sunergy/weather.py#L479-L493) 60/30/15/5 min · [SY por NSRDB](backend/src/sunergy/nsrdb.py#L217-L229) 60/30 min
- [x] **F2-006** (4) · `[I][E][P]` — [Clima TMY](backend/tests/parity/test_weather_columns_parity.py#L1-L5) · 9 variables meteorológicas, 5 campos de calendario e índice temporal en 8 760 filas
- [x] **F2-007** (2) · `[I][E][ ]` — POA sin mutación · orientación automática y explícita
- [x] **F2-008** (3) · `[I][E][P]` — [POA del MVP](backend/tests/parity/test_poa_parity.py#L236-L267) · 5 columnas `Poa_*` × 8 760 filas
- [x] **F2-009** (3) · `[I][E][ ]` — Faiman, Sandia y NOCT por tabla con parámetros de la petición
- [x] **F2-010** (2) · `[I][E][P]` — [Faiman y `g_` completo](backend/tests/parity/test_faiman_g_parity.py#L1-L20) · 20 columnas e índice temporal
- [x] **F2-011** (1) · `[I][E][ ]` — [Sandia y NOCT ejecutables](backend/tests/test_thermal_models_executable.py) · paridad anual pendiente
- [x] **F2-012** (7) · `[I][E][ ]` — [Serie anual](backend/tests/test_electrical.py#L370-L400) · siete combinaciones de Faiman, Sandia y NOCT con uno y dos módulos
- [x] **F2-013** (5) · `[I][E][P]` — [Paridad de `PE_` con Faiman](backend/tests/parity/test_pe_parity.py#L1-L25) · 8 760 filas × 11 columnas e índice temporal · tolerancias por magnitud
- [x] **F2-014** (3) · `[I][E][ ]` — [B-01/02/03/08 caracterizados](docs/implicaciones.md#L47-L77) · la inspección y las pruebas aisladas no acreditan paridad de cada rama
- [x] **F2-015** (3) · `[I][E][ ]` — [Extremos y casos de curva](backend/tests/test_summary.py#L329) · tabla construida una vez y filtrada por modelo activo
- [x] **F2-016** (2) · `[I][E][P]` — [S5](backend/tests/parity/test_summary_parity.py#L1-L32) · 100 campos de `resume_df` y `resume_IV`, incluidos orden y rótulos heredados
- [x] **F2-017** (1) · `[I][E][ ]` — [B-04/05/07 caracterizados](docs/implicaciones.md#L87-L109) · [se conservan B-04 y B-05](backend/tests/test_summary.py#L478-L496)
- [x] **F2-018** (7) · `[I][E][ ]` — [Curvas](backend/src/sunergy/application.py#L483-L585) · PE desde S5, VE con rejilla y gamma, CI con mediciones y sin corrección
- [x] **F2-019** (2) · `[I][E][P]` — [PE de un módulo](backend/tests/parity/test_pe_curve_parity.py#L14-L41) · 5 curvas × 100 pares, máximos de potencia, rejilla y tabla

  > #to-review — F2-019 antes daba por comparados el ajuste y los parámetros De Soto. La captura PE de S6 no los contiene y [Fase I los excluye](ROADMAP.md#L331-L345). El replay puntual de `IV_R` tiene [otro alcance](docs/reproduction.md).

- [x] **F2-020** (2) · `[I][E][ ]` — [VE y CI sin corrección](backend/tests/test_iv_executable.py#L472-L622) ejecutables con entradas adecuadas · paridad pendiente. [La simulación HTTP general sigue en 501](backend/tests/test_simulation.py#L223).
- [x] **F2-021** (3) · `[I][E][ ]` — [Lectura de `Info` por nombre y validación de identidad](backend/tests/test_measurements.py#L342-L685) · R-03/R-04. La confirmación del usuario se distingue de la identidad verificada.
- [x] **F2-022** (2) · `[I][E][ ]` — [`IV_sim` y `Tmod` por `Voc`](backend/tests/test_iv_chain.py) · lecturas de sensores, temperatura derivada y corrección
- [x] **F2-023** (3) · `[I][E][ ]` — [Corrección M2 y M2N](backend/src/sunergy/correction.py#L2452) · `Rs_e`, barrido de `k`, coeficientes y mínimos · `Medidos`, `Simulados`, `Simu_Med`
- [x] **F2-024** (2) · `[I][E][ ]` — Bootstrap y `Comprobacion` · 3 000 × 12 con media recortada al 5 % · n=30, df=29, ±3 % · [continuidad de MT19937 en `Simu_Med`](backend/tests/test_bootstrap.py#L469)

La [regla 7](ROADMAP.md#L52-L57) distingue la [compatibilidad de los rótulos en S5](ROADMAP.md#L264-L265) de la [caracterización del fallo de CI2](backend/tests/test_iv_executable.py#L581-L620). Las marcas conservan el alcance de cada comparación.

### F3 · Integración y cierre · 15 puntos

- [ ] **F3-001** (5) · `[ ][ ][ ]` — Caso de uso extremo a extremo
      · [`run_pipeline`](backend/src/sunergy/application.py#L646-L796) disponible en memoria. [Temixco S0–S6](backend/tests/test_application_pipeline.py#L317) y [S7 opcional con datos sintéticos](backend/tests/test_application_pipeline.py#L624) tienen pruebas sin red. Cierre general pendiente.
- [ ] **F3-002** (7) · `[ ][ ][ ]` — Pantalla Dash
      · [`frontend_dash/`](frontend_dash/adapter.py#L1715-L1747) activo, `frontend/` congelado. La [excepción del 2026-12-10 autorizada por Edgar](ROADMAP.md#L317-L324) permitió iniciar Dash y mantuvo los requisitos para E y P.
- [x] **F3-003** (3) · `[I][E][ ]` — APTO local solo para el MVP · Codex `20261210-153504-7878` · Chromium 8051. El dictamen local se registró sin publicación en GitHub ni cierre de la auditoría cruzada.

## Dictámenes y antecedentes

- **Fases 0 y A.** Se conservan los cierres registrados. Edgar acreditó F0-004 con 2 manifiestos validados, 0 rechazados y una prueba superada en aquel corte. F0-003 seguía parcial y F1-004 tenía 277 pruebas sin `xfail`, con auditoría pendiente.
- **F2, 2026-12-03.** Codex astra dictaminó 12 APTO y 12 NO APTO. El registro de 634 pruebas superadas y 17 omitidas correspondía al entorno de entonces. Los cambios posteriores abordaron CEC y R-04 en `a46c6bc` y el reinicio de `Simu_Med` en `2fea6ee`. El 501 del simulador general sigue deliberadamente fuera del caso reproducido.
- **F2, 2026-12-10.** El dictamen `20261210-114202-d775` y la comprobación Linux `20261210-113516-0226` respaldan el [alcance acotado](docs/implicaciones.md#L111-L117). Las [tolerancias](docs/tolerancias.md#L260-L289) conservan las aprobaciones previas del 2 y 3 de diciembre y la firma de Edgar del día 10 solo para tres magnitudes de S5.
- **Mediciones.** La revisión `20261210-160225-f53a` registró el libro local sin identidad de módulo. La [prueba de lectura](backend/tests/test_measurements.py#L281-L340) consulta `SUNERGY_MEASUREMENTS_BOOK`. La [prueba de corrección](backend/tests/test_correction.py#L744-L790) exige además identidad verificada. Sigue pendiente el contraste con las 30 curvas.
- **Plataformas.** Los cuatro manifiestos puntuales de `IV_R` se reparten entre Windows y Linux x86-64. En Darwin arm64, [la prueba simula la omisión por falta de referencia](backend/tests/test_model.py#L235-L278). El replay térmico puntual cubre Faiman y NOCT.

<details>
<summary>Antecedentes operativos fuera de los 100 puntos</summary>

**Asignaciones históricas.** Estas anotaciones proceden de las filas originales. No acreditan revisión ni asignan trabajo futuro.

| Tarea | Anotación original |
|---|---|
| F0-001 | `infra` codex sol · audita agy hydrogen-high |
| F0-002 | `infra` sol · audita agy |
| F0-003 | `infra` sol · audita agy · `estructural` · AGY arch + Hermes al panel |
| F0-004 | `mech` luna · audita agy |
| F1-001 | `mech` luna · audita agy |
| F1-002 | `mech` luna · audita agy |
| F1-003 | `arch` agy neon-high · audita codex astra |
| F1-004 | `arch` neon-high · audita astra |
| F3-001 | `arch` neon-high · audita astra |
| F3-002 | `build-agy` hydrogen-high · audita astra |

El punto de partida fue `0071d3b`. El primer ensayo TMY sin red pasó con un caso ejecutado y ninguno omitido. Las corridas aisladas `f003` y `f003b` conservaron los cuatro hashes de los dos CSV de cada corrida. AGY arch y Hermes usaron el [caso Temixco](ROADMAP.md#L110-L127) con inclinación igual a la latitud y azimut de 180°. [Prueba de integridad de los CSV](backend/tests/test_capture_mvp.py).

Los preparativos originales incluían revisar el inyector de `00_Meta/`, registrar decisiones en el vault, diagnosticar ARM64, proponer tolerancias, seleccionar el MVP e inventariar entradas y credenciales. Se conservan como antecedentes sin atribuirles un cierre.

</details>

Para actualizar cifras, declarar entorno, casos ejecutados y omisiones según la [guía de verificación](README.md#tests-y-comprobaciones).
