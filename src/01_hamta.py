"""Step 1: fetch applications from the GDP APIs and write cleaned JSON lines.

Personal data and protected organisation details are removed in memory,
before anything is written to disk (see "Grundregler för data" in CLAUDE.md).
The application's reference number (diarienummer) is kept.

Usage:
    python src/01_hamta.py --finansiar VR --fran 2016 --till 2026 --sample 50
    python src/01_hamta.py --finansiar VR --fran 2025 --till 2025          # full, month by month

Output: ../anslag-privat/raw/<run date>_<funder>_<label>.jsonl
Log:    checks/korning_log.csv (counts only)
"""
import argparse
import csv
import datetime as dt
import json
import math
import os
import random
import subprocess
import sys
import time
import uuid
import warnings
from collections import defaultdict
from pathlib import Path

warnings.filterwarnings("ignore", message=".*OpenSSL.*")
import requests  # noqa: E402
from dotenv import dotenv_values  # noqa: E402

PROJEKT = Path(__file__).resolve().parents[1]
PRIVAT = PROJEKT.parent / "anslag-privat"
RAW = PRIVAT / "raw"
LOGG = PROJEKT / "checks" / "korning_log.csv"

BAS_URL = {
    "VR": "https://api.vr.se/gdp_vr",
    "FORTE": "https://api.forte.se/gdp_forte",
    "FORMAS": "https://api.formas.se/gdp_formas",
    "VINNOVA": "https://api.vinnova.se/gdp_vinnova",
}
PAUS = 0.4  # seconds between calls; VR fails on parallel or rapid calls

HUVUDSOKANDE = {"SökandeAnsvarigPerson", "AnsvarigPerson"}
# Rule 3: organisation numbers kept only for public bodies.
ORGNR_TILLATET = {"Universitet och högskolor", "Offentlig förvaltning", "Övriga offentliga organisationer"}
# Types that may refer to private persons: neither name nor number is kept.
ANONYM_TYP = {"Ideella föreningar, stiftelser, fysiska personer mm", "Ospecificerad"}


def nyckel(finansiar):
    env = dotenv_values(PRIVAT / ".env")
    k = (env.get(finansiar) or "").strip()
    if not k:
        sys.exit(f"Missing key {finansiar}= in {PRIVAT / '.env'}")
    return k


def hamta(finansiar, sokvag, params, forsok=6):
    """GET with exponential backoff. Returns (json, x-totalrecords)."""
    url = BAS_URL[finansiar] + sokvag
    for i in range(forsok):
        try:
            r = requests.get(url, headers={"Authorization": nyckel(finansiar)}, params=params, timeout=180)
            if r.status_code == 200:
                time.sleep(PAUS)
                return r.json(), int(r.headers.get("x-totalrecords", -1))
        except requests.RequestException as e:
            if i == forsok - 1:
                raise
            print(f"  network error ({type(e).__name__}), retrying", flush=True)
        else:
            if r.status_code not in (429, 500, 502, 503, 504):
                r.raise_for_status()  # 401, 403, 404 and the like: retrying will not help
        vanta = 2 ** i * 2
        print(f"  HTTP error, waiting {vanta}s", flush=True)
        time.sleep(vanta)
    raise RuntimeError(f"Gave up on {sokvag} {params}")


def tom(v):
    """'Ej öppna data' means withheld: treat as missing."""
    if v is None:
        return None
    if isinstance(v, str) and (v.strip() == "" or v.strip().lower() == "ej öppna data"):
        return None
    return v


def namn_lista(lst, falt="namn"):
    return [tom(x.get(falt)) for x in (lst or []) if tom(x.get(falt))]


def ser_ut_som_personnummer(orgnr):
    """Swedish legal-entity numbers have digits 3-4 >= 20; personal numbers have a month 01-12."""
    siffror = "".join(c for c in (orgnr or "") if c.isdigit())
    if len(siffror) == 12:
        siffror = siffror[2:]
    return len(siffror) == 10 and 1 <= int(siffror[2:4]) <= 12


def rensa_organisation(o):
    typ = tom(o.get("typ"))
    orgnr = tom(o.get("organisationsnummer"))
    ut = {"roll": tom(o.get("roll")), "typ": typ, "lan": tom(o.get("lan")), "landskod": tom(o.get("landskod")),
          "namn": tom(o.get("namn")), "organisationsnummer": None}
    if typ in ANONYM_TYP or (typ == "Företag" and ser_ut_som_personnummer(orgnr)):
        ut["namn"] = None  # possible private person or sole trader
    elif typ in ORGNR_TILLATET:
        ut["organisationsnummer"] = orgnr
    return ut


