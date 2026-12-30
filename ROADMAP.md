---
title: Hoja de ruta de SUNERGY V1
role: Alcance de la versión, fases, dependencias y criterios de aceptación
retrieve_when: Al decidir qué se entrega en V1 o qué evidencia exige una tarea
read_scope: Caso, fase, tarea y excepciones aplicables
authority: Define los criterios de V1. KANBAN.md registra el avance y .agents/PLANS.md guía los planes de ejecución.
verify: Contrastar el ID con el tablero, las pruebas, las capturas y los dictámenes correspondientes
---

# SUNERGY V1 — Hoja de ruta y criterios de aceptación

**Objetivo.** Reconstruir el software con código sano, con todas las capacidades del legacy cableadas
desde la primera pasada, y demostrar que reproduce los números del legacy con las mismas entradas.

**Qué manda.** Las **salidas** del legacy son el juez. Su **código** es guía: se lee para saber cómo se
hizo y dónde están las trampas, y se documenta como defecto cuando contradice a la salida.

**Qué no se hace aquí.** No se corrige física ni matemática. Eso es la Parte II.

**Interfaz.** Dash + Plotly son la interfaz activa de esta etapa y viven en la carpeta nueva `frontend_dash/`.
`frontend/` (Next.js) queda congelado e intacto. El motor científico **no puede importar** `dash` ni `plotly`;
se verifica con comando.

---

## Lecturas obligatorias

| Fichero | Qué resuelve |
|---|---|
| [`docs/legacy-refactorizacion/01-el-sistema-en-una-pagina.md`](docs/legacy-refactorizacion/01-el-sistema-en-una-pagina.md) | Mapa holístico del sistema legacy: estados `S0`–`S8`, dependencias, requisitos de arranque y límites del análisis. |
| [`docs/legacy-refactorizacion/03-contratos.md`](docs/legacy-refactorizacion/03-contratos.md) | Contratos implícitos (`C-01` y siguientes) entre fronteras legacy: productores, consumidores, columnas y límites. |
| [`docs/legacy-refactorizacion/04-inventario.md`](docs/legacy-refactorizacion/04-inventario.md) | Inventario AST de las 109 funciones legacy (`F-001`…) por estado (`S0`–`S8`), fichero, líneas y contrato. |
| [`docs/legacy-refactorizacion/06-lo-que-esta-roto.md`](docs/legacy-refactorizacion/06-lo-que-esta-roto.md) | Trece hallazgos/defectos legacy (`B-01`–`B-13`), líneas, condiciones de fallo, efecto previsto y prioridad. |
| [`docs/legacy-refactorizacion/09-refactor-propuesto.md`](docs/legacy-refactorizacion/09-refactor-propuesto.md) | Propuesta histórica de diseño por estado (`S0`–`S8`), cinco reglas estructurales y alcance (su regla sobre flujo de pantallas queda superada por la decisión del `2026-12-03`). |
| [`docs/legacy-refactorizacion/10-decisiones-pendientes.md`](docs/legacy-refactorizacion/10-decisiones-pendientes.md) | Decisiones pendientes del modelo y contratos (`D-01`–`D-08`), opciones, consecuencias y estados que bloquean. |
| [`docs/implicaciones.md`](docs/implicaciones.md) | Registro de lo que realmente cambió al sanear cada defecto (`B-`), si se reprodujo o corrigió, impacto y evidencia. |

---

## Reglas

1. `legacy/` se lee, nunca se edita. `scripts/check_repository.py` falla si cambia un byte.
2. La referencia se captura del código viejo, jamás del reemplazo.
3. **La arquitectura nace completa.** Ninguna capa se cierra con la opción del MVP.
4. Tres estados, nunca confundidos:
   **Implementado** = el código existe y respeta su contrato.
   **Ejecutable** = una configuración válida llega al consumidor final y produce resultado o fallo declarado.
   **Paridad verificada** = comparado contra captura con manifiesto, dentro de tolerancia.
   Una configuración válida que falla **no cuenta** como ejecutable.
