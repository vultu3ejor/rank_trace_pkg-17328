# SPDX-License-Identifier: MIT
# Baseline must fail, reference and alternative must pass. Logs are
# normalized so a rerun in a clean clone is byte identical.
import concurrent.futures
import pathlib
import shutil
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from _common import ROOT, apply_patch, failure_count, fresh_copy, normalize, run_tests, test_count

CASES = [
    ("baseline_nop", None, False),
    ("oracle_verified", "solution/reference.patch", True),
    ("alt_verified", "solution/alt_impl.patch", True),
]


def run_case(case):
    name, patch, should_pass = case
    tmp, repo = fresh_copy()
    try:
        if patch:
            apply_patch(repo, patch)
        proc = run_tests(repo)
        output = normalize(proc.stdout + proc.stderr, repo)
        passed = proc.returncode == 0
        verdict = "PASS" if passed == should_pass else "GATE-FAIL"
        header = "%s tests=%d failures=%d exit=%d expected=%s verdict=%s\n" % (
            name, test_count(output), failure_count(output),
            proc.returncode, "pass" if should_pass else "fail", verdict)
        return name, header, output, passed == should_pass
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        outcomes = list(pool.map(run_case, CASES))
    ok = True
    for name, header, output, gate_ok in outcomes:
        if not gate_ok:
            ok = False
        log = ROOT / "qa_artifacts" / (name + ".log")
        log.write_text(header + output, encoding="utf-8")
        print(header.strip())
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
