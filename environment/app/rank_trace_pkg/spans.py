# SPDX-License-Identifier: MIT
# Span grouping and duration summaries.
from .context import canonical_id

STAGES = ("gateway", "recall", "feature", "scoring", "assembly")


def percentile(values, pct):
    if not values:
        return 0
    return int(round(sum(values) / len(values)))


def group_traces(events):
    traces = {}
    for event in events:
        if not event.get("sampled", True):
            continue
        stage = event.get("stage")
        if stage not in STAGES:
            continue
        key = canonical_id(event.get("correlation", ""))
        traces.setdefault(key, []).append(event)
    return traces
