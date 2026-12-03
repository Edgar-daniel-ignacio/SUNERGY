"""S0 effective nameplate (Placa / C-06) construction from preset, manual, and CEC inputs.

Anchored to legacy/Input_File_DIV_Mac_Informe.py:474 (Data_filter), :982-1057
(Placa_Prueba/Placa_D1/Placa_D2), and legacy/GIU_Final_Presetacion.py:675-805, 969-1440.
All temperature coefficients enter and remain in %/degC in Placa; downstream calculation
modules own percent-to-absolute conversions.
"""

import csv
import io
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Final, Literal, get_args

from pydantic import (
    AliasChoices,
    ConfigDict,
    Field,
    ValidationError,
    ValidationInfo,
    field_validator,
    model_validator,
)

from sunergy.catalog import read_catalog_snapshot
from sunergy.contracts import (
    PLACA_LEGACY_KEYS,
    BoundaryModel,
    CatalogModule,
    CellType,
    NonEmpty,
    Placa,
)
from sunergy.thermal_contracts import FaimanProfile, NoctProfile

LEGACY_AREA_M2: Final[float] = 1.33
LEGACY_BOLTZMANN_J_PER_K: Final[float] = 1.380649e-23
LEGACY_ELEMENTARY_CHARGE_C: Final[float] = 1.602176634e-19

# Exact raw values returned by legacy Placa_Prueba (Input_File_DIV_Mac_Informe.py:984-1013)
# plus the legacy thermal defaults for Prueba(Temixco):
# - U_0 = 25.0 (:730) and U_1 = 6.84 (:734) in Feinman_options (:723-742)
# - noct = 43.0 (:752) in NOCT_In (:745-760)
# Note cells_in_series is float(60) == 60.0 in legacy; Placa normalizes it to int(60).
PRUEBA_TEMIXCO_RAW: Final[dict[str, float | str]] = {
    "Pmax": 250.0,
    "Vmax60": 30.12,
    "Imax": 8.30,
    "Voc": 37.85,
    "Isc": 8.65,
    "alpha": 0.01,
    "beta": -0.31,
    "deltha": -0.5,
    "cells_in_series": 60.0,
    "temp_ref": 25.0,
    "cell_type": "polySi",
    "A": LEGACY_AREA_M2,
    "Boltzmann": LEGACY_BOLTZMANN_J_PER_K,
    "Elementary_charge": LEGACY_ELEMENTARY_CHARGE_C,
    "U_0": 25.0,
    "U_1": 6.84,
    "noct": 43.0,
}

CEC_WORKBOOK_COLUMNS: Final[tuple[str, ...]] = (
    "Manufacturer",
    "Model Number",
    "Nameplate Pmax",
    "Nameplate Vpmax",
    "Nameplate Ipmax",
    "Nameplate Voc",
    "Nameplate Isc",
    "αIsc",
    "βVoc",
    "γPmax",
    "N_s",
    "Average NOCT",
    "Technology",
)

# Explicit CEC Technology -> CellType conversion table (F2-001/F2-002).
# Observed Technology values across the 20,538 rows of tests/fixtures/legacy/cec/catalog.csv:
#   - Mono-c-Si (14,943 rows) -> "monoSi"
#   - Multi-c-Si (5,300 rows) -> "multiSi"
#   - CdTe (107 rows)         -> "cdte"
#   - CIGS (16 rows)          -> "cigs"
#   - a-Si/nc (6 rows)        -> "amorphous"
# The 6th value, "Thin Film" (166 rows), is a module family rather than a specific cell
# material and is rejected per row without guessing an equivalence.
CEC_TECHNOLOGY_TO_CELL_TYPE: Final[dict[str, CellType]] = {
    "Mono-c-Si": "monoSi",
    "Multi-c-Si": "multiSi",
    "CdTe": "cdte",
    "CIGS": "cigs",
    "a-Si/nc": "amorphous",
}
CEC_UNMAPPED_TECHNOLOGY_FAMILY: Final[str] = "Thin Film"
CEC_THIN_FILM_AFFECTED_ROWS: Final[int] = 166
_CANONICAL_CELL_TYPES: Final[frozenset[str]] = frozenset(get_args(CellType))


