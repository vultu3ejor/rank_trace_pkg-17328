# SPDX-License-Identifier: MIT
# Behavior-only grading through the service command line on held-out
# bundles. No test imports solver internals or reads solution files.
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = ROOT / "environment" / "app"
FORMATS = {
    "gateway": "tr-%06d",
    "recall": "req_%06d",
    "feature": "%06d-feature",
    "scoring": "score:%06d",
    "assembly": "asm-%06d",
}
STAGES = ("gateway", "recall", "feature", "scoring", "assembly")


def query(n, slice_name="head", lag=100, age=1000, version="score-v7",
          candidates=50, durations=None, missing=(), dropped=(),
          sampled=True, mono_step=10, feature_version="feat-v12",
          mono_overrides=None):
    durations = durations or {}
    mono_overrides = mono_overrides or {}
    rows = []
    for i, stage in enumerate(STAGES):
        if stage in missing:
            continue
        row = {
            "stage": stage,
            "correlation": FORMATS[stage] % n,
            "mono_ms": mono_overrides.get(stage, n * 1000 + i * mono_step),
            "wall_ms": n * 1000 - i * 5000,
            "duration_ms": durations.get(stage, 10 + i),
            "query_slice": slice_name,
            "sampled": sampled,
            "status": "dropped" if stage in dropped else "ok",
        }
        if stage == "recall":
            row["candidate_count"] = candidates
            row["index_lag_ms"] = lag
        if stage == "feature":
            row["feature_age_ms"] = age
            row["feature_version"] = feature_version
        if stage == "scoring" and version is not None:
            row["scoring_version"] = version
        if stage == "assembly":
            row["result_count"] = 20
        rows.append(row)
    return rows


def bundle(events, age_limit=900000, lag_limit=10000, min_candidates=25,
           expected="score-v7"):
    return {
        "expected_scoring_version": expected,
        "thresholds": {"feature_age_ms": age_limit, "index_lag_ms": lag_limit,
                       "min_candidates": min_candidates},
        "events": events,
    }


class ReportCase(unittest.TestCase):
    def run_report(self, payload):
        with tempfile.TemporaryDirectory() as tmp:
            src = pathlib.Path(tmp) / "in.json"
            dst = pathlib.Path(tmp) / "out.json"
            src.write_text(json.dumps(payload), encoding="utf-8")
            env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
            proc = subprocess.run(
                [sys.executable, "service.py", "--input", str(src),
                 "--output", str(dst)],
                cwd=str(APP), env=env, capture_output=True, text=True,
                timeout=60)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            return json.loads(dst.read_text(encoding="utf-8"))


