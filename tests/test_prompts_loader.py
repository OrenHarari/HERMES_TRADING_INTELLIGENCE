"""Prompt loader: versioning-by-file-hash, four prompts present."""

from __future__ import annotations

from hermes.prompts_loader import load_all, load_prompt, prompt_versions


def test_all_four_prompts_load():
    p = load_all()
    assert set(p.keys()) == {"master", "sequence", "amd", "orchestration"}
    for name, obj in p.items():
        assert obj.name == name
        assert obj.text and len(obj.text) > 100
        assert obj.version.startswith("v1@")


def test_version_is_deterministic_hash():
    a = load_prompt("master").version
    b = load_prompt("master").version
    assert a == b


def test_versions_differ_across_prompts():
    pv = prompt_versions()
    assert len({v for v in pv.values()}) == 4  # all four distinct
