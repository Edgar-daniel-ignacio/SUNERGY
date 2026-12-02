# Tolerancias — BORRADOR, NO APROBADO

> Estado: **pendiente de aprobación del dueño.** Ninguna casilla de paridad se marca hasta que este
> documento esté aprobado. Los valores de abajo son provisionales y deben sustituirse por los derivados
> de la precisión real de las capturas.

## Principio

Una tolerancia no dice «qué tan cerca está bien», dice **«qué tan cerca es obligatorio»**. Se fija por
magnitud, porque no todas las cantidades tienen el mismo origen numérico.

Cada fila necesita cuatro cosas: `rtol`, `atol`, unidad y regla de no finitos.

## Borrador

| Magnitud | Unidad | rtol | atol | Por qué |
|---|---|---|---|---|
| Isc, Imax | A | — | 1e-9 | Solución determinista de la ecuación de un diodo en doble precisión |
| Voc, Vmax | V | — | 1e-6 | La tensión pasa por una exponencial y amplifica el error del parámetro |
| Pmax | W | 1e-6 | 1e-9 | Producto V×I: el error relativo se acumula |
| Curva I-V | A / V | 1e-4 | 1e-6 | Implica ajuste e interpolación, no solución cerrada |
| CSV anual | según columna | — | 1e-9 | Mismo número escrito dos veces desde el mismo tipo |
| Bootstrap | — | exacto | — | Con estado de RNG fijado no hay margen posible |
| Tablas de pantalla | — | estructura + rótulos + orden | — | La pantalla se compara por lo que se ve, no por flotantes |

## Pendiente antes de aprobar

1. **Precisión real de los CSV del legacy.** Si se escribieron con menos decimales, `1e-9` es
   inalcanzable y la tolerancia debe fijarse sobre lo escrito, no sobre lo calculado.
   → Medir leyendo los ficheros existentes y las capturas.
2. **Suelo absoluto cerca de cero.** Por la noche Pmax es exactamente 0; un criterio relativo ahí
   explota. Cada fila necesita `atol` de respaldo explícito.
3. **No finitos.** Hay que declarar si se exige `NaN` en la misma posición en ambos lados.
4. **Interfaz.** Además de estructura y etiquetas, verificar que **los valores mostrados** coinciden
   con la captura de pantalla del legacy.
5. **Versiones.** La tolerancia solo es válida con las versiones de pvlib/pandas/numpy fijadas en el
   manifiesto; si cambian, se recalibra.
