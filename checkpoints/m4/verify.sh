#!/bin/sh
# Checkpoint m4 verification in a scratch copy. The workspace is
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

if git apply "$repo_root/checkpoints/m4/cumulative.patch" > "$tmp_dir/apply.txt" 2>&1; then
  echo "cumulative patch applied with git apply"
else
  patch -p1 -i "$repo_root/checkpoints/m4/cumulative.patch" > "$tmp_dir/apply.txt" 2>&1
  code=$?
  if [ "$code" -ne 0 ]; then cat "$tmp_dir/apply.txt"; exit 1; fi
  echo "cumulative patch applied with patch"
fi
python3 -B -m unittest tests.test_outputs tests.test_service tests.test_anti_cheat > "$tmp_dir/out.txt" 2>&1
code=$?
tail -n 5 "$tmp_dir/out.txt"
echo "checkpoint_m4_test_exit=$code"

if [ "$code" -ne 0 ]; then
  echo "checkpoint_m4_failed"
  exit 1
fi
echo "checkpoint_m4_ok"
exit 0
