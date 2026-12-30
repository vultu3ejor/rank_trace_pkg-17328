# SPDX-License-Identifier: MIT
"""Mutation gate over the reference implementation.

Each mutant is one exact text replacement applied on top of the
reference patch in a scratch copy, then judged by the test class
that owns the behavior. A mutant is killed when its class fails.
The report records every verdict with no timing fields, so reruns
are byte identical.
"""

import json
import pathlib
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from _common import ENV, ROOT, apply_patch, fresh_copy

PKG = "environment/app/rank_trace_pkg"
CORR = "tests.test_outputs.CorrelationTests"
GAUGE = "tests.test_outputs.GaugeTests"
ATTR = "tests.test_outputs.AttributionTests"
EDGE = "tests.test_outputs.EdgeSemanticsTests"
SVC = "tests.test_service.TestServiceRoutes"
SUP = "tests.test_service.TestSupportModules"
ANTI = "tests.test_anti_cheat.TestAntiCheat"
EDGE2 = "tests.test_service.TestReportEdges"

# name, file, exact old text, replacement, test class
MUTANTS = [
    ("pad_width_5", f"{PKG}/context.py", "digits.zfill(6)", "digits.zfill(5)", CORR),
    ("pad_removed", f"{PKG}/context.py", '"tr-" + digits.zfill(6)', '"tr-" + digits', CORR),
    ("digit_scan_alpha", f"{PKG}/context.py", "char.isdigit()", "char.isalpha()", CORR),
    ("complete_counts_dropped", f"{PKG}/spans.py", "for event in live_events(events)}", "for event in events}", CORR),
    ("orphan_counts_one", f"{PKG}/spans.py", "orphan_spans += len(events)", "orphan_spans += 1", CORR),
    ("stage_count_double", f"{PKG}/spans.py", "counts[event[\"stage\"]] += 1", "counts[event[\"stage\"]] += 2", CORR),
    ("duration_counts_dropped", f"{PKG}/spans.py", "for event in live_events(events):\n            durations", "for event in events:\n            durations", EDGE2),
    ("percentile_floor", f"{PKG}/stats.py", "math.ceil(pct / 100.0", "math.floor(pct / 100.0", GAUGE),
    ("percentile_scale", f"{PKG}/stats.py", "pct / 100.0 * len(ordered)", "pct / 1000.0 * len(ordered)", GAUGE),
    ("gauge_boundary_ge", f"{PKG}/freshness.py", "as_int(event.get(field), 0) > limit", "as_int(event.get(field), 0) >= limit", GAUGE),
    ("gauge_queries_events", f"{PKG}/freshness.py", "\"queries\": len(violating_queries(bad))", "\"queries\": len(bad)", EDGE2),
    ("gauge_missing_999", f"{PKG}/freshness.py", "values = [as_int(event.get(field), 0)", "values = [as_int(event.get(field), 999)", EDGE),
    ("stale_cause_empty", f"{PKG}/attribution.py", "\"stale_feature\": violating_queries(stale_bad)", "\"stale_feature\": set()", ATTR),
    ("drift_cause_empty", f"{PKG}/attribution.py", "\"scoring_drift\": set(drift[\"query_ids\"])", "\"scoring_drift\": set()", ATTR),
    ("union_last_wins", f"{PKG}/attribution.py", "union |= causes.get(cause, set())", "union = set(causes.get(cause, set()))", ATTR),
    ("drift_equality", f"{PKG}/versions.py", "!= expected_version", "== expected_version", GAUGE),
    ("missing_label_unknown", f"{PKG}/versions.py", "MISSING = \"missing\"", "MISSING = \"unknown\"", GAUGE),
    ("version_counts_missing", f"{PKG}/versions.py", "label = version_label(event, field)", "label = MISSING", GAUGE),
    ("shortfall_boundary_le", f"{PKG}/shortfall.py", "as_int(event.get(\"candidate_count\"), 0) < min_candidates", "as_int(event.get(\"candidate_count\"), 0) <= min_candidates", EDGE2),
    ("ordering_zero", f"{PKG}/ordering.py", "return sum(1 for events in known.values()", "return 0 * sum(1 for events in known.values()", CORR),
    ("ordering_maxima", f"{PKG}/ordering.py", "if stage not in minima or mono < minima[stage]:", "if stage not in minima or mono > minima[stage]:", EDGE2),
    ("exemplar_limit_5", f"{PKG}/exemplars.py", "EXEMPLAR_LIMIT = 3", "EXEMPLAR_LIMIT = 5", ATTR),
    ("exemplar_reverse", f"{PKG}/exemplars.py", "sorted(query_ids)[:limit]", "sorted(query_ids, reverse=True)[:limit]", ATTR),
    ("slice_affected_skipped", f"{PKG}/slices.py", "bucket[\"affected_any\"] += 1", "bucket[\"affected_any\"] += 0", ATTR),
    ("slice_queries_double", f"{PKG}/slices.py", "bucket[\"queries\"] += 1", "bucket[\"queries\"] += 2", ATTR),
    ("report_orphans_zero", f"{PKG}/report.py", "\"orphan_spans\": orphan_spans", "\"orphan_spans\": 0", CORR),
    ("report_stage_counts_empty", f"{PKG}/report.py", "\"stage_counts\": stage_counts(known)", "\"stage_counts\": {}", CORR),
    ("report_drift_zero", f"{PKG}/report.py", "\"drift_events\": drift[\"drift_events\"]", "\"drift_events\": 0", GAUGE),
    ("report_unexplained_zero", f"{PKG}/report.py", "\"shortfall_unexplained\": shortfall[\"shortfall_unexplained\"]", "\"shortfall_unexplained\": 0", ATTR),
    ("ratio_round_2", f"{PKG}/metrics.py", "round(numerator / denominator, 6)", "round(numerator / denominator, 2)", EDGE2),
    ("threshold_age_default", f"{PKG}/thresholds.py", "feature_age_ms=as_int(raw.get(\"feature_age_ms\"), 0)", "feature_age_ms=as_int(raw.get(\"feature_age_ms\"), 900000)", EDGE),
    ("ingestion_status_dropped", f"{PKG}/ingestion.py", "row[\"status\"] = as_text(event.get(\"status\"), \"ok\")", "row[\"status\"] = as_text(event.get(\"status\"), \"dropped\")", EDGE2),
    ("health_always_degraded", f"{PKG}/health.py", "\"status\": \"ok\" if infra[\"ok\"] else \"degraded\"", "\"status\": \"degraded\"", SVC),
    ("config_live_flag", f"{PKG}/config.py", "source.get(\"REQUIRE_LIVE_INFRA\", \"0\")) == \"1\"", "source.get(\"REQUIRE_LIVE_INFRA\", \"0\")) == \"yes\"", SUP),
    ("serialization_nan_kept", f"{PKG}/serialization.py", "return value if math.isfinite(value) else None", "return value", SUP),
    ("validation_object_open", f"{PKG}/validation.py", "raise BundleError(\"bundle must be a JSON object\")", "return payload", SUP),
    ("service_missing_200", "environment/app/service.py", "return 404, {\"status\": \"missing\"", "return 200, {\"status\": \"missing\"", SVC),
    ("db_probe_select_2", f"{PKG}/db_store.py", "cur.execute(\"SELECT 1\")", "cur.execute(\"SELECT 2\")", ANTI),
    ("cache_sadd_removed", f"{PKG}/cache_store.py", "client.sadd(INDEX_KEY, report_key)", "client.srem(INDEX_KEY, report_key)", ANTI),
    ("http_not_threading", f"{PKG}/http_api.py", "return ThreadingHTTPServer((host, port)", "return HTTPServer((host, port)", ANTI),
]


