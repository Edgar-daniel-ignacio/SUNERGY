"""Offline checks for the maintained Markdown boundary in an isolated tree."""

import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts/check_docs.py"
HEADER = """---
title: A
role: B
retrieve_when: C
read_scope: D
authority: E
verify: F
extra: allowed
---
"""


@pytest.fixture
def project(tmp_path: Path) -> Path:
    files = {
        "README.md": '[map](docs/README.md "catalogue") [link](<docs/valid path.md>)',
        "docs/valid path.md": "Referenced outside the catalogue",
        "AGENTS.md": "`[example](missing)`\n```sh\n[sample](missing)\n```\n",
        "backend/AGENTS.md": "````markdown\n```sh\n[example](missing)\n```\n````\n",
        "frontend/AGENTS.md": "",
        "frontend_dash/AGENTS.md": "",
        "plans/PLANS.md": "[plans](./)",
        "plans/history.md": "[obsolete](missing)",
        "ROADMAP.md": HEADER.rstrip(),
        "KANBAN.md": HEADER,
        "docs/README.md": HEADER
        + "[`map`](mapas/index.md) [guide](guide.md) [history](legacy/README.md)",
        "docs/legacy/README.md": HEADER + "[chapter](03.md) [old audit](../auditorias/audit.md)",
        "docs/legacy/03.md": HEADER + "[index](README.md) [current](../guide.md)",
        "docs/auditorias/audit.md": "[old reference](missing)",
        "docs/guide.md": HEADER + "# Índice — ABC\n# Índice — ABC ###\n"
        "[local](#índice--abc-1) [map](mapas/index.md#L1-L2)",
        "docs/mapas/index.md": HEADER + "[local](#map) [web](https://example.org)\n# Map\n",
        "docs/draft.md": "[not catalogued](missing)",
    }
    for name, content in files.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    script = tmp_path / "scripts/check_docs.py"
    script.parent.mkdir()
    script.write_bytes(SCRIPT.read_bytes())
    return script


def run(script: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-B", str(script)], capture_output=True, text=True)


def test_valid_links_and_extra_metadata(project: Path) -> None:
    result = run(project)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    ("file", "replacement", "message"),
    [
        ("docs/README.md", HEADER, "no maintained documents"),
        ("docs/README.md", HEADER + "[missing](gone.md)", "gone.md"),
        ("docs/legacy/README.md", HEADER + "[missing](lost.md)", "lost.md"),
        ("docs/legacy/03.md", HEADER + "[missing](../guide.md#gone)", "unknown heading"),
        ("docs/legacy/03.md", "no header", "missing YAML"),
        ("README.md", '[bad](gone.md "a title")', "gone.md"),
        ("README.md", "[bad](<gone file.md>)", "gone file.md"),
        ("README.md", "[bad](docs/gone(1).md)", "gone(1).md"),
        ("README.md", "```text\n```sample\n[example](missing)\n```\n[bad](gone)", "gone"),
        ("docs/guide.md", HEADER.replace("role: B", "role: old\nrole: B"), "duplicate"),
        ("docs/mapas/index.md", HEADER.replace("role: B", "role:"), "field role"),
        ("docs/guide.md", HEADER.replace("title: A", "title: ["), "while parsing"),
        ("ROADMAP.md", "no header", "missing YAML"),
        ("KANBAN.md", HEADER + "[range](README.md#L1-L2)", "invalid line span"),
        ("README.md", "[range](ROADMAP.md#L3-L1)", "invalid line span"),
        ("README.md", "[blank](ROADMAP.md#)", "empty link fragment"),
        ("README.md", "```code``` text\n[broken](absent.md)", "absent.md"),
        ("README.md", "`` ` `` [broken](absent.md) `` ` ``", "absent.md"),
        ("README.md", "[private](.local/run.json)", "local-only"),
        ("frontend_dash/AGENTS.md", "[case](../readme.md)", "wrong case"),
        ("plans/PLANS.md", "[missing](gone.md)", "gone.md"),
        ("README.md", r"[win](docs\guide.md)", "forward slashes"),
        ("README.md", "[win](docs%5Cguide.md)", "forward slashes"),
        ("backend/AGENTS.md", "[escape](../../outside)", "leaves repository"),
        ("docs/mapas/index.md", HEADER + "[bad](#gone)", "unknown heading"),
    ],
)
def test_invalid_documents(project: Path, file: str, replacement: str, message: str) -> None:
    (project.parents[1] / file).write_text(replacement, encoding="utf-8")
    result = run(project)
    assert result.returncode == 1
    assert file in result.stderr and message in result.stderr
