"""Validate every legacy fixture manifest against the capture boundary contract."""

from pathlib import Path

import pytest

from sunergy.regression import CaptureManifest

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests/fixtures/legacy"


def test_all_legacy_capture_manifests_conform() -> None:
    manifests = sorted(FIXTURES.rglob("meta.json"))
    assert manifests, f"No meta.json manifests found under {FIXTURES}"

    rejected: list[str] = []
    for manifest_path in manifests:
        try:
            CaptureManifest.model_validate_json(manifest_path.read_bytes())
        except Exception as error:
            rejected.append(f"{manifest_path.relative_to(ROOT)}: {error}")

    print(f"{len(manifests) - len(rejected)} manifiestos validados · {len(rejected)} rechazados")
    assert not rejected, "Invalid CaptureManifest files:\n" + "\n".join(rejected)


if __name__ == "__main__":
    pytest.main([__file__, "-s"])
