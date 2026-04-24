"""§6 Ranking."""

from __future__ import annotations

from dataclasses import dataclass, field

MIN_CONFIDENCE_N = 20
PRIMARY_TIE_TOLERANCE = 0.02


@dataclass
class RunSummary:
    name: str
    n: int
    expectancy_per_r: float
    mar: float
    low_confidence: bool = field(init=False, default=False)

    def __post_init__(self) -> None:
        self.low_confidence = self.n < MIN_CONFIDENCE_N


def rank_runs(runs: list[RunSummary]) -> list[RunSummary]:
    """§6.4 ranking rule.

    - Low-confidence runs (N < 20) always rank below normal runs.
    - Within each tier: sort by expectancy_per_r desc, tie-break (±0.02 R) by MAR desc, then N desc.
    """
    for r in runs:
        r.low_confidence = r.n < MIN_CONFIDENCE_N

    def sort_key(r: RunSummary):
        # Bucket expectancy into 0.02-wide cells to enable MAR tie-break.
        ep_bucket = round(r.expectancy_per_r / PRIMARY_TIE_TOLERANCE)
        # negate for descending sort
        return (0 if not r.low_confidence else 1, -ep_bucket, -r.mar, -r.n)

    return sorted(runs, key=sort_key)