def map_cec_technology(
    value: str,
    *,
    affected_rows: int = CEC_THIN_FILM_AFFECTED_ROWS,
) -> CellType:
    """Map an explicit CEC Technology value to CellType; reject 'Thin Film' without guessing."""
    if value == CEC_UNMAPPED_TECHNOLOGY_FAMILY:
        scope_note = (
            f"affects {CEC_THIN_FILM_AFFECTED_ROWS} rows in the CEC catalog"
            if affected_rows == CEC_THIN_FILM_AFFECTED_ROWS
            else (
                f"affects {affected_rows} rows in input; "
                f"{CEC_THIN_FILM_AFFECTED_ROWS} in the CEC catalog"
            )
        )
        raise ValueError(
            f"Unsupported CEC Technology {CEC_UNMAPPED_TECHNOLOGY_FAMILY!r}: "
            f"'Thin Film' is a module family rather than a specific CellType material "
            f"({scope_note}); rejecting row instead of guessing an equivalence."
        )
    mapped = CEC_TECHNOLOGY_TO_CELL_TYPE.get(value)
    if mapped is not None:
        return mapped
    raise ValueError(
        f"Unsupported CEC Technology {value!r}; "
        f"expected one of {tuple(CEC_TECHNOLOGY_TO_CELL_TYPE)}"
    )


class CatalogUnavailableError(FileNotFoundError):
    """Legacy CEC catalog artifact (Libro1.xlsx / F2-002 fixture) is absent or unsupported."""


def _normalize_integral_float_cells(value: object) -> object:
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def _check_ordered_nameplate_points(
    v_mp_v: float,
    v_oc_v: float,
    i_mp_a: float,
    i_sc_a: float,
) -> None:
    if v_mp_v >= v_oc_v or i_mp_a >= i_sc_a:
        raise ValueError("MPP voltage/current must be below open/short circuit values")


class PresetPlateInput(BoundaryModel):
    """S0 preset selector ('SELEC' -> Prueba(Temixco)); rejects custom overrides."""

    kind: Literal["preset"] = "preset"
    preset_id: Literal["prueba_temixco"] = "prueba_temixco"
    noct_c: float | None = Field(default_factory=lambda: float(PRUEBA_TEMIXCO_RAW["noct"]), gt=20)


class PresetPlateBundle(BoundaryModel):
    """Effective S0 Prueba(Temixco) Placa together with its legacy Faiman and NOCT profiles."""

    placa: Placa
    faiman: FaimanProfile
    noct: NoctProfile


class ManualPlateInput(BoundaryModel):
    """S0 manual nameplate input ('INSERT'); requires explicit %/degC coefficients and temp_ref.

    Distinct from contracts.ManualModule (reserved for ModuleIVRequest), which omits Pmax and
    carries A/degC and V/degC coefficients.
    """

    kind: Literal["manual"] = "manual"
    p_max_w: float = Field(gt=0)
    v_mp_v: float = Field(gt=0)
    i_mp_a: float = Field(gt=0)
    v_oc_v: float = Field(gt=0)
    i_sc_a: float = Field(gt=0)
    alpha_sc_percent_per_c: float = Field(
        ge=-1.0, le=1.0, description="Isc temperature coefficient, %/degC"
    )
    beta_voc_percent_per_c: float = Field(
        ge=-1.0, le=1.0, description="Voc temperature coefficient, %/degC"
    )
    gamma_pmp_percent_per_c: float = Field(
        ge=-1.0, le=1.0, description="Pmp temperature coefficient, %/degC"
    )
    cells_in_series: int = Field(gt=0, strict=True)
    temp_ref_c: float = Field(gt=-273.15)
    cell_type: CellType
    noct_c: float | None = Field(default=None, gt=20)

    @field_validator("cells_in_series", mode="before")
    @classmethod
    def normalize_integral_float_cells(cls, value: object) -> object:
        return _normalize_integral_float_cells(value)

    @model_validator(mode="after")
    def ordered_nameplate_points(self) -> "ManualPlateInput":
        _check_ordered_nameplate_points(self.v_mp_v, self.v_oc_v, self.i_mp_a, self.i_sc_a)
        return self


