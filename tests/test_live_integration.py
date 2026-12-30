# SPDX-License-Identifier: MIT
"""Live integration checks against real Postgres, Redis, and HTTP.

These tests run when REQUIRE_LIVE_INFRA=1 or PGHOST is set, which
is the case inside the compose verify service. They talk to
Postgres with pg8000, to Redis with redis-py, and to the api
service with urllib, independently of the application stores, then
cross check that HTTP actions landed as database rows and cache
keys with the exact report values from the worked example.
"""

import json
import os
import unittest
import urllib.error
import urllib.request
import uuid

LIVE = os.environ.get("REQUIRE_LIVE_INFRA") == "1" or bool(
    os.environ.get("PGHOST"))
API_BASE = os.environ.get("API_BASE_URL",
                          "http://api:8080").rstrip("/")


def suffix():
    return uuid.uuid4().hex[:12]


def http_json(method, path, body=None):
    data = None
    headers = {"Content-Type": "application/json"}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        API_BASE + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, json.loads(
                response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8")
        return exc.code, json.loads(raw) if raw else {}


def pg_connect():
    import pg8000.dbapi
    return pg8000.dbapi.connect(
        user=os.environ.get("PGUSER", "rank_trace"),
        host=os.environ["PGHOST"],
        database=os.environ.get("PGDATABASE", "rank_trace"),
        port=int(os.environ.get("PGPORT", "5432")),
        password=os.environ.get("PGPASSWORD", "rank_trace"),
        timeout=5,
    )


def pg_query(sql, params=()):
    conn = pg_connect()
    cursor = None
    try:
        cursor = conn.cursor()
        cursor.execute(sql, params)
        # pg8000 fetchall returns a tuple of tuples. Normalize to a
        # list of tuples so assertions compare one stable shape.
        return [tuple(row) for row in cursor.fetchall()]
    finally:
        if cursor is not None:
            cursor.close()
        conn.close()


def redis_client():
    import redis
    return redis.Redis(
        host=os.environ["REDIS_HOST"],
        port=int(os.environ.get("REDIS_PORT", "6379")),
        decode_responses=True,
        socket_connect_timeout=3,
        socket_timeout=3,
    )


def worked_bundle():
    stages = ("gateway", "recall", "feature", "scoring", "assembly")
    formats = {"gateway": "tr-%06d", "recall": "req_%06d",
               "feature": "%06d-feature", "scoring": "score:%06d",
               "assembly": "asm-%06d"}
    specs = [(1, 100, 1000, "score-v7", 50),
             (2, 50000, 2000000, "score-v7", 5),
             (3, 100, 1000, "score-v6", 50)]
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


@unittest.skipUnless(LIVE, "live infra not configured")
class TestLiveIntegration(unittest.TestCase):
    def test_health_reports_live_dependencies(self):
        code, body = http_json("GET", "/health")
        self.assertEqual(code, 200)
        self.assertEqual(body["status"], "ok")
        self.assertTrue(body["postgres"]["configured"])
        self.assertTrue(body["postgres"]["ok"])
        self.assertTrue(body["redis"]["configured"])
        self.assertTrue(body["redis"]["ok"])

    def test_postgres_schema_present(self):
        rows = pg_query(
            "SELECT table_name FROM information_schema.tables"
            " WHERE table_schema = 'public'")
        tables = {row[0] for row in rows}
        for expected in ("trace_reports", "trace_events",
                         "cause_counts", "slice_counts"):
            self.assertIn(expected, tables)
        self.assertEqual(pg_query("SELECT 1"), [(1,)])

    def test_report_lands_in_postgres_and_redis(self):
        key = f"live-{suffix()}"
        client = redis_client()
        try:
            before = client.info("stats")["total_commands_processed"]
            code, body = http_json(
                "POST", "/api/v1/report",
                {"report_key": key, "bundle": worked_bundle()})
            self.assertEqual(code, 200)
            report = body["report"]
            self.assertEqual(report["total_queries"], 3)
            self.assertEqual(report["complete_traces"], 3)
            self.assertEqual(report["orphan_spans"], 1)
            self.assertEqual(report["trace_completeness"], 1.0)
            self.assertEqual(
                report["affected_by_cause"],
                {"index_lag": 1, "stale_feature": 1,
                 "scoring_drift": 1})
            self.assertEqual(report["affected_any"], 2)
            self.assertEqual(report["shortfall_queries"], 1)
            self.assertEqual(report["index_lag_p50_ms"], 100)
            self.assertEqual(report["index_lag_p95_ms"], 50000)
            self.assertEqual(report["feature_age_p95_ms"], 2000000)
            self.assertEqual(report["exemplars"]["index_lag"],
                             ["tr-000002"])
            self.assertTrue(body["storage"]["persisted"])
            self.assertEqual(body["storage"]["cache_backend"],
                             "redis")
            rows = pg_query(
                "SELECT total_queries, complete_traces, orphan_spans,"
                " affected_any FROM trace_reports"
                " WHERE report_key = %s", (key,))
            self.assertEqual(rows, [(3, 3, 1, 2)])
            events = pg_query(
                "SELECT count(*) FROM trace_events"
                " WHERE report_key = %s", (key,))
            self.assertEqual(events[0][0], 16)
            causes = pg_query(
                "SELECT cause, affected FROM cause_counts"
                " WHERE report_key = %s ORDER BY cause", (key,))
            self.assertEqual(
                causes,
                [("index_lag", 1), ("scoring_drift", 1),
                 ("stale_feature", 1)])
            slices = pg_query(
                "SELECT slice_name, queries, affected_any"
                " FROM slice_counts WHERE report_key = %s", (key,))
            self.assertEqual(slices, [("head", 3, 2)])
            cache_key = f"rank_trace:report:{key}"
            self.assertTrue(client.exists(cache_key))
            self.assertGreater(client.ttl(cache_key), 0)
            cached = json.loads(client.get(cache_key))
            self.assertEqual(cached["affected_any"], 2)
            self.assertIn(key, client.smembers(
                "rank_trace:report_keys"))
            after = client.info("stats")["total_commands_processed"]
            self.assertGreater(after, before)
        finally:
            client.close()

    def test_fetch_roundtrip_and_metrics(self):
        key = f"live-fetch-{suffix()}"
        code, _ = http_json("POST", "/api/v1/report",
                            {"report_key": key,
                             "bundle": worked_bundle()})
        self.assertEqual(code, 200)
        code, fetched = http_json("GET", f"/api/v1/report/{key}")
        self.assertEqual(code, 200)
        self.assertEqual(fetched["report"]["total_queries"], 3)
        self.assertEqual(fetched["report"]["unaffected_queries"], 1)
        code, metrics = http_json("GET", "/api/v1/metrics")
        self.assertEqual(code, 200)
        self.assertTrue(metrics["inventory"]["db"]["configured"])
        self.assertIn(key, metrics["inventory"]["cache_keys"])
        code, _ = http_json("GET", f"/api/v1/report/missing-{key}")
        self.assertEqual(code, 404)

    def test_resubmit_replaces_rows(self):
        key = f"live-replace-{suffix()}"
        http_json("POST", "/api/v1/report",
                  {"report_key": key, "bundle": worked_bundle()})
        code, body = http_json(
            "POST", "/api/v1/report",
            {"report_key": key,
             "bundle": {"expected_scoring_version": "score-v7",
                        "thresholds": {"feature_age_ms": 900000,
                                       "index_lag_ms": 10000,
                                       "min_candidates": 25},
                        "events": []}})
        self.assertEqual(code, 200)
        self.assertEqual(body["report"]["total_queries"], 0)
        rows = pg_query(
            "SELECT total_queries FROM trace_reports"
            " WHERE report_key = %s", (key,))
        self.assertEqual(rows, [(0,)])
        events = pg_query(
            "SELECT count(*) FROM trace_events"
            " WHERE report_key = %s", (key,))
        self.assertEqual(events, [(0,)])


if __name__ == "__main__":
    unittest.main()
