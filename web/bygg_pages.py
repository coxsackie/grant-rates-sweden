"""Build the standalone GitHub Pages version of the dashboard in web/site/: the same page and data as the
local test page (web/bygg_testsida.py), plus a title, a description and the anonymous GoatCounter
visitor count (web/goatcounter.html). Only aggregated files from results/dashboard/ are included.
Preview:  cd web/site && python3 -m http.server 8797  ->  http://127.0.0.1:8797/"""
import json
import shutil
from pathlib import Path

WEB = Path(__file__).resolve().parent
DASH = WEB.parent / "results" / "dashboard"
UT = WEB / "site"

HEAD = """<html lang="sv">
<title>Beviljandegrad i svensk forskningsfinansiering | Grant rates in Swedish research funding</title>
<meta name="description" content="Beviljandegrad per forskningsområde, lärosäte och kön hos VR, Forte, Formas och Vinnova från 2016. Grant rates by research area, university and sex at four Swedish research funders.">
"""

if UT.exists():
    shutil.rmtree(UT)
UT.mkdir()
for f in (WEB / "page").iterdir():
    if f.name != "index.html":
        shutil.copy(f, UT / f.name)
shutil.copy(WEB / "vendor" / "d3.min.js", UT / "d3.min.js")
raw = {f.stem: f.read_text(encoding="utf-8") for f in sorted(DASH.glob("*.csv"))}
sida = (WEB / "page" / "index.html").read_text(encoding="utf-8").replace('<meta name="dash-one-writer">', "")
mall = (WEB / "harness_template.html").read_text(encoding="utf-8")
html = mall.replace("__RAW__", json.dumps(raw)).replace("__PAGE__", sida)
forsta = "<!doctype html>"
assert html.startswith(forsta)
gc = (WEB / "goatcounter.html").read_text(encoding="utf-8").strip()
html = forsta + "\n" + HEAD + html[len(forsta):] + "\n" + gc + "\n"
(UT / "index.html").write_text(html, encoding="utf-8")
(UT / ".nojekyll").write_text("")  # serve the files as they are
print(f"built {UT / 'index.html'} with {len(raw)} data files")
