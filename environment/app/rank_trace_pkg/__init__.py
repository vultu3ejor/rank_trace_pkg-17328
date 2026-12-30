# SPDX-License-Identifier: MIT
"""Ranking trace observability package.

The public surface is intentionally small. Callers build a report
from one event bundle, or assemble the full service through the
composition root in service.py. Internal modules each own one slice
of the pipeline: correlation, span grouping, gauges, attribution,
persistence, caching, health, and HTTP framing.
"""

from .report import build_report

__version__ = "3.0.0"
__all__ = ["build_report", "package_version", "__version__"]


def package_version():
    """Package version string for health and startup payloads."""
    return __version__
