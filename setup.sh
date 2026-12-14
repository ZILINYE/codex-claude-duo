#!/bin/sh
set -eu
cd "$(dirname "$0")"
for py in python3 python; do
  if command -v "$py" >/dev/null 2>&1 && "$py" -c 'import sys;sys.exit(sys.version_info<(3,10))' 2>/dev/null; then
    exec "$py" -B duo.py setup --login
  fi
done
echo "Please install Python 3.10+ first." >&2
exit 2
