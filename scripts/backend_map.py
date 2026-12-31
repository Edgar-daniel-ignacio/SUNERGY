"""Check the S0–S8 documentation index and optionally emit an Archify candidate.

Read Python definitions without importing the application or executing captures.
Archify verifies the source ranges against the pinned commit at delivery.
"""

import argparse
import ast
import json
import re
import subprocess
from functools import cache
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "docs/mapas/ontologia.json"

# Keep the point path on the left. Fold weather back towards the plate and
# put the workbook below the curves so its two consumers stay visible.
POSITIONS = {
    "nsrdb": (48, 48),
    "inputs": (257, 48),
    "run": (463, 48),
    "S1": (673, 48),
    "S2": (875, 48),
    "S3": (871, 184),
    "S0": (457, 184),
    "S4": (670, 184),
    "S5": (670, 320),
    "S6": (880, 320),
    "S7": (452, 456),
    "S8": (655, 456),
    "book": (873, 592),
    "http": (57, 218),
    "points": (29, 354),
    "replay": (44, 490),
}


@cache
def read(path: str) -> str:
    target = (ROOT / path).resolve()
    if not target.is_relative_to(ROOT) or not target.is_file():
        raise ValueError(f"Missing repository reference: {path}")
    return target.read_text(encoding="utf-8")


@cache
def snapshot(path: str, revision: str) -> str:
    if not revision:
        return read(path)
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Expected a full source revision")
    return subprocess.check_output(["git", "show", f"{revision}:{path}"], cwd=ROOT).decode("utf-8")


@cache
def definitions(path: str, revision: str) -> dict[str, tuple[int, int | None]]:
    return {
        node.name: (node.lineno, node.end_lineno)
        for node in ast.parse(snapshot(path, revision), filename=path).body
        if isinstance(node, ast.FunctionDef | ast.ClassDef)
    }


def source(locator: str, revision: str = "") -> dict[str, Any]:
    path, _, name = locator.partition("::")
    if name:
        if name not in definitions(path, revision):
            raise ValueError(f"Unknown Python definition: {locator}")
        start, end = definitions(path, revision)[name]
        return {"path": path, "line": start, "end_line": end}
    path, _, span = path.partition("#L")
    lines = snapshot(path, revision).splitlines()
    if not span:
        return {"path": path}
    first, last = map(int, span.split("-L"))
    if not 1 <= first <= last <= len(lines):
        raise ValueError(f"Range outside source: {locator}")
    return {"path": path, "line": first, "end_line": last}


def candidate(graph: dict[str, Any], *, pinned: bool = False) -> dict[str, Any]:
    nodes = {node["id"]: node for node in graph["nodes"]}
    sequence = [f"S{i}" for i in range(8)]
    if len(nodes) != len(graph["nodes"]):
        raise ValueError("Duplicate component ID")
    if graph["sequence"] != sequence or not set([*sequence, "S8"]) <= nodes.keys():
        raise ValueError("Expected S0–S7 in Python and S8 in presentation")
    concepts = "\n".join(
        read(path)
        for path in (
            "docs/assumptions.md",
            "docs/implicaciones.md",
            "docs/legacy/03-contratos.md",
        )
    )
    components = []
    for key, node in nodes.items():
        for ref in node.get("references", []):
            if not re.search(rf"\b{re.escape(ref)}\b", concepts):
                raise ValueError(f"{key}: unknown concept {ref}")
        for transform in node.get("transformations", {}).values():
            source(transform["owner"])
            for term in transform.get("uses", {}):
                producer, _, quantity = term.partition(".")
                if producer not in nodes or quantity not in nodes[producer]["outputs"]:
                    raise ValueError(f"{key}: unknown quantity {term}")
        for evidence in node["evidence"]:
            source(evidence["test"])
            level = evidence["level"]
            if level not in {"compared", "tested", "defect", "unavailable"}:
                raise ValueError(f"{key}: unknown evidence level {level}")
            if level == "compared" and not evidence.get("reference"):
                raise ValueError(f"{key}: comparison needs a reference")
            if "reference" in evidence:
                json.loads(read(evidence["reference"]))
            if "input" in evidence:
                json.loads(read(evidence["input"]))
        component = {k: node[k] for k in ("id", "type", "label", "sublabel", "explanation")}
        component["pos"] = POSITIONS[key]
        cases = ", ".join(f"{e['case']} ({e['level']})" for e in node["evidence"])
        component["explanation"] += f"\n\nEvidence · {cases}."
        if node.get("references"):
            component["explanation"] += "\nSee " + ", ".join(node["references"]) + "."
        revision = graph["repository"]["revision"] if pinned else ""
        component["sources"] = [source(loc, revision) for loc in node["sources"]]
        components.append(component)

    connections = []
    for edge in graph["relations"]:
        start, end = edge["from"], edge["to"]
        if start not in nodes or end not in nodes:
            raise ValueError(f"Unknown endpoint: {start} → {end}")
        if edge["kind"] not in {"order", "call", "data", "comparison", "display"}:
            raise ValueError(f"Unknown relation: {edge['kind']}")
        missing = set(edge.get("values", [])) - nodes[start]["outputs"].keys()
        if missing:
            raise ValueError(f"{start} does not produce {sorted(missing)}")
        if edge["kind"] == "order" and edge.get("values"):
            raise ValueError("Execution order cannot transfer values")
        if edge.get("overview", True):
            connections.append(
                {"id": f"{start}-{end}", "from": start, "to": end, "label": edge["label"]}
            )
    for view in graph["views"]:
        if not set(view["focus"]) <= nodes.keys():
            raise ValueError(f"Unknown component in view {view['id']}")
    return {
        "schema_version": 1,
        "diagram_type": "architecture",
        "meta": {
            "title": "SUNERGY · PV backend",
            "output": "backend.html",
            "quality_profile": "showcase",
            "locale": "en",
            "repository": graph["repository"],
            "feedback_links": False,
        },
        "layout": {"mode": "auto"},
        "components": components,
        "connections": connections,
        "cards": graph["cards"],
    }