def rensa(a, finansiar, finansiering):
    """Keep only allowed fields. `a` is the raw application, discarded after this call."""
    kon = None
    for p in a.get("personer") or []:
        if p.get("roll") in HUVUDSOKANDE:
            kon = tom(p.get("kon"))
            break
    if kon not in ("Man", "Kvinna"):
        kon = None
    beslut = [{"datum": tom(b.get("datum")), "typ": tom(b.get("typ")), "utfall": tom(b.get("utfall"))}
              for b in a.get("beslut") or []]
    bf = a.get("bidragsform") or {}
    return {
        "ansokan_id": str(uuid.uuid4()),
        "diarienummer": tom(a.get("diarienummer")),
        "finansiar": finansiar,
        "status": tom(a.get("status")),
        "beslut": beslut,
        "titel": tom(a.get("titel")),
        "titel_eng": tom(a.get("titelEng")),
        "sokt_belopp": tom(a.get("soktBelopp")),
        "sokt_belopp_valuta": tom(a.get("soktBeloppValuta")),
        "sokande_kon": kon,
        "forskningsamnen": [{"kod": tom(x.get("kod")), "namn": tom(x.get("namn"))} for x in a.get("forskningsamnen") or []],
        "nyckelord": namn_lista(a.get("nyckelord")),
        "bidragsform": tom(bf.get("namn")),
        "stodform": tom((bf.get("stodform") or {}).get("namn")),
        "utlysning_titel": tom((a.get("utlysning") or {}).get("titel")),
        "program": namn_lista(a.get("program"), "titel"),
        "kategori_finansiar": namn_lista(a.get("kategoriseringFinansiar")),
        "organisationer": [rensa_organisation(o) for o in a.get("organisationer") or []],
        "beviljat_belopp": finansiering,
    }


def ladda_finansierade(finansiar):
    """All funded activities for a funder, keyed on diarienummer (used for full fetches)."""
    cache, offset, total = defaultdict(list), 0, 1
    while offset < total:
        js, total = hamta(finansiar, "/finansieradeaktiviteter", {"limit": 1000, "offset": offset})
        if not js:
            break
        for x in js:
            cache[x.get("diarienummer")].append(x)
        offset += len(js)
    print(f"  {sum(map(len, cache.values()))} funded activities loaded", flush=True)
    return cache


def finansiering_for(finansiar, diarienummer, statistik, cache=None):
    """Granted amount per year and receiving organisation from /finansieradeaktiviteter."""
    if cache is None:
        js, _ = hamta(finansiar, "/finansieradeaktiviteter", {"diarienummer": diarienummer, "limit": 10})
        traffar = [x for x in js if x.get("diarienummer") == diarienummer]
    else:
        traffar = cache.get(diarienummer, [])
    statistik["fa_traff" if traffar else "fa_saknas"] += 1
    per_ar_org = defaultdict(float)
    orgs = {}
    for x in traffar:
        for f in x.get("beslutadFinansiering") or []:
            belopp = tom(f.get("belopp"))
            if f.get("ar") is None or belopp is None:
                continue
            o = rensa_organisation(f.get("finansieradOrganisation") or {})
            nyckel_org = (o["namn"], o["organisationsnummer"], o["typ"])
            orgs[nyckel_org] = o
            per_ar_org[(int(f["ar"]), nyckel_org)] += float(belopp)
    if traffar and not per_ar_org:
        statistik["fa_utan_belopp"] += 1
    return [{"ar": ar, "belopp": b, "organisation": orgs[k]["namn"], "organisationsnummer": orgs[k]["organisationsnummer"],
             "organisation_typ": orgs[k]["typ"]} for (ar, k), b in sorted(per_ar_org.items(), key=lambda t: t[0][0])]


def bearbeta(finansiar, ratt, statistik, sedda, cache=None):
    ut = []
    for a in ratt:
        d = a.get("diarienummer")
        if d in sedda:
            statistik["dubblett"] += 1
            continue
        sedda.add(d)
        fin = finansiering_for(finansiar, d, statistik, cache) if a.get("status") == "Beviljad" else []
        ut.append(rensa(a, finansiar, fin))
    return ut


