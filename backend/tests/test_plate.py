"""Tests for S0 effective nameplate (Placa / C-06) construction from preset, manual, and CEC."""

import csv
import io
from hashlib import sha256
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from sunergy.contracts import PLACA_LEGACY_KEYS, AssetManifest, CatalogModule, Placa, SourceRecord
from sunergy.plate import (
    CEC_TECHNOLOGY_TO_CELL_TYPE,
    CEC_THIN_FILM_AFFECTED_ROWS,
    CEC_UNMAPPED_TECHNOLOGY_FAMILY,
    CEC_WORKBOOK_COLUMNS,
    PRUEBA_TEMIXCO_RAW,
    CatalogUnavailableError,
    CecCatalogRow,
    CecPlateInput,
    ManualPlateInput,
    PresetPlateInput,
    build_c06_plates,
    build_cec_plate,
    build_manual_plate,
    build_plate,
    build_plates,
    build_preset_plate,
    filter_cec_rows,
    load_cec_catalog_csv,
    map_cec_technology,
    parse_cec_csv_row,
    placa_to_c06,
    resolve_cec_catalog_module,
)

ROOT = Path(__file__).resolve().parents[2]
CEC_CATALOG_PATH = ROOT / "tests/fixtures/legacy/cec/catalog.csv"
CEC_META_PATH = ROOT / "tests/fixtures/legacy/cec/meta.json"


def _manual_payload(
    *,
    p_max_w: float = 340.0,
    v_mp_v: float = 34.2,
    i_mp_a: float = 9.94,
    v_oc_v: float = 41.5,
    i_sc_a: float = 10.52,
    cells_in_series: int | float = 72,
    cell_type: str = "monoSi",
) -> dict[str, Any]:
    return {
        "kind": "manual",
        "p_max_w": p_max_w,
        "v_mp_v": v_mp_v,
        "i_mp_a": i_mp_a,
        "v_oc_v": v_oc_v,
        "i_sc_a": i_sc_a,
        "alpha_sc_percent_per_c": 0.045,
        "beta_voc_percent_per_c": -0.28,
        "gamma_pmp_percent_per_c": -0.37,
        "cells_in_series": cells_in_series,
        "temp_ref_c": 25.0,
        "cell_type": cell_type,
    }


def _cec_row(
    *,
    manufacturer: str = "Synthetic Solar",
    model_number: str = "SS-400M",
    p_max_w: float = 400.0,
    v_mp_v: float = 40.5,
    i_mp_a: float = 9.88,
    v_oc_v: float = 48.9,
    i_sc_a: float = 10.45,
    n_s: int | float = 72.0,
    average_noct_c: float = 45.2,
    technology: str = "monoSi",
) -> dict[str, Any]:
    return {
        "Manufacturer": manufacturer,
        "Model Number": model_number,
        "Nameplate Pmax": p_max_w,
        "Nameplate Vpmax": v_mp_v,
        "Nameplate Ipmax": i_mp_a,
        "Nameplate Voc": v_oc_v,
        "Nameplate Isc": i_sc_a,
        "αIsc": 0.04,
        "βVoc": -0.27,
        "γPmax": -0.35,
        "N_s": n_s,
        "Average NOCT": average_noct_c,
        "Technology": technology,
    }


def _assert_valid_c06_pair(plates: tuple[Placa, ...], c06_list: tuple[dict[str, Any], ...]) -> None:
    assert len(plates) == len(c06_list)
    for placa, c06 in zip(plates, c06_list, strict=True):
        assert isinstance(placa, Placa)
        assert len(c06) == 14
        assert tuple(c06.keys()) == PLACA_LEGACY_KEYS
        assert type(c06["cells_in_series"]) is int
        assert c06["A"] == 1.33
        assert c06["Boltzmann"] == 1.380649e-23
        assert c06["Elementary_charge"] == 1.602176634e-19
        for name in (
            "alpha_sc_percent_per_c",
            "beta_voc_percent_per_c",
            "gamma_pmp_percent_per_c",
        ):
            assert "%/degC" in (Placa.model_fields[name].description or "")


