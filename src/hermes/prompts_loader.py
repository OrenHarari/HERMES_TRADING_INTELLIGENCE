"""Load the four prompt files verbatim and version them by file hash.

This is the only module allowed to read prompts/*.md. Each prompt is returned
with a content-hash version so trades can record exactly which prompt text
produced their classifier tags.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path


PROMPTS_DIR = Path(__file__).resolve().parents[2] / "prompts"

_PROMPT_FILES = {
    "master": "master.md",
    "sequence": "sequence.md",
    "amd": "amd.md",
    "orchestration": "orchestration.md",
}


@dataclass(frozen=True)
class Prompt:
    name: str
    text: str
    version: str  # "v1@<12-char-sha256-prefix>"


def _version_of(text: str) -> str:
    h = hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]
    return f"v1@{h}"


def load_prompt(name: str, prompts_dir: Path | None = None) -> Prompt:
    if name not in _PROMPT_FILES:
        raise ValueError(f"unknown prompt {name!r}; expected one of {list(_PROMPT_FILES)}")
    base = Path(prompts_dir) if prompts_dir else PROMPTS_DIR
    path = base / _PROMPT_FILES[name]
    text = path.read_text(encoding="utf-8")
    return Prompt(name=name, text=text, version=_version_of(text))


def load_all(prompts_dir: Path | None = None) -> dict:
    return {name: load_prompt(name, prompts_dir) for name in _PROMPT_FILES}


def prompt_versions(prompts_dir: Path | None = None) -> dict:
    """Return {name: version} for use in Trade.prompt_versions."""
    return {name: p.version for name, p in load_all(prompts_dir).items()}
