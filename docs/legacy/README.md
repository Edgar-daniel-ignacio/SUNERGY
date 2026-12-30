---
tipo: documento-marco
ambito: legacy/GIU_Final_Presetacion.py + legacy/Input_File_DIV_Mac_Informe.py + 5 modulos externos
version: 1
fecha: 2026-11-02
estado: referencia histórica
idioma: es
title: Mapa de la investigación legacy
role: Entrada a la investigación del autor y a sus correcciones auditadas pendientes de revisión.
retrieve_when: Localizar un estado, contrato, defecto o capítulo de la investigación legacy.
read_scope: Esta entrada y solo el capítulo o identificador requerido.
authority: Investigación estática del autor; no demuestra ejecución, paridad ni validez científica.
verify: Contrastar símbolos y condiciones con legacy; consultar la cobertura canónica para capturas e implementación actuales.
---

# SuNLiER — el sistema completo, contado de una vez

> **Referencia histórica de la GIU.** Esta carpeta conserva la investigación
> del autor y sus correcciones estáticas pendientes de revisión. Para una
> pregunta concreta, usa el [índice de capítulos](#8-índice-de-documentos).
> El [catálogo actual](../README.md) distingue el motor de SUNERGY, las
> [comparaciones ejecutadas](../legacy_backend_coverage.md) y sus límites.

El [código original](../../legacy/README.md) se conserva aparte, con un
[inventario por hash](../evidence/legacy_inventory.json).

---

## 1. Lo que hay, en siete números

| # | Cifra | Qué significa |
|---|---|---|
| 1 | **14.896 líneas · 109 funciones** en dos ficheros | tamaño bruto de los dos ficheros principales; no incluye los cinco módulos externos. AST y rangos contrastados. |
| 2 | **7.013 líneas en 6 funciones** | 51,9 % de las 13.516 líneas de funciones; 47,1 % de las 14.896 líneas brutas. `electric_parameters@4182`, `Voltaje_Corriente_Selector@1742`, `resume_df`, `resume_IV`, `IV_CI_cor`, `PE_NOCT`. |
| 3 | **91 % de duplicación reportado por el autor** | 1.619 de 1.774 líneas, 44 grupos y 166 bloques; el método y los scripts de ese cómputo no están en este checkout. |
| 4 | **6 funciones desconectadas en el grafo estático** | 564 líneas: 4,2 % de las líneas de funciones, 3,8 % de las líneas brutas. No demuestra ausencia de consumidores externos. |
| 5 | **12 `dcc.Store` y 2 huérfanos** | `selected-rows-store` no tiene ni escritor ni lector; `Prueba` se escribe y nadie lo lee |
| 6 | **7 combinaciones térmicas × 3 métodos × 3 tipos de placa** | el callback `electric_parameters@4182` contiene 84 `if Metodo ==`, 28 `if Seleccion ==` y 113 sentencias `return`, todas de 13 salidas. No son 113 salidas distintas ni prueba del producto cartesiano completo. |
| 7 | **13 hallazgos estáticos, con condiciones por verificar** | ver [`06-lo-que-esta-roto.md`](06-lo-que-esta-roto.md); `B-09` depende del tipo numérico y no prueba una excepción universal. |

El diagnóstico estructural es la repetición de ramas para modelos térmicos, método de curva,
origen de placa, número de módulos y corrección. La coherencia física requiere una evaluación
separada: usar pvlib o citar un método no valida sus parámetros ni su aplicación. Véanse
[las decisiones](10-decisiones-pendientes.md) y [las suposiciones canónicas](../assumptions.md). #to-review

---

## 2. La historia en una imagen

El mapa distingue nueve estados, S0–S8. Las flechas resumen dependencias, no una ejecución
completa demostrada. Las 30 curvas del libro son evidencia reportada por el autor; el libro no
está disponible en este checkout. #to-review

```mermaid
flowchart LR
    S0["S0<br/>Arranque y UI"] --> S1["S1<br/>Clima NREL"]
    S1 --> S2["S2<br/>Irradiancia POA"]
    S2 --> S3["S3<br/>Temperatura de celula"]
    S3 --> S4["S4<br/>Serie electrica anual"]
    S4 --> S5["S5<br/>Sintesis de extremos"]
    S5 --> S6["S6<br/>Curva I-V"]
    %% 30 curvas reportadas; libro no disponible en el checkout.
    X["Mediciones<br/>xlsx: libro reportado de 30 curvas"] --> S7["S7<br/>Correccion y estadistica"]
    S4 -.-> S7
    S6 --> S7
    S7 --> S8["S8<br/>Pantalla: tablas y graficas"]
    S4 -.-> S8
```

La diferencia entre la línea continua y la discontinua es real y está en el código: S8 (los
callbacks) no solo recibe el resultado final, también consume las series crudas de S4 y los
resultados de S7. **La presentación está acoplada a tres estados a la vez.** Es una de las razones
por las que el sistema es difícil de tocar.

---

## 3. Cómo se lee esto

| Si tienes… | Lee | Sirve para |
|---|---|---|
| **10 minutos** | [01](01-el-sistema-en-una-pagina.md) y [catálogo canónico](../README.md) | distinguir el legacy del backend actual; 09 conserva una propuesta, no la arquitectura vigente. |
| **una transformación** | [02](02-historia-del-dato.md), contrato de [03](03-contratos.md) y fila de [cobertura](../legacy_backend_coverage.md) | entender dependencias y el siguiente trabajo sustentado; recuperar solo las secciones pertinentes. |
| **una discrepancia** | [06](06-lo-que-esta-roto.md) y el símbolo citado | caracterizar condiciones y buscar una captura antes de corregir. |
| **eres un agente** | [`index.json`](index.json) | resolver `S5` o `F-046` sin leer 14.896 líneas; verificar después el estado actual en cobertura. |

Para revisar un ID, consulta solo su fichero, líneas, etapa y contratos en el índice.
Sigue la [guía de consulta](../../AGENTS.md#context-routing).

---

## 4. El sistema de identificadores

Todo lo que se menciona en estos documentos tiene un nombre estable, para que una persona y un
agente puedan hablar de lo mismo sin ambigüedad.

| Prefijo | Qué identifica | Ejemplo |
|---|---|---|
| `S0`…`S8` | estado del pipeline | `S4` = serie eléctrica anual |
| `F-###` | función | `F-046 · PE_NOCT · Input_File_DIV_Mac_Informe.py:1524-2011`. |
| `C-##` | contrato de datos en una frontera | `C-03 · PE_{Year}_{t}.csv`, índice `Time` |
| `B-##` | hallazgo de defecto y sus condiciones | `B-07 · round(dict, 2) en resume_df`; comprobar estado de verificación en 06. |
| `D-##` | decisión de modelo pendiente, distinta de las [discrepancias AST](../mapas/discrepancias.md) | `D-01 · formulaciones completas de potencia anual y sus unidades`. |
| `R-##` | riesgo operativo | `R-03 · Info debe ser la última hoja`. |

---

## 5. Cuánto se puede confiar en cada frase

La investigación original distingue estas cuatro etiquetas; su aplicación no es exhaustiva.
En esta revisión, «contrastado con fuente» significa inspección estática, no ejecución.

| Etiqueta | Significa | Cómo se comprueba |
|---|---|---|
| **medido** | cifra atribuida al análisis original | Los scripts del repo de análisis no se suministraron. Aquí se contrastaron inventario, rangos y alcanzabilidad; duplicación/similitud siguen reportadas, no reproducidas. #to-review |
| **verificado** | lo redactó un modelo y una persona lo contrastó abriendo la línea | se cita `fichero:línea` |
| **propuesta** | es una opinión de diseño, con su coste | se discute, no se cita como hecho |
| **indeterminable** | no se puede saber leyendo el código | se dice por qué |

Este mapa se elaboró mediante análisis estático. Los síntomas de excepción o pantalla requieren
las condiciones descritas y captura independiente. Las capturas parciales posteriores del backend
se registran en [reproducción](../reproduction.md); no certifican todos los caminos del panel.

---

## 6. Qué no está aquí, y por qué

- **Benchmarks de modelos** (topes de tokens, `--jobs`, calibración de modelos locales): pertenecen
  al taller de análisis, no al software. No aportan nada a quien va a reescribir el programa.
- **Las 103 fichas automáticas** que se generaron para cada función: un tercio resultó inventado en
  la auditoría. Donde una ficha se usó como evidencia, la afirmación está re-verificada contra el
  código y citada por línea, no por ficha.
- **Costes y operación**: fuera de alcance.

Se conservan los localizadores y las conclusiones del autor. Cuando el script o el artefacto
original no está disponible, la cifra queda atribuida al informe y pendiente de reproducción;
una referencia ausente no cuenta como verificación independiente.

---

## 7. Reglas de uso

La [fuente original](../../legacy/README.md) permite comprobar el comportamiento
implementado. Una diferencia con la intención del autor requiere documentar
el caso y la evidencia. Las [decisiones del modelo](10-decisiones-pendientes.md)
y la [paridad ejecutada](../reproduction.md) exigen sus propias comprobaciones.

---

## 8. Índice de documentos

**Después del MVP**, revisar qué referencias siguen en uso. Archivar significa
retirar de la consulta habitual y conservar la revisión citada en Git. Antes
de retirar un archivo, trasladar los datos aún necesarios a su responsable,
revisar enlaces de entrada, configuración y verificadores y comprobar las
comparaciones afectadas. Cada fila indica la condición pendiente.

| Capítulo | Qué documenta | Cuándo puede salir de la consulta activa |
|---|---|---|
| [00](00-convenciones.md) | Glosario, unidades, índices y tiempo | Cuando los [supuestos](../assumptions.md) cubran las convenciones que siguen en uso. |
| [01](01-el-sistema-en-una-pagina.md) | Panorama de la GIU | Archivar si los [flujos](../flowcharts.md) bastan para seguir las etapas. |
| [02](02-historia-del-dato.md) | Recorrido y archivos intermedios de S0 a S8 | Mantener mientras sustente [comparaciones](../tolerancias.md) o criterios de V1. |
| [03](03-contratos.md) | Contratos entre productores y consumidores | Migrar los ID C vigentes y el [verificador del mapa](../../scripts/backend_map.py) juntos. |
| [04](04-inventario.md) | Inventario de 109 funciones | Conservar con [index.json](index.json) mientras se rastreen ID F o llamadores. |
| [05](05-lo-que-no-sirve.md) | Duplicación, código muerto y ramas imposibles | Archivar tras resolver las [discrepancias AST](../mapas/discrepancias.md) que lo necesiten. |
| [06](06-lo-que-esta-roto.md) | Trece defectos | Conservar las definiciones B necesarias para interpretar las [excepciones](../../ROADMAP.md#L52-L57) y sus pruebas. |
| [07](07-lo-que-falta.md) | Funciones incompletas | Archivar al documentar los límites y exclusiones de cada caso en [cobertura](../legacy_backend_coverage.md). |
| [08](08-tesis-a-codigo.md) | Relación entre el informe, las mediciones y el código | Conservar la atribución y los límites en [evidencia](../evidence.md) para la evaluación empírica. |
| [09](09-refactor-propuesto.md) | Diseño propuesto por el autor | Candidato a archivo tras el MVP. La [arquitectura](../architecture.md) mantiene el diseño vigente. |
| [10](10-decisiones-pendientes.md) | Decisiones del modelo D-01 a D-08 | Mantener para la [Parte II](../../ROADMAP.md#L390-L393) hasta documentar decisiones, fuentes y alternativas. |
| [11](11-por-donde-empezar.md) | Orden de captura y refactorización propuesto | Candidato a archivo tras el MVP. El [tablero](../../KANBAN.md#próximas-comparaciones) mantiene el trabajo pendiente. |

Los [diagramas](diagrams/) y sus fuentes se conservan juntos mientras expliquen
un flujo citado. Retirar este índice al final, tras actualizar la
[declaración de evidencia](../../config/sources.yaml#L4-L9) y el
[catálogo](../README.md#referencia-original-y-conservación).
El cierre del MVP por sí solo no autoriza eliminar documentos, capturas ni
[fuentes originales](../reproduction.md#source-retirement).

---

## 9. Cómo nació esto

El autor reporta análisis estático (AST, alcanzabilidad, duplicación y contratos), revisión
adversarial y contraste con su informe de licenciatura y un libro de 30 curvas. La auditoría
posterior comprobó aquí los 109 localizadores, 11 símbolos externos y las afirmaciones
consecuentes de 00–06 contra el código congelado. El libro y los scripts de métricas originales
no están disponibles: sus resultados siguen atribuidos al autor.

Ante una discrepancia, contrasta la línea citada y sus llamadores. Distingue
lo que hizo el programa de la intención del autor y de la evidencia científica.
