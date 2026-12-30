# SPDX-License-Identifier: MIT
"""Baseline, reference, and alternative gates in scratch copies.

The starting baseline must fail the suite. The reference patch and
the alternative patch must each pass it in full. Logs are
normalized and written next to this script. Exit code is nonzero
when any gate verdict is wrong.
"""

import pathlib
import shutil
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from _common import ROOT, apply_patch, fresh_copy, normalize_log
from _common import run_tests


def gate(label, patch_rel, expect_pass):
    tmp, work = fresh_copy()
    try:
        if patch_rel:
            applied = apply_patch(work, patch_rel)
            if applied.returncode != 0:
                print(f"{label} patch failed to apply")
                return False
        proc = run_tests(work)
        log = normalize_log(proc.stdout + proc.stderr)
        log += f"{label}_exit_code={proc.returncode}\n"
        (ROOT / "qa_artifacts" / f"{label}.log").write_text(
            log, encoding="utf-8")
        passed = proc.returncode == 0
        verdict = passed == expect_pass
        print(f"{label} exit={proc.returncode} "
              f"expected_pass={expect_pass} ok={verdict}")
        return verdict
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    results = [
        gate("baseline_nop", None, False),
        gate("oracle_verified", "solution/reference.patch", True),
        gate("alt_verified", "solution/alt_impl.patch", True),
    ]
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
