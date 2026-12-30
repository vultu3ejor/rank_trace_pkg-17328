# SPDX-License-Identifier: MIT
"""Report assembly for one ranking trace bundle.

The builder wires the domain modules in pipeline order: validate,
normalize, group spans into traces, split known queries from
orphans, then read gauges, versions, attribution, shortfall,
ordering, exemplars, and slices off the same known population.
Every statistic follows the bundle contract in instruction.md.
"""

from .attribution import affected_union, attribute, cause_counts
from .exemplars import exemplar_map
from .freshness import gauge_summary
from .ingestion import normalize_events
from .metrics import completeness
from .ordering import out_of_order_traces
from .shortfall import shortfall_summary
from .slices import slice_breakdown
from .spans import (STAGES, events_of_stage, group_traces,
                    is_complete, split_known, stage_counts,
                    stage_durations)
from .stats import percentile, percentile_map
from .thresholds import parse_thresholds
from .validation import validate_bundle
from .versions import drift_summary, version_counts


def build_report(payload):
    """Exact observability report for one event bundle."""
    validate_bundle(payload)
    thresholds = parse_thresholds(payload)
    events = normalize_events(payload.get("events", []))
    known, orphan_spans = split_known(group_traces(events))
    total = len(known)
    complete = sum(1 for evs in known.values() if is_complete(evs))
    durations = stage_durations(known)
    feature_pairs = events_of_stage(known, "feature")
    recall_pairs = events_of_stage(known, "recall")
    scoring_pairs = events_of_stage(known, "scoring")
    age = gauge_summary(feature_pairs, "feature_age_ms",
                        thresholds.feature_age_ms)
    lag = gauge_summary(recall_pairs, "index_lag_ms",
                        thresholds.index_lag_ms)
    drift = drift_summary(scoring_pairs,
                          thresholds.expected_scoring_version)
    causes = attribute(known, thresholds)
    affected_any = affected_union(causes)
    shortfall = shortfall_summary(known, thresholds, causes,
                                  affected_any)
    return {
        "total_queries": total,
        "complete_traces": complete,
        "incomplete_traces": total - complete,
        "orphan_spans": orphan_spans,
        "out_of_order_traces": out_of_order_traces(known),
        "trace_completeness": completeness(complete, total),
        "stage_counts": stage_counts(known),
        "stage_duration_p50_ms": percentile_map(durations, 50),
        "stage_duration_p95_ms": percentile_map(durations, 95),
        "feature_age_p50_ms": percentile(age["values"], 50),
        "feature_age_p95_ms": percentile(age["values"], 95),
        "freshness_violations": age["violations"],
        "stale_queries": age["queries"],
        "index_lag_p50_ms": percentile(lag["values"], 50),
        "index_lag_p95_ms": percentile(lag["values"], 95),
        "lag_violations": lag["violations"],
        "lag_queries": lag["queries"],
        "scoring_version_counts": version_counts(
            scoring_pairs, "scoring_version"),
        "feature_version_counts": version_counts(
            feature_pairs, "feature_version"),
        "drift_events": drift["drift_events"],
        "version_drift_queries": drift["version_drift_queries"],
        "affected_by_cause": cause_counts(causes),
        "affected_any": len(affected_any),
        "unaffected_queries": total - len(affected_any),
        "exemplars": exemplar_map(causes),
        "shortfall_queries": shortfall["shortfall_queries"],
        "shortfall_by_cause": shortfall["shortfall_by_cause"],
        "shortfall_unexplained": shortfall["shortfall_unexplained"],
        "slice_breakdown": slice_breakdown(
            known, causes, affected_any, shortfall["ids"]),
    }
