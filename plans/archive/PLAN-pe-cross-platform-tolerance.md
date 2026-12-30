# Tolerancia multiplataforma de PE_ · 20261203-203143-dbde

Ajustar el criterio de paridad anual S4 para las cinco columnas con desviaciones
documentadas en Ubuntu. Conservar la captura, el suelo absoluto cero y los límites
de las demás magnitudes. La comparación usa `sunergy.regression` desde
`backend/tests/parity/test_pe_parity.py`, según [el método de comparación de V1](../../ROADMAP.md#L98-L106).

El doble literal del peor error relativo aportado (`5.13e-10`) es `1.026e-9`.
El umbral solicitado de `1e-9` representa aproximadamente `1.95×`. Las cifras de
Ubuntu proceden del encargo. El entorno local es Darwin arm64.

- [x] Actualizar S4, probar las cinco mediciones de CI y documentar el límite.
- [x] Ejecutar `./scripts/check_local.sh` y `uv run --locked --offline pytest backend/tests/parity -q`.
- [x] Revisar los cambios y comprobar la huella de la captura antes de la auditoría cruzada.

Se usa `plans/` porque el entorno rechazó escribir en `.agents/plans/`. El encargo
prohíbe ejecutar Git. La revisión compara con el contenido inicial y usa SHA-256
para la captura.

## Resultados locales y entrega

Se usó el entorno instalado con `UV_NO_SYNC=1` y rutas temporales bajo `.local/`.
El primer intento falló al importar NumPy y Pydantic porque `PYTHONPATH` exponía
extensiones de Python 3.14 a Python 3.12. Se repitió sin las variables heredadas
`PYTHONPATH` y `PYTHONHOME`.

| Comando | Resultado |
|---|---|
| `uv run --locked --offline pytest backend/tests/parity -q` | `63 passed in 3.09s`, incluidas las cinco mediciones. |
| `./scripts/check_local.sh` | `2 failed, 646 passed, 17 skipped, 4 warnings in 39.37s`. Ambos fallos pertenecen a `test_capture_isolation.py` y el capturador rechaza un directorio dentro del repositorio. Los 17 saltos corresponden a 16 casos de IV_R sin referencia para Darwin arm64 y al libro de mediciones local ausente. |
| `./scripts/check_local.sh` con `PYTEST_ADDOPTS` que añade `--ignore=backend/tests/test_capture_isolation.py` | Código 0. `646 passed, 17 skipped, 4 warnings in 39.24s`. `pytest: OK`, `ruff check: OK`, `ruff format --check: OK`, `mypy: OK`. |
| `uv run --locked --offline ruff check .` y `uv run --locked --offline ruff format --check .` | `All checks passed!` y `76 files already formatted`. |
| `uv run --locked --offline mypy` | `Success: no issues found in 76 source files`. |
| `uv run --locked --offline python scripts/check_repository.py` | `Configuration, preserved evidence, legacy hashes, and import boundaries pass`. |
| `uv run --locked --offline python scripts/replay_backend.py` | `ValueError: No independent IV_R reference for this processor architecture`. El replay predeterminado cubre IV_R y térmico. La verificación anual de PE_ se ejecutó en la suite de paridad. |
| `shasum -a 256 tests/fixtures/legacy/mvp/PE_2019_8760.csv tests/fixtures/legacy/mvp/meta.json backend/tests/parity/test_pe_curve_parity.py` | Las tres huellas coincidieron con las iniciales. La huella del CSV es `487ba78017900eba084c9972c7f7145e73cbdc43b24a89c50c3c68a1932e88d0`. |

Al sustituir temporalmente `PE_RTOL` en memoria por `1e-13`, la prueba nueva
rechazó la medición original con `Gamma_F[156] Ubuntu CI relative deviation 5.131e-10
exceeds rtol=1e-13`. Queda pendiente la auditoría cruzada y la ejecución de CI
en Linux y Windows.
