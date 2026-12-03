# Implicaciones

> Registro de lo que **realmente** cambió al sanear el código, escrito **después** del filtro.
> Se rellena al cerrar cada módulo, nunca antes: escribir la justificación antes de auditar
> contamina al auditor.
>
> Un módulo rechazado no deja entrada aquí.

## Formato

```
## <ID> — <título en una línea>

- **Qué se encontró.** El comportamiento del legacy, con su fichero:línea o su captura.
- **Qué se hizo.** Reproducido, corregido o separado. Nunca "mejorado" sin decirlo.
- **Qué implica.** A quién afecta, qué números cambian y cuáles no.
- **Qué queda para la Parte II.** Lo que pertenece a la corrección física o matemática.
- **Evidencia.** Test, captura o comparación que lo demuestra.
```

## Reglas

- Una entrada por defecto tocado o por decisión que cambie comportamiento.
- Si el defecto se **reproduce** para mantener paridad, se dice explícitamente.
- Si se **corrige**, se dice por qué no rompe la comparación del caso MVP.
- Sin cifras inventadas: si no se midió, no se escribe.

---

<!-- Las entradas empiezan aquí al cerrar el Módulo B1. -->

## B-06 — El modo INSERT del legacy descarta las entradas manuales y devuelve el preset de 250 W

- **Qué se encontró.** En el panel legacy, al elegir `INSERT` (`legacy/GIU_Final_Presetacion.py:680-681`, `toggle_inputs`) se vacían los 11 campos para entrada manual del usuario, pero los 30 puntos de llamada de los callbacks `electric_parameters` (`:1214-1280` y `:4642-5001`), `IV_Corrct` (`:3868-3870`) y `Tabla_R_Boots` (`:4114-4116`) invocan `input.Placa_Prueba(Pmax0, Vmax60, Imax0, Voc0, Isc0, alpha, beta, deltha, cells_in_series, temp_ref, celltype)`. Dentro de `Placa_Prueba` (`legacy/Input_File_DIV_Mac_Informe.py:982-1015`), los 11 argumentos recibidos se ignoran y se sobrescriben con los literales del módulo de prueba (`Pot=250`, `Vm=30.12`, `Im=8.30`, `Voc=37.85`, `Isc=8.65`, `alpha=0.01`, `beta=-0.31`, `gamma=-0.5`, `Numero_celda=60`, `Tempref=25`, `Tc="polySi"`), devolviendo siempre `cells_in_series=60.0` (float) más `A=1.33`, `Boltzmann` y `Elementary_charge`. Ejecutando `Placa_Prueba` vía AST sin editar `legacy/` (`scripts/capture_legacy_s0_insert.py --inputs tests/fixtures/legacy/s0/insert_inputs.json --output tests/fixtures/legacy/s0/insert_b06`) se capturó que dos entradas manuales distintas (`570 W / 66 celdas / monoSi` y `340 W / 72 celdas / monoSi`) devuelven exactamente los mismos 250 W del preset (`tests/fixtures/legacy/s0/insert_b06/outputs.json:155-278`).
- **Qué se hizo.** **Corregido** (defecto técnico, no físico) mediante separación explícita entre el preset y la entrada manual en `backend/src/sunergy/plate.py`: `PresetPlateInput` (`:98-104`) y `build_preset_plate` / `build_preset_bundle` (`:231-282`) conservan los valores de `PRUEBA_TEMIXCO_RAW` (`:41-59`), mientras `ManualPlateInput` (`:114-149`) y `build_manual_plate` (`:285-306`), despachados por `build_plate` / `build_plates` / `build_c06_plates` (`:421-450`), construyen `Placa` y el diccionario C-06 conservando los 11 campos suministrados por el usuario (normalizando `cells_in_series` a `int`). *(Nota: esta separación nació implementada desde F2-001 en `plate.py:285-306`; F2-004 aporta la captura ejecutada del `INSERT` legacy y fija la prueba de regresión/paridad.)*
- **Qué implica.** Quien seleccione entrada manual (`kind="manual"` / equivalente a `INSERT`) obtiene ahora su propia placa (1 o 2 módulos) en `Placa` y `C-06` en lugar de quedar silenciosamente reemplazado por 250 W / 60 celdas / `polySi` / 25 °C. **No rompe la comparación del caso MVP**: el caso MVP utiliza el modo preset `Prueba(Temixco)` (`SELEC` / `kind="preset"`), cuya ruta (`build_preset_plate` / `build_preset_bundle`) sigue devolviendo exactamente las 14 claves del preset (`tests/fixtures/legacy/s0/s0_placa_temixco.json`).
- **Qué queda para la Parte II.** B-06 queda resuelto en S0 como defecto técnico; permanecen para revisión física/contractual en Parte II el área fija heredada (`A = 1.33 m²` en `legacy/Input_File_DIV_Mac_Informe.py:1010` y `backend/src/sunergy/plate.py:32`) y la semántica de temperatura de referencia del catálogo CEC (`IN-02`, `plate.py:309-345`).
- **Evidencia.** Captura aislada en `tests/fixtures/legacy/s0/insert_b06/` (`inputs.json`, `outputs.json`, `meta.json` generados por `scripts/capture_legacy_s0_insert.py`, sin modificar `legacy/`); prueba de captura y regresión en `backend/tests/parity/test_insert_b06_parity.py`; paridad del preset intacta en `backend/tests/parity/test_preset_parity.py` (14/14 claves).
