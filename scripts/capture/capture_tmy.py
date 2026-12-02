#!/usr/bin/env python3
"""Capture the legacy NSRDB PSM4 TMY request in a frozen weather fixture."""

import argparse
import json
import os
import platform
import re
import tempfile
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "legacy/Primer_Funcion_Clima.py"
URL_PSM4_TMY = "https://developer.nlr.gov/api/nsrdb/v2/solar/nsrdb-GOES-tmy-v4-0-0-download.csv"


def artifact(path: Path, provenance: str, *, stored_as: Path | None = None) -> dict[str, str]:
    return {
        "path": (stored_as or path).relative_to(ROOT).as_posix(),
        "sha256": sha256(path.read_bytes()).hexdigest(),
        "provenance": provenance,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path, help="Fixture directory in the checkout")
    parser.add_argument("--lat", type=float, default=18.84045)
    parser.add_argument("--lon", type=float, default=-99.23625)
    parser.add_argument("--force", action="store_true", help="Replace the capture files if present")
    args = parser.parse_args()

    out = args.out.resolve()
    if not out.is_relative_to(ROOT) or out == ROOT or args.out.is_symlink():
        parser.error("--out must be a directory inside the checkout and may not be a symlink")
    if out.exists() and (not args.force or not out.is_dir()):
        parser.error("--out already exists. Use --force to replace files in an existing directory.")
    if not (-90 <= args.lat <= 90 and -180 <= args.lon <= 180):
        parser.error("--lat must be between -90 and 90 and --lon between -180 and 180")

    api_key = os.environ.get("NREL_API_KEY", "").strip()
    email = os.environ.get("NREL_API_EMAIL", "").strip()
    if not api_key or not email:
        parser.error("Export NREL_API_KEY and NREL_API_EMAIL in the process environment")
    revision = os.environ.get("SUNERGY_SOURCE_REVISION", "")
    if not re.fullmatch(r"[a-f0-9]{40}", revision):
        parser.error("Export SUNERGY_SOURCE_REVISION as the checkout's 40-character commit ID")

    import pvlib
    from pvlib.iotools.psm4 import PARAMETERS

    # Match Clima's modern TMY branch without importing the legacy module or loading .env files.
    request: dict[str, object] = {
        "latitude": args.lat,
        "longitude": args.lon,
        "year": "tmy",
        "time_step": 60,
        "parameters": list(PARAMETERS),
        "leap_day": False,
        "utc": False,
        "map_variables": True,
        "url": URL_PSM4_TMY,
        "timeout": 6000,
    }
    try:
        frame, _ = pvlib.iotools.get_nsrdb_psm4_tmy(api_key=api_key, email=email, **request)
    except Exception:
        # The request URL or response body in an exception can contain credentials.
        parser.exit(1, "NSRDB PSM4 TMY request failed. Check service availability and access.\n")
    captured_at = datetime.now(UTC)
    index = frame.index
    if len(frame) != 8760 or index.tz is None or index.hasnans:
        parser.exit(1, "Expected 8760 TMY rows with a complete timezone-aware index.\n")

    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".tmy-", dir=out.parent) as scratch:
        staged = Path(scratch)
        csv_path = staged / "tmy.csv"
        # Preserve the returned calendar years and order, including changes in source year.
        timestamps = [timestamp.isoformat() for timestamp in index]
        frame.index = timestamps
        frame.to_csv(csv_path, index_label="Time", lineterminator="\n")
        request_path = staged / "request.json"
        request_path.write_text(json.dumps(request, indent=2) + "\n", encoding="utf-8")
        inputs = artifact(request_path, "Public request", stored_as=out / request_path.name)
        weather = artifact(csv_path, "pvlib-mapped NSRDB TMY rows", stored_as=out / csv_path.name)
        wrapper = artifact(Path(__file__).resolve(), "Isolated replication of the TMY call")
        manifest = {
            "capture_id": "legacy-nsrdb-psm4-tmy-v1",
            "captured_at": captured_at.isoformat(),
            "source_revision": revision,
            "source_files": [artifact(SOURCE, "Legacy source of the TMY call arguments")],
            "entrypoint": "Primer_Funcion_Clima.Clima (PSM4 TMY branch)",
            "python_version": platform.python_version(),
            "platform": platform.platform(),
            "dependencies": {"pvlib": pvlib.__version__},
            "dependency_lock": artifact(ROOT / "uv.lock", "SUNERGY environment dependency lock"),
            "inputs": [inputs],
            "outputs": [weather],
            "catalog_snapshot": None,
            "weather_snapshot": weather,
            "measurement_snapshot": None,
            "units_and_coefficients": {
                "coordinates": "Decimal degrees, north and east positive",
                "time_step": "Minutes",
                "weather": "NSRDB source units as returned by pvlib, with variable names mapped",
            },
            "time_convention": "NSRDB local standard time, fixed offset, as parsed by pvlib",
            "model_solver_grid": {
                "wrapper": wrapper,
                "endpoint": URL_PSM4_TMY,
                "parameters": request,
                "timezone": str(index.tz),
                "time_index": timestamps,
            },
            "random_seed": None,
            "randomness_notes": "No random sampling in the capture wrapper",
            "capture_method": (
                "Call pvlib directly with the legacy TMY arguments and save its frame"
            ),
            "tolerances": {
                "csv_integrity": {
                    "unit": "byte",
                    "absolute": 0,
                    "relative": 0,
                    "rationale": "The frozen CSV must match its SHA-256 digest exactly",
                }
            },
            "review_status": "Pending independent review",
        }
        (staged / "meta.json").write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
        )

        try:
            out.mkdir()
        except FileExistsError:
            if not args.force or not out.is_dir() or out.is_symlink():
                parser.error("--out already exists and cannot be replaced")
            # Publish the manifest last so it describes the files already on disk.
            names = ("tmy.csv", "request.json", "meta.json")
            if any((out / name).is_dir() for name in names):
                parser.error("A capture filename in --out is already used by a directory")
            for name in names:
                (staged / name).replace(out / name)
        else:
            staged.replace(out)

    print(f"Captured {len(frame)} TMY rows in {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
