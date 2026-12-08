"""Step 2: build the DuckDB database from the cleaned JSON lines in ../anslag-privat/raw/.

The database is rebuilt from scratch on every run. If the same funder and period
has been fetched on several dates, the most recent file is used.

Research subjects are recoded to SSIF 2025 with SCB's key (config/, see src/00_ssif.py).
Codes from SSIF 2011 that map to several SSIF 2025 subjects keep only the levels
that are unambiguous (area and, where possible, group).

Usage:
    python src/02_bygg_databas.py                 # full fetches (default)
    python src/02_bygg_databas.py --typ sample50  # a sample
"""
import argparse
import json
import re
from collections import defaultdict
from pathlib import Path

import duckdb
import pandas as pd

PROJEKT = Path(__file__).resolve().parents[1]
PRIVAT = PROJEKT.parent / "anslag-privat"
RAW = PRIVAT / "raw"
DB = PRIVAT / "db" / "anslag.duckdb"
LOGG = PROJEKT / "checks" / "korning_log.csv"
CONFIG = PROJEKT / "config"

FILNAMN = re.compile(r"^(\d{4}-\d{2}-\d{2})_([A-Z]+)_([a-z0-9]+)_([\d-]+)\.jsonl$")
# Applicant organisation: the coordinating organisation (see docs/technical.md, section 4).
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


def ladda_ssif():
    namn = pd.read_csv(CONFIG / "ssif2025.csv", dtype=str).set_index("kod").namn.to_dict()
    nyckel = defaultdict(set)
    for r in pd.read_csv(CONFIG / "ssif2011_till_2025.csv", dtype=str).itertuples():
        if isinstance(r.ssif2025, str):
            nyckel[r.ssif2011].add(r.ssif2025)
    return namn, nyckel


def omkoda(kod, namn, nyckel):
    """Return (ssif2025 code or None, level-3 code or None, level-1 code or None, recoded?)."""
    if not kod:
        return None, None, None, False
    if kod in namn:
        return kod, kod[:3] if len(kod) >= 3 else None, kod[:1], False
    mal = {m for m in nyckel.get(kod, ()) if len(m) == len(kod)}
    if len(mal) == 1:
        m = mal.pop()
        return m, m[:3] if len(m) >= 3 else None, m[:1], True
    grupper = {m[:3] for m in mal}
    if len(grupper) == 1:
        return None, grupper.pop(), kod[:1], True
    # Split across groups, or merged without a listed target: keep the original group
    # if it still exists in SSIF 2025 and is one of the targets (or there are no targets).
    egen = kod[:3]
    if egen in namn and (egen in grupper or not grupper):
        return None, egen, kod[:1], True
    return None, None, kod[:1], True


def ladda_bidragstyper():
    kat = pd.read_csv(CONFIG / "bidragsform_kategori.csv", dtype=str).fillna("")
    kat = {r.bidragsform: (r.kategori, r.karriarfas or None) for r in kat.itertuples()}
    oppna = {r.finansiar: re.compile(r.monster) for r in pd.read_csv(CONFIG / "oppna_utlysningar.csv").itertuples()}
    return kat, oppna


