# SPDX-License-Identifier: MIT
"""Candidate shortfall analysis for the recall stage.

A shortfall query has a non-dropped recall span returning strictly
fewer candidates than the bundle minimum. Shortfall cross tabs
against attribution causes show how much of the recall drop each
fault explains, and the unexplained remainder is the population
that needs a new hypothesis instead of a louder dashboard.
"""

from .spans import CAUSES, events_of_stage
from .validation import as_int


def shortfall_queries(known, min_candidates):
    ids = set()
    for trace_id, event in events_of_stage(known, "recall"):
        if as_int(event.get("candidate_count"), 0) <= min_candidates:
            ids.add(trace_id)
    return ids


def shortfall_by_cause(shortfall, causes):
    return {cause: len(shortfall & causes.get(cause, set()))
            for cause in CAUSES}


def shortfall_summary(known, thresholds, causes, affected_any):
    shortfall = shortfall_queries(known, thresholds.min_candidates)
    return {
        "ids": shortfall,
        "shortfall_queries": len(shortfall),
        "shortfall_by_cause": shortfall_by_cause(shortfall, causes),
        "shortfall_unexplained": len(shortfall - affected_any),
    }
