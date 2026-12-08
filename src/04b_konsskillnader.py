"""Step 4b: statistical comparison of grant rates between women and men (main applicant).

Per funder, three estimates of the odds ratio (OR) for being granted, women vs men:
  1. crude: all applications, plus the difference in grant rate (Newcombe CI) and a chi-square test
  2. within call: Mantel-Haenszel OR stratified by call x decision year x grant form, so women and men
     are only compared with applicants for the same kind of grant in the same call and year
     (the fairest comparison; a call such as VR's large call holds several grant forms)
  3. adjusted: logistic regression with decision year, research area (SSIF level 1, first subject)
     and grant type (bidragstyp; programme for Vinnova)
OR > 1 means women are granted more often than men.

Per research area: the within-call OR, and an adjusted OR (decision year and grant type).
Also the crude difference per year.
Output: results/sex_differences*.csv, results/figures/07_*.png, 08_*.png
"""
import math
import warnings
from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import statsmodels.api as sm  # noqa: E402
import statsmodels.formula.api as smf  # noqa: E402
from scipy.stats import chi2_contingency  # noqa: E402
from statsmodels.stats.contingency_tables import StratifiedTable  # noqa: E402
from statsmodels.stats.proportion import confint_proportions_2indep  # noqa: E402

import importlib.util  # noqa: E402

PROJEKT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("analys", PROJEKT / "src" / "04_analys.py")
A = importlib.util.module_from_spec(spec)
spec.loader.exec_module(A)

warnings.filterwarnings("ignore", category=RuntimeWarning)
MIN_BESLUT = 20


def hamta_data():
    con = duckdb.connect(str(A.DB), read_only=True)
    df = con.execute("""
        SELECT a.finansiar, a.beslutsar, a.utlysning_titel AS utlysning,
               (a.sokande_kon = 'Kvinna')::INT AS kvinna, (a.status = 'Beviljad')::INT AS beviljad,
               coalesce(m.omrade, 'Missing') AS omrade,
               coalesce(a.bidragsform, '-') AS bidragsform,
               CASE WHEN a.finansiar = 'VINNOVA' THEN coalesce(p.program, 'Missing') ELSE a.bidragstyp END AS form
        FROM ansokan a
        -- One research area per application. Vinnova's subject order is random (see 02), so a Vinnova
        -- application gets an area only when all its subjects lie in that area, otherwise 'Several areas'.
        LEFT JOIN (SELECT m.ansokan_id,
                          CASE WHEN any_value(a2.finansiar) <> 'VINNOVA'
                               THEN any_value(m.ssif_niva1_namn) FILTER (m.ordning = 1)
                               WHEN count(DISTINCT m.ssif_niva1_namn) = 1 AND count(m.ssif_niva1_namn) = count(*)
                               THEN any_value(m.ssif_niva1_namn)
                               WHEN count(m.ssif_niva1_namn) = 0 THEN NULL
                               ELSE 'Several areas' END AS omrade
                   FROM amne m JOIN ansokan a2 USING (ansokan_id) GROUP BY 1) m ON m.ansokan_id = a.ansokan_id
        LEFT JOIN (SELECT ansokan_id, min(program) AS program FROM program GROUP BY 1) p ON p.ansokan_id = a.ansokan_id
        WHERE a.status IN ('Beviljad', 'Avslagen') AND a.sokande_kon IS NOT NULL""").df()
    con.close()
    return df


def mh(d):
    """Mantel-Haenszel OR stratified by call x year x grant form. Strata need both sexes."""
    tabeller = []
    for _, g in d.groupby(["utlysning", "beslutsar", "bidragsform"]):
        if g.kvinna.nunique() < 2:
            continue
        t = pd.crosstab(g.kvinna, g.beviljad).reindex(index=[1, 0], columns=[1, 0], fill_value=0).values
        tabeller.append(t.astype(float))
    st = StratifiedTable(tabeller)
    lo, hi = st.oddsratio_pooled_confint()
    return st.oddsratio_pooled, lo, hi, st.test_null_odds().pvalue, len(tabeller)