class CorrelationTests(ReportCase):
    def test_stage_formats_join_one_trace(self):
        report = self.run_report(bundle(query(123)))
        self.assertEqual(report["total_queries"], 1)
        self.assertEqual(report["complete_traces"], 1)
        self.assertEqual(report["orphan_spans"], 0)
        self.assertEqual(report["trace_completeness"], 1.0)

    def test_unpadded_digits_join_and_pad(self):
        events = query(7, lag=99999)
        for row in events:
            row["correlation"] = row["correlation"].replace("000007", "7")
        report = self.run_report(bundle(events))
        self.assertEqual(report["complete_traces"], 1)
        self.assertEqual(report["exemplars"]["index_lag"], ["tr-000007"])

    def test_orphan_spans_excluded_from_stats(self):
        events = query(1) + query(900, lag=99999, age=9999999,
                                   version="score-v1", missing=("gateway",))
        report = self.run_report(bundle(events))
        self.assertEqual(report["total_queries"], 1)
        self.assertEqual(report["orphan_spans"], 4)
        self.assertEqual(report["affected_any"], 0)
        self.assertEqual(report["index_lag_p95_ms"], 100)
        self.assertEqual(report["stage_counts"]["recall"], 1)

    def test_unknown_stage_ignored(self):
        events = query(2) + [{"stage": "cache_warm", "correlation": "tr-000002",
                              "mono_ms": 1, "duration_ms": 999,
                              "query_slice": "head", "status": "ok"}]
        report = self.run_report(bundle(events))
        self.assertEqual(report["complete_traces"], 1)
        self.assertEqual(sum(report["stage_counts"].values()), 5)
        self.assertEqual(report["orphan_spans"], 0)

    def test_sampled_out_spans_still_count(self):
        report = self.run_report(bundle(query(3, sampled=False, lag=50000)))
        self.assertEqual(report["complete_traces"], 1)
        self.assertEqual(report["affected_by_cause"]["index_lag"], 1)
        self.assertEqual(report["stage_counts"]["gateway"], 1)

    def test_dropped_stage_breaks_completeness_not_counts(self):
        report = self.run_report(bundle(query(4, dropped=("assembly",))))
        self.assertEqual(report["complete_traces"], 0)
        self.assertEqual(report["incomplete_traces"], 1)
        self.assertEqual(report["stage_counts"]["assembly"], 1)
        self.assertEqual(report["stage_duration_p50_ms"]["assembly"], 0)

    def test_missing_stage_incomplete(self):
        report = self.run_report(bundle(query(5, missing=("feature",))))
        self.assertEqual(report["complete_traces"], 0)
        self.assertEqual(report["feature_age_p50_ms"], 0)

    def test_duplicate_stage_events_counted_once_for_cause(self):
        events = query(6, lag=50000)
        extra = dict([r for r in events if r["stage"] == "recall"][0])
        events.append(extra)
        report = self.run_report(bundle(events))
        self.assertEqual(report["stage_counts"]["recall"], 2)
        self.assertEqual(report["lag_violations"], 2)
        self.assertEqual(report["lag_queries"], 1)
        self.assertEqual(report["complete_traces"], 1)

    def test_empty_bundle(self):
        report = self.run_report(bundle([]))
        self.assertEqual(report["total_queries"], 0)
        self.assertEqual(report["trace_completeness"], 0.0)
        self.assertEqual(report["affected_any"], 0)
        self.assertEqual(report["slice_breakdown"], {})
        self.assertEqual(report["exemplars"]["index_lag"], [])

    def test_no_gateway_at_all(self):
        report = self.run_report(bundle(query(8, missing=("gateway",))))
        self.assertEqual(report["total_queries"], 0)
        self.assertEqual(report["orphan_spans"], 4)

    def test_out_of_order_uses_mono_not_wall(self):
        events = query(9, mono_overrides={"scoring": 9001})
        report = self.run_report(bundle(events))
        self.assertEqual(report["out_of_order_traces"], 1)

    def test_in_order_despite_wall_skew(self):
        report = self.run_report(bundle(query(10)))
        self.assertEqual(report["out_of_order_traces"], 0)

    def test_completeness_rounding(self):
        events = query(11) + query(12, missing=("assembly",)) + query(13, missing=("recall",))
        report = self.run_report(bundle(events))
        self.assertEqual(report["trace_completeness"], 0.333333)