class CecCatalogRow(BoundaryModel):
    """Inspected Libro1.xlsx CEC row schema (GIU_Final_Presetacion.py:768-805, 993-1077).

    Requires Manufacturer, Model Number, and Average NOCT instead of an independent temp_ref.
    Legacy places Average NOCT into Placa.temp_ref_c (IN-02).
    """

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, populate_by_name=True)

    manufacturer: NonEmpty = Field(validation_alias=AliasChoices("Manufacturer", "manufacturer"))
    model_number: NonEmpty = Field(validation_alias=AliasChoices("Model Number", "model_number"))
    nameplate_pmax_w: float = Field(
        gt=0, validation_alias=AliasChoices("Nameplate Pmax", "nameplate_pmax_w")
    )
    nameplate_vpmax_v: float = Field(
        gt=0, validation_alias=AliasChoices("Nameplate Vpmax", "nameplate_vpmax_v")
    )
    nameplate_ipmax_a: float = Field(
        gt=0, validation_alias=AliasChoices("Nameplate Ipmax", "nameplate_ipmax_a")
    )
    nameplate_voc_v: float = Field(
        gt=0, validation_alias=AliasChoices("Nameplate Voc", "nameplate_voc_v")
    )
    nameplate_isc_a: float = Field(
        gt=0, validation_alias=AliasChoices("Nameplate Isc", "nameplate_isc_a")
    )
    alpha_isc_percent_per_c: float = Field(
        ge=-1.0,
        le=1.0,
        description="Catalog Isc temperature coefficient, %/degC",
        validation_alias=AliasChoices("αIsc", "alpha_isc_percent_per_c"),
    )
    beta_voc_percent_per_c: float = Field(
        ge=-1.0,
        le=1.0,
        description="Catalog Voc temperature coefficient, %/degC",
        validation_alias=AliasChoices("βVoc", "beta_voc_percent_per_c"),
    )
    gamma_pmp_percent_per_c: float = Field(
        ge=-1.0,
        le=1.0,
        description="Catalog Pmp temperature coefficient, %/degC",
        validation_alias=AliasChoices("γPmax", "gamma_pmp_percent_per_c"),
    )
    n_s: int = Field(gt=0, strict=True, validation_alias=AliasChoices("N_s", "n_s"))
    average_noct_c: float = Field(
        gt=-273.15,
        description="Catalog Average NOCT placed into temp_ref_c by legacy (IN-02)",
        validation_alias=AliasChoices("Average NOCT", "average_noct_c"),
    )
    technology: CellType = Field(validation_alias=AliasChoices("Technology", "technology"))

    @field_validator("technology", mode="before")
    @classmethod
    def map_cec_technology_to_cell_type(cls, value: object, info: ValidationInfo) -> object:
        if isinstance(value, str):
            if value in _CANONICAL_CELL_TYPES:
                return value
            context = info.context if isinstance(info.context, Mapping) else None
            raw_affected = context.get("thin_film_affected_rows") if context is not None else None
            affected = (
                raw_affected
                if isinstance(raw_affected, int) and not isinstance(raw_affected, bool)
                else CEC_THIN_FILM_AFFECTED_ROWS
            )
            return map_cec_technology(value, affected_rows=affected)
        return value

    @field_validator("n_s", mode="before")
    @classmethod
    def normalize_integral_float_cells(cls, value: object) -> object:
        return _normalize_integral_float_cells(value)

    @model_validator(mode="after")
    def ordered_nameplate_points(self) -> "CecCatalogRow":
        _check_ordered_nameplate_points(
            self.nameplate_vpmax_v,
            self.nameplate_voc_v,
            self.nameplate_ipmax_a,
            self.nameplate_isc_a,
        )
        return self


class CecPlateInput(BoundaryModel):
    """S0 CEC catalog selection backed by an explicit validated Libro1.xlsx row."""

    kind: Literal["cec"] = "cec"
    row: CecCatalogRow
    noct_c: float | None = Field(default=None, gt=20)


PlateInput = PresetPlateInput | ManualPlateInput | CecPlateInput


def build_preset_plate(
    spec: PresetPlateInput | Mapping[str, Any] | None = None,
) -> Placa:
    """Build Placa from legacy Prueba(Temixco) constants, normalizing 60.0 -> 60."""
    if spec is None:
        parsed = PresetPlateInput()
    elif isinstance(spec, PresetPlateInput):
        parsed = spec
    else:
        parsed = PresetPlateInput.model_validate(spec)
    return Placa.model_validate(
        {
            "p_max_w": PRUEBA_TEMIXCO_RAW["Pmax"],
            "v_mp_v": PRUEBA_TEMIXCO_RAW["Vmax60"],
            "i_mp_a": PRUEBA_TEMIXCO_RAW["Imax"],
            "v_oc_v": PRUEBA_TEMIXCO_RAW["Voc"],
            "i_sc_a": PRUEBA_TEMIXCO_RAW["Isc"],
            "alpha_sc_percent_per_c": PRUEBA_TEMIXCO_RAW["alpha"],
            "beta_voc_percent_per_c": PRUEBA_TEMIXCO_RAW["beta"],
            "gamma_pmp_percent_per_c": PRUEBA_TEMIXCO_RAW["deltha"],
            "cells_in_series": PRUEBA_TEMIXCO_RAW["cells_in_series"],
            "temp_ref_c": PRUEBA_TEMIXCO_RAW["temp_ref"],
            "cell_type": PRUEBA_TEMIXCO_RAW["cell_type"],
            "area_m2": PRUEBA_TEMIXCO_RAW["A"],
            "boltzmann_j_per_k": PRUEBA_TEMIXCO_RAW["Boltzmann"],
            "elementary_charge_c": PRUEBA_TEMIXCO_RAW["Elementary_charge"],
            "noct_c": (parsed.noct_c if parsed.noct_c is not None else PRUEBA_TEMIXCO_RAW["noct"]),
        }
    )