def kodversion():
    try:
        h = subprocess.run(["git", "-C", str(PROJEKT), "rev-parse", "--short", "HEAD"],
                           capture_output=True, text=True).stdout.strip()
        dirty = subprocess.run(["git", "-C", str(PROJEKT), "status", "--porcelain", "src"],
                               capture_output=True, text=True).stdout.strip()
        return (h or "none") + ("+local" if dirty else "")
    except OSError:
        return "unknown"


def logga(rad):
    """Append a row; if the columns changed, rewrite the log with the union of columns."""
    rader = list(csv.DictReader(open(LOGG, newline=""))) if LOGG.exists() else []
    falt = list(dict.fromkeys([*(rader[0] if rader else {}), *rad]))
    with open(LOGG, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=falt, restval="")
        w.writeheader()
        w.writerows(rader + [rad])


def perioder(fran, till, sample):
    """(from, to, label). The API treats tillBeslutDatum as exclusive (decisions on that
    day are left out), so each period ends on the first day of the next period.
    Possible overlaps are removed on diarienummer when the database is built."""
    if sample:
        return [(f"{y}-01-01", f"{y + 1}-01-01", str(y)) for y in range(fran, till + 1)]
    ut = []
    for y in range(fran, till + 1):
        for m in range(1, 13):
            start = dt.date(y, m, 1)
            slut = dt.date(y + (m == 12), m % 12 + 1, 1)
            ut.append((start.isoformat(), slut.isoformat(), f"{y}-{m:02d}"))
    return ut


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--finansiar", required=True, choices=list(BAS_URL))
    ap.add_argument("--fran", type=int, required=True, help="first decision year")
    ap.add_argument("--till", type=int, required=True, help="last decision year")
    ap.add_argument("--sample", type=int, default=0, help="random applications per year (0 = all)")
    ap.add_argument("--seed", type=int, default=2026)
    args = ap.parse_args()

    RAW.mkdir(parents=True, exist_ok=True)
    LOGG.parent.mkdir(parents=True, exist_ok=True)
    idag = dt.date.today().isoformat()
    rng = random.Random(f"{args.seed}-{args.finansiar}")
    version = kodversion()
    cache = None if args.sample else ladda_finansierade(args.finansiar)

    for fran, till, etikett in perioder(args.fran, args.till, args.sample):
        typ = f"sample{args.sample}" if args.sample else "full"
        fil = RAW / f"{idag}_{args.finansiar}_{typ}_{etikett}.jsonl"
        if fil.exists():
            print(f"{etikett}: already fetched, skipping ({fil.name})")
            continue
        bas = {"franBeslutDatum": fran, "tillBeslutDatum": till}
        _, total = hamta(args.finansiar, "/ansokningar", {**bas, "limit": 1, "offset": 0})
        statistik, sedda, poster = defaultdict(int), set(), []
        if args.sample:
            # 10 random blocks of 5 spread over the year (API order is not random).
            block = 5
            # Block starts stop one block before the end, so every block is full.
            mojliga = range(0, max(total - block, 0) + 1, block)
            starter = sorted(rng.sample(mojliga, min(math.ceil(args.sample / block), len(mojliga)))) if total else []
            for s in starter:
                ratt, _ = hamta(args.finansiar, "/ansokningar", {**bas, "limit": block, "offset": s})
                poster += bearbeta(args.finansiar, ratt, statistik, sedda)
        else:
            offset = 0
            while offset < total:
                ratt, _ = hamta(args.finansiar, "/ansokningar", {**bas, "limit": 1000, "offset": offset})
                if not ratt:
                    break
                poster += bearbeta(args.finansiar, ratt, statistik, sedda, cache)
                offset += len(ratt)
        tmp = fil.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            for p in poster:
                f.write(json.dumps(p, ensure_ascii=False) + "\n")
        tmp.rename(fil)  # file only appears when complete, so an interrupted run resumes here
        rad = {"datum": idag, "finansiar": args.finansiar, "period": etikett, "typ": typ,
               "antal_hamtade": len(poster), "x_totalrecords": total,
               "beviljade": sum(p["status"] == "Beviljad" for p in poster),
               "fa_traff": statistik["fa_traff"], "fa_saknas": statistik["fa_saknas"],
               "fa_utan_belopp": statistik["fa_utan_belopp"],
               "dubbletter": statistik["dubblett"], "kodversion": version}
        logga(rad)
        print(f"{etikett}: {len(poster)} of {total} (granted {rad['beviljade']}, not found {rad['fa_saknas']}, no amounts {rad['fa_utan_belopp']})", flush=True)


if __name__ == "__main__":
    main()
