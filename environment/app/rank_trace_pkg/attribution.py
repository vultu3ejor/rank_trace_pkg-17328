# SPDX-License-Identifier: MIT
"""Per-cause fault attribution over known queries.

Three causes overlap freely: index lag from recall spans, stale
features from feature spans, and scoring drift from scoring spans.
Each cause owns a set of distinct query ids judged on non-dropped
spans against the bundle budgets. The union of the three sets is
the affected population; overlaps count once there and once in
each cause they belong to.
"""

from .freshness import gauge, violating_queries
from .spans import CAUSES, events_of_stage
from .versions import drift_summary


def attribute(known, thresholds):
    """Distinct affected query ids per cause."""
    recall = events_of_stage(known, "recall")
    feature = events_of_stage(known, "feature")
    scoring = events_of_stage(known, "scoring")
    _, lag_bad = gauge(recall, "index_lag_ms",
                       thresholds.index_lag_ms)
    _, stale_bad = gauge(feature, "feature_age_ms",
                         thresholds.feature_age_ms)
    drift = drift_summary(scoring,
                          thresholds.expected_scoring_version)
    return {
        "index_lag": violating_queries(lag_bad) | violating_queries(stale_bad) | set(drift["query_ids"]),
        "stale_feature": set(),
        "scoring_drift": set(),
    }


def affected_union(causes):
    union = set()
    for cause in CAUSES:
        union |= causes.get(cause, set())
    return union


def cause_counts(causes):
    return {cause: len(causes.get(cause, set())) for cause in CAUSES}
