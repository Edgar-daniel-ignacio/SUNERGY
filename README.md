# SUNERGY

SUNERGY simula el comportamiento de módulos fotovoltaicos. Puedes reproducir el
caso de Temixco con un año de clima local, sin credenciales, y comparar sus
resultados con los del programa original. El [tablero](KANBAN.md) delimita
los casos comprobados. La [validación con mediciones](docs/reproduction.md#separate-acceptance-questions)
sigue abierta.

[Ejecutar Temixco](#arranque-reproducible-de-temixco) · [Diagnosticar el código](#diagnóstico-estructural-con-archify) · [Documentación](docs/README.md) · [Criterios de V1](ROADMAP.md) · [Colaboración](AGENTS.md)

## Del clima y el módulo a Dash

![Flujo de SUNERGY. Placa y clima alimentan el cálculo anual S0–S4. S5 selecciona condiciones para las curvas PE de S6. S7 permite corregir con mediciones y Dash presenta los resultados en S8.](docs/mapas/backend.svg)

**Para explorar el [mapa interactivo](docs/mapas/backend.html)**, descarga el
archivo HTML o ábrelo desde tu copia local con un navegador de escritorio.
El visor de código de GitHub muestra el archivo fuente. El mapa funciona sin
servidor, instalación ni conexión. Los enlaces a GitHub sí requieren red y
acceso al repositorio.

- Selecciona **S4** y abre **Explain**. La serie anual pasa directamente a
  Dash para los gráficos. **S5** filtra otra copia y elige condiciones para
  **S6**. La potencia de una hora y el máximo de una curva se calculan por
  separado.
- Usa **Route** para seguir las conexiones. La corrección **S7** requiere
  un libro de mediciones. A la izquierda, FastAPI y las comparaciones
  puntuales tienen su propio recorrido.

En V1, `sunergy.application.run_pipeline` encadena las etapas en memoria.
Dash recoge entradas y presenta los resultados. Next.js permanece congelado.
[Controles de la interfaz original](docs/mapas/f3-002-controles-legacy.md) ·
[Evidencia de reproducción](docs/implicaciones.md)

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

## Diagnóstico estructural con Archify

El [mapa de etapas](docs/mapas/backend.html) explica **qué datos circulan**.
Para saber **qué módulos dependen de un archivo**, usa el diagnóstico opcional
de [Archify](docs/mapas/README.md#diagnóstico-de-importaciones). Tras configurar
Node y `ARCHIFY_CLI`, elige una carpeta nueva para cada informe.

```sh
uv run --locked --offline python scripts/diagnose_backend.py --out .local/motor
uv run --locked --offline python scripts/diagnose_backend.py --dash --out .local/con-dash
```

Abre el archivo `analysis/repo.analysis.html` dentro de la carpeta elegida.
En **Atlas**, selecciona `contracts` para ver quién importa los contratos.
En **Atlas 3D**, arrastra para rotar las capas de dependencias. La altura
indica dependencias de importación. El orden del cálculo se consulta en el
[índice S0–S8](docs/mapas/README.md).

## Tests y comprobaciones

Desde la raíz, después de sincronizar el entorno, estos comandos funcionan
en PowerShell y en terminales de macOS o Linux.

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

La suite incluye el motor y Dash. Las pruebas con mediciones privadas o un
navegador pueden aparecer como omitidas. El [arranque de Dash](scripts/smoke_dash.py)
comprueba el HTML, los controles y el registro del callback en un puerto local.
Para comparar los datos de S8, ejecuta
`uv run --locked --offline pytest frontend_dash/tests/test_s8_parity.py`.
La [comparación de pantalla](ROADMAP.md#L317-L324) requiere la GIU original.

En sistemas POSIX, [check_local.sh](scripts/check_local.sh) agrupa pytest,
Ruff y mypy. El informe de tipos de Dash se obtiene por separado con
`uv run --locked --offline mypy frontend_dash`.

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

## Reproducción y diagnósticos

```sh
uv run --locked --offline python scripts/replay_backend.py
uv run --locked --offline python scripts/check_two_module_pe.py
uv run --locked --offline pytest backend/tests/test_stc.py backend/tests/test_versioned_corrections.py
```

El primer comando compara curvas I–V y temperaturas con las capturas
conservadas para Windows o Linux x86-64. El segundo contrasta dos módulos CEC
con las rutinas originales de S4–S6 en el mismo entorno. El tercero ensaya
las [alternativas de Parte II](docs/assumptions.md#iv-06--constrained-stc-fit)
sin cambiar el cálculo predeterminado.

[Mediciones y tablas](docs/reproduction.md#measurement-and-screen-inputs) ·
[Capturas aisladas](docs/reproduction.md#fresh-point-captures) ·
[Cobertura](docs/legacy_backend_coverage.md)
