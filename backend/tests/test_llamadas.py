from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_validator_rejects_removed_mvp_edge(tmp_path: Path) -> None:
    graph_path = ROOT / "docs" / "mapas" / "llamadas.json"
    graph = json.loads(graph_path.read_text(encoding="utf-8"))
    known_edge = next(
        edge
        for edge in graph["edges"]
        if edge["source"] == "legacy/GIU_Final_1_2_C.py::clima"
        and edge["target"] == "legacy/Primer_Funcion_Clima.py::Clima"
        and edge["line"] == 867
    )
    graph["edges"].remove(known_edge)
    temporary_graph = tmp_path / "llamadas.json"
    temporary_graph.write_text(json.dumps(graph), encoding="utf-8")

    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "check_llamadas.py"),
            "--graph",
            str(temporary_graph),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 1
    assert "arista AST ausente" in result.stdout
    assert "legacy/GIU_Final_1_2_C.py:867" in result.stdout
