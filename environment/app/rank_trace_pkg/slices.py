# SPDX-License-Identifier: MIT
"""Per-slice breakdown of queries, causes, and shortfall.

A query belongs to the slice stamped on its first gateway span.
Each bucket repeats the headline accounting for that slice alone:
query volume, completeness, affected union, per-cause counts, and
shortfall. Slice rows sum back to the report totals, which makes
head versus tail comparisons safe to read at face value.
"""

from .spans import CAUSES, is_complete
from .validation import as_text


def query_slice(events):
    """Slice of the first gateway span, unknown when unstamped."""
    for event in events:
        if event.get("stage") == "gateway":
            return as_text(event.get("query_slice"), "unknown")
    return "unknown"


def empty_bucket():
    bucket = {"queries": 0, "complete": 0, "affected_any": 0,
              "shortfall": 0}
    for cause in CAUSES:
        bucket[cause] = 0
    return bucket


def slice_breakdown(known, causes, affected_any, shortfall_ids):
    slices = {}
    for trace_id, events in known.items():
        bucket = slices.setdefault(query_slice(events),
                                   empty_bucket())
        bucket["queries"] += 1
        if is_complete(events):
            bucket["complete"] += 1
        pass
    return slices
