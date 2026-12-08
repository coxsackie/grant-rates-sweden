"""Step 4c: granted amounts over time, grant types and career stages, interdisciplinarity, and competition per call.

A. Granted funds: total per decision year (commitments) and per payment year, and the amount per grant,
   in current prices and in fixed 2025 prices (consumer price index, config/kpi.csv).
B. Grant types (config/bidragsform_kategori.csv, config/oppna_utlysningar.csv): open project grants,
   targeted project calls, career grants by stage, and other forms. Grant rate, size and sex differences.
C. Interdisciplinarity: applications whose stated subjects span several subject groups or research areas.
D. Competition per call: applications, grant rate and size of every call and year.

Grants without an amount in the API (mostly Formas from 2019) are left out of amount figures.
Output: results/*.csv, results/figures/11_* to 18_*.png
"""
import importlib.util
import math
from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from statsmodels.stats.contingency_tables import StratifiedTable  # noqa: E402

PROJEKT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("analys", PROJEKT / "src" / "04_analys.py")
A = importlib.util.module_from_spec(spec)
spec.loader.exec_module(A)

BASAR = 2025
TYPNAMN = {
    "projekt_oppen": "Project grants, open call", "projekt_riktad": "Project grants, targeted call",
    "karriar_postdok": "Career: postdoc", "karriar_tidig": "Career: early (establishment)",
    "karriar_mellan": "Career: mid (consolidation)", "karriar_senior": "Career: senior",
    "miljo": "Research environments, programmes", "samverkan": "Networks, conferences, guests",
    "innovation": "Innovation, utilisation", "infrastruktur": "Infrastructure, journals",
    "kommunikation": "Communication", "vinnova": "Vinnova programmes",
}
TYPORDNING = list(TYPNAMN)


def kpi_faktor():
    """Factor to fixed BASAR prices. Only full years of the index are used; later years use the latest full year."""
    kpi = pd.read_csv(PROJEKT / "config" / "kpi.csv")
    kpi = kpi[kpi.manader == 12].set_index("ar").kpi
    bas = kpi[BASAR]
    return lambda ar: bas / kpi.get(ar, kpi.iloc[-1])


def mh_or(df, grupp, exponering):
    """Mantel-Haenszel OR for exposure (bool column) on being granted, stratified by `grupp` columns."""
    tabeller = []
    for _, g in df.groupby(grupp):
        if g[exponering].nunique() < 2:
            continue
        t = pd.crosstab(g[exponering], g.beviljad).reindex(index=[True, False], columns=[1, 0], fill_value=0).values
        tabeller.append(t.astype(float))
    st = StratifiedTable(tabeller)
    lo, hi = st.oddsratio_pooled_confint()
    return st.oddsratio_pooled, lo, hi, st.test_null_odds().pvalue


