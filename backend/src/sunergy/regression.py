"""Independent-capture contract and strict comparison plumbing, not a parity claim."""

from hashlib import sha256
from math import isfinite
from pathlib import Path, PurePosixPath
from typing import Literal

from pydantic import (
    AwareDatetime,
    Field,
    JsonValue,
    ValidationError,
    field_validator,
    model_validator,
)

from sunergy.contracts import BoundaryModel, NonEmpty, Sha256


class Artifact(BoundaryModel):
    path: NonEmpty
    sha256: Sha256
    provenance: NonEmpty

    @field_validator("path")
    @classmethod
    def contained_artifact(cls, value: str) -> str:
        path = PurePosixPath(value)
        if path.is_absolute() or ".." in path.parts or "\\" in value or ":" in value:
            raise ValueError("Artifact path must be a contained portable relative path")
        return value


class QuantityTolerance(BoundaryModel):
    unit: NonEmpty
    absolute: float = Field(ge=0)
    relative: float = Field(ge=0, lt=1)
    rationale: NonEmpty


class CaptureManifest(BoundaryModel):
    """Required metadata for a later independently executed legacy reference capture."""

    kind: Literal["capture"] = "capture"
    capture_id: NonEmpty
    captured_at: AwareDatetime
    source_revision: str = Field(pattern=r"^[a-f0-9]{40}$")
    source_files: list[Artifact] = Field(min_length=1)
    entrypoint: NonEmpty
    python_version: NonEmpty
    platform: NonEmpty
    dependencies: dict[str, NonEmpty] = Field(min_length=1)
    dependency_lock: Artifact
    inputs: list[Artifact] = Field(min_length=1)
    outputs: list[Artifact] = Field(min_length=1)
    # Null is explicit: a point IV capture may have no weather/catalog/time series.
    catalog_snapshot: Artifact | None
    weather_snapshot: Artifact | None
    measurement_snapshot: Artifact | None
    units_and_coefficients: dict[str, NonEmpty] = Field(min_length=1)
    time_convention: NonEmpty
    model_solver_grid: dict[str, JsonValue] = Field(min_length=1)
    random_seed: int | None
    randomness_notes: NonEmpty
    capture_method: NonEmpty
    tolerances: dict[str, QuantityTolerance] = Field(min_length=1)
    review_status: NonEmpty


def verify_capture_artifacts(root: Path, manifest: CaptureManifest) -> None:
    """Reject changed/missing evidence before replay, including the capture intervention."""
    wrapper = Artifact.model_validate(manifest.model_solver_grid["wrapper"])
    snapshots = [
        manifest.catalog_snapshot,
        manifest.weather_snapshot,
        manifest.measurement_snapshot,
    ]
    # dependency_lock is environment provenance, not a capture artifact on disk.
    for artifact in [
        *manifest.source_files,
        *manifest.inputs,
        *manifest.outputs,
        wrapper,
        *(snapshot for snapshot in snapshots if snapshot is not None),
    ]:
        path = (root / artifact.path).resolve()
        if not path.is_relative_to(root.resolve()):
            raise ValueError(f"Capture artifact escapes repository: {artifact.path}")
        if sha256(path.read_bytes()).hexdigest() != artifact.sha256:
            raise ValueError(f"Capture artifact hash mismatch: {artifact.path}")


class QuantitySeries(BoundaryModel):
    unit: NonEmpty
    values: list[float] = Field(min_length=1)


class ComparisonOutput(BoundaryModel):
    identifiers: list[NonEmpty] = Field(min_length=1)
    quantities: dict[str, QuantitySeries] = Field(min_length=1)

    @model_validator(mode="after")
    def aligned_records(self) -> "ComparisonOutput":
        if len(set(self.identifiers)) != len(self.identifiers):
            raise ValueError("Identifiers must be unique")
        if any(len(series.values) != len(self.identifiers) for series in self.quantities.values()):
            raise ValueError("Every quantity must retain all records in identifier order")
        return self


class ToleratedDeviation(BoundaryModel):
    quantity: NonEmpty
    record_id: NonEmpty
    index: int = Field(ge=0)
    unit: NonEmpty
    expected: float
    actual: float
    absolute_deviation: float = Field(gt=0)
    relative_deviation: float | None = Field(ge=0)
    tolerance_absolute: float = Field(ge=0)
    tolerance_relative: float = Field(ge=0, lt=1)
    tolerance_limit: float = Field(ge=0)


class ComparisonResult(BoundaryModel):
    problems: list[str]
    tolerated_deviations: list[ToleratedDeviation]

    @property
    def passed(self) -> bool:
        return not self.problems


def _relative_deviation(abs_diff: float, reference_value: float) -> float | None:
    if reference_value == 0:
        return None
    ratio = abs_diff / abs(reference_value)
    return ratio if isfinite(ratio) and ratio >= 0 else None


def compare_outputs(
    reference: ComparisonOutput,
    candidate: ComparisonOutput,
    tolerances: dict[str, QuantityTolerance],
) -> ComparisonResult:
    """No rounding, sorting, dropping, or resampling. Report failures and tolerated deviations."""
    problems: list[str] = []
    tolerated_deviations: list[ToleratedDeviation] = []
    if reference.identifiers != candidate.identifiers:
        problems.append("identifiers/order differ")
    names = set(reference.quantities)
    if names != set(candidate.quantities):
        problems.append("quantity names differ")
    if names != set(tolerances):
        problems.append("tolerance quantity names differ")
    candidate_positions = {
        record_id: index for index, record_id in enumerate(candidate.identifiers)
    }
    for name in sorted(names & set(candidate.quantities) & set(tolerances)):
        expected = reference.quantities[name]
        actual = candidate.quantities[name]
        tolerance = tolerances[name]
        if expected.unit != actual.unit or expected.unit != tolerance.unit:
            problems.append(f"{name}: units differ")
            continue
        if len(expected.values) != len(actual.values):
            problems.append(f"{name}: record count differs")
        for index, (record_id, left) in enumerate(
            zip(reference.identifiers, expected.values, strict=True)
        ):
            candidate_index = candidate_positions.get(record_id)
            if candidate_index is None:
                continue
            right = actual.values[candidate_index]
            abs_diff = abs(right - left)
            limit = tolerance.absolute + tolerance.relative * abs(left)
            if abs_diff > limit:
                problems.append(f"{name}[{index}]: {right!r} != reference {left!r}")
            elif abs_diff > 0:
                rel_dev = _relative_deviation(abs_diff, left)
                try:
                    deviation = ToleratedDeviation(
                        quantity=name,
                        record_id=record_id,
                        index=index,
                        unit=expected.unit,
                        expected=left,
                        actual=right,
                        absolute_deviation=abs_diff,
                        relative_deviation=rel_dev,
                        tolerance_absolute=tolerance.absolute,
                        tolerance_relative=tolerance.relative,
                        tolerance_limit=limit,
                    )
                except ValidationError:
                    if rel_dev is None:
                        raise
                    deviation = ToleratedDeviation(
                        quantity=name,
                        record_id=record_id,
                        index=index,
                        unit=expected.unit,
                        expected=left,
                        actual=right,
                        absolute_deviation=abs_diff,
                        relative_deviation=None,
                        tolerance_absolute=tolerance.absolute,
                        tolerance_relative=tolerance.relative,
                        tolerance_limit=limit,
                    )
                tolerated_deviations.append(deviation)
    return ComparisonResult(problems=problems, tolerated_deviations=tolerated_deviations)
