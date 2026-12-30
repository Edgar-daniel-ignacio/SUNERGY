---
role: ExecPlan del encargo 20261203-184158-3688
read_scope: Capturas S5/S6 de Temixco y diagnóstico de CI
authority: Registro de ejecución y procedencia
verify: scripts/capture/capture_s5_s6.py y backend/tests/test_manifest_conformance.py
---

# Captura legacy S5 y S6 de Temixco

Capturar los resúmenes S5 y las tablas y figuras PE/VE del callback S6 para
el MVP F0-003. Diagnosticar CI con las entradas disponibles. Cada referencia
requiere manifiesto conforme, huella verificada y bytes idénticos en otra
ejecución aislada. Paridad con el motor y auditoría cruzada quedan pendientes.

1. Revisar el script AST anterior, [F0-003](../../ROADMAP.md#L149-L154) y [B6/B7](../../ROADMAP.md#L258-L291) de la hoja de ruta, cobertura S5/S6, fuentes
   y CaptureManifest.
2. Verificar fuentes y PE_2019_8760.csv contra el manifiesto del MVP, ejecutar
   S5/PE/VE y depositar únicamente resultados con contenido.
3. Ejecutar CI en memoria con el libro original abierto en lectura. Mantener
   mediciones y sus valores derivados fuera de los fixtures.
4. Repetir en un directorio nuevo. Validar manifiestos, artefactos, código y
   repositorio.

Git está prohibido por el encargo. La revisión indicada procede del manifiesto
MVP y las fuentes se comprueban por hash. El entorno existente requiere
`-EB` para ignorar el PYTHONPATH de Python 3.14 y evitar escribir bytecode.
El sandbox rechazó escribir en `.agents/plans/`; este registro está en
`plans/`. El libro externo se abre por ruta absoluta en lectura desde un
directorio aislado dentro del repositorio.

## Resultados y evidencia

Desde la raíz del repositorio, con `legacy_python` apuntando a
`/Users/edgar/.hermes/cache/scratch/con-legacy/.venv/bin/python` y
`workbook` a `/Users/edgar/PycharmProjects/Proyecto_GIU/Edi_GIu/Uploaded_.xlsx`:

- `"$legacy_python" -EB -u scripts/capture/capture_s5_s6.py --ci-workbook "$workbook"`
  salió con código 0. Python 3.11.14, pvlib 0.15.0, NumPy 2.4.6, pandas 3.1.2
  y PySAM 7.1.1.post1. El filtro legacy conservó 4 407 de 8 760 registros.
  Pandas avisó que el redondeo de `resume_df` no afecta las fechas.
- `"$legacy_python" -EB scripts/capture/capture_s5_s6.py --verify` salió con
  código 0 y comparó 2 salidas S5 y 4 S6 byte por byte.
- `uv run --locked --offline --no-sync pytest -q -s backend/tests/test_manifest_conformance.py backend/tests/test_capture_mvp.py`
  imprimió «7 manifiestos validados (capture=5, asset=2) · 0 rechazados» y
  «4 passed in 0.09s». Una comprobación con `verify_capture_artifacts`
  también verificó las huellas, columnas, dimensiones y conjunto exacto de
  archivos para ambos manifiestos.
- `uv run --locked --offline --no-sync python scripts/check_repository.py`
  imprimió «Configuration, preserved evidence, legacy hashes, and import boundaries pass».
- `uv run --locked --offline --no-sync python scripts/replay_backend.py`
  se detuvo en arm64 con «No independent IV_R reference for this processor
  architecture». La comprobación capturada de S5/S6 se ejecutó con `--verify`.
- `ruff check`, `ruff format --check` y `mypy`, ejecutados con el mismo
  prefijo de uv sobre el capturador, pasaron. Los equivalentes globales
  fallaron únicamente en `backend/src/sunergy/correction.py`: tres E501,
  un archivo que requiere formato y un error de asignación de tupla.
  Se dejó ese archivo intacto.

| Artefacto | Dimensiones |
|---|---|
| `s5/resume_df.csv` | 10 filas × 6 columnas |
| `s5/resume_IV.csv` | 5 filas × 8 columnas |
| `s6/PE_table.csv` | 5 filas × 8 columnas |
| `s6/PE_figure.json` | 10 trazas, 505 pares voltaje/corriente |
| `s6/VE_table.csv` | 6 filas × 5 columnas |
| `s6/VE_figure.json` | 12 trazas, 606 pares voltaje/corriente |

La prueba CI tomó `Irrad1` y la media aritmética de `Temp1` y `Temp2`
de la primera fila de datos de `Info` (fila 2 de Excel) como entradas del
callback en W/m² y °C. El capturador adaptó únicamente la resolución de
`Uploaded_.xlsx` y `Uploaded_.csv` para que pandas leyera los originales.
CI sin corrección con `[1]` abrió también el CSV homónimo que ya existía
junto al libro. Su vinculación con el libro y con el preset no se comprobó.
M2 y M2N se ejecutaron con `Promedio` y `Medidos`. Las ejecuciones que
devolvieron valores de medición o sus derivados se mantuvieron en memoria.

| Ruta CI | Resultado observado |
|---|---|
| `[1]`, sin corrección | 30 filas × 6 columnas, 62 trazas, 7 674 puntos |
| `[1, 2]`, sin corrección | `KeyError: 'Pmax_S'` en `resume_df`, línea 3327 de `Input_File_DIV_Mac_Informe.py`. La serie S4 MVP es Feinman. |
| `[1]`, M2 | 6 filas × 2 columnas, 62 trazas, 10 674 puntos |
| `[1]`, M2N | 6 filas × 2 columnas, 62 trazas, 10 674 puntos |

Pendiente de auditoría cruzada. La siguiente captura CI requiere un libro
redistribuible con identidad de módulo acreditada y, para `[1, 2]`,
una serie S4 que incluya también el modelo térmico Sandia. Quedan pendientes
las variantes fuera del caso MVP y las comparaciones contra el motor.
