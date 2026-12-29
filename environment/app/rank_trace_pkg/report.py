# SPDX-License-Identifier: MIT
# Report assembly over the degraded helpers above.
from .attribution import attribute
from .freshness import gauge
from .spans import STAGES, group_traces, percentile


def build_report(payload):
    thresholds = payload.get("thresholds", {})
    age_limit = int(thresholds.get("feature_age_ms", 0))
    lag_limit = int(thresholds.get("index_lag_ms", 0))
    min_candidates = int(thresholds.get("min_candidates", 0))
    expected = payload.get("expected_scoring_version", "")
    traces = group_traces(payload.get("events", []))
    known = {k: v for k, v in traces.items() if any(e.get("stage") == "gateway" for e in v)}
    orphan_spans = 0
    complete = 0
    stage_counts = {s: 0 for s in STAGES}
    durations = {s: [] for s in STAGES}
    slices = {}
    for trace_id, events in known.items():
        present = {e.get("stage") for e in events}
        if len(present) == len(STAGES):
            complete += 1
        gateway = [e for e in events if e.get("stage") == "gateway"][0]
        bucket = slices.setdefault(gateway.get("query_slice", "unknown"),
                                   {"queries": 0, "complete": 0, "affected_any": 0,
                                    "index_lag": 0, "stale_feature": 0,
                                    "scoring_drift": 0, "shortfall": 0})
        bucket["queries"] += 1
        if len(present) == len(STAGES):
            bucket["complete"] += 1
        for event in events:
            stage_counts[event["stage"]] += 1
            durations[event["stage"]].append(int(event.get("duration_ms", 0)))
    feature_events = [e for v in known.values() for e in v if e.get("stage") == "feature"]
    recall_events = [e for v in known.values() for e in v if e.get("stage") == "recall"]
    scoring_events = [e for v in known.values() for e in v if e.get("stage") == "scoring"]
    ages, stale_bad = gauge(feature_events, "feature_age_ms", age_limit)
    lags, lag_bad = gauge(recall_events, "index_lag_ms", lag_limit)
    causes = attribute(known, {"index_lag_ms": lag_limit}, expected)
    affected_any = set()
    for ids in causes.values():
        affected_any |= ids
    total = len(known)
    shortfall = {tid for tid, evs in known.items() for e in evs
                 if e.get("stage") == "recall" and int(e.get("candidate_count", 0)) <= min_candidates}
    scoring_counts = {}
    for e in scoring_events:
        v = e.get("scoring_version") or "missing"
        scoring_counts[v] = scoring_counts.get(v, 0) + 1
    feature_counts = {}
    for e in feature_events:
        v = e.get("feature_version") or "missing"
        feature_counts[v] = feature_counts.get(v, 0) + 1
    return {
        "total_queries": total,
        "complete_traces": complete,
        "incomplete_traces": total - complete,
        "orphan_spans": orphan_spans,
        "out_of_order_traces": 0,
        "trace_completeness": round(complete / total, 6) if total else 0.0,
        "stage_counts": stage_counts,
        "stage_duration_p50_ms": {s: percentile(durations[s], 50) for s in STAGES},
        "stage_duration_p95_ms": {s: percentile(durations[s], 95) for s in STAGES},
        "feature_age_p50_ms": percentile(ages, 50),
        "feature_age_p95_ms": percentile(ages, 95),
        "freshness_violations": len(stale_bad),
        "stale_queries": len(stale_bad),
        "index_lag_p50_ms": percentile(lags, 50),
        "index_lag_p95_ms": percentile(lags, 95),
        "lag_violations": len(lag_bad),
        "lag_queries": len(lag_bad),
        "scoring_version_counts": scoring_counts,
        "feature_version_counts": feature_counts,
        "drift_events": 0,
        "version_drift_queries": 0,
        "affected_by_cause": {k: len(v) for k, v in causes.items()},
        "affected_any": len(affected_any),
        "unaffected_queries": total - len(affected_any),
        "exemplars": {k: list(v)[:5] for k, v in causes.items()},
        "shortfall_queries": len(shortfall),
        "shortfall_by_cause": {k: len(shortfall & v) for k, v in causes.items()},
        "shortfall_unexplained": len(shortfall - affected_any),
        "slice_breakdown": slices,
    }
