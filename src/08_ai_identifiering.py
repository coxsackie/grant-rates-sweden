"""Step 8: identify AI-related applications and check what titles and keywords miss, using abstracts.

Signals (term list in config/ai_termer.csv, strong terms unless stated):
  T  title (Swedish or English)
  K  the applicant's keywords (VR, Formas and partly Forte; Vinnova has none)
  S  research subject SSIF 2011 10207/10208 (computer vision and robotics; language technology).
     SSIF 2025 10210 Artificial intelligence is not used: it exists only from decision year 2025,
     so it would make the signal incomparable over time.
  U  the call title is about AI
  M  medium-tier term (AI inside a word, e.g. SecureAI) in the title or keywords; reported separately
  A  the abstract (Swedish or English); only granted applications have one

The abstract is the reference: an application whose abstract uses a strong AI term but has no
title or keyword signal is "missed". A single passing mention in an abstract is weaker evidence
than repeated use, so results are given for at least 1 and at least 2 mentions.

Abstracts are read locally from ../anslag-privat/raw/sammanfattningar/ and never written out.
Output: results/ai_validation.csv, results/ai_validation_per_year.csv, results/ai_missed_terms.csv
"""
import json
import re
from pathlib import Path

import duckdb
import pandas as pd

PROJEKT = Path(__file__).resolve().parents[1]
PRIVAT = PROJEKT.parent / "anslag-privat"
DB = PRIVAT / "db" / "anslag.duckdb"
SAMMANF = PRIVAT / "raw" / "sammanfattningar"
RES = PROJEKT / "results"


def termer(niva):
    t = pd.read_csv(PROJEKT / "config" / "ai_termer.csv").query("niva == @niva")
    return [(r.term, re.compile(r.monster, 0 if r.versaler == "ja" else re.I)) for r in t.itertuples()]


def traffar(text, lista):
    """Names of the terms that occur in the text, and the total number of occurrences."""
    if not text:
        return [], 0
    namn, antal = [], 0
    for term, rx in lista:
        n = len(rx.findall(text))
        if n:
            namn.append(term)
            antal += n
    return namn, antal


