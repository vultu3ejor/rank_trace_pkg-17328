# SPDX-License-Identifier: MIT
# Semantic mutants against the reference implementation. Each mutant is
# applied to its own fresh reference copy and checked with the behavior
# suite in failfast mode, four at a time. Results are collected and
# written back in the fixed MUTANTS order, so the report and the printed
# lines stay byte identical across runs. A killed mutant stops at its
# first failing test, so failures reads 1 and tests reads how far the
# suite got before that failure.
import concurrent.futures
import json
import pathlib
import shutil
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from _common import ROOT, apply_patch, failure_count, fresh_copy, run_tests, test_count

PKG = "environment/app/rank_trace_pkg/"
MUTANTS = [
    ("pad_width", "context.py", "zfill(6)", "zfill(4)"),
    ("raw_correlation", "context.py",
     'digits = "".join(ch for ch in text if ch.isdigit())', 'digits = ""'),
    ("percentile_floor", "spans.py", "math.ceil(pct / 100", "math.floor(pct / 100"),
    ("percentile_index", "spans.py", "min(rank - 1,", "min(rank,"),
    ("percentile_empty", "spans.py", "if not values:\n        return 0",
     "if not values:\n        return 7"),
    ("unknown_stage_kept", "spans.py", "if stage not in STAGES:", "if stage in STAGES:"),
    ("orphans_zero", "spans.py", "orphan_spans += len(events)", "orphan_spans += 0"),
    ("complete_four_of_five", "spans.py", "== len(STAGES)", ">= len(STAGES) - 1"),
    ("present_dropped_only", "spans.py",
     'return {e.get("stage") for e in events if e.get("status", "ok") != "dropped"}',
     'return {e.get("stage") for e in events if e.get("status", "ok") == "dropped"}'),
    ("order_inverted", "spans.py", "sequence != sorted(sequence)",
     "sequence == sorted(sequence)"),
    ("gauge_inclusive", "freshness.py", "int(e.get(field, 0)) > limit",
     "int(e.get(field, 0)) >= limit"),
    ("live_dropped_only", "freshness.py",
     'if event.get("stage") == stage and event.get("status", "ok") != "dropped":',
     'if event.get("stage") == stage and event.get("status", "ok") == "dropped":'),
    ("gauge_all_queries", "freshness.py",
     "bad_queries = {tid for tid, _ in bad_rows}",
     "bad_queries = {tid for tid, _ in rows}"),
    ("drift_inverted", "attribution.py", "if version != expected_version:",
     "if version == expected_version:"),
    ("exemplar_cap_one", "attribution.py", "sorted(ids)[:3]", "sorted(ids)[:1]"),
    ("exemplar_reverse", "attribution.py", "sorted(ids)[:3]",
     "sorted(ids, reverse=True)[:3]"),
    ("stale_swapped", "attribution.py", '"stale_feature": stale_queries',
     '"stale_feature": lag_queries'),
    ("union_to_intersection", "report.py", "set().union(*causes.values())",
     "set.intersection(*causes.values())"),
    ("shortfall_inclusive", "report.py", "int(event.get(\"candidate_count\", 0)) < min_candidates",
     "int(event.get(\"candidate_count\", 0)) <= min_candidates"),
    ("completeness_round2", "report.py", "round(len(complete_ids) / total, 6)",
     "round(len(complete_ids) / total, 2)"),
    ("unaffected_total", "report.py", '"unaffected_queries": total - len(affected_any)',
     '"unaffected_queries": total'),
    ("unexplained_all", "report.py", '"shortfall_unexplained": len(shortfall - affected_any)',
     '"shortfall_unexplained": len(shortfall)'),
    ("stage_count_zero", "report.py", 'stage_counts[event["stage"]] += 1',
     'stage_counts[event["stage"]] += 0'),
    ("duration_dropped_only", "report.py",
     'if event.get("status", "ok") != "dropped":\n                durations',
     'if event.get("status", "ok") == "dropped":\n                durations'),
    ("slice_affected_zero", "report.py", 'bucket["affected_any"] += 1',
     'bucket["affected_any"] += 0'),
    ("orphan_report_zero", "report.py", '"orphan_spans": orphan_spans',
     '"orphan_spans": 0'),
    ("total_plus_one", "report.py", '"total_queries": total',
     '"total_queries": total + 1'),
    ("missing_version_label", "report.py", 'version = event.get(field) or "missing"',
     'version = event.get(field) or "unknown"'),
    ("drift_events_zero", "report.py", '"drift_events": detail["drift_events"]',
     '"drift_events": 0'),
    ("incomplete_swapped", "report.py",
     '"incomplete_traces": total - len(complete_ids)',
     '"incomplete_traces": len(complete_ids)'),
]


def check_mutant(mutant):
    name, fname, old, new = mutant
    tmp, repo = fresh_copy()
    try:
        apply_patch(repo, "solution/reference.patch")
        path = repo / PKG / fname
        text = path.read_text(encoding="utf-8")
        if old not in text:
            raise SystemExit("mutant anchor missing: " + name)
        path.write_text(text.replace(old, new, 1), encoding="utf-8")
        proc = run_tests(repo, "tests.test_outputs", failfast=True)
        output = proc.stdout + proc.stderr
        return {"name": name, "file": fname, "killed": proc.returncode != 0,
                "failures": failure_count(output),
                "tests": test_count(output)}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(check_mutant, MUTANTS))
    for result in results:
        print("%s killed=%s failures=%d" % (result["name"],
                                            str(result["killed"]).lower(),
                                            result["failures"]))
    killed = sum(1 for r in results if r["killed"])
    report = {"mutants": results, "total": len(results), "killed": killed,
              "survived": len(results) - killed,
              "kill_rate": round(killed / len(results), 4) if results else 0}
    (ROOT / "qa_artifacts" / "mutation_report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("mutation kill_rate=%s killed=%d/%d" % (report["kill_rate"], killed, len(results)))
    return 0 if report["kill_rate"] >= 0.85 else 1


if __name__ == "__main__":
    raise SystemExit(main())
