"""Tests of the built database and the published files: internal consistency, agreement with
the API's own totals, counting rules, suppression of small cells, and the dashboard's JavaScript."""
import json
import math
import re
import shutil
import subprocess

import numpy as np
import pandas as pd
import pytest

from conftest import PROJEKT

RES = PROJEKT / "results"
DASH = RES / "dashboard"
MIN_N = 5


def test_every_year_matches_api_total(con):
    api = pd.read_csv(PROJEKT / "checks" / "antal_per_status.csv")
    db = con.execute("SELECT finansiar, beslutsar, count(*) n, count(*) FILTER (status='Beviljad') bev "
                     "FROM ansokan GROUP BY 1, 2").df()
    m = api.merge(db, on=["finansiar", "beslutsar"], how="left")
    # Year totals come from the API's filter on decision date; the database uses the latest decision date,
    # so compare per funder over all years, where both cover the same applications.
    tot = m.groupby("finansiar")[["totalt", "n", "Beviljad", "bev"]].sum()
    assert (tot.totalt == tot.n).all(), tot
    assert (tot.Beviljad == tot.bev).all(), tot


def test_no_duplicates_and_valid_status(con):
    assert con.execute("SELECT count(*) - count(DISTINCT (finansiar, diarienummer)) FROM ansokan").fetchone()[0] == 0
    assert {r[0] for r in con.execute("SELECT DISTINCT status FROM ansokan").fetchall()} <= {"Beviljad", "Avslagen", "Ej beslutad"}


def test_one_applicant_organisation_per_application(con):
    # One Vinnova application (2016) lists only a 'FinansieradOrganisation' of type Ospecificerad: a quirk in the source.
    n = con.execute("""SELECT count(*) FROM (SELECT ansokan_id, count(*) FILTER (sokande_org) k FROM organisation
                       GROUP BY 1) WHERE k <> 1""").fetchone()[0]
    assert n <= 1
    # Applications with no organisation at all are (almost) only Formas, and are labelled '_missing' in the cube
    utan = dict(con.execute("SELECT finansiar, count(*) FROM ansokan WHERE ansokan_id NOT IN "
                            "(SELECT ansokan_id FROM organisation) GROUP BY 1").fetchall())
    assert sum(v for k, v in utan.items() if k != "FORMAS") <= 1
    kub = pd.read_csv(DASH / "cube.csv", dtype={"ar": str, "omrade": str, "grupp": str})
    r = kub[(kub.finansiar == "FORMAS") & (kub.larosate == "_missing") & (kub.ar == "*") & (kub.kon == "*")
            & (kub.omrade == "*") & (kub.grupp == "*")]
    assert len(r) == 1 and r.iloc[0].n == utan.get("FORMAS", 0)


def test_granted_amount_is_sum_of_yearly_amounts(con):
    diff = con.execute("""
        SELECT count(*) FROM ansokan a LEFT JOIN (SELECT ansokan_id, sum(belopp) s FROM beviljat_belopp GROUP BY 1) b
        USING (ansokan_id)
        WHERE coalesce(a.beviljat_belopp_totalt, 0) <> coalesce(b.s, 0)""").fetchone()[0]
    assert diff == 0
    assert con.execute("SELECT count(*) FROM ansokan WHERE status='Avslagen' AND beviljat_belopp_totalt IS NOT NULL").fetchone()[0] == 0


def test_subject_rows_are_consistent(con):
    bad = con.execute("""SELECT count(*) FROM (SELECT ansokan_id, count(*) n, max(antal_amnen) m, min(antal_amnen) mi,
                         count(*) FILTER (ordning = 1) f FROM amne GROUP BY 1) WHERE n <> m OR m <> mi OR f <> 1""").fetchone()[0]
    assert bad == 0
    vikt, appar = con.execute("SELECT sum(1.0 / antal_amnen), count(DISTINCT ansokan_id) FROM amne").fetchone()
    assert vikt == pytest.approx(appar)
    # group and area always follow from the 5-digit code when there is one
    assert con.execute("SELECT count(*) FROM amne WHERE ssif_kod IS NOT NULL AND (ssif_niva3 <> left(ssif_kod, 3) "
                       "OR ssif_niva1 <> left(ssif_kod, 1))").fetchone()[0] == 0