def run_one(mutant):
    name, filename, old, new, target = mutant
    tmp, work = fresh_copy()
    try:
        if apply_patch(work, "solution/reference.patch").returncode != 0:
            return {"mutant": name, "status": "error",
                    "detail": "reference patch failed"}
        path = work / filename
        text = path.read_text(encoding="utf-8")
        if old not in text:
            return {"mutant": name, "status": "error",
                    "detail": "pattern not found"}
        path.write_text(text.replace(old, new, 1), encoding="utf-8")
        env = dict(ENV, HARBOR_APP_DIR=str(work / "environment" / "app"))
        for key in ("PGHOST", "REQUIRE_LIVE_INFRA", "REDIS_HOST"):
            env.pop(key, None)
        proc = subprocess.run(
            [sys.executable, "-B", "-m", "unittest", target],
            cwd=work, capture_output=True, text=True, env=env,
            timeout=180)
        return {"mutant": name, "file": filename,
                "status": "killed" if proc.returncode != 0
                else "survived",
                "test_target": target, "test_exit": proc.returncode}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(run_one, MUTANTS))
    killed = sum(1 for r in results if r["status"] == "killed")
    total = len(results)
    report = {"total_mutants": total, "killed": killed,
              "survived": total - killed,
              "kill_rate_pct": round(100.0 * killed / total, 2)
              if total else 0,
              "mutants": results}
    (ROOT / "qa_artifacts" / "mutation_report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"mutants total={total} killed={killed} "
          f"kill_rate_pct={report['kill_rate_pct']}")
    for row in results:
        if row["status"] != "killed":
            print("NOT KILLED:", row)
    return 0 if total >= 30 and report["kill_rate_pct"] >= 95 else 1


if __name__ == "__main__":
    raise SystemExit(main())
