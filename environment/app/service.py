# SPDX-License-Identifier: MIT
"""Composition root and command line for the trace service.

build_application wires settings, the Postgres store, the Redis
cache, and the persistence facade into one application object whose
handle method serves every HTTP route. The CLI keeps the original
file in, report out shape. Serving injects this same application
into the HTTP server, so HTTP behavior and CLI behavior share the
report pipeline exactly, including after a solution patch lands.
"""

import argparse
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from rank_trace_pkg import build_report
from rank_trace_pkg.cache_store import RedisCache
from rank_trace_pkg.config import describe_settings, settings_from_env
from rank_trace_pkg.db_store import PgStore
from rank_trace_pkg.health import (health_payload,
                                   health_status_code, probe_infra)
from rank_trace_pkg.metrics import headline, summarize_report
from rank_trace_pkg.persistence import ReportStore
from rank_trace_pkg.serialization import pretty_json
from rank_trace_pkg.thresholds import (describe_thresholds,
                                       parse_thresholds)
from rank_trace_pkg.validation import BundleError, validate_report_key

MODULE_NAMES = [
    "rank_trace_pkg", "rank_trace_pkg.attribution",
    "rank_trace_pkg.cache_store", "rank_trace_pkg.config",
    "rank_trace_pkg.context", "rank_trace_pkg.db_store",
    "rank_trace_pkg.exemplars", "rank_trace_pkg.freshness",
    "rank_trace_pkg.health", "rank_trace_pkg.http_api",
    "rank_trace_pkg.ingestion", "rank_trace_pkg.metrics",
    "rank_trace_pkg.ordering", "rank_trace_pkg.persistence",
    "rank_trace_pkg.report", "rank_trace_pkg.serialization",
    "rank_trace_pkg.shortfall", "rank_trace_pkg.slices",
    "rank_trace_pkg.spans", "rank_trace_pkg.stats",
    "rank_trace_pkg.thresholds", "rank_trace_pkg.validation",
    "rank_trace_pkg.versions", "seed", "service", "main",
]


def module_inventory():
    return {"modules": list(MODULE_NAMES),
            "module_count": len(MODULE_NAMES)}


class Application:
    """Route handler over the report pipeline and stores."""

    def __init__(self, settings=None):
        self.settings = settings or settings_from_env()
        self.db = PgStore(self.settings)
        self.cache = RedisCache(self.settings)
        self.store = ReportStore(self.db, self.cache)

    def health(self):
        infra = probe_infra(self.settings, self.db, self.cache)
        payload = health_payload(infra, modules=MODULE_NAMES)
        payload["settings"] = describe_settings(self.settings)
        return health_status_code(infra), payload

    def submit_report(self, body):
        try:
            report_key = validate_report_key(body.get("report_key"))
            bundle = body.get("bundle", body)
            report = build_report(bundle)
        except BundleError as exc:
            return 422, {"status": "rejected", "reason": str(exc)}
        stored = self.store.store(report_key, bundle, report)
        return 200, {
            "status": "stored",
            "report_key": report_key,
            "summary": summarize_report(report),
            "thresholds": describe_thresholds(
                parse_thresholds(bundle)),
            "storage": stored,
            "report": report,
        }

    def fetch_report(self, report_key):
        try:
            key = validate_report_key(report_key)
        except BundleError as exc:
            return 422, {"status": "rejected", "reason": str(exc)}
        found = self.store.fetch(key)
        if found is None:
            return 404, {"status": "missing", "report_key": key}
        return 200, found

    def handle(self, method, path, body=None, headers=None):
        body = body or {}
        if method == "GET" and path == "/health":
            return self.health()
        if method == "POST" and path == "/api/v1/report":
            return self.submit_report(body)
        if method == "GET" and path.startswith("/api/v1/report/"):
            return self.fetch_report(path.rsplit("/", 1)[-1])
        if method == "DELETE" and path.startswith("/api/v1/report/"):
            key = path.rsplit("/", 1)[-1]
            return 200, {"status": "forgotten", "report_key": key,
                         "cache": self.store.forget(key)}
        if method == "GET" and path == "/api/v1/metrics":
            return 200, {"status": "ok",
                         "inventory": self.store.inventory(),
                         "modules": module_inventory()}
        return 404, {"status": "not_found", "path": path}


def build_application(settings=None):
    return Application(settings=settings)


def run_cli(argv=None):
    parser = argparse.ArgumentParser(
        description="ranking trace observability report")
    parser.add_argument("--input", default="data/seed_events.json")
    parser.add_argument("--output", default="output/report.json")
    args = parser.parse_args(argv)
    payload = json.loads(
        pathlib.Path(args.input).read_text(encoding="utf-8"))
    report = build_report(payload)
    out = pathlib.Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(pretty_json(report), encoding="utf-8")
    print(headline(report))
    return 0


if __name__ == "__main__":
    sys.exit(run_cli())
