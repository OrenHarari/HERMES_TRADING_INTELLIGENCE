"""§2 Trade dataclass + validators.

Frozen schema. Any change requires a schema version bump.
All invariants from spec §2.2 are enforced in __post_init__.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal, Optional

SCHEMA_VERSION = "1.0.0"

# Crockford base32 alphabet (ULID)
_CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


class TradeValidationError(ValueError):
    """Raised when a Trade instance violates a spec invariant."""


def _int_to_crockford(n: int, length: int) -> str:
    out = []
    for _ in range(length):
        out.append(_CROCKFORD[n & 0x1F])
        n >>= 5
    return "".join(reversed(out))


def make_trade_id(symbol: str, signal_ts: datetime, run_id: str) -> str:
    """Generate a deterministic ULID-shaped 26-char id from (symbol, signal_ts, run_id).

    Layout (Crockford base32, total 26 chars):
      - 10 chars (50 bits) ← low 48 bits of ms-since-epoch of signal_ts + 2 pad bits
      - 16 chars (80 bits) ← low 80 bits of sha256(symbol|run_id|signal_ts.isoformat())

    This is fully deterministic: identical inputs → identical id.
    """
    if signal_ts.tzinfo is None:
        raise TradeValidationError("signal_ts must be timezone-aware")
    ms = int(signal_ts.timestamp() * 1000) & ((1 << 48) - 1)
    # 10 chars × 5 bits = 50 bits; left-align ms in the top 48 bits, pad the low 2.
    top = (ms << 2) & ((1 << 50) - 1)
    top_str = _int_to_crockford(top, 10)

    h = hashlib.sha256(
        f"{symbol}|{run_id}|{signal_ts.isoformat()}".encode("utf-8")
    ).digest()
    rand80 = int.from_bytes(h[:10], "big") & ((1 << 80) - 1)
    rand_str = _int_to_crockford(rand80, 16)
    return (top_str + rand_str).upper()


ExitReason = Literal["stop", "weak_close", "eod"]
Confidence = Literal["High", "Medium", "Low"]
Alignment = Literal["agree", "disagree", "one_silent", "both_silent"]
Side = Literal["long"]  # MVP: long only


@dataclass(frozen=True)
class Trade:
    # --- Identity ---
    trade_id: str
    run_id: str
    schema_version: str

    # --- Instrument & timing ---
    symbol: str
    setup: str
    side: Side
    signal_ts: datetime
    entry_ts: datetime
    exit_ts: datetime

    # --- Prices (all post-friction unless noted) ---
    entry_price: float
    stop_price: float  # OR_low (pre-friction reference)
    exit_price: float
    exit_reason: ExitReason

    # --- Sizing & risk ---
    r_dollars: float
    risk_per_share: float
    qty: float
    notional_at_entry: float

    # --- Outcome ---
    pnl_dollars: float
    pnl_r: float
    holding_bars: int
    mae_dollars: float
    mfe_dollars: float

    # --- Equity tracking ---
    equity_before: float
    equity_after: float

    # --- Classifier tags (nullable) ---
    sequence_state_at_entry: Optional[str]
    sequence_state_at_exit: Optional[str]
    sequence_confidence_at_entry: Optional[Confidence]
    amd_state_at_entry: Optional[str]
    amd_state_at_exit: Optional[str]
    amd_confidence_at_entry: Optional[Confidence]
    classifier_alignment: Optional[Alignment]
    prompt_versions: dict

    # --- Entry / exit reason (structured, queryable) ---
    entry_reason: dict
    exit_reason_detail: dict

    # --- Research / learning tags ---
    mistake_flag: bool
    mistake_reason: str
    mistake_tags: list
    fast_failure_flag: bool
    notes: str = ""

    def __post_init__(self) -> None:
        _validate(self)


_ALLOWED_EXIT_REASONS = {"stop", "weak_close", "eod"}
_ALLOWED_ALIGNMENTS = {"agree", "disagree", "one_silent", "both_silent", None}
_ALLOWED_CONFIDENCES = {"High", "Medium", "Low", None}


def _validate(t: Trade) -> None:
    # Timing
    if t.signal_ts.tzinfo is None or t.entry_ts.tzinfo is None or t.exit_ts.tzinfo is None:
        raise TradeValidationError("All timestamps must be timezone-aware")
    if not (t.entry_ts > t.signal_ts):
        raise TradeValidationError("entry_ts must be strictly after signal_ts")
    if not (t.exit_ts > t.entry_ts):
        raise TradeValidationError("exit_ts must be strictly after entry_ts")

    # Side + stop
    if t.side != "long":
        raise TradeValidationError("MVP supports side='long' only")
    if not (t.stop_price < t.entry_price):
        raise TradeValidationError(
            f"stop_price ({t.stop_price}) must be < entry_price ({t.entry_price}) for a long"
        )

    # Sizing & no leverage
    if not (t.qty > 0):
        raise TradeValidationError(f"qty must be > 0, got {t.qty}")
    # tolerance: allow 1e-6 float slack
    if t.qty * t.entry_price > t.equity_before + 1e-6:
        raise TradeValidationError(
            f"no-leverage violation: qty*entry={t.qty * t.entry_price} > equity_before={t.equity_before}"
        )
    if abs(t.notional_at_entry - t.qty * t.entry_price) > 1e-6:
        raise TradeValidationError(
            f"notional_at_entry ({t.notional_at_entry}) must equal qty * entry_price"
        )

    # PnL / R consistency
    if t.r_dollars <= 0:
        raise TradeValidationError("r_dollars must be > 0")
    expected_pnl_r = t.pnl_dollars / t.r_dollars
    if abs(t.pnl_r - expected_pnl_r) > 1e-6:
        raise TradeValidationError(
            f"pnl_r ({t.pnl_r}) does not match pnl_dollars/r_dollars ({expected_pnl_r})"
        )
    if abs((t.equity_before + t.pnl_dollars) - t.equity_after) > 1e-6:
        raise TradeValidationError(
            f"equity_after ({t.equity_after}) != equity_before + pnl_dollars ({t.equity_before + t.pnl_dollars})"
        )

    # Exit reason
    if t.exit_reason not in _ALLOWED_EXIT_REASONS:
        raise TradeValidationError(
            f"exit_reason must be one of {_ALLOWED_EXIT_REASONS}, got {t.exit_reason!r}"
        )

    # MAE / MFE
    if t.mae_dollars > 0:
        raise TradeValidationError(f"mae_dollars must be <= 0, got {t.mae_dollars}")
    if t.mfe_dollars < 0:
        raise TradeValidationError(f"mfe_dollars must be >= 0, got {t.mfe_dollars}")

    # risk_per_share
    expected_rps = t.entry_price - t.stop_price
    if abs(t.risk_per_share - expected_rps) > 1e-6:
        raise TradeValidationError(
            f"risk_per_share ({t.risk_per_share}) must equal entry_price - stop_price ({expected_rps})"
        )

    # Classifier enums
    if t.classifier_alignment not in _ALLOWED_ALIGNMENTS:
        raise TradeValidationError(
            f"classifier_alignment invalid: {t.classifier_alignment!r}"
        )
    if t.sequence_confidence_at_entry not in _ALLOWED_CONFIDENCES:
        raise TradeValidationError(
            f"sequence_confidence_at_entry invalid: {t.sequence_confidence_at_entry!r}"
        )
    if t.amd_confidence_at_entry not in _ALLOWED_CONFIDENCES:
        raise TradeValidationError(
            f"amd_confidence_at_entry invalid: {t.amd_confidence_at_entry!r}"
        )

    # Mistake derivation invariants
    expected_flag = len(t.mistake_tags) > 0
    if t.mistake_flag != expected_flag:
        raise TradeValidationError(
            f"mistake_flag ({t.mistake_flag}) must equal (len(mistake_tags) > 0) ({expected_flag})"
        )
    expected_reason = ";".join(sorted(t.mistake_tags))
    if t.mistake_reason != expected_reason:
        raise TradeValidationError(
            f"mistake_reason ({t.mistake_reason!r}) must equal sorted-joined mistake_tags ({expected_reason!r})"
        )

    # Schema version
    if t.schema_version != SCHEMA_VERSION:
        raise TradeValidationError(
            f"schema_version must be {SCHEMA_VERSION}, got {t.schema_version}"
        )