def test_preset_prueba_temixco_normalizes_float_cells_and_produces_c06() -> None:
    assert PRUEBA_TEMIXCO_RAW["cells_in_series"] == 60.0
    assert type(PRUEBA_TEMIXCO_RAW["cells_in_series"]) is float

    placa = build_preset_plate(PresetPlateInput(noct_c=43.0))
    assert placa.p_max_w == 250.0
    assert placa.v_mp_v == 30.12
    assert placa.i_mp_a == 8.30
    assert placa.v_oc_v == 37.85
    assert placa.i_sc_a == 8.65
    assert placa.alpha_sc_percent_per_c == 0.01
    assert placa.beta_voc_percent_per_c == -0.31
    assert placa.gamma_pmp_percent_per_c == -0.5
    assert placa.cells_in_series == 60
    assert type(placa.cells_in_series) is int
    assert placa.temp_ref_c == 25.0
    assert placa.cell_type == "polySi"
    assert placa.noct_c == 43.0

    c06 = placa_to_c06(placa)
    assert tuple(c06.keys()) == PLACA_LEGACY_KEYS
    assert "noct_c" not in c06

    with pytest.raises(ValidationError):
        PresetPlateInput.model_validate({"p_max_w": 570.0})

    from_mapping = build_preset_plate({"kind": "preset", "noct_c": 44.0})
    assert from_mapping.p_max_w == 250.0
    assert from_mapping.noct_c == 44.0


def test_manual_preserves_inputs_and_enforces_percent_per_c_units() -> None:
    placa = build_manual_plate(_manual_payload(cells_in_series=72.0))
    assert placa.p_max_w == 340.0
    assert placa.alpha_sc_percent_per_c == 0.045
    assert placa.beta_voc_percent_per_c == -0.28
    assert placa.gamma_pmp_percent_per_c == -0.37
    assert placa.cells_in_series == 72
    assert type(placa.cells_in_series) is int
    assert placa.temp_ref_c == 25.0

    c06 = placa_to_c06(placa)
    assert c06["Pmax"] == 340.0
    assert c06["alpha"] == 0.045
    assert c06["beta"] == -0.28
    assert c06["deltha"] == -0.37

    for bad_key, bad_val in (
        ("alpha", 0.045),
        ("alpha_sc_a_per_c", 0.004),
        ("beta_voc_v_per_c", -0.11),
        ("Average NOCT", 45.0),
        ("Manufacturer", "X"),
    ):
        payload = _manual_payload()
        payload[bad_key] = bad_val
        with pytest.raises(ValidationError):
            ManualPlateInput.model_validate(payload)

    bad_cells = _manual_payload(cells_in_series=72.5)
    with pytest.raises(ValidationError):
        ManualPlateInput.model_validate(bad_cells)

    bool_cells = _manual_payload()
    bool_cells["cells_in_series"] = True
    with pytest.raises(ValidationError):
        ManualPlateInput.model_validate(bool_cells)

    for coeff_field in (
        "alpha_sc_percent_per_c",
        "beta_voc_percent_per_c",
        "gamma_pmp_percent_per_c",
    ):
        for bad_coeff in (-1.01, 1.01, 100.0, float("nan"), float("inf")):
            bad_manual = _manual_payload()
            bad_manual[coeff_field] = bad_coeff
            with pytest.raises(ValidationError):
                ManualPlateInput.model_validate(bad_manual)


def test_cec_row_schema_differs_from_manual_and_preserves_in02() -> None:
    raw = _cec_row()
    assert tuple(raw.keys()) == CEC_WORKBOOK_COLUMNS

    placa = build_cec_plate(raw)
    assert placa.p_max_w == 400.0
    assert placa.temp_ref_c == 45.2  # IN-02: legacy places Average NOCT into temp_ref
    assert placa.noct_c is None
    assert placa.cells_in_series == 72
    assert type(placa.cells_in_series) is int
    assert placa.cell_type == "monoSi"

    # CEC requires Manufacturer, Model Number, and Average NOCT; rejects manual temp_ref_c.
    for required_key in ("Manufacturer", "Model Number", "Average NOCT"):
        incomplete = dict(raw)
        del incomplete[required_key]
        with pytest.raises(ValidationError):
            CecCatalogRow.model_validate(incomplete)

    with pytest.raises(ValidationError):
        CecCatalogRow.model_validate({**raw, "temp_ref_c": 25.0})

    cec_input = CecPlateInput(row=CecCatalogRow.model_validate(raw), noct_c=43.0)
    with pytest.raises(ValueError, match="Conflicting noct_c"):
        build_cec_plate(cec_input, noct_c=45.0)

    for cec_coeff in ("αIsc", "βVoc", "γPmax"):
        for bad_coeff in (-1.01, 1.01, 100.0, float("nan"), float("-inf")):
            bad_cec = dict(raw)
            bad_cec[cec_coeff] = bad_coeff
            with pytest.raises(ValidationError):
                CecCatalogRow.model_validate(bad_cec)


