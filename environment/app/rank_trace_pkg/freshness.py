# SPDX-License-Identifier: MIT
# Freshness and lag gauges. Baseline treats the threshold itself as a
# violation and counts repeated events as distinct queries.


def gauge(events, field, limit):
    values = [int(e.get(field, 0)) for e in events]
    bad = [e for e in events if int(e.get(field, 0)) >= limit]
    return values, bad