def belopp(con):
    fakt = kpi_faktor()
    # A1: commitments per decision year
    d = con.execute("""
        SELECT finansiar, beslutsar AS ar, count(*) AS beviljade, count(beviljat_belopp_totalt) AS med_belopp,
               sum(beviljat_belopp_totalt) / 1e6 AS msek,
               median(beviljat_belopp_totalt) / 1e6 AS median_msek, avg(beviljat_belopp_totalt) / 1e6 AS medel_msek
        FROM ansokan WHERE status = 'Beviljad' GROUP BY 1, 2 ORDER BY 1, 2""").df()
    d["faktor"] = d.ar.map(fakt)
    for c in ("msek", "median_msek", "medel_msek"):
        d[c + f"_{BASAR}"] = d[c] * d.faktor
    d.drop(columns="faktor").round(3).to_csv(A.RES / "funds_per_decision_year.csv", index=False)

    # A2: disbursements per payment year (what is paid out each calendar year)
    u = con.execute("""
        SELECT a.finansiar, b.ar, sum(b.belopp) / 1e6 AS msek
        FROM beviljat_belopp b JOIN ansokan a USING (ansokan_id)
        WHERE b.ar >= 2016 GROUP BY 1, 2 ORDER BY 1, 2""").df()
    u[f"msek_{BASAR}"] = u.msek * u.ar.map(fakt)
    u.round(1).to_csv(A.RES / "funds_per_payment_year.csv", index=False)

    # A3: amount per grant and per grant-year for open project grants (comparable over time)
    p = con.execute("""
        SELECT a.finansiar, a.beslutsar AS ar, a.bidragstyp, a.beviljat_belopp_totalt / 1e6 AS msek,
               (SELECT count(DISTINCT b.ar) FROM beviljat_belopp b WHERE b.ansokan_id = a.ansokan_id) AS ar_langd
        FROM ansokan a WHERE a.status = 'Beviljad' AND a.beviljat_belopp_totalt > 0""").df()
    p["msek_real"] = p.msek * p.ar.map(fakt)
    p["per_ar"] = p.msek / p.ar_langd.clip(lower=1)
    p["per_ar_real"] = p.msek_real / p.ar_langd.clip(lower=1)
    proj = (p[p.bidragstyp.isin(["projekt_oppen", "vinnova"])]
            .groupby(["finansiar", "ar"]).agg(n=("msek", "size"), median_msek=("msek", "median"),
                                              median_msek_real=("msek_real", "median"),
                                              median_per_ar=("per_ar", "median"),
                                              median_per_ar_real=("per_ar_real", "median"),
                                              median_ar=("ar_langd", "median")).reset_index())
    proj[proj.n >= A.MIN_N].round(3).to_csv(A.RES / "grant_size_open_project_grants.csv", index=False)

    # Figure 11: total commitments per decision year, current vs fixed prices
    fig, axs = plt.subplots(1, 2, figsize=(11, 4.2), sharey=True)
    for ax, (kol, rub) in zip(axs, [("msek", "Current prices"), (f"msek_{BASAR}", f"Fixed {BASAR} prices (CPI)")]):
        tab = d.pivot(index="ar", columns="finansiar", values=kol).reindex(columns=A.FINANSIARER).fillna(0) / 1000
        botten = np.zeros(len(tab))
        for f in A.FINANSIARER:
            ax.bar(tab.index, tab[f], bottom=botten, color=A.FARG[f], width=0.7, edgecolor="#fcfcfb", lw=1, label=A.NAMN[f])
            botten += tab[f].values
        for x, v in zip(tab.index, botten):
            ax.text(x, v + 0.2, f"{v:.1f}", ha="center", fontsize=7.5, color=A.TEXT2)
        ax.set_title(rub, loc="left", fontsize=10, color=A.TEXT)
        ax.set_xticks(range(2016, 2027, 2))
        ax.grid(axis="x", visible=False)
    axs[0].set_ylabel("SEK billion granted")
    axs[0].legend(ncol=4, loc="upper left", bbox_to_anchor=(0, -0.1))
    fig.suptitle("Granted funds per decision year (whole grant period)", x=0.01, ha="left", fontsize=12,
                 fontweight="bold", color=A.TEXT)
    fig.text(0.01, 0.9, "Amounts committed in the year of the decision. 2016 incomplete, 2026 Jan–Oct. "
             "Formas underestimated from 2019 (22 % of grants lack amounts).", fontsize=9, color=A.TEXT2)
    fig.tight_layout(rect=(0, 0, 1, 0.9))
    fig.savefig(A.FIG / "11_funds_per_decision_year.png")
    plt.close(fig)

    # Figure 12: paid out per calendar year, fixed prices
    fig, ax = plt.subplots(figsize=(8, 4.4))
    tab = u.pivot(index="ar", columns="finansiar", values=f"msek_{BASAR}").reindex(columns=A.FINANSIARER).fillna(0) / 1000
    tab = tab.loc[2016:2025]
    botten = np.zeros(len(tab))
    for f in A.FINANSIARER:
        ax.bar(tab.index, tab[f], bottom=botten, color=A.FARG[f], width=0.7, edgecolor="#fcfcfb", lw=1, label=A.NAMN[f])
        botten += tab[f].values
    for x, v in zip(tab.index, botten):
        ax.text(x, v + 0.15, f"{v:.1f}", ha="center", fontsize=8, color=A.TEXT2)
    ax.set_ylabel(f"SEK billion, {BASAR} prices")
    ax.set_xticks(tab.index)
    ax.grid(axis="x", visible=False)
    ax.legend(ncol=4, loc="upper left", bbox_to_anchor=(0, -0.1))
    A.titel(ax, "Funds paid out per calendar year",
            f"Yearly amounts of grants decided from 2016, in fixed {BASAR} prices (CPI). Early years lack payments "
            "of grants decided before 2016, so the rise to about 2019 is partly built in.")
    A.spara(fig, "12_funds_per_payment_year")

    # Figure 13: median open project grant, per grant and per year of funding, current and fixed prices
    fig, axs = plt.subplots(1, 2, figsize=(11, 4.2))
    for f in A.FINANSIARER:
        g = proj[(proj.finansiar == f) & (proj.n >= 20)]
        axs[0].plot(g.ar, g.median_msek, color=A.FARG[f], lw=1.2, ls=":", marker="o", ms=2)
        axs[0].plot(g.ar, g.median_msek_real, color=A.FARG[f], lw=2, marker="o", ms=3.5, label=A.NAMN[f])
        axs[1].plot(g.ar, g.median_per_ar_real, color=A.FARG[f], lw=2, marker="o", ms=3.5, label=A.NAMN[f])
    axs[0].set_title(f"Per grant (solid: {BASAR} prices, dotted: current)", loc="left", fontsize=10, color=A.TEXT)
    axs[1].set_title(f"Per year of funding, {BASAR} prices", loc="left", fontsize=10, color=A.TEXT)
    for ax in axs:
        ax.set_ylabel("SEK million (median)")
        ax.set_xticks(range(2016, 2027, 2))
        ax.set_ylim(0, None)
    axs[0].legend(ncol=4, loc="upper left", bbox_to_anchor=(0, -0.1))
    fig.suptitle("Size of a typical grant: open-call project grants (Vinnova: all grants)", x=0.01, ha="left",
                 fontsize=12, fontweight="bold", color=A.TEXT)
    fig.text(0.01, 0.9, "Median granted amount for grants decided each year. Years with fewer than 20 grants hidden.",
             fontsize=9, color=A.TEXT2)
    fig.tight_layout(rect=(0, 0, 1, 0.9))
    fig.savefig(A.FIG / "13_grant_size_over_time.png")
    plt.close(fig)
    print("  11–13 figures")
    return d, u, proj