5. Nadie audita su propio trabajo. Todo intento de auditoría, aprobado o rechazado, queda en el ledger.
6. El disco no es un bus. La pantalla no calcula.
7. **Refactor ≠ ciencia.** La paridad se exige **solo** sobre salidas físicas y matemáticas (`IV_R`, tabla
   resumen, `PE_`/`VE`, valores de placa). Todo defecto de software (UI, callbacks, filtros, cruces de
   datos, `dtypes`, rutas, exportaciones, rótulos) se **corrige siempre** y nunca se reproduce; corregirlo
   no rompe la paridad. `B-06`, `B-01` (indentación de callback), `B-05` (rótulos de texto) y `B-09`
   (`dtype` pandas) **no son físicos**: son defectos de software y se corrigen. Lo único que se reproduce
   sin corregir es la ecuación, la física y la matemática, y eso pasa a Parte II.

   **Qué es sanar el código (2026-12-03).** Esta fase busca software funcional con backend y frontend operativos, no corregir física ni matemáticas. Los defectos que se persiguen son de estructura: series que construyen una tabla y luego se realimentan en otra, dependencias que se muerden la cola, módulos que se llaman en círculo, datos reciclados sin procedencia, funciones duplicadas y flujos que se rompen. Un cambio de comportamiento físico **no** es defecto de esta fase: se documenta y se reproduce.

### Asignación por talla

La talla de la tarea manda sobre el modelo. Tabla, evidencia y escalera: `LLM-Brain-Wiki/00_Meta/ARQUITECTURA.md` §Asignación por talla.

- ≤1 punto, mecánico → `mech` (Codex luna)
- 2–4 puntos, 1–2 ficheros → `build-agy` (AGY hydrogen-high)
- 5–7 puntos, o 3+ ficheros → `build` (AGY Neon)
- herramienta, captura, CI → `infra` (Codex sol)
- auditoría de tarea → `review-agy` (AGY hydrogen-high)
- gate de cierre → `review` (Codex astra), solo 3 en todo el plan

Tres fallos de la misma causa en el mismo brazo y clase mueven un peldaño: `api-inventada`, `test-rojo` y
`hecho-sin-comprobar` suben; `diff-excesivo` baja o parte la tarea; `corto` parte la tarea. La auditoría de
tarea va siempre al brazo que no escribió.

**Cadencia de revisión (corregida 2026-12-03).** `codex astra` se usa para **cierre de módulo** (B1, B2, B3, B4, B5, B6, B7 y Fase C), no para cada tarea. Una tarea la revisa el **brazo contrario** al que la escribió. Reservar astra para los cierres: gastarlo por tarea lo agota y convierte los cierres en trámite.

### Regla de captura aislada

El legacy borra por patrón (`g_*.csv`, `PE_*.csv`, `PE2_*.csv`) en su directorio de trabajo.

- Cada captura corre en un **directorio nuevo y propio**; el script rechaza un destino existente.
- Una segunda corrida debe **conservar los hashes** de la primera.
- Se captura **antes de serializar** cuando sea posible (DataFrames en memoria); si no, se declara la
  precisión real del fichero y la tolerancia se ajusta a ella.

### Tolerancias

Tabla y reglas en `docs/tolerancias.md`. Principio: por magnitud, con `atol` y `rtol`, suelo absoluto
cerca de cero y regla explícita para no finitos. Se mantiene la aprobación previa del dueño (2026-12-02
para manifiestos capturados `S3` puntual e `IV_R`, y 2026-12-03 para los márgenes derivados del peor caso
medido documentados con `#to-review-fase2`), **sin extender esa aprobación a márgenes nuevos o sin
revisión cruzada** (como el barrido local `a_ref_v` de S5/S6 ni las filas `pendiente`). **Ninguna casilla
de paridad `[P]` se marca sin margen aprobado para su magnitud.**

