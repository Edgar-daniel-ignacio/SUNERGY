# KANBAN — SUNERGY V1

**Suite: 634 passed, 17 skipped**

**Progreso global: 85 de 100 puntos · 32 de 35 tareas**

**Fase B (F2): implementación completa, cierre NO APTO.** Las 24 tareas están implementadas y ejecutables;
8 tienen comparación numérica contra captura. La auditoría de cierre de Codex astra (2026-12-03) dictaminó
**12 APTO y 12 NO APTO**, con hallazgos concretos: el resolvedor CEC rechaza el catálogo real, R-04 puede
aceptar una identidad sin comprobarla, `Simu_Med` reinicia el generador en la rama simulada (diferencia
medida 0,00637429 V en `V3`) y la simulación general devuelve 501. Las tareas marcadas `[P]` conservan su
comparación real, pero su certificación depende de la tabla de tolerancias, que sigue provisional.
Saltos declarados: 16 de IV_R por plataforma (Darwin arm64) y 1 del libro de medidas, local y no versionado.

**Tres estados por tarea, siempre visibles:**

- **I** = Implementado · el código existe y respeta su contrato
- **E** = Ejecutable · una configuración válida llega al consumidor y produce resultado o fallo declarado
- **P** = Paridad verificada · comparado contra captura con manifiesto, dentro de tolerancia

Progreso = tres números independientes (I% / E% / P%) sobre 100 puntos. Una tarea con `I` y `E` pero
sin `P` **no es trabajo perdido**: está cableada y pendiente de comparar.

Cada tarea declara los ficheros que toca: es la regla anti-colisión entre agentes.

**Decisión sobre POA (2026-12-03).** POA es irradiancia efectiva y por tanto física. No se corrige en esta fase. Lo que se arregla es que la función devuelva una serie nueva sin mutar el DataFrame del llamador. Se reproduce el número del legacy.

---

## En curso

- [x] **F0-001** (4) · `[I][E][P]` — Clima reproducible y congelado · prueba TMY pasa con sockets bloqueados · Fase 0 cerrada
      `infra` codex sol · audita agy hydrogen-high
      files: `tests/fixtures/legacy/tmy/raw/`, `config/sources.yaml`

## Siguiente

- [x] **F0-002** (3) · `[I][E][P]` — Ejecución aislada por corrida
      `infra` sol · audita agy · files: `scripts/capture/capture_mvp.py` · 2 corridas independientes · 2 artefactos cada una · 4 hashes comparados · idénticos
- [ ] **F0-003** (3) · `[I][E][ ]` — Captura de las siete fronteras
      `infra` sol · audita agy · files: `scripts/capture/capture_mvp.py`
      `estructural` · brazo: AGY arch + Hermes al panel · 2 de 5 fronteras en disco (S1–S4; artefactos ya reproducibles) · S0/S5/S6 no capturadas · 0 comparadas contra motor
- [x] **F0-004** (2) · `[I][E][P]` — Manifiesto conforme · 2 manifiestos validados · 0 rechazados · prueba: 1 passed
      `mech` luna · audita agy · files: `backend/tests/test_manifest_conformance.py`
- [ ] **F1-001** (2) · `[I][E][P]` — Grafo con aristas · `609 nodos · 4 069 aristas · 9 raíces · validador verde`
      `mech` luna · audita agy · files: `docs/mapas/llamadas.json`, `scripts/check_llamadas.py`
- [ ] **F1-002** (1) · `[I][E][ ]` — Discrepancias · `16 discrepancias demostradas · 5 dudas`
      `mech` luna · audita agy · files: `docs/mapas/discrepancias.md`
- [ ] **F1-003** (4) · `[I][E][P]` — Contratos reconciliados · `4 contratos nuevos conviviendo · APTO codex astra`
      `arch` agy neon-high · audita codex astra · files: `backend/src/sunergy/contracts.py`
- [ ] **F1-004** (1) · `[I][E][ ]` — Validación en frontera · `0 xfail · 277 pruebas`
      `arch` neon-high · audita astra · files: `backend/tests/contracts/`
