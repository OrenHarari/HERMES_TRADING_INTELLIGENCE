"""Master Controller — thin wrapper that calls classifiers only via orchestrator.

Architectural invariant: must NOT import hermes.sequence or hermes.amd directly.
"""

from __future__ import annotations

from hermes import orchestrator


def get_classifier_read(bars=None, context=None):
    """Master-facing entry point for obtaining classifier tags."""
    return orchestrator.classify(bars=bars, context=context)