class GaugeTests(ReportCase):
    def test_percentile_nearest_rank_not_mean(self):
        events = []
        for n, lag in enumerate([10, 20, 30, 40, 1000], start=20):
            events += query(n, lag=lag)
        report = self.run_report(bundle(events))
        self.assertEqual(report["index_lag_p50_ms"], 30)
        self.assertEqual(report["index_lag_p95_ms"], 1000)

    def test_percentile_even_count(self):
        events = []
        for n, age in enumerate([100, 200, 300, 400], start=30):
            events += query(n, age=age)
        report = self.run_report(bundle(events))
        self.assertEqual(report["feature_age_p50_ms"], 200)
        self.assertEqual(report["feature_age_p95_ms"], 400)

    def test_stage_duration_percentiles(self):
        events = []
        for n, dur in enumerate([5, 15, 25, 35, 45, 55, 65, 75, 85, 500], start=40):
            events += query(n, durations={"recall": dur})
        report = self.run_report(bundle(events))
        self.assertEqual(report["stage_duration_p50_ms"]["recall"], 45)
        self.assertEqual(report["stage_duration_p95_ms"]["recall"], 500)

    def test_threshold_equality_is_inside_budget(self):
        report = self.run_report(bundle(query(50, lag=10000, age=900000,
                                              candidates=25)))
        self.assertEqual(report["lag_violations"], 0)
        self.assertEqual(report["freshness_violations"], 0)
        self.assertEqual(report["shortfall_queries"], 0)
        self.assertEqual(report["affected_any"], 0)

    def test_one_over_threshold_violates(self):
        report = self.run_report(bundle(query(51, lag=10001, age=900001,
                                              candidates=24)))
        self.assertEqual(report["lag_violations"], 1)
        self.assertEqual(report["freshness_violations"], 1)
        self.assertEqual(report["shortfall_queries"], 1)

    def test_custom_thresholds_respected(self):
        report = self.run_report(bundle(query(52, lag=500, age=500),
                                        lag_limit=100, age_limit=100))
        self.assertEqual(report["affected_by_cause"]["index_lag"], 1)
        self.assertEqual(report["affected_by_cause"]["stale_feature"], 1)

    def test_dropped_feature_event_not_a_violation(self):
        report = self.run_report(bundle(query(53, age=9999999,
                                              dropped=("feature",))))
        self.assertEqual(report["freshness_violations"], 0)
        self.assertEqual(report["feature_age_p95_ms"], 0)
        self.assertEqual(report["stage_counts"]["feature"], 1)

    def test_version_counts(self):
        events = (query(60, version="score-v7", feature_version="feat-v12")
                  + query(61, version="score-v6", feature_version="feat-v11")
                  + query(62, version="score-v6", feature_version="feat-v11"))
        report = self.run_report(bundle(events))
        self.assertEqual(report["scoring_version_counts"],
                         {"score-v7": 1, "score-v6": 2})
        self.assertEqual(report["feature_version_counts"],
                         {"feat-v12": 1, "feat-v11": 2})

    def test_missing_scoring_version_is_drift(self):
        report = self.run_report(bundle(query(63, version=None)))
        self.assertEqual(report["drift_events"], 1)
        self.assertEqual(report["version_drift_queries"], 1)
        self.assertEqual(report["scoring_version_counts"], {"missing": 1})
        self.assertEqual(report["exemplars"]["scoring_drift"], ["tr-000063"])

    def test_expected_version_from_bundle(self):
        report = self.run_report(bundle(query(64, version="score-v9"),
                                        expected="score-v9"))
        self.assertEqual(report["version_drift_queries"], 0)


