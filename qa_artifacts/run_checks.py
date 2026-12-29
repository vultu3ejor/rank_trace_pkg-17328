# SPDX-License-Identifier: MIT
# Baseline must fail, reference and alternative must pass. Logs are
# normalized so a rerun in a clean clone is byte identical.
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from _common import ROOT, apply_patch, failure_count, fresh_copy, normalize, run_tests, test_count

CASES = [
    ("baseline_nop", None, False),
    ("oracle_verified", "solution/reference.patch", True),
    ("alt_verified", "solution/alt_impl.patch", True),
]


def main():
    ok = True
    for name, patch, should_pass in CASES:
        tmp, repo = fresh_copy()
        try:
            if patch:
                apply_patch(repo, patch)
            proc = run_tests(repo)
            output = normalize(proc.stdout + proc.stderr, repo)
            passed = proc.returncode == 0
            verdict = "PASS" if passed == should_pass else "GATE-FAIL"
            if passed != should_pass:
                ok = False
            header = "%s tests=%d failures=%d exit=%d expected=%s verdict=%s\n" % (
                name, test_count(output), failure_count(output),
                proc.returncode, "pass" if should_pass else "fail", verdict)
            log = ROOT / "qa_artifacts" / (name + ".log")
            log.write_text(header + output, encoding="utf-8")
            print(header.strip())
        finally:
            import shutil
            shutil.rmtree(tmp, ignore_errors=True)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