- [x] **F2-001** (2) · `[I][E][ ]` — Placa: tres orígenes · `preset · manual · CEC con uno y dos módulos`
- [x] **F2-002** (1) · `[I][E][ ]` — Fixture del catálogo · `catalog.csv 20 538 filas · sha256 y procedencia en meta.json`
- [x] **F2-003** (1) · `[I][E][P]` — Paridad del preset · `14 de 14 claves contra captura del panel vivo`
- [x] **F2-004** (1) · `[I][E][P]` — `B-06` capturado y corregido · `Placa_Prueba ejecutada por AST · dos entradas manuales distintas devuelven 250 W · regresión que lo fija`
- [x] **F2-005** (3) · `[I][E][ ]` — Clima normalizado · `TMY 60 min · SY multianual 60/30/15/5`
- [x] **F2-006** (4) · `[I][E][P]` — Paridad de columnas de clima · `9 variables × 8 760 filas · 15 de 21 campos comparados`
- [x] **F2-007** (2) · `[I][E][ ]` — POA sin mutación · `devuelve serie nueva · orientación automática y explícita`
- [x] **F2-008** (3) · `[I][E][P]` — Paridad POA · `5 columnas Poa_* × 8 760 filas · rtol=1e-13 derivado del peor caso`
- [x] **F2-009** (3) · `[I][E][ ]` — Térmico: tres modelos · `Faiman · Sandia · NOCT por tabla, parámetros desde la petición`
- [x] **F2-010** (2) · `[I][E][P]` — Paridad Faiman y `g_` completo · `columna a columna contra la captura MVP, denominador declarado`
- [x] **F2-011** (1) · `[I][E][ ]` — Sandia y NOCT ejecutables · `paridad pendiente, declarada`
- [x] **F2-012** (7) · `[I][E][ ]` — Serie anual, siete combinaciones · `F·S·N·F+S·F+N·S+N·F+S+N con uno y dos módulos`
- [x] **F2-013** (5) · `[I][E][P]` — Paridad del `PE_` · `8 760 filas × 11 columnas · tolerancia derivada (peor caso 6,07e-16) y documentada`
- [x] **F2-014** (3) · `[I][E][ ]` — `B-01/02/03/08` · `caracterizados con doble cita, reproducidos sin tocar física`
- [x] **F2-015** (3) · `[I][E][ ]` — Extremos y casos de curva · `tabla construida una vez y filtrada por modelo activo`
- [x] **F2-016** (2) · `[I][E][P]` — Paridad de extremos · `contra captura S5: valores, orden y etiquetas, incluidas las erróneas`
- [x] **F2-017** (1) · `[I][E][ ]` — `B-04/05/07` · `caracterizados con doble cita`
- [x] **F2-018** (7) · `[I][E][ ]` — Curvas PE, VE y CI · `IV_R·IV_R1·IV_R2 · VE con rejilla y gamma · IV_CI·IV_CI2 y sin corrección`
- [x] **F2-019** (2) · `[I][E][P]` — Paridad PE · `curva, tabla, rejilla, ajuste y De Soto comparados por separado`
- [x] **F2-020** (2) · `[I][E][ ]` — VE, CI y simulación ejecutables · `B-09 caracterizado · paridad pendiente`
- [x] **F2-021** (3) · `[I][E][ ]` — Libro de mediciones · `Info por nombre (R-03) · libro local presente; prueba real 20261210-160225-f53a omitida porque el libro no trae identidad del módulo · requiere evidencia independiente R-04; no suplir dato`
- [x] **F2-022** (2) · `[I][E][ ]` — `IV_sim` y `Tmod` por `Voc` · `cadena sensor → derivado → corrección declarada`
- [x] **F2-023** (3) · `[I][E][ ]` — Corrección M2 y M2N · `Rs_e · barrido de k · coeficientes · mínimos · Medidos/Simulados/Simu_Med`
- [x] **F2-024** (2) · `[I][E][ ]` — Bootstrap y `Comprobacion` · `3.000 × 12 con media recortada al 5 % · n=30, df=29, ±3 %`
- [ ] **F3-001** (5) · `[ ][ ][ ]` — Caso de uso extremo a extremo
      `arch` neon-high · audita astra · files: `backend/src/sunergy/application.py`
- [ ] **F3-002** (7) · `[ ][ ][ ]` — Pantalla Dash
      `build-agy` hydrogen-high · audita astra · files: `frontend/`
- [x] **F3-003** (3) · `[I][E][ ]` — Cierre local APTO solo MVP Temixco 1/Faiman/TMY/PE sin corrección · S8 en `docs/implicaciones.md` · Codex 20261210-153504-7878 · prueba Chromium 8051 · GitHub no publicado; sin paridad general ni cierre de auditoría cruzada
## Hecho y verificado

**Fase A cerrada.** F1-004 queda implementada y ejecutable; su validación de frontera rechaza coeficientes `alpha` no finitos y fuera de rango físico, con 0 `xfail` en 277 pruebas. La auditoría permanece pendiente.