class AttributionTests(ReportCase):
    def test_each_cause_attributed_separately(self):
        events = (query(70, lag=50000) + query(71, age=2000000)
                  + query(72, version="score-v6") + query(73))
        report = self.run_report(bundle(events))
        self.assertEqual(report["affected_by_cause"],
                         {"index_lag": 1, "stale_feature": 1, "scoring_drift": 1})
        self.assertEqual(report["affected_any"], 3)
        self.assertEqual(report["unaffected_queries"], 1)

    def test_overlapping_causes_union_not_sum(self):
        events = query(80, lag=50000, age=2000000, version="score-v6") + query(81, lag=50000)
        report = self.run_report(bundle(events))
        self.assertEqual(sum(report["affected_by_cause"].values()), 4)
        self.assertEqual(report["affected_any"], 2)
        self.assertEqual(report["unaffected_queries"], 0)

    def test_exemplars_sorted_and_capped(self):
        events = []
        for n in (95, 91, 99, 93, 97):
            events += query(n, lag=50000)
        report = self.run_report(bundle(events))
        self.assertEqual(report["exemplars"]["index_lag"],
                         ["tr-000091", "tr-000093", "tr-000095"])

    def test_shortfall_by_cause_and_unexplained(self):
        events = (query(100, lag=50000, candidates=5)
                  + query(101, age=2000000, candidates=5)
                  + query(102, candidates=5)
                  + query(103, lag=50000, candidates=80))
        report = self.run_report(bundle(events))
        self.assertEqual(report["shortfall_queries"], 3)
        self.assertEqual(report["shortfall_by_cause"],
                         {"index_lag": 1, "stale_feature": 1, "scoring_drift": 0})
        self.assertEqual(report["shortfall_unexplained"], 1)

    def test_slice_breakdown(self):
        events = (query(110, slice_name="head", lag=50000, candidates=5)
                  + query(111, slice_name="head")
                  + query(112, slice_name="tail", age=2000000,
                          missing=("assembly",)))
        report = self.run_report(bundle(events))
        self.assertEqual(report["slice_breakdown"]["head"],
                         {"queries": 2, "complete": 2, "affected_any": 1,
                          "index_lag": 1, "stale_feature": 0,
                          "scoring_drift": 0, "shortfall": 1})
        self.assertEqual(report["slice_breakdown"]["tail"]["queries"], 1)
        self.assertEqual(report["slice_breakdown"]["tail"]["complete"], 0)
        self.assertEqual(report["slice_breakdown"]["tail"]["stale_feature"], 1)

    def test_slice_from_first_gateway(self):
        events = query(113, slice_name="tail")
        extra = dict(events[0])
        extra["query_slice"] = "head"
        events.append(extra)
        report = self.run_report(bundle(events))
        self.assertEqual(list(report["slice_breakdown"].keys()), ["tail"])
        self.assertEqual(report["total_queries"], 1)

    def test_seed_bundle_shape_and_faults(self):
        payload = json.loads((APP / "data" / "seed_events.json").read_text())
        report = self.run_report(payload)
        self.assertEqual(report["total_queries"], 620)
        self.assertEqual(report["orphan_spans"], 18)
        self.assertGreater(report["affected_by_cause"]["index_lag"], 80)
        self.assertGreater(report["affected_by_cause"]["stale_feature"], 80)
        self.assertGreater(report["affected_by_cause"]["scoring_drift"], 60)
        self.assertGreater(report["shortfall_queries"], 150)
        self.assertLess(report["trace_completeness"], 1.0)
        self.assertGreater(report["trace_completeness"], 0.95)
        self.assertEqual(set(report["slice_breakdown"].keys()), {"head", "tail"})

    def test_report_is_deterministic(self):
        events = query(120, lag=50000) + query(121, age=2000000)
        first = self.run_report(bundle(list(events)))
        second = self.run_report(bundle(list(reversed(events))))
        self.assertEqual(first, second)