**Decisión de Edgar, 2026-12-03, sobre la interfaz.** La pantalla nueva no tiene que parecerse a la del legacy. Lo que se conserva es la **capacidad**: las mismas tareas, con las mismas posibilidades y los mismos datos de entrada y salida. La disposición, la navegación y la forma de mostrar y conectar los controles pueden y deben mejorar. Por eso F3-002 no se acepta comparando píxeles ni rótulos: se acepta comprobando que cada operación del legacy tiene su equivalente y que produce el mismo dato. Esto **no relaja ninguna tolerancia numérica**: los CSV y las series se siguen comparando igual.

### Método de trabajo (skill `code-refactoring`)

La skill de `.agents/skills/code-refactoring/` aporta el **método**, no la ruta: este plan decide qué se construye y en qué orden. Donde la skill asuma Next.js como entrega o la física como primer paso, manda este plan (interfaz Dash; la física es Parte II).

1. **Clase de cambio por tarea.** Toda tarea se etiqueta `estructural` (preserva resultados observables), `conductual` (cambia un contrato a propósito) o `matemático` (toca ecuaciones, unidades o rejillas). Un cambio mixto lleva criterio de aceptación separado por clase. En Parte I no hay tareas `matemático`: un defecto físico se documenta y se reproduce, no se corrige.
2. **Siete estados en el registro de la tarea**: evaluado · planeado · esbozado · implementado · integrado · verificado · publicado. No sustituyen a los del `KANBAN.md`, que sigue marcando `[I]` implementado, `[E]` ejecutable y `[P]` paridad verificada: los siete son el detalle que se escribe en la tarea, y los tres del kanban son su resumen visible. `[E]` no se marca por tener un test del componente: exige que el conjunto arranque y se ejecute.
3. **Toda comparación declara su denominador**: cuántos casos corrió y cuántos omitió, con el motivo de cada omisión (saltado, falta el fixture, caducado). «Todo verde» sin denominador no cierra una tarea.
4. **No se escribe un comparador nuevo sin justificarlo antes.** Las herramientas de `.agents/skills/code-refactoring/scripts/` se usan donde encajan: `integrity.py` para inventarios de hashes de una selección de ficheros, `artifact_compare.py` para pares de artefactos declarados en `bytes` o `json`, `test_results.py` para comparar resultados por test. **No cubren la comparación numérica con tolerancia por magnitud**, que es la que este proyecto necesita y que sigue siendo de `backend/src/sunergy/regression.py`. Cuando una tarea necesite una comparación, se declara cuál de las dos vías se usa y por qué; crear un tercer comparador requiere ese motivo escrito en la tarea.
5. **El auditor lee antes de firmar**: `.agents/skills/code-refactoring/references/verification.md` y `references/tooling.md`.

---

## Caso MVP

Criterio de aceptación del MVP: existe en la interfaz, es reproducible con un manifiesto,
y atraviesa S0→S8 completo. En este caso se omite S7 porque la corrección está desactivada.

- **Módulo** · Preset `Prueba(Temixco)` (modo SELEC). Valores literales de `Placa_Prueba`
  (`Input_File_DIV_Mac_Informe.py:982-1013`): Pmax 250 W, Vmax 30.12 V, Imax 8.30 A,
  Voc 37.85 V, Isc 8.65 A, alpha 0.01, beta −0.31, gamma −0.5, 60 células,
  Tref 25 °C, polySi, área 1.33 m².
- **Ubicación** · Temixco, latitud 18.84045, longitud −99.23625.
- **Orientación** · Inclinación igual a la latitud (18.84045°) · azimut 180° (sur).
  Los valores por defecto del panel (0°/0°) están ocultos y son un caso degenerado.
  La captura histórica `g_2018` muestra POA mayor que GHI a mediodía, evidencia de
  que se usó una inclinación distinta de 0°.
- **Clima** · TMY NSRDB a 60 min · endpoint `developer.nlr.gov` del legacy.
- **Térmico** · Faiman (U0 25, U1 6.84). Sandia y NOCT se implementan pero quedan
  fuera de la validación del MVP.
- **Eléctrico** · Método PE · sin corrección · 1 módulo.

---

## Fase 0 — Captura · 12 pts

