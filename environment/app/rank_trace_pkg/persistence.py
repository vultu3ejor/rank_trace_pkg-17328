# SPDX-License-Identifier: MIT
"""Report persistence facade over Postgres and Redis.

Storing a report writes durable rows first, then caches the payload
and summary for fast reads. Reads check the cache, then fall back
to Postgres and refill the cache. Event rows carry the canonical
trace id so operators can join stored spans back to report causes
without re-deriving correlation formats at query time.
"""

import json

from .context import canonical_id
from .metrics import summarize_report
from .serialization import canonical_json
from .spans import STAGES
from .validation import as_int, as_text


def event_rows(payload):
    """Flatten bundle events into storable span rows."""
    rows = []
    for event in payload.get("events", []):
        stage = as_text(event.get("stage"))
        if stage not in STAGES:
            continue
        rows.append({
            "trace_id": canonical_id(event.get("correlation", "")),
            "stage": stage,
            "mono_ms": as_int(event.get("mono_ms"), 0),
            "duration_ms": as_int(event.get("duration_ms"), 0),
            "query_slice": as_text(event.get("query_slice"),
                                   "unknown"),
            "status": as_text(event.get("status"), "ok"),
        })
    return rows


class ReportStore:
    """Coordinates the database store and the cache store."""

    def __init__(self, db, cache):
        self.db = db
        self.cache = cache

    def store(self, report_key, payload, report):
        rows = event_rows(payload)
        db_result = self.db.store_report(report_key, report, rows)
        cache_result = self.cache.remember_report(
            report_key, canonical_json(report),
            canonical_json(summarize_report(report)))
        return {
            "report_key": report_key,
            "persisted": bool(db_result.get("persisted")),
            "events_stored": db_result.get("events", len(rows)),
            "cached": bool(cache_result.get("cached")),
            "cache_backend": cache_result.get("backend"),
            "cache_key": cache_result.get("key"),
        }

    def fetch(self, report_key):
        cached = self.cache.lookup_report(report_key)
        if cached:
            return {"report_key": report_key, "source": "cache",
                    "report": json.loads(cached)}
        stored = self.db.fetch_report(report_key)
        if stored is None:
            return None
        report = stored if isinstance(stored, dict) else json.loads(
            stored)
        self.cache.remember_report(
            report_key, canonical_json(report),
            canonical_json(summarize_report(report)))
        return {"report_key": report_key, "source": "postgres",
                "report": report}

    def forget(self, report_key):
        return self.cache.forget_report(report_key)

    def inventory(self):
        return {
            "db": self.db.counts(),
            "cache_keys": self.cache.report_keys(),
            "tables": self.db.table_names(),
        }