def typer(con):
    df = con.execute("""
        SELECT finansiar, beslutsar AS ar, bidragstyp, utlysning_titel AS utlysning, sokande_kon AS kon,
               (status = 'Beviljad')::INT AS beviljad, beviljat_belopp_totalt / 1e6 AS msek
        FROM ansokan WHERE status IN ('Beviljad', 'Avslagen')""").df()
    rader = []
    for (f, t), g in df.groupby(["finansiar", "bidragstyp"]):
        p, lo, hi = A.wilson(g.beviljad.sum(), len(g))
        k, m = g[g.kon == "Kvinna"], g[g.kon == "Man"]
        rad = {"finansiar": f, "bidragstyp": t, "ansokningar": len(g), "beviljade": int(g.beviljad.sum()),
               "beviljandegrad": p, "ci_lag": lo, "ci_hog": hi,
               "msek": g.msek.sum(), "median_msek": g.msek.median(),
               "andel_kvinnor": len(k) / max(1, len(k) + len(m)),
               "grad_kvinnor": k.beviljad.mean() if len(k) else math.nan,
               "grad_man": m.beviljad.mean() if len(m) else math.nan}
        sub = g[g.kon.isin(["Kvinna", "Man"])].assign(kvinna=lambda x: x.kon == "Kvinna")
        if min(len(k), len(m)) >= 30:
            rad["or_kvinnor_inom_utlysning"], rad["or_lag"], rad["or_hog"], rad["or_p"] = mh_or(sub, ["utlysning", "ar"], "kvinna")
        rader.append(rad)
    t = pd.DataFrame(rader)
    t["andel_medel"] = t.msek / t.groupby("finansiar").msek.transform("sum")
    t = A.dolj_sma(t.rename(columns={"ansokningar": "beslutade"}))
    t.round(4).to_csv(A.RES / "grant_types.csv", index=False)

    # Figure 14: grant rate and share of funds per grant type and funder
    fins = ["VR", "FORTE", "FORMAS"]
    fig, axs = plt.subplots(1, 3, figsize=(13, 5.2), sharey=True)
    typer_vis = [x for x in TYPORDNING if x != "vinnova"]
    for ax, f in zip(axs, fins):
        g = t[t.finansiar == f].set_index("bidragstyp").reindex(typer_vis)
        for j, typ in enumerate(typer_vis):
            r = g.loc[typ]
            if not r.beslutade >= 20:
                continue
            col = A.FARG[f]
            ax.plot([r.ci_lag * 100, r.ci_hog * 100], [j, j], color=col, lw=2, alpha=0.45)
            ax.plot(r.beviljandegrad * 100, j, "o", color=col, ms=7, mec="#fcfcfb", mew=1.5)
            ax.text(88, j, f"{int(r.beslutade):,}".replace(",", " "), va="center", fontsize=7.5, color=A.TEXT2)
            ax.text(102, j, f"{r.andel_medel * 100:.0f} %", va="center", fontsize=7.5, color=A.TEXT2)
        ax.set_xlim(0, 112)
        ax.set_xticks([0, 20, 40, 60, 80])
        ax.set_title(A.NAMN[f], loc="left", fontsize=11, color=A.TEXT)
        ax.text(88, -1, "n", fontsize=7.5, color=A.TEXT2)
        ax.text(102, -1, "funds", fontsize=7.5, color=A.TEXT2)
        ax.set_xlabel("Grant rate (%), 95 % CI")
    axs[0].set_yticks(range(len(typer_vis)), [TYPNAMN[x] for x in typer_vis], fontsize=8.5)
    axs[0].set_ylim(len(typer_vis) - 0.5, -1.5)
    fig.suptitle("Grant rate per grant type: open calls, targeted calls and career stages", x=0.01, ha="left",
                 fontsize=12, fontweight="bold", color=A.TEXT)
    fig.text(0.01, 0.925, "Decided applications 2016–Oct 2026. n = decided applications; funds = share of the funder's "
             "granted SEK. Types with fewer than 20 decisions hidden. Vinnova has no grant-type field.",
             fontsize=9, color=A.TEXT2)
    fig.tight_layout(rect=(0, 0, 1, 0.92))
    fig.savefig(A.FIG / "14_grant_types.png")
    plt.close(fig)

    # Figure 15: grant rate over time, open vs targeted project grants and early career
    per_ar = (df[df.bidragstyp.isin(["projekt_oppen", "projekt_riktad", "karriar_tidig"])]
              .groupby(["finansiar", "bidragstyp", "ar"]).beviljad.agg(["sum", "size"]).reset_index())
    per_ar[per_ar["size"] >= A.MIN_N].to_csv(A.RES / "grant_types_per_year.csv", index=False)
    fig, axs = plt.subplots(1, 3, figsize=(12, 3.8), sharey=True)
    stil = {"projekt_oppen": ("-", "Open call"), "projekt_riktad": ("--", "Targeted call"), "karriar_tidig": (":", "Early career")}
    for ax, f in zip(axs, fins):
        for typ, (ls, namn) in stil.items():
            g = per_ar[(per_ar.finansiar == f) & (per_ar.bidragstyp == typ) & (per_ar["size"] >= 20)]
            ax.plot(g.ar, g["sum"] / g["size"] * 100, ls=ls, color=A.FARG[f], lw=2, marker="o", ms=3, label=namn)
        ax.set_title(A.NAMN[f], loc="left", fontsize=11, color=A.TEXT)
        ax.set_xticks(range(2016, 2027, 2))
        ax.set_ylim(0, None)
    axs[0].set_ylabel("Grant rate (%)")
    axs[0].legend(loc="upper left", bbox_to_anchor=(0, -0.12), ncol=3)
    fig.suptitle("Grant rate over time by grant type", x=0.01, ha="left", fontsize=12, fontweight="bold", color=A.TEXT)
    fig.text(0.01, 0.89, "Years with fewer than 20 decisions per type are hidden.", fontsize=9, color=A.TEXT2)
    fig.tight_layout(rect=(0, 0, 1, 0.89))
    fig.savefig(A.FIG / "15_grant_types_over_time.png")
    plt.close(fig)
    print("  14–15 figures")
    return t


