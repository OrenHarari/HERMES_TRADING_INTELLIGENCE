from __future__ import annotations

import pytest

from hermes import amd, orchestrator


def _bars(n: int = 10) -> list[dict]:
    bars: list[dict] = []
    base = 100.0
    for i in range(n):
        close = base + (i * 0.2)
        bars.append({"high": close + 1.0, "low": close - 1.0, "close": close})
    return bars


def test_amd_range_and_keys():
    result = amd.classify(bars=_bars(12))
    assert set(result.keys()) == {"amd_value", "amd_label"}
    assert 0.0 <= result["amd_value"] <= 1.0


def test_amd_short_input_returns_neutral():
    result = amd.classify(bars=[{"high": 1.0, "low": 0.5, "close": 0.8}])
    assert result["amd_value"] == pytest.approx(0.5)
    assert result["amd_label"] == "neutral"


def test_orchestrator_range_and_keys():
    result = orchestrator.classify(bars=_bars(12))
    assert set(result.keys()) == {"sequence_value", "amd_value", "combined_value", "agreement"}
    assert 0.0 <= result["sequence_value"] <= 1.0
    assert 0.0 <= result["amd_value"] <= 1.0
    assert 0.0 <= result["combined_value"] <= 1.0
    assert 0.0 <= result["agreement"] <= 1.0


def test_agreement_behavior(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(
        orchestrator.seq_mod,
        "classify",
        lambda bars=None, context=None: {"sequence_value": 0.9},
    )
    monkeypatch.setattr(
        orchestrator.amd_mod,
        "classify",
        lambda bars=None, context=None: {"amd_value": 0.3},
    )
    result = orchestrator.classify(bars=_bars(10))
    expected_agreement = 1.0 - abs(0.9 - 0.3)
    assert result["agreement"] == pytest.approx(expected_agreement)
