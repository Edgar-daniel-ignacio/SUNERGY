#!/usr/bin/env python3
"""Validate the checked-in static call graph against the current legacy AST."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
GRAPH = ROOT / "docs" / "mapas" / "llamadas.json"


def _module(path: str) -> str:
    return path.removesuffix(".py").replace("/", ".")


def _qualified(scope: list[str], name: str) -> str:
    return ".".join([*scope, name])


class _DefinitionsVisitor(ast.NodeVisitor):
    def __init__(
        self,
        rel: str,
        nodes: list[dict[str, Any]],
        definitions: dict[str, list[str]],
        definitions_by_file: dict[str, list[dict[str, str]]],
    ) -> None:
        self.rel = rel
        self.nodes = nodes
        self.definitions = definitions
        self.definitions_by_file = definitions_by_file
        self.scope: list[str] = []
        self.class_depth = 0

    def _scope(self, node: ast.AST, name: str) -> None:
        self.scope.append(name)
        for child in ast.iter_child_nodes(node):
            self.visit(child)
        self.scope.pop()

    def _visit_function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        qn = _qualified(self.scope, node.name)
        node_id = f"{self.rel}::{qn}"
        kind = "method" if self.class_depth else "function"
        self.nodes.append({"id": node_id, "file": self.rel, "line": node.lineno, "kind": kind})
        self.definitions.setdefault(node.name, []).append(node_id)
        self.definitions_by_file.setdefault(self.rel, []).append(
            {"name": node.name, "id": node_id, "scope": ".".join(self.scope)}
        )
        self._scope(node, node.name)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._visit_function(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._visit_function(node)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self.class_depth += 1
        self._scope(node, node.name)
        self.class_depth -= 1


class _CallsVisitor(ast.NodeVisitor):
    def __init__(
        self,
        rel: str,
        aliases: dict[str, str],
        file_defs: list[dict[str, str]],
        node_ids: set[str],
        definitions: dict[str, list[str]],
        edges: list[dict[str, Any]],
    ) -> None:
        self.rel = rel
        self.aliases = aliases
        self.file_defs = file_defs
        self.node_ids = node_ids
        self.definitions = definitions
        self.edges = edges
        self.scope: list[str] = []

    def _scope(self, node: ast.AST, name: str) -> None:
        self.scope.append(name)
        for child in ast.iter_child_nodes(node):
            self.visit(child)
        self.scope.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._scope(node, node.name)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._scope(node, node.name)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._scope(node, node.name)

    def visit_Call(self, node: ast.Call) -> None:
        if self.scope:
            caller_scope = self.scope[:-1]
            caller = f"{self.rel}::{_qualified(caller_scope, self.scope[-1])}"
            if caller not in self.node_ids:
                caller = f"{self.rel}::{self.scope[-1]}"
            target: str | None = None
            if isinstance(node.func, ast.Name):
                name = node.func.id
                imported = self.aliases.get(name)
                if imported:
                    mod, _, function = imported.rpartition(".")
                    target = f"legacy/{mod.replace('.', '/')}.py::{function}"
                else:
                    local = [d["id"] for d in self.file_defs if d["name"] == name]
                    matches = local or self.definitions.get(name, [])
                    target = matches[0] if matches else None
            elif isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name):
                base = node.func.value.id
                imported = self.aliases.get(base)
                if imported:
                    target = f"legacy/{imported.replace('.', '/')}.py::{node.func.attr}"
                elif base in self.aliases:
                    imported = self.aliases[base]
                    target = f"legacy/{imported.replace('.', '/')}.py::{node.func.attr}"
            if target in self.node_ids:
                self.edges.append(
                    {"source": caller, "target": target, "file": self.rel, "line": node.lineno}
                )
        self.generic_visit(node)


def extract(legacy: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    legacy = legacy.resolve()
    parsed: list[tuple[str, ast.Module]] = []
    nodes: list[dict[str, Any]] = []
    definitions: dict[str, list[str]] = {}
    definitions_by_file: dict[str, list[dict[str, str]]] = {}
    import_aliases: dict[str, dict[str, str]] = {}

    for file in sorted(legacy.rglob("*.py")):
        rel = file.relative_to(ROOT).as_posix()
        try:
            tree = ast.parse(file.read_text(encoding="utf-8"), filename=rel)
        except (SyntaxError, UnicodeDecodeError) as exc:
            raise ValueError(f"{rel}:{getattr(exc, 'lineno', 1)}: error AST: {exc}") from exc
        parsed.append((rel, tree))
        aliases: dict[str, str] = {}
        for item in tree.body:
            if isinstance(item, ast.Import):
                for alias in item.names:
                    aliases[alias.asname or alias.name.split(".")[0]] = alias.name
            elif isinstance(item, ast.ImportFrom) and item.module:
                for alias in item.names:
                    aliases[alias.asname or alias.name] = f"{item.module}.{alias.name}"
        import_aliases[rel] = aliases

        _DefinitionsVisitor(rel, nodes, definitions, definitions_by_file).visit(tree)

    node_ids = {node["id"] for node in nodes}
    edges: list[dict[str, Any]] = []
    for rel, tree in parsed:
        aliases = import_aliases[rel]
        file_defs = definitions_by_file.get(rel, [])
        _CallsVisitor(rel, aliases, file_defs, node_ids, definitions, edges).visit(tree)
    return nodes, edges


def validate(graph: dict[str, Any], legacy: Path) -> list[str]:
    try:
        expected_nodes, expected_edges = extract(legacy)
    except ValueError as exc:
        return [str(exc)]
    errors: list[str] = []
    expected_ids = {node["id"] for node in expected_nodes}
    actual_nodes = graph.get("nodes", [])
    actual_ids = {node.get("id") for node in actual_nodes if isinstance(node, dict)}
    for node_id in sorted(expected_ids - actual_ids):
        node = next(item for item in expected_nodes if item["id"] == node_id)
        errors.append(f"nodo AST ausente: {node_id} ({node['file']}:{node['line']})")
    for node_id in sorted(node_id for node_id in actual_ids - expected_ids if node_id is not None):
        errors.append(f"nodo huérfano: {node_id}")

    def edge_key(edge: dict[str, Any]) -> tuple[Any, ...]:
        return (edge.get("source"), edge.get("target"), edge.get("file"), edge.get("line"))

    actual_edges = [edge for edge in graph.get("edges", []) if isinstance(edge, dict)]
    expected_keys = {edge_key(edge) for edge in expected_edges}
    actual_keys = {edge_key(edge) for edge in actual_edges}
    for source, target, file, line in sorted(expected_keys - actual_keys, key=str):
        errors.append(f"arista AST ausente: {source} -> {target} ({file}:{line})")
    for source, target, file, line in sorted(actual_keys - expected_keys, key=str):
        errors.append(f"arista huérfana: {source} -> {target} ({file}:{line})")
    for edge in actual_edges:
        if edge.get("source") not in actual_ids or edge.get("target") not in actual_ids:
            errors.append(
                f"arista con extremo inexistente: {edge.get('source')} -> {edge.get('target')} "
                f"({edge.get('file')}:{edge.get('line')})"
            )
    for root in graph.get("mvp_roots", []):
        node_id = root.get("node") if isinstance(root, dict) else root
        if node_id not in actual_ids:
            errors.append(f"raíz MVP inexistente: {node_id}")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--graph", type=Path, default=GRAPH, help="JSON del grafo")
    parser.add_argument("--legacy", type=Path, default=ROOT / "legacy", help="directorio legacy")
    args = parser.parse_args()
    try:
        graph = json.loads(args.graph.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"{args.graph}: error al leer JSON: {exc}", file=sys.stderr)
        return 1
    errors = validate(graph, args.legacy)
    if errors:
        print("Validación fallida:")
        print("\n".join(f"- {error}" for error in errors))
        return 1
    print(
        f"OK: {len(graph['nodes'])} nodos, {len(graph['edges'])} aristas, "
        f"{len(graph['mvp_roots'])} raíces MVP"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
