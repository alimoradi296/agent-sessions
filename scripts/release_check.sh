#!/usr/bin/env sh
# Local release gate (stdlib only). Exit non-zero on failure.
set -eu
cd "$(dirname "$0")/.."
python3 scripts/check_public_surface.py
python3 -m unittest discover -s tests -q
python3 -m agent_sessions --version