#!/bin/sh
# One offline command reproduces every gate. Exit 0 only if the baseline
# fails, both solutions pass, negative controls are rejected, mutation
# and milestone gates pass, the SPDX scan is clean, and the checksum
# manifest verifies. Logs are normalized, so reruns stay byte identical.
set -eu
cd "$(dirname "$0")/.."
export PYTHONDONTWRITEBYTECODE=1
if [ -f qa_artifacts/checksums.sha256 ]; then
  sha256sum -c qa_artifacts/checksums.sha256 > /tmp/rank_trace_sha_first.log
  echo "checksums ok (pre-run)"
fi
python3 qa_artifacts/run_checks.py
python3 qa_artifacts/run_negative_controls.py
python3 qa_artifacts/run_mutants.py
python3 qa_artifacts/run_milestones.py
python3 qa_artifacts/compliance_scan.py
sha256sum -c qa_artifacts/checksums.sha256 > /tmp/rank_trace_sha_final.log
echo "checksums ok (post-run)"
echo "verify_all PASS"