def build_preset_bundle(
    spec: PresetPlateInput | Mapping[str, Any] | None = None,
) -> PresetPlateBundle:
    """Build S0 Prueba(Temixco) Placa plus its legacy Faiman (U_0, U_1) and NOCT profiles.

    Anchored to legacy Placa_Prueba (Input_File_DIV_Mac_Informe.py:984-1013),
    Feinman_options (Input_File_DIV_Mac_Informe.py:723-742, :730 U_0=25.0, :734 U_1=6.84),
    and NOCT_In (Input_File_DIV_Mac_Informe.py:745-760, :752 noct=43).
    """
    placa = build_preset_plate(spec)
    assert placa.noct_c is not None
    faiman = FaimanProfile(
        profile_id="legacy-faiman-v1",
        u0_w_m2_k=float(PRUEBA_TEMIXCO_RAW["U_0"]),
        u1_w_m2_k_per_m_s=float(PRUEBA_TEMIXCO_RAW["U_1"]),
    )
    noct = NoctProfile(
        profile_id="legacy-noct-v1",
        nominal_operating_temperature_c=placa.noct_c,
    )
    return PresetPlateBundle(placa=placa, faiman=faiman, noct=noct)


def build_manual_plate(spec: ManualPlateInput | Mapping[str, Any]) -> Placa:
    """Build Placa from manual S0 inputs without discarding user fields (avoids B-06)."""
    parsed = spec if isinstance(spec, ManualPlateInput) else ManualPlateInput.model_validate(spec)
    return Placa.model_validate(
        {
            "p_max_w": parsed.p_max_w,
            "v_mp_v": parsed.v_mp_v,
            "i_mp_a": parsed.i_mp_a,
            "v_oc_v": parsed.v_oc_v,
            "i_sc_a": parsed.i_sc_a,
            "alpha_sc_percent_per_c": parsed.alpha_sc_percent_per_c,
            "beta_voc_percent_per_c": parsed.beta_voc_percent_per_c,
            "gamma_pmp_percent_per_c": parsed.gamma_pmp_percent_per_c,
            "cells_in_series": parsed.cells_in_series,
            "temp_ref_c": parsed.temp_ref_c,
            "cell_type": parsed.cell_type,
            "area_m2": LEGACY_AREA_M2,
            "boltzmann_j_per_k": LEGACY_BOLTZMANN_J_PER_K,
            "elementary_charge_c": LEGACY_ELEMENTARY_CHARGE_C,
            "noct_c": parsed.noct_c,
        }
    )


def build_cec_plate(
    source: CecPlateInput | CecCatalogRow | Mapping[str, Any],
    *,
    noct_c: float | None = None,
) -> Placa:
    """Build Placa from a CEC catalog row, preserving IN-02 (Average NOCT -> temp_ref_c)."""
    if isinstance(source, CecPlateInput):
        row = source.row
        if noct_c is not None and source.noct_c is not None and noct_c != source.noct_c:
            raise ValueError("Conflicting noct_c values provided for CEC plate")
        effective_noct = noct_c if noct_c is not None else source.noct_c
    elif isinstance(source, CecCatalogRow):
        row = source
        effective_noct = noct_c
    else:
        row = CecCatalogRow.model_validate(source)
        effective_noct = noct_c

    return Placa.model_validate(
        {
            "p_max_w": row.nameplate_pmax_w,
            "v_mp_v": row.nameplate_vpmax_v,
            "i_mp_a": row.nameplate_ipmax_a,
            "v_oc_v": row.nameplate_voc_v,
            "i_sc_a": row.nameplate_isc_a,
            "alpha_sc_percent_per_c": row.alpha_isc_percent_per_c,
            "beta_voc_percent_per_c": row.beta_voc_percent_per_c,
            "gamma_pmp_percent_per_c": row.gamma_pmp_percent_per_c,
            "cells_in_series": row.n_s,
            "temp_ref_c": row.average_noct_c,
            "cell_type": row.technology,
            "area_m2": LEGACY_AREA_M2,
            "boltzmann_j_per_k": LEGACY_BOLTZMANN_J_PER_K,
            "elementary_charge_c": LEGACY_ELEMENTARY_CHARGE_C,
            "noct_c": effective_noct,
        }
    )


