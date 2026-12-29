#!/bin/sh
# Apply the reference fix in either the repository layout or the container
# layout where the application is mounted at /app and this script at
# /solution. Standard library only, no git or patch binary required.
set -eu
SCRIPT_DIR=$(CDPATH= cd "$(dirname "$0")" && pwd)
if [ -d "$SCRIPT_DIR/../environment/app" ]; then
  python3 "$SCRIPT_DIR/apply_patch.py" --root "$SCRIPT_DIR/.." "$SCRIPT_DIR/reference.patch"
elif [ -d /app/rank_trace_pkg ]; then
  python3 "$SCRIPT_DIR/apply_patch.py" --root /app --strip-prefix environment/app/ "$SCRIPT_DIR/reference.patch"
else
  echo "application directory not found" >&2
  exit 1
fi
echo "reference solution applied"