**F0-001 · Clima reproducible y congelado · 4** Clase: estructural.
- Produce: `tests/fixtures/legacy/tmy/raw/` con respuesta, hash, metadatos, zona horaria, fecha.
- Depende de: — · Ancla: `Primer_Funcion_Clima.py:66-92` (credenciales y TMY a 60 min)
- Prueba: `pytest backend/tests/test_capture_integrity.py -k tmy_offline`
- Acepta si: el test pasa **con la red desactivada**.
- Brazo: `infra` codex sol · Audita: agy hydrogen-high
- Cierra: fixture versionado + entrada en `config/sources.yaml`.

**F0-002 · Ejecución aislada por corrida · 3** Clase: estructural.
- Produce: `scripts/capture/capture_mvp.py`.
- Depende de: — · Ancla: `Input_File_DIV_Mac_Informe.py:831,861,888` (borrado por patrón)
- Prueba: dos corridas seguidas; hashes idénticos.
- Acepta si: la segunda corrida conserva los hashes y rechaza un destino existente.
- Brazo: `infra` codex sol · Audita: agy hydrogen-high
- Cierra: script + log de las dos corridas.

**F0-003 · Captura de todas las fronteras · 3** Clase: estructural.
- Produce: salidas de S0 (placa efectiva), S1–S3 (`g_`), S4 (`PE_`), S5 (`resume_df`, `resume_IV`),
  S6 (tabla y figura de curva) y los **valores mostrados en pantalla**.
- Depende de: F0-002 · Ancla: `docs/legacy-refactorizacion/02-historia-del-dato.md`
- Prueba: un fichero por frontera; conteo y columnas verificados.
- Acepta si: existen las siete fronteras y cada una declara su precisión.
- Brazo: `infra` codex sol · Audita: agy hydrogen-high
- Cierra: carpeta de captura completa.

**F0-004 · Manifiesto conforme · 2** Clase: estructural.
- Produce: `tests/fixtures/legacy/tmy/manifest.json` (ruta prevista). El manifiesto versionado está en [tmy/raw/meta.json](tests/fixtures/legacy/tmy/raw/meta.json).
- Depende de: F0-003 · Ancla: `backend/src/sunergy/regression.py:32-58` (`CaptureManifest`)
- Prueba: `CaptureManifest.model_validate_json` + `scripts/check_repository.py`
- Acepta si: ambos comandos en verde y el manifiesto está **dentro de fixtures**, no en `.local/`.
- Brazo: `mech` codex luna · Audita: agy hydrogen-high
- Cierra: manifiesto validado y registrado.

---

## Fase A — Fundamentos · 8 pts

**F1-001 · Grafo de llamadas con aristas · 2** Clase: estructural.
- Produce: `docs/mapas/llamadas.json`, `scripts/check_llamadas.py`.
- Depende de: — · Ancla: `docs/legacy_backend_coverage.md:29` (109 funciones, 45 raíces)
- Prueba: retirar una arista conocida del recorrido MVP debe poner el validador en rojo.
- Acepta si: grafo completo y la prueba de arista retirada falla como debe.
- Brazo: `mech` codex luna · Audita: agy hydrogen-high

**F1-002 · Discrepancias contra el mapa · 1** Clase: estructural.
- Produce: `docs/mapas/discrepancias.md`. Depende de: F1-001.
- Acepta si: cada discrepancia cita la línea que la demuestra. · `mech` luna · audita agy

**F1-003 · Contratos reconciliados · 4** Clase: estructural.
- Produce: `WeatherSeries`, `AnnualSeries`, `Placa`, `MeasurementBook` **conviviendo** con `Site`,
  `ManualModule`, `CatalogModule`; OpenAPI regenerado si cambia una frontera.
- Depende de: F1-001 · Ancla: `backend/src/sunergy/contracts.py:16-99`
- Prueba: `mypy`, `pytest backend/tests`, `scripts/export_openapi.py` sin deriva.
- Acepta si: los tres comandos en verde y ningún contrato previo eliminado.
- Brazo: `arch` agy neon-high · Audita: codex astra

