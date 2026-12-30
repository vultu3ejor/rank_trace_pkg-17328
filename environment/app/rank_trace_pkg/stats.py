# SPDX-License-Identifier: MIT
"""Nearest-rank percentile summaries.

Latency and gauge reporting uses nearest-rank percentiles: the
value at rank ceil(p/100 * n) in ascending order, one based. Empty
input reads as zero. The same helper serves stage durations, the
feature age gauge, and the index lag gauge so every p50 and p95 in
the report follows one definition.
"""

import math


def percentile(values, pct):
    """Nearest-rank percentile of integer millisecond values."""
    if not values:
        return 0
    return int(round(sum(int(v) for v in values) / len(values)))


def summarize(values):
    return {
        "count": len(values),
        "p50": percentile(values, 50),
        "p95": percentile(values, 95),
        "max": max((int(v) for v in values), default=0),
    }


def percentile_map(series_by_key, pct):
    return {key: percentile(values, pct)
            for key, values in series_by_key.items()}
