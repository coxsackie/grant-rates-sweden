"""Step 5: export publishable aggregate files for the dashboard.

results/dashboard/cube.csv
    Every combination of funder x decision year x university x sex x research area x subject group,
    with '*' meaning "all" for a dimension (GROUP BY CUBE/ROLLUP), so each filter setting on the
    dashboard is exactly one row. Counts are given both by first stated subject and fractionally
    (1/n per stated subject). Cells with fewer than 5 applications are blanked (rule 5).
results/dashboard/funds.csv
    Granted funds (SEK millions) per receiving university x funder x decision year, blanked under 5 grants.
results/dashboard/sex_or.csv
    Odds ratios women vs men per funder, overall and per research area (from 04b_konsskillnader.py).
results/dashboard/labels.csv
    Swedish and English names of research areas and subject groups.
results/dashboard/university_expected.csv
    Observed and expected grants per university (indirect standardisation on call x year x grant form).

No reference numbers, titles or other row-level fields are exported.
"""
import math
from pathlib import Path

import duckdb
import pandas as pd

PROJEKT = Path(__file__).resolve().parents[1]
DB = PROJEKT.parent / "anslag-privat" / "db" / "anslag.duckdb"
UT = PROJEKT / "results" / "dashboard"
CONFIG = PROJEKT / "config"
MIN_N = 5
# The applicant organisation shown as 'larosate': a university (one name per organisation number),
# a region (config/regioner.csv, by organisation number) or a research institute (config/institut.csv,
# matched by name in 02). Institutes that are companies
# (RISE, Swerim, IVL) count only at Vinnova: at Formas, Forte and VR the API leaves out the name of
# 13-30 % of rejected applicant companies but of no granted one, so their grant rates there would be
# too high. Their other applications stay under '_other'.
SOK = """
            SELECT o.ansokan_id, any_value(coalesce(l.namn, r.namn, i.namn)) AS larosate
            FROM organisation o
            JOIN ansokan a USING (ansokan_id)
            LEFT JOIN larosate l ON l.organisationsnummer = o.organisationsnummer
            LEFT JOIN region r ON r.organisationsnummer = o.organisationsnummer
            LEFT JOIN institut i ON i.namn_original = o.namn AND (o.typ <> 'Företag' OR a.finansiar = 'VINNOVA')
            WHERE o.sokande_org AND coalesce(l.namn, r.namn, i.namn) IS NOT NULL GROUP BY 1"""


