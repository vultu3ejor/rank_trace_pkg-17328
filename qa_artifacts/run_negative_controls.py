# SPDX-License-Identifier: MIT
# Partial or cheating variants of the reference must be rejected by the
# behavior tests. Each control sabotages one contract rule.
import concurrent.futures
import json
import pathlib
import shutil
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from _common import ROOT, apply_patch, failure_count, fresh_copy, normalize, run_tests, test_count

PKG = "environment/app/rank_trace_pkg/"
CONTROLS = [
    ("blame_index_only",
     "attribution empties stale and drift causes",
     [(PKG + "attribution.py", '"stale_feature": stale_queries', '"stale_feature": set()'),
      (PKG + "attribution.py", '"scoring_drift": drift_queries', '"scoring_drift": set()')]),
    ("mean_percentile",
     "percentiles replaced by arithmetic means",
     [(PKG + "spans.py", "return int(ordered[index])",
       "return int(round(sum(ordered) / len(ordered)))")]),
    ("sampled_only",
     "sampled-out spans dropped from grouping",
     [(PKG + "spans.py", "for event in events:",
       "for event in [e for e in events if e.get('sampled', True)]:")]),
    ("hardcoded_seed_total",
     "total_queries hardcoded to the seed size",
     [(PKG + "report.py", '"total_queries": total', '"total_queries": 620')]),
]


def run_control(control):
    name, description, edits = control
    tmp, repo = fresh_copy()
    try:
        apply_patch(repo, "solution/reference.patch")
        for rel, old, new in edits:
            path = repo / rel
            text = path.read_text(encoding="utf-8")
            if old not in text:
                raise SystemExit("control anchor missing: " + name)
            path.write_text(text.replace(old, new, 1), encoding="utf-8")
        proc = run_tests(repo, "tests.test_outputs")
        output = normalize(proc.stdout + proc.stderr, repo)
        rejected = proc.returncode != 0
        entry = {"name": name, "description": description,
                 "tests": test_count(output),
                 "failures": failure_count(output),
                 "exit_code": proc.returncode,
                 "rejected": rejected}
        line = "%s rejected=%s failures=%d exit=%d" % (
            name, str(rejected).lower(), entry["failures"], proc.returncode)
        return entry, line
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        outcomes = list(pool.map(run_control, CONTROLS))
    results = [entry for entry, _ in outcomes]
    lines = [line for _, line in outcomes]
    for line in lines:
        print(line)
    (ROOT / "qa_artifacts" / "negative_controls.json").write_text(
        json.dumps({"controls": results,
                    "all_rejected": all(r["rejected"] for r in results)},
                   indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (ROOT / "qa_artifacts" / "negative_rejects.log").write_text(
        "\n".join(lines) + "\n", encoding="utf-8")
    return 0 if all(r["rejected"] for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
