#!/usr/bin/env bash
# Build the standalone dashboard (web/bygg_pages.py) and publish it to the public repository
# coxsackie/grant-rates-sweden-site, which GitHub Pages serves. Only aggregated files from
# results/dashboard/ are included. Each run replaces the site with a single fresh commit.
# Needs the GitHub CLI (gh), logged in.  Usage: web/publicera_pages.sh
set -euo pipefail
cd "$(dirname "$0")/.."
REPO=coxsackie/grant-rates-sweden-site
.venv/bin/python web/bygg_pages.py
cp LICENSE web/site/LICENSE
cat > web/site/README.md <<'MD'
# Grant rates in Swedish research funding

The published dashboard: <https://coxsackie.github.io/grant-rates-sweden-site/>

This repository holds only the built web page. It is generated automatically from the project's code and aggregated results in <https://github.com/coxsackie/grant-rates-sweden>; do not edit it by hand. The page code is under the MIT License (LICENSE). The aggregated data embedded in the page are dedicated to the public domain under CC0 1.0. No row-level data are included.
MD
TMP=$(mktemp -d)
cp -R web/site/. "$TMP"
cd "$TMP"
git init -q -b main
git add -A
git -c user.name="Fotis Papadopoulos" -c user.email="46901048+coxsackie@users.noreply.github.com" \
  commit -qm "Dashboard built $(date +%Y-%m-%d)"
git push -q --force "https://github.com/$REPO.git" main
cd - >/dev/null && rm -rf "$TMP"
echo "Published to https://github.com/$REPO"
