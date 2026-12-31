"""Offline checks for the Dash launch probe, without a network listener."""

import json
from pathlib import Path

import pytest

INDEX = (200, b'<div id="react-entry-point"></div><script id="_dash-config">{}</script>')
CONTROLS = ("run-pipeline-btn", "pipeline-status-alert")
OUTPUT = "pipeline-status-alert.children"


@pytest.mark.parametrize(
    ("index", "controls", "output", "failure"),
    [
        (INDEX, CONTROLS, f"..{OUTPUT}...graph.figure..", None),
        (INDEX, CONTROLS, OUTPUT, None),
        ((503, INDEX[1]), CONTROLS, OUTPUT, "index"),
        ((200, b""), CONTROLS, OUTPUT, "index"),
        ((200, b"<html>SUNERGY</html>"), CONTROLS, OUTPUT, "index"),
        (INDEX, ("pipeline-status-alert",), OUTPUT, "controls"),
        (INDEX, ("run-pipeline-btn",), OUTPUT, "controls"),
        (INDEX, CONTROLS, None, "callback"),
        (INDEX, CONTROLS, "other-pipeline-status-alert.children", "callback"),
    ],
)
def test_dash_pipeline_contract(
    monkeypatch: pytest.MonkeyPatch,
    index: tuple[int, bytes],
    controls: tuple[str, ...],
    output: str | None,
    failure: str | None,
) -> None:
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts"))
    import smoke_dash

    # Visible text with the right spelling must never stand in for a component ID.
    children = [{"props": {"id": name, "children": CONTROLS}} for name in controls]
    callback = {"output": output, "inputs": [{"id": "run-pipeline-btn", "property": "n_clicks"}]}
    responses = {
        "": index,
        "/_dash-layout": (200, json.dumps({"props": {"children": children}}).encode()),
        "/_dash-dependencies": (200, json.dumps([callback] if output else []).encode()),
    }

    def request(path: str) -> tuple[int, bytes]:
        return responses[path]

    monkeypatch.setattr(smoke_dash, "request", request)
    if failure is None:
        smoke_dash.check_pipeline("")
    else:
        with pytest.raises(RuntimeError, match=failure):
            smoke_dash.check_pipeline("")