def main():
    UT.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB), read_only=True)

    # One row per application and stated subject, weighted so that both counting methods sum to
    # one per application; applications without a subject get one row with '_none'.
    con.execute(f"""
        CREATE TEMP TABLE bas AS
        WITH sok AS (
{SOK})
        SELECT a.finansiar, a.beslutsar::VARCHAR AS ar,
               -- '_other': another kind of applicant organisation; '_missing': the API lists no organisation
               -- at all (about 15 % of Formas applications from 2019)
               CASE WHEN s.larosate IS NOT NULL THEN s.larosate
                    WHEN a.ansokan_id IN (SELECT ansokan_id FROM organisation) THEN '_other'
                    ELSE '_missing' END AS larosate,
               CASE a.sokande_kon WHEN 'Kvinna' THEN 'K' WHEN 'Man' THEN 'M' ELSE '_unknown' END AS kon,
               coalesce(m.ssif_niva1, '_none') AS omrade, coalesce(m.ssif_niva3, '_none') AS grupp,
               CASE WHEN m.ordning IS NULL THEN 1.0 ELSE m.vikt_forsta END AS w1,  -- Vinnova: 1/n, see 02
               CASE WHEN m.ordning IS NULL THEN 1.0 ELSE 1.0 / m.antal_amnen END AS wf,
               (a.status = 'Beviljad')::INT AS bev,
               coalesce(a.beviljat_belopp_totalt, 0) / 1e6 AS msek
        FROM ansokan a
        LEFT JOIN sok s USING (ansokan_id)
        LEFT JOIN amne m USING (ansokan_id)
        WHERE a.status IN ('Beviljad', 'Avslagen')""")
    kub = con.execute("""
        SELECT coalesce(finansiar, '*') AS finansiar, coalesce(ar, '*') AS ar,
               coalesce(larosate, '*') AS larosate, coalesce(kon, '*') AS kon,
               coalesce(omrade, '*') AS omrade, coalesce(grupp, '*') AS grupp,
               round(sum(w1), 2) AS n, round(sum(w1 * bev), 2) AS bev,
               round(sum(wf), 2) AS nf, round(sum(wf * bev), 2) AS bevf,
               round(sum(w1 * msek), 1) AS msek, round(sum(wf * msek), 1) AS msekf
        FROM bas
        GROUP BY CUBE (finansiar, ar, larosate, kon), ROLLUP (omrade, grupp)""").df()
    fore = len(kub)
    kub = kub[(kub.n >= MIN_N) | (kub.nf >= MIN_N)].copy()
    # Amounts also need at least 5 grants, or one grant's amount could be read off
    kub.loc[kub.bev < MIN_N, "msek"] = None
    kub.loc[kub.bevf < MIN_N, "msekf"] = None
    kub.loc[kub.n < MIN_N, ["n", "bev", "msek"]] = None
    kub.loc[kub.nf < MIN_N, ["nf", "bevf", "msekf"]] = None
    # n and bev are whole numbers except where Vinnova's 1/n first-subject weights enter (see 02);
    # write whole numbers without a decimal part to keep the file small.
    for c in ("n", "bev"):
        kub[c] = kub[c].map(lambda v: "" if pd.isna(v) else str(int(v)) if v == int(v) else f"{v:.2f}".rstrip("0"))
    kub.sort_values(["finansiar", "ar", "larosate", "kon", "omrade", "grupp"]).to_csv(UT / "cube.csv", index=False)
    print(f"cube.csv: {len(kub):,} rows ({fore - len(kub):,} cells under {MIN_N} dropped), "
          f"{(UT / 'cube.csv').stat().st_size / 1e6:.1f} MB")

    fonder = con.execute("""
        SELECT coalesce(l.namn, r.namn, i.namn) AS larosate, a.finansiar, a.beslutsar::VARCHAR AS ar,
               count(DISTINCT b.ansokan_id) AS bidrag, round(sum(b.belopp) / 1e6, 1) AS msek
        FROM beviljat_belopp b JOIN ansokan a USING (ansokan_id)
        LEFT JOIN larosate l ON l.organisationsnummer = b.organisationsnummer
        LEFT JOIN region r ON r.organisationsnummer = b.organisationsnummer
        LEFT JOIN institut i ON i.namn_original = b.organisation
        WHERE coalesce(l.namn, r.namn, i.namn) IS NOT NULL
        GROUP BY 1, 2, 3""").df()
    fonder.loc[fonder.bidrag < MIN_N, "msek"] = None
    fonder.loc[fonder.bidrag < MIN_N, "bidrag"] = None
    fonder["bidrag"] = fonder.bidrag.astype("Int64")
    fonder.sort_values(["larosate", "finansiar", "ar"]).to_csv(UT / "funds.csv", index=False)
    print(f"funds.csv: {len(fonder):,} rows")
    con.close()

    res = PROJEKT / "results"
    tot = pd.read_csv(res / "sex_differences.csv")
    omr = pd.read_csv(res / "sex_differences_by_area.csv")
    niva1 = pd.read_csv(CONFIG / "ssif2025.csv", dtype=str).query("niva == '1'").set_index("namn").kod
    rader = []
    for r in tot.itertuples():
        rader += [
            {"finansiar": r.finansiar, "omrade": "*", "metod": "crude", "or": r.or_okorr,
             "lag": r.or_okorr_lag, "hog": r.or_okorr_hog, "p": r.p_chi2, "n": r.n_kvinnor + r.n_man},
            {"finansiar": r.finansiar, "omrade": "*", "metod": "within_call", "or": r.or_inom_utlysning,
             "lag": r.or_inom_lag, "hog": r.or_inom_hog, "p": r.p_inom, "n": r.n_kvinnor + r.n_man},
            {"finansiar": r.finansiar, "omrade": "*", "metod": "adjusted", "or": r.or_justerad,
             "lag": r.or_just_lag, "hog": r.or_just_hog, "p": r.p_justerad, "n": r.n_kvinnor + r.n_man}]
    for r in omr.itertuples():
        rader.append({"finansiar": r.finansiar, "omrade": niva1[r.omrade], "metod": "within_call",
                      "or": r.or_inom_utlysning, "lag": r.lag, "hog": r.hog, "p": r.p, "n": r.n})
        rader.append({"finansiar": r.finansiar, "omrade": niva1[r.omrade], "metod": "adjusted",
                      "or": r.or_justerad, "lag": r.just_lag, "hog": r.just_hog, "p": r.p_justerad, "n": r.n})
    pd.DataFrame(rader).round(4).to_csv(UT / "sex_or.csv", index=False)

    exportera_tillagg(res)
    exportera_forvantat()
    exportera_meta()

    sv = pd.read_csv(CONFIG / "ssif2025.csv", dtype=str).query("niva in ['1', '3']")
    en = pd.read_csv(CONFIG / "ssif2025_en.csv", dtype=str).set_index("kod").namn_en
    sv["en"] = sv.kod.map(en)
    assert sv.en.notna().all(), "missing English names"
    sv.rename(columns={"namn": "sv"})[["kod", "niva", "sv", "en"]].to_csv(UT / "labels.csv", index=False)
    print("sex_or.csv, labels.csv written")


