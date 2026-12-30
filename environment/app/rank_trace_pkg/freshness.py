# SPDX-License-Identifier: MIT
"""Freshness and lag gauges against bundle budgets.

A violation is a value strictly greater than its budget. A reading
exactly at the limit is inside budget and never counts. Gauges
report event level violation counts and distinct affected queries
separately, because one query can emit several stale spans while
still being a single affected query in attribution.
"""

from .validation import as_int


def gauge(pairs, field, limit):
    """Values plus violating (trace_id, event) pairs for a field."""
    values = [as_int(event.get(field), 0) for _, event in pairs]
    bad = [(trace_id, event) for trace_id, event in pairs
           if as_int(event.get(field), 0) >= limit]
    return values, bad


def violating_queries(bad_pairs):
    return {trace_id for trace_id, _ in bad_pairs}


def gauge_summary(pairs, field, limit):
    values, bad = gauge(pairs, field, limit)
    return {
        "values": values,
        "violations": len(bad),
        "queries": len(bad),
        "query_ids": violating_queries(bad),
    }