def test_first_subject_weights(con):
    # Vinnova: 1/n per subject (its order is random between fetches); others: 1 for the first subject only
    fel = con.execute("""
        SELECT count(*) FROM amne m JOIN ansokan a USING (ansokan_id)
        WHERE abs(m.vikt_forsta - CASE WHEN a.finansiar = 'VINNOVA' THEN 1.0 / m.antal_amnen
                                       WHEN m.ordning = 1 THEN 1.0 ELSE 0.0 END) > 1e-9""").fetchone()[0]
    assert fel == 0
    # the weights of each application sum to 1
    assert con.execute("SELECT count(*) FROM (SELECT ansokan_id, sum(vikt_forsta) s FROM amne GROUP BY 1) "
                       "WHERE abs(s - 1) > 1e-9").fetchone()[0] == 0


@pytest.fixture(scope="module")
def kub():
    return pd.read_csv(DASH / "cube.csv", dtype={"ar": str, "omrade": str, "grupp": str})


def _rad(kub, **w):
    q = kub
    for d in ("finansiar", "ar", "larosate", "kon", "omrade", "grupp"):
        q = q[q[d] == w.get(d, "*")]
    assert len(q) == 1, w
    return q.iloc[0]


def test_cube_totals_match_database(con, kub):
    for fin, n, bev, ms in con.execute("SELECT finansiar, count(*), count(*) FILTER (status='Beviljad'), "
                                       "sum(beviljat_belopp_totalt) / 1e6 FROM ansokan "
                                       "WHERE status IN ('Beviljad', 'Avslagen') GROUP BY 1").fetchall():
        r = _rad(kub, finansiar=fin)
        assert (r.n, r.bev) == (n, bev)
        assert r.nf == pytest.approx(n) and r.bevf == pytest.approx(bev)
        assert r.msek == pytest.approx(ms, abs=1)


def test_cube_first_and_fractional_add_up_over_areas(kub):
    tot = _rad(kub)
    omr = kub[(kub.finansiar == "*") & (kub.ar == "*") & (kub.larosate == "*") & (kub.kon == "*")
              & (kub.grupp == "*") & (kub.omrade != "*")]
    assert omr.n.sum() == tot.n              # first subject: each application once
    assert omr.nf.sum() == pytest.approx(tot.nf, abs=1)  # fractional: shares add to one per application


def test_cube_groups_add_up_to_area(kub):
    top = kub[(kub.finansiar == "*") & (kub.ar == "*") & (kub.larosate == "*") & (kub.kon == "*")]
    for omr in ["1", "2", "3", "4", "5", "6"]:
        area = top[(top.omrade == omr) & (top.grupp == "*")].iloc[0]
        grp = top[(top.omrade == omr) & (top.grupp != "*")]
        assert grp.nf.sum() == pytest.approx(area.nf, abs=1)
        # first subject: applications whose first subject lacks a group are only in the area row
        assert grp.n.sum() <= area.n + 0.05 * len(grp)  # cells are rounded to 2 decimals (Vinnova weights)


def test_cube_matches_database_for_one_group(con, kub):
    n, nf = con.execute("""SELECT count(*) FILTER (m.ordning = 1), sum(1.0 / m.antal_amnen) FROM ansokan a JOIN amne m
                           USING (ansokan_id) WHERE a.finansiar = 'VR' AND m.ssif_niva3 = '303'
                           AND a.status IN ('Beviljad', 'Avslagen')""").fetchone()
    r = _rad(kub, finansiar="VR", omrade="3", grupp="303")
    assert r.n == n and r.nf == pytest.approx(nf, abs=0.01)


@pytest.mark.parametrize("fil,kolumn", [
    ("cube.csv", "n"), ("cube.csv", "nf"), ("grant_types.csv", "n"), ("interdisciplinarity.csv", "n"),
    ("calls.csv", "beslutade"), ("funds.csv", "bidrag")])
def test_no_small_cells_published(fil, kolumn):
    v = pd.read_csv(DASH / fil)[kolumn].dropna()
    assert (v >= MIN_N).all(), v[v < MIN_N].head()


