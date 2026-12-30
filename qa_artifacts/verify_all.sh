#!/bin/sh
# Local verification. Live tests skip here unless the compose
# verify service supplies live variables. Every gate redirects to
# a file and checks its exit code directly, so no pipeline can
# swallow a failure. Checksums are regenerated last.
set -u
cd "$(dirname "$0")/.."
export PYTHONDONTWRITEBYTECODE=1
PY="${PYTHON:-python3}"
fail=0

echo "== baseline, reference, alternative"
"$PY" -B qa_artifacts/run_checks.py > /tmp/rank_trace_checks.log 2>&1
code=$?
cat /tmp/rank_trace_checks.log
if [ "$code" -ne 0 ]; then echo "FAIL run_checks"; fail=1; fi

echo "== negative controls"
"$PY" -B qa_artifacts/run_negative_controls.py > /tmp/rank_trace_negative.log 2>&1
code=$?
cat /tmp/rank_trace_negative.log
if [ "$code" -ne 0 ]; then echo "FAIL negative controls"; fail=1; fi

echo "== mutants"
"$PY" -B qa_artifacts/run_mutants.py > /tmp/rank_trace_mutants.log 2>&1
code=$?
cat /tmp/rank_trace_mutants.log
if [ "$code" -ne 0 ]; then echo "FAIL mutants"; fail=1; fi

echo "== milestones and checkpoints"
"$PY" -B qa_artifacts/run_milestones.py > /tmp/rank_trace_milestones.log 2>&1
code=$?
cat /tmp/rank_trace_milestones.log
if [ "$code" -ne 0 ]; then echo "FAIL milestones"; fail=1; fi

echo "== compliance and SPDX scan"
"$PY" -B qa_artifacts/compliance_scan.py > /tmp/rank_trace_compliance.log 2>&1
code=$?
cat /tmp/rank_trace_compliance.log
if [ "$code" -ne 0 ]; then echo "FAIL compliance"; fail=1; fi

echo "== clean bytecode and write checksums last"
find . -name __pycache__ -type d -prune -exec rm -rf {} +
find . -name "*.pyc" -delete
"$PY" -B - <<'SHAEOF'
import hashlib, pathlib
root = pathlib.Path(".")
entries = []
for path in sorted(root.rglob("*")):
    if not path.is_file():
        continue
    rel = path.relative_to(root).as_posix()
    if rel.startswith(".git/") or rel == "qa_artifacts/checksums.sha256":
        continue
    if "__pycache__" in rel.split("/"):
        continue
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    entries.append(f"{digest}  {rel}")
pathlib.Path("qa_artifacts/checksums.sha256").write_text(
    "\n".join(entries) + "\n")
print(f"sha256_files={len(entries)}")
SHAEOF
sha256sum -c qa_artifacts/checksums.sha256 > /tmp/rank_trace_sha.log 2>&1
code=$?
tail -n 2 /tmp/rank_trace_sha.log
echo "sha256sum_exit_code=$code"
if [ "$code" -ne 0 ]; then echo "FAIL sha256"; fail=1; fi
if [ "$fail" -eq 0 ]; then echo "VERIFY_ALL_PASS"; else echo "VERIFY_ALL_FAIL"; fi
exit "$fail"
