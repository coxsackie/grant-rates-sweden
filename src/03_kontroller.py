"""Step 3: checks after each build. Prints only counts, never row-level data.

1. Fetched counts against x-totalrecords (log)
2. Reasonableness check against funders' own totals (needs a full fetch of 2025)
3. No person fields other than sokande_kon; reference numbers (pattern \\d{4}-\\d{5}) only in the field diarienummer
4. Share of applications without gender, per funder and year
5. No organisation numbers or names for organisation types that may be private persons
"""
import json
import re
import sys
from pathlib import Path

import duckdb
import pandas as pd

PROJEKT = Path(__file__).resolve().parents[1]
PRIVAT = PROJEKT.parent / "anslag-privat"
RAW = PRIVAT / "raw"
DB = PRIVAT / "db" / "anslag.duckdb"

TILLATNA_NYCKLAR = {
    "ansokan_id", "diarienummer", "finansiar", "status", "beslut", "titel", "titel_eng", "sokt_belopp", "sokt_belopp_valuta",
    "sokande_kon", "forskningsamnen", "nyckelord", "bidragsform", "stodform", "utlysning_titel", "program",
    "kategori_finansiar", "organisationer", "beviljat_belopp",
}
FORBJUDNA = {"personer", "namn_person", "ORCID", "orcid", "arbetsgivare", "beskrivning", "beskrivningEng"}
DIARIENR = re.compile(r"\b\d{4}-\d{5}\b")
PERSONNR = re.compile(r"\b(\d{2})?\d{2}(0[1-9]|1[0-2])\d{2}[-+]?\d{4}\b")
ORGNR_TILLATET = {"Universitet och högskolor", "Offentlig förvaltning", "Övriga offentliga organisationer"}
ANONYM_TYP = {"Ideella föreningar, stiftelser, fysiska personer mm", "Ospecificerad"}
FACIT = [  # (funder, call title, applications, granted, decision window or None) from the funders' own statistics (docs/technical.md, section 5)
    ("VR", "Forskningsbidrag Stora utlysningen 2025 (Medicin och hälsa)", 1607, 232, ("2025-10-01", "2025-11-30")),
    ("FORTE", "Projektbidrag 2025", 1019, 73, None),
]

MIN_N = 5
fel = []


def rapport(ok, text):
    print(("  OK   " if ok else "  FAIL ") + text)
    if not ok:
        fel.append(text)


def alla_nycklar(o, ut):
    if isinstance(o, dict):
        for k, v in o.items():
            ut.add(k)
            alla_nycklar(v, ut)
    elif isinstance(o, list):
        for v in o:
            alla_nycklar(v, ut)


def alla_strangar(o):
    if isinstance(o, str):
        yield o
    elif isinstance(o, dict):
        for v in o.values():
            yield from alla_strangar(v)
    elif isinstance(o, list):
        for v in o:
            yield from alla_strangar(v)


def kontrollera_raw():
    print("\n[3] Raw files: fields and reference numbers")
    toppnycklar, nycklar, diarie, n = set(), set(), 0, 0
    for fil in RAW.glob("*.jsonl"):
        for rad in open(fil, encoding="utf-8"):
            a = json.loads(rad)
            n += 1
            toppnycklar |= set(a)
            alla_nycklar(a, nycklar)
            utan_dnr = {k: v for k, v in a.items() if k != "diarienummer"}
            diarie += any(DIARIENR.search(s) for s in alla_strangar(utan_dnr))
    rapport(toppnycklar <= TILLATNA_NYCKLAR, f"{n} applications, only allowed top-level fields")
    rapport(not (nycklar & FORBJUDNA), f"no forbidden fields ({', '.join(sorted(nycklar & FORBJUDNA)) or 'none found'})")
    # Titles written by funders or applicants sometimes cite other cases ("continuation of 2015-03059").
    # Not personal data, and titles are never published, so this is information only.
    print(f"  INFO applications citing a reference number in other text fields (e.g. titles): {diarie}")


