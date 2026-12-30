# SPDX-License-Identifier: MIT
"""Service level checks: HTTP routing, cache, config, wiring.

These run offline. Postgres and Redis are unconfigured here, so the
database store reports skipped writes and the cache uses its memory
fallback. Live behavior against real servers is graded separately
in test_live_integration.py inside the compose verify service.
"""

import json
import os
import pathlib
import sys
import threading
import unittest
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
APP_DIR = pathlib.Path(os.environ.get("HARBOR_APP_DIR")
                       or ROOT / "environment" / "app")
sys.path.insert(0, str(APP_DIR))

import main as entry
import service
from rank_trace_pkg.cache_store import RedisCache
from rank_trace_pkg.config import settings_from_env
from rank_trace_pkg.http_api import build_server
from rank_trace_pkg.serialization import (canonical_json,
                                          parse_json_body)
from rank_trace_pkg.validation import BundleError, validate_bundle


def worked_bundle():
    stages = ("gateway", "recall", "feature", "scoring", "assembly")
    formats = {"gateway": "tr-%06d", "recall": "req_%06d",
               "feature": "%06d-feature", "scoring": "score:%06d",
               "assembly": "asm-%06d"}
    specs = [
        (1, 100, 1000, "score-v7", 50),
        (2, 50000, 2000000, "score-v7", 5),
        (3, 100, 1000, "score-v6", 50),
    ]
    events = []
    for number, lag, age, version, candidates in specs:
        for step, stage in enumerate(stages):
            row = {"stage": stage,
                   "correlation": formats[stage] % number,
                   "mono_ms": number * 1000 + step * 10,
                   "duration_ms": 10 + step, "query_slice": "head",
                   "sampled": True, "status": "ok"}
            if stage == "recall":
                row["candidate_count"] = candidates
                row["index_lag_ms"] = lag
            if stage == "feature":
                row["feature_age_ms"] = age
                row["feature_version"] = "feat-v12"
            if stage == "scoring":
                row["scoring_version"] = version
            if stage == "assembly":
                row["result_count"] = 20
            events.append(row)
    events.append({"stage": "recall", "correlation": "req_000009",
                   "mono_ms": 9000, "duration_ms": 12,
                   "query_slice": "tail", "status": "ok",
                   "candidate_count": 3, "index_lag_ms": 99000})
    return {"expected_scoring_version": "score-v7",
            "thresholds": {"feature_age_ms": 900000,
                           "index_lag_ms": 10000,
                           "min_candidates": 25},
            "events": events}


