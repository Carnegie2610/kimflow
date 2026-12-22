#!/usr/bin/env bash
# Linux: installs what KimFlow needs the first time, then starts it.
set -e
cd "$(dirname "$0")"
PY=""
for c in python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$c" >/dev/null && "$c" -c 'import sys; sys.exit(not (3,10) <= sys.version_info[:2] <= (3,13))'; then PY="$c"; break; fi
done
if [ -z "$PY" ]; then echo "KimFlow needs Python 3.10 to 3.13. Please install it first."; exit 1; fi
if [ ! -x .venv/bin/python ]; then
  echo "First start: setting up KimFlow. This takes a few minutes."
  "$PY" -m venv .venv || { rm -rf .venv; echo "Run 'sudo apt install python3-venv' and try again."; exit 1; }
fi
if ! cmp -s requirements.txt .venv/installed.txt; then
  .venv/bin/python -m pip install --quiet --upgrade pip
  .venv/bin/python -m pip install --quiet -r requirements.txt
  cp requirements.txt .venv/installed.txt
fi
exec .venv/bin/python run.py
