#!/usr/bin/env bash
# Twice-yearly update (January and July): fetch everything again, rebuild, check and test.
# It does NOT publish the dashboard or push to GitHub; that is done afterwards, after review
# (see docs/update_routine.md).
# Usage: ./update.sh            full update (about 40 minutes)
#        ./update.sh --no-fetch rebuild from the raw files already fetched
set -uo pipefail
cd "$(dirname "$0")"
LOGG=../anslag-privat/logs/update_$(date +%Y-%m-%d_%H%M).log
mkdir -p ../anslag-privat/logs
{
  echo "Update started $(date '+%Y-%m-%d %H:%M')"
  if ./run_all.sh "$@" && .venv/bin/python -m pytest -q; then
    echo "RESULT: OK. Review the local test page web/build/test.html, then publish (docs/update_routine.md)."
  else
    echo "RESULT: FAILED. Do not publish. Read the log above."
    exit 1
  fi
} 2>&1 | tee "$LOGG"
exit "${PIPESTATUS[0]}"
