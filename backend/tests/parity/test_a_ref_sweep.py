"""PRUEBA DE DERIVACIÓN, NO DE PARIDAD: no compara contra el legacy ni acota nada;
sólo mide para derivar tolerancias.

Barrido de a_ref_v (+-1e-9 relativo) sobre S5 y S6: desviación máxima por columna.

Reproduce en local el ruido de plataforma de ``fit_cec_sam`` (docs/tolerancias.md §S5/§S6).
Imprime la tabla; ``-s`` para verla. No modifica capturas ni legacy/.
"""

from typing import Any

import numpy as np
import pvlib
import pytest

from .test_pe_curve_parity import _compare_curves, _compute_full_modern_pe_iv, _load_s6_capture
from .test_summary_parity import (
    RESUME_IV_NUMERIC_COLUMNS,
    _compute_modern_s5,
    _load_legacy_s5_tables,
)

SWEEP_POINTS = 21
SWEEP_REL = 1e-9
S5_COLUMNS = ("Voc", "Isc", "Potencia", "Vm", "Im")


def _perturbed(monkeypatch: pytest.MonkeyPatch, delta: float) -> None:
    original = pvlib.ivtools.sdm.fit_cec_sam

    def wrapper(*args: Any, **kwargs: Any) -> tuple[float, ...]:
        values = list(original(*args, **kwargs))
        values[4] *= 1.0 + delta
        return tuple(values)

    monkeypatch.setattr(pvlib.ivtools.sdm, "fit_cec_sam", wrapper)


def test_a_ref_sweep_max_deviation_per_column(monkeypatch: pytest.MonkeyPatch) -> None:
    _, ref_iv = _load_legacy_s5_tables()
    _, _, ref_traces = _load_s6_capture()
    s5_max = dict.fromkeys(S5_COLUMNS, 0.0)
    s6_max = dict.fromkeys(("dV", "dI", "dV_mp", "dI_mp", "dP_mp"), 0.0)
    for delta in np.linspace(-SWEEP_REL, SWEEP_REL, SWEEP_POINTS):
        with monkeypatch.context() as mp:
            _perturbed(mp, float(delta))
            _, summary = _compute_modern_s5()
            for col in S5_COLUMNS:
                assert col in RESUME_IV_NUMERIC_COLUMNS
                ref = ref_iv[col].to_numpy(dtype=float)
                cand = summary.resume[col].to_numpy(dtype=float)
                s5_max[col] = max(s5_max[col], float(np.max(np.abs(cand - ref) / np.abs(ref))))
            rep = _compare_curves(ref_traces, _compute_full_modern_pe_iv().primary)
            for key, val in (
                ("dV", rep.max_abs_dv),
                ("dI", rep.max_abs_di),
                ("dV_mp", rep.max_abs_dv_mp),
                ("dI_mp", rep.max_abs_di_mp),
                ("dP_mp", rep.max_abs_dp_mp),
            ):
                s6_max[key] = max(s6_max[key], val)
    print("\nS5 max rel por columna:", {k: f"{v:.3e}" for k, v in s5_max.items()})
    print("S6 max abs:", {k: f"{v:.3e}" for k, v in s6_max.items()})