def tvarvetenskap(con):
    df = con.execute("""
        SELECT a.finansiar, a.beslutsar AS ar, a.utlysning_titel AS utlysning, (a.status = 'Beviljad')::INT AS beviljad,
               count(*) AS amnen, count(DISTINCT coalesce(m.ssif_niva3, m.ssif_kod_original)) AS grupper,
               count(DISTINCT m.ssif_niva1) AS omraden
        FROM ansokan a JOIN amne m USING (ansokan_id)
        WHERE a.status IN ('Beviljad', 'Avslagen') GROUP BY a.ansokan_id, 1, 2, 3, 4""").df()
    df["typ"] = np.select([df.omraden > 1, df.grupper > 1, df.amnen > 1],
                          ["across areas", "across groups, same area", "several subjects, same group"], "one subject")
    ordning = ["one subject", "several subjects, same group", "across groups, same area", "across areas"]
    rader = []
    for f, g in df.groupby("finansiar"):
        for typ in ordning:
            h = g[g.typ == typ]
            p, lo, hi = A.wilson(h.beviljad.sum(), len(h))
            rader.append({"finansiar": f, "typ": typ, "beslutade": len(h), "andel": len(h) / len(g),
                          "beviljandegrad": p, "ci_lag": lo, "ci_hog": hi})
        o, lo, hi, pv = mh_or(g.assign(tvar=g.typ == "across areas"), ["utlysning", "ar"], "tvar")
        rader.append({"finansiar": f, "typ": "OR across areas vs rest, within call", "beviljandegrad": o,
                      "ci_lag": lo, "ci_hog": hi, "p": pv, "beslutade": len(g)})
    t = pd.DataFrame(rader)
    t.round(4).to_csv(A.RES / "interdisciplinarity.csv", index=False)
    andel_ar = df.groupby(["finansiar", "ar"]).apply(lambda g: (g.typ == "across areas").mean()).rename("andel").reset_index()
    andel_ar.to_csv(A.RES / "interdisciplinarity_share_per_year.csv", index=False)

    fig, axs = plt.subplots(1, 2, figsize=(12, 4.2), gridspec_kw={"width_ratios": [1.3, 1]})
    ax = axs[0]
    for i, f in enumerate(A.FINANSIARER):
        g = t[(t.finansiar == f) & t.typ.isin(ordning)].set_index("typ").reindex(ordning)
        for j, typ in enumerate(ordning):
            r = g.loc[typ]
            y = j + (i - 1.5) * 0.18
            ax.plot([r.ci_lag * 100, r.ci_hog * 100], [y, y], color=A.FARG[f], lw=2, alpha=0.45)
            ax.plot(r.beviljandegrad * 100, y, "o", color=A.FARG[f], ms=6, mec="#fcfcfb", mew=1.2,
                    label=A.NAMN[f] if j == 0 else None)
    ax.set_yticks(range(4), ["One subject", "Several subjects,\nsame group", "Several groups,\nsame area", "Several research\nareas"])
    ax.invert_yaxis()
    ax.set_xlabel("Grant rate (%), 95 % CI")
    ax.set_xlim(0, None)
    ax.legend(ncol=4, loc="upper left", bbox_to_anchor=(0, -0.14))
    ax.set_title("Grant rate by breadth of stated subjects", loc="left", fontsize=10, color=A.TEXT)
    ax = axs[1]
    for f in A.FINANSIARER:
        g = andel_ar[andel_ar.finansiar == f]
        ax.plot(g.ar, g.andel * 100, color=A.FARG[f], lw=2, marker="o", ms=3)
        ax.annotate(A.NAMN[f], (g.ar.iloc[-1], g.andel.iloc[-1] * 100), xytext=(5, 0), textcoords="offset points",
                    va="center", fontsize=8, color=A.TEXT2)
    ax.set_ylim(0, None)
    ax.set_xticks(range(2016, 2027, 2))
    ax.set_ylabel("% of applications")
    ax.set_title("Share of applications spanning several research areas", loc="left", fontsize=10, color=A.TEXT)
    fig.suptitle("Interdisciplinary applications", x=0.01, ha="left", fontsize=12, fontweight="bold", color=A.TEXT)
    fig.text(0.01, 0.9, "Based on the SSIF subjects stated by the applicant (up to three). Applications without "
             "subjects are excluded.", fontsize=9, color=A.TEXT2)
    fig.tight_layout(rect=(0, 0, 1, 0.9))
    fig.savefig(A.FIG / "16_interdisciplinarity.png")
    plt.close(fig)
    print("  16 figure")
    return t


