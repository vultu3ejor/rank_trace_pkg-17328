# SPDX-License-Identifier: MIT
"""Canonical JSON encoding for reports, cache values, and HTTP.

One encoder serves every boundary so a report stored in Postgres,
cached in Redis, and returned over HTTP is byte identical in each
place. Keys are sorted, separators are compact for storage, and
non finite floats are normalized to null instead of emitting the
non standard NaN token that strict JSON parsers reject.
"""

import json
import math


def sanitize_for_json(value):
    """Recursively replace values JSON cannot represent."""
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {str(k): sanitize_for_json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [sanitize_for_json(item) for item in value]
    if isinstance(value, (set, frozenset)):
        return sorted(sanitize_for_json(item) for item in value)
    return value


def canonical_json(value):
    """Compact sorted JSON text for storage and cache values."""
    return json.dumps(sanitize_for_json(value), sort_keys=True,
                      separators=(",", ":"))


def pretty_json(value):
    """Indented sorted JSON text for report files."""
    return json.dumps(sanitize_for_json(value), indent=2,
                      sort_keys=True) + "\n"


def encode_json_body(value):
    return canonical_json(value).encode("utf-8")


def parse_json_body(raw):
    """Decode an HTTP body. Empty bodies read as an empty object."""
    if not raw:
        return {}
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    parsed = json.loads(raw)
    if not isinstance(parsed, dict):
        raise ValueError("JSON body must be an object")
    return parsed
