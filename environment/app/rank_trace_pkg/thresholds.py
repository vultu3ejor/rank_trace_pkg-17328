# SPDX-License-Identifier: MIT
"""Threshold parsing for the report contract.

Three limits travel with every bundle: the feature age budget, the
index lag budget, and the minimum candidate count for a healthy
recall stage. Missing limits read as zero so an empty thresholds
object still produces a deterministic report. The expected scoring
version is carried alongside the numeric limits because drift is
judged against the same bundle level configuration.
"""

from dataclasses import dataclass

from .validation import as_int, as_text


@dataclass(frozen=True)
class Thresholds:
    feature_age_ms: int = 0
    index_lag_ms: int = 0
    min_candidates: int = 0
    expected_scoring_version: str = ""

    def as_dict(self):
        return {
            "feature_age_ms": self.feature_age_ms,
            "index_lag_ms": self.index_lag_ms,
            "min_candidates": self.min_candidates,
            "expected_scoring_version": self.expected_scoring_version,
        }


def parse_thresholds(payload):
    """Read limits and the expected version out of one bundle."""
    raw = payload.get("thresholds") or {}
    return Thresholds(
        feature_age_ms=as_int(raw.get("feature_age_ms"), 0),
        index_lag_ms=as_int(raw.get("index_lag_ms"), 0),
        min_candidates=as_int(raw.get("min_candidates"), 0),
        expected_scoring_version=as_text(
            payload.get("expected_scoring_version"), ""),
    )


def describe_thresholds(thresholds):
    """One line summary used in startup and health payloads."""
    return (
        f"age<={thresholds.feature_age_ms}ms "
        f"lag<={thresholds.index_lag_ms}ms "
        f"candidates>={thresholds.min_candidates} "
        f"scoring={thresholds.expected_scoring_version or 'unset'}"
    )
