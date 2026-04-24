"""§6 objective function and ranking."""

from __future__ import annotations

import math

import pytest

from hermes.evaluation.ranking import RunSummary, rank_runs


def test_three_variant_ranking_matches_spec_6_6():
    """Spec §6.6 canonical ranking: B > C > A."""
    a = RunSummary(name="A", n=200, expectancy_per_r=0.15, mar=0.82)
    b = RunSummary(name="B", n=178, expectancy_per_r=0.33, mar=1.45)
    c = RunSummary(name="C", n=61, expectancy_per_r=0.28, mar=1.10)

    ordered = rank_runs([a, b, c])
    assert [r.name for r in ordered] == ["B", "C", "A"]


def test_low_confidence_runs_marked_but_kept():
    """§6.4: runs with N < 20 are marked low-confidence, not silently dropped."""
    low_n = RunSummary(name="tiny", n=5, expectancy_per_r=5.0, mar=99.0)
    normal = RunSummary(name="ok", n=100, expectancy_per_r=0.3, mar=1.2)
    ordered = rank_runs([low_n, normal])
    # Low-confidence should rank below normal, regardless of its raw metric.
    assert ordered[0].name == "ok"
    assert ordered[1].name == "tiny"
    assert ordered[1].low_confidence is True
    assert ordered[0].low_confidence is False


def test_tie_break_by_mar_within_tolerance():
    """Within ±0.02 R primary, tie-break by MAR."""
    a = RunSummary(name="A", n=100, expectancy_per_r=0.301, mar=0.8)
    b = RunSummary(name="B", n=100, expectancy_per_r=0.299, mar=1.5)
    ordered = rank_runs([a, b])
    # Their E/R differ by 0.002 (< 0.02), so MAR decides; B wins
    assert ordered[0].name == "B"


def test_tie_break_by_n_when_mar_equal():
    a = RunSummary(name="A", n=50, expectancy_per_r=0.30, mar=1.0)
    b = RunSummary(name="B", n=100, expectancy_per_r=0.30, mar=1.0)
    ordered = rank_runs([a, b])
    assert ordered[0].name == "B"


def test_mar_infinite_when_no_drawdown():
    """Spec §6.2: if max_drawdown == 0, MAR reported as inf + flag."""
    from hermes.evaluation.stats import compute_mar
    mar = compute_mar(return_pct=0.05, max_drawdown_pct=0.0)
    assert math.isinf(mar)
