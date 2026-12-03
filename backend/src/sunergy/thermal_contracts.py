"""External contracts for the S3 thermal kernels, separate from HTTP transport.

All points and parameters are required. Source normalization must already have
explicitly supplied total plane-of-array irradiance, ambient temperature and wind
in these units. These models do not interpret timestamps or fill missing records.
"""

from math import isfinite
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator

from sunergy.contracts import BoundaryModel, NonEmpty
from sunergy.thermal import (
    THERMAL_MODELS_BY_PROFILE,
    FaimanParameters,
    NoctParameters,
    SandiaParameters,
    ThermalOutputColumn,
    ThermalParameters,
    ThermalPoint,
    ThermalProfileId,
    ThermalResult,
)


class ThermalPointInput(BoundaryModel):
    record_id: NonEmpty
    poa_global_w_m2: float = Field(
        ge=0, description="Total incident plane-of-array irradiance W/m2"
    )
    ambient_temperature_c: float = Field(
        gt=-273.15, description="Ambient dry-bulb temperature degC"
    )
    wind_speed_m_s: float = Field(
        ge=0, description="Wind speed at coefficient-reference height, m/s"
    )


class FaimanProfile(BoundaryModel):
    profile_id: Literal["legacy-faiman-v1"]
    u0_w_m2_k: float = Field(gt=0, description="Combined constant heat-loss coefficient W/(m2 K)")
    u1_w_m2_k_per_m_s: float = Field(gt=0, description="Wind heat-loss coefficient W/(m2 K (m/s))")

    def validate_points(self, points: tuple[ThermalPointInput, ...]) -> None:
        for point in points:
            loss_factor = self.u0_w_m2_k + self.u1_w_m2_k_per_m_s * point.wind_speed_m_s
            if not isfinite(loss_factor) or loss_factor <= 0:
                raise ValueError("Combined heat-loss factor must be finite and positive")

    def to_parameters(self) -> FaimanParameters:
        return FaimanParameters(self.u0_w_m2_k, self.u1_w_m2_k_per_m_s)


class SandiaProfile(BoundaryModel):
    profile_id: Literal["legacy-sandia-v1"]
    mounting_selector: Literal[1, 2, 3, 4] = Field(
        description=(
            "Legacy Sandia mounting selector 1..4 (Input_File_DIV_Mac_Informe.py:769-778): "
            "1=glass/glass open-rack, 2=glass/glass close-roof, "
            "3=glass/polymer open/rack, 4=glass/polymer insulated back"
        )
    )

    @field_validator("mounting_selector", mode="before")
    @classmethod
    def require_int_selector(cls, value: object) -> object:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("Sandia mounting_selector must be an integer in {1, 2, 3, 4}")
        return value

    def validate_points(self, points: tuple[ThermalPointInput, ...]) -> None:
        del points

    def to_parameters(self) -> SandiaParameters:
        return SandiaParameters(self.mounting_selector)


class NoctProfile(BoundaryModel):
    profile_id: Literal["legacy-noct-v1"]
    nominal_operating_temperature_c: float = Field(
        gt=20, description="Explicit legacy TNMOT/NOCT parameter degC; restricted heat-rise domain"
    )

    def validate_points(self, points: tuple[ThermalPointInput, ...]) -> None:
        del points

    def to_parameters(self) -> NoctParameters:
        return NoctParameters(self.nominal_operating_temperature_c)


ThermalProfile = Annotated[
    FaimanProfile | SandiaProfile | NoctProfile,
    Field(discriminator="profile_id"),
]


class ThermalRequest(BoundaryModel):
    parameters: ThermalProfile
    points: tuple[ThermalPointInput, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def coherent_points(self) -> "ThermalRequest":
        if len({point.record_id for point in self.points}) != len(self.points):
            raise ValueError("Thermal record identifiers must be unique")
        self.parameters.validate_points(self.points)
        return self

    def to_calculation_inputs(
        self,
    ) -> tuple[tuple[ThermalPoint, ...], ThermalParameters]:
        points = tuple(
            ThermalPoint(
                point.record_id,
                point.poa_global_w_m2,
                point.ambient_temperature_c,
                point.wind_speed_m_s,
            )
            for point in self.points
        )
        return points, self.parameters.to_parameters()


class ThermalSelectionRequest(BoundaryModel):
    """Multi-model S3 selection request carrying explicit parameters from caller input."""

    models: tuple[ThermalProfile, ...] = Field(min_length=1, max_length=3)

    @model_validator(mode="after")
    def unique_models(self) -> "ThermalSelectionRequest":
        profile_ids = [model.profile_id for model in self.models]
        if len(set(profile_ids)) != len(profile_ids):
            raise ValueError("Selected thermal models must be unique")
        return self

    def to_parameters(self) -> tuple[ThermalParameters, ...]:
        return tuple(model.to_parameters() for model in self.models)


class ThermalResponse(BoundaryModel):
    profile_id: ThermalProfileId
    legacy_output_column: ThermalOutputColumn
    unit: Literal["degC"] = "degC"
    identifiers: tuple[NonEmpty, ...] = Field(min_length=1)
    temperature_c: tuple[float, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def aligned_result(self) -> "ThermalResponse":
        if len(set(self.identifiers)) != len(self.identifiers) or len(self.identifiers) != len(
            self.temperature_c
        ):
            raise ValueError("Temperatures must retain all unique identifiers in order")
        expected_column = THERMAL_MODELS_BY_PROFILE[self.profile_id].output_column
        if self.legacy_output_column != expected_column:
            raise ValueError("Output column must agree with thermal profile")
        if any(value <= -273.15 for value in self.temperature_c):
            raise ValueError("Thermal outputs must be above absolute zero")
        return self

    @classmethod
    def from_result(cls, result: ThermalResult) -> "ThermalResponse":
        return cls(
            profile_id=result.profile_id,
            legacy_output_column=result.legacy_output_column,
            identifiers=result.identifiers,
            temperature_c=result.temperature_c,
        )
