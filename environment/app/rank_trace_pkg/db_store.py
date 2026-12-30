# SPDX-License-Identifier: MIT
"""Postgres persistence through the pg8000 DBAPI driver.

When PGHOST is set every method opens a real TCP connection with
pg8000.dbapi, runs parameterized SQL, commits writes, and closes
cursor and connection in a finally block. When PGHOST is unset the
store reports itself unconfigured and writes return a skipped
marker so offline unit runs stay offline. There is no local stand
in database and no hand rolled wire protocol anywhere.
"""

try:
    import pg8000.dbapi
except ImportError:  # driver installed by the container image
    pg8000 = None

from .serialization import canonical_json, sanitize_for_json

TABLES = ("trace_reports", "trace_events", "cause_counts",
          "slice_counts")


class PgStore:
    """Durable rows for reports, spans, causes, and slices."""

    def __init__(self, settings):
        self.settings = settings

    @property
    def configured(self):
        return self.settings.pg_configured

    def _connect(self):
        if pg8000 is None:
            raise RuntimeError("pg8000 driver is not installed")
        return pg8000.dbapi.connect(
            user=self.settings.pg_user,
            host=self.settings.pg_host,
            database=self.settings.pg_database,
            port=self.settings.pg_port,
            password=self.settings.pg_password,
            timeout=5,
        )

    def _run(self, work, write=True):
        """Run work(cursor) on a fresh connection, always closing."""
        conn = self._connect()
        cursor = None
        try:
            cursor = conn.cursor()
            result = work(cursor)
            if write:
                conn.commit()
            return result
        finally:
            if cursor is not None:
                cursor.close()
            conn.close()

    def probe(self):
        """SELECT 1 against the real server, or an unconfigured note."""
        if not self.configured:
            return {"configured": False, "ok": False,
                    "detail": "PGHOST unset"}
        try:
            value = self._run(
                lambda cur: (cur.execute("SELECT 1"),
                             cur.fetchone()[0])[1],
                write=False)
            return {"configured": True, "ok": value == 1,
                    "detail": "SELECT 1 returned 1"}
        except Exception as exc:
            return {"configured": True, "ok": False,
                    "detail": f"{type(exc).__name__}: {exc}"}

    def store_report(self, report_key, report, events):
        """Replace the stored rows for one report key atomically."""
        if not self.configured:
            return {"persisted": False, "reason": "unconfigured"}
        payload = canonical_json(sanitize_for_json(report))

        def work(cur):
            cur.execute(
                "INSERT INTO trace_reports (report_key, total_queries,"
                " complete_traces, orphan_spans, affected_any,"
                " shortfall_queries, payload) VALUES"
                " (%s, %s, %s, %s, %s, %s, %s::jsonb)"
                " ON CONFLICT (report_key) DO UPDATE SET"
                " total_queries = EXCLUDED.total_queries,"
                " complete_traces = EXCLUDED.complete_traces,"
                " orphan_spans = EXCLUDED.orphan_spans,"
                " affected_any = EXCLUDED.affected_any,"
                " shortfall_queries = EXCLUDED.shortfall_queries,"
                " payload = EXCLUDED.payload, updated_at = now()",
                (report_key, report["total_queries"],
                 report["complete_traces"], report["orphan_spans"],
                 report["affected_any"], report["shortfall_queries"],
                 payload))
            cur.execute("DELETE FROM trace_events"
                        " WHERE report_key = %s", (report_key,))
            cur.execute("DELETE FROM cause_counts"
                        " WHERE report_key = %s", (report_key,))
            cur.execute("DELETE FROM slice_counts"
                        " WHERE report_key = %s", (report_key,))
            inserted = 0
            for event in events:
                cur.execute(
                    "INSERT INTO trace_events (report_key, trace_id,"
                    " stage, mono_ms, duration_ms, query_slice, status)"
                    " VALUES (%s, %s, %s, %s, %s, %s, %s)",
                    (report_key, event["trace_id"], event["stage"],
                     event["mono_ms"], event["duration_ms"],
                     event["query_slice"], event["status"]))
                inserted += 1
            for cause, affected in report["affected_by_cause"].items():
                cur.execute(
                    "INSERT INTO cause_counts (report_key, cause,"
                    " affected) VALUES (%s, %s, %s)",
                    (report_key, cause, int(affected)))
            for name, bucket in report["slice_breakdown"].items():
                cur.execute(
                    "INSERT INTO slice_counts (report_key, slice_name,"
                    " queries, complete, affected_any, shortfall)"
                    " VALUES (%s, %s, %s, %s, %s, %s)",
                    (report_key, name, bucket["queries"],
                     bucket["complete"], bucket["affected_any"],
                     bucket["shortfall"]))
            return {"persisted": True, "events": inserted,
                    "table": "trace_reports"}

        return self._run(work)

    def fetch_report(self, report_key):
        if not self.configured:
            return None

        def work(cur):
            cur.execute(
                "SELECT payload FROM trace_reports"
                " WHERE report_key = %s", (report_key,))
            row = cur.fetchone()
            return row[0] if row else None

        return self._run(work, write=False)

    def counts(self):
        if not self.configured:
            return {"configured": False, "tables": {}}

        def work(cur):
            result = {}
            for table in TABLES:
                cur.execute(f"SELECT count(*) FROM {table}")
                result[table] = cur.fetchone()[0]
            return {"configured": True, "tables": result}

        return self._run(work, write=False)

    def table_names(self):
        if not self.configured:
            return []

        def work(cur):
            cur.execute(
                "SELECT table_name FROM information_schema.tables"
                " WHERE table_schema = 'public' ORDER BY table_name")
            return [row[0] for row in cur.fetchall()]

        return self._run(work, write=False)
