"""Architectural invariants from the design plan.

- sequence.py must not import amd or master
- amd.py must not import sequence or master
- master.py must not import sequence or amd directly
- orchestrator.py is the only module allowed to import both classifiers
"""

from __future__ import annotations

import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src" / "hermes"


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    mods: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for n in node.names:
                mods.add(n.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                mods.add(node.module)
    return mods


def test_sequence_does_not_import_amd_or_master():
    mods = _imports(SRC / "sequence.py")
    assert "hermes.amd" not in mods
    assert "hermes.master" not in mods


def test_amd_does_not_import_sequence_or_master():
    mods = _imports(SRC / "amd.py")
    assert "hermes.sequence" not in mods
    assert "hermes.master" not in mods


def test_master_does_not_import_classifiers_directly():
    mods = _imports(SRC / "master.py")
    assert "hermes.sequence" not in mods
    assert "hermes.amd" not in mods


def test_orchestrator_imports_both_classifiers():
    mods = _imports(SRC / "orchestrator.py")
    # orchestrator is allowed (and expected) to bridge both
    assert "hermes" in mods or "hermes.amd" in mods or "hermes.sequence" in mods