def exportera_tillagg(res):
    """Files for the funds, grant-type, interdisciplinarity and competition views (from 04c and the database)."""
    # Funds over time: committed per decision year, paid out per year, typical open-call project grant
    beslut = pd.read_csv(res / "funds_per_decision_year.csv")
    utbet = pd.read_csv(res / "funds_per_payment_year.csv")
    storlek = pd.read_csv(res / "grant_size_open_project_grants.csv")
    rader = []
    for r in beslut.itertuples():
        rader += [{"finansiar": r.finansiar, "ar": r.ar, "matt": "committed", "n": r.beviljade,
                   "lopande": round(r.msek, 1), "fast": round(r.msek_2025, 1)}]
    for r in utbet[(utbet.ar >= 2016) & (utbet.ar <= 2026)].itertuples():
        rader += [{"finansiar": r.finansiar, "ar": r.ar, "matt": "paid", "n": None,
                   "lopande": round(r.msek, 1), "fast": round(r.msek_2025, 1)}]
    for r in storlek[storlek.n >= 20].itertuples():
        rader += [{"finansiar": r.finansiar, "ar": r.ar, "matt": "median_grant", "n": r.n,
                   "lopande": round(r.median_msek, 3), "fast": round(r.median_msek_real, 3)},
                  {"finansiar": r.finansiar, "ar": r.ar, "matt": "median_grant_year", "n": r.n,
                   "lopande": round(r.median_per_ar, 3), "fast": round(r.median_per_ar_real, 3)}]
    # The consumer price index itself, for comparing funds with prices (full years only)
    kpi = pd.read_csv(CONFIG / "kpi.csv").query("manader == 12 and ar >= 2016")
    rader += [{"finansiar": "*", "ar": r.ar, "matt": "kpi", "n": None, "lopande": r.kpi, "fast": None}
              for r in kpi.itertuples()]
    tid = pd.DataFrame(rader)
    tid["n"] = tid.n.astype("Int64")
    tid.to_csv(UT / "funds_time.csv", index=False)

    con = duckdb.connect(str(DB), read_only=True)
    typer = con.execute("""
        SELECT coalesce(finansiar, '*') AS finansiar, coalesce(beslutsar::VARCHAR, '*') AS ar,
               coalesce(CASE sokande_kon WHEN 'Kvinna' THEN 'K' WHEN 'Man' THEN 'M' ELSE '_unknown' END, '*') AS kon,
               coalesce(bidragstyp, '*') AS bidragstyp,
               count(*) AS n, count(*) FILTER (status = 'Beviljad') AS bev,
               round(sum(beviljat_belopp_totalt) / 1e6, 1) AS msek,
               round(median(beviljat_belopp_totalt) / 1e6, 3) AS median_msek
        FROM ansokan WHERE status IN ('Beviljad', 'Avslagen')
        GROUP BY CUBE (finansiar, beslutsar, CASE sokande_kon WHEN 'Kvinna' THEN 'K' WHEN 'Man' THEN 'M' ELSE '_unknown' END, bidragstyp)
        HAVING count(*) >= 5""").df()
    typer.loc[typer.bev < MIN_N, ["msek", "median_msek"]] = None
    typer.sort_values(["finansiar", "ar", "kon", "bidragstyp"]).to_csv(UT / "grant_types.csv", index=False)

    tvar = con.execute("""
        WITH a AS (
            SELECT a.finansiar, a.beslutsar, (a.status = 'Beviljad')::INT AS bev,
                   -- a subject without a group (split SSIF 2011 code) counts as its own group
                   CASE WHEN count(DISTINCT m.ssif_niva1) > 1 THEN 'areas'
                        WHEN count(DISTINCT coalesce(m.ssif_niva3, m.ssif_kod_original)) > 1 THEN 'groups'
                        WHEN count(*) > 1 THEN 'subjects' ELSE 'one' END AS typ
            FROM ansokan a JOIN amne m USING (ansokan_id)
            WHERE a.status IN ('Beviljad', 'Avslagen') GROUP BY a.ansokan_id, 1, 2, 3)
        SELECT coalesce(finansiar, '*') AS finansiar, coalesce(beslutsar::VARCHAR, '*') AS ar, coalesce(typ, '*') AS typ,
               count(*) AS n, sum(bev) AS bev
        FROM a GROUP BY CUBE (finansiar, beslutsar), ROLLUP (typ) HAVING count(*) >= 5""").df()
    tvar.sort_values(["finansiar", "ar", "typ"]).to_csv(UT / "interdisciplinarity.csv", index=False)
    con.close()

    calls = pd.read_csv(res / "calls.csv")
    calls = calls[calls.beslutade >= MIN_N][["finansiar", "ar", "utlysning", "bidragstyp", "beslutade", "beviljade", "msek"]]
    calls["msek"] = calls.msek.round(1).where(calls.beviljade >= MIN_N)
    calls.to_csv(UT / "calls.csv", index=False)
    print(f"funds_time.csv {len(tid)}, grant_types.csv {len(typer)}, interdisciplinarity.csv {len(tvar)}, "
          f"calls.csv {len(calls)} rows")