def konkurrens(con):
    df = con.execute("""
        SELECT finansiar, beslutsar AS ar, regexp_replace(trim(utlysning_titel), '\\s+', ' ', 'g') AS utlysning,
               any_value(bidragstyp) AS bidragstyp, count(*) AS beslutade,
               count(*) FILTER (status = 'Beviljad') AS beviljade, sum(beviljat_belopp_totalt) / 1e6 AS msek
        FROM ansokan WHERE status IN ('Beviljad', 'Avslagen') GROUP BY 1, 2, 3""").df()
    df["beviljandegrad"] = df.beviljade / df.beslutade
    df["sokande_per_bidrag"] = df.beslutade / df.beviljade.replace(0, np.nan)
    pub = df[df.beslutade >= A.MIN_N].sort_values(["finansiar", "ar", "beslutade", "utlysning"], ascending=[True, True, False, True]).copy()
    pub["msek"] = pub.msek.where(pub.beviljade >= A.MIN_N)
    pub.round(4).to_csv(A.RES / "calls.csv", index=False)

    # Share of applications that go to calls with low grant rates
    # Left-closed bins: a call at exactly 10 % belongs to "10–20 %"
    df["klass"] = pd.cut(df.beviljandegrad, [0, 0.10, 0.20, 0.35, 1.0001], right=False,
                         labels=["< 10 %", "10–20 %", "20–35 %", "> 35 %"])
    fordel = df.groupby(["finansiar", "ar", "klass"], observed=False).beslutade.sum().reset_index()
    fordel["andel"] = fordel.beslutade / fordel.groupby(["finansiar", "ar"]).beslutade.transform("sum")
    fordel.round(4).assign(beslutade=fordel.beslutade.where(fordel.beslutade >= A.MIN_N),
                           andel=fordel.andel.where(fordel.beslutade >= A.MIN_N)).to_csv(A.RES / "calls_competition_per_year.csv", index=False)

    fig, axs = plt.subplots(1, 2, figsize=(12, 4.6), gridspec_kw={"width_ratios": [1.2, 1]})
    ax = axs[0]
    for f in A.FINANSIARER:
        g = df[(df.finansiar == f) & (df.beslutade >= 20)]
        ax.scatter(g.beslutade, g.beviljandegrad * 100, s=14, color=A.FARG[f], alpha=0.55, edgecolor="none", label=A.NAMN[f])
    ax.set_xscale("log")
    ax.set_xlabel("Decided applications in the call (log scale)")
    ax.set_ylabel("Grant rate (%)")
    ax.set_ylim(0, 100)
    ax.legend(ncol=4, loc="upper left", bbox_to_anchor=(0, -0.14), markerscale=1.5)
    ax.set_title("Every call and year with at least 20 decisions", loc="left", fontsize=10, color=A.TEXT)
    ax = axs[1]
    kl = ["< 10 %", "10–20 %", "20–35 %", "> 35 %"]
    toner = ["#0d366b", "#3987e5", "#9ec5f4", "#d9d8d3"]
    tot = fordel.groupby(["finansiar", "klass"], observed=False).beslutade.sum().unstack().reindex(A.FINANSIARER)
    tot = tot.div(tot.sum(axis=1), axis=0) * 100
    vanster = np.zeros(4)
    for k, c in zip(kl, toner):
        ax.barh(range(4), tot[k], left=vanster, color=c, height=0.6, edgecolor="#fcfcfb", lw=1.5, label=k)
        for j, v in enumerate(tot[k]):
            if v >= 8:
                ax.text(vanster[j] + v / 2, j, f"{v:.0f}", ha="center", va="center", fontsize=8,
                        color="white" if k in kl[:2] else A.TEXT)
        vanster += tot[k].values
    ax.set_yticks(range(4), [A.NAMN[f] for f in A.FINANSIARER])
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("% of applications")
    ax.legend(title="Call grant rate", ncol=4, loc="upper left", bbox_to_anchor=(0, -0.14), fontsize=8, title_fontsize=8)
    ax.set_title("Share of applications by the call's grant rate", loc="left", fontsize=10, color=A.TEXT)
    fig.suptitle("Competition per call", x=0.01, ha="left", fontsize=12, fontweight="bold", color=A.TEXT)
    fig.text(0.01, 0.905, "A call is one call title in one decision year. Large open calls are the most competitive.",
             fontsize=9, color=A.TEXT2)
    fig.tight_layout(rect=(0, 0, 1, 0.9))
    fig.savefig(A.FIG / "17_competition_per_call.png")
    plt.close(fig)

    # Figure 18: applicants per grant over time (all calls pooled)
    per_ar = df.groupby(["finansiar", "ar"])[["beslutade", "beviljade"]].sum().reset_index()
    per_ar["sokande_per_bidrag"] = per_ar.beslutade / per_ar.beviljade
    fig, ax = plt.subplots(figsize=(8, 4.2))
    for f in A.FINANSIARER:
        g = per_ar[per_ar.finansiar == f]
        ax.plot(g.ar, g.sokande_per_bidrag, color=A.FARG[f], lw=2, marker="o", ms=3.5)
        ax.annotate(f"{A.NAMN[f]} {g.sokande_per_bidrag.iloc[-1]:.1f}", (g.ar.iloc[-1], g.sokande_per_bidrag.iloc[-1]),
                    xytext=(5, 0), textcoords="offset points", va="center", fontsize=8, color=A.TEXT2)
    ax.set_ylim(0, None)
    ax.set_xticks(range(2016, 2027))
    ax.set_ylabel("Applications per grant")
    A.titel(ax, "Applications per granted grant", "All decided applications per decision year. 2026 covers Jan–Oct.")
    A.spara(fig, "18_applications_per_grant")
    print("  17–18 figures")
    return df, per_ar


