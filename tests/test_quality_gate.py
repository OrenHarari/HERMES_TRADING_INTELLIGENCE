from __future__ import annotations

import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src" / "hermes"
TARGETS = (SRC / "amd.py", SRC / "orchestrator.py")


def _parsed(path: Path) -> ast.AST:
    return ast.parse(path.read_text(encoding="utf-8"))


def test_no_pandas_or_numpy_imports():
    banned = {"pandas", "numpy"}
    for path in TARGETS:
        tree = _parsed(path)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for name in node.names:
                    assert name.name.split(".")[0] not in banned, f"{path.name}: banned import {name.name}"
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    assert node.module.split(".")[0] not in banned, f"{path.name}: banned import {node.module}"


def test_no_values_attribute_usage():
    for path in TARGETS:
        tree = _parsed(path)
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute):
                assert node.attr != "values", f"{path.name}: .values usage is forbidden"