class TestServiceRoutes(unittest.TestCase):
    def setUp(self):
        self.app = service.build_application(
            settings=settings_from_env({}))

    def test_health_offline_reports_unconfigured(self):
        code, body = self.app.handle("GET", "/health")
        self.assertEqual(code, 200)
        self.assertEqual(body["status"], "ok")
        self.assertFalse(body["postgres"]["configured"])
        self.assertFalse(body["redis"]["configured"])
        self.assertIn("rank_trace_pkg.report", body["modules"])

    def test_submit_and_fetch_report_roundtrip(self):
        code, body = self.app.handle(
            "POST", "/api/v1/report",
            {"report_key": "svc-1", "bundle": worked_bundle()})
        self.assertEqual(code, 200)
        report = body["report"]
        self.assertEqual(report["total_queries"], 3)
        self.assertEqual(report["complete_traces"], 3)
        self.assertEqual(report["orphan_spans"], 1)
        self.assertEqual(report["affected_by_cause"],
                         {"index_lag": 1, "stale_feature": 1,
                          "scoring_drift": 1})
        self.assertEqual(report["affected_any"], 2)
        self.assertEqual(report["exemplars"]["index_lag"],
                         ["tr-000002"])
        self.assertEqual(body["storage"]["cache_backend"], "memory")
        code, fetched = self.app.handle("GET", "/api/v1/report/svc-1")
        self.assertEqual(code, 200)
        self.assertEqual(fetched["source"], "cache")
        self.assertEqual(fetched["report"]["shortfall_queries"], 1)

    def test_fetch_missing_report_is_404(self):
        code, body = self.app.handle("GET", "/api/v1/report/nope")
        self.assertEqual(code, 404)
        self.assertEqual(body["status"], "missing")

    def test_submit_rejects_bad_key_and_bundle(self):
        code, _ = self.app.handle("POST", "/api/v1/report",
                                  {"bundle": worked_bundle()})
        self.assertEqual(code, 422)
        code, _ = self.app.handle(
            "POST", "/api/v1/report",
            {"report_key": "x", "bundle": {"events": "no"}})
        self.assertEqual(code, 422)

    def test_metrics_route_lists_modules(self):
        code, body = self.app.handle("GET", "/api/v1/metrics")
        self.assertEqual(code, 200)
        self.assertGreaterEqual(body["modules"]["module_count"], 14)
        self.assertFalse(body["inventory"]["db"]["configured"])

    def test_unknown_route_is_404(self):
        code, _ = self.app.handle("GET", "/api/v1/unknown")
        self.assertEqual(code, 404)

    def test_delete_forgets_cached_report(self):
        self.app.handle("POST", "/api/v1/report",
                        {"report_key": "svc-del",
                         "bundle": worked_bundle()})
        code, _ = self.app.handle("DELETE", "/api/v1/report/svc-del")
        self.assertEqual(code, 200)
        code, _ = self.app.handle("GET", "/api/v1/report/svc-del")
        self.assertEqual(code, 404)