def test_published_files_contain_no_reference_numbers_or_names(con):
    dnr = {r[0] for r in con.execute("SELECT diarienummer FROM ansokan").fetchall()}
    for fil in list(RES.glob("*.csv")) + list(DASH.glob("*")):
        if fil.suffix not in (".csv", ".html"):
            continue
        text = fil.read_text(encoding="utf-8")
        assert not (set(re.findall(r"\d{4}-\d{5}", text)) & dnr), fil.name
        assert "ORCID" not in text or fil.suffix == ".html", fil.name


def test_crude_and_within_call_odds_ratio(con):
    df = con.execute("""SELECT utlysning_titel u, beslutsar ar, coalesce(bidragsform, '-') f,
                        (sokande_kon = 'Kvinna')::INT k, (status = 'Beviljad')::INT b
                        FROM ansokan WHERE finansiar = 'VR' AND sokande_kon IS NOT NULL""").df()
    res = pd.read_csv(RES / "sex_differences.csv").set_index("finansiar").loc["VR"]
    a = ((df.k == 1) & (df.b == 1)).sum(); b = ((df.k == 1) & (df.b == 0)).sum()
    c = ((df.k == 0) & (df.b == 1)).sum(); d = ((df.k == 0) & (df.b == 0)).sum()
    assert a * d / (b * c) == pytest.approx(res.or_okorr, rel=1e-3)
    # Mantel-Haenszel by hand: sum(a*d/n) / sum(b*c/n) over strata with both sexes
    tal = nam = 0.0
    for _, g in df.groupby(["u", "ar", "f"]):
        if g.k.nunique() < 2:
            continue
        n = len(g)
        a = ((g.k == 1) & (g.b == 1)).sum(); b = ((g.k == 1) & (g.b == 0)).sum()
        c = ((g.k == 0) & (g.b == 1)).sum(); d = ((g.k == 0) & (g.b == 0)).sum()
        tal += a * d / n; nam += b * c / n
    assert tal / nam == pytest.approx(res.or_inom_utlysning, rel=1e-3)


def test_fixed_prices(con):
    kpi = pd.read_csv(PROJEKT / "config" / "kpi.csv").set_index("ar").kpi
    f = pd.read_csv(RES / "funds_per_decision_year.csv")
    r = f[(f.finansiar == "VR") & (f.ar == 2019)].iloc[0]
    ms = con.execute("SELECT sum(beviljat_belopp_totalt) / 1e6 FROM ansokan WHERE finansiar='VR' AND beslutsar=2019").fetchone()[0]
    assert r.msek == pytest.approx(ms, rel=1e-6)
    assert r.msek_2025 == pytest.approx(ms * kpi[2025] / kpi[2019], rel=1e-4)


def test_grant_types_file_matches_cube(kub):
    gt = pd.read_csv(DASH / "grant_types.csv", dtype={"ar": str})
    for fin in ["VR", "FORTE", "FORMAS", "VINNOVA"]:
        r = gt[(gt.finansiar == fin) & (gt.ar == "*") & (gt.kon == "*") & (gt.bidragstyp == "*")].iloc[0]
        assert r.n == _rad(kub, finansiar=fin).n


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_dashboard_rates_calc_matches_python(analys, kub):
    """Runs the page's own JavaScript (the `rates` calc) in node and compares with the Python Wilson interval."""
    html = (DASH / "index.html").read_text(encoding="utf-8")
    m = re.search(r"dash\.calc\('rates', \{.*?fn: (\(cube\) => \{.*?\n    \}),\n  \}\);", html, re.S)
    assert m, "rates calc not found in index.html"
    prov = kub.sample(400, random_state=1).replace({np.nan: None})
    rader = [{k: (None if v is None else str(v)) for k, v in r.items()} for r in prov.to_dict("records")]
    js = f"const fn = {m.group(1)};\nconsole.log(JSON.stringify(fn({json.dumps(rader)})));"
    ut = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
    for r, o in zip(prov.to_dict("records"), ut):
        if r["n"] is None or (isinstance(r["n"], float) and math.isnan(r["n"])):
            assert o["rate"] is None
            continue
        p, lo, hi = analys.wilson(r["bev"], r["n"])
        assert o["rate"] == pytest.approx(p) and o["lo"] == pytest.approx(lo) and o["hi"] == pytest.approx(hi)


