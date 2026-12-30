---
title: Tolerancias de paridad con el legacy
role: Criterios de paridad, antecedentes de F0 y márgenes por etapa con su alcance de aprobación
retrieve_when: Al preparar o cerrar una comparación de paridad
read_scope: Bloque de tolerancias aprobadas, bloque provisional de Fase 0 y reglas de comparación y registro
authority: Aprobación del dueño del 2026-12-02 para las capturas con manifiesto; aprobación del 2026-12-03 para los márgenes derivados con peor caso medido (ver §Aprobación del dueño); firma acotada de Edgar del 2026-12-10 para S5 S0→S5 (Voc, Potencia, Vm); magnitudes sin manifiesto pendientes de Fase 0
verify: Contrastar cada fila con su manifiesto o captura, las versiones fijadas y el alcance declarado
---

# Tolerancias de paridad con el legacy

Para valores finitos, la comparación numérica exige
`abs(candidato - referencia) <= atol + rtol * abs(referencia)`. Orden, identificadores, unidades y
número de registros deben coincidir exactamente. En el bloque aprobado, `0 / 0` significa igualdad
exacta en la representación indicada en la fila. En la matriz inicial, `pendiente` describe la
situación en F0. Para cada comparación vigente se consultan su sección por etapa y las firmas
acotadas al final. Los decimales de un CSV externo indican su representación escrita.
[regression.py:101–170](../backend/src/sunergy/regression.py#L101-L170)

## Tolerancias aprobadas (con manifiesto)

Este bloque incluye únicamente las magnitudes cuya referencia existe en `tests/fixtures/legacy/` con
manifiesto (`CaptureManifest`) y verificación de integridad por SHA-256. Ninguna otra etapa tiene
tolerancias `rtol`/`atol` aprobadas todavía.

### S3 · Térmico puntual (Faiman y NOCT)

La captura térmica puntual cubre únicamente Faiman (`TFeinman`) y `NOCT` sobre condiciones
sintéticas discretas; excluye `Sandia` y la serie anual.
[manifest.json térmico:56–64](../tests/fixtures/legacy/thermal/captured/manifest.json#L56-L64),
[manifest.json térmico:77–88](../tests/fixtures/legacy/thermal/captured/manifest.json#L77-L88)

| Magnitud | Unidad | rtol | atol | Manifiesto y criterio exacto |
|---|---|---:|---:|---|
| S3 · Faiman `TFeinman` y `NOCT` de la captura puntual | °C | 1e-12 | 1e-12 | Límite del manifiesto térmico para ambos modelos en los puntos sintéticos capturados. [manifest.json térmico:56–64](../tests/fixtures/legacy/thermal/captured/manifest.json#L56-L64), [manifest.json térmico:82–88](../tests/fixtures/legacy/thermal/captured/manifest.json#L82-L88). |

### S6 · `IV_R` capturado (Windows y Linux `x86_64`)

Los cuatro manifiestos `IV_R` declaran las mismas unidades y los mismos límites por magnitud. Cada
comparación usa la referencia de su plataforma y arquitectura (`Windows/AMD64` o `Linux/x86_64`),
sin respaldo por equivalencia ni extrapolación a plataformas sin captura.
[captured/manifest.json:84–120](../tests/fixtures/legacy/iv_r/captured/manifest.json#L84-L120),
[captured_alternate/manifest.json:84–120](../tests/fixtures/legacy/iv_r/captured_alternate/manifest.json#L84-L120),
[captured_linux/manifest.json:84–120](../tests/fixtures/legacy/iv_r/captured_linux/manifest.json#L84-L120),
[captured_alternate_linux/manifest.json:84–120](../tests/fixtures/legacy/iv_r/captured_alternate_linux/manifest.json#L84-L120),
[replay.py:53–63](../backend/src/sunergy/replay.py#L53-L63)

| Magnitud | Unidad | rtol | atol | Manifiesto y criterio exacto |
|---|---|---:|---:|---|
| `fit_inputs`, incluidos `alpha_sc`, `beta_voc` y `gamma_pmp` | A/°C, V/°C y %/°C para esos coeficientes | 0 | 0 | Igualdad exacta del diccionario completo del ajuste, con tipo de célula y temperatura de referencia efectivos. [manifest.json I‑V:56–60](../tests/fixtures/legacy/iv_r/captured/manifest.json#L56-L60), [captured_alternate:56–60](../tests/fixtures/legacy/iv_r/captured_alternate/manifest.json#L56-L60), [captured_linux:56–60](../tests/fixtures/legacy/iv_r/captured_linux/manifest.json#L56-L60), [captured_alternate_linux:56–60](../tests/fixtures/legacy/iv_r/captured_alternate_linux/manifest.json#L56-L60), [replay.py:103–104](../backend/src/sunergy/replay.py#L103-L104). |
| `desoto_inputs` de origen y constantes | Según campo | 0 | 0 | Igualdad exacta para irradiancia, temperatura, `alpha_sc` de origen, `EgRef` y `dEgdT`. Los argumentos procedentes del ajuste usan el límite de su magnitud en las filas siguientes. [manifest.json I‑V:60](../tests/fixtures/legacy/iv_r/captured/manifest.json#L60), [captured_alternate:60](../tests/fixtures/legacy/iv_r/captured_alternate/manifest.json#L60), [captured_linux:60](../tests/fixtures/legacy/iv_r/captured_linux/manifest.json#L60), [captured_alternate_linux:60](../tests/fixtures/legacy/iv_r/captured_alternate_linux/manifest.json#L60), [outputs.json I‑V:25–35](../tests/fixtures/legacy/iv_r/captured/outputs.json#L25-L35), [replay.py:113–127](../backend/src/sunergy/replay.py#L113-L127). |
| `fit_parameters.I_L_ref`, `desoto_parameters.photocurrent` | A | 1e-9 | 1e-9 | Límite de corriente (`current`). [manifest.json I‑V:85–90](../tests/fixtures/legacy/iv_r/captured/manifest.json#L85-L90), [captured_alternate:85–90](../tests/fixtures/legacy/iv_r/captured_alternate/manifest.json#L85-L90), [captured_linux:85–90](../tests/fixtures/legacy/iv_r/captured_linux/manifest.json#L85-L90), [captured_alternate_linux:85–90](../tests/fixtures/legacy/iv_r/captured_alternate_linux/manifest.json#L85-L90), [replay.py:31–39](../backend/src/sunergy/replay.py#L31-L39). |
| `fit_parameters.I_o_ref`, `desoto_parameters.saturation_current` | A | 1e-9 | 1e-20 | Límite de corriente de saturación (`saturation_current`); `I_o_ref` es del orden de 1e-10 A en estas capturas. [manifest.json I‑V:103–108](../tests/fixtures/legacy/iv_r/captured/manifest.json#L103-L108), [captured_alternate:103–108](../tests/fixtures/legacy/iv_r/captured_alternate/manifest.json#L103-L108), [captured_linux:103–108](../tests/fixtures/legacy/iv_r/captured_linux/manifest.json#L103-L108), [captured_alternate_linux:103–108](../tests/fixtures/legacy/iv_r/captured_alternate_linux/manifest.json#L103-L108), [replay.py:31–39](../backend/src/sunergy/replay.py#L31-L39), [outputs.json I‑V:14–20](../tests/fixtures/legacy/iv_r/captured/outputs.json#L14-L20). |
| `fit_parameters.R_s`, `fit_parameters.R_sh_ref`, `desoto_parameters.resistance_series`, `desoto_parameters.resistance_shunt` | Ω | 1e-9 | 1e-9 | Límite de resistencia (`resistance`). [manifest.json I‑V:109–114](../tests/fixtures/legacy/iv_r/captured/manifest.json#L109-L114), [captured_alternate:109–114](../tests/fixtures/legacy/iv_r/captured_alternate/manifest.json#L109-L114), [captured_linux:109–114](../tests/fixtures/legacy/iv_r/captured_linux/manifest.json#L109-L114), [captured_alternate_linux:109–114](../tests/fixtures/legacy/iv_r/captured_alternate_linux/manifest.json#L109-L114), [replay.py:31–42](../backend/src/sunergy/replay.py#L31-L42). |
| `fit_parameters.a_ref`, `desoto_parameters.nNsVth` | V | 1e-9 | 1e-8 | Límite de tensión (`voltage`). [manifest.json I‑V:91–96](../tests/fixtures/legacy/iv_r/captured/manifest.json#L91-L96), [captured_alternate:91–96](../tests/fixtures/legacy/iv_r/captured_alternate/manifest.json#L91-L96), [captured_linux:91–96](../tests/fixtures/legacy/iv_r/captured_linux/manifest.json#L91-L96), [captured_alternate_linux:91–96](../tests/fixtures/legacy/iv_r/captured_alternate_linux/manifest.json#L91-L96), [replay.py:31–42](../backend/src/sunergy/replay.py#L31-L42). |
| `fit_parameters.Adjust` | % | 1e-9 | 1e-9 | El absoluto está expresado en puntos porcentuales (`adjust`); el valor se conserva en la captura. [manifest.json I‑V:115–120](../tests/fixtures/legacy/iv_r/captured/manifest.json#L115-L120), [captured_alternate:115–120](../tests/fixtures/legacy/iv_r/captured_alternate/manifest.json#L115-L120), [captured_linux:115–120](../tests/fixtures/legacy/iv_r/captured_linux/manifest.json#L115-L120), [captured_alternate_linux:115–120](../tests/fixtures/legacy/iv_r/captured_alternate_linux/manifest.json#L115-L120), [replay.py:31–37](../backend/src/sunergy/replay.py#L31-L37). |
| Curva I‑V · corriente | A | 1e-9 | 1e-9 | Comparar cada punto en el orden de la malla directa de 100 puntos (`current`). [manifest.json I‑V:67–71](../tests/fixtures/legacy/iv_r/captured/manifest.json#L67-L71), [manifest.json I‑V:85–90](../tests/fixtures/legacy/iv_r/captured/manifest.json#L85-L90), [captured_alternate:85–90](../tests/fixtures/legacy/iv_r/captured_alternate/manifest.json#L85-L90), [captured_linux:85–90](../tests/fixtures/legacy/iv_r/captured_linux/manifest.json#L85-L90), [captured_alternate_linux:85–90](../tests/fixtures/legacy/iv_r/captured_alternate_linux/manifest.json#L85-L90), [replay.py:130–157](../backend/src/sunergy/replay.py#L130-L157). |
| Curva I‑V · tensión | V | 1e-9 | 1e-8 | Comparar cada punto de la misma malla de 100 puntos (`voltage`). [manifest.json I‑V:67–71](../tests/fixtures/legacy/iv_r/captured/manifest.json#L67-L71), [manifest.json I‑V:91–96](../tests/fixtures/legacy/iv_r/captured/manifest.json#L91-L96), [captured_alternate:91–96](../tests/fixtures/legacy/iv_r/captured_alternate/manifest.json#L91-L96), [captured_linux:91–96](../tests/fixtures/legacy/iv_r/captured_linux/manifest.json#L91-L96), [captured_alternate_linux:91–96](../tests/fixtures/legacy/iv_r/captured_alternate_linux/manifest.json#L91-L96), [replay.py:130–157](../backend/src/sunergy/replay.py#L130-L157). |
| Curva I‑V · potencia (`p_mp`) | W | 1e-9 | 1e-7 | Límite de potencia (`power`). El replay verifica `p_mp` entre los resultados de `singlediode` y compara las series directas de corriente y tensión. [manifest.json I‑V:97–102](../tests/fixtures/legacy/iv_r/captured/manifest.json#L97-L102), [captured_alternate:97–102](../tests/fixtures/legacy/iv_r/captured_alternate/manifest.json#L97-L102), [captured_linux:97–102](../tests/fixtures/legacy/iv_r/captured_linux/manifest.json#L97-L102), [captured_alternate_linux:97–102](../tests/fixtures/legacy/iv_r/captured_alternate_linux/manifest.json#L97-L102), [replay.py:43–49](../backend/src/sunergy/replay.py#L43-L49), [replay.py:129–134](../backend/src/sunergy/replay.py#L129-L134). |
| `singlediode.i_sc`, `i_mp`, `i_x`, `i_xx` | A | 1e-9 | 1e-9 | Comparar cada salida de corriente por caso (`current`). [manifest.json I‑V:85–90](../tests/fixtures/legacy/iv_r/captured/manifest.json#L85-L90), [captured_alternate:85–90](../tests/fixtures/legacy/iv_r/captured_alternate/manifest.json#L85-L90), [captured_linux:85–90](../tests/fixtures/legacy/iv_r/captured_linux/manifest.json#L85-L90), [captured_alternate_linux:85–90](../tests/fixtures/legacy/iv_r/captured_alternate_linux/manifest.json#L85-L90), [replay.py:43–49](../backend/src/sunergy/replay.py#L43-L49), [replay.py:129](../backend/src/sunergy/replay.py#L129). |
| `singlediode.v_oc`, `v_mp` | V | 1e-9 | 1e-8 | Comparar cada salida de tensión por caso (`voltage`). [manifest.json I‑V:91–96](../tests/fixtures/legacy/iv_r/captured/manifest.json#L91-L96), [captured_alternate:91–96](../tests/fixtures/legacy/iv_r/captured_alternate/manifest.json#L91-L96), [captured_linux:91–96](../tests/fixtures/legacy/iv_r/captured_linux/manifest.json#L91-L96), [captured_alternate_linux:91–96](../tests/fixtures/legacy/iv_r/captured_alternate_linux/manifest.json#L91-L96), [replay.py:43–49](../backend/src/sunergy/replay.py#L43-L49), [replay.py:129](../backend/src/sunergy/replay.py#L129). |
| Tabla de error de `IV_R` | %, W/m², °C y rótulos | 0 | 0 | Igualdad exacta de columnas, registros y orden; los cinco errores porcentuales, `Irradiancia` y `T_cell` conservan el redondeo a 2 decimales del legacy en la tabla. [manifest.json I‑V:64](../tests/fixtures/legacy/iv_r/captured/manifest.json#L64), [captured_alternate:64](../tests/fixtures/legacy/iv_r/captured_alternate/manifest.json#L64), [captured_linux:64](../tests/fixtures/legacy/iv_r/captured_linux/manifest.json#L64), [captured_alternate_linux:64](../tests/fixtures/legacy/iv_r/captured_alternate_linux/manifest.json#L64), [Input_File_DIV_Mac_Informe.py:4354–4368](../legacy/Input_File_DIV_Mac_Informe.py#L4354-L4368), [replay.py:158–161](../backend/src/sunergy/replay.py#L158-L161). |

## Tolerancias provisionales de F0 · matriz histórica

Las filas siguientes registran el criterio inicial, previo a las capturas de [S0](../tests/fixtures/legacy/s0/meta.json),
[S1–S4](../tests/fixtures/legacy/mvp/meta.json), [S5](../tests/fixtures/legacy/s5/meta.json), [S6](../tests/fixtures/legacy/s6/meta.json) y [callbacks S8](../tests/fixtures/legacy/s8/meta.json).
#to-review — «Sin captura» correspondía a F0. Las capturas posteriores solo cubren sus salidas declaradas. Sigue pendiente el DOM de S8.

**Referencias externas de 2018.** Los archivos `g_2018_8760.csv` y
`PE_2018_8760.csv` (ubicados en `/Users/edgar/PycharmProjects/Proyecto_GIU/`) **viven fuera del
repositorio, carecen de hash SHA-256 versionado y no tienen manifiesto** (`CaptureManifest`), por lo
que no son una referencia certificada ni reproducible por un auditor dentro de `SUNERGY`. Cada
archivo tiene encabezado en la línea 1 y 8760 registros en las líneas 2–8761, con 23 y 28 columnas
respectivamente; se inspeccionó el texto con `csv` y `Decimal` (sin celdas vacías, valores no finitos
ni notación científica). Esa precisión medida se registra aquí únicamente como **evidencia provisional**,
no como tolerancia aprobada.

| Magnitud | Unidad | rtol inicial | atol inicial | Evidencia provisional y criterio original de F0 |
|---|---|---:|---:|---|
| S0 · `Pmax`, `Vmax60`, `Imax`, `Voc`, `Isc`, `alpha`, `beta`, `deltha`, `cells_in_series`, `temp_ref`, `cell_type`, `A`, `Boltzmann`, `Elementary_charge` | Según clave | pendiente | pendiente | **Criterio inicial de F0.** Se esperaba igualdad exacta para las 14 claves de C-06, incluidas las constantes y el texto de `cell_type`. La [captura posterior](../tests/fixtures/legacy/s0/meta.json) recoge 11 campos de placa y tres controles térmicos. Queda fuera la comparación independiente de las constantes. [Input_File_DIV_Mac_Informe.py:982–1057](../legacy/Input_File_DIV_Mac_Informe.py#L982-L1057), [F2-003 · Paridad del preset](../ROADMAP.md#L207-L208). |
| S1/S4 · `Year`, `Month`, `Day`, `Hour`, `Minute` | Campos de calendario | pendiente | pendiente | **Evidencia provisional externa (`g`/`PE`):** 8760 filas enteras; `Minute=30` en `g`, `PE` conserva `Year` y `Month`. Criterio F0: exigir igualdad exacta por fila de los enteros de calendario contra la entrada/salida congelada en el manifiesto F0. |
| S1/S4 · Índice `Time` | Fecha y hora con desfase | pendiente | pendiente | **Evidencia provisional externa (`g`/`PE`):** 8760 marcas horarias en desfase `-06:00`; la primera columna de `g` tiene encabezado vacío y `df_creator` asigna `Time`. Criterio F0: mismas marcas en el mismo orden y zona horaria declarada en el manifiesto F0. [Input_File_DIV_Mac_Informe.py:1059–1069](../legacy/Input_File_DIV_Mac_Informe.py#L1059-L1069). |
| S1 · `ghi`, `dni`, `dhi`, `pressure`, `wind_direction` | W/m² (irradiancia) y unidad de origen (presión, dirección) | pendiente | pendiente | **Evidencia provisional externa (`g`):** 8760 enteros escritos con `.0`. Criterio F0: al congelar la entrada TMY en F0-001/F0-003 con manifiesto, fijar igualdad exacta de los valores congelados. |
| S1 · `temp_air` | °C | pendiente | pendiente | **Evidencia provisional externa (`g`):** 7205 filas con 1 decimal y 1555 con 15 decimales; límite para recalcular la serie aún no medido. Criterio F0: igualdad respecto del TMY congelado en F0; la tolerancia de recálculo se fijará con captura F0. |
| S1 · `temp_dew` | °C | pendiente | pendiente | **Evidencia provisional externa (`g`):** 7665 filas con 1 decimal, 658 con 15 y 437 con 16; límite para recalcular aún no medido. Criterio F0: igualdad respecto del TMY congelado en F0 y fijación de límite tras captura F0. |
| S1/S3 · `wind_speed` | m/s | pendiente | pendiente | **Evidencia provisional externa (`g`):** 6570 filas con 1 decimal y 2190 con 16; entrada obligatoria de Faiman y Sandia en S3. Criterio F0: igualdad respecto del TMY congelado en F0 y fijación de límite tras captura F0. [Input_File_DIV_Mac_Informe.py:785–814](../legacy/Input_File_DIV_Mac_Informe.py#L785-L814), [manifest.json térmico:56–58](../tests/fixtures/legacy/thermal/captured/manifest.json#L56-L58). |
| S1 · `albedo` | Adimensional | pendiente | pendiente | **Evidencia provisional externa (`g`):** 8760 filas con 2 decimales. Criterio F0: igualdad respecto de la entrada congelada en F0 al quedar respaldada por manifiesto. |
| S2/S4 · `Poa_global` | W/m² | pendiente | pendiente | **Evidencia provisional externa (`g`/`PE`):** 4289 ceros `0.0` y hasta 16 decimales en ambos CSV; 533 valores difieren en texto entre `g` y `PE`. Criterio F0: capturar en memoria y en CSV en F0 por etapa y fijar `rtol`/`atol` en el manifiesto F0. |
| S2 · `Poa_direct` | W/m² | pendiente | pendiente | **Evidencia provisional externa (`g`):** 4585 ceros `0.0` (296 con `Poa_global > 0` y haz directo nulo) y hasta 18 decimales. Criterio F0: preservar posiciones de cero y fijar `rtol`/`atol` tras captura con manifiesto F0. |
| S2 · `Poa_diffuse` | W/m² | pendiente | pendiente | **Evidencia provisional externa (`g`):** 4289 ceros `0.0` y hasta 16 decimales. Criterio F0: fijar `rtol`/`atol` sobre la captura F0 con manifiesto. |
| S2 · `Poa_sky_diffuse` | W/m² | pendiente | pendiente | **Evidencia provisional externa (`g`):** 4289 ceros `0.0` y hasta 16 decimales. Criterio F0: fijar `rtol`/`atol` sobre la captura F0 con manifiesto. |
| S2 · `Poa_ground_diffuse` | W/m² | pendiente | pendiente | **Evidencia provisional externa (`g`):** 4289 ceros `0.0`, hasta 19 decimales y mínimo positivo de `0.0037504943521242755` W/m² (un suelo `atol=1e-6` equivaldría a ≈2.7e-4 relativo en ese punto). Criterio F0: fijar suelo absoluto acorde al mínimo positivo tras captura F0. |
| S3/S4 · Temperaturas de célula anuales (`TFeinman`, `Tsandia`, `NOCT`, `T_Feinman`, `T_Sandia`, `T_NOCT`) | °C | pendiente | pendiente | **Evidencia provisional externa (`g`/`PE`):** hasta 15 decimales; el manifiesto térmico puntual excluye Sandia y la ruta anual. Criterio F0: capturar todas las rutas anuales (Faiman, Sandia y NOCT) en F0 y fijar `rtol`/`atol` en el manifiesto F0. [manifest.json térmico:77–78](../tests/fixtures/legacy/thermal/captured/manifest.json#L77-L78). |
| S4 · `Isc0_*`, `Imax_*` | A | pendiente | pendiente | **Evidencia provisional externa (`PE`):** sufijos `F`, `S`, `NOCT` con 4289 ceros por columna. Criterio F0: comparar por método conservando las posiciones de los ceros; `rtol`/`atol` definitivos al capturar con manifiesto F0. [Input_File_DIV_Mac_Informe.py:1928–1994](../legacy/Input_File_DIV_Mac_Informe.py#L1928-L1994). |
| S4 · `Voc_*`, `Vmax_*` | V | pendiente | pendiente | **Evidencia provisional externa (`PE`):** 4289 ceros por columna para cada método. Criterio F0: comparar por método conservando ceros tras captura F0 con manifiesto. [Input_File_DIV_Mac_Informe.py:1933–1999](../legacy/Input_File_DIV_Mac_Informe.py#L1933-L1999). |
| S4 · `Pmax_*` | W | pendiente | pendiente | **Evidencia provisional externa (`PE`):** potencia por registro y método, con 4289 ceros por columna. Criterio F0: comparar serie horaria por método tras captura F0 con manifiesto. [Input_File_DIV_Mac_Informe.py:1949–1951](../legacy/Input_File_DIV_Mac_Informe.py#L1949-L1951), [Input_File_DIV_Mac_Informe.py:1976–2005](../legacy/Input_File_DIV_Mac_Informe.py#L1976-L2005). |
| S4 · `AF`, `AS`, `ANOCT` | V | pendiente | pendiente | **Evidencia provisional externa (`PE`):** `nNsVth` horarios de De Soto por modelo térmico; mínimos positivos coincidentes en `1.4871777876131633` V. Criterio F0: fijar `rtol`/`atol` tras captura F0 con manifiesto. [Input_File_DIV_Mac_Informe.py:1663–1709](../legacy/Input_File_DIV_Mac_Informe.py#L1663-L1709). |
| S4 · `Gamma_F`, `Gamma_S`, `Gamma_NOCT` | Factor del término logarítmico en `PE` | pendiente | pendiente | **Evidencia provisional externa (`PE`):** 14 a 18 decimales y mínimo positivo de `0.036005165837433954`. Criterio F0: fijar `rtol`/`atol` tras captura F0 con manifiesto. [Input_File_DIV_Mac_Informe.py:1928–1934](../legacy/Input_File_DIV_Mac_Informe.py#L1928-L1934), [Input_File_DIV_Mac_Informe.py:1957–1962](../legacy/Input_File_DIV_Mac_Informe.py#L1957-L1962), [Input_File_DIV_Mac_Informe.py:1982–1989](../legacy/Input_File_DIV_Mac_Informe.py#L1982-L1989). |
| S5 · Resumen de extremos `resume_df` | A, V, W, °C, W/m², fechas y texto | pendiente | pendiente | **Criterio inicial de F0.** Comparar filas, orden, fechas y rótulos exactos; valores a 2 decimales donde la rama aplica `round(2)` y cadenas con formato `.2f` (en ramas `[2]` y `[3]`, si se alcanza `round(d, 2)` sobre el diccionario, la referencia es el fallo). Véanse la [captura S5](../tests/fixtures/legacy/s5/meta.json) y los márgenes por etapa más abajo. [Input_File_DIV_Mac_Informe.py:3156–3186](../legacy/Input_File_DIV_Mac_Informe.py#L3156-L3186), [Input_File_DIV_Mac_Informe.py:3267](../legacy/Input_File_DIV_Mac_Informe.py#L3267), [Input_File_DIV_Mac_Informe.py:3524](../legacy/Input_File_DIV_Mac_Informe.py#L3524), [Input_File_DIV_Mac_Informe.py:4145–4149](../legacy/Input_File_DIV_Mac_Informe.py#L4145-L4149), [F2-016 · Paridad de extremos](../ROADMAP.md#L264-L265). |
| S5 · Condiciones para curvas `resume_IV` | W/m², °C, A, V y W | pendiente | pendiente | **Criterio inicial de F0.** Orden, selección, rótulos y columnas exactos (`Geff`, `Tcell`, `Voc`, `Isc`, `Potencia`, `Vm`, `Im` en la rama MVP), comparando valores antes de su presentación según la [captura S5](../tests/fixtures/legacy/s5/meta.json). La firma del 10 de diciembre se limita a tres magnitudes y una cadena. [Input_File_DIV_Mac_Informe.py:4675–4687](../legacy/Input_File_DIV_Mac_Informe.py#L4675-L4687), [Input_File_DIV_Mac_Informe.py:4747–4765](../legacy/Input_File_DIV_Mac_Informe.py#L4747-L4765), [F0-003 · Captura de fronteras](../ROADMAP.md#L149-L154). |
| S6 · Curvas I‑V del MVP en F0 y plataformas/ramas sin captura | A, V, W, %, °C, W/m² | pendiente | pendiente | **Criterio inicial de F0.** Fijar márgenes por plataforma y rama. La [captura S6](../tests/fixtures/legacy/s6/meta.json) permite comparar PE del MVP. Las referencias puntuales de `IV_R` cubren `Windows/AMD64` y `Linux/x86_64`. Otras plataformas como `Darwin/arm64` siguen fuera de ese replay. [capture_status.json:16–23](../tests/fixtures/legacy/capture_status.json#L16-L23), [replay.py:53–63](../backend/src/sunergy/replay.py#L53-L63). |
| S7 · Muestreo, medias y dispersión del bootstrap | V, A y W | pendiente | pendiente | **Sin captura con manifiesto.** El legacy deja la semilla sin fijar: por punto y magnitud extrae 3000 submuestras independientes de 12 valores con reemplazo. Criterio F0: comparar media de medias, desviaciones muestrales (`ddof=1`) y media recortada un 5 % en cada cola contra la distribución de repeticiones legacy sobre la misma entrada, verificando `P3 = V3 × I3`. [Input_File_DIV_Mac_Informe.py:8358–8402](../legacy/Input_File_DIV_Mac_Informe.py#L8358-L8402), [Input_File_DIV_Mac_Informe.py:8584–8607](../legacy/Input_File_DIV_Mac_Informe.py#L8584-L8607). |
| S7 · Ajuste polinómico del bootstrap | Pendiente en A/V, ordenada en A, extremos en V y A | pendiente | pendiente | **Sin captura con manifiesto.** Criterio F0: verificar sobre cada curva media los dos ajustes de grado 1 (últimos cuatro puntos y primer tercio), la prolongación de 95 puntos y comparar pendientes, ordenadas y `Voc`/`Isc` derivados contra la distribución de corridas legacy con manifiesto. [Input_File_DIV_Mac_Informe.py:8404–8413](../legacy/Input_File_DIV_Mac_Informe.py#L8404-L8413), [Input_File_DIV_Mac_Informe.py:8609–8618](../legacy/Input_File_DIV_Mac_Informe.py#L8609-L8618). |
| S8 · Pantalla | Según el valor mostrado | pendiente | pendiente | **Pendiente el DOM de la GIU.** La [captura de callbacks](../tests/fixtures/legacy/s8/meta.json) conserva datos previos al renderizado. El criterio exige igualdad de estructura, rótulos y orden respecto de la captura S8 de Fase 0, aplicando a cada dato mostrado el criterio de su magnitud y el formato de salida correspondiente. [Criterios de aceptación](../ROADMAP.md#L310-L368). |

#to-review — El criterio de bootstrap cambia de coincidencia con semilla fija a comparación de
estadísticos entre corridas. Las bandas de aceptación siguen pendientes hasta contar con
repeticiones independientes del legacy y captura con manifiesto en Fase 0.

La energía anual queda fuera del MVP. La serie horaria de potencia y el resumen de extremos se
comparan como tales. [Salidas de Fase I](../ROADMAP.md#L331-L335),
[Historia del dato:161–167](legacy-refactorizacion/02-historia-del-dato.md#L161-L167),
[Historia del dato:199–205](legacy-refactorizacion/02-historia-del-dato.md#L199-L205)

### S2 · POA — desviación tolerada en paridad CI (provisional)

La comparación de paridad de las cinco series `Poa_*` contra `g_2019_8760.csv` en
[test_poa_parity.py](../backend/tests/parity/test_poa_parity.py) sustituye la igualdad exacta
(`rtol=0`, `atol=0`) por el siguiente margen para la [captura S1–S4](../tests/fixtures/legacy/mvp/meta.json).

| Magnitud | Tolerancia | Motivo | Evidencia (CI GitHub Actions: Ubuntu y Windows; macOS pasa en `0`) | Fecha |
|---|---|---|---|---|
| S2 · `Poa_global`, `Poa_direct`, `Poa_diffuse`, `Poa_sky_diffuse`, `Poa_ground_diffuse` (`W/m²`) | `rtol = 1e-13`, `atol = 0.0` (peor caso medido `1,6e-15` relativo; margen elegido `1e-13`, ≈60× el peor caso observado y ≈450× `eps` de `float64`; mantiene exactitud en ceros) | Ruido de representación en `float64` entre plataformas, no divergencia de cálculo | 1) `Poa_global`: `max = 1.5916157281026244e-12` sobre `ref = 970.859077801146` (error relativo `1,6e-15`, ~7× `eps` de `float64`). 2) `Poa_direct`: `max = 1.59e-12` sobre `760.14` (igual, último bit). 3) `613–796` celdas afectadas de `8 760`, todas en el último bit; `zero_mask_eq=True` en todas y `non_finite=0`. | 2026-12-03 |

#to-review — Desviación tolerada provisionalmente (`rtol=1e-13`, `atol=0.0`) en S2 POA para
paridad multiplataforma en CI. Sigue pendiente la revisión formal de S2 en Fase II.

### S4 · `PE_` — desviación tolerada en paridad (provisional)

La comparación de paridad de la serie anual Faiman (`combination="F"`) en
[test_pe_parity.py](../backend/tests/parity/test_pe_parity.py) ejecuta la cadena moderna completa
`S0 → S1 → S2 → S3 → S4` en memoria desde `tmy.csv` contra `PE_2019_8760.csv` (8 760 filas,
11 columnas nombradas + índice `Time`):

| Magnitud | Tolerancia | Motivo | Evidencia medida | Fecha |
|---|---|---|---|---|
| S4 · `Year`, `Month` (calendario) | `rtol = 0.0`, `atol = 0.0` | Igualdad exacta de enteros de calendario | `max_abs = 0`, `mismatches = 0` sobre 8 760 filas. | 2026-12-03 |
| S2 · `Poa_global` (`W/m²`) | `rtol = 1e-13`, `atol = 0.0` | Reutiliza el criterio S2 POA + lectura legacy de `g_` sin `float_precision="round_trip"` | `max_abs = 2.2737367544323206e-13` (rel `2.2203e-16`, 490/8 760 celdas en último bit), `zero_mask_eq = True`, `non_finite = 0`. | 2026-12-03 |
| S3 · `T_Feinman` (`°C`) | `rtol = 1e-12`, `atol = 1e-12` | Tolerancia aprobada de S3 Faiman en manifiesto térmico | `max_abs = 7.1054273576010019e-15` (rel `1.9718e-16`, 293/8 760 celdas en último bit), `non_finite = 0`. | 2026-12-03 |
| S4 · `Gamma_F` (V²), `AF`, `Voc_F`, `Vmax_F` (V), `Pmax_F` (W) | `rtol = 1e-9`, `atol = 0.0` | Cubre el peor error relativo observado en `ubuntu-latest` con un margen de ≈1.95× y conserva los ceros exactos. | Cinco mediciones de CI en la tabla siguiente. | 2026-12-03 |
| S4 · `Isc0_F`, `Imax_F` (A) | `rtol = 1e-13`, `atol = 0.0` | Criterio original de macOS arm64. | `Isc0_F` rel `6.00e-16` (abs `5.33e-15` A), `Imax_F` rel `4.17e-16` (abs `3.55e-15` A). | 2026-12-03 |

El `rtol` anterior de `1e-13` para las siete columnas eléctricas se derivó de una sola plataforma,
macOS arm64, cuyo peor caso fue `6.07e-16` en `Gamma_F`. La relectura de `g_` por el legacy sin
`round_trip` explicó la desviación local de 1 ULP. Con la entrada `g_` tal como la leyó el legacy,
las 11 columnas coincidieron exactamente en esa plataforma. CI informó fallos de paridad en Linux
y Windows. Las cifras aportadas para esta derivación se midieron en `ubuntu-latest`.

| Columna | Fila | Desviación absoluta | Referencia | Desviación relativa |
|---|---:|---:|---:|---:|
| `Gamma_F` | 156 | `2.701e-11` | `0.05264148728294258` | `5.13e-10` |
| `AF` | 156 | `9.228e-10` | `1.7982271808065526` | `5.13e-10` |
| `Voc_F` | 426 | `5.363e-9` | `27.957670595304855` | `1.92e-10` |
| `Vmax_F` | 426 | `4.306e-9` | `22.44659249539147` | `1.92e-10` |
| `Pmax_F` | 2848 | `1.960e-9` | `81.62115716920579` | `2.40e-11` |

Causa raíz (medida en macOS arm64, 2026-12-03): no es la lectura de `g_` ni el POA. El cálculo S4 de estas columnas parte de `fit_cec_sam` (solver iterativo SAM/SSC de pvlib), cuyo `a_ref_v` puede variar entre plataformas. Un desplazamiento de `±5.13e-10` relativo en `a_ref_v` reproduce las cinco desviaciones de CI (`Gamma_F`/`AF` fila 156 `5.13e-10`; `Voc_F`/`Vmax_F` fila 426 `1.92e-10`; `Pmax_F` fila 2848 `2.40e-11`) y deja `Isc0_F`/`Imax_F` en `0`, porque no dependen del ajuste. Perturbar `Poa_global` en `±1e-13` solo mueve `Gamma_F`/`AF` a `6e-16` y `Voc_F`/`Vmax_F` a `5e-15`. Leer `g_` con `round_trip` solo da ≤`6.1e-16`. Es ruido numérico legítimo del ajuste, no un defecto; `Isc0_F`/`Imax_F` mantienen `1e-13` con evidencia en contra de un criterio único.

El doble del peor caso (`2 × 5.13e-10`) da `1.026e-9`. Redondeado a una cifra significativa,
el límite solicitado queda en `1e-9`, equivalente a aproximadamente `1.95×` el peor caso.

#to-review #to-review-fase2 — El nuevo límite provisional de S4 cubre las cinco columnas con
desviación medida en Ubuntu. Sigue pendiente la revisión formal de S4 en Fase II.

### S5 · `resume_df` y `resume_IV` — desviación tolerada en paridad (provisional)

La comparación de paridad de S5 (`combination="F"`, selección `[1]`, meses `1..12`, filtrado de
ceros/NaN con 4 407 filas válidas) en
[test_summary_parity.py](../backend/tests/parity/test_summary_parity.py) ejecuta la cadena moderna
completa `S0 → S1 → S2 → S3 → S4 → S5` en memoria desde `tmy.csv` contra la captura
[meta.json S5](../tests/fixtures/legacy/s5/meta.json) (`resume_df.csv`: 10 filas × 6 columnas = 60
campos; `resume_IV.csv`: 5 filas × 8 columnas = 40 campos):

| Magnitud | Tolerancia | Motivo | Evidencia medida (macOS arm64 y CI Ubuntu) | Fecha |
|---|---|---|---|---|
| S5 · `resume_df.csv` · rótulos (`Parametros Electricos`, `Valor_Operacional`, `Fechas`) y numéricos (`Valores`, `Temperaturas[C°]`, `Irradiancia_Efectiva`) | `rtol = 0.0`, `atol = 0.0` (igualdad exacta en los 60 campos) | Redondeo legado `frame.round(2)` y cadenas `.2f` sin cambio de fila ni de borde `.xx5` (distancia mínima medida `0.01124` en `29.10511 * 100`) | `max_abs = 0.0`, `mismatches = 0` en las 10 filas × 6 columnas (`S0 → S5` y `PE_2019_8760.csv → S5`). | 2026-12-03 |
| S5 · `resume_IV.csv` · `Condiciones` (rótulos y orden) | Igualdad exacta (5/5 filas) | Reproducción literal del orden y rótulos heredados (incluyendo `B-05` `"Temperatura Minima"`) | `5/5` rótulos exactos en el mismo orden. | 2026-12-03 |
| S5 · `resume_IV.csv` · `Geff` (`W/m²`) | `rtol = 1e-13`, `atol = 0.0` (peor caso medido `1.1591e-16` relativo / `1.1369e-13` W/m²; margen `1e-13`, ≈860× el peor medido y ≈60× la propagación CI de `S2 POA`) | Reutiliza el criterio S2/S4 `Poa_global`; 1 ULP al releer `g_2019_8760.csv` en legacy sin `round_trip` y ruido `float64` multiplataforma de `S2 POA`; desde `PE_2019_8760.csv` con `round_trip` coincide a `0` | Peor caso medido en `S0 → S5`: fila 3 (`Temperatura maxima`, `2019-01-07 12:30:00-06:00`), `cand = 980.7964383061843`, `ref = 980.7964383061844`, `abs = 1.1368683772161603e-13`, `rel = 1.159127758640222e-16`, `non_finite = 0`. | 2026-12-03 |
| S5 · `resume_IV.csv` · `Tcell` (`°C`) | `rtol = 1e-12`, `atol = 1e-12` | Tolerancia aprobada de S3 Faiman en manifiesto térmico | `max_abs = 0.0`, `max_rel = 0.0` en `S0 → S5` y en `PE_2019_8760.csv → S5` (`non_finite = 0`). | 2026-12-03 |
| S5 · `resume_IV.csv` · `Isc`, `Im` (`A`) | `rtol = 1e-13`, `atol = 0.0` | Conserva el margen original frente a la posible propagación de 1 ULP en `S2 POA` (no ampliado). | En macOS arm64, `max_abs = 0.0`, `max_rel = 0.0` en las 5 filas de cada columna (`non_finite = 0`) en `S0 → S5` y en `PE_2019_8760.csv → S5`. | 2026-12-03 |
| S5 · `resume_IV.csv` · `Voc` (V), `Potencia` (W), `Vm` (V) | `rtol = 7e-11`, `atol = 0.0` (solo `S0 → S5` caso MVP medido; `2026-12-03`: `1e-13` en `Voc`, `6e-12` en `Potencia`/`Vm`) | Firma acotada de Edgar (2026-12-10, relay `20261210-105433-6316`): ≈2.11× el peor error relativo medido en dos corridas (`3.3098503e-11`). No amplía otras magnitudes ni la comparación aislada. | Peor relativo medido en dos corridas para el caso MVP `S0 → S5`: `3.3098503e-11` (relay `20261210-105433-6316`). Se conserva debajo la medición histórica del run Ubuntu `47100668494` (`2026-12-03`, fila 0). La cadena aislada desde `PE_2019_8760.csv` exige igualdad exacta (`0 / 0`). | 2026-12-10 |

Run de Ubuntu `47100668494`, cifras reportadas en el encargo para la fila 0 (`Potencia Maxima`):

| Magnitud | Candidato | Referencia | Desviación absoluta | Desviación relativa |
|---|---:|---:|---:|---:|
| `Potencia` | `231.27719597563117` W | `231.27719597626168` W | `6.305072020040825e-10` W | `2.7261970180094964e-12` |
| `Vm` | `24.986924019587278` V | `24.986924019655397` V | `6.8119732077320805e-11` V | `2.726215200547933e-12` |

Con `atol=0`, se calcula `abs(candidato - referencia) / abs(referencia)`. En 2026-12-03,
dos veces el mayor cociente reportado en Ubuntu `47100668494` (`5.452430401095866e-12`) dio
`6e-12` (≈2.20×) para `Potencia` y `Vm`. Posteriormente, con el máximo relativo medido de
`3.3098503e-11` en dos corridas (relay `20261210-105433-6316`), Edgar aprobó el `2026-12-10` la
firma acotada `rtol = 7e-11`, `atol = 0.0` (`2 × 3.3098503e-11 = 6.6197006e-11`, redondeado a
`7e-11`, ≈2.11×) **exclusivamente** para `Voc`, `Potencia` y `Vm` de S5 en `S0 → S5` (caso MVP
medido). La deriva de `fit_cec_sam` descrita en S4 se propaga a estas magnitudes.

#to-review #to-review-fase2 — El límite aprobado (`rtol = 7e-11`, `atol = 0.0`, `2026-12-10`) aplica
solo a `Voc`, `Potencia` y `Vm` en `S0 → S5` (caso MVP medido); no amplía `Isc`, `Im`, `Geff`,
`Tcell`, `resume_df.csv` ni la comparación aislada `PE_2019_8760.csv → S5`. La revisión cruzada de
los criterios provisionales de S5 sigue pendiente y no implica `APTO F2`. Los metadatos de S5 fijan
la integridad de los archivos por bytes.

### S6 · Curva PE del MVP — residuo de un diodo sobre la captura (provisional)

El test de S6 evalúa el residuo implícito de la ecuación de un diodo con los parámetros De Soto
calculados en la plataforma de ejecución y los 500 pares `(V, I)` de `PE_figure.json`.
El máximo reportado en el run de Ubuntu `47100668494` fue `2.8410493443931095e-08` A, frente
al límite anterior de `1e-10` A. Dos veces el máximo da `5.682098688786219e-08` A.
Redondear hacia arriba a una cifra significativa da el nuevo límite absoluto
`max(abs(residuo)) < 6e-8 A` (≈2.11×).
[test_pe_curve_parity.py](../backend/tests/parity/test_pe_curve_parity.py)

#to-review #to-review-fase2 — El límite cubre el residuo al aplicar un ajuste de otra plataforma
a los puntos capturados. La ruta aislada `S5 → S6` vuelve a calcular `fit_cec_sam` y usa los mismos
límites por magnitud que `S0 → S6` para los 500 pares `(V, I)`, en lugar de exigir además igualdad
exacta de coordenadas. La tabla PE redondeada sigue exigiendo igualdad exacta.

### S5/S6 · Evidencia de sensibilidad por barrido de `a_ref_v` (no criterio)

Método: `backend/tests/parity/test_a_ref_sweep.py` (prueba de sensibilidad, no de paridad ni
criterio de tolerancia) perturba `a_ref_v` de `fit_cec_sam` en ±1e-9 relativo con 21 puntos y
registra la desviación máxima frente a la captura (S5 relativa, S6 absoluta).
Medición ejecutada por el dueño (sin sandbox). **Esta tabla queda únicamente como evidencia de
sensibilidad y no constituye un criterio aplicado**: en S5 rige la firma acotada de Edgar
(`2026-12-10`, `rtol = 7e-11, atol = 0.0` solo para `Voc`, `Potencia`, `Vm` en `S0 → S5`) y en S6
rigen los márgenes vigentes de `028806c` (`2026-12-03`).

| Etapa | Magnitud | Peor medido | Estimación 2× (solo evidencia, no criterio) |
|---|---|---:|---:|
| S5 | `Voc`, `Potencia`, `Vm` | rel `6.450e-11` | `2e-10` (no aplicada) |
| S5 | `Isc`, `Im` | `0` | `1e-13` |
| S6 | curva V (`dV`) | abs `3.622e-08` | `8e-8` (no aplicada) |
| S6 | curva I (`dI`) | abs `2.848e-09` | `6e-9` (no aplicada) |
| S6 | `v_mp` (`dV_mp`) | abs `3.632e-07` | `8e-7` (no aplicada) |
| S6 | `i_mp` (`dI_mp`) | abs `1.417e-07` | `3e-7` (no aplicada) |
| S6 | `p_mp` (`dP_mp`) | abs `2.684e-07` | `6e-7` (no aplicada) |

#to-review-fase2 — Evidencia de sensibilidad del barrido de `a_ref_v` conservada sin aplicación
como criterio; la paridad activa usa los límites aprobados de S5 (`2026-12-10`) y S6 (`2026-12-03`).

## Regla de no finitos

Cada `NaN` debe aparecer en la misma posición en ambos lados. Un no finito presente en un solo
lado hace fallar la comparación.

## Cómo se registra una tolerancia usada

Cada diferencia distinta de cero que entra dentro de la tolerancia aplicada se registra
automáticamente en `ComparisonResult.tolerated_deviations` (`ToleratedDeviation`: magnitud,
identificador de registro, índice, unidad, valor esperado, valor obtenido, desviación absoluta y
relativa, y tolerancia aplicada `atol`/`rtol`/límite) sin cambiar el veredicto (`APTO` si no hay
problemas). El consumidor [replay_backend.py:15–89](../scripts/replay_backend.py#L15-L89) (para `IV_R` y el bloque térmico aprobado) imprime cada
desviación tolerada por `stderr` y la incluye en el informe JSON (`tolerated_deviations`), de modo
que pueda citarse al cerrar un módulo. Una desviación sistemática abre un hallazgo, aunque cumpla el
límite. [regression.py:101–170](../backend/src/sunergy/regression.py#L101-L170),
[replay.py:66–161](../backend/src/sunergy/replay.py#L66-L161)

## Aprobación del dueño (2026-12-03)

El dueño autorizó, para las **tareas de Fase I**, usar los márgenes derivados del peor caso medido que
documenta este fichero, con estas condiciones:

1. **Alcance acotado:** la aprobación cubre solo las filas cuyo `rtol`/`atol` está derivado de un peor caso
   medido y escrito en este fichero. Las filas marcadas `pendiente`, que exigen captura con manifiesto que
   todavía no existe, **no quedan aprobadas por esta nota**; inventarles un margen sería relajar la
   tolerancia para que pase una prueba, que es lo que el método prohíbe.
2. **Reportable, no silenciosa:** toda diferencia distinta de cero dentro del margen sigue registrándose en
   `ComparisonResult.tolerated_deviations` con valor esperado, obtenido, desviación y límite aplicado. La
   paridad tolerada se reporta; no se oculta.
3. **Revisión en Fase II obligatoria:** cada margen aprobado aquí lleva la marca `#to-review-fase2` y debe
   recalcularse cuando exista captura certificada de la etapa, no heredarse sin revisión.
4. **Unidad explícita:** el margen se lee en la unidad de la magnitud, tal como declara la tabla; una
   comparación entre magnitudes de distinta unidad abierta un hallazgo, no una tolerancia.

**Lo que esta aprobación no significa:** no dice que la física sea correcta, ni que el resultado sea
utilizable en producción. Dice que dos ejecuciones del mismo cálculo, una por el legacy y otra por el código
nuevo, no deben diferir más de lo que la aritmética de punto flotante explica.

### Firma acotada de Edgar (2026-12-10)

- **Fecha efectiva:** `2026-12-10` (relay `20261210-105433-6316`).
- **Alcance estricto:** `rtol = 7e-11`, `atol = 0.0` **únicamente** para `Voc`, `Potencia` y `Vm` de
  S5 (`resume_IV.csv`) en la cadena completa `S0 → S5` del caso MVP medido, a partir del máximo
  relativo observado en dos corridas (`3.3098503e-11`).
- **Exclusiones:** no amplía `Isc`, `Im`, `Geff`, `Tcell`, `resume_df.csv`, la comparación aislada
  `PE_2019_8760.csv → S5` (que conserva igualdad exacta `0 / 0`), S4 ni S6. Queda sujeta a
  `#to-review-fase2` y no declara `APTO F2`.

## Vigencia

Los límites aprobados rigen para las versiones de pvlib, pandas y NumPy fijadas en el manifiesto de
cada captura. El replay de `IV_R` también comprueba las versiones de PySAM y SciPy. Si cambia alguna
de esas versiones, se recalibra la tabla con evidencia de la nueva captura.
[manifest.json I‑V:15–20](../tests/fixtures/legacy/iv_r/captured/manifest.json#L15-L20),
[manifest.json térmico:15–32](../tests/fixtures/legacy/thermal/captured/manifest.json#L15-L32),
[replay.py:164–186](../backend/src/sunergy/replay.py#L164-L186)