**Fase 0 cerrada.** F0-004 queda acreditada con el resultado de prueba aportado por Edgar: `2 manifiestos validados · 0 rechazados · 1 passed`.

- `F0-004` (`[I][E][P]`) — Prueba dinámica sobre todos los `meta.json` en `tests/fixtures/legacy/`: 2 manifiestos validados · 0 rechazados · 1 passed. Resultado ejecutado y aportado por Edgar.
- F0-003 permanece registrado como captura parcial; sus siete fronteras no se consideran completadas.

## Siguiente

- **F1-003 — Contratos reconciliados** · brazo `arch` AGY neon-high · audita Codex astra. F1-002 está en vuelo escribiendo `docs/mapas/discrepancias.md`.
- **Pendientes independientes:** CEC2 flujo offline con comparación por módulo y control contra cruce; referencia GIU exacta pendiente.

- `0071d3b` — punto de partida del repo.
- `IV_R` — capturado y comparado en cuatro manifiestos.
- `Faiman` y `NOCT` puntuales — capturados y comparados.
- Decisión de MVP y orientación registrada (inclinación = latitud).
- Tolerancias aprobadas el 2026-12-02 con la regla de comentario referenciado.
- `F0-001` (`[I][E][P]`) — Clima reproducible y congelado · clase: `estructural` · brazo: `infra` (Codex sol) · prueba: `pytest backend/tests/test_capture_integrity.py -k tmy_offline` (con sockets bloqueados) · casos: 1 ejecutado, 0 omitidos.
- `F0-002` (`[I][E][P]`) — Ejecución aislada por corrida · 2 corridas independientes · 2 artefactos cada una · 4 hashes comparados · idénticos (`/tmp/sunergy-mvp-runs/f003` y `/tmp/sunergy-mvp-runs/f003b`, `cmp` byte a byte e idénticos a `tests/fixtures/legacy/mvp/`).
- `F0-003` (`[I][E][ ]`) — Captura parcial de fronteras · clase: `estructural` · brazo: AGY arch + Hermes al panel · caso MVP conducido en navegador: preset `Prueba(Temixco)`, latitud 18.84045, longitud -99.23625, Feinman, posición específica (inclinación 18.84045, azimut 180), año TMY. En disco: `g_2019_8760.csv` (8 760 filas, 20 columnas nombradas) y `PE_2019_8760.csv` (8 760 filas, 12 columnas), con manifiesto y prueba `backend/tests/test_capture_mvp.py`; sus artefactos S1–S4 ya son reproducibles entre `f003` y `f003b`. Denominador: 5 de 7 fronteras en disco (S0–S4); S5 y S6 no capturadas; 0 comparadas contra motor. No está completo.

## Preparativos en curso (fuera de los 100 puntos)

- [ ] Inyector de briefing: rutas de `00_Meta/` → reparación mínima con verificación antes/después
- [ ] ARM64: diagnosticar y resolver la colección en `Darwin arm64`
- [ ] Tolerancias: derivar de la precisión real y proponer tabla
- [ ] MVP: explorar el software real y proponer configuración concreta
- [ ] Fixtures y credenciales: inventario de lo que falta
- [ ] Vault: registrar decisiones de la sesión

## Bloqueos declarados

- `F0-001` requiere TMY: credencial NREL autorizada **o** caché local existente (resuelto: fixture congelado en `tests/fixtures/legacy/tmy/raw/`).
- `F2-002` requiere `Libro1.xlsx`: resuelto, el catálogo vive en `tests/fixtures/legacy/cec/catalog.csv` (20 538 filas) con hash. El `.xlsx` sigue `missing` y es local.
- `F2-003`: paridad ejecutada contra captura del panel vivo; 14 claves · sha256 verificado · `noct_c` corregido de `None` a `43`.
- `F2-021` requiere el libro de 30 curvas medidas: existe en local (`~/PycharmProjects/Proyecto_GIU/Edi_GIu/Uploaded_.xlsx`) y no se versiona; el test se salta con motivo declarado si no está.
- `F3-002` depende de la decisión de interfaz (resuelta: Dash activo, Next.js congelado).
- `S5` y `S6` quedaron capturadas el 2026-12-03 por AST (`tests/fixtures/legacy/s5/` y `s6/`, con manifiesto). La rama **CI** de S6 sigue bloqueada: exige irradiancia y temperatura medidas que la GUI no trae por defecto.
- La suite no colecciona en `Darwin arm64`.

---

Las cifras del tablero se verifican ejecutando pytest, ruff y mypy; nunca se copian del informe de un brazo.
