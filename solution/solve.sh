#!/bin/sh
# Apply one solution patch to a checkout of the starting baseline.
# Usage: sh solution/solve.sh [target_dir]
# Set ALT=1 to apply the alternative implementation patch.
set -eu
script_dir=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
target_dir=${1:-$(dirname "$script_dir")}
if [ "${ALT:-0}" = "1" ]; then
  patch_file="$script_dir/alt_impl.patch"
  label="alt_impl"
else
  patch_file="$script_dir/reference.patch"
  label="reference"
fi
cd "$target_dir"
if git apply "$patch_file" 2>/dev/null; then
  echo "$label patch applied with git apply"
else
  patch -p1 -i "$patch_file"
  echo "$label patch applied with patch"
fi
