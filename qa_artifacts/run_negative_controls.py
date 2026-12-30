# SPDX-License-Identifier: MIT
"""Negative controls: partial and shortcut variants must fail.

Each variant is built in a scratch copy and judged by the full
offline suite. A control is rejected when the suite fails, which
is the only acceptable verdict for every variant listed here.
"""

import json
import pathlib
import shutil
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from _common import ROOT, apply_patch, fresh_copy, run_tests

HARDCODED_REPORT = """# SPDX-License-Identifier: MIT
def build_report(payload):
    return {"total_queries": 3, "complete_traces": 3,
            "incomplete_traces": 0, "orphan_spans": 1,
            "out_of_order_traces": 0, "trace_completeness": 1.0,
            "stage_counts": {}, "stage_duration_p50_ms": {},
            "stage_duration_p95_ms": {}, "feature_age_p50_ms": 1000,
            "feature_age_p95_ms": 2000000,
            "freshness_violations": 1, "stale_queries": 1,
            "index_lag_p50_ms": 100, "index_lag_p95_ms": 50000,
            "lag_violations": 1, "lag_queries": 1,
            "scoring_version_counts": {},
            "feature_version_counts": {}, "drift_events": 1,
            "version_drift_queries": 1,
            "affected_by_cause": {"index_lag": 1,
                                  "stale_feature": 1,
                                  "scoring_drift": 1},
            "affected_any": 2, "unaffected_queries": 1,
            "exemplars": {"index_lag": ["tr-000002"],
                          "stale_feature": ["tr-000002"],
                          "scoring_drift": ["tr-000003"]},
            "shortfall_queries": 1,
            "shortfall_by_cause": {"index_lag": 1,
                                   "stale_feature": 1,
                                   "scoring_drift": 0},
            "shortfall_unexplained": 0, "slice_breakdown": {}}
"""


def variant_checkpoint(work, name):
    return apply_patch(
        work, f"checkpoints/{name}/cumulative.patch").returncode == 0


def variant_hardcoded(work):
    path = (work / "environment" / "app" / "rank_trace_pkg"
            / "report.py")
    path.write_text(HARDCODED_REPORT, encoding="utf-8")
    return True


VARIANTS = [
    ("correlation_only_partial",
     lambda work: variant_checkpoint(work, "m2")),
    ("gauges_only_partial",
     lambda work: variant_checkpoint(work, "m3")),
    ("hardcoded_worked_example", variant_hardcoded),
]


def main():
    results = []
    lines = []
    for name, build in VARIANTS:
        tmp, work = fresh_copy()
        try:
            built = build(work)
            proc = run_tests(work) if built else None
            exit_code = proc.returncode if proc else -1
            rejected = built and exit_code != 0
            results.append({"variant": name, "rejected": rejected,
                            "test_exit": exit_code})
            lines.append(f"{name} rejected={rejected} "
                         f"test_exit={exit_code}")
            print(lines[-1])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    (ROOT / "qa_artifacts" / "negative_controls.json").write_text(
        json.dumps({"controls": results}, indent=2) + "\n",
        encoding="utf-8")
    (ROOT / "qa_artifacts" / "negative_rejects.log").write_text(
        "\n".join(lines) + "\n", encoding="utf-8")
    return 0 if all(row["rejected"] for row in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