class TestSupportModules(unittest.TestCase):
    def test_config_reads_live_env(self):
        settings = settings_from_env({
            "PGHOST": "db", "PGPORT": "5433", "REDIS_HOST": "cache",
            "REQUIRE_LIVE_INFRA": "1", "API_PORT": "18080"})
        self.assertTrue(settings.pg_configured)
        self.assertTrue(settings.redis_configured)
        self.assertTrue(settings.require_live_infra)
        self.assertEqual(settings.pg_port, 5433)
        self.assertEqual(settings.api_port, 18080)

    def test_cache_memory_ttl_and_index(self):
        cache = RedisCache(settings_from_env({}))
        result = cache.remember_report("k1", "{}", "{}")
        self.assertEqual(result["backend"], "memory")
        self.assertEqual(cache.lookup_report("k1"), "{}")
        self.assertGreater(cache.ttl("rank_trace:report:k1"), 0)
        self.assertEqual(cache.report_keys(), ["k1"])
        cache.forget_report("k1")
        self.assertIsNone(cache.lookup_report("k1"))
        self.assertEqual(cache.report_keys(), [])

    def test_serialization_roundtrip_and_nan(self):
        text = canonical_json({"b": float("nan"), "a": [1, 2]})
        self.assertEqual(json.loads(text), {"a": [1, 2], "b": None})
        self.assertEqual(parse_json_body(b""), {})
        with self.assertRaises(ValueError):
            parse_json_body(b"[1, 2]")

    def test_validation_rejects_non_object(self):
        with self.assertRaises(BundleError):
            validate_bundle([1, 2, 3])
        with self.assertRaises(BundleError):
            validate_bundle({"events": [42]})

    def test_selfcheck_exercises_wiring(self):
        result = entry.selfcheck()
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["total_queries"], 620)
        self.assertGreaterEqual(len(result["modules"]), 14)
        self.assertIn("rank_trace_pkg.db_store", result["modules"])
        self.assertIn("rank_trace_pkg.cache_store",
                      result["modules"])

    def test_real_http_server_roundtrip(self):
        app = service.build_application(
            settings=settings_from_env({}))
        server = build_server(port=0, host="127.0.0.1", app=app)
        thread = threading.Thread(target=server.serve_forever,
                                  daemon=True)
        thread.start()
        try:
            port = server.server_address[1]
            with urllib.request.urlopen(
                    f"http://127.0.0.1:{port}/health",
                    timeout=5) as response:
                body = json.loads(response.read().decode("utf-8"))
            self.assertEqual(body["status"], "ok")
            request = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/v1/report",
                data=json.dumps(
                    {"report_key": "http-1",
                     "bundle": worked_bundle()}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST")
            with urllib.request.urlopen(request, timeout=5) as resp:
                posted = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(posted["report"]["total_queries"], 3)
            self.assertEqual(posted["report"]["affected_any"], 2)
        finally:
            server.shutdown()
            server.server_close()


class TestReportEdges(unittest.TestCase):
    """Boundary semantics pinned directly on build_report."""

    def report(self, events, **kw):
        from rank_trace_pkg import build_report
        bundle = {"expected_scoring_version": "score-v7",
                  "thresholds": {"feature_age_ms": 900000,
                                 "index_lag_ms": 10000,
                                 "min_candidates": 25},
                  "events": events}
        bundle.update(kw)
        return build_report(bundle)

    def trace(self, n, **over):
        stages = ("gateway", "recall", "feature", "scoring",
                  "assembly")
        rows = []
        for step, stage in enumerate(stages):
            row = {"stage": stage, "correlation": f"tr-{n:06d}",
                   "mono_ms": n * 1000 + step * 10,
                   "duration_ms": 10, "query_slice": "head",
                   "status": "ok"}
            if stage == "recall":
                row.update(candidate_count=50, index_lag_ms=100)
            if stage == "feature":
                row.update(feature_age_ms=1000,
                           feature_version="feat-v12")
            if stage == "scoring":
                row["scoring_version"] = "score-v7"
            row.update(over.get(stage, {}))
            rows.append(row)
        return rows

    def test_dropped_duration_excluded_from_percentiles(self):
        events = self.trace(1)
        events.append({"stage": "recall", "correlation": "tr-000001",
                       "mono_ms": 1050, "duration_ms": 9999,
                       "query_slice": "head", "status": "dropped",
                       "candidate_count": 50, "index_lag_ms": 100})
        report = self.report(events)
        self.assertEqual(report["stage_duration_p95_ms"]["recall"],
                         10)
        self.assertEqual(report["stage_counts"]["recall"], 2)

    def test_duplicate_stale_spans_one_query(self):
        events = self.trace(
            1, feature={"feature_age_ms": 2000000})
        events.append({"stage": "feature",
                       "correlation": "tr-000001", "mono_ms": 1090,
                       "duration_ms": 10, "query_slice": "head",
                       "status": "ok", "feature_age_ms": 3000000,
                       "feature_version": "feat-v11"})
        report = self.report(events)
        self.assertEqual(report["freshness_violations"], 2)
        self.assertEqual(report["stale_queries"], 1)

    def test_shortfall_equality_is_healthy(self):
        events = self.trace(1, recall={"candidate_count": 25})
        report = self.report(events)
        self.assertEqual(report["shortfall_queries"], 0)

    def test_ordering_uses_earliest_span_per_stage(self):
        events = self.trace(1)
        events.append({"stage": "gateway",
                       "correlation": "tr-000001", "mono_ms": 5000,
                       "duration_ms": 10, "query_slice": "head",
                       "status": "ok"})
        report = self.report(events)
        self.assertEqual(report["out_of_order_traces"], 0)

    def test_completeness_six_decimal_rounding(self):
        events = self.trace(1) + self.trace(2, assembly={
            "status": "dropped"}) + self.trace(3, assembly={
            "status": "dropped"})
        report = self.report(events)
        self.assertEqual(report["trace_completeness"], 0.333333)

    def test_missing_status_counts_as_live(self):
        events = self.trace(1)
        for row in events:
            del row["status"]
        report = self.report(events)
        self.assertEqual(report["complete_traces"], 1)


if __name__ == "__main__":
    unittest.main()
