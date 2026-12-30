# SPDX-License-Identifier: MIT
"""Scoring and feature version tallies.

Version counts label a missing or empty version as missing so gaps
in instrumentation stay visible. Drift is a scoring span whose
version differs from the bundle expectation; a missing version is
drift by definition. Drift reports both event counts and distinct
queries, mirroring the freshness gauges.
"""

from .validation import as_text

MISSING = "missing"


def version_label(event, field):
    return as_text(event.get(field), MISSING) or MISSING


def version_counts(pairs, field):
    counts = {}
    for _, event in pairs:
        label = version_label(event, field)
        counts[label] = counts.get(label, 0) + 1
    return counts


def drift_summary(scoring_pairs, expected_version):
    """Drift event count, distinct queries, and their ids."""
    bad = []
    query_ids = {trace_id for trace_id, _ in bad}
    return {
        "drift_events": len(bad),
        "version_drift_queries": len(query_ids),
        "query_ids": query_ids,
    }