@pytest.mark.parametrize("fil,antal,belopp", [
    ("cube.csv", "bev", "msek"), ("cube.csv", "bevf", "msekf"), ("grant_types.csv", "bev", "msek"),
    ("grant_types.csv", "bev", "median_msek"), ("calls.csv", "beviljade", "msek"), ("funds.csv", "bidrag", "msek")])
def test_no_amount_rests_on_fewer_than_five_grants(fil, antal, belopp):
    df = pd.read_csv(DASH / fil)
    assert not (df[belopp].notna() & (df[antal] < MIN_N)).any()


def test_university_funds_table_suppressed(con):
    pub = pd.read_csv(RES / "university_funds_by_funder_msek.csv").set_index("namn")
    bidrag = con.execute("""SELECT l.namn, a.finansiar, count(DISTINCT b.ansokan_id) k FROM beviljat_belopp b
                            JOIN ansokan a USING (ansokan_id) JOIN larosate l ON l.organisationsnummer = b.organisationsnummer
                            GROUP BY 1, 2""").df()
    for r in bidrag[bidrag.k < MIN_N].itertuples():
        assert pd.isna(pub.loc[r.namn, r.finansiar]), (r.namn, r.finansiar)


def test_interdisciplinarity_has_exact_totals(con):
    tv = pd.read_csv(DASH / "interdisciplinarity.csv", dtype={"ar": str})
    for fin, n in con.execute("SELECT a.finansiar, count(DISTINCT a.ansokan_id) FROM ansokan a JOIN amne m USING (ansokan_id) "
                              "WHERE a.status IN ('Beviljad', 'Avslagen') GROUP BY 1").fetchall():
        tot = tv[(tv.finansiar == fin) & (tv.ar == "*") & (tv.typ == "*")].iloc[0]
        assert tot.n == n  # every application with at least one subject


def test_breadth_counts_subjects_without_group(con):
    # an application with two subjects is never classed "one subject", even if a subject lacks a group
    df = con.execute("""SELECT count(*) FROM (SELECT m.ansokan_id FROM amne m JOIN ansokan a USING (ansokan_id)
                        WHERE a.status IN ('Beviljad', 'Avslagen') GROUP BY 1 HAVING count(*) > 1
                        AND count(DISTINCT coalesce(ssif_niva3, ssif_kod_original)) >= 1)""").fetchone()[0]
    tv = pd.read_csv(DASH / "interdisciplinarity.csv", dtype={"ar": str})
    fler = tv[(tv.finansiar == "*") & (tv.ar == "*") & tv.typ.isin(["subjects", "groups", "areas"])].n.sum()
    assert fler == df


def test_price_index_uses_full_years_only():
    kpi = pd.read_csv(PROJEKT / "config" / "kpi.csv")
    from conftest import ladda
    f = ladda("04c_belopp_och_typer.py").kpi_faktor()
    full = kpi[kpi.manader == 12].set_index("ar").kpi
    assert f(2030) == pytest.approx(full[2025] / full.iloc[-1])
    assert f(2019) == pytest.approx(full[2025] / full[2019])


def test_university_expected_consistent():
    ue = pd.read_csv(DASH / "university_expected.csv", keep_default_na=False)
    assert (ue.n >= 20).all()
    k = ue.kvot.astype(float)
    # expected is rounded to 2 decimals, so allow for that rounding when it is small
    assert np.allclose(k, ue.bev / ue.forvantat.astype(float), rtol=2e-3, atol=2e-3)
    assert (ue.kvot_lag.astype(float) <= k + 1e-9).all() and (k <= ue.kvot_hog.astype(float) + 1e-9).all()
    # A university's total over all years equals the sum of its years (no year is below 20 for big ones)
    gu = ue[(ue.larosate == "Göteborgs universitet") & (ue.finansiar == "*")]
    years = gu[gu.ar != "*"]
    tot = gu[gu.ar == "*"].iloc[0]
    assert years.n.sum() == tot.n and years.bev.sum() == tot.bev
    assert years.forvantat.astype(float).sum() == pytest.approx(float(tot.forvantat), abs=0.1)


