#!/bin/sh
# Checkpoint m2 verification in a scratch copy. The workspace is
# left untouched and the test exit code decides the verdict.
set -u
export PYTHONDONTWRITEBYTECODE=1
unset PGHOST REQUIRE_LIVE_INFRA REDIS_HOST
script_dir=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
repo_root=$(CDPATH= cd -- "$script_dir/../.." && pwd)
tmp_dir=$(mktemp -d)
trap 'rm -rf "$tmp_dir"' EXIT INT TERM
mkdir -p "$tmp_dir/repo"
cp -r "$repo_root/environment" "$tmp_dir/repo/environment"
cp -r "$repo_root/tests" "$tmp_dir/repo/tests"
cp -r "$repo_root/fixtures" "$tmp_dir/repo/fixtures"
cd "$tmp_dir/repo"

if git apply "$repo_root/checkpoints/m2/cumulative.patch" > "$tmp_dir/apply.txt" 2>&1; then
  echo "cumulative patch applied with git apply"
else
  patch -p1 -i "$repo_root/checkpoints/m2/cumulative.patch" > "$tmp_dir/apply.txt" 2>&1
  code=$?
  if [ "$code" -ne 0 ]; then cat "$tmp_dir/apply.txt"; exit 1; fi
  echo "cumulative patch applied with patch"
fi
python3 -B -m unittest tests.test_outputs.CorrelationTests.test_stage_formats_join_one_trace tests.test_outputs.CorrelationTests.test_unpadded_digits_join_and_pad tests.test_outputs.CorrelationTests.test_orphan_spans_excluded_from_stats tests.test_outputs.CorrelationTests.test_unknown_stage_ignored tests.test_outputs.CorrelationTests.test_sampled_out_spans_still_count tests.test_outputs.CorrelationTests.test_dropped_stage_breaks_completeness_not_counts tests.test_outputs.CorrelationTests.test_missing_stage_incomplete tests.test_outputs.CorrelationTests.test_empty_bundle tests.test_outputs.CorrelationTests.test_no_gateway_at_all tests.test_outputs.CorrelationTests.test_completeness_rounding > "$tmp_dir/out.txt" 2>&1
code=$?
tail -n 5 "$tmp_dir/out.txt"
echo "checkpoint_m2_test_exit=$code"

if [ "$code" -ne 0 ]; then
  echo "checkpoint_m2_failed"
  exit 1
fi
echo "checkpoint_m2_ok"
exit 0