def main():
    stark, svag, mellan = termer("stark"), termer("svag"), termer("mellan")
    con = duckdb.connect(str(DB), read_only=True)
    a = con.execute("""
        SELECT a.ansokan_id, a.diarienummer, a.finansiar, a.beslutsar, a.status,
               coalesce(a.titel, '') || ' | ' || coalesce(a.titel_eng, '') AS titel, a.utlysning_titel,
               (SELECT string_agg(n.nyckelord, ' | ') FROM nyckelord n WHERE n.ansokan_id = a.ansokan_id) AS nyckelord,
               EXISTS (SELECT 1 FROM amne m WHERE m.ansokan_id = a.ansokan_id
                       AND m.ssif_kod_original IN ('10207', '10208')) AS ssif_ai
        FROM ansokan a""").df()
    con.close()

    abstr = {}
    for fil in SAMMANF.glob("*.jsonl"):
        for rad in open(fil, encoding="utf-8"):
            r = json.loads(rad)
            text = " | ".join(x for x in (r["beskrivning"], r["beskrivning_eng"]) if x)
            if r["diarienummer"] and text:
                abstr[(r["finansiar"], r["diarienummer"])] = text

    a["T"] = a.titel.map(lambda x: bool(traffar(x, stark)[0]))
    a["T_svag"] = a.titel.map(lambda x: bool(traffar(x, svag)[0]))
    a["K"] = a.nyckelord.map(lambda x: bool(traffar(x, stark)[0]))
    a["S"] = a.ssif_ai
    a["U"] = a.utlysning_titel.map(lambda x: bool(traffar(x, stark)[0]))
    a["M"] = a.titel.map(lambda x: bool(traffar(x, mellan)[0])) | a.nyckelord.map(lambda x: bool(traffar(x, mellan)[0]))
    a["har_abstract"] = [(f, d) in abstr for f, d in zip(a.finansiar, a.diarienummer)]
    traff = [traffar(abstr.get((f, d)), stark) for f, d in zip(a.finansiar, a.diarienummer)]
    a["A_termer"] = [t for t, _ in traff]
    a["A_antal"] = [n for _, n in traff]
    a["TK"] = a["T"] | a["K"]
    a["TKS"] = a["T"] | a["K"] | a["S"]
    a["TKSU"] = a["T"] | a["K"] | a["S"] | a["U"]
    a["TKSM"] = a["TKS"] | a["M"]
    a["TKSUM"] = a["TKSU"] | a["M"]

    bev = a[(a.status == "Beviljad") & a.har_abstract]
    print(f"Granted applications: {(a.status == 'Beviljad').sum():,}; with an abstract: {len(bev):,} "
          f"({len(bev) / (a.status == 'Beviljad').sum():.1%})")

    rader, per_ar, missade = [], [], []
    for fin, g in list(bev.groupby("finansiar")) + [("ALL", bev)]:
        for min_n in (1, 2):
            ref = g.A_antal >= min_n
            rad = {"finansiar": fin, "abstract_min_mentions": min_n, "granted_with_abstract": len(g), "ai_by_abstract": int(ref.sum())}
            for sig in ("T", "TK", "TKS", "TKSM", "TKSU", "TKSUM"):
                hit = g[sig]
                rad[f"found_{sig}"] = int((ref & hit).sum())
                rad[f"recall_{sig}"] = (ref & hit).sum() / ref.sum() if ref.sum() else None
                rad[f"signal_{sig}"] = int(hit.sum())
                rad[f"signal_{sig}_abstract_silent"] = int((hit & (g.A_antal == 0)).sum())
            rad["missed_TKSU"] = int((ref & ~g.TKSU).sum())
            rad["missed_TKSU_caught_by_weak_title_term"] = int((ref & ~g.TKSU & g.T_svag).sum())
            rader.append(rad)
        if fin != "ALL":
            for ar, h in g.groupby("beslutsar"):
                ref = h.A_antal >= 1
                per_ar.append({"finansiar": fin, "ar": ar, "granted_with_abstract": len(h), "ai_by_abstract": int(ref.sum()),
                               "recall_T": (ref & h["T"]).sum() / ref.sum() if ref.sum() else None,
                               "recall_TKSU": (ref & h.TKSU).sum() / ref.sum() if ref.sum() else None})
    for _, r in bev[(bev.A_antal >= 1) & ~bev.TKSU].iterrows():
        for t in r.A_termer:
            missade.append({"finansiar": r.finansiar, "term": t, "mentions": r.A_antal})

    res = pd.DataFrame(rader)
    res.round(4).to_csv(RES / "ai_validation.csv", index=False)
    pd.DataFrame(per_ar).round(4).to_csv(RES / "ai_validation_per_year.csv", index=False)
    m = pd.DataFrame(missade)
    termtab = m.groupby("term").agg(missed_applications=("term", "size"), median_mentions=("mentions", "median")).sort_values(
        "missed_applications", ascending=False).reset_index()
    termtab.to_csv(RES / "ai_missed_terms.csv", index=False)

    pd.set_option("display.width", 250)
    print("\nRecall of title (T), title+keywords (TK) and all signals (TKSU) against strong AI terms in the abstract:")
    print(res[["finansiar", "abstract_min_mentions", "granted_with_abstract", "ai_by_abstract", "recall_T", "recall_TK", "recall_TKS", "recall_TKSM", "recall_TKSU", "recall_TKSUM",
               "missed_TKSU", "missed_TKSU_caught_by_weak_title_term", "signal_TKSU", "signal_TKSU_abstract_silent"]].round(3).to_string(index=False))
    print("\nTerms in the abstracts of missed applications:")
    print(termtab.to_string(index=False))
    pa = pd.DataFrame(per_ar)
    print("\nRecall per year (abstract >= 1 mention), all signals:")
    print(pa.pivot(index="ar", columns="finansiar", values="recall_TKSU").round(2).to_string())
    print("\nAI by abstract (>= 1 mention) per year, share of granted:")
    pa["andel"] = pa.ai_by_abstract / pa.granted_with_abstract
    print(pa.pivot(index="ar", columns="finansiar", values="andel").round(3).to_string())
    return a, abstr


if __name__ == "__main__":
    main()
