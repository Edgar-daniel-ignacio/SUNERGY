"""Boundary validation and rejection tests for MeasurementBook."""

import pytest
from pydantic import ValidationError

from sunergy.contracts import PENDING_MEASUREMENT_BOOK_FIELDS, MeasurementBook


def test_measurement_book_without_capture_is_accepted_as_explicitly_unvalidated() -> None:
    book = MeasurementBook()
    assert book.capture_validation_status == "unvalidated_against_capture"
    assert book.source_record is None
    assert book.module_identity is None
    assert book.sheet_names is None
    assert book.pending_fields == PENDING_MEASUREMENT_BOOK_FIELDS


@pytest.mark.parametrize(
    "forged_status",
    ["validated", "validated_against_capture", "ok", "", None, True],
)
def test_measurement_book_rejects_fake_validation_status(forged_status: object) -> None:
    with pytest.raises(ValidationError):
        MeasurementBook.model_validate({"capture_validation_status": forged_status})


@pytest.mark.parametrize(
    "incomplete_pending",
    [
        (),
        ("info_rows",),
        ("info_rows", "curve_sheets", "column_dtypes"),
    ],
)
def test_measurement_book_rejects_dropping_pending_fields(
    incomplete_pending: tuple[str, ...],
) -> None:
    with pytest.raises(ValidationError, match="pending_fields"):
        MeasurementBook.model_validate({"pending_fields": incomplete_pending})


@pytest.mark.parametrize("unverified_field", PENDING_MEASUREMENT_BOOK_FIELDS)
def test_measurement_book_rejects_unverified_workbook_data_fields(
    unverified_field: str,
) -> None:
    with pytest.raises(ValidationError):
        MeasurementBook.model_validate({unverified_field: []})


@pytest.mark.parametrize(
    "bad_payload",
    [
        {"sheet_names": ("IV1", "IV2")},
        {"sheet_names": ("Info", "Info")},
        {"sheet_names": ("Info", "")},
        {"info_sheet_name": "   "},
        {"module_identity": ""},
        {"source_record": {"source_id": "s7", "snapshot_sha256": "bad", "record_id": "1"}},
    ],
)
def test_measurement_book_rejects_incoherent_workbook_metadata(
    bad_payload: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        MeasurementBook.model_validate(bad_payload)
