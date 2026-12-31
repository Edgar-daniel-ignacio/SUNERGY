"""Executable end-to-consumer contract and failure tests for S6 I-V routes (F2-020).

Verifies that every route in `sunergy.iv` reaches its downstream consumer and produces
either a valid typed/DataFrame result or a declared failure without network access, disk
writes, input mutation, or fabricated parity captures:
- PE (`IV_R`, `IV_R1`, `IV_R2`): S0 -> S1 -> S2 -> S3 -> S4 -> S5 -> `calculate_pe_iv`
- VE (`IV_R_VE`): editable `(Geff, Tcell)` grids, default `gamma=-0.36` vs own `gamma` (1-2 modules)
- CI (`IV_CI`, `IV_CI2`): uncorrected path with `LoadedMeasurementBook` (R-04), all 7 S4 thermal
  combinations, legacy `B-09` reproduction, and `IVCorrectionUnavailableError` on correction
- Simulation: 100-point `SimulatedIVCurve` single-diode residuals and solver failure boundary, plus
  `sunergy.application` / `sunergy.api` compatibility (`reproduce_legacy_iv`) and reserved forward
  simulation (`request_module_iv` -> `SimulationUnavailable` / HTTP 501)

Parity for VE, CI/CI2, and S5/S6 remains pending until independent legacy captures exist.
"""

import io
import socket
import zipfile
from collections.abc import Sequence
from math import expm1
from pathlib import Path
from typing import Any, Final
from xml.sax.saxutils import escape

import numpy as np
import pandas as pd  # type: ignore[import-untyped]
import pytest
from fastapi.testclient import TestClient

from sunergy.api import app
from sunergy.application import reproduce_legacy_iv, request_module_iv
from sunergy.compatibility import LegacyIVRequest, LegacyIVResponse
from sunergy.contracts import ModuleIVRequest, Placa
from sunergy.electrical import (
    ElectricalCombinationKey,
    calculate_electrical_series,
)
from sunergy.iv import (
    CI2_MEASURED_CONDITION_LABEL,
    CI2_MODEL_SPECS,
    CI2_TABLE_COLUMNS,
    CI_TABLE_COLUMNS,
    DEFAULT_VE_GRID,
    IV_METHODS,
    LEGACY_IV_GRID_POINTS,
    LEGACY_VE_GAMMA_PMP_PERCENT_PER_C,
    PE_TABLE_COLUMNS,
    VE_TABLE_COLUMNS,
    IVCalculationError,
    IVCorrectionUnavailableError,
    IVValidationError,
    SimulatedIVCurve,
    VECondition,
    calculate_ci2_iv,
    calculate_ci_iv,
    calculate_pe_iv,
    calculate_ve_iv,
)
from sunergy.measurements import (
    INFO_LEGACY_COLUMNS,
    LoadedMeasurementBook,
    MeasuredCurve,
    PlateIdentityError,
    load_measurement_book_bytes,
)
from sunergy.model import LegacyCalculationError
from sunergy.physics import SimulationUnavailable
from sunergy.plate import (
    ManualPlateInput,
    build_manual_plate,
    build_preset_bundle,
    build_preset_plate,
)
from sunergy.poa import calculate_poa
from sunergy.summary import build_summary
from sunergy.thermal import (
    FaimanParameters,
    NoctParameters,
    SandiaParameters,
    ThermalModelKey,
    calculate_thermal_series,
)
from sunergy.weather import validate_tmy_weather

ROOT: Final[Path] = Path(__file__).resolve().parents[2]
MVP_G_CAPTURE: Final[Path] = ROOT / "tests/fixtures/legacy/mvp/g_2019_8760.csv"
TMY_RAW_CSV: Final[Path] = ROOT / "tests/fixtures/legacy/tmy/raw/tmy.csv"

MVP_LATITUDE_DEG: Final[float] = 18.84045
MVP_LONGITUDE_DEG: Final[float] = -99.23625
MVP_TILT_DEG: Final[float] = 18.84045
MVP_AZIMUTH_DEG: Final[float] = 180.0


