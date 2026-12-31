"""Check the public map and analysis inputs without installing Node or Archify."""

import json
from importlib import import_module
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("dash", [False, True])
def test_import_roots_and_owners(monkeypatch: pytest.MonkeyPatch, dash: bool) -> None:
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    scan = import_module("diagnose_backend")
    files = scan.sources(ROOT, dash)
    config = scan.configuration(files, dash)
    groups = config["modules"]["groups"]
    assert groups["stc"] == ["sunergy/stc.py"]
    assert set(files) == {name for group in groups.values() for name in group}
    assert ("dash-adapter" in groups) == dash
    assert all("tests/" not in name for name in files)
    owners = {m for modules in scan.OWNERS.values() for m in modules.split()}
    assert set(groups) - owners == {"package", "contracts"}
    assert set(scan.OWNERS) == {node["id"] for node in json.loads(scan.INDEX.read_bytes())["nodes"]}


@pytest.mark.parametrize("name", ["backend.svg", "backend.html"])
def test_detect_disconnected_map(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    maps = import_module("backend_map")
    spec = maps.candidate(json.loads(maps.INDEX.read_bytes()))
    maps.check_exports(spec)
    read = maps.read

    def wrong_edge(path: str) -> str:
        text: str = read(path)
        return (
            text.replace('data-edge-to="S5"', 'data-edge-to="S0"') if path.endswith(name) else text
        )

    monkeypatch.setattr(maps, "read", wrong_edge)
    with pytest.raises(ValueError, match="connections differ"):
        maps.check_exports(spec)
