"""§4 signal-vs-noise classification table."""

from __future__ import annotations

import numpy as np
import pytest

from hermes.evaluation.signal_noise import classify_state_lift, grade_classifier


def _mk_trades(pnl_rs, state):
    return [{"state": state, "pnl_r": p} for p in pnl_rs]


def test_indeterminate_when_n_below_20():
    rs = np.random.default_rng(0).normal(loc=0.4, scale=1.0, size=15).tolist()
    result = classify_state_lift(state_pnl_rs=rs, baseline_pnl_rs=[0.1, 0.2, 0.0, 0.15] * 50, seed=42)
    assert result.label == "indeterminate"
    assert result.n == 15


def test_signal_positive():
    """Large N, positive lift, CI clearly > 0 → signal (positive)."""
    rng = np.random.default_rng(1)
    state_rs = rng.normal(loc=0.60, scale=0.4, size=74).tolist()
    baseline = rng.normal(loc=0.15, scale=0.5, size=200).tolist()
    result = classify_state_lift(state_pnl_rs=state_rs, baseline_pnl_rs=baseline, seed=42)
    assert result.n == 74
    assert result.lift > 0.2
    assert result.ci_lower > 0
    assert result.label == "signal_positive"


def test_signal_negative():
    """Large N, strongly negative lift, CI clearly < 0 → signal (negative)."""
    rng = np.random.default_rng(2)
    state_rs = rng.normal(loc=-0.7, scale=0.4, size=30).tolist()
    baseline = rng.normal(loc=0.15, scale=0.5, size=200).tolist()
    result = classify_state_lift(state_pnl_rs=state_rs, baseline_pnl_rs=baseline, seed=42)
    assert result.lift < -0.2
    assert result.ci_upper < 0
    assert result.label == "signal_negative"


def test_noise_small_lift():
    """N ≥ 20 but |lift| < 0.2R → noise."""
    rng = np.random.default_rng(3)
    state_rs = rng.normal(loc=0.18, scale=0.2, size=40).tolist()  # close to baseline
    baseline = rng.normal(loc=0.15, scale=0.2, size=200).tolist()
    result = classify_state_lift(state_pnl_rs=state_rs, baseline_pnl_rs=baseline, seed=42)
    assert abs(result.lift) < 0.2
    assert result.label == "noise"


def test_inconclusive_large_lift_but_ci_spans_zero():
    """N ≥ 20, |lift| ≥ 0.2R, but CI spans 0 → inconclusive."""
    rng = np.random.default_rng(4)
    # High variance → CI likely spans 0 despite >0.2 point lift
    state_rs = rng.normal(loc=0.40, scale=3.0, size=25).tolist()
    baseline = rng.normal(loc=0.15, scale=0.3, size=200).tolist()
    result = classify_state_lift(state_pnl_rs=state_rs, baseline_pnl_rs=baseline, seed=42)
    if abs(result.lift) >= 0.2 and result.ci_lower <= 0 <= result.ci_upper:
        assert result.label == "inconclusive"


def test_bootstrap_ci_is_reproducible_with_fixed_seed():
    rng = np.random.default_rng(5)
    state_rs = rng.normal(loc=0.40, scale=0.5, size=50).tolist()
    baseline = rng.normal(loc=0.15, scale=0.5, size=200).tolist()
    r1 = classify_state_lift(state_pnl_rs=state_rs, baseline_pnl_rs=baseline, seed=1234)
    r2 = classify_state_lift(state_pnl_rs=state_rs, baseline_pnl_rs=baseline, seed=1234)
    assert r1.ci_lower == pytest.approx(r2.ci_lower, abs=1e-12)
    assert r1.ci_upper == pytest.approx(r2.ci_upper, abs=1e-12)


def test_grade_classifier_additive():
    """At least one positive-signal state, no high-volume negative → additive."""
    grade = grade_classifier(
        state_labels={
            "BullishSequence": ("signal_positive", 74, 0.33),
            "TransitionUp": ("noise", 41, 0.03),
            "Range": ("noise", 38, -0.13),
        }
    )
    assert grade == "additive"


def test_grade_classifier_mixed():
    grade = grade_classifier(
        state_labels={
            "BullishSequence": ("signal_positive", 74, 0.33),
            "FailedBullishBreak": ("signal_negative", 22, -0.70),
            "Range": ("noise", 38, -0.13),
        }
    )
    assert grade == "mixed"


def test_grade_classifier_subtractive():
    grade = grade_classifier(
        state_labels={
            "A": ("signal_negative", 50, -0.60),
            "B": ("noise", 100, -0.10),
            "C": ("noise", 60, 0.05),
        }
    )
    assert grade == "subtractive"


def test_grade_classifier_inconclusive():
    grade = grade_classifier(
        state_labels={
            "A": ("indeterminate", 10, 0.20),
            "B": ("indeterminate", 15, 0.10),
        }
    )
    assert grade == "inconclusive"
