# KANBAN — SUNERGY V1

**Suite: 360 passed, 16 skipped**

**Progreso global: 33 de 100 puntos · 14 de 35 tareas**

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
- [ ] **F2-001** (2) · `[I][E][ ]` — Placa: tres orígenes · `3 orígenes · 9 pruebas · 278 en la suite`
      `build` agy · audita astra · files: `backend/src/sunergy/plate.py`
- [ ] **F2-002** (1) · `[I][E][ ]` — Fixture del catálogo · `Libro1.xlsx 3 398 123 B · sha256 2f76985c… · forma real del catálogo leída por el test`
      `build` agy · audita astra · files: `tests/fixtures/legacy/cec/`
- [x] **F2-003** (1) · `[I][E][P]` — Paridad del preset · `14 de 14 claves contra captura del panel vivo · U_0/U_1 desde FaimanProfile · prueba negativa incluida`
      `build` agy · audita astra · files: `backend/tests/parity/`
- [ ] **F2-004** (1) · `[ ][ ][ ]` — `B-06` capturado y corregido
      `build` agy · audita astra · files: `backend/tests/parity/`, `docs/implicaciones.md`
- [ ] **F2-005** (3) · `[I][E][ ]` — Clima normalizado · `2 modos (TMY 60 min · SY multianual 60/30/15/5) · 307 pruebas en la suite`
      traza de brazo: asignado a AGY hydrogen · primera corrida volvió vacía · reintento en AGY orchestrator-neon · remate en hydrogen
      `build` agy · audita astra · files: `backend/src/sunergy/weather.py`
- [ ] **F2-006** (4) · `[I][E][P]` — Paridad de columnas de clima · `2 pruebas de clima · 9 variables × 8 760 filas idénticas · 15 de 21 campos comparados, 6 omitidas con motivo`
      `build` agy · audita astra · files: `backend/tests/parity/`
- [ ] **F2-007** (2) · `[I][E][ ]` — POA sin mutación · `poa.py · la función devuelve serie nueva y no muta el DataFrame del llamador · orientación automática y explícita`
      `build` agy · audita astra · files: `backend/src/sunergy/poa.py`
- [ ] **F2-008** (3) · `[ ][ ][ ]` — Paridad POA
      `build` agy · audita astra · files: `backend/tests/parity/`
- [ ] **F2-009** (3) · `[ ][ ][ ]` — Térmico: tres modelos
      `build` agy · audita astra · files: `backend/src/sunergy/thermal.py`
- [ ] **F2-010** (2) · `[ ][ ][ ]` — Paridad Faiman y `g_` completo
      `build` agy · audita astra · files: `backend/tests/parity/`
- [ ] **F2-011** (1) · `[ ][ ][ ]` — Sandia y NOCT ejecutables
      `build` agy · audita astra · files: `backend/tests/`
- [ ] **F2-012** (7) · `[ ][ ][ ]` — Serie anual, siete combinaciones
      `build` agy · audita astra · files: `backend/src/sunergy/electrical.py`
- [ ] **F2-013** (5) · `[ ][ ][ ]` — Paridad del `PE_`
      `build` agy · audita astra · files: `backend/tests/parity/`
- [ ] **F2-014** (3) · `[ ][ ][ ]` — `B-01/02/03/08`
      `build` agy · audita astra · files: `docs/implicaciones.md`
- [ ] **F2-015** (3) · `[ ][ ][ ]` — Extremos y casos de curva
      `build` agy · audita astra · files: `backend/src/sunergy/summary.py`
- [ ] **F2-016** (2) · `[ ][ ][ ]` — Paridad de extremos
      `build` agy · audita astra · files: `backend/tests/parity/`
- [ ] **F2-017** (1) · `[ ][ ][ ]` — `B-04/05/07`
      `build` agy · audita astra · files: `docs/implicaciones.md`
- [ ] **F2-021** (3) · `[ ][ ][ ]` — Libro de mediciones *(antes de B7)*
      `build` agy · audita astra · files: `backend/src/sunergy/measurements.py`
- [ ] **F2-018** (7) · `[ ][ ][ ]` — Curvas PE, VE y CI
      `build` agy · audita astra · files: `backend/src/sunergy/iv.py`
- [ ] **F2-019** (2) · `[ ][ ][ ]` — Paridad PE
      `build` agy · audita astra · files: `backend/tests/parity/`
- [ ] **F2-020** (2) · `[ ][ ][ ]` — VE, CI y simulación ejecutables
      `build` agy · audita astra · files: `backend/tests/`
- [ ] **F2-022** (2) · `[ ][ ][ ]` — `IV_sim` y `Tmod` por `Voc`
      `build` agy · audita astra · files: `backend/src/sunergy/iv.py`
- [ ] **F2-023** (3) · `[ ][ ][ ]` — Corrección M2 y M2N
      `build` agy · audita astra · files: `backend/src/sunergy/correction.py`
- [ ] **F2-024** (2) · `[ ][ ][ ]` — Bootstrap y `Comprobacion`
      `build` agy · audita astra · files: `backend/src/sunergy/correction.py`
- [ ] **F3-001** (5) · `[ ][ ][ ]` — Caso de uso extremo a extremo
      `arch` neon-high · audita astra · files: `backend/src/sunergy/application.py`
- [ ] **F3-002** (7) · `[ ][ ][ ]` — Pantalla Dash
      `build-agy` hydrogen-high · audita astra · files: `frontend/`
- [ ] **F3-003** (3) · `[ ][ ][ ]` — Cierre y auditoría cruzada
      `review` astra · audita agy · files: `docs/implicaciones.md`
## Hecho y verificado

**Fase A cerrada.** F1-004 queda implementada y ejecutable; su validación de frontera rechaza coeficientes `alpha` no finitos y fuera de rango físico, con 0 `xfail` en 277 pruebas. La auditoría permanece pendiente.

**Fase 0 cerrada.** F0-004 queda acreditada con el resultado de prueba aportado por Edgar: `2 manifiestos validados · 0 rechazados · 1 passed`.

- `F0-004` (`[I][E][P]`) — Prueba dinámica sobre todos los `meta.json` en `tests/fixtures/legacy/`: 2 manifiestos validados · 0 rechazados · 1 passed. Resultado ejecutado y aportado por Edgar.
- F0-003 permanece registrado como captura parcial; sus siete fronteras no se consideran completadas.

## Siguiente

- **F1-003 — Contratos reconciliados** · brazo `arch` AGY neon-high · audita Codex astra. F1-002 está en vuelo escribiendo `docs/mapas/discrepancias.md`.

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
- `F2-002` requiere `Libro1.xlsx` (hoy `missing` en `config/sources.yaml`).
- `F2-003`: paridad ejecutada contra captura del panel vivo; 14 claves · sha256 verificado · `noct_c` corregido de `None` a `43`.
- `F2-021` requiere el libro de 30 curvas medidas.
- `F3-002` depende de la decisión de interfaz (resuelta: Dash activo, Next.js congelado).
- El legacy no produce artefactos sin interacción; F0-003 debe conducir la interfaz.
- `S5`/`S6` siguen sin capturar; capturarlas exige disparar los callbacks de la sección Curva IV.
- La suite no colecciona en `Darwin arm64`.

---

Las cifras del tablero se verifican ejecutando pytest, ruff y mypy; nunca se copian del informe de un brazo.