def test_filter_cec_rows_matches_legacy_filter_dimensions() -> None:
    rows = [
        _cec_row(manufacturer="AlphaCo", model_number="A-300", p_max_w=300.0),
        _cec_row(manufacturer="AlphaCo", model_number="A-400", p_max_w=400.0),
        _cec_row(manufacturer="BetaCo", model_number="B-400", p_max_w=400.0),
    ]
    by_power = filter_cec_rows(rows, p_max_w=[400.0])
    assert [row.model_number for row in by_power] == ["A-400", "B-400"]

    by_all = filter_cec_rows(
        rows,
        p_max_w=[400.0],
        manufacturers=["BetaCo"],
        model_numbers=["B-400"],
    )
    assert len(by_all) == 1
    assert by_all[0].manufacturer == "BetaCo"


@pytest.mark.parametrize("count", [1, 2])
def test_all_three_origins_produce_c06_with_one_and_two_modules(count: int) -> None:
    preset_specs = [PresetPlateInput() for _ in range(count)]
    manual_specs = [
        _manual_payload(p_max_w=340.0),
        _manual_payload(
            p_max_w=410.0,
            v_mp_v=37.1,
            i_mp_a=11.05,
            v_oc_v=44.8,
            i_sc_a=11.65,
            cell_type="polySi",
        ),
    ][:count]
    cec_specs = [
        CecPlateInput(row=CecCatalogRow.model_validate(_cec_row(model_number="M1", p_max_w=400.0))),
        CecPlateInput(
            row=CecCatalogRow.model_validate(
                _cec_row(
                    manufacturer="Other",
                    model_number="M2",
                    p_max_w=280.0,
                    v_mp_v=31.2,
                    i_mp_a=8.97,
                    v_oc_v=38.4,
                    i_sc_a=9.48,
                    n_s=60,
                    average_noct_c=44.0,
                    technology="polySi",
                )
            )
        ),
    ][:count]

    for specs in (preset_specs, manual_specs, cec_specs):
        plates = build_plates(specs)
        c06_list = build_c06_plates(specs)
        _assert_valid_c06_pair(plates, c06_list)

    if count == 2:
        manual_c06 = build_c06_plates(manual_specs)
        assert manual_c06[0]["Pmax"] == 340.0
        assert manual_c06[1]["Pmax"] == 410.0

        cec_c06 = build_c06_plates(cec_specs)
        assert cec_c06[0]["Pmax"] == 400.0
        assert cec_c06[0]["temp_ref"] == 45.2
        assert cec_c06[1]["Pmax"] == 280.0
        assert cec_c06[1]["temp_ref"] == 44.0


def test_build_plates_rejects_zero_or_more_than_two_modules() -> None:
    with pytest.raises(ValueError, match="1 or 2"):
        build_plates([])
    with pytest.raises(ValueError, match="1 or 2"):
        build_plates([PresetPlateInput(), PresetPlateInput(), PresetPlateInput()])


def test_build_plate_dispatches_raw_mappings_and_rejects_unknown_origin() -> None:
    preset_placa = build_plate({"kind": "preset"})
    manual_placa = build_plate(_manual_payload())
    cec_placa = build_plate({"kind": "cec", "row": _cec_row(), "noct_c": 43.0})

    assert preset_placa.cells_in_series == 60
    assert manual_placa.p_max_w == 340.0
    assert cec_placa.temp_ref_c == 45.2
    assert cec_placa.noct_c == 43.0

    with pytest.raises(ValueError, match="Unsupported S0 plate origin kind"):
        build_plate({"kind": "unknown"})


def test_resolve_cec_catalog_module_fails_explicitly_when_repo_catalog_missing(
    tmp_path: Path,
) -> None:
    module = CatalogModule(
        kind="catalog",
        source_record=SourceRecord(
            source_id="legacy_module_workbook",
            snapshot_sha256="a" * 64,
            record_id="row-1",
        ),
    )
    with pytest.raises(CatalogUnavailableError, match="Libro1.xlsx"):
        resolve_cec_catalog_module(module)

    missing_path = tmp_path / "missing.xlsx"
    with pytest.raises(CatalogUnavailableError, match="does not exist"):
        resolve_cec_catalog_module(module, catalog_path=missing_path)

    snapshot = tmp_path / "Libro1.xlsx"
    raw = b"placeholder-workbook-bytes"
    snapshot.write_bytes(raw)
    tampered_module = CatalogModule(
        kind="catalog",
        source_record=SourceRecord(
            source_id="legacy_module_workbook",
            snapshot_sha256=sha256(raw).hexdigest(),
            record_id="row-1",
        ),
    )
    with pytest.raises(CatalogUnavailableError, match="F2-002"):
        resolve_cec_catalog_module(tampered_module, catalog_path=snapshot)

    snapshot.write_bytes(b"tampered")
    with pytest.raises(ValueError, match="hash mismatch"):
        resolve_cec_catalog_module(tampered_module, catalog_path=snapshot)


