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

## Cómo consultar una tarea

Busca el ID de la tarea y comprueba su caso, dependencias y prueba de aceptación.
Consulta solo los antecedentes que afectan al criterio. Para interpretar un
identificador, usa la fuente correspondiente.

- `S` y `F-###` señalan etapas y funciones en el [índice original](docs/legacy-refactorizacion/README.md).
- `C-##` remite a los [contratos entre etapas](docs/legacy-refactorizacion/03-contratos.md).
- `B-##` remite a los [defectos](docs/legacy-refactorizacion/06-lo-que-esta-roto.md) y sus [efectos](docs/implicaciones.md).
- Distingue las [decisiones del modelo](docs/legacy-refactorizacion/10-decisiones-pendientes.md#resumen-para-decidir)
  de las [discrepancias AST](docs/mapas/discrepancias.md). Al citar `D-##`, indica la fuente.

---

## Reglas

1. `legacy/` se lee, nunca se edita. `scripts/check_repository.py` falla si cambia un byte.
2. La referencia se captura del código viejo, jamás del reemplazo.
3. **La arquitectura nace completa.** Ninguna capa se cierra con la opción del MVP.
4. Tres estados, nunca confundidos:
   **Implementado** = el código existe y respeta su contrato.
   **Ejecutable** = una configuración válida llega al consumidor final y produce el resultado previsto.
   **Paridad verificada** = comparado contra captura con manifiesto, dentro de tolerancia.
   Una configuración válida que falla **no cuenta** como ejecutable.
5. Cada revisión es independiente y deja constancia del intento en el [hilo de revisión](AGENTS.md#coordination-and-authority).
6. El disco no es un bus. La pantalla no calcula.
7. **Paridad y defectos.** Reproducir las salidas físicas y matemáticas. Corregir los defectos de
   software, incluidos B-06 y el callback de B-01, con dos excepciones de compatibilidad en V1.
   - **B-05** conserva los rótulos originales de S5, incluidos los erróneos, para F2-016.
   - **B-09** conserva el `TypeError` conocido de CI2 con escalares Python en columnas `object`.
     Es una caracterización del fallo, sin otorgar paridad ni ejecución a la entrada fallida.
   - Toda corrección de estas dos excepciones requiere una versión y revisión separadas.

   #to-review — Las excepciones del 2026-12-29 sustituyen la corrección obligatoria de B-05 y B-09
   en la regla anterior. Las [pruebas de S5](backend/tests/test_summary.py#L492-L496) y de
   [CI2](backend/tests/test_iv_executable.py#L581-L620) conservan el comportamiento observado.

### Alcance de la revisión

En V1 se corrigen problemas de estructura, dependencia circular, procedencia y rutas rotas.
Una discrepancia física se reproduce y se documenta para la Parte II.
Cuando un cambio combina compatibilidad y corrección, evalúa cada resultado por separado.

- Para determinar el comportamiento anterior, contrasta la [cobertura](docs/legacy_backend_coverage.md)
  con la captura independiente y su manifiesto.
- Para revisar una diferencia numérica, sigue el [contrato de comparación](docs/reproduction.md#comparison-policy)
  y la tolerancia de la magnitud en el caso concreto.
- Para evaluar una decisión científica, consulta los [supuestos](docs/assumptions.md)
  y la [evidencia](docs/evidence.md). Esta revisión no da puntos de V1.

Los puntos expresan el peso de cada tarea. Los [cierres](#cierre-de-fase) requieren dictamen propio.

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

**Antecedente del 2026-12-03.** Edgar autorizó cambiar la disposición y la navegación conservando todas las operaciones, opciones, entradas y salidas, sin juzgar la interfaz por píxeles ni rótulos. El [criterio posterior de F3-002](#fase-c--cierre--15-pts) exige contrastar los rótulos de los datos mostrados en S8. Se mantienen las tolerancias por magnitud.

### Método de comparación

La [guía del proyecto](AGENTS.md#coordination-and-authority) define clases de cambio y
evidencia mínima. En V1 se separan las tareas estructurales y conductuales.
Los cambios matemáticos se reservan para la Parte II.

Compara identificadores, estructura, orden, unidades y registros según el contrato de cada caso.
Para F2-016 incluye los rótulos de S5. Para F2-020 distingue las entradas numéricas que se
ejecutan del caso B-09. Documenta cualquier omisión antes de emitir el dictamen.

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

**F0-001 · Clima reproducible y congelado · 4**
- Produce: `tests/fixtures/legacy/tmy/raw/` con respuesta, hash, metadatos, zona horaria, fecha.
- Depende de: — · Ancla: `Primer_Funcion_Clima.py:66-92` (credenciales y TMY a 60 min)
- Prueba: `uv run --locked --offline pytest backend/tests/test_capture_integrity.py -k tmy_offline`
- Acepta si: el test pasa **con la red desactivada**.
- Clase: estructural.
- Cierra: fixture versionado + entrada en `config/sources.yaml`.

**F0-002 · Ejecución aislada por corrida · 3**
- Produce: `scripts/capture/capture_mvp.py`.
- Depende de: — · Ancla: `Input_File_DIV_Mac_Informe.py:831,861,888` (borrado por patrón)
- Prueba: dos corridas seguidas; hashes idénticos.
- Acepta si: la segunda corrida conserva los hashes y rechaza un destino existente.
- Clase: estructural.
- Cierra: script + log de las dos corridas.

**F0-003 · Captura de todas las fronteras · 3**
- Produce: salidas de S0 (placa efectiva), S1–S3 (`g_`), S4 (`PE_`), S5 (`resume_df`, `resume_IV`),
  S6 (tabla y figura de curva) y los **valores mostrados en pantalla**.
- Depende de: F0-002 · Ancla: `docs/legacy-refactorizacion/02-historia-del-dato.md`
- Prueba: un fichero por frontera; conteo y columnas verificados.
- Acepta si: existen las siete fronteras y cada una declara su precisión.
- Clase: estructural.
- Cierra: carpeta de captura completa.

**F0-004 · Manifiesto conforme · 2**
- Produce el [manifiesto versionado de TMY](tests/fixtures/legacy/tmy/raw/meta.json).
- Depende de F0-003. El contrato es [`CaptureManifest`](backend/src/sunergy/regression.py#L41-L67).
- Comprueba la [validación de TMY](backend/tests/test_capture_integrity.py#L34-L41) y la [integridad del repositorio](scripts/check_repository.py).
- Acepta si ambas comprobaciones pasan y el manifiesto está **dentro de fixtures**, fuera de `.local/`.
- Clase: estructural.
- Cierra: manifiesto validado y registrado.

---

## Fase A — Fundamentos · 8 pts

**F1-001 · Grafo de llamadas con aristas · 2**
- Produce: `docs/mapas/llamadas.json`, `scripts/check_llamadas.py`.
- Sin dependencias. Distinguir las [109 funciones y 45 raíces del índice original](docs/legacy_backend_coverage.md#L29-L30) del [grafo AST y sus nueve raíces MVP](docs/mapas/discrepancias.md#L24-L26).
- Prueba de rechazo al [retirar una arista conocida del recorrido MVP](backend/tests/test_llamadas.py#L11-L40).
- Acepta si: grafo completo y la prueba de arista retirada falla como debe.
- Clase: estructural.

**F1-002 · Discrepancias contra el mapa · 1** Clase: estructural.
- Produce: `docs/mapas/discrepancias.md`. Depende de: F1-001.
- Acepta si: cada discrepancia cita la línea que la demuestra.

**F1-003 · Contratos reconciliados · 4**
- Produce: `WeatherSeries`, `AnnualSeries`, `Placa`, `MeasurementBook` **conviviendo** con `Site`,
  `ManualModule`, `CatalogModule`; OpenAPI regenerado si cambia una frontera.
- Depende de F1-001. Ver [contratos previos](backend/src/sunergy/contracts.py#L25-L73), [placa](backend/src/sunergy/contracts.py#L176), [series](backend/src/sunergy/contracts.py#L329-L416) y [libro](backend/src/sunergy/contracts.py#L417).
- Ejecuta `uv run --locked --offline mypy`, `uv run --locked --offline pytest backend/tests` y `uv run --locked --offline python scripts/export_openapi.py --check`.
- Acepta si: los tres comandos en verde y ningún contrato previo eliminado.
- Clase: estructural.

**F1-004 · Validación en frontera · 1** Clase: estructural.
- Produce: `backend/tests/contracts/`. Depende de: F1-003.
- Acepta si: una serie sin `ghi` falla al entrar.

---

## Fase B — Capas · 65 pts

**B1 · S0 placa — 5**

**F2-001 · Tres orígenes · 2** — Produce `backend/src/sunergy/plate.py`. Depende de F1-003.
Acepta si preset, manual y CEC producen C-06 con sus 14 claves, con uno y dos módulos.
Ver [selección del catálogo](legacy/Input_File_DIV_Mac_Informe.py#L474), [placas originales](legacy/Input_File_DIV_Mac_Informe.py#L982-L1058) y [contrato C-06](backend/src/sunergy/plate.py#L578-L607). Clase: estructural.

**F2-002 · Fixture del catálogo · 1** — Sin dependencias. Produce `tests/fixtures/legacy/cec/` o un sustituto sintético con procedencia declarada.
El [libro original](config/sources.yaml#L40-L45) no se distribuye. Dash y las pruebas usan el [extracto CSV](config/sources.yaml#L46-L51).
Acepta si el fixture existe y se comprueban su hash y su lectura. Ver la [prueba del CSV](backend/tests/test_cec_catalog_fixture.py#L78-L103). Clase: estructural.

**F2-003 · Paridad del preset · 1** — Depende de F2-001 y F0-003. Acepta si las 14 claves coinciden
exactamente con `Placa_Prueba`. Clase: estructural.

**F2-004 · `B-06` capturado y corregido · 1** — Depende de F2-001 y F0-003. Acepta si existe captura
del `INSERT` legacy con entradas manuales **y** el test del preset sigue en verde tras la corrección.
Clase: conductual (mixta: captura + corrección, con criterio de aceptación separado por clase).

**B2 · S1 clima — 7**

**F2-005 · Clima normalizado · 3** — Produce `backend/src/sunergy/weather.py`. Depende de F1-003.
Acepta si TMY fija 60 min, SY admite varios años y 60/30/15/5, e índice `Time` está garantizado.
Ancla `Primer_Funcion_Clima.py:92,138`. Clase: estructural.

**F2-006 · Paridad de columnas de clima · 4** — Depende de F2-005 y F0-003. Acepta si **solo** las
columnas meteorológicas del `g_` coinciden. La comparación del `g_` completo es de F2-010.
Clase: estructural.

**B3 · S2 POA — 5**

**F2-007 · POA sin mutación · 2** — Produce `backend/src/sunergy/poa.py`. Depende de F2-005.
Acepta si la serie de entrada queda intacta y hay orientación automática y explícita, con lat/lon.
Ver [orientación automática](legacy/Posicion_Solar.py#L36-L43) y [explícita](legacy/Posicion_Solar.py#L116-L123). Clase: estructural.

**F2-008 · Paridad POA · 3** — Depende de F2-007 y F0-003. Acepta si las cinco columnas `Poa_*`
coinciden con la tolerancia aprobada. Clase: estructural.

**B4 · S3 térmico — 6**

**F2-009 · Tres modelos · 3** — Produce `backend/src/sunergy/thermal.py`. Depende de F2-007.
Acepta si Faiman, Sandia y NOCT se seleccionan por tabla y sus parámetros llegan desde la petición.
Ver [opciones de Faiman, NOCT y Sandia](legacy/Input_File_DIV_Mac_Informe.py#L723-L783). Clase: estructural.

**F2-010 · Paridad Faiman y `g_` completo · 2** — Depende de F2-009. Acepta si `TFeinman` y el `g_`
completo coinciden columna a columna. Clase: estructural.

**F2-011 · Sandia y NOCT ejecutables · 1** — Depende de F2-009. Acepta si cada uno produce su columna
con su contrato y falla explícito si falta un dato. Estado esperado: **ejecutable, paridad pendiente**.
Clase: estructural.

**B5 · S4 serie anual — 15**

**F2-012 · Siete combinaciones · 7** — Produce `backend/src/sunergy/electrical.py`. Depende de F2-010.
Acepta si F, S, N, F+S, F+N, S+N y F+S+N producen su contrato con uno y dos módulos.
Clase: estructural.

**F2-013 · Paridad del `PE_` · 5** — Depende de F2-012 y F0-003. Acepta si las 8.760 filas coinciden.
Clase: estructural.

**F2-014 · `B-01/02/03/08` · 3** — Depende de F2-012. Acepta si cada defecto tiene su captura y su
decisión explícita en `docs/implicaciones.md`. Clase: estructural.

**B6 · S5 extremos — 6**

**F2-015 · Extremos y casos de curva · 3** — Produce `backend/src/sunergy/summary.py`.
Depende de F2-012. Acepta si la tabla se construye una vez y se filtra por modelo activo, con
uno y dos módulos (`resume2`). Clase: estructural.

**F2-016 · Paridad de extremos · 2** — Depende de F2-015 y F0-003. Acepta si coinciden valores, orden
y **etiquetas**, incluidas las erróneas del original. Clase: estructural.

**F2-017 · `B-04/05/07` · 1** — Depende de F2-015. Acepta si cada uno está caracterizado en
`docs/implicaciones.md`. Clase: estructural.

**B7 · S6 curvas — 14**

**F2-021 · Libro de mediciones · 3** *(se ejecuta antes de las curvas de B7)* Clase: conductual.
- Produce: `backend/src/sunergy/measurements.py`.
- Depende de: F2-002 · Ancla: `Input_File_DIV_Mac_Informe.py:5700` (`Info` y hojas individuales)
- Acepta si `Info` se localiza por nombre, los bytes se preservan y la identidad placa-libro se valida
  (`R-04`), con hojas desordenadas, ausentes y placa equivocada probadas.
- Se contabiliza en B7. Su validación de identidad también es requisito para B8.

**F2-018 · PE, VE y CI con sus variantes · 7** — Produce `backend/src/sunergy/iv.py`.
Depende de F2-021. Acepta si PE cubre `IV_R`, `IV_R1`, `IV_R2`; VE recibe su rejilla (G,T) con su
gamma; CI cubre `IV_CI`, `IV_CI2` y la ruta sin corrección. Ancla `GIU_Final_Presetacion.py:4282,4320`.
Clase: estructural.

**F2-019 · Paridad PE · 2** — Depende de F2-018 y F0-003. Acepta si curva y tabla coinciden con la
tolerancia aprobada, con la rejilla comparada por separado; los parámetros de ajuste y De Soto quedan
excluidos de Fase I por decisión del dueño (pasan a Fase II).
Clase: estructural.

**F2-020 · VE, CI y simulación ejecutables · 2** — Depende de F2-018. Acepta si cada ruta llega a su
consumidor con resultado o fallo declarado. Un fallo, incluido [B-09](docs/implicaciones.md#L79-L85), no acredita ejecución de ese caso. Paridad pendiente.
Clase: estructural.

**B8 · S7 corrección y estadística — 7**

**F2-022 · `IV_sim` y `Tmod` por `Voc` · 2** — Depende de F2-018. Acepta si la cadena
sensor → derivado → corrección está separada y declarada. Clase: estructural.

**F2-023 · Corrección M2 y M2N · 3** — Produce `backend/src/sunergy/correction.py`.
Depende de F2-021, F2-022. Acepta si incluye `Rs_e`, `find_k_sweep`, `Temperature_coeffs`,
`linear_fit`, `minimos`/`minimos_s` y las acciones `Medidos`, `Simulados`, `Simu_Med`.
Ancla `docs/legacy-refactorizacion/02-historia-del-dato.md:271-276`. Clase: estructural.

**F2-024 · Bootstrap y `Comprobacion` · 2** — Depende de F2-023.
Acepta si 3.000 × 12 con media recortada al 5 % y `Comprobacion` n=30, df=29, ±3 %, con el estado
inicial del generador conservado. Ancla `Input_File_DIV_Mac_Informe.py:8366`.
Clase: estructural.

---

## Fase C — Cierre · 15 pts

**F3-001 · Caso de uso extremo a extremo · 5** — Produce `backend/src/sunergy/application.py`.
Depende de toda la Fase B. Acepta si una función recibe opciones, encadena S0–S7 y devuelve resultados
o fallo explícito, **sin Dash, sin disco, sin HTTP**, verificado con un test offline.
Clase: conductual.

**F3-002 · Pantalla Dash · 7** — Clase: conductual. Depende de F3-001.
- Produce `frontend_dash/` con Dash, Plotly, dash-bootstrap-components y dash-leaflet declarados en `pyproject.toml`.
- El motor no importa Dash ni Plotly. La interfaz usa el caso de uso sin aritmética en callbacks.
- Acepta si cubre los [controles y operaciones originales](docs/mapas/f3-002-controles-legacy.md) y compara los valores mostrados con una captura independiente del DOM de la GIU para el MVP.
- Aplicar el [criterio S8](docs/tolerancias.md#L105) a estructura, rótulos, orden, formato y valores por magnitud. Se permiten diferencias de disposición.
- #to-review — La decisión del 2026-12-29 exige el DOM original y sus rótulos para paridad de pantalla. La [interpretación local anterior](docs/implicaciones.md#L139) aceptaba callbacks y Chromium sobre la interfaz nueva. Una dispensa exige autorización expresa.
- Para marcar E o P siguen siendo necesarios el dictamen APTO F2 del caso, F3-001 completo, las tolerancias aplicables y la referencia independiente S8.
- **Excepción de orden del 2026-12-10, autorizada por Edgar.** Se permitió iniciar solo el primer corte de Dash antes de cerrar S5 Linux y el barrido `a_ref_v`, con F2 aún NO APTO y F3-001 incompleto. Se mantuvieron los requisitos de aceptación.

**F3-003 · Cierre · 3** — Produce `docs/implicaciones.md` completo y dictamen cruzado.
Depende de F3-002. Clase: estructural.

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

Hay cuatro cierres formales. B1–B8 son comprobaciones de módulo dentro de FB.
Se exige [revisión independiente](AGENTS.md#coordination-and-authority) en cada cierre.
Sin revisor cualificado, el cierre queda abierto.

- **F0 · Captura.** Manifiesto válido, replay sin red y `legacy/` sellado.
- **FA · Fundamentos.** Grafo con aristas verificadas, contratos reconciliados y `mypy` sin errores en los [objetivos obligatorios](pyproject.toml#L68-L71).
- **FB · Capas.** Declarar los estados de las 24 tareas y obtener dictamen independiente
  **APTO F2** con el caso, las pruebas ejecutadas y las omisiones identificadas.
  - **MVP sin corrección.** Acreditar paridad S0–S6 y [demostrar que S7 está desactivada](backend/tests/test_application_pipeline.py#L317-L348).
  - **Con corrección.** Acreditar además S7 contra referencias independientes,
    con el libro verificado de 30 curvas y la identidad de módulo R-04.
    Los [ensayos sintéticos](backend/tests/test_application_pipeline.py#L624-L676) cubren el cableado.
    La [comprobación con mediciones](backend/tests/test_correction.py#L744-L790) requiere evidencia propia.
- **FC · Integración.** Exige F3-001 a F3-003, dictamen de otro proveedor y
  [registro de implicaciones](docs/implicaciones.md) sin huecos. Solo FC exige otro proveedor.

#to-review — Desde el 2026-12-29, FB distingue el MVP sin S7 del caso con corrección.
El dictamen de un caso no acredita el otro. Se conserva el [historial de cierres](KANBAN.md#dictámenes-y-antecedentes)
y la [excepción de orden de F3-002](#fase-c--cierre--15-pts) sin ampliar su alcance.
El [simulador HTTP general](backend/tests/test_simulation.py#L223-L236) mantiene su respuesta 501.

---

## Procedimientos de recuperación

- **La captura no reproduce hashes** → repetir en directorio nuevo, revisar entorno y versiones;
  si persiste, la captura es inválida y no se usa como juez.
- **Paridad fuera de tolerancia** → aislar la capa, bisecar la entrada, localizar el primer punto de
  divergencia. **Nunca se relaja la tolerancia para pasar.**
- **Fixture ausente** → declarar bloqueo con su tarea. Solo F2-002 admite un sustituto sintético con procedencia.
- **Rechazo** → no integrar. Conservar el dictamen en la revisión y revisar la versión corregida antes de integrarla.

---

## Casos posteriores

Dos módulos + CEC · Sandia y NOCT · VE y CI · 30 curvas medidas · año real y multi-año.
El plan prevé ejecutar y comparar estas variantes sin desarrollo adicional. El [tablero](KANBAN.md) distingue las rutas ejecutadas, las entradas que faltan y las comparaciones pendientes.

---

## Parte II — fuera de este plan

Corregir física y matemática con el estado del arte y las mediciones como autoridad. Requiere sus
propias [decisiones del modelo](docs/legacy-refactorizacion/10-decisiones-pendientes.md#resumen-para-decidir), su evidencia y su auditoría.

### Lista de revisión que deja la Fase I (decisión del dueño, 2026-12-03)

Cuatro cosas que **se reproducen ahora y se corrigen en Fase II**, con su motivo:

| # | Qué se hereda | Por qué se deja para Fase II |
|---|---|---|
| 1 | `Simu_Med` continúa la secuencia del generador en la rama simulada, igual que el legacy, cuando lo correcto sería **sembrar de forma independiente por rama** | hoy el criterio es paridad; corregir el método cambia el resultado y exige decidir cómo se reporta |
| 2 | Los parámetros de ajuste y de **De Soto** se calculan con ecuaciones del diodo y funciones de `pvlib`, con una solución manual para `Rs` que el propio dueño describe como mejorable | es física; su reproducción exacta no es condición de la paridad de salidas |
| 3 | La **rama CI** de S6 exige irradiancia y temperatura medidas que la GUI no trae por defecto | falta captura con datos medidos; hoy la rama se declara bloqueada, no se inventa |
| 4 | Los márgenes de tolerancia aprobados el 2026-12-03 llevan `#to-review-fase2` y se recalculan con captura certificada | hoy se derivan del peor caso medido; en Fase II se derivan de la captura completa |
