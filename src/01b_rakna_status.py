"""Step 1b: exact number of applications per funder, decision year and status.

Uses only the x-totalrecords header (limit=1), so it is fast and stores no
row-level data. Output is an aggregate table that may be published.

Usage:
    python src/01b_rakna_status.py --fran 2016 --till 2026
Output: checks/antal_per_status.csv
"""
import argparse
import csv
import datetime as dt
import importlib.util
from pathlib import Path

PROJEKT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("hamta", PROJEKT / "src" / "01_hamta.py")
hamta_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hamta_mod)

UT = PROJEKT / "checks" / "antal_per_status.csv"
STATUS = ("Beviljad", "Avslagen", "Ej beslutad")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fran", type=int, default=2016)
    ap.add_argument("--till", type=int, default=dt.date.today().year)
    args = ap.parse_args()
    rader = []
    for fin in hamta_mod.BAS_URL:
        for ar in range(args.fran, args.till + 1):
            bas = {"franBeslutDatum": f"{ar}-01-01", "tillBeslutDatum": f"{ar + 1}-01-01", "limit": 1}
            rad = {"finansiar": fin, "beslutsar": ar}
            for s in STATUS:
                _, rad[s] = hamta_mod.hamta(fin, "/ansokningar", {**bas, "status": s})
            _, rad["totalt"] = hamta_mod.hamta(fin, "/ansokningar", bas)
            rad["hamtad"] = dt.date.today().isoformat()
            rader.append(rad)
            print(fin, ar, {k: rad[k] for k in (*STATUS, "totalt")}, flush=True)
    with open(UT, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rader[0]))
        w.writeheader()
        w.writerows(rader)
    print(f"-> {UT}")


if __name__ == "__main__":
    main()
