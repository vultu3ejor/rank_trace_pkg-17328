# SPDX-License-Identifier: MIT
# Fault attribution. Baseline blames every affected query on index lag,
# which is exactly the misdiagnosis this task exists to remove.


def attribute(known, thresholds, expected_version):
    affected = set()
    for trace_id, events in known.items():
        for event in events:
            if event.get("stage") == "recall" and int(event.get("index_lag_ms", 0)) >= thresholds["index_lag_ms"]:
                affected.add(trace_id)
    return {
        "index_lag": set(affected),
        "stale_feature": set(),
        "scoring_drift": set(),
    }
