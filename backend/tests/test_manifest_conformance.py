"""Validate every legacy fixture manifest against its declared boundary contract."""

import json
from pathlib import Path
from typing import Any, Literal

import pytest
from pydantic import ValidationError

from sunergy.contracts import AssetManifest
from sunergy.regression import CaptureManifest

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests/fixtures/legacy"

ManifestKind = Literal["capture", "asset"]


def _validate_manifest_payload(payload: Any) -> ManifestKind:
    if not isinstance(payload, dict):
        raise ValueError("Manifest JSON root must be an object")
    kind = payload.get("kind")
    if kind == "capture":
        CaptureManifest.model_validate(payload)
        return "capture"
    if kind == "asset":
        AssetManifest.model_validate(payload)
        return "asset"
    raise ValueError(f"Unsupported or missing manifest kind: {kind!r}")


def test_all_legacy_fixture_manifests_conform() -> None:
    manifests = sorted(FIXTURES.rglob("meta.json"))
    assert manifests, f"No meta.json manifests found under {FIXTURES}"

    counts: dict[ManifestKind, int] = {"capture": 0, "asset": 0}
    rejected: list[str] = []
    for manifest_path in manifests:
        try:
            payload = json.loads(manifest_path.read_text(encoding="utf-8"))
            kind = _validate_manifest_payload(payload)
            counts[kind] += 1
        except Exception as error:
            rejected.append(f"{manifest_path.relative_to(ROOT)}: {error}")

    validated = counts["capture"] + counts["asset"]
    print(
        f"{validated} manifiestos validados "
        f"(capture={counts['capture']}, asset={counts['asset']}) · "
        f"{len(rejected)} rechazados"
    )
    assert not rejected, "Invalid legacy fixture manifest files:\n" + "\n".join(rejected)


def test_manifest_conformance_rejects_missing_unknown_or_extra_fields() -> None:
    with pytest.raises(ValueError, match="Unsupported or missing manifest kind"):
        _validate_manifest_payload({"asset_id": "missing-kind"})

    with pytest.raises(ValueError, match="Unsupported or missing manifest kind"):
        _validate_manifest_payload({"kind": "other"})

    valid_asset: dict[str, Any] = {
        "kind": "asset",
        "asset_id": "synthetic-asset-v1",
        "sha256": "a" * 64,
        "bytes": 128,
        "origin": {"path": "external/sample.xlsx", "date": "2026-12-03T01:55:20+00:00"},
        "description": "Synthetic asset fixture for contract validation",
        "consumer": "backend/tests/test_manifest_conformance.py",
        "review_status": "synthetic-test-only",
    }
    assert _validate_manifest_payload(valid_asset) == "asset"

    with pytest.raises(ValidationError):
        _validate_manifest_payload({**valid_asset, "unexpected": "extra"})

    with pytest.raises(ValidationError):
        _validate_manifest_payload({**valid_asset, "bytes": 0})

    with pytest.raises(ValidationError):
        _validate_manifest_payload({**valid_asset, "sha256": "not-a-sha"})


if __name__ == "__main__":
    pytest.main([__file__, "-s"])
