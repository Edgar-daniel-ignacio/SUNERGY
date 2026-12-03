"""Boundary rejection tests for Placa."""

from typing import Any

import pytest
from pydantic import ValidationError

from sunergy.contracts import Placa


@pytest.mark.parametrize(
    ("legacy_key", "typed_key"),
    [
        ("alpha", "alpha_sc_percent_per_c"),
        ("beta", "beta_voc_percent_per_c"),
        ("deltha", "gamma_pmp_percent_per_c"),
    ],
)
def test_placa_rejects_coefficient_without_declared_unit(
    placa_payload: dict[str, Any], legacy_key: str, typed_key: str
) -> None:
    replaced = dict(placa_payload)
    replaced[legacy_key] = replaced.pop(typed_key)
    with pytest.raises(ValidationError):
        Placa.model_validate(replaced)

    augmented = dict(placa_payload)
    augmented[legacy_key] = 0.01
    with pytest.raises(ValidationError):
        Placa.model_validate(augmented)


@pytest.mark.parametrize(
    "field",
    [
        "alpha_sc_percent_per_c",
        "beta_voc_percent_per_c",
        "gamma_pmp_percent_per_c",
    ],
)
@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_placa_rejects_nonfinite_temperature_coefficients(
    placa_payload: dict[str, Any], field: str, value: float
) -> None:
    placa_payload[field] = value
    with pytest.raises(ValidationError):
        Placa.model_validate(placa_payload)


@pytest.mark.parametrize("unphysical_alpha", [100.0, -100.0, 1.01, -1.01])
def test_placa_rejects_finite_out_of_physical_range_alpha(
    placa_payload: dict[str, Any], unphysical_alpha: float
) -> None:
    placa_payload["alpha_sc_percent_per_c"] = unphysical_alpha
    with pytest.raises(ValidationError):
        Placa.model_validate(placa_payload)


@pytest.mark.parametrize("unphysical_beta", [100.0, -100.0, 1.01, -1.01])
def test_placa_rejects_finite_out_of_physical_range_beta(
    placa_payload: dict[str, Any], unphysical_beta: float
) -> None:
    placa_payload["beta_voc_percent_per_c"] = unphysical_beta
    with pytest.raises(ValidationError):
        Placa.model_validate(placa_payload)


@pytest.mark.parametrize("unphysical_gamma", [100.0, -100.0, 1.01, -1.01])
def test_placa_rejects_finite_out_of_physical_range_gamma(
    placa_payload: dict[str, Any], unphysical_gamma: float
) -> None:
    placa_payload["gamma_pmp_percent_per_c"] = unphysical_gamma
    with pytest.raises(ValidationError):
        Placa.model_validate(placa_payload)


def test_placa_accepts_prueba_temixco_and_physical_coefficient_bounds(
    placa_payload: dict[str, Any],
) -> None:
    placa = Placa.model_validate(placa_payload)
    assert placa.alpha_sc_percent_per_c == 0.01
    assert placa.beta_voc_percent_per_c == -0.31
    assert placa.gamma_pmp_percent_per_c == -0.5

    for bound in (-1.0, 1.0):
        bounded = dict(
            placa_payload,
            alpha_sc_percent_per_c=bound,
            beta_voc_percent_per_c=bound,
            gamma_pmp_percent_per_c=bound,
        )
        validated = Placa.model_validate(bounded)
        assert validated.alpha_sc_percent_per_c == bound
        assert validated.beta_voc_percent_per_c == bound
        assert validated.gamma_pmp_percent_per_c == bound


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("p_max_w", 0.0),
        ("p_max_w", -250.0),
        ("v_mp_v", 0.0),
        ("i_mp_a", -1.0),
        ("v_oc_v", 30.12),
        ("i_sc_a", 8.3),
        ("v_mp_v", 37.85),
        ("i_mp_a", 8.65),
        ("cells_in_series", 0),
        ("cells_in_series", -60),
        ("cells_in_series", 60.5),
        ("temp_ref_c", -273.15),
        ("temp_ref_c", -300.0),
        ("cell_type", "perovskite"),
        ("area_m2", 0.0),
        ("boltzmann_j_per_k", 0.0),
        ("elementary_charge_c", -1.0),
        ("noct_c", 20.0),
        ("noct_c", -10.0),
    ],
)
def test_placa_rejects_out_of_physical_range_parameters(
    placa_payload: dict[str, Any], field: str, value: object
) -> None:
    placa_payload[field] = value
    with pytest.raises(ValidationError):
        Placa.model_validate(placa_payload)
