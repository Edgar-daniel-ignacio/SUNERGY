# SUNERGY

SUNERGY desarrolla una aplicación técnica, económica y financiera para proyectos
fotovoltaicos. La entrega actual permite explorar el comportamiento de un módulo
PV en Temixco y reproducir resultados seleccionados del panel legado. Consulta
[el tablero](KANBAN.md) para conocer el alcance de cada dictamen y las pruebas
pendientes. La verificación científica y la evaluación con mediciones tienen
[criterios propios](docs/reproduction.md#separate-acceptance-questions).

[Guía de colaboración](AGENTS.md) · [Documentación por tarea](docs/README.md) · [Criterios de V1](ROADMAP.md)

**[Mapa interactivo del backend](docs/mapas/backend.html)** · [Cómo consultarlo](docs/mapas/README.md) · [Ontología S0–S8](docs/mapas/ontologia.json)

Abre el HTML localmente en el navegador. Selecciona una etapa para ver sus
entradas, salidas y enlaces al código. Usa **Explain** para consultar la lógica
y las pruebas que la respaldan.

## Del clima y el módulo a Dash

| Tramo | Qué hace |
|---|---|
| **Entradas → S0–S1** | Sitio y placa del módulo (preset, manual o catálogo CEC), más clima de un CSV o de NSRDB. |
| **Motor Python → S2–S7** | Irradiancia en el plano del módulo (S2), temperatura (S3), serie eléctrica anual (S4), resúmenes y extremos (S5), curvas I–V (S6) y corrección opcional a partir de mediciones (S7). |
| **Resultados → Dash (S8)** | Controles, tablas y gráficos de resultados, incluidas las vistas de serie anual y voltaje–corriente. |

En `GIU_Final_Presetacion.py` el flujo dependía de los callbacks de Dash y de
archivos intermedios. Ahora `sunergy.application.run_pipeline` encadena S0–S7 en
memoria y Dash se ocupa de recoger entradas y presentar resultados. El cambio
de flujo conserva las ecuaciones del MVP. Next.js quedó congelado.
[Mapa de controles F3-002](docs/mapas/f3-002-controles-legacy.md) ·
[Implicaciones y evidencia de reproducción](docs/implicaciones.md).

## Arranque reproducible de Temixco

Desde la raíz de un clon, usa **uv** con **Python 3.12**. El proyecto admite
Python 3.12 y 3.13 (`>=3.12,<3.14`). La primera sincronización puede requerir
red para obtener el intérprete o las dependencias fijadas en `uv.lock`.
[Configuración del proyecto](pyproject.toml).

```sh
uv sync --locked --python 3.12
uv run --locked --offline --no-sync python -m frontend_dash.app
```

1. Abre en el navegador la dirección local que imprime Dash. Selecciona
   **Por defecto: Prueba(Temixco)** y un solo módulo para el sitio
   `18.84045, -99.23625` (latitud, longitud).
2. En clima elige **TMY** (60 min) y **Archivo CSV local (alternativo)**.
   Carga manualmente el [fixture TMY versionado](tests/fixtures/legacy/tmy/raw/tmy.csv).
   Esta ruta usa clima congelado y funciona sin credenciales de NREL.
3. Configura inclinación `18.84045°` y azimut `180°` (la orientación automática
   de Temixco da los mismos ángulos). Selecciona solo **Faiman** con `U0 = 25`
   y `U1 = 6.84`, meses 1–12 y **PE · Prueba Estándar**, con S7 desactivada.
4. Pulsa **Ejecutar simulación**. El caso llega hasta S6 y alimenta las vistas
   S8 de Dash con gráficos de serie anual, distribución y voltaje–corriente.

Para descargar clima en vivo, configura `NREL_API_KEY` y `NREL_API_EMAIL`
solo en el entorno del servidor antes de arrancar Dash. Elige **NREL/NSRDB**
como origen. La descarga requiere red y admite TMY a 60 min y SY a 60 o 30 min.
[Registro de verificación de Dash con NSRDB](docs/implicaciones.md).

## Tests y comprobaciones

Después de sincronizar el entorno, ejecuta desde la raíz en PowerShell
(Windows) o en una terminal de macOS o Linux. La suite incluye el motor y
Dash. Informa las omisiones, por ejemplo si falta el libro privado.

```text
uv run --locked --offline pytest
uv run --locked --offline ruff check .
uv run --locked --offline ruff format --check .
uv run --locked --offline mypy
uv run --locked --offline python scripts/check_repository.py
uv run --locked --offline python scripts/check_docs.py
uv run --locked --offline python scripts/backend_map.py
uv run --locked --offline python scripts/check_llamadas.py
uv run --locked --offline python scripts/smoke_dash.py
```

[check_docs.py](scripts/check_docs.py) valida los enlaces locales en línea de
las guías y los documentos mantenidos, incluidos rangos de líneas y anclas.
Usa rutas relativas con `/`. El verificador admite títulos opcionales en enlaces
de una línea. Excluye ejemplos de código, enlaces de referencia y HTML.
Comprueba los seis campos de metadatos de la hoja de ruta, el tablero,
[el catálogo](docs/README.md) y los documentos que este enlaza directamente
en `docs/` y `docs/mapas/`. También revisa los enlaces y metadatos de la
[investigación original](docs/legacy/README.md). Los planes archivados, las
auditorías fechadas y el material suministrado quedan fuera de esta prueba.
Los dos mapas se comprueban por separado.

La prueba de arranque levanta Dash en un puerto local y comprueba el HTML de
Dash, los identificadores de los controles y el registro del callback.
Para comparar los datos de S8 usa
`uv run --locked --offline pytest frontend_dash/tests/test_s8_parity.py`.
La [paridad de pantalla](ROADMAP.md#L317-L324) requiere evidencia adicional.

El [script POSIX](scripts/check_local.sh) sigue como atajo para pytest, Ruff y
mypy. En CI, `uv run --locked --offline mypy frontend_dash` informa errores
por separado hasta que se corrijan. La comprobación estricta del motor,
sus pruebas y los scripts sigue siendo obligatoria.
Consulta también [la verificación HTTP](#mantenimiento-del-contrato-http) y
[el replay](#legacy-reference-replay) con las referencias de la plataforma.

### Mantenimiento del contrato HTTP

FastAPI es la fuente del esquema OpenAPI y el cliente TypeScript se genera a
partir de ese contrato. Desde la raíz, verifica ambos artefactos con estos
comandos si trabajas en la API o en el cliente Next.js congelado.

```sh
uv run --locked --offline python scripts/export_openapi.py --check
npm --prefix frontend run api:check
```

Para regenerarlos tras un cambio de contrato, ejecuta
`uv run --locked python scripts/export_openapi.py` y
`npm --prefix frontend run api:generate`.

## Legacy reference replay

After installing the locked application dependencies, compare modern outputs to
the fixed, independently captured references without network access:

```text
uv run --locked --offline python scripts/replay_backend.py
uv run --locked --offline pytest backend/tests/test_model.py backend/tests/test_thermal.py
uv run --locked --offline python scripts/check_repository.py
```

The I–V replay requires a captured Windows or Linux x86-64 reference. On other
platforms report that gap without substituting a different reference.
Replay selects I–V references by captured OS/architecture, verifies source,
environment and artifact identity, and reports case/point comparisons. Thermal
tests compare every captured temperature. These commands do not regenerate the
expected outputs. Their supported scope and comparison rules are in
[reproduction](docs/reproduction.md); missing capabilities are in
[coverage](docs/legacy_backend_coverage.md).

Fresh original-source capture is a separate operation. Inspect the selected
legacy body's side effects and wrapper first. Create the hash-locked capture
environment once (Windows commands below; on Unix use `bin/python` in place of
`Scripts/python.exe`):

```text
uv venv .local/legacy-iv-env --python 3.12
uv pip sync --python .local/legacy-iv-env/Scripts/python.exe config/legacy-capture/requirements.txt --require-hashes
.local/legacy-iv-env/Scripts/python.exe scripts/capture_legacy_iv.py --inputs tests/fixtures/legacy/iv_r/captured/inputs.json --output .local/runs/iv-r-replay
.local/legacy-iv-env/Scripts/python.exe scripts/capture_legacy_iv.py --inputs tests/fixtures/legacy/iv_r/captured_alternate/inputs.json --output .local/runs/iv-r-alternate-replay
.local/legacy-iv-env/Scripts/python.exe scripts/capture_legacy_thermal.py --inputs tests/fixtures/legacy/thermal/captured/inputs.json --output .local/runs/thermal-replay
```

Use a new output directory for each execution; runners refuse replacement. Initial
installation needs network; sync can add `--offline` after dependencies are cached.
Wrappers execute selected unchanged AST bodies in isolated subprocesses with
Python networking blocked. Review the resulting manifests and raw-output hashes
against the same-platform references; timestamps and output paths vary. Never
replace a fixed oracle merely because a modern comparison fails. These limited
kernel captures do not recover the historical runtime or original measurements.