def logit(d, fin, form="beviljad ~ kvinna + C(beslutsar) + C(omrade) + C(form)"):
    # Rare categories make the model unstable; fold them into "Other".
    d = d.copy()
    vanliga = d.form.value_counts()
    d.loc[d.form.map(vanliga) < 50, "form"] = "Other"
    # GLM (iteratively reweighted least squares) is robust to categories where everyone is granted or rejected.
    m = smf.glm(form, data=d, family=sm.families.Binomial()).fit()
    b, se = m.params["kvinna"], m.bse["kvinna"]
    return math.exp(b), math.exp(b - 1.96 * se), math.exp(b + 1.96 * se), m.pvalues["kvinna"]


def okorrigerat(d):
    k, m = d[d.kvinna == 1], d[d.kvinna == 0]
    kb, kn, mb, mn = k.beviljad.sum(), len(k), m.beviljad.sum(), len(m)
    lo, hi = confint_proportions_2indep(kb, kn, mb, mn, method="newcomb")
    tab = np.array([[kb, kn - kb], [mb, mn - mb]])
    oddskvot = (kb * (mn - mb)) / ((kn - kb) * mb)
    se = math.sqrt(sum(1 / x for x in tab.ravel()))
    return {"n_kvinnor": kn, "n_man": mn, "grad_kvinnor": kb / kn, "grad_man": mb / mn,
            "diff_procentenheter": (kb / kn - mb / mn) * 100, "diff_lag": lo * 100, "diff_hog": hi * 100,
            "p_chi2": chi2_contingency(tab)[1],
            "or_okorr": oddskvot, "or_okorr_lag": math.exp(math.log(oddskvot) - 1.96 * se),
            "or_okorr_hog": math.exp(math.log(oddskvot) + 1.96 * se)}


def main():
    df = hamta_data()
    rader, omr_rader, ar_rader = [], [], []
    for fin in A.FINANSIARER:
        d = df[df.finansiar == fin]
        r = {"finansiar": fin, **okorrigerat(d)}
        r["or_inom_utlysning"], r["or_inom_lag"], r["or_inom_hog"], r["p_inom"], r["antal_strata"] = mh(d)
        r["or_justerad"], r["or_just_lag"], r["or_just_hog"], r["p_justerad"] = logit(d, fin)
        rader.append(r)
        for omr, g in d.groupby("omrade"):
            if omr in ("Missing", "Several areas") or min((g.kvinna == 1).sum(), (g.kvinna == 0).sum()) < MIN_BESLUT:
                continue
            o, lo, hi, p, _ = mh(g)
            oj, loj, hij, pj = logit(g, fin, "beviljad ~ kvinna + C(beslutsar) + C(form)")
            omr_rader.append({"finansiar": fin, "omrade": omr, "n": len(g), "or_inom_utlysning": o,
                              "lag": lo, "hog": hi, "p": p,
                              "or_justerad": oj, "just_lag": loj, "just_hog": hij, "p_justerad": pj})
        for ar, g in d.groupby("beslutsar"):
            k, m = g[g.kvinna == 1], g[g.kvinna == 0]
            if min(len(k), len(m)) < MIN_BESLUT:
                continue
            lo, hi = confint_proportions_2indep(k.beviljad.sum(), len(k), m.beviljad.sum(), len(m), method="newcomb")
            ar_rader.append({"finansiar": fin, "beslutsar": ar, "n_kvinnor": len(k), "n_man": len(m),
                             "diff_procentenheter": (k.beviljad.mean() - m.beviljad.mean()) * 100,
                             "lag": lo * 100, "hog": hi * 100})

    res = pd.DataFrame(rader)
    omr = pd.DataFrame(omr_rader)
    per_ar = pd.DataFrame(ar_rader)
    res.to_csv(A.RES / "sex_differences.csv", index=False, float_format="%.4g")
    omr.to_csv(A.RES / "sex_differences_by_area.csv", index=False, float_format="%.4g")
    per_ar.to_csv(A.RES / "sex_differences_by_year.csv", index=False, float_format="%.4g")
    pd.set_option("display.width", 200)
    print(res[["finansiar", "n_kvinnor", "n_man", "grad_kvinnor", "grad_man", "diff_procentenheter", "diff_lag",
               "diff_hog", "p_chi2", "or_inom_utlysning", "or_inom_lag", "or_inom_hog", "p_inom",
               "or_justerad", "or_just_lag", "or_just_hog", "p_justerad"]].round(4).to_string(index=False))

    # Figure 07: forest plot of the three ORs per funder
    fig, ax = plt.subplots(figsize=(8, 4.2))
    typer = [("or_okorr", "or_okorr_lag", "or_okorr_hog", "Crude", "#86b6ef"),
             ("or_inom_utlysning", "or_inom_lag", "or_inom_hog", "Within the same call, year and grant form", "#2a78d6"),
             ("or_justerad", "or_just_lag", "or_just_hog", "Adjusted (year, area, grant type)", "#0d366b")]
    for j, fin in enumerate(A.FINANSIARER):
        r = res[res.finansiar == fin].iloc[0]
        for i, (k, lo, hi, namn, farg) in enumerate(typer):
            y = j + (i - 1) * 0.22
            ax.plot([r[lo], r[hi]], [y, y], color=farg, lw=2, alpha=0.6)
            ax.plot(r[k], y, "o", color=farg, ms=7, mec="#fcfcfb", mew=1.5, label=namn if j == 0 else None)
    ax.axvline(1, color=A.TEXT2, lw=0.8, ls=":")
    ax.set_yticks(range(4), [A.NAMN[f] for f in A.FINANSIARER])
    ax.invert_yaxis()
    ax.set_xscale("log")
    ax.set_xticks([0.8, 0.9, 1, 1.1, 1.2], ["0.8", "0.9", "1", "1.1", "1.2"])
    ax.minorticks_off()
    ax.set_xlabel("Odds ratio for being granted, women vs men (95 % CI). > 1 favours women")
    ax.grid(axis="y", visible=False)
    ax.legend(ncol=3, loc="upper left", bbox_to_anchor=(0, -0.2), fontsize=8)
    A.titel(ax, "Sex differences in grant rate",
            "All decided applications 2016–Oct 2026, gender of main applicant.")
    A.spara(fig, "07_sex_differences_odds_ratio")

    # Figure 08: difference in grant rate per year
    fig, axs = plt.subplots(1, 4, figsize=(11, 3.4), sharey=True)
    for ax, fin in zip(axs, A.FINANSIARER):
        d = per_ar[per_ar.finansiar == fin]
        ax.fill_between(d.beslutsar, d.lag, d.hog, color=A.FARG[fin], alpha=0.2, lw=0)
        ax.plot(d.beslutsar, d.diff_procentenheter, color=A.FARG[fin], lw=2, marker="o", ms=3)
        ax.axhline(0, color=A.TEXT2, lw=0.8, ls=":")
        ax.set_title(A.NAMN[fin], loc="left", fontsize=10, color=A.TEXT)
        ax.set_xticks([2016, 2020, 2024], ["2016", "2020", "2024"])
    axs[0].set_ylabel("Women minus men (percentage points)")
    fig.suptitle("Difference in grant rate between women and men, per decision year", x=0.01, ha="left",
                 fontsize=12, fontweight="bold", color=A.TEXT)
    fig.text(0.01, 0.88, "Crude difference with 95 % Newcombe CI. Above zero: women granted more often.",
             fontsize=9, color=A.TEXT2)
    fig.tight_layout(rect=(0, 0, 1, 0.88))
    fig.savefig(A.FIG / "08_sex_difference_per_year.png")
    plt.close(fig)
    print("  08_sex_difference_per_year.png")
    print(omr.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