class CecCatalogRejection(BoundaryModel):
    """Single rejected CEC catalog row with CSV provenance and explicit failure reason."""

    csv_row: int = Field(ge=2, strict=True)
    manufacturer: str
    model_number: str
    technology: str
    error: str


class CecCatalogLoadResult(BoundaryModel):
    """Validated CEC catalog rows paired with explicit per-row rejections."""

    rows: tuple[CecCatalogRow, ...]
    rejections: tuple[CecCatalogRejection, ...]
    thin_film_rejected_count: int = Field(ge=0, strict=True)


def parse_cec_csv_row(
    raw: Mapping[str, Any],
    *,
    thin_film_affected_rows: int = CEC_THIN_FILM_AFFECTED_ROWS,
) -> CecCatalogRow:
    """Project and validate a single CEC CSV record into CecCatalogRow without relaxing rules."""
    missing = [col for col in CEC_WORKBOOK_COLUMNS if col not in raw]
    if missing:
        raise ValueError(f"CEC catalog row is missing required columns: {missing}")
    projected: dict[str, Any] = {col: raw[col] for col in CEC_WORKBOOK_COLUMNS}
    raw_ns = projected["N_s"]
    if isinstance(raw_ns, str):
        stripped_ns = raw_ns.strip()
        if not stripped_ns:
            raise ValueError("CEC catalog row has empty N_s")
        try:
            parsed_ns = float(stripped_ns)
        except ValueError as exc:
            raise ValueError(f"CEC catalog row has non-numeric N_s {raw_ns!r}") from exc
        if not parsed_ns.is_integer():
            raise ValueError(f"CEC catalog row has non-integral N_s {raw_ns!r}")
        projected["N_s"] = int(parsed_ns)
    return CecCatalogRow.model_validate(
        projected,
        context={"thin_film_affected_rows": thin_film_affected_rows},
    )


def load_cec_catalog_csv(
    path: Path,
    *,
    expected_sha256: str,
) -> CecCatalogLoadResult:
    """Load a CEC catalog CSV snapshot, mapping known technologies and rejecting 'Thin Film'."""
    raw_bytes = read_catalog_snapshot(path, expected_sha256=expected_sha256)
    reader = csv.DictReader(io.StringIO(raw_bytes.decode("utf-8"), newline=""))
    fieldnames = set(reader.fieldnames or ())
    if reader.fieldnames is None or not (set(CEC_WORKBOOK_COLUMNS) <= fieldnames):
        missing = sorted(set(CEC_WORKBOOK_COLUMNS) - fieldnames)
        raise ValueError(f"CEC catalog CSV {path} is missing required columns: {missing}")
    raw_records = list(reader)
    thin_film_count = sum(
        1 for rec in raw_records if rec.get("Technology") == CEC_UNMAPPED_TECHNOLOGY_FAMILY
    )
    accepted: list[CecCatalogRow] = []
    rejected: list[CecCatalogRejection] = []
    thin_film_rejected = 0
    for csv_row, rec in enumerate(raw_records, start=2):
        try:
            accepted.append(parse_cec_csv_row(rec, thin_film_affected_rows=thin_film_count))
        except (ValidationError, ValueError) as exc:
            tech = rec.get("Technology", "")
            if tech == CEC_UNMAPPED_TECHNOLOGY_FAMILY:
                thin_film_rejected += 1
            rejected.append(
                CecCatalogRejection(
                    csv_row=csv_row,
                    manufacturer=rec.get("Manufacturer", ""),
                    model_number=rec.get("Model Number", ""),
                    technology=tech,
                    error=str(exc),
                )
            )
    return CecCatalogLoadResult(
        rows=tuple(accepted),
        rejections=tuple(rejected),
        thin_film_rejected_count=thin_film_rejected,
    )