class EdgeSemanticsTests(ReportCase):
    def test_no_digit_correlation_joins_on_text(self):
        events = query(1, lag=50000)
        for row in events:
            row["correlation"] = "AlphaQuery"
        report = self.run_report(bundle(events))
        self.assertEqual(report["complete_traces"], 1)
        self.assertEqual(report["exemplars"]["index_lag"], ["alphaquery"])

    def test_long_digit_core_not_truncated(self):
        report = self.run_report(bundle(query(1234567, lag=50000)))
        self.assertEqual(report["exemplars"]["index_lag"], ["tr-1234567"])

    def test_multiple_digit_groups_concatenate(self):
        events = query(1, lag=50000)
        for row in events:
            row["correlation"] = "stage12x34"
        report = self.run_report(bundle(events))
        self.assertEqual(report["complete_traces"], 1)
        self.assertEqual(report["exemplars"]["index_lag"], ["tr-001234"])

    def test_dropped_gateway_known_but_incomplete(self):
        report = self.run_report(bundle(query(200, dropped=("gateway",))))
        self.assertEqual(report["total_queries"], 1)
        self.assertEqual(report["complete_traces"], 0)
        self.assertEqual(report["orphan_spans"], 0)

    def test_dropped_orphan_span_still_counts(self):
        events = query(201) + query(202, missing=("gateway",),
                                    dropped=("recall", "feature"))
        report = self.run_report(bundle(events))
        self.assertEqual(report["orphan_spans"], 4)
        self.assertEqual(report["total_queries"], 1)

    def test_missing_numeric_fields_count_as_zero(self):
        events = query(203)
        for row in events:
            for key in ("index_lag_ms", "feature_age_ms", "candidate_count"):
                row.pop(key, None)
        report = self.run_report(bundle(events))
        self.assertEqual(report["lag_violations"], 0)
        self.assertEqual(report["freshness_violations"], 0)
        self.assertEqual(report["shortfall_queries"], 1)
        self.assertEqual(report["index_lag_p50_ms"], 0)

    def test_missing_feature_version_labelled(self):
        events = query(204)
        for row in events:
            row.pop("feature_version", None)
        report = self.run_report(bundle(events))
        self.assertEqual(report["feature_version_counts"], {"missing": 1})

    def test_missing_slice_bucketed_unknown(self):
        events = query(205)
        events[0].pop("query_slice", None)
        report = self.run_report(bundle(events))
        self.assertEqual(list(report["slice_breakdown"].keys()), ["unknown"])

    def test_empty_thresholds_default_to_zero(self):
        payload = bundle(query(206, lag=5, age=5, candidates=0))
        payload["thresholds"] = {}
        report = self.run_report(payload)
        self.assertEqual(report["affected_by_cause"]["index_lag"], 1)
        self.assertEqual(report["affected_by_cause"]["stale_feature"], 1)
        self.assertEqual(report["shortfall_queries"], 0)

    def test_worked_example_from_instruction(self):
        orphan = {"stage": "recall", "correlation": "req_000009",
                  "mono_ms": 9000, "duration_ms": 40, "query_slice": "head",
                  "sampled": True, "status": "ok", "candidate_count": 3,
                  "index_lag_ms": 99000}
        events = (query(1) + query(2, lag=50000, age=2000000, candidates=5)
                  + query(3, version="score-v6") + [orphan])
        report = self.run_report(bundle(events))
        self.assertEqual(report["total_queries"], 3)
        self.assertEqual(report["complete_traces"], 3)
        self.assertEqual(report["orphan_spans"], 1)
        self.assertEqual(report["affected_by_cause"],
                         {"index_lag": 1, "stale_feature": 1, "scoring_drift": 1})
        self.assertEqual(report["affected_any"], 2)
        self.assertEqual(report["unaffected_queries"], 1)
        self.assertEqual(report["shortfall_by_cause"],
                         {"index_lag": 1, "stale_feature": 1, "scoring_drift": 0})
        self.assertEqual(report["index_lag_p50_ms"], 100)
        self.assertEqual(report["index_lag_p95_ms"], 50000)
        self.assertEqual(report["feature_age_p95_ms"], 2000000)
        self.assertEqual(report["exemplars"]["scoring_drift"], ["tr-000003"])

    def test_large_bundle_overlap_arithmetic(self):
        events = []
        for n in range(300, 500):
            events += query(n, lag=50000 if n % 4 == 0 else 100,
                            age=2000000 if n % 5 == 0 else 1000,
                            version="score-v6" if n % 10 == 0 else "score-v7")
        report = self.run_report(bundle(events))
        self.assertEqual(report["total_queries"], 200)
        self.assertEqual(report["affected_by_cause"],
                         {"index_lag": 50, "stale_feature": 40, "scoring_drift": 20})
        self.assertEqual(report["affected_any"], 80)
        self.assertEqual(report["unaffected_queries"], 120)

    def test_duplicate_stage_does_not_fill_missing_stage(self):
        events = query(210, missing=("assembly",))
        events.append(dict(events[1]))
        report = self.run_report(bundle(events))
        self.assertEqual(report["complete_traces"], 0)
        self.assertEqual(report["stage_counts"]["recall"], 2)
        self.assertEqual(report["stage_counts"]["assembly"], 0)

    def test_clean_causes_have_empty_exemplars(self):
        report = self.run_report(bundle(query(211)))
        self.assertEqual(report["exemplars"],
                         {"index_lag": [], "stale_feature": [], "scoring_drift": []})

    def test_duration_percentile_rank_boundaries(self):
        events = []
        for n in range(220, 240):
            events += query(n, durations={"recall": n - 219})
        report = self.run_report(bundle(events))
        self.assertEqual(report["stage_duration_p50_ms"]["recall"], 10)
        self.assertEqual(report["stage_duration_p95_ms"]["recall"], 19)


if __name__ == "__main__":
    unittest.main()
