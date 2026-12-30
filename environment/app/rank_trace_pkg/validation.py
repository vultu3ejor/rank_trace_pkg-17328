# SPDX-License-Identifier: MIT
"""Bundle validation and numeric coercion helpers.

Event bundles arrive from JSON files and HTTP bodies. Validation is
structural only: the payload must be an object, events must be a
list of objects, and thresholds must be an object when present.
Field level semantics live in the domain modules. Numeric fields
that are missing or unparsable read as zero, matching the report
contract for partially instrumented stages.
"""

import math


class BundleError(ValueError):
    """Raised when a bundle cannot be interpreted at all."""


def as_int(value, default=0):
    """Coerce a JSON value to int, falling back to default."""
    if value is None or isinstance(value, bool):
        return default
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value) if math.isfinite(value) else default
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def as_text(value, default=""):
    if value is None:
        return default
    text = str(value).strip()
    return text if text else default


def validate_bundle(payload):
    """Return the payload unchanged, or raise BundleError."""
    if not isinstance(payload, dict):
        raise BundleError("bundle must be a JSON object")
    events = payload.get("events", [])
    if not isinstance(events, list):
        raise BundleError("events must be a list")
    for index, event in enumerate(events):
        if not isinstance(event, dict):
            raise BundleError(f"event {index} must be an object")
    thresholds = payload.get("thresholds", {})
    if thresholds is not None and not isinstance(thresholds, dict):
        raise BundleError("thresholds must be an object")
    return payload


def validate_report_key(key):
    """Report keys are short printable identifiers."""
    text = as_text(key)
    if not text:
        raise BundleError("report_key is required")
    if len(text) > 128:
        raise BundleError("report_key is too long")
    for char in text:
        if char.isspace() or ord(char) < 32:
            raise BundleError("report_key has invalid characters")
    return text
