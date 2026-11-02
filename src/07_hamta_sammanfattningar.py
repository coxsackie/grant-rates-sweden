"""Step 7: fetch abstracts of granted applications (rejected ones have none in the APIs).

Used only to validate topic identification from titles and keywords (src/08_ai_identifiering.py).
Abstracts are stored locally and never published. Only the reference number and the two abstract
fields are kept; everything else in the answer is discarded.

Usage:
    python src/07_hamta_sammanfattningar.py --fran 2016 --till 2026
Output: ../anslag-privat/raw/sammanfattningar/<funder>_<year>.jsonl
"""
import argparse
import datetime as dt
import importlib.util
import json
from pathlib import Path

PROJEKT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("hamta", PROJEKT / "src" / "01_hamta.py")
H = importlib.util.module_from_spec(spec)
spec.loader.exec_module(H)
UT = H.RAW / "sammanfattningar"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fran", type=int, default=2016)
    ap.add_argument("--till", type=int, default=dt.date.today().year)
    ap.add_argument("--finansiar", nargs="*", default=list(H.BAS_URL))
    args = ap.parse_args()
    UT.mkdir(parents=True, exist_ok=True)
    for fin in args.finansiar:
        for ar in range(args.fran, args.till + 1):
            fil = UT / f"{fin}_{ar}.jsonl"
            if fil.exists():
                print(f"{fin} {ar}: already fetched")
                continue
            # tillBeslutDatum is exclusive, so the year ends on 1 January of the next year
            bas = {"franBeslutDatum": f"{ar}-01-01", "tillBeslutDatum": f"{ar + 1}-01-01", "status": "Beviljad"}
            rader, offset, total = [], 0, 1
            while offset < total:
                js, total = H.hamta(fin, "/ansokningar", {**bas, "limit": 1000, "offset": offset})
                if not js:
                    break
                for a in js:
                    rader.append({"diarienummer": H.tom(a.get("diarienummer")), "finansiar": fin,
                                  "beskrivning": H.tom(a.get("beskrivning")), "beskrivning_eng": H.tom(a.get("beskrivningEng"))})
                offset += len(js)
            tmp = fil.with_suffix(".tmp")
            with open(tmp, "w", encoding="utf-8") as f:
                for r in rader:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
            tmp.rename(fil)
            med = sum(1 for r in rader if r["beskrivning"] or r["beskrivning_eng"])
            print(f"{fin} {ar}: {len(rader)} of {total} granted, {med} with an abstract", flush=True)


if __name__ == "__main__":
    main()