def test_cec_technology_mapping_table_is_explicit_and_rejects_unknown() -> None:
    assert CEC_TECHNOLOGY_TO_CELL_TYPE == {
        "Mono-c-Si": "monoSi",
        "Multi-c-Si": "multiSi",
        "CdTe": "cdte",
        "CIGS": "cigs",
        "a-Si/nc": "amorphous",
    }
    assert CEC_UNMAPPED_TECHNOLOGY_FAMILY == "Thin Film"
    assert CEC_THIN_FILM_AFFECTED_ROWS == 166

    for raw_tech, expected_cell_type in CEC_TECHNOLOGY_TO_CELL_TYPE.items():
        assert map_cec_technology(raw_tech) == expected_cell_type
        placa = build_cec_plate(_cec_row(technology=raw_tech))
        assert placa.cell_type == expected_cell_type

    for bad_tech in ("Silicon", "thin film", ""):
        with pytest.raises(ValueError, match="Unsupported CEC Technology"):
            map_cec_technology(bad_tech)
        with pytest.raises(ValidationError, match="Unsupported CEC Technology"):
            CecCatalogRow.model_validate(_cec_row(technology=bad_tech))


def test_real_cec_catalog_row_ablytek_6mn6a270_and_all_five_mapped_technologies() -> None:
    raw_bytes = CEC_CATALOG_PATH.read_bytes()
    records = list(csv.DictReader(io.StringIO(raw_bytes.decode("utf-8"), newline="")))

    ablytek_raw = next(
        row
        for row in records
        if row["Manufacturer"] == "Ablytek" and row["Model Number"] == "6MN6A270"
    )
    assert ablytek_raw["Technology"] == "Mono-c-Si"

    ablytek_row = parse_cec_csv_row(ablytek_raw)
    assert ablytek_row.technology == "monoSi"
    assert ablytek_row.n_s == 60
    assert type(ablytek_row.n_s) is int

    placa = build_cec_plate(ablytek_row)
    assert placa.p_max_w == 270.0
    assert placa.v_mp_v == 30.72
    assert placa.i_mp_a == 8.81
    assert placa.v_oc_v == pytest.approx(38.63)
    assert placa.i_sc_a == 9.34
    assert placa.alpha_sc_percent_per_c == pytest.approx(0.0521)
    assert placa.beta_voc_percent_per_c == pytest.approx(-0.3137)
    assert placa.gamma_pmp_percent_per_c == pytest.approx(-0.4509)
    assert placa.cells_in_series == 60
    assert placa.temp_ref_c == 47.4
    assert placa.cell_type == "monoSi"

    c06 = placa_to_c06(placa)
    assert tuple(c06.keys()) == PLACA_LEGACY_KEYS
    assert c06["cell_type"] == "monoSi"

    for raw_tech, expected_cell_type in CEC_TECHNOLOGY_TO_CELL_TYPE.items():
        sample = next(row for row in records if row["Technology"] == raw_tech)
        parsed_sample = parse_cec_csv_row(sample)
        assert parsed_sample.technology == expected_cell_type


def test_cec_catalog_rejects_thin_film_rows_explicitly_without_blind_mapping() -> None:
    manifest = AssetManifest.model_validate_json(CEC_META_PATH.read_bytes())
    raw_bytes = CEC_CATALOG_PATH.read_bytes()
    records = list(csv.DictReader(io.StringIO(raw_bytes.decode("utf-8"), newline="")))
    thin_film_raw = next(row for row in records if row["Technology"] == "Thin Film")
    assert thin_film_raw["Manufacturer"] == "Advanced Solar Power (Hangzhou)"
    assert thin_film_raw["Model Number"] == "ASP-S1-80"

    with pytest.raises(ValidationError) as exc_info:
        parse_cec_csv_row(thin_film_raw)
    msg = str(exc_info.value)
    assert "Thin Film" in msg
    assert "166" in msg

    projected_thin_film = {col: thin_film_raw[col] for col in CEC_WORKBOOK_COLUMNS}
    projected_thin_film["N_s"] = int(float(projected_thin_film["N_s"]))
    with pytest.raises(ValidationError) as build_exc:
        build_cec_plate(projected_thin_film)
    assert "Thin Film" in str(build_exc.value)
    assert "166" in str(build_exc.value)

    loaded = load_cec_catalog_csv(CEC_CATALOG_PATH, expected_sha256=manifest.sha256)
    thin_film_rejections = [r for r in loaded.rejections if r.technology == "Thin Film"]
    assert loaded.thin_film_rejected_count == 166
    assert len(thin_film_rejections) == 166
    assert all("Thin Film" in item.error and "166" in item.error for item in thin_film_rejections)
    assert len(loaded.rows) == 20_335
