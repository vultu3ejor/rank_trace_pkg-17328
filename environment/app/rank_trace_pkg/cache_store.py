# SPDX-License-Identifier: MIT
"""Redis report cache through the redis-py client.

When REDIS_HOST is set every method opens a real TCP connection
with redis.Redis, issues ping, setex, get, delete, sadd, or smembers
commands, and closes the client in a finally block. The in memory
fallback exists only for offline unit runs where REDIS_HOST is
unset. Cached values are canonical JSON text with a bounded TTL.
"""

import threading
import time

try:
    import redis
except ImportError:  # driver installed by the container image
    redis = None

REPORT_TTL_S = 3600
INDEX_KEY = "rank_trace:report_keys"


class RedisCache:
    """Report summaries, full payloads, and the report key index."""

    def __init__(self, settings):
        self.settings = settings
        self._memory = {}
        self._memory_sets = {}
        self._lock = threading.Lock()

    @property
    def configured(self):
        return self.settings.redis_configured

    def _client(self):
        if redis is None:
            raise RuntimeError("redis driver is not installed")
        return redis.Redis(
            host=self.settings.redis_host,
            port=self.settings.redis_port,
            decode_responses=True,
            socket_connect_timeout=3,
            socket_timeout=3,
        )

    def probe(self):
        if not self.configured:
            return {"configured": False, "ok": False,
                    "detail": "REDIS_HOST unset"}
        client = self._client()
        try:
            pong = client.ping()
            return {"configured": True, "ok": bool(pong),
                    "detail": "PING returned PONG" if pong else "no PONG"}
        except Exception as exc:
            return {"configured": True, "ok": False,
                    "detail": f"{type(exc).__name__}: {exc}"}
        finally:
            client.close()

    def _remember(self, key, value, ttl_s):
        if not self.configured:
            with self._lock:
                self._memory[key] = (value, time.time() + ttl_s)
            return {"cached": True, "backend": "memory", "key": key}
        client = self._client()
        try:
            client.setex(key, ttl_s, value)
            return {"cached": True, "backend": "redis", "key": key}
        finally:
            client.close()

    def remember_report(self, report_key, payload_text, summary_text):
        """Cache payload and summary, index the key in a set."""
        ttl = int(getattr(self.settings, "report_ttl_s", REPORT_TTL_S))
        payload_key = f"rank_trace:report:{report_key}"
        summary_key = f"rank_trace:summary:{report_key}"
        if not self.configured:
            with self._lock:
                expiry = time.time() + ttl
                self._memory[payload_key] = (payload_text, expiry)
                self._memory[summary_key] = (summary_text, expiry)
                self._memory_sets.setdefault(INDEX_KEY, set()).add(
                    report_key)
            return {"cached": True, "backend": "memory",
                    "key": payload_key, "summary_key": summary_key}
        client = self._client()
        try:
            client.setex(payload_key, ttl, payload_text)
            client.setex(summary_key, ttl, summary_text)
            client.sadd(INDEX_KEY, report_key)
            client.expire(INDEX_KEY, ttl)
            return {"cached": True, "backend": "redis",
                    "key": payload_key, "summary_key": summary_key}
        finally:
            client.close()

    def lookup(self, key):
        if not self.configured:
            with self._lock:
                row = self._memory.get(key)
                if row is None or row[1] < time.time():
                    return None
                return row[0]
        client = self._client()
        try:
            return client.get(key)
        finally:
            client.close()

    def lookup_report(self, report_key):
        return self.lookup(f"rank_trace:report:{report_key}")

    def forget_report(self, report_key):
        payload_key = f"rank_trace:report:{report_key}"
        summary_key = f"rank_trace:summary:{report_key}"
        if not self.configured:
            with self._lock:
                self._memory.pop(payload_key, None)
                self._memory.pop(summary_key, None)
                members = self._memory_sets.get(INDEX_KEY, set())
                members.discard(report_key)
            return {"cached": True, "backend": "memory", "deleted": 1}
        client = self._client()
        try:
            deleted = client.delete(payload_key, summary_key)
            client.srem(INDEX_KEY, report_key)
            return {"cached": True, "backend": "redis",
                    "deleted": int(deleted)}
        finally:
            client.close()

    def report_keys(self):
        if not self.configured:
            with self._lock:
                return sorted(self._memory_sets.get(INDEX_KEY, set()))
        client = self._client()
        try:
            return sorted(client.smembers(INDEX_KEY))
        finally:
            client.close()

    def ttl(self, key):
        if not self.configured:
            with self._lock:
                row = self._memory.get(key)
                if row is None:
                    return -2
                return max(0, int(row[1] - time.time()))
        client = self._client()
        try:
            return int(client.ttl(key))
        finally:
            client.close()