**F1-004 · Validación en frontera · 1** Clase: estructural.
- Produce: `backend/tests/contracts/`. Depende de: F1-003.
- Acepta si: una serie sin `ghi` falla al entrar. · `arch` neon-high · audita codex astra

---

## Fase B — Capas · 65 pts

**B1 · S0 placa — 5**

**F2-001 · Tres orígenes · 2** — Produce `backend/src/sunergy/plate.py`. Depende de F1-003.
Acepta si preset, manual y CEC producen C-06 con sus 14 claves, con uno y dos módulos.
Ancla `Input_File_DIV_Mac_Informe.py:474`. `build` agy · audita codex astra. Clase: estructural.

**F2-002 · Fixture del catálogo · 1** — Produce `tests/fixtures/legacy/cec/` o fixture sintético con
provenance. Depende de —. Ancla `config/sources.yaml:28` (`Libro1.xlsx`, hoy `missing`).
Acepta si el fixture existe, está hasheado y un test lo lee. `build` agy · audita codex astra. Clase: estructural.

**F2-003 · Paridad del preset · 1** — Depende de F2-001 y F0-003. Acepta si las 14 claves coinciden
exactamente con `Placa_Prueba`. `build` agy · audita codex astra. Clase: estructural.

**F2-004 · `B-06` capturado y corregido · 1** — Depende de F2-001 y F0-003. Acepta si existe captura
del `INSERT` legacy con entradas manuales **y** el test del preset sigue en verde tras la corrección.
`build` agy · audita codex astra. Clase: conductual (mixta: captura + corrección, con criterio de aceptación separado por clase).

**B2 · S1 clima — 7**

**F2-005 · Clima normalizado · 3** — Produce `backend/src/sunergy/weather.py`. Depende de F1-003.
Acepta si TMY fija 60 min, SY admite varios años y 60/30/15/5, e índice `Time` está garantizado.
Ancla `Primer_Funcion_Clima.py:92,138`. `build` agy · audita codex astra. Clase: estructural.

**F2-006 · Paridad de columnas de clima · 4** — Depende de F2-005 y F0-003. Acepta si **solo** las
columnas meteorológicas del `g_` coinciden. La comparación del `g_` completo es de F2-010.
`build` agy · audita codex astra. Clase: estructural.

**B3 · S2 POA — 5**

**F2-007 · POA sin mutación · 2** — Produce `backend/src/sunergy/poa.py`. Depende de F2-005.
Acepta si la serie de entrada queda intacta y hay orientación automática y explícita, con lat/lon.
Ancla `Posicion_Solar.py:36-43`. `build` agy · audita codex astra. Clase: estructural.

**F2-008 · Paridad POA · 3** — Depende de F2-007 y F0-003. Acepta si las cinco columnas `Poa_*`
coinciden con la tolerancia aprobada. `build` agy · audita codex astra. Clase: estructural.

**B4 · S3 térmico — 6**

**F2-009 · Tres modelos · 3** — Produce `backend/src/sunergy/thermal.py`. Depende de F2-007.
Acepta si Faiman, Sandia y NOCT se seleccionan por tabla y sus parámetros llegan desde la petición.
Ancla `Input_File_DIV_Mac_Informe.py:723,770`. `build` agy · audita codex astra. Clase: estructural.

**F2-010 · Paridad Faiman y `g_` completo · 2** — Depende de F2-009. Acepta si `TFeinman` y el `g_`
completo coinciden columna a columna. `build` agy · audita codex astra. Clase: estructural.

**F2-011 · Sandia y NOCT ejecutables · 1** — Depende de F2-009. Acepta si cada uno produce su columna
con su contrato y falla explícito si falta un dato. Estado esperado: **ejecutable, paridad pendiente**.
`build` agy · audita codex astra. Clase: estructural.

**B5 · S4 serie anual — 15**

