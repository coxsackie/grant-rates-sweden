"""Step 3c: what changed between the two latest full fetches, per funder and decision year.

Compares every application in the latest fetch with the same application (funder + reference
number, matched in memory) in the previous fetch, field by field. Writes only counts per funder
and decision year to checks/andringar/<new>_mot_<old>.csv. Used to decide how many years back
a quick update has to fetch so that no new or corrected information is missed."""
import json
import re
from collections import defaultdict
from pathlib import Path

import pandas as pd

PROJEKT = Path(__file__).resolve().parents[1]
RAW = PROJEKT.parent / "anslag-privat" / "raw"
UT = PROJEKT / "checks" / "andringar"
FILNAMN = re.compile(r"^(\d{4}-\d{2}-\d{2})_([A-Z]+)_full_[\d-]+\.jsonl$")

FALT = {
    "status": lambda a: a.get("status"),
    "beslut": lambda a: sorted(((b.get("datum"), b.get("typ"), b.get("utfall")) for b in a.get("beslut") or []), key=repr),
    "belopp": lambda a: sorted(((b.get("ar"), round(b.get("belopp") or 0), b.get("organisationsnummer"))
                               for b in a.get("beviljat_belopp") or []), key=repr),
    "organisationer": lambda a: sorted(((o.get("roll"), o.get("organisationsnummer"), o.get("namn"))
                                       for o in a.get("organisationer") or []), key=repr),
    "amnen": lambda a: [s.get("kod") for s in a.get("forskningsamnen") or []],
    "kon": lambda a: a.get("sokande_kon"),
    "ovrigt": lambda a: (a.get("titel"), a.get("titel_eng"), a.get("sokt_belopp"), a.get("bidragsform"),
                         a.get("stodform"), a.get("utlysning_titel"), sorted(a.get("nyckelord") or [], key=repr)),
}


def beslutsar(a):
    d = [b.get("datum") for b in a.get("beslut") or [] if b.get("datum")]
    return int(max(d)[:4]) if d else None


def las(datum):
    ut = {}
    for f in RAW.glob(f"{datum}_*_full_*.jsonl"):
        for rad in open(f, encoding="utf-8"):
            a = json.loads(rad)
            if a.get("diarienummer"):
                ut[(a["finansiar"], a["diarienummer"])] = a
    return ut


def main():
    datum = sorted({m.group(1) for f in RAW.glob("*.jsonl") if (m := FILNAMN.match(f.name))})
    if len(datum) < 2:
        print("Needs two full fetches.")
        return
    gammal_d, ny_d = datum[-2], datum[-1]
    gammal, ny = las(gammal_d), las(ny_d)
    print(f"Comparing {ny_d} ({len(ny)} applications) with {gammal_d} ({len(gammal)})")
    rakna = defaultdict(lambda: defaultdict(int))
    for k in set(gammal) | set(ny):
        g, n = gammal.get(k), ny.get(k)
        ar = beslutsar(g or n)
        c = rakna[(k[0], ar)]
        c["i_forra"] += g is not None
        c["i_nya"] += n is not None
        if g is None:
            c["ny_ansokan"] += 1
            continue
        if n is None:
            c["borttagen"] += 1
            continue
        andrad = False
        for namn, f in FALT.items():
            if f(g) != f(n):
                c[namn] += 1
                andrad = True
        if beslutsar(n) != ar:
            c["nytt_beslutsar"] += 1
        c["nagon_andring"] += andrad
    df = pd.DataFrame([{"finansiar": f, "ar": a, **v} for (f, a), v in rakna.items()]).fillna(0)
    kol = ["i_forra", "i_nya", "ny_ansokan", "borttagen", "nagon_andring", *FALT, "nytt_beslutsar"]
    for c in kol:
        if c not in df:
            df[c] = 0
    df = df[["finansiar", "ar", *kol]].astype({c: int for c in kol}).sort_values(["finansiar", "ar"])
    UT.mkdir(parents=True, exist_ok=True)
    df.to_csv(UT / f"{ny_d}_mot_{gammal_d}.csv", index=False)
    with pd.option_context("display.width", 250, "display.max_rows", 200):
        print(df.to_string(index=False))


if __name__ == "__main__":
    main()
