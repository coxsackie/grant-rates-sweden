"""Step 2: build the DuckDB database from the cleaned JSON lines in ../anslag-privat/raw/.

The database is rebuilt from scratch on every run. If the same funder and period
has been fetched on several dates, the most recent file is used.

Usage:
    python src/02_bygg_databas.py            # all raw files
    python src/02_bygg_databas.py --typ sample50
"""
import argparse
import json
import re
from pathlib import Path

import duckdb
import pandas as pd

PROJEKT = Path(__file__).resolve().parents[1]
PRIVAT = PROJEKT.parent / "anslag-privat"
RAW = PRIVAT / "raw"
DB = PRIVAT / "db" / "anslag.duckdb"
LOGG = PROJEKT / "checks" / "korning_log.csv"

SSIF_NIVA1 = {
    "1": "Naturvetenskap", "2": "Teknik", "3": "Medicin och hälsovetenskap",
    "4": "Lantbruksvetenskap och veterinärmedicin", "5": "Samhällsvetenskap", "6": "Humaniora och konst",
}
FILNAMN = re.compile(r"^(\d{4}-\d{2}-\d{2})_([A-Z]+)_([a-z0-9]+)_([\d-]+)\.jsonl$")
# Applicant organisation: the coordinating organisation (see CLAUDE.md, "Lärosäten").
SOKANDE_ROLL = {"SökandeKoordinator", "Koordinator"}


def senaste_filer(typ):
    """Latest file per (funder, type, period)."""
    valda = {}
    for f in sorted(RAW.glob("*.jsonl")):
        m = FILNAMN.match(f.name)
        if not m or (typ and m.group(3) != typ):
            continue
        valda[m.group(2, 3, 4)] = f  # sorted by date, so later files win
    return list(valda.values())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--typ", default=None, help="only files of this type, e.g. sample50 or full")
    args = ap.parse_args()

    ansokan, amne, org, belopp, nyckelord, program = [], [], [], [], [], []
    filer = senaste_filer(args.typ)
    for fil in filer:
        for rad in open(fil, encoding="utf-8"):
            a = json.loads(rad)
            aid = a["ansokan_id"]
            datum = max((b["datum"] for b in a["beslut"] if b.get("datum")), default=None)
            datum = datum[:10] if datum else None
            beviljat = sum(b["belopp"] for b in a["beviljat_belopp"]) if a["beviljat_belopp"] else None
            ansokan.append({
                "ansokan_id": aid, "finansiar": a["finansiar"], "beslutsdatum": datum,
                "beslutsar": int(datum[:4]) if datum else None, "status": a["status"],
                "sokande_kon": a["sokande_kon"], "sokt_belopp": a["sokt_belopp"],
                "beviljat_belopp_totalt": beviljat, "bidragsform": a["bidragsform"], "stodform": a["stodform"],
                "utlysning_titel": a["utlysning_titel"],
                "kategori_finansiar": "; ".join(a["kategori_finansiar"]) or None,
                "titel": a["titel"], "titel_eng": a["titel_eng"], "kallfil": fil.name,
            })
            for i, s in enumerate(a["forskningsamnen"], 1):
                kod = (s.get("kod") or "").strip() or None
                amne.append({"ansokan_id": aid, "ordning": i, "antal_amnen": len(a["forskningsamnen"]),
                             "ssif_kod": kod, "ssif_namn": s.get("namn"),
                             "ssif_niva1": kod[:1] if kod else None,
                             "ssif_niva1_namn": SSIF_NIVA1.get(kod[:1]) if kod else None,
                             "ssif_niva3": kod[:3] if kod and len(kod) >= 3 else None})
            for o in a["organisationer"]:
                org.append({"ansokan_id": aid, **o, "sokande_org": o["roll"] in SOKANDE_ROLL})
            for b in a["beviljat_belopp"]:
                belopp.append({"ansokan_id": aid, "ar": b["ar"], "belopp": b["belopp"]})
            nyckelord += [{"ansokan_id": aid, "nyckelord": n} for n in a["nyckelord"]]
            program += [{"ansokan_id": aid, "program": p} for p in a["program"]]

    DB.parent.mkdir(parents=True, exist_ok=True)
    DB.unlink(missing_ok=True)
    con = duckdb.connect(str(DB))
    tabeller = {"ansokan": ansokan, "amne": amne, "organisation": org,
                "beviljat_belopp": belopp, "nyckelord": nyckelord, "program": program}
    for namn, rader in tabeller.items():
        df = pd.DataFrame(rader)  # noqa: F841 (read by DuckDB below)
        if rader:
            con.execute(f"CREATE TABLE {namn} AS SELECT * FROM df")
    if LOGG.exists():
        con.execute(f"CREATE TABLE korning AS SELECT row_number() OVER () AS lopnr, * FROM read_csv_auto('{LOGG}', types={{'period': 'VARCHAR'}})")
    con.close()
    print(f"{len(filer)} files -> {DB}")
    for namn, rader in tabeller.items():
        print(f"  {namn:16s} {len(rader):7d} rows")


if __name__ == "__main__":
    main()
