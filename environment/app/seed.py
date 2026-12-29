# SPDX-License-Identifier: MIT
# Deterministic synthetic seed. Regenerates data/seed_events.json exactly.
# Two query slices, three overlapping fault windows, sampled-out slow spans,
# dropped assembly spans, orphan spans and unknown-stage noise included.
import json
import pathlib
import random

FORMATS = {
    "gateway": "tr-%06d",
    "recall": "req_%06d",
    "feature": "%06d-feature",
    "scoring": "score:%06d",
    "assembly": "asm-%06d",
}
WALL_SKEW = {"gateway": 0, "recall": 4200, "feature": -2600, "scoring": 9100, "assembly": -700}
BASE_DURATION = {"gateway": 4, "recall": 38, "feature": 17, "scoring": 26, "assembly": 9}


def build_seed():
    rng = random.Random(17328)
    events = []
    total = 620
    for n in range(1, total + 1):
        query_slice = "head" if n % 5 in (0, 1, 2) else "tail"
        lag_fault = 120 <= n <= 215
        stale_fault = 255 <= n <= 350
        drift_fault = 395 <= n <= 475
        overlap = 300 <= n <= 330
        if overlap:
            lag_fault = True
            stale_fault = True
        mono = n * 1000
        fault_count = int(lag_fault) + int(stale_fault) + int(drift_fault)
        candidates = rng.randint(4, 18) if fault_count else rng.randint(42, 90)
        if fault_count and n % 7 == 0:
            candidates = rng.randint(30, 55)
        for step, stage in enumerate(("gateway", "recall", "feature", "scoring", "assembly")):
            duration = BASE_DURATION[stage] + rng.randint(0, 22)
            if stage == "recall" and lag_fault:
                duration += rng.randint(60, 140)
            event = {
                "stage": stage,
                "correlation": FORMATS[stage] % n,
                "mono_ms": mono + step * 37,
                "wall_ms": mono + step * 37 + WALL_SKEW[stage],
                "duration_ms": duration,
                "query_slice": query_slice,
                "sampled": duration < 95,
                "status": "ok",
            }
            if stage == "recall":
                event["candidate_count"] = candidates
                event["index_lag_ms"] = rng.randint(24000, 68000) if lag_fault else rng.randint(300, 4200)
            if stage == "feature":
                event["feature_age_ms"] = rng.randint(1500000, 3400000) if stale_fault else rng.randint(60000, 640000)
                event["feature_version"] = "feat-v11" if stale_fault else "feat-v12"
            if stage == "scoring":
                event["scoring_version"] = "score-v6" if drift_fault else "score-v7"
            if stage == "assembly":
                event["result_count"] = min(20, candidates)
                if n % 97 == 0:
                    event["status"] = "dropped"
            events.append(event)
    for k in range(18):
        events.append({
            "stage": ("recall", "feature", "scoring")[k % 3],
            "correlation": "req_%06d" % (9000 + k),
            "mono_ms": 700000 + k * 50,
            "wall_ms": 700000 + k * 50,
            "duration_ms": 12 + k,
            "query_slice": "tail",
            "sampled": True,
            "status": "ok",
            "candidate_count": 3,
            "index_lag_ms": 99000,
            "feature_age_ms": 9000000,
            "feature_version": "feat-v9",
            "scoring_version": "score-v1",
        })
    for k in range(6):
        events.append({
            "stage": "cache_warm",
            "correlation": "tr-%06d" % (50 + k),
            "mono_ms": 800000 + k,
            "wall_ms": 800000 + k,
            "duration_ms": 3,
            "query_slice": "head",
            "sampled": True,
            "status": "ok",
        })
    rng.shuffle(events)
    return {
        "expected_scoring_version": "score-v7",
        "thresholds": {"feature_age_ms": 900000, "index_lag_ms": 10000, "min_candidates": 25},
        "events": events,
    }


if __name__ == "__main__":
    target = pathlib.Path(__file__).with_name("data") / "seed_events.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(build_seed(), separators=(",", ":")) + "\n", encoding="utf-8")
    print("seed written", target)
