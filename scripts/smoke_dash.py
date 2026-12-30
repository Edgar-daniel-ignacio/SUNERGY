"""Launch the V1 Dash application and check its HTTP layout and callback registration."""

import json
import sys
from collections.abc import Iterator
from importlib import import_module
from threading import Thread

from smoke_test import ROOT, expect, request
from werkzeug.serving import make_server


def component_ids(node: object) -> Iterator[str]:
    if isinstance(node, list):
        for child in node:
            yield from component_ids(child)
    elif isinstance(node, dict) and isinstance(props := node.get("props"), dict):
        if isinstance(name := props.get("id"), str):
            yield name
        yield from component_ids(props.get("children"))


def check_pipeline(url: str) -> None:
    status, html = request(url)
    expect(
        status == 200 and b'id="_dash-config"' in html and b'id="react-entry-point"' in html,
        "Dash index failed to load",
    )
    status, layout = request(f"{url}/_dash-layout")
    expect(
        status == 200
        and {"run-pipeline-btn", "pipeline-status-alert"} <= set(component_ids(json.loads(layout))),
        "Dash layout is missing the pipeline controls",
    )
    status, dependencies = request(f"{url}/_dash-dependencies")
    expect(
        status == 200
        and any(
            # Dash delimits the targets of a multi-output callback with three dots.
            "pipeline-status-alert.children" in callback["output"].strip(".").split("...")
            and any(
                item["id"] == "run-pipeline-btn" and item["property"] == "n_clicks"
                for item in callback["inputs"]
            )
            for callback in json.loads(dependencies)
        ),
        "Dash pipeline callback is missing",
    )


def smoke_dash() -> None:
    # Dash lives in the checkout, outside the installed backend package.
    sys.path.insert(0, str(ROOT))
    app = import_module("frontend_dash.app").create_app()
    with make_server("127.0.0.1", 0, app.server, threaded=True) as server:
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            check_pipeline(f"http://127.0.0.1:{server.server_port}")
        finally:
            server.shutdown()
            worker.join(timeout=5)
            expect(not worker.is_alive(), "Dash server failed to stop")
    print("PASS: Dash loopback launch, layout and pipeline callback registration")


if __name__ == "__main__":
    smoke_dash()