def test_university_expected_recomputed(con):
    """Recompute expected grants for one university independently, in pandas."""
    a = con.execute("SELECT ansokan_id, finansiar, beslutsar, utlysning_titel, bidragsform, status "
                    "FROM ansokan WHERE status IN ('Beviljad','Avslagen')").df()
    a["bev"] = (a.status == "Beviljad").astype(int)
    a["call"] = a.utlysning_titel.fillna("").str.strip().str.replace(r"\s+", " ", regex=True)
    a["form"] = a.bidragsform.fillna("-")
    a["p"] = a.groupby(["finansiar", "beslutsar", "call", "form"], dropna=False).bev.transform("mean")
    ids = con.execute("SELECT DISTINCT o.ansokan_id FROM organisation o JOIN larosate l "
                      "ON l.organisationsnummer = o.organisationsnummer "
                      "WHERE o.sokande_org AND l.namn ILIKE 'Chalmers%'").df().ansokan_id
    namn = con.execute("SELECT DISTINCT namn FROM larosate WHERE namn ILIKE 'Chalmers%'").fetchone()[0]  # the name can change between fetches
    g = a[a.ansokan_id.isin(ids)]
    ue = pd.read_csv(DASH / "university_expected.csv", keep_default_na=False)
    row = ue[(ue.larosate == namn) & (ue.finansiar == "*") & (ue.ar == "*")].iloc[0]
    assert len(g) == row.n and g.bev.sum() == row.bev
    assert g.p.sum() == pytest.approx(float(row.forvantat), abs=0.05)


def test_research_institutes_shown_apart(con):
    kub = pd.read_csv(DASH / "cube.csv", dtype={"ar": str, "omrade": str, "grupp": str})
    fakta = pd.read_csv(DASH / "facts.csv").set_index("nyckel").varde
    institut = fakta["institut"].split("|")
    assert "RISE Research Institutes of Sweden" in institut
    # every institute has its own row in the cube, and no institute shares a name with a university
    alla = kub[(kub.finansiar == "*") & (kub.ar == "*") & (kub.kon == "*") & (kub.omrade == "*")]
    rise = alla[alla.larosate == "RISE Research Institutes of Sweden"].iloc[0]
    assert rise.n > 3500  # RISE and its subsidiaries as one, Vinnova only (see SOK in 05)
    larosaten = {r[0] for r in con.execute("SELECT namn FROM larosate").fetchall()}
    assert not larosaten & set(institut)
    # institutes that are companies count only at Vinnova
    for namn in ("RISE Research Institutes of Sweden", "Swerim", "IVL Svenska Miljöinstitutet"):
        rader = kub[(kub.larosate == namn) & (kub.ar == "*") & (kub.kon == "*") & (kub.omrade == "*")]
        assert set(rader.finansiar) <= {"*", "VINNOVA"}, namn


def test_regions_shown_apart(con):
    kub = pd.read_csv(DASH / "cube.csv", dtype={"ar": str, "omrade": str, "grupp": str})
    fakta = pd.read_csv(DASH / "facts.csv").set_index("nyckel").varde
    regioner = fakta["regioner"].split("|")
    assert len(regioner) == 21
    alla = kub[(kub.finansiar == "*") & (kub.ar == "*") & (kub.kon == "*") & (kub.omrade == "*")]
    # old county-council names are merged into the region by organisation number
    sthlm = int(alla[alla.larosate == "Region Stockholm"].iloc[0].n)
    n = con.execute("""SELECT count(DISTINCT o.ansokan_id) FROM organisation o JOIN ansokan a USING (ansokan_id)
                       WHERE o.sokande_org AND o.organisationsnummer = '232100-0016'
                       AND a.status IN ('Beviljad', 'Avslagen')""").fetchone()[0]
    assert sthlm == n
    larosaten = {r[0] for r in con.execute("SELECT namn FROM larosate").fetchall()}
    assert not larosaten & set(regioner)