def filter_cec_rows(
    rows: Sequence[CecCatalogRow | Mapping[str, Any]],
    *,
    p_max_w: Sequence[float] | None = None,
    model_numbers: Sequence[str] | None = None,
    manufacturers: Sequence[str] | None = None,
) -> tuple[CecCatalogRow, ...]:
    """Filter CEC catalog rows by Nameplate Pmax, Model Number, and Manufacturer."""
    validated = [
        row if isinstance(row, CecCatalogRow) else CecCatalogRow.model_validate(row) for row in rows
    ]
    p_filter = set(p_max_w) if p_max_w is not None else None
    model_filter = set(model_numbers) if model_numbers is not None else None
    manufacturer_filter = set(manufacturers) if manufacturers is not None else None
    return tuple(
        row
        for row in validated
        if (p_filter is None or row.nameplate_pmax_w in p_filter)
        and (model_filter is None or row.model_number in model_filter)
        and (manufacturer_filter is None or row.manufacturer in manufacturer_filter)
    )


def resolve_cec_catalog_module(
    module: CatalogModule,
    *,
    catalog_path: Path | None = None,
) -> tuple[Placa, ...]:
    """Explicit failure boundary for repository CEC lookups while Libro1.xlsx is missing."""
    if catalog_path is not None:
        if catalog_path.is_file():
            read_catalog_snapshot(
                catalog_path,
                expected_sha256=module.source_record.snapshot_sha256,
            )
            raise CatalogUnavailableError(
                f"Catalog snapshot {catalog_path} verified by SHA-256, but legacy CEC workbook "
                "normalization awaits F2-002 fixture schema definition (openpyxl is not installed)."
            )
        raise CatalogUnavailableError(
            f"Catalog file {catalog_path} does not exist "
            f"(config/sources.yaml: legacy_module_workbook, status=missing; F2-002 pending) "
            f"for record_id={module.source_record.record_id!r}."
        )
    raise CatalogUnavailableError(
        "Legacy CEC catalog 'Libro1.xlsx' is missing from the repository "
        "(config/sources.yaml: legacy_module_workbook, status=missing; F2-002 fixture pending) "
        f"for record_id={module.source_record.record_id!r}."
    )


def placa_to_c06(placa: Placa) -> dict[str, float | int | str]:
    """Serialize Placa to the exact 14-key C-06 legacy dictionary (PLACA_LEGACY_KEYS)."""
    c06: dict[str, float | int | str] = {
        "Pmax": placa.p_max_w,
        "Vmax60": placa.v_mp_v,
        "Imax": placa.i_mp_a,
        "Voc": placa.v_oc_v,
        "Isc": placa.i_sc_a,
        "alpha": placa.alpha_sc_percent_per_c,
        "beta": placa.beta_voc_percent_per_c,
        "deltha": placa.gamma_pmp_percent_per_c,
        "cells_in_series": placa.cells_in_series,
        "temp_ref": placa.temp_ref_c,
        "cell_type": placa.cell_type,
        "A": placa.area_m2,
        "Boltzmann": placa.boltzmann_j_per_k,
        "Elementary_charge": placa.elementary_charge_c,
    }
    assert tuple(c06) == PLACA_LEGACY_KEYS
    return c06


def build_plate(spec: PlateInput | Mapping[str, Any]) -> Placa:
    """Build a single effective S0 Placa from a preset, manual, or CEC plate input."""
    if isinstance(spec, PresetPlateInput):
        return build_preset_plate(spec)
    if isinstance(spec, ManualPlateInput):
        return build_manual_plate(spec)
    if isinstance(spec, CecPlateInput):
        return build_cec_plate(spec)
    kind = spec.get("kind")
    if kind == "preset":
        return build_preset_plate(PresetPlateInput.model_validate(spec))
    if kind == "manual":
        return build_manual_plate(spec)
    if kind == "cec":
        return build_cec_plate(CecPlateInput.model_validate(spec))
    raise ValueError(f"Unsupported S0 plate origin kind: {kind!r}")


def build_plates(specs: Sequence[PlateInput | Mapping[str, Any]]) -> tuple[Placa, ...]:
    """Build 1 or 2 effective S0 Placa contracts from preset, manual, or CEC inputs."""
    if len(specs) not in (1, 2):
        raise ValueError("S0 supports 1 or 2 modules per run")
    return tuple(build_plate(spec) for spec in specs)


def build_c06_plates(
    specs: Sequence[PlateInput | Mapping[str, Any]],
) -> tuple[dict[str, float | int | str], ...]:
    """Build 1 or 2 validated 14-key C-06 dictionaries from preset, manual, or CEC inputs."""
    return tuple(placa_to_c06(placa) for placa in build_plates(specs))
