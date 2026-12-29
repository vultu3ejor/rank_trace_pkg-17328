# SPDX-License-Identifier: MIT
# Replay M1 to M4 gates on a fresh reference-patched copy.
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from _common import ROOT, apply_patch, fresh_copy

FORMATS = {"gateway": "tr-%06d", "recall": "req_%06d",
           "feature": "%06d-feature", "scoring": "score:%06d",
           "assembly": "asm-%06d"}


def query(n, lag=100, age=1000, version="score-v7", candidates=50):
    rows = []
    for i, stage in enumerate(FORMATS):
        row = {"stage": stage, "correlation": FORMATS[stage] % n,
               "mono_ms": n * 1000 + i * 10, "duration_ms": 10 + i,
               "query_slice": "head", "sampled": True, "status": "ok"}
        if stage == "recall":
            row.update(candidate_count=candidates, index_lag_ms=lag)
        if stage == "feature":
            row.update(feature_age_ms=age, feature_version="feat-v12")
        if stage == "scoring":
            row["scoring_version"] = version
        rows.append(row)
    return rows


def bundle(events):
    return {"expected_scoring_version": "score-v7",
            "thresholds": {"feature_age_ms": 900000, "index_lag_ms": 10000,
                           "min_candidates": 25},
            "events": events}


def report_for(repo, payload):
    with tempfile.TemporaryDirectory() as tmp:
        src = pathlib.Path(tmp) / "in.json"
        dst = pathlib.Path(tmp) / "out.json"
        src.write_text(json.dumps(payload), encoding="utf-8")
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        proc = subprocess.run([sys.executable, "service.py", "--input", str(src),
                               "--output", str(dst)],
                              cwd=str(repo / "environment" / "app"), env=env,
                              capture_output=True, text=True, timeout=60)
        if proc.returncode != 0:
            raise SystemExit("service failed: " + proc.stderr)
        return json.loads(dst.read_text(encoding="utf-8"))


def dag_acyclic(dag):
    graph = {m["id"]: list(m["depends_on"]) for m in dag["milestones"]}
    state = {}

    def visit(node):
        if state.get(node) == "done":
            return True
        if state.get(node) == "open":
            return False
        state[node] = "open"
        ok = all(visit(dep) for dep in graph[node])
        state[node] = "done"
        return ok

    return all(visit(node) for node in graph)


def main():
    dag = json.loads((ROOT / "milestones" / "DAG.json").read_text(encoding="utf-8"))
    checkpoints_ok = all(
        (ROOT / m["checkpoint"]).is_file() for m in dag["milestones"])
    tmp, repo = fresh_copy()
    try:
        apply_patch(repo, "solution/reference.patch")
        m1 = report_for(repo, bundle(query(1) + query(2) + query(3)))
        m2_events = []
        for n, lag in enumerate([10, 20, 30, 40, 1000], start=10):
            m2_events += query(n, lag=lag)
        m2 = report_for(repo, bundle(m2_events))
        m3 = report_for(repo, bundle(
            query(20, lag=50000, age=2000000, version="score-v6")
            + query(21, lag=50000) + query(22)))
        seed = json.loads((repo / "environment" / "app" / "data"
                           / "seed_events.json").read_text(encoding="utf-8"))
        first = report_for(repo, seed)
        second = report_for(repo, seed)
        gates = {
            "M1": m1["orphan_spans"] == 0 and m1["complete_traces"] == 3,
            "M2": m2["index_lag_p50_ms"] == 30 and m2["index_lag_p95_ms"] == 1000,
            "M3": (m3["affected_by_cause"] == {"index_lag": 2, "stale_feature": 1,
                                               "scoring_drift": 1}
                   and m3["affected_any"] == 2),
            "M4": first == second and dag_acyclic(dag) and checkpoints_ok,
        }
        detail = {
            "M1": {"orphan_spans": m1["orphan_spans"],
                   "complete_traces": m1["complete_traces"]},
            "M2": {"index_lag_p50_ms": m2["index_lag_p50_ms"],
                   "index_lag_p95_ms": m2["index_lag_p95_ms"]},
            "M3": {"affected_by_cause": m3["affected_by_cause"],
                   "affected_any": m3["affected_any"]},
            "M4": {"seed_total_queries": first["total_queries"],
                   "seed_affected_any": first["affected_any"],
                   "dag_acyclic": dag_acyclic(dag),
                   "checkpoints_present": checkpoints_ok},
        }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    report = {"gates": gates, "detail": detail,
              "all_passed": all(gates.values())}
    (ROOT / "qa_artifacts" / "milestones_report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    for name in sorted(gates):
        print("%s passed=%s" % (name, str(gates[name]).lower()))
    return 0 if report["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
