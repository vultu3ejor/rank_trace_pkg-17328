# SPDX-License-Identifier: MIT
"""Event ingestion and normalization.

Raw bundle events are copied into plain dicts with stable defaults
before grouping. Unknown stages are dropped here so no downstream
statistic can accidentally count cache warming or health noise.
Sampling flags and wall clock fields ride along untouched; the
report contract reads monotonic time only and counts sampled out
spans as real work that still happened.
"""

from .spans import STAGES
from .validation import as_text


def normalize_event(event):
    """Copy one event, filling the fields grouping relies on."""
    row = dict(event)
    row["stage"] = as_text(event.get("stage"))
    row["correlation"] = as_text(event.get("correlation"))
    row["status"] = as_text(event.get("status"), "ok")
    row["query_slice"] = as_text(event.get("query_slice"), "unknown")
    return row


def normalize_events(events):
    """Known stage events in input order, defaults applied."""
    rows = []
    for event in events or []:
        row = normalize_event(event)
        if row["stage"] in STAGES:
            rows.append(row)
    return rows


def stage_histogram(events):
    counts = {stage: 0 for stage in STAGES}
    for event in normalize_events(events):
        counts[event["stage"]] += 1
    return counts