def check_exports(spec: dict[str, Any]) -> None:
    """Check the topology shared by the interactive viewer and README export."""
    nodes = sorted(c["id"] for c in spec["components"])
    edges = sorted((c["from"], c["to"]) for c in spec["connections"])
    for name in ("backend.html", "backend.svg"):
        text = read(f"docs/mapas/{name}")
        if name.endswith(".svg"):
            ElementTree.fromstring(text)
        else:
            revision = spec["meta"]["repository"]["revision"]
            if f"/blob/{revision}/" not in text:
                raise ValueError(f"{name}: wrong source revision")
        # Archify includes script templates as well as actual SVG groups.
        groups = re.findall(r"<g\b[^>]*>", text)
        attrs = [dict(re.findall(r'data-([a-z-]+)="([^"]*)"', g)) for g in groups]
        actual = sorted(a["node-id"] for a in attrs if "node-id" in a)
        pairs = sorted((a["edge-from"], a["edge-to"]) for a in attrs if "edge-id" in a)
        if actual != nodes or pairs != edges:
            raise ValueError(f"{name}: nodes or connections differ from the index")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--emit", type=Path, help="Write an editable Archify candidate")
    mode.add_argument("--node", help="Print a node and its incoming and outgoing relations")
    mode.add_argument("--view", help="Print the nodes and internal relations of a reading path")
    args = parser.parse_args()
    graph = json.loads(INDEX.read_text(encoding="utf-8"))
    spec = candidate(graph, pinned=bool(args.emit))
    if args.node or args.view:
        views = {view["id"]: view for view in graph["views"]}
        if args.view and args.view not in views:
            parser.error(f"Unknown view. Choose from {', '.join(views)}")
        ids = views[args.view]["focus"] if args.view else [args.node]
        nodes = [node for node in graph["nodes"] if node["id"] in ids]
        if not nodes:
            parser.error(f"Unknown node {args.node}")
        relations = [
            edge
            for edge in graph["relations"]
            if (edge["from"] in ids and edge["to"] in ids)
            or (args.node and args.node in (edge["from"], edge["to"]))
        ]
        result = {
            "repository": graph["repository"],
            "scope": graph["scope"],
            "nodes": nodes,
            "relations": relations,
        }
        if args.view:
            result["view"] = views[args.view]
        print(json.dumps(result, indent=2))
        raise SystemExit
    if args.emit:
        args.emit.parent.mkdir(parents=True, exist_ok=True)
        with args.emit.open("x", encoding="utf-8", newline="\n") as output:
            json.dump(spec, output, ensure_ascii=False, indent=2)
            output.write("\n")
    else:
        check_exports(spec)
    print(f"Verified {len(spec['components'])} components and their documentation references")
