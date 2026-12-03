"""Boundary rejection tests for Site, SourceRecord, Module, OperatingPoint, and Request."""

from typing import Any

import pytest
from pydantic import ValidationError

from sunergy.contracts import (
    CatalogModule,
    ManualModule,
    ModuleIVRequest,
    OperatingPoint,
    Site,
    SourceRecord,
)


@pytest.mark.parametrize(
    "bad_site",
    [
        {"latitude_deg": -90.1, "longitude_deg": 0.0, "timezone": "Etc/UTC"},
        {"latitude_deg": 90.1, "longitude_deg": 0.0, "timezone": "Etc/UTC"},
        {"latitude_deg": 0.0, "longitude_deg": -180.1, "timezone": "Etc/UTC"},
        {"latitude_deg": 0.0, "longitude_deg": 180.1, "timezone": "Etc/UTC"},
        {"latitude_deg": 0.0, "longitude_deg": 0.0, "timezone": "Mars/Olympus"},
        {"latitude_deg": 0.0, "longitude_deg": 0.0, "timezone": "   "},
        {"latitude_deg": float("nan"), "longitude_deg": 0.0, "timezone": "Etc/UTC"},
        {"latitude_deg": 0.0, "longitude_deg": 0.0, "timezone": "Etc/UTC", "extra": 1},
    ],
)
def test_site_rejects_invalid_coordinates_timezone_or_extra_fields(
    bad_site: dict[str, Any],
) -> None:
    with pytest.raises(ValidationError):
        Site.model_validate(bad_site)


@pytest.mark.parametrize(
    "bad_record",
    [
        {"source_id": "", "snapshot_sha256": "a" * 64, "record_id": "r1"},
        {"source_id": "src", "snapshot_sha256": "a" * 63, "record_id": "r1"},
        {"source_id": "src", "snapshot_sha256": "A" * 64, "record_id": "r1"},
        {"source_id": "src", "snapshot_sha256": "z" * 64, "record_id": "r1"},
        {"source_id": "src", "snapshot_sha256": "a" * 64, "record_id": "   "},
        {"source_id": "src", "snapshot_sha256": "a" * 64, "record_id": "r1", "extra": 1},
    ],
)
def test_source_record_rejects_invalid_identifiers_or_hash(
    bad_record: dict[str, Any],
) -> None:
    with pytest.raises(ValidationError):
        SourceRecord.model_validate(bad_record)


def test_manual_module_rejects_unitless_alpha_and_invalid_electrical_points(
    module_iv_request_payload: dict[str, Any],
) -> None:
    base_module = dict(module_iv_request_payload["module"])

    unitless = dict(base_module)
    unitless["alpha"] = unitless.pop("alpha_sc_a_per_c")
    with pytest.raises(ValidationError):
        ManualModule.model_validate(unitless)

    with pytest.raises(ValidationError):
        ManualModule.model_validate(dict(base_module, v_mp_v=37.85))

    with pytest.raises(ValidationError):
        ManualModule.model_validate(dict(base_module, i_mp_a=8.65))

    with pytest.raises(ValidationError):
        ManualModule.model_validate(dict(base_module, cells_in_series=60.0))

    with pytest.raises(ValidationError):
        ManualModule.model_validate(dict(base_module, reference_cell_temperature_c=-273.15))

    with pytest.raises(ValidationError):
        ManualModule.model_validate(dict(base_module, alpha_sc_a_per_c=float("nan")))


def test_catalog_module_and_operating_point_reject_invalid_inputs() -> None:
    with pytest.raises(ValidationError):
        CatalogModule.model_validate({"kind": "catalog"})

    with pytest.raises(ValidationError):
        CatalogModule.model_validate(
            {
                "kind": "manual",
                "source_record": {"source_id": "s", "snapshot_sha256": "a" * 64, "record_id": "r"},
            }
        )

    with pytest.raises(ValidationError):
        OperatingPoint.model_validate(
            {"effective_irradiance_w_m2": -0.1, "cell_temperature_c": 25.0}
        )

    with pytest.raises(ValidationError):
        OperatingPoint.model_validate(
            {"effective_irradiance_w_m2": 800.0, "cell_temperature_c": -273.15}
        )

    with pytest.raises(ValidationError):
        OperatingPoint.model_validate(
            {"effective_irradiance_w_m2": float("inf"), "cell_temperature_c": 25.0}
        )


def test_module_iv_request_rejects_measurements_unknown_kind_and_blank_model(
    module_iv_request_payload: dict[str, Any],
) -> None:
    with pytest.raises(ValidationError):
        ModuleIVRequest.model_validate(dict(module_iv_request_payload, measurements=[]))

    with pytest.raises(ValidationError):
        ModuleIVRequest.model_validate(dict(module_iv_request_payload, model_id="   "))

    bad_kind = dict(module_iv_request_payload)
    bad_kind["module"] = {"kind": "unknown"}
    with pytest.raises(ValidationError):
        ModuleIVRequest.model_validate(bad_kind)
