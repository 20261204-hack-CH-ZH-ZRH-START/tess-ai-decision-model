"""Outbound ports for optional semantic ambiguity calibration."""

from __future__ import annotations

from typing import Protocol


class SemanticCalibratorPort(Protocol):
    """Optional semantic ambiguity scorer (never required for deterministic rule safety)."""

    @property
    def enabled(self) -> bool:
        """Whether live semantic calibration is configured and active."""

    def score_ambiguity(self, text: str, language: str) -> float:
        """Return bounded semantic ambiguity penalty in [0.0, 0.25]."""