**F2-012 · Siete combinaciones · 7** — Produce `backend/src/sunergy/electrical.py`. Depende de F2-010.
Acepta si F, S, N, F+S, F+N, S+N y F+S+N producen su contrato con uno y dos módulos.
`build` agy · audita codex astra. Clase: estructural.

**F2-013 · Paridad del `PE_` · 5** — Depende de F2-012 y F0-003. Acepta si las 8.760 filas coinciden.
`build` agy · audita codex astra. Clase: estructural.

**F2-014 · `B-01/02/03/08` · 3** — Depende de F2-012. Acepta si cada defecto tiene su captura y su
decisión explícita en `docs/implicaciones.md`. `build` agy · audita codex astra. Clase: estructural.

**B6 · S5 extremos — 6**

**F2-015 · Extremos y casos de curva · 3** — Produce `backend/src/sunergy/summary.py`.
Depende de F2-012. Acepta si la tabla se construye una vez y se filtra por modelo activo, con
uno y dos módulos (`resume2`). `build` agy · audita codex astra. Clase: estructural.

**F2-016 · Paridad de extremos · 2** — Depende de F2-015 y F0-003. Acepta si coinciden valores, orden
y **etiquetas**, incluidas las erróneas del original. `build` agy · audita codex astra. Clase: estructural.

**F2-017 · `B-04/05/07` · 1** — Depende de F2-015. Acepta si cada uno está caracterizado en
`docs/implicaciones.md`. `build` agy · audita codex astra. Clase: estructural.

**B7 · S6 curvas — 11**

**F2-021 · Libro de mediciones · 3** *(se ejecuta antes de B7 por dependencia)* Clase: conductual.
- Produce: `backend/src/sunergy/measurements.py`.
- Depende de: F2-002 · Ancla: `Input_File_DIV_Mac_Informe.py:5700` (`Info` y hojas individuales)
- Acepta si `Info` se localiza por nombre, los bytes se preservan y la identidad placa-libro se valida
  (`R-04`), con hojas desordenadas, ausentes y placa equivocada probadas.
- `build` agy · audita codex astra.

**F2-018 · PE, VE y CI con sus variantes · 7** — Produce `backend/src/sunergy/iv.py`.
Depende de F2-021. Acepta si PE cubre `IV_R`, `IV_R1`, `IV_R2`; VE recibe su rejilla (G,T) con su
gamma; CI cubre `IV_CI`, `IV_CI2` y la ruta sin corrección. Ancla `GIU_Final_Presetacion.py:4282,4320`.
`build` agy · audita codex astra. Clase: estructural.

**F2-019 · Paridad PE · 2** — Depende de F2-018 y F0-003. Acepta si curva y tabla coinciden con la
tolerancia aprobada, con la rejilla comparada por separado; los parámetros de ajuste y De Soto quedan
excluidos de Fase I por decisión del dueño (pasan a Fase II).
`build` agy · audita codex astra. Clase: estructural.

**F2-020 · VE, CI y simulación ejecutables · 2** — Depende de F2-018. Acepta si cada ruta llega a su
consumidor con resultado o fallo declarado; `B-09` caracterizado. Paridad pendiente.
`build` agy · audita codex astra. Clase: estructural.

**B8 · S7 corrección y estadística — 10**

**F2-022 · `IV_sim` y `Tmod` por `Voc` · 2** — Depende de F2-018. Acepta si la cadena
sensor → derivado → corrección está separada y declarada. `build` agy · audita codex astra. Clase: estructural.

**F2-023 · Corrección M2 y M2N · 3** — Produce `backend/src/sunergy/correction.py`.
Depende de F2-021, F2-022. Acepta si incluye `Rs_e`, `find_k_sweep`, `Temperature_coeffs`,
`linear_fit`, `minimos`/`minimos_s` y las acciones `Medidos`, `Simulados`, `Simu_Med`.
Ancla `docs/legacy-refactorizacion/02-historia-del-dato.md:271-276`. `build` agy · audita codex astra. Clase: estructural.