def main():
    con = duckdb.connect(str(A.DB), read_only=True)
    d, u, proj = belopp(con)
    t = typer(con)
    tv = tvarvetenskap(con)
    calls, per_ar = konkurrens(con)
    con.close()
    pd.set_option("display.width", 220)
    tot = d.groupby("ar")[["msek", f"msek_{BASAR}"]].sum().round(0)
    print("\nCommitted per decision year (SEK m):\n", tot.T.to_string())
    print("\nPaid out per year, all funders (SEK m, 2025 prices):\n",
          u.groupby("ar")[f"msek_{BASAR}"].sum().round(0).loc[2016:2026].to_string())
    print("\nMedian open project grant (SEK m, 2025 prices):\n",
          proj.pivot(index="ar", columns="finansiar", values="median_msek_real").round(2).to_string())
    print("\nPer year of funding (SEK m, 2025 prices):\n",
          proj.pivot(index="ar", columns="finansiar", values="median_per_ar_real").round(2).to_string())
    print("\nGrant types:\n", t[["finansiar", "bidragstyp", "beslutade", "beviljandegrad", "median_msek", "andel_medel",
                               "andel_kvinnor", "grad_kvinnor", "grad_man", "or_kvinnor_inom_utlysning", "or_lag", "or_hog"]]
          .round(3).to_string(index=False))
    print("\nInterdisciplinarity:\n", tv.round(3).to_string(index=False))
    print("\nApplications per grant:\n", per_ar.pivot(index="ar", columns="finansiar", values="sokande_per_bidrag").round(1).to_string())
    big = calls[calls.beslutade >= 100].sort_values("beviljandegrad").head(12)
    print("\nMost competitive calls (>= 100 applications):\n",
          big[["finansiar", "ar", "utlysning", "beslutade", "beviljade", "beviljandegrad"]].round(3).to_string(index=False))


if __name__ == "__main__":
    main()