def bidragstyp(finansiar, bidragsform, utlysning, kat, oppna):
    """Grant type for reporting: open or targeted project grants, career grants by phase, and other forms.
    Rules are in config/bidragsform_kategori.csv and config/oppna_utlysningar.csv."""
    if finansiar == "VINNOVA":
        return "vinnova", None
    namn = re.sub(r"\s+", " ", re.sub(r"^\[Inaktiv\]\s*", "", bidragsform or "")).strip()
    namn = re.sub(r"\s+20\d\d$", "", namn)
    kategori, fas = kat.get(namn, ("okand", None))
    if kategori == "projekt":
        titel = re.sub(r"\s+", " ", utlysning or "").strip()
        return ("projekt_oppen" if oppna[finansiar].search(titel) else "projekt_riktad"), None
    if kategori == "karriar":
        return f"karriar_{fas}", fas
    return kategori, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--typ", default="full", help="file type to build from: full (default) or e.g. sample50; 'all' mixes types")
    args = ap.parse_args()
    ssif_namn, ssif_nyckel = ladda_ssif()
    kat, oppna = ladda_bidragstyper()

    ansokan, amne, org, belopp, nyckelord, program, kategori = [], [], [], [], [], [], []
    filer = senaste_filer(None if args.typ == "all" else args.typ)
    sedda, dubbletter = set(), 0
    for fil in filer:
        for rad in open(fil, encoding="utf-8"):
            a = json.loads(rad)
            # Adjacent periods overlap by one day (see 01_hamta.perioder); keep the first copy.
            nyckel_dnr = (a["finansiar"], a.get("diarienummer"))
            if a.get("diarienummer") and nyckel_dnr in sedda:
                dubbletter += 1
                continue
            sedda.add(nyckel_dnr)
            aid = a["ansokan_id"]
            datum = max((b["datum"] for b in a["beslut"] if b.get("datum")), default=None)
            datum = datum[:10] if datum else None
            beviljat = sum(b["belopp"] for b in a["beviljat_belopp"]) if a["beviljat_belopp"] else None
            ansokan.append({
                "ansokan_id": aid, "diarienummer": a.get("diarienummer"), "finansiar": a["finansiar"],
                "beslutsdatum": datum, "beslutsar": int(datum[:4]) if datum else None, "status": a["status"],
                "sokande_kon": a["sokande_kon"], "sokt_belopp": a["sokt_belopp"],
                "sokt_belopp_valuta": a.get("sokt_belopp_valuta"),
                "beviljat_belopp_totalt": beviljat, "bidragsform": a["bidragsform"], "stodform": a["stodform"],
                "utlysning_titel": a["utlysning_titel"],
                "bidragstyp": bidragstyp(a["finansiar"], a["bidragsform"], a["utlysning_titel"], kat, oppna)[0],
                "karriarfas": bidragstyp(a["finansiar"], a["bidragsform"], a["utlysning_titel"], kat, oppna)[1],
                "titel": a["titel"], "titel_eng": a["titel_eng"], "kallfil": fil.name,
            })
            amnen = a["forskningsamnen"]
            # Vinnova's API returns the subjects in an order that changes from day to day (checked
            # 2026-12-08), so its order carries no meaning: every Vinnova subject gets weight 1/n in
            # the "first subject" count, the same as the fractional count. Other funders: 1 for the first.
            vinnova = a["finansiar"] == "VINNOVA"
            for i, s in enumerate(amnen, 1):
                original = (s.get("kod") or "").strip() or None
                kod, niva3, niva1, omkodad = omkoda(original, ssif_namn, ssif_nyckel)
                amne.append({"ansokan_id": aid, "ordning": i, "antal_amnen": len(amnen),
                             "vikt_forsta": 1.0 / len(amnen) if vinnova else float(i == 1),
                             "ssif_kod_original": original, "ssif_namn_original": s.get("namn"),
                             "omkodad_fran_2011": omkodad,
                             "ssif_kod": kod, "ssif_namn": ssif_namn.get(kod),
                             "ssif_niva3": niva3, "ssif_niva3_namn": ssif_namn.get(niva3),
                             "ssif_niva1": niva1, "ssif_niva1_namn": ssif_namn.get(niva1)})
            for o in a["organisationer"]:
                org.append({"ansokan_id": aid, **o, "sokande_org": o["roll"] in SOKANDE_ROLL})
            for b in a["beviljat_belopp"]:
                belopp.append({"ansokan_id": aid, "ar": b["ar"], "belopp": b["belopp"],
                               "organisation": b.get("organisation"),
                               "organisationsnummer": b.get("organisationsnummer"),
                               "organisation_typ": b.get("organisation_typ")})
            nyckelord += [{"ansokan_id": aid, "nyckelord": n} for n in a["nyckelord"]]
            program += [{"ansokan_id": aid, "program": p} for p in a["program"]]
            kategori += [{"ansokan_id": aid, "kategori": k} for k in a["kategori_finansiar"]]

    DB.parent.mkdir(parents=True, exist_ok=True)
    DB.unlink(missing_ok=True)
    con = duckdb.connect(str(DB))
    tabeller = {"ansokan": ansokan, "amne": amne, "organisation": org, "beviljat_belopp": belopp,
                "nyckelord": nyckelord, "program": program, "kategori_finansiar": kategori}
    for namn, rader in tabeller.items():
        df = pd.DataFrame(rader)  # noqa: F841 (read by DuckDB below)
        if rader:
            con.execute(f"CREATE TABLE {namn} AS SELECT * FROM df")
    con.execute("ALTER TABLE ansokan ALTER beslutsdatum TYPE DATE")
    # One name per university: the name used in the most recent decision (names vary in spelling over time).
    con.execute("""CREATE TABLE larosate AS
        SELECT organisationsnummer, arg_max(namn, beslutsdatum) AS namn FROM (
            SELECT o.organisationsnummer, o.namn, a.beslutsdatum FROM organisation o JOIN ansokan a USING (ansokan_id)
            WHERE o.typ = 'Universitet och högskolor' AND o.organisationsnummer IS NOT NULL
            UNION ALL
            SELECT b.organisationsnummer, b.organisation, a.beslutsdatum FROM beviljat_belopp b JOIN ansokan a USING (ansokan_id)
            WHERE b.organisation_typ = 'Universitet och högskolor' AND b.organisationsnummer IS NOT NULL)
        GROUP BY 1""")
    # Research institutes shown next to the universities (config/institut.csv): a regular expression
    # per institute on the organisation name, so that e.g. RISE's subsidiaries and older names
    # (SP, Innventia, SICS) count as one. Institutes are matched by name because companies keep
    # no organisation number (rule 3).
    con.execute(f"""CREATE TABLE institut AS
        WITH m AS (SELECT * FROM read_csv('{CONFIG / "institut.csv"}', header = true, all_varchar = true)),
        n AS (SELECT namn FROM organisation UNION SELECT organisation FROM beviljat_belopp)
        SELECT DISTINCT n.namn AS namn_original, m.namn
        FROM n JOIN m ON regexp_matches(n.namn, m.monster)""")
    # Regions (formerly county councils), by organisation number from config/regioner.csv, so that
    # old names (landsting) and units (e.g. a region's centre for clinical research) count as one.
    con.execute(f"CREATE TABLE region AS SELECT * FROM read_csv('{CONFIG / 'regioner.csv'}', header = true, all_varchar = true)")
    dubbla = con.execute("SELECT namn_original FROM institut GROUP BY 1 HAVING count(*) > 1").fetchall()
    assert not dubbla, f"organisation names matching several institutes: {dubbla}"
    if LOGG.exists():
        con.execute(f"CREATE TABLE korning AS SELECT row_number() OVER () AS lopnr, * "
                    f"FROM read_csv_auto('{LOGG}', types={{'period': 'VARCHAR'}})")
    con.close()
    print(f"{len(filer)} files -> {DB} ({dubbletter} duplicates from overlapping periods removed)")
    for namn, rader in tabeller.items():
        print(f"  {namn:18s} {len(rader):7d} rows")
    if amne:
        a = pd.DataFrame(amne)
        print(f"  subjects recoded from SSIF 2011: {a.omkodad_fran_2011.mean():.1%}; "
              f"without 5-digit SSIF 2025 code: {a.ssif_kod.isna().mean():.1%}; "
              f"without group: {a.ssif_niva3.isna().mean():.1%}")


if __name__ == "__main__":
    main()
