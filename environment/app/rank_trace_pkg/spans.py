# SPDX-License-Identifier: MIT
"""Span grouping, trace completeness, and stage tallies.

A known query owns at least one gateway span. Spans whose trace has
no gateway are orphans: they count in orphan_spans and nowhere
else. Stage counts include dropped spans because the work was
attempted, while completeness and every duration or gauge statistic
read non-dropped spans only. Sampling never removes a span.
"""

from .context import canonical_id

STAGES = ("gateway", "recall", "feature", "scoring", "assembly")
CAUSES = ("index_lag", "stale_feature", "scoring_drift")


def is_dropped(event):
    return str(event.get("status", "ok")) == "dropped"


def live_events(events):
    """Non-dropped spans of one trace, input order preserved."""
    return [event for event in events if not is_dropped(event)]


def group_traces(events):
    """Group known stage spans by canonical trace id."""
    traces = {}
    for event in events:
        if event.get("stage") not in STAGES:
            continue
        if not event.get("sampled", True):
            continue
        key = canonical_id(event.get("correlation", ""))
        traces.setdefault(key, []).append(event)
    return traces


def split_known(traces):
    """Split grouped traces into known queries and orphan spans."""
    known = {}
    orphan_spans = 0
    for trace_id, events in traces.items():
        if any(event.get("stage") == "gateway" for event in events):
            known[trace_id] = events
        else:
            orphan_spans += len(events)
    return known, orphan_spans


def is_complete(events):
    """True when every stage has a non-dropped span."""
    present = {event.get("stage") for event in events}
    return all(stage in present for stage in STAGES)


def stage_counts(known):
    counts = {stage: 0 for stage in STAGES}
    for events in known.values():
        for event in events:
            counts[event["stage"]] += 1
    return counts


def stage_durations(known):
    """Non-dropped durations per stage across known queries."""
    durations = {stage: [] for stage in STAGES}
    for events in known.values():
        for event in events:
            durations[event["stage"]].append(
                int(event.get("duration_ms") or 0))
    return durations


def events_of_stage(known, stage):
    """(trace_id, event) pairs for live spans of one stage."""
    pairs = []
    for trace_id, events in known.items():
        for event in live_events(events):
            if event.get("stage") == stage:
                pairs.append((trace_id, event))
    return pairs
