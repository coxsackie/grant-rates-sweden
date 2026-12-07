"""Build a local test page for the dashboard in web/build/: the page files, d3, and a small stand-in
for the artifact runtime (window.dash) with the CSV files from results/dashboard/ embedded.
Open with:  cd web/build && python3 -m http.server 8799  ->  http://127.0.0.1:8799/test.html"""
import json
import shutil
from pathlib import Path

WEB = Path(__file__).resolve().parent
DASH = WEB.parent / "results" / "dashboard"
UT = WEB / "build"

UT.mkdir(exist_ok=True)
for f in (WEB / "page").iterdir():
    if f.name != "index.html":
        shutil.copy(f, UT / f.name)
shutil.copy(WEB / "vendor" / "d3.min.js", UT / "d3.min.js")
raw = {f.stem: f.read_text(encoding="utf-8") for f in sorted(DASH.glob("*.csv"))}
sida = (WEB / "page" / "index.html").read_text(encoding="utf-8").replace('<meta name="dash-one-writer">', "")
mall = (WEB / "harness_template.html").read_text(encoding="utf-8")
(UT / "test.html").write_text(mall.replace("__RAW__", json.dumps(raw)).replace("__PAGE__", sida), encoding="utf-8")
print(f"built {UT / 'test.html'} with {len(raw)} data files")