**F2-024 · Bootstrap y `Comprobacion` · 2** — Depende de F2-023.
Acepta si 3.000 × 12 con media recortada al 5 % y `Comprobacion` n=30, df=29, ±3 %, con el estado
inicial del generador conservado. Ancla `Input_File_DIV_Mac_Informe.py:8366`.
`build` agy · audita codex astra. Clase: estructural.

---

## Fase C — Cierre · 15 pts

**F3-001 · Caso de uso extremo a extremo · 5** — Produce `backend/src/sunergy/application.py`.
Depende de toda la Fase B. Acepta si una función recibe opciones, encadena S0–S7 y devuelve resultados
o fallo explícito, **sin Dash, sin disco, sin HTTP**, verificado con un test offline.
`arch` agy neon-high · audita codex astra. Clase: conductual.

**F3-002 · Pantalla Dash · 7** — Produce una carpeta **nueva** `frontend_dash/` para el Dash que consume el
caso de uso; `frontend/` (Next.js) queda congelado e intacto y se declaran `dash`, `plotly`,
`dash-bootstrap-components` y `dash-leaflet` en `pyproject.toml`. El motor científico **no puede importar**
`dash` ni `plotly`. Depende de F3-001. Acepta si no hay aritmética en callbacks, todos los controles del
legacy están presentes, y los valores mostrados coinciden con la captura de pantalla del MVP — **no
consigo misma**.
`build-agy` agy hydrogen-high · audita codex astra. Clase: conductual.
- **Excepción de orden (`2026-12-10`, autorizada por Edgar):** se autoriza iniciar el primer corte vertical de `F3-002` (`frontend_dash/`, Dash+Plotly) antes de cerrar S5 Linux / barrido `a_ref_v`, con Fase B (`F2`) aún en dictamen histórico `NO APTO` (12/12) y antes de completar `F3-001`. **No cambia ningún criterio de aceptación:** siguen vigentes el cierre `APTO F2`, `F3-001` completo, las mismas tolerancias y la referencia independiente de pantalla legacy `S8` antes de aceptar paridad de `F3-002` (sin marcar `[E]` ni `[P]` antes de cumplir esos requisitos).

**F3-003 · Cierre · 3** — Produce `docs/implicaciones.md` completo y dictamen cruzado.
Depende de F3-002. `review` codex astra · audita agy hydrogen-high. Clase: estructural.

---

## Alcance de la comparación en Fase I (decisión del dueño, 2026-12-03)

Fase I compara **salidas**, no intermedios. Para cada etapa, la paridad se exige sobre lo que el legacy
entrega al usuario o a la etapa siguiente: la curva `IV_R`, la tabla resumen, la serie `PE_`/`VE` y los
valores de placa.

**Quedan fuera de Fase I, por decisión explícita:** los parámetros de ajuste de la curva y los parámetros de
De Soto, que son intermedios de un modelo físico y no salidas del programa. El dueño los resolvió con
funciones de `pvlib` y ecuaciones del diodo en la versión original; su reproducción exacta, junto con la
mejora del cálculo de `Rs`, pertenece a la **Fase II**.

Consecuencia práctica: una tarea no se rechaza porque la captura no guarde un intermedio de ajuste. Se
rechaza si difiere una salida, o si el código no produce la salida que el legacy producía. En `F2-019`,
los parámetros de ajuste (`0/6` capturados en `s6/`) y De Soto (`0/25`) quedan excluidos de Fase I
directamente por esta decisión del dueño, sin segunda ratificación.

## Cierre de fase

- **Fase 0** cierra cuando el manifiesto valida, el replay funciona sin red y legacy sigue sellado.
- **Fase A** cierra cuando el grafo tiene aristas, los contratos reconcilian y `mypy` está limpio.
- **Fase B** cierra cuando las 24 tareas tienen sus estados declarados, el MVP pasa paridad en
  S0–S7 y existe dictamen cruzado **APTO F2**.
- **Fase C** cierra con dictamen del otro proveedor y `docs/implicaciones.md` sin huecos.

