# SPDX-License-Identifier: MIT
"""Health aggregation for the api container and its probes.

A configured dependency that fails its probe makes the service
unhealthy. An unconfigured dependency is reported plainly and does
not block offline runs. Postgres is probed with SELECT 1 through
pg8000 and Redis with PING through redis-py, via the store modules
that own those connections and close them in finally blocks.
"""


def probe_infra(settings, db_store, cache_store):
    """Probe both stores and fold the result into one verdict."""
    try:
        pg = db_store.probe()
    except Exception as exc:
        pg = {"configured": settings.pg_configured, "ok": False,
              "detail": f"{type(exc).__name__}: {exc}"}
    try:
        cache = cache_store.probe()
    except Exception as exc:
        cache = {"configured": settings.redis_configured, "ok": False,
                 "detail": f"{type(exc).__name__}: {exc}"}
    configured = [row for row in (pg, cache) if row["configured"]]
    ok = all(row["ok"] for row in configured)
    if settings.require_live_infra and len(configured) < 2:
        ok = False
    return {"ok": ok, "postgres": pg, "redis": cache}


def health_payload(infra, modules=None):
    """Body for GET /health. Status mirrors the infra verdict."""
    payload = {
        "status": "ok" if infra["ok"] else "degraded",
        "service": "rank_trace",
        "version": "3.0.0",
        "postgres": infra["postgres"],
        "redis": infra["redis"],
    }
    if modules is not None:
        payload["modules"] = list(modules)
    return payload


def health_status_code(infra):
    return 200 if infra["ok"] else 503
