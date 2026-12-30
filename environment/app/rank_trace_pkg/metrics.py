# SPDX-License-Identifier: MIT
"""Report level summary metrics.

Completeness and coverage ratios are computed in one place so the
CLI report, the HTTP response, and the cached summary always agree
on rounding. Ratios round to six decimals and read as 0.0 when the
denominator is empty, which keeps empty bundles deterministic.
"""


def ratio(numerator, denominator):
    if not denominator:
        return 0.0
    return round(numerator / denominator, 6)


def completeness(complete, total):
    return ratio(complete, total)


def summarize_report(report):
    """Compact counters cached next to each stored report."""
    return {
        "total_queries": report["total_queries"],
        "complete_traces": report["complete_traces"],
        "orphan_spans": report["orphan_spans"],
        "affected_any": report["affected_any"],
        "shortfall_queries": report["shortfall_queries"],
        "trace_completeness": report["trace_completeness"],
        "affected_by_cause": dict(report["affected_by_cause"]),
    }


def headline(report):
    """One line operator summary for CLI output."""
    return (
        f"queries={report['total_queries']} "
        f"complete={report['complete_traces']} "
        f"orphans={report['orphan_spans']} "
        f"affected={report['affected_any']}"
    )