def main():
    if not DB.exists():
        sys.exit("No database. Run src/02_bygg_databas.py first.")
    con = duckdb.connect(str(DB), read_only=True)

    print("[1] Counts against x-totalrecords")
    for fin, typ, period, n, tot in con.execute(
            "SELECT finansiar, typ, period, antal_hamtade, x_totalrecords FROM korning "
            "QUALIFY row_number() OVER (PARTITION BY finansiar, typ, period ORDER BY lopnr DESC) = 1 "
            "ORDER BY 1, 2, 3").fetchall():
        forvantat = tot if typ == "full" else min(int(typ.removeprefix("sample")), tot)
        if n != forvantat:
            rapport(False, f"{fin} {typ} {period}: {n} fetched, expected {forvantat} (x-totalrecords {tot})")
    if not [f for f in fel if "expected" in f]:
        rapport(True, "every period has the expected number of applications")

    print("\n[1b] Full years against the year totals in checks/antal_per_status.csv")
    ANTAL = PROJEKT / "checks" / "antal_per_status.csv"
    hela = con.execute("SELECT finansiar, left(period, 4)::INT AS ar FROM korning WHERE typ = 'full' "
                       "GROUP BY 1, 2 HAVING count(DISTINCT period) = 12").fetchall()
    if not hela or not ANTAL.exists():
        print("  SKIP no complete years fetched")
    for fin, ar in hela:
        tot = con.execute(f"SELECT totalt FROM read_csv_auto('{ANTAL}') WHERE finansiar = ? AND beslutsar = ?",
                          [fin, ar]).fetchone()
        n = con.execute("SELECT count(*) FROM ansokan WHERE finansiar = ? AND kallfil LIKE ?",
                        [fin, f"%_{fin}_full_{ar}-%"]).fetchone()[0]
        if tot:
            rapport(n == tot[0], f"{fin} {ar}: {n} applications, year total {tot[0]}")

    print("\n[2] Reasonableness check")
    for fin, titel, n_facit, b_facit, fonster in FACIT:
        full = con.execute("SELECT count(*) FROM korning WHERE finansiar=? AND typ='full' AND period LIKE '2025-%'",
                           [fin]).fetchone()[0]
        if full < 12:
            print(f"  SKIP {fin} '{titel}': needs a full fetch of decision year 2025")
            continue
        fran, till = fonster or ("1900-01-01", "2100-01-01")
        n, b = con.execute("SELECT count(*), count(*) FILTER (status='Beviljad') FROM ansokan WHERE finansiar=? "
                           "AND utlysning_titel=? AND beslutsdatum BETWEEN ? AND ?", [fin, titel, fran, till]).fetchone()
        rapport((n, b) == (n_facit, b_facit), f"{fin} '{titel}'{f', decisions {fran} to {till}' if fonster else ''}: "
                f"{n} applications / {b} granted (expected {n_facit} / {b_facit})")
        if fonster:
            n, b = con.execute("SELECT count(*), count(*) FILTER (status='Beviljad') FROM ansokan "
                               "WHERE finansiar=? AND utlysning_titel=?", [fin, titel]).fetchone()
            print(f"  INFO all decisions for this call: {n} applications / {b} granted")

    kontrollera_raw()
    print("\n[3] Published results (results/): no reference numbers, titles or small cells")
    dnr = {r[0] for r in con.execute("SELECT diarienummer FROM ansokan WHERE diarienummer IS NOT NULL").fetchall()}
    # Application titles copied from a call's name (common at Vinnova) say nothing about the application.
    norm = lambda x: re.sub(r"\s+", " ", x or "").strip()
    utlysningar = " | ".join(norm(r[0]) for r in con.execute("SELECT DISTINCT utlysning_titel FROM ansokan").fetchall())
    titlar = {t for (t,) in con.execute("SELECT titel FROM ansokan WHERE length(titel) > 25").fetchall()
              if norm(t) not in utlysningar}
    for fil in sorted((PROJEKT / "results").rglob("*.csv")):
        text = fil.read_text(encoding="utf-8")
        traff_dnr = sum(1 for m in DIARIENR.findall(text) if m in dnr)
        traff_titel = sum(1 for t in titlar if t in text)
        rapport(traff_dnr == 0 and traff_titel == 0,
                f"{fil.name}: {traff_dnr} reference numbers, {traff_titel} application titles")
    # Small cells: (count column, amount columns that need at least MIN_N grants, grant column)
    SMA = {"cube.csv": [("n", []), ("nf", []), ("bev", ["msek"]), ("bevf", ["msekf"])],
           "grant_types.csv": [("n", []), ("bev", ["msek", "median_msek"])],
           "interdisciplinarity.csv": [("n", [])],
           "calls.csv": [("beslutade", []), ("beviljade", ["msek"])],
           "funds.csv": [("bidrag", ["msek"])]}
    for namn, regler in SMA.items():
        df = pd.read_csv(PROJEKT / "results" / "dashboard" / namn)
        fel_n = 0
        for kol, belopp in regler:
            if not belopp:
                fel_n += int((df[kol].dropna() < MIN_N).sum())
            for b in belopp:
                fel_n += int((df[b].notna() & (df[kol] < MIN_N)).sum())
        rapport(fel_n == 0, f"dashboard/{namn}: {fel_n} cells or amounts resting on fewer than {MIN_N}")

    print("\n[4] Missing gender of main applicant (share)")
    rader = con.execute("SELECT finansiar, beslutsar, count(*), avg((sokande_kon IS NULL)::int) FROM ansokan "
                        "GROUP BY 1, 2 ORDER BY 1, 2").fetchall()
    for fin in sorted({r[0] for r in rader}):
        print(f"  {fin:8s} " + "  ".join(f"{ar}:{andel:.0%}" for f, ar, _, andel in rader if f == fin))

    print("\n[5] Organisations")
    k = con.execute(f"SELECT count(*) FROM organisation WHERE organisationsnummer IS NOT NULL AND typ NOT IN "
                    f"({','.join(repr(t) for t in ORGNR_TILLATET)})").fetchone()[0]
    rapport(k == 0, f"organisation numbers outside public bodies: {k}")
    k = con.execute(f"SELECT count(*) FROM organisation WHERE (namn IS NOT NULL OR organisationsnummer IS NOT NULL) "
                    f"AND typ IN ({','.join(repr(t) for t in ANONYM_TYP)})").fetchone()[0]
    rapport(k == 0, f"names or numbers for types that may be private persons: {k}")
    k = sum(bool(PERSONNR.search(x or "")) for (x,) in con.execute(
        "SELECT organisationsnummer FROM organisation WHERE organisationsnummer IS NOT NULL").fetchall())
    rapport(k == 0, f"stored organisation numbers that look like personal identity numbers: {k}")

    print(f"\n{'ALL CHECKS PASSED' if not fel else f'{len(fel)} CHECK(S) FAILED'}")
    sys.exit(1 if fel else 0)


if __name__ == "__main__":
    main()
