#!/usr/bin/env bash
# Recreate the whole pipeline: reference tables, fetch, build, check, analyse, export.
# Needs ../anslag-privat/.env with VR=, FORTE=, FORMAS=, VINNOVA= (keys from gdphub.se).
# Usage: ./run_all.sh            everything (fetch takes about 40 minutes)
#        ./run_all.sh --no-fetch  rebuild and analyse from the raw files already fetched
set -euo pipefail
cd "$(dirname "$0")"
PY=.venv/bin/python
FRAN=2016
TILL=$(date +%Y)

$PY src/00_ssif.py
$PY src/00_kpi.py
if [ "${1:-}" != "--no-fetch" ]; then
  for f in VR FORTE FORMAS VINNOVA; do
    $PY src/01_hamta.py --finansiar "$f" --fran "$FRAN" --till "$TILL"
  done
  $PY src/01b_rakna_status.py --fran "$FRAN" --till "$TILL"
  $PY src/07_hamta_sammanfattningar.py --fran "$FRAN" --till "$TILL"
fi
$PY src/02_bygg_databas.py --typ full
$PY src/03_kontroller.py
$PY src/04_analys.py
$PY src/04b_konsskillnader.py
$PY src/04c_belopp_och_typer.py
$PY src/08_ai_identifiering.py
$PY src/05_exportera.py
$PY src/06_kodbok.py
$PY src/03_kontroller.py   # again, now covering the exported files
