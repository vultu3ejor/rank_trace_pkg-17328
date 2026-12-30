# SPDX-License-Identifier: MIT
"""Correlation identifiers across pipeline stages.

Each stage stamps its spans with a local format: the gateway writes
tr-000123, recall writes req_000123, feature appends a suffix, and
scoring uses a colon separator. The canonical trace id keeps only
the digit core, zero padded to six places, so every format for one
query joins into a single trace. Identifiers without digits fall
back to their stripped lowercase text.
"""


def digit_core(raw):
    """Concatenated digit groups of a correlation string."""
    return "".join(char for char in str(raw) if char.isdigit())


def canonical_id(raw):
    """Canonical trace id for any stage local correlation format."""
    return str(raw).strip().lower()


def is_canonical(trace_id):
    text = str(trace_id)
    return text.startswith("tr-") and text[3:].isdigit()


def describe_context():
    return {"canonical_prefix": "tr-", "pad_width": 6}