def _block_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def _no_network(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("Network access is forbidden in executable I-V tests")

    monkeypatch.setattr(socket, "socket", _no_network)
    monkeypatch.setattr(socket, "create_connection", _no_network)


def _secondary_plate() -> Placa:
    return build_manual_plate(
        ManualPlateInput(
            p_max_w=570.0,
            v_mp_v=38.5,
            i_mp_a=14.79,
            v_oc_v=45.8,
            i_sc_a=15.85,
            alpha_sc_percent_per_c=0.04,
            beta_voc_percent_per_c=-0.25,
            gamma_pmp_percent_per_c=-0.34,
            cells_in_series=66,
            temp_ref_c=27.5,
            cell_type="monoSi",
            noct_c=45.0,
        )
    )


def _col_letter(zero_based_col: int) -> str:
    idx = zero_based_col + 1
    letters: list[str] = []
    while idx > 0:
        idx, rem = divmod(idx - 1, 26)
        letters.append(chr(ord("A") + rem))
    return "".join(reversed(letters))


def _build_xlsx_bytes(sheets: Sequence[tuple[str, Sequence[Sequence[object]]]]) -> bytes:
    """Create a minimal offline .xlsx payload for measurement-book integration tests."""
    shared: list[str] = []
    shared_idx: dict[str, int] = {}

    def _intern(val: str) -> int:
        if val not in shared_idx:
            shared_idx[val] = len(shared)
            shared.append(val)
        return shared_idx[val]

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        wb_sheets: list[str] = []
        rels: list[str] = []
        overrides = [
            '<Override PartName="/xl/workbook.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        ]
        for idx, (sheet_name, rows) in enumerate(sheets, start=1):
            rid = f"rId{idx}"
            target = f"worksheets/sheet{idx}.xml"
            wb_sheets.append(f'<sheet name="{escape(sheet_name)}" sheetId="{idx}" r:id="{rid}"/>')
            rels.append(
                f'<Relationship Id="{rid}" '
                'Type="http://schemas.openxmlformats.org/officeDocument/'
                '2006/relationships/worksheet" '
                f'Target="{target}"/>'
            )
            overrides.append(
                f'<Override PartName="/xl/{target}" '
                'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            )
            row_xml: list[str] = []
            for r_idx, row in enumerate(rows, start=1):
                cells: list[str] = []
                for c_idx, value in enumerate(row):
                    if value is None:
                        continue
                    ref = f"{_col_letter(c_idx)}{r_idx}"
                    if isinstance(value, bool):
                        cells.append(f'<c r="{ref}" t="b"><v>{int(value)}</v></c>')
                    elif isinstance(value, (int, float)):
                        cells.append(f'<c r="{ref}" t="n"><v>{value}</v></c>')
                    else:
                        cells.append(f'<c r="{ref}" t="s"><v>{_intern(str(value))}</v></c>')
                row_xml.append(f'<row r="{r_idx}">{"".join(cells)}</row>')
            zf.writestr(
                f"xl/{target}",
                (
                    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                    '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                    f"<sheetData>{''.join(row_xml)}</sheetData></worksheet>"
                ).encode(),
            )

        ss_rid = f"rId{len(sheets) + 1}"
        rels.append(
            f'<Relationship Id="{ss_rid}" '
            'Type="http://schemas.openxmlformats.org/officeDocument/'
            '2006/relationships/sharedStrings" '
            'Target="sharedStrings.xml"/>'
        )
        overrides.append(
            '<Override PartName="/xl/sharedStrings.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/>'
        )
        si = "".join(f"<si><t>{escape(text)}</t></si>" for text in shared)
        zf.writestr(
            "xl/sharedStrings.xml",
            (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                f'count="{len(shared)}" uniqueCount="{len(shared)}">{si}</sst>'
            ).encode(),
        )
        zf.writestr(
            "[Content_Types].xml",
            (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                '<Default Extension="rels" '
                'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                '<Default Extension="xml" ContentType="application/xml"/>'
                f"{''.join(overrides)}</Types>"
            ).encode(),
        )
        zf.writestr(
            "_rels/.rels",
            (
                b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                b'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                b'<Relationship Id="rId1" '
                b'Type="http://schemas.openxmlformats.org/officeDocument/'
                b'2006/relationships/officeDocument" '
                b'Target="xl/workbook.xml"/>'
                b"</Relationships>"
            ),
        )
        zf.writestr(
            "xl/workbook.xml",
            (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                f"<sheets>{''.join(wb_sheets)}</sheets></workbook>"
            ).encode(),
        )
        zf.writestr(
            "xl/_rels/workbook.xml.rels",
            (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                f"{''.join(rels)}</Relationships>"
            ).encode(),
        )
    return buf.getvalue()


def _synthetic_measured_curve(placa: Placa, *, sheet_name: str = "IV1") -> MeasuredCurve:
    v = np.linspace(0.0, placa.v_oc_v * 0.96, 25)
    i = placa.i_sc_a * (1.0 - (v / v[-1]) ** 6)
    i[-1] = 0.0
    p = v * i
    return MeasuredCurve(
        sheet_name=sheet_name,
        curve_id=sheet_name,
        volts=tuple(float(val) for val in v),
        amps=tuple(float(val) for val in i),
        watts=tuple(float(val) for val in p),
    )


def _synthetic_measurement_book(
    placa: Placa,
    *,
    plate_identity: str = "MOD-250",
    use_legacy_aliases: bool = False,
) -> LoadedMeasurementBook:
    c1 = _synthetic_measured_curve(placa, sheet_name="IV1")
    c2 = MeasuredCurve(
        sheet_name="IV2",
        curve_id="IV2",
        volts=c1.volts,
        amps=tuple(a * 0.85 for a in c1.amps),
        watts=tuple(w * 0.85 for w in c1.watts),
    )
    curve_headers = ["V", "I", "P"] if use_legacy_aliases else ["Volts", "Amps", "Watts"]
    info_headers: list[object] = [*INFO_LEGACY_COLUMNS, "Module"]
    info_rows: list[list[object]] = [
        [
            "IV1",
            "No",
            "2024-05-01 12:00:00",
            c1.p_mp_w,
            c1.i_sc_a,
            c1.v_oc_v,
            c1.amps[int(np.argmax(c1.watts))],
            c1.volts[int(np.argmax(c1.watts))],
            0.75,
            980.0,
            42.0,
            44.0,
            plate_identity,
        ],
        [
            "IV2",
            "No",
            "2024-05-01 13:00:00",
            c2.p_mp_w,
            c2.i_sc_a,
            c2.v_oc_v,
            c2.amps[int(np.argmax(c2.watts))],
            c2.volts[int(np.argmax(c2.watts))],
            0.74,
            830.0,
            39.0,
            41.0,
            plate_identity,
        ],
    ]
    raw = _build_xlsx_bytes(
        [
            ("IV2", [curve_headers, *zip(c2.volts, c2.amps, c2.watts, strict=True)]),
            ("Info", [info_headers, *info_rows]),
            ("IV1", [curve_headers, *zip(c1.volts, c1.amps, c1.watts, strict=True)]),
        ]
    )
    return load_measurement_book_bytes(raw)


def _assert_valid_simulated_curve(curve: SimulatedIVCurve) -> None:
    assert len(curve.voltage_v) == LEGACY_IV_GRID_POINTS
    assert len(curve.current_a) == LEGACY_IV_GRID_POINTS
    assert curve.voltage_v[0] == 0.0
    assert curve.voltage_v[-1] == curve.v_oc_v
    assert abs(curve.current_a[-1]) < 1e-10
    assert all(np.isfinite(curve.voltage_v)) and all(np.isfinite(curve.current_a))
    assert all(np.isfinite(list(curve.desoto_parameters.values())))
    assert all(np.isfinite(list(curve.metrics.values())))
    assert curve.mpp_point == (curve.v_mp_v, curve.i_mp_a, curve.p_mp_w)

    p = curve.desoto_parameters
    residuals = [
        curr
        - p["photocurrent"]
        + p["saturation_current"] * expm1((volt + curr * p["resistance_series"]) / p["nNsVth"])
        + (volt + curr * p["resistance_series"]) / p["resistance_shunt"]
        for volt, curr in zip(curve.voltage_v, curve.current_a, strict=True)
    ]
    assert max(abs(r) for r in residuals) < 1e-10


def _s3_daylight_sample_frame() -> pd.DataFrame:
    poa = pd.read_csv(MVP_G_CAPTURE, index_col=0, float_precision="round_trip")
    poa.index = pd.DatetimeIndex(pd.to_datetime(poa.index), name="Time")
    poa_inputs = poa.drop(columns=["TFeinman"]).iloc[8:18]
    return calculate_thermal_series(
        poa_inputs,
        (FaimanParameters(25.0, 6.84), SandiaParameters(1), NoctParameters(43.0)),
    )


# ---------------------------------------------------------------------------
# 1. PE executable end-to-consumer chain (S0 -> S1 -> S2 -> S3 -> S4 -> S5 -> S6)
# ---------------------------------------------------------------------------


def test_pe_executes_from_mvp_s0_to_s5_summary_consumers_for_one_and_two_modules(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _block_network(monkeypatch)
    assert set(IV_METHODS) == {"PE", "VE", "CI"}

    bundle = build_preset_bundle()
    weather = validate_tmy_weather(TMY_RAW_CSV)
    poa = calculate_poa(
        weather,
        latitude=MVP_LATITUDE_DEG,
        longitude=MVP_LONGITUDE_DEG,
        tilt=MVP_TILT_DEG,
        azimuth=MVP_AZIMUTH_DEG,
    )
    thermal = calculate_thermal_series(poa, bundle.faiman.to_parameters())
    annual_1 = calculate_electrical_series(thermal, bundle.placa, combination="F")
    summary_1 = build_summary(annual_1, combination="F")

    resume_1 = summary_1.resume
    resume_1_snapshot = resume_1.copy(deep=True)
    pe_1 = calculate_pe_iv(bundle.placa, resume_1)

    pd.testing.assert_frame_equal(resume_1, resume_1_snapshot, check_exact=True)
    assert pe_1.method == "PE"
    assert pe_1.module_count == 1
    assert pe_1.primary.legacy_variant == "IV_R"
    assert len(pe_1.primary.curves) == len(resume_1) == 5
    for curve in pe_1.primary.curves:
        _assert_valid_simulated_curve(curve)

    table_1 = pe_1.primary.table_dataframe()
    assert tuple(table_1.columns) == PE_TABLE_COLUMNS
    assert len(table_1) == 5

    # Two-module S4 -> S5 -> S6 (IV_R1 + IV_R2) isolated across distinct modules.
    placa_2 = _secondary_plate()
    g_sample = _s3_daylight_sample_frame()
    annual_2 = calculate_electrical_series(g_sample, [bundle.placa, placa_2], combination="F+S+N")
    summary_2 = build_summary(annual_2, combination="F+S+N")
    assert summary_2.resume2 is not None

    pe_2 = calculate_pe_iv(
        bundle.placa,
        summary_2.resume,
        second_placa=placa_2,
        second_conditions=summary_2.resume2,
    )
    assert pe_2.module_count == 2
    assert pe_2.primary.legacy_variant == "IV_R1"
    assert pe_2.secondary is not None
    assert pe_2.secondary.legacy_variant == "IV_R2"
    assert len(pe_2.primary.curves) == len(pe_2.secondary.curves) == 9
    assert pe_2.secondary.table_records != pe_2.primary.table_records
    for curve in pe_2.primary.curves + pe_2.secondary.curves:
        _assert_valid_simulated_curve(curve)


# ---------------------------------------------------------------------------
# 2. VE (IV_R_VE) executable with (G, T) grids & own/default gamma (1 & 2 modules)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "grid_factory",
    [
        lambda: pd.DataFrame(DEFAULT_VE_GRID, columns=["Geff", "Tcell"]),
        lambda: pd.DataFrame(
            [
                {"irradiancia": 950.0, "temperatura": 42.0},
                {"irradiancia": 400.0, "temperatura": 24.0},
            ]
        ),
        lambda: [(1000.0, 25.0), (500.0, 35.0)],
        lambda: [VECondition(800.0, 40.0, condition_id="NOCT_like")],
    ],
)
def test_ve_executes_grids_with_own_gamma_and_default_gamma(grid_factory: Any) -> None:
    placa = build_preset_plate()  # plate gamma = -0.5 %/degC
    grid = grid_factory()
    snapshot = grid.copy(deep=True) if isinstance(grid, pd.DataFrame) else None

    ve_default = calculate_ve_iv(placa, grid)
    ve_own_gamma = calculate_ve_iv(
        placa,
        grid,
        gamma_pmp_percent_per_c=placa.gamma_pmp_percent_per_c,
    )

    if snapshot is not None:
        pd.testing.assert_frame_equal(grid, snapshot, check_exact=True)

    assert ve_default.primary.legacy_variant == "IV_R_VE"
    assert ve_default.primary.effective_gamma_pmp_percent_per_c == LEGACY_VE_GAMMA_PMP_PERCENT_PER_C
    assert ve_default.primary.effective_assumptions["gamma_overridden"] is True

    assert ve_own_gamma.primary.effective_gamma_pmp_percent_per_c == -0.5
    assert ve_own_gamma.primary.fit_inputs["gamma_pmp"] == -0.5
    assert ve_own_gamma.primary.effective_assumptions["gamma_overridden"] is False
    assert (
        ve_own_gamma.primary.fit_parameters["Adjust"] != ve_default.primary.fit_parameters["Adjust"]
    )

    for res in (ve_default, ve_own_gamma):
        table = res.primary_table()
        assert tuple(table.columns) == VE_TABLE_COLUMNS
        assert len(table) == len(res.primary.curves)
        assert np.isfinite(table.to_numpy(dtype=np.float64)).all()
        for curve in res.primary.curves:
            _assert_valid_simulated_curve(curve)


def test_ve_two_modules_with_distinct_own_gammas_and_declared_failures() -> None:
    placa_1 = build_preset_plate()  # -0.5 %/degC
    placa_2 = _secondary_plate()  # -0.34 %/degC

    ve_two = calculate_ve_iv(
        placa_1,
        [(1000.0, 25.0), (750.0, 45.0)],
        gamma_pmp_percent_per_c=placa_1.gamma_pmp_percent_per_c,
        second_placa=placa_2,
        second_gamma_pmp_percent_per_c=placa_2.gamma_pmp_percent_per_c,
    )
    assert ve_two.module_count == 2
    assert ve_two.primary.effective_gamma_pmp_percent_per_c == -0.5
    assert ve_two.secondary is not None
    assert ve_two.secondary.module_index == 2
    assert ve_two.secondary.effective_gamma_pmp_percent_per_c == -0.34
    t1 = ve_two.primary_table()
    t2 = ve_two.secondary_table()
    assert t2 is not None
    assert tuple(t1.columns) == tuple(t2.columns) == VE_TABLE_COLUMNS
    assert len(t1) == len(t2) == 2
    for curve in ve_two.primary.curves + ve_two.secondary.curves:
        _assert_valid_simulated_curve(curve)

    # Declared validation failures
    with pytest.raises(IVValidationError):
        calculate_ve_iv(placa_1, [])
    with pytest.raises(IVValidationError):
        calculate_ve_iv(placa_1, pd.DataFrame({"Geff": [0.0], "Tcell": [25.0]}))
    with pytest.raises(IVValidationError):
        calculate_ve_iv(
            placa_1,
            pd.DataFrame({"irradiancia": [1000.0], "temperatura": [float("nan")]}),
        )
    with pytest.raises(IVValidationError):
        calculate_ve_iv(placa_1, [(1000.0, 25.0)], gamma_pmp_percent_per_c=1.5)
    with pytest.raises(IVValidationError):
        calculate_ve_iv(placa_1, [(1000.0, 25.0)], second_gamma_pmp_percent_per_c=-0.34)


# ---------------------------------------------------------------------------
# 3. CI (IV_CI & IV_CI2 uncorrected, 7 thermal combinations, B-09, declared errors)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("selector", "expected_models"),
    [
        ("F", ("faiman",)),
        ("S", ("sandia",)),
        ("N", ("noct",)),
        ("F+S", ("faiman", "sandia")),
        ("F+N", ("faiman", "noct")),
        ("S+N", ("sandia", "noct")),
        ("F+S+N", ("faiman", "sandia", "noct")),
    ],
)
def test_ci_uncorrected_reaches_iv_ci_and_iv_ci2_consumers_across_all_seven_combinations(
    monkeypatch: pytest.MonkeyPatch,
    selector: ElectricalCombinationKey,
    expected_models: tuple[ThermalModelKey, ...],
) -> None:
    _block_network(monkeypatch)
    placa_1 = build_preset_plate()
    placa_2 = _secondary_plate()
    book = _synthetic_measurement_book(placa_1, use_legacy_aliases=True)

    g_sample = _s3_daylight_sample_frame()
    annual_2 = calculate_electrical_series(g_sample, placa_2, combination=selector).primary.frame
    measured_2 = _synthetic_measured_curve(placa_2, sheet_name="MOD2")

    result = calculate_ci_iv(
        placa_1,
        measurement_irradiance_w_m2=980.0,
        measurement_temperature_c=42.0,
        measurement_book=book,
        correction_enabled=False,
        plate_identity="MOD-250",
        second_placa=placa_2,
        second_annual_series=annual_2,
        second_measured_curve=measured_2,
        second_selection=selector,
    )

    assert result.method == "CI"
    assert result.correction_enabled is False
    assert result.module_count == 2
    assert result.primary.legacy_variant == "IV_CI"
    assert result.primary.identity_validation is not None
    assert result.primary.identity_validation.passed is True
    _assert_valid_simulated_curve(result.primary.simulated_curve)
    t1 = result.primary.table_dataframe()
    assert tuple(t1.columns) == CI_TABLE_COLUMNS
    assert len(t1) == 2

    assert result.secondary is not None
    assert result.secondary.legacy_variant == "IV_CI2"
    assert frozenset(result.secondary.selection.models) == frozenset(expected_models)
    t2 = result.secondary.table_dataframe()
    assert tuple(t2.columns) == CI2_TABLE_COLUMNS
    expected_labels = [
        CI2_MEASURED_CONDITION_LABEL,
        *(CI2_MODEL_SPECS[m].condition_label for m in expected_models),
    ]
    assert t2["Condicion"].tolist() == expected_labels
    for curve in result.secondary.simulated_curves:
        _assert_valid_simulated_curve(curve)


def test_ci2_reproduces_b09_pandas_dtype_sensitivity_across_float64_and_object_frames() -> None:
    """B-09: legacy scalar-minus-list fails on Python float (object) vs numpy.float64.

    See ROADMAP.md rule 7. calculate_ci2_iv reproduces legacy IV_CI2's scalar-minus-list
    sensitivity: float64 DataFrames broadcast through numpy.float64 and succeed, while
    object-dtype DataFrames holding Python float scalars raise TypeError. Parity against
    the original .xlsx workbook remains pending.
    """
    placa = _secondary_plate()
    g_sample = _s3_daylight_sample_frame()
    annual = calculate_electrical_series(g_sample, placa, combination="F+S+N").primary.frame
    measured_df_float64 = _synthetic_measured_curve(placa, sheet_name="M2").to_dataframe()
    measured_df_object = measured_df_float64.astype(object)
    # Confirm object dtype holds built-in Python float scalars (where legacy B-09 raises TypeError).
    assert type(measured_df_object["Amps"].iloc[0]) is float

    res_float64 = calculate_ci2_iv(
        placa,
        annual,
        measurement_irradiance_w_m2=980.0,
        measurement_temperature_c=42.0,
        measured_curve=measured_df_float64,
        selection="F+S+N",
        correction_enabled=False,
    )
    assert len(res_float64.table_records) == 4
    assert np.isfinite(
        res_float64.table_dataframe().drop(columns=["Condicion"]).to_numpy(dtype=np.float64)
    ).all()

    with pytest.raises(TypeError, match="unsupported operand type"):
        calculate_ci2_iv(
            placa,
            annual,
            measurement_irradiance_w_m2=980.0,
            measurement_temperature_c=42.0,
            measured_curve=measured_df_object,
            selection="F+S+N",
            correction_enabled=False,
        )


def test_ci_declared_failures_for_correction_unavailable_identity_and_bad_inputs() -> None:
    placa = build_preset_plate()
    book = _synthetic_measurement_book(placa)
    g_sample = _s3_daylight_sample_frame()
    annual_f = calculate_electrical_series(g_sample, placa, combination="F").primary.frame
    measured_df = _synthetic_measured_curve(placa).to_dataframe()

    # Corrected path belongs to F2-022/F2-023 and must raise declared IVCorrectionUnavailableError.
    with pytest.raises(IVCorrectionUnavailableError):
        calculate_ci_iv(
            placa,
            measurement_irradiance_w_m2=980.0,
            measurement_temperature_c=42.0,
            measurement_book=book,
            correction_enabled=True,
        )
    with pytest.raises(IVCorrectionUnavailableError):
        calculate_ci2_iv(
            placa,
            annual_f,
            measurement_irradiance_w_m2=980.0,
            measurement_temperature_c=42.0,
            measured_curve=measured_df,
            selection="F",
            correction_enabled=True,
        )

    # R-04 identity mismatch raises PlateIdentityError.
    with pytest.raises(PlateIdentityError):
        calculate_ci_iv(
            _secondary_plate(),
            measurement_irradiance_w_m2=980.0,
            measurement_temperature_c=42.0,
            measurement_book=book,
            plate_identity="WRONG-ID",
        )

    # Non-bool correction flag, missing annual columns, non-finite inputs raise IVValidationError.
    bad_flag: Any = "no"
    with pytest.raises(IVValidationError):
        calculate_ci_iv(
            placa,
            measurement_irradiance_w_m2=980.0,
            measurement_temperature_c=42.0,
            measurement_book=book,
            correction_enabled=bad_flag,
        )
    with pytest.raises(IVValidationError):
        calculate_ci2_iv(
            placa,
            annual_f.drop(columns=["Pmax_F"]),
            measurement_irradiance_w_m2=980.0,
            measurement_temperature_c=42.0,
            measured_curve=measured_df,
            selection="F",
        )
    bad_curve = measured_df.copy(deep=True)
    bad_curve.iloc[0, 1] = float("nan")
    with pytest.raises(IVValidationError):
        calculate_ci2_iv(
            placa,
            annual_f,
            measurement_irradiance_w_m2=980.0,
            measurement_temperature_c=42.0,
            measured_curve=bad_curve,
            selection="F",
        )


# ---------------------------------------------------------------------------
# 4. Simulation boundaries: iv.py solver failure + application/API consumers
# ---------------------------------------------------------------------------


def test_simulation_routes_reach_application_and_api_consumers_with_declared_outcomes() -> None:
    placa = build_preset_plate()
    # Unsolvable diode fit (v_mp nearly equal to v_oc) must fail declaratively.
    unsolvable_plate = build_manual_plate(
        ManualPlateInput(
            p_max_w=326.0,
            v_mp_v=37.849,
            i_mp_a=8.649,
            v_oc_v=37.85,
            i_sc_a=8.65,
            alpha_sc_percent_per_c=0.01,
            beta_voc_percent_per_c=-0.31,
            gamma_pmp_percent_per_c=-0.5,
            cells_in_series=60,
            temp_ref_c=25.0,
            cell_type="polySi",
        )
    )
    with pytest.raises(IVCalculationError):
        calculate_ve_iv(unsolvable_plate, [(1000.0, 25.0)])

    # Application & HTTP compatibility simulation route agrees with iv.py PE single-diode curve.
    pe_result = calculate_pe_iv(
        placa,
        [
            {
                "Condiciones": "MaxPower",
                "Geff": 1000.0,
                "Tcell": 45.0,
                "Voc": 35.1,
                "Isc": 8.7,
                "Potencia": 226.5,
                "Vm": 27.6,
                "Im": 8.21,
            }
        ],
    )
    compat_payload: dict[str, Any] = {
        "model_id": "legacy-iv-r-v1",
        "module": {
            "p_mp_w": placa.p_max_w,
            "v_mp_v": placa.v_mp_v,
            "i_mp_a": placa.i_mp_a,
            "v_oc_v": placa.v_oc_v,
            "i_sc_a": placa.i_sc_a,
            "alpha_sc_percent_per_c": placa.alpha_sc_percent_per_c,
            "beta_voc_percent_per_c": placa.beta_voc_percent_per_c,
            "gamma_pmp_percent_per_c": placa.gamma_pmp_percent_per_c,
            "cells_in_series": placa.cells_in_series,
            "source_reference_temperature_c": placa.temp_ref_c,
            "source_cell_type": placa.cell_type,
        },
        "cases": [
            {
                "condition_id": "MaxPower",
                "effective_irradiance_w_m2": 1000.0,
                "cell_temperature_c": 45.0,
                "comparison_i_sc_a": 8.7,
                "comparison_v_oc_v": 35.1,
                "comparison_i_mp_a": 8.21,
                "comparison_v_mp_v": 27.6,
                "comparison_p_mp_w": 226.5,
            }
        ],
    }
    app_response = reproduce_legacy_iv(LegacyIVRequest.model_validate(compat_payload))
    assert isinstance(app_response, LegacyIVResponse)
    assert tuple(app_response.cases[0].voltage_v) == pe_result.primary.curves[0].voltage_v
    assert tuple(app_response.cases[0].current_a) == pe_result.primary.curves[0].current_a
    assert tuple(app_response.table_records[0]) == pe_result.primary.table_records[0]

    bad_compat = dict(compat_payload)
    bad_compat["module"] = {
        **compat_payload["module"],
        "v_mp_v": unsolvable_plate.v_mp_v,
        "i_mp_a": unsolvable_plate.i_mp_a,
    }
    with pytest.raises(LegacyCalculationError):
        reproduce_legacy_iv(LegacyIVRequest.model_validate(bad_compat))

    forward_payload: dict[str, Any] = {
        "site": {
            "latitude_deg": MVP_LATITUDE_DEG,
            "longitude_deg": MVP_LONGITUDE_DEG,
            "timezone": "America/Mexico_City",
        },
        "module": {
            "kind": "manual",
            "name": "Temixco-preset-forward",
            "cell_type": "polySi",
            "cells_in_series": 60,
            "v_mp_v": 30.12,
            "i_mp_a": 8.3,
            "v_oc_v": 37.85,
            "i_sc_a": 8.65,
            "alpha_sc_a_per_c": (0.01 / 100.0) * 8.65,
            "beta_voc_v_per_c": (-0.31 / 100.0) * 37.85,
            "gamma_pmp_percent_per_c": -0.5,
            "reference_irradiance_w_m2": 1000.0,
            "reference_cell_temperature_c": 25.0,
        },
        "operating_point": {"effective_irradiance_w_m2": 980.0, "cell_temperature_c": 42.0},
        "model_id": "pending-forward-iv-v1",
    }
    with pytest.raises(SimulationUnavailable):
        request_module_iv(ModuleIVRequest.model_validate(forward_payload))

    with TestClient(app) as client:
        ok_http = client.post("/api/v1/compatibility/iv-r", json=compat_payload)
        assert ok_http.status_code == 200
        assert ok_http.json()["table_records"] == app_response.table_records

        fail_http = client.post("/api/v1/compatibility/iv-r", json=bad_compat)
        assert fail_http.status_code == 400
        assert fail_http.json()["code"] == "legacy_iv_calculation_failed"

        unavail_http = client.post("/api/v1/module-iv", json=forward_payload)
        assert unavail_http.status_code == 501
        assert unavail_http.json()["code"] == "module_iv_not_implemented"
