---
title: Mapa del backend y ontología científica de SUNERGY
role: Guía de lectura, consulta y actualización del mapa
retrieve_when: Al rastrear una magnitud, una rama de cálculo o una prueba
read_scope: Una ruta del índice y los propietarios de sus operaciones
authority: Navegación derivada de la revisión indicada en el índice
verify: Comprobar el código, la prueba y el alcance del manifiesto antes de concluir paridad
---

# Del resultado a la ecuación

Abre [backend.html](backend.html) desde tu copia local en un navegador. El mapa
funciona sin servidor. Los enlaces al código en GitHub requieren conexión y
apuntan a la revisión indicada en [ontologia.json](ontologia.json). Pulsa un
nodo para ver sus vecinos y fuentes. **Explain** resume la lógica y el alcance de
las pruebas. Usa **Route** para seguir dos extremos y **/** para buscar un nodo.

**Empieza en S4.** Sigue `Plots` hasta S8 para ver de dónde sale la serie.
Luego sigue S4 → S5 → S6 para entender una curva PE. S5 selecciona condiciones
y conserva la potencia anual en `Potencia`. S6 resuelve la curva en esas condiciones.
La misma unidad (W) permite comparar `Potencia` y `p_mp`, pero cada valor procede
de un cálculo distinto. Consulta [AN-01 e IV-02](../assumptions.md) y las
[comparaciones por etapa](../legacy_backend_coverage.md).

## Consultas para personas y agentes

Desde la raíz, con el entorno del [README](../../README.md), pide una etapa con
sus enlaces o una ruta con las relaciones entre sus nodos. La salida es JSON.

```sh
uv run --locked --offline python scripts/backend_map.py --node S7
uv run --locked --offline python scripts/backend_map.py --view curves
uv run --locked --offline python scripts/backend_map.py --view alpha
```

| Ruta del índice | Pregunta | Recorrido |
|---|---|---|
| `annual` | ¿Dónde se convierten W/m² y °C en W? | Entradas, NSRDB opcional, `run_pipeline`, S0–S4 |
| `curves` | ¿Qué condiciones usa cada curva? | S4, S5, S6 y S8 |
| `correction` | ¿Qué se mide, qué se estima y qué se corrige? | S0, libro, S6, S7 y S8 |
| `point` | ¿Qué ejecutan la API y el replay? | FastAPI, cálculo puntual y referencias |
| `alpha` | ¿Dónde cambia la unidad y qué resultado depende de ella? | S0, S4, S6, S7, S8 e IV_R puntual |

En la ontología, D-02 identifica la [decisión de modelo sobre coeficientes](../legacy/10-decisiones-pendientes.md#L41-L54).
Los IDs D-01 a D-16 de las [discrepancias AST](discrepancias.md#L24-L53) tienen otro alcance.
Para revisar [la decisión de modelo D-02](../../KANBAN.md#d-02-y-revisiones-pendientes), abre
`S6.transformations.PE`, `S7.transformations.IV_sim` y después
`S6.transformations.cec-sam-v1`. La tercera entrada es una comparación
independiente de la ejecución anual. [IV-05](../assumptions.md#iv-05--cec-translation-and-the-alpha-audit)
incluye la ecuación y la orden para reproducir las diferencias.
El HTML conserva la vista de V1 en `272d49d`. La consulta local incluye
las pruebas y el cálculo de la Parte II añadidos en esta rama.

Las rutas son consultas del índice. El HTML dibuja las conexiones principales.
La búsqueda por propietario cubre los módulos de cálculo y las utilidades de configuración, contratos y verificación. El [grafo de llamadas](llamadas.json) analiza por separado el Python de la GIU original.

## Cómo leer el índice

- `sequence` registra el orden de Python con S7 opcional. S8 presenta resultados.
  `relations` distingue llamadas, consumo de datos, presentación, comparación y
  orden. `when` limita cada rama. `overview: false` conserva el detalle fuera del dibujo.
  Por ejemplo, S6 → S7 es solo `order`. La placa y el libro suministran los datos a S7.
- `outputs` identifica magnitudes, unidades y estructuras. Los sufijos con `*`
  agrupan columnas térmicas. `transformations` identifica el propietario mediante
  `archivo.py::símbolo`. En las conversiones más sensibles, `uses` enlaza
  `nodo.magnitud` con su interpretación local. Busca `S0.alpha_sc_percent_per_c`
  para contrastar el ajuste, la corriente anual, De Soto y la simulación de S7.
- `references` remite a [supuestos](../assumptions.md), [contratos C](../legacy/03-contratos.md)
  e [implicaciones](../implicaciones.md). `evidence` enlaza la prueba y delimita
  el caso. `input` identifica una entrada congelada y `reference` el manifiesto
  o el registro de referencias puntuales. Lee `scope` antes de atribuir cobertura.

| Nivel | Qué respalda |
|---|---|
| `compared` | La prueba coteja las salidas indicadas con la referencia. |
| `tested` | Se ejercita un comportamiento. La existencia de un archivo no prueba paridad. |
| `defect` | Se caracteriza un defecto o una divergencia deliberada. |
| `unavailable` | Se prueba un rechazo explícito de la ruta. |

Estos niveles describen pruebas de software. El [tablero](../../KANBAN.md) registra
dictámenes. La [verificación científica y la evaluación empírica](../reproduction.md)
requieren evidencia adicional.

## Diagnóstico de importaciones

El HTML y el [SVG del README](backend.svg) se abren sin instalar Archify.
El HTML contiene el diagrama de V1 y sus enlaces a `272d49d`. Para explorar
el **código de tu copia**, el [diagnóstico](../../scripts/diagnose_backend.py)
combina el índice de etapas con el análisis estático de Archify. Genera su
propia vista local sin atribuir archivos modificados a la revisión publicada.

1. Instala Node.js (probado con Node 24) y usa el entorno Python del
   [README](../../README.md#arranque-reproducible-de-temixco).
2. Descarga y descomprime el [código de Archify 3.3.5](https://github.com/tt-a1i/archify/archive/d72ce31100bec34a8531c5f9b4c194054b8bf5ee.zip)
   fuera del proyecto. Usa esa revisión para reproducir el informe. La CLI
   incluye el analizador de Python. En PowerShell define
   `$env:ARCHIFY_CLI = 'C:\ruta\archify\bin\archify.mjs'`. En macOS o Linux usa
   `export ARCHIFY_CLI=/ruta/archify/bin/archify.mjs`.
3. Desde SUNERGY ejecuta uno de los [comandos del diagnóstico](../../README.md#diagnóstico-estructural-con-archify).
   Elige una carpeta nueva. Abre el HTML que imprime el comando y selecciona
   **Atlas** o **Atlas 3D**. La vista 3D necesita WebGL.

El análisis del motor parte de `backend/src` para resolver los imports de
`sunergy`. Con `--dash`, una carpeta temporal reúne los dos paquetes bajo
sus nombres de importación. Se incluyen los archivos Python de primer nivel
de cada paquete. Los arcos representan dependencias estáticas. No determinan
qué código ejecutó una simulación. Las advertencias de complejidad orientan
la revisión. Los errores y los análisis incompletos producen salida no nula.
Los informes incluyen código fuente y rutas locales. Consérvalos en `.local/`.

## Actualización

Edita el índice junto con la operación que cambió. Antes de publicar otro HTML,
actualiza `repository.revision` al commit que contiene las fuentes y revisa
`scope.revision_scope`. El [comprobador](../../scripts/backend_map.py)
lee las definiciones sin importar la aplicación y compara los nodos y conexiones
del HTML y el SVG con el índice. `--emit` obtiene los rangos de líneas del
commit indicado mediante Git. Esa revisión debe existir en el clon. Usa la
[CLI anterior](#diagnóstico-de-importaciones) para regenerar el mapa.

```powershell
$root = (Get-Location).Path
$build = Join-Path $root (".local/archify-" + [guid]::NewGuid())
uv run --locked --offline python scripts/backend_map.py --emit "$build/candidate.json"
if ($LASTEXITCODE) { throw "Falló la lectura de las fuentes" }
Push-Location $build
try {
    node $env:ARCHIFY_CLI finalize architecture candidate.json backend.html --repo-root $root --quality showcase --json --out-dir review
    if ($LASTEXITCODE) { throw "Falló la generación" }
    node $env:ARCHIFY_CLI visual-check backend.html --out-dir review --summary --require-provenance
    if ($LASTEXITCODE) { throw "Falló la revisión visual" }
} finally {
    Pop-Location
}
```

Comprueba en el navegador las flechas, los textos de **Explain** y los enlaces
a la revisión prevista. Desde **Export → SVG · Light**, guarda `backend.svg`.
Actualiza ambos archivos en `docs/mapas/`, elimina los espacios al final de línea
del SVG y conserva los créditos. Ejecuta `uv run --locked --offline python scripts/backend_map.py`
y revisa la imagen en el README. El candidato y los informes quedan fuera de Git.
