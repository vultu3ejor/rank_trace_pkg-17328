-- Ranking trace observability schema for PostgreSQL 16.4.
-- One row per stored report, one row per span, plus cause and
-- slice tallies that mirror the report payload for SQL audits.
CREATE TABLE IF NOT EXISTS trace_reports (
    report_key TEXT PRIMARY KEY,
    total_queries INTEGER NOT NULL,
    complete_traces INTEGER NOT NULL,
    orphan_spans INTEGER NOT NULL,
    affected_any INTEGER NOT NULL,
    shortfall_queries INTEGER NOT NULL,
    payload JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS trace_events (
    id BIGSERIAL PRIMARY KEY,
    report_key TEXT NOT NULL REFERENCES trace_reports (report_key)
        ON DELETE CASCADE,
    trace_id TEXT NOT NULL,
    stage TEXT NOT NULL,
    mono_ms BIGINT NOT NULL,
    duration_ms INTEGER NOT NULL,
    query_slice TEXT NOT NULL,
    status TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS trace_events_report_idx
    ON trace_events (report_key, trace_id, stage);

CREATE TABLE IF NOT EXISTS cause_counts (
    report_key TEXT NOT NULL REFERENCES trace_reports (report_key)
        ON DELETE CASCADE,
    cause TEXT NOT NULL,
    affected INTEGER NOT NULL,
    PRIMARY KEY (report_key, cause)
);

CREATE TABLE IF NOT EXISTS slice_counts (
    report_key TEXT NOT NULL REFERENCES trace_reports (report_key)
        ON DELETE CASCADE,
    slice_name TEXT NOT NULL,
    queries INTEGER NOT NULL,
    complete INTEGER NOT NULL,
    affected_any INTEGER NOT NULL,
    shortfall INTEGER NOT NULL,
    PRIMARY KEY (report_key, slice_name)
);