def byar(o, e, z=1.96):
    """95 % interval for observed / expected, with Byar's approximation to the exact Poisson limits of o."""
    if e <= 0:
        return math.nan, math.nan
    lo = 0.0 if o == 0 else o * (1 - 1 / (9 * o) - z / (3 * math.sqrt(o))) ** 3
    hi = (o + 1) * (1 - 1 / (9 * (o + 1)) + z / (3 * math.sqrt(o + 1))) ** 3
    return lo / e, hi / e


def exportera_forvantat():
    """Expected grant rate per university (indirect standardisation).

    Each application gets the grant rate of everyone who applied in the same call, decision year and
    grant form. A university's expected number of grants is the sum of those rates over its
    applications; observed / expected above 1 means it is granted more often than its mix of calls
    predicts. Per university and funder, and per university and year ('*' = all). At least 20 applications.
    """
    con = duckdb.connect(str(DB), read_only=True)
    df = con.execute(f"""
        WITH sok AS (
{SOK}),
        a AS (
            SELECT a.ansokan_id, a.finansiar, a.beslutsar, (a.status = 'Beviljad')::INT AS bev,
                   avg((a.status = 'Beviljad')::INT) OVER (PARTITION BY a.finansiar, a.beslutsar,
                       regexp_replace(trim(a.utlysning_titel), '\\s+', ' ', 'g'), coalesce(a.bidragsform, '-')) AS p
            FROM ansokan a WHERE a.status IN ('Beviljad', 'Avslagen'))
        SELECT s.larosate, a.finansiar, a.beslutsar::VARCHAR AS ar, a.bev, a.p
        FROM a JOIN sok s USING (ansokan_id)""").df()
    con.close()
    rader = []
    for nycklar in (["larosate", "finansiar"], ["larosate"], ["larosate", "ar"]):
        for k, g in df.groupby(nycklar):
            d = dict(zip(nycklar, k if isinstance(k, tuple) else (k,)))
            n, o, e = len(g), int(g.bev.sum()), float(g.p.sum())
            if n < 20:
                continue
            lo, hi = byar(o, e)
            rader.append({"larosate": d["larosate"], "finansiar": d.get("finansiar", "*"), "ar": d.get("ar", "*"),
                          "n": n, "bev": o, "forvantat": round(e, 2), "kvot": round(o / e, 4) if e else None,
                          "kvot_lag": round(lo, 4), "kvot_hog": round(hi, 4)})
    ut = pd.DataFrame(rader).sort_values(["larosate", "finansiar", "ar"])
    ut.to_csv(UT / "university_expected.csv", index=False)
    print(f"university_expected.csv: {len(ut)} rows")


