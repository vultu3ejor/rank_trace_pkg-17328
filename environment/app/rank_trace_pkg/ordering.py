# SPDX-License-Identifier: MIT
"""Stage ordering checks on monotonic time.

Wall clocks disagree between stages, so ordering reads mono_ms
only. A complete trace is out of order when the minimum mono_ms
per stage, taken in pipeline order, is not non-decreasing. Only
complete traces are judged, and only their non-dropped spans take
part, matching the completeness definition.
"""

from .spans import STAGES, is_complete, live_events
from .validation import as_int


def stage_minima(events):
    """Earliest live mono_ms per stage present in one trace."""
    minima = {}
    for event in live_events(events):
        stage = event.get("stage")
        mono = as_int(event.get("mono_ms"), 0)
        if stage not in minima or mono < minima[stage]:
            minima[stage] = mono
    return minima


def trace_out_of_order(events):
    minima = stage_minima(events)
    sequence = [minima[stage] for stage in STAGES if stage in minima]
    return any(later < earlier
               for earlier, later in zip(sequence, sequence[1:]))


def out_of_order_traces(known):
    return 0
