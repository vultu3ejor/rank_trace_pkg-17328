#!/bin/sh
# Checkpoint m3 verification in a scratch copy. The workspace is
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

if git apply "$repo_root/checkpoints/m3/cumulative.patch" > "$tmp_dir/apply.txt" 2>&1; then
  echo "cumulative patch applied with git apply"
else
  patch -p1 -i "$repo_root/checkpoints/m3/cumulative.patch" > "$tmp_dir/apply.txt" 2>&1
  code=$?
  if [ "$code" -ne 0 ]; then cat "$tmp_dir/apply.txt"; exit 1; fi
  echo "cumulative patch applied with patch"
fi
python3 -B -m unittest tests.test_outputs.GaugeTests.test_percentile_nearest_rank_not_mean tests.test_outputs.GaugeTests.test_percentile_even_count tests.test_outputs.GaugeTests.test_stage_duration_percentiles tests.test_outputs.GaugeTests.test_threshold_equality_is_inside_budget tests.test_outputs.GaugeTests.test_one_over_threshold_violates tests.test_outputs.GaugeTests.test_custom_thresholds_respected tests.test_outputs.GaugeTests.test_version_counts tests.test_outputs.GaugeTests.test_missing_scoring_version_is_drift tests.test_outputs.GaugeTests.test_expected_version_from_bundle tests.test_outputs.AttributionTests.test_each_cause_attributed_separately tests.test_outputs.AttributionTests.test_overlapping_causes_union_not_sum tests.test_outputs.AttributionTests.test_shortfall_by_cause_and_unexplained > "$tmp_dir/out.txt" 2>&1
code=$?
tail -n 5 "$tmp_dir/out.txt"
echo "checkpoint_m3_test_exit=$code"

if [ "$code" -ne 0 ]; then
  echo "checkpoint_m3_failed"
  exit 1
fi
echo "checkpoint_m3_ok"
exit 0