def exportera_meta():
    """Facts about this data version that the dashboard's texts use (dates, years, shares), so no
    date or share has to be written by hand into the page. One row per key."""
    con = duckdb.connect(str(DB), read_only=True)
    q = lambda sql: con.execute(sql).fetchone()[0]
    hamtad = q("SELECT max(datum) FROM korning WHERE typ = 'full'")
    sista = q("SELECT max(beslutsdatum) FROM ansokan")
    rader = {
        "hamtad": hamtad.isoformat(),
        "sista_beslut": sista.isoformat(),
        "forsta_ar": 2016,
        "sista_ar": q("SELECT max(beslutsar) FROM ansokan"),
        # The year before the fetch is the latest full year (decisions in the fetch year are still coming in)
        "sista_hela_ar": hamtad.year - 1,
        "antal_ansokningar": q("SELECT count(*) FROM ansokan WHERE status IN ('Beviljad', 'Avslagen')"),  # decided only
        "andel_formas_utan_organisation": q("""SELECT avg((NOT EXISTS (SELECT 1 FROM organisation o
            WHERE o.ansokan_id = a.ansokan_id))::INT) FROM ansokan a WHERE finansiar = 'FORMAS'"""),
        "andel_formas_beviljade_utan_belopp": q("""SELECT avg((beviljat_belopp_totalt IS NULL)::INT) FROM ansokan
            WHERE finansiar = 'FORMAS' AND status = 'Beviljad'"""),
        "andel_amnen_ssif2011": q("SELECT avg(omkodad_fran_2011::INT) FROM amne WHERE ssif_kod_original IS NOT NULL"),
        # Research institutes and regions among the 'larosate' values, so the dashboard can list them apart
        "institut": q("SELECT string_agg(DISTINCT namn, '|' ORDER BY namn) FROM institut"),
        "regioner": q("SELECT string_agg(DISTINCT namn, '|' ORDER BY namn) FROM region"),
        "andel_amnen_utan_grupp": q("SELECT avg((ssif_niva3 IS NULL)::INT) FROM amne WHERE ssif_kod_original IS NOT NULL"),
    }
    con.close()
    ut = pd.DataFrame({"nyckel": list(rader), "varde": [round(v, 4) if isinstance(v, float) else v for v in rader.values()]})
    ut.to_csv(UT / "facts.csv", index=False)
    print("facts.csv:", dict(zip(ut.nyckel, ut.varde)))


if __name__ == "__main__":
    main()
