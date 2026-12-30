# SPDX-License-Identifier: MIT
"""Runtime settings read from the process environment.

Compose injects PGHOST, REDIS_HOST, and API settings for the api and
verify services. Local runs without those variables stay offline:
the database store reports itself unconfigured and the cache uses
its in memory fallback. Settings are frozen once assembled so a
request handler can never mutate shared configuration.
"""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    pg_host: str = ""
    pg_port: int = 5432
    pg_database: str = "rank_trace"
    pg_user: str = "rank_trace"
    pg_password: str = "rank_trace"
    redis_host: str = ""
    redis_port: int = 6379
    api_host: str = "0.0.0.0"
    api_port: int = 8080
    require_live_infra: bool = False
    report_ttl_s: int = 3600

    @property
    def pg_configured(self):
        return bool(self.pg_host)

    @property
    def redis_configured(self):
        return bool(self.redis_host)


def _int_env(env, name, default):
    raw = env.get(name)
    if raw is None or str(raw).strip() == "":
        return default
    try:
        return int(raw)
    except (TypeError, ValueError):
        return default


def settings_from_env(env=None):
    """Assemble Settings from a mapping, defaulting to os.environ."""
    source = os.environ if env is None else env
    return Settings(
        pg_host=str(source.get("PGHOST", "") or ""),
        pg_port=_int_env(source, "PGPORT", 5432),
        pg_database=str(source.get("PGDATABASE", "rank_trace")),
        pg_user=str(source.get("PGUSER", "rank_trace")),
        pg_password=str(source.get("PGPASSWORD", "rank_trace")),
        redis_host=str(source.get("REDIS_HOST", "") or ""),
        redis_port=_int_env(source, "REDIS_PORT", 6379),
        api_host=str(source.get("API_HOST", "0.0.0.0")),
        api_port=_int_env(source, "API_PORT", 8080),
        require_live_infra=str(
            source.get("REQUIRE_LIVE_INFRA", "0")) == "1",
        report_ttl_s=_int_env(source, "REPORT_TTL_S", 3600),
    )


def describe_settings(settings):
    """Redacted view of settings for health and startup payloads."""
    return {
        "pg_configured": settings.pg_configured,
        "pg_database": settings.pg_database,
        "redis_configured": settings.redis_configured,
        "api_host": settings.api_host,
        "api_port": settings.api_port,
        "require_live_infra": settings.require_live_infra,
        "report_ttl_s": settings.report_ttl_s,
    }
