# SPDX-License-Identifier: MIT
"""Process entry point for the ranking trace service.

Modes:
  python3 main.py             seeded report plus wiring summary
  python3 main.py --serve     HTTP on API_HOST and API_PORT
  python3 main.py --health    one health payload, then exit
  python3 main.py --selfcheck exercise every wired module once

The entry point imports every business module, assembles the
application through service.build_application, and injects that
application into the HTTP server. Serving therefore runs the same
code path as a report run, never a parallel implementation.
"""

import argparse
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import rank_trace_pkg
import seed
import service
from rank_trace_pkg import attribution, cache_store, config, context
from rank_trace_pkg import db_store, exemplars, freshness, health
from rank_trace_pkg import http_api, ingestion, metrics, ordering
from rank_trace_pkg import persistence, report, serialization
from rank_trace_pkg import shortfall, slices, spans, stats
from rank_trace_pkg import thresholds, validation, versions
from rank_trace_pkg.config import describe_settings, settings_from_env
from rank_trace_pkg.health import probe_infra
from rank_trace_pkg.http_api import serve
from rank_trace_pkg.serialization import canonical_json
from service import build_application, module_inventory

WIRED_MODULES = (
    attribution, cache_store, config, context, db_store, exemplars,
    freshness, health, http_api, ingestion, metrics, ordering,
    persistence, report, serialization, shortfall, slices, spans,
    stats, thresholds, validation, versions, seed, service,
)


def wired_module_names():
    return [module.__name__ for module in WIRED_MODULES]


def selfcheck():
    """Run one seeded bundle through every module surface."""
    settings = settings_from_env()
    bundle = seed.build_seed()
    validation.validate_bundle(bundle)
    limits = thresholds.parse_thresholds(bundle)
    thresholds.describe_thresholds(limits)
    events = ingestion.normalize_events(bundle["events"])
    ingestion.stage_histogram(bundle["events"])
    known, orphans = spans.split_known(spans.group_traces(events))
    spans.stage_counts(known)
    durations = spans.stage_durations(known)
    stats.percentile_map(durations, 95)
    stats.summarize([1, 2, 3, 4])
    context.is_canonical(context.canonical_id("req_000123"))
    context.describe_context()
    feature = spans.events_of_stage(known, "feature")
    freshness.gauge_summary(feature, "feature_age_ms",
                            limits.feature_age_ms)
    scoring = spans.events_of_stage(known, "scoring")
    versions.version_counts(scoring, "scoring_version")
    versions.drift_summary(scoring, limits.expected_scoring_version)
    causes = attribution.attribute(known, limits)
    attribution.cause_counts(causes)
    affected = attribution.affected_union(causes)
    short = shortfall.shortfall_summary(known, limits, causes,
                                        affected)
    ordering.out_of_order_traces(known)
    exemplars.exemplar_map(causes)
    slices.slice_breakdown(known, causes, affected, short["ids"])
    built = report.build_report(bundle)
    metrics.summarize_report(built)
    metrics.headline(built)
    serialization.parse_json_body(
        serialization.encode_json_body({"ok": True}))
    app = build_application(settings=settings)
    code, payload = app.handle("POST", "/api/v1/report", {
        "report_key": "selfcheck", "bundle": bundle})
    app.handle("GET", "/api/v1/report/selfcheck")
    app.handle("GET", "/api/v1/metrics")
    infra = probe_infra(settings, app.db, app.cache)
    health.health_payload(infra)
    health.health_status_code(infra)
    persistence.event_rows(bundle)
    server = http_api.build_server(port=0, host="127.0.0.1", app=app)
    server.server_close()
    return {
        "status": "ok" if code == 200 else "degraded",
        "version": rank_trace_pkg.package_version(),
        "orphan_spans": orphans,
        "total_queries": built["total_queries"],
        "complete_traces": built["complete_traces"],
        "affected_any": built["affected_any"],
        "modules": wired_module_names(),
        "inventory": module_inventory(),
        "settings": describe_settings(settings),
        "infra_ok": infra["ok"],
        "storage": payload.get("storage", {}),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(prog="main")
    parser.add_argument("--serve", action="store_true",
                        help="serve HTTP instead of a seeded report")
    parser.add_argument("--health", action="store_true",
                        help="print one health payload and exit")
    parser.add_argument("--selfcheck", action="store_true",
                        help="exercise every wired module once")
    args = parser.parse_args(argv)
    settings = settings_from_env()
    if args.selfcheck:
        print(canonical_json(selfcheck()))
        return 0
    if args.health:
        app = build_application(settings=settings)
        code, payload = app.handle("GET", "/health")
        payload["inventory"] = module_inventory()
        print(canonical_json(payload))
        return 0 if code == 200 else 1
    if args.serve:
        app = build_application(settings=settings)
        print(f"listening on {settings.api_host}:{settings.api_port}",
              flush=True)
        serve(port=settings.api_port, host=settings.api_host, app=app)
        return 0
    result = selfcheck()
    print(canonical_json(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