**Registro histórico del 2026-12-09, sin cerrar fases ni iniciar F3** (dictámenes posteriores en el [tablero](KANBAN.md)). Fase B (F2) tiene 24/24 implementadas, pero
su dictamen histórico es **NO APTO (12/12, 2026-12-03)** y sigue **sin nuevo dictamen** tras tratar
CEC/R-04 en `a46c6bc` y `Simu_Med` en `2fea6ee`. El `501` de `physics.py` / `/api/v1/module-iv` es
**deliberado** (no declararlo resuelto ni inventar curva). Orden obligatorio antes de abrir Fase C:
concluir evidencia y comparadores (incluido el barrido local `a_ref_v` S5/S6 sin extender la aprobación
previa a márgenes nuevos, y resolver Ruff `I001`/`E501`), pasar `scripts/check_local.sh` y obtener nuevo
dictamen **APTO F2**; después ejecutar
`F3-001` > `F3-002` > `F3-003` **sin cambiar criterios**.

**Excepción de orden 2026-12-10 (autorizada por Edgar para `F3-002`):** se autoriza iniciar `F3-002`
(`frontend_dash/`, Dash+Plotly) antes de cerrar S5 Linux / barrido `a_ref_v` y con Fase B (`F2`) aún en
dictamen histórico `NO APTO` (12/12). Esta excepción **no cambia ningún criterio de aceptación**: siguen
vigentes el cierre **APTO F2**, `F3-001` completo, las mismas tolerancias y la captura/referencia
independiente de pantalla legacy `S8` antes de aceptar paridad de `F3-002`.

---

## Procedimientos de recuperación

- **La captura no reproduce hashes** → repetir en directorio nuevo, revisar entorno y versiones;
  si persiste, la captura es inválida y no se usa como juez.
- **Paridad fuera de tolerancia** → aislar la capa, bisecar la entrada, localizar el primer punto de
  divergencia. **Nunca se relaja la tolerancia para pasar.**
- **El brazo no arranca** → reiniciar su sesión. **No se cambia de brazo en fallback.**
- **Cuota agotada** → parar el módulo, escribir handoff, no degradar el modelo.
- **Fixture ausente** → declarar bloqueo con su tarea; no se sustituye por dato sintético salvo en
  F2-002, que lo autoriza con provenance.
- **Auditoría rechaza** → el cambio no se integra, el intento va al ledger, la tarea vuelve a la cola.

---

## Casos posteriores

Dos módulos + CEC · Sandia y NOCT · VE y CI · 30 curvas medidas · año real y multi-año.
El plan prevé ejecutar y comparar estas variantes sin desarrollo adicional. El [tablero](KANBAN.md) distingue las rutas ejecutadas, las entradas que faltan y las comparaciones pendientes.

---

## Parte II — fuera de este plan

Corregir física y matemática con el estado del arte y las mediciones como autoridad. Requiere sus
propias decisiones (`D-01`…`D-07`), su evidencia y su auditoría.

### Lista de revisión que deja la Fase I (decisión del dueño, 2026-12-03)

Cuatro cosas que **se reproducen ahora y se corrigen en Fase II**, con su motivo:

| # | Qué se hereda | Por qué se deja para Fase II |
|---|---|---|
| 1 | `Simu_Med` continúa la secuencia del generador en la rama simulada, igual que el legacy, cuando lo correcto sería **sembrar de forma independiente por rama** | hoy el criterio es paridad; corregir el método cambia el resultado y exige decidir cómo se reporta |
| 2 | Los parámetros de ajuste y de **De Soto** se calculan con ecuaciones del diodo y funciones de `pvlib`, con una solución manual para `Rs` que el propio dueño describe como mejorable | es física; su reproducción exacta no es condición de la paridad de salidas |
| 3 | La **rama CI** de S6 exige irradiancia y temperatura medidas que la GUI no trae por defecto | falta captura con datos medidos; hoy la rama se declara bloqueada, no se inventa |
| 4 | Los márgenes de tolerancia aprobados el 2026-12-03 llevan `#to-review-fase2` y se recalculan con captura certificada | hoy se derivan del peor caso medido; en Fase II se derivan de la captura completa |
