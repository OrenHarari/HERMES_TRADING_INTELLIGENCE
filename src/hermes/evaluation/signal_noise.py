"""§4 Signal-vs-noise classification."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Literal

import numpy as np

MIN_N = 20
LIFT_THRESHOLD = 0.20
CI_LEVEL = 0.90
BOOTSTRAP_RESAMPLES = 10_000

Label = Literal[
    "indeterminate",
    "signal_positive",
    "signal_negative",
    "noise",
    "inconclusive",
]

ClassifierGrade = Literal["additive", "subtractive", "mixed", "inconclusive"]


@dataclass
class StateLift:
    n: int
    mean_state: float
    mean_baseline: float
    lift: float
    ci_lower: float
    ci_upper: float
    label: Label


def classify_state_lift(
    state_pnl_rs: Iterable[float],
    baseline_pnl_rs: Iterable[float],
    seed: int = 1337,
) -> StateLift:
    """Deterministic bootstrap classification of a single classifier state."""
    state = np.asarray(list(state_pnl_rs), dtype=float)
    base = np.asarray(list(baseline_pnl_rs), dtype=float)
    n = len(state)
    mean_state = float(state.mean()) if n else 0.0
    mean_base = float(base.mean()) if len(base) else 0.0
    lift = mean_state - mean_base

    if n < MIN_N:
        return StateLift(
            n=n, mean_state=mean_state, mean_baseline=mean_base,
            lift=lift, ci_lower=float("nan"), ci_upper=float("nan"),
            label="indeterminate",
        )

    rng = np.random.default_rng(seed)
    lifts = np.empty(BOOTSTRAP_RESAMPLES, dtype=float)
    s_idx = rng.integers(0, n, size=(BOOTSTRAP_RESAMPLES, n))
    b_idx = rng.integers(0, len(base), size=(BOOTSTRAP_RESAMPLES, len(base)))
    s_means = state[s_idx].mean(axis=1)
    b_means = base[b_idx].mean(axis=1)
    lifts = s_means - b_means

    alpha = (1.0 - CI_LEVEL) / 2.0
    ci_lower = float(np.quantile(lifts, alpha))
    ci_upper = float(np.quantile(lifts, 1.0 - alpha))

    label: Label
    if lift >= LIFT_THRESHOLD and ci_lower > 0:
        label = "signal_positive"
    elif lift <= -LIFT_THRESHOLD and ci_upper < 0:
        label = "signal_negative"
    elif abs(lift) < LIFT_THRESHOLD:
        label = "noise"
    else:
        label = "inconclusive"

    return StateLift(
        n=n, mean_state=mean_state, mean_baseline=mean_base,
        lift=lift, ci_lower=ci_lower, ci_upper=ci_upper, label=label,
    )


def grade_classifier(state_labels: dict) -> ClassifierGrade:
    """§4.4 aggregate grading.

    state_labels: dict[state_name, (label, n, lift)]
    """
    total_n = sum(n for (_, n, _) in state_labels.values())
    if total_n == 0:
        return "inconclusive"

    has_positive = any(lbl == "signal_positive" for (lbl, _, _) in state_labels.values())
    neg_states = [(lbl, n) for (lbl, n, _) in state_labels.values() if lbl == "signal_negative"]
    high_vol_neg = any(n / total_n > 0.30 for (_, n) in neg_states)
    informative = [
        (lbl, n) for (lbl, n, _) in state_labels.values()
        if lbl in ("signal_positive", "signal_negative", "noise")
    ]
    if not informative:
        return "inconclusive"

    if has_positive and not high_vol_neg and not any(lbl == "signal_negative" for (lbl, _) in informative):
        return "additive"
    if has_positive and neg_states:
        return "mixed"
    # Subtractive: majority of high-volume states are noise or negative (no positive)
    noise_or_neg_n = sum(n for (lbl, n) in informative if lbl in ("noise", "signal_negative"))
    if not has_positive and noise_or_neg_n / total_n > 0.5:
        return "subtractive"
    return "mixed"
