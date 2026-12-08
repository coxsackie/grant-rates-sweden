"""Step 4: aggregate tables and figures.

Two sources:
  - checks/antal_per_status.csv: exact counts per funder, year and status (whole population)
  - the DuckDB database: row-level data (all decided applications; or a sample, if built from sample files)

Grant rate = granted / (granted + rejected). "Ej beslutad" is excluded.
95 % confidence intervals use the Wilson method. Cells with fewer than 5
applications are suppressed in the published tables (README.md, "Privacy rules").

Output: results/*.csv and results/figures/*.png
"""
import math
import textwrap
from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

PROJEKT = Path(__file__).resolve().parents[1]
DB = PROJEKT.parent / "anslag-privat" / "db" / "anslag.duckdb"
RES = PROJEKT / "results"
FIG = RES / "figures"
MIN_N = 5

# Reference palette (dataviz skill), categorical slots in fixed order.
FARG = {"VR": "#2a78d6", "FORTE": "#eb6834", "FORMAS": "#1baf7a", "VINNOVA": "#eda100"}
KON_FARG = {"Kvinna": "#6250d6", "Man": "#1baf7a"}
FINANSIARER = list(FARG)
NAMN = {"VR": "VR", "FORTE": "Forte", "FORMAS": "Formas", "VINNOVA": "Vinnova"}
TEXT, TEXT2, GRID = "#0b0b0b", "#52514e", "#e4e3df"
plt.rcParams.update({
    "font.family": "Helvetica", "font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": TEXT2,
    "xtick.color": TEXT2, "ytick.color": TEXT2, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True,
    "figure.facecolor": "#fcfcfb", "axes.facecolor": "#fcfcfb", "savefig.dpi": 160, "legend.frameon": False,
})
OFULLSTANDIGT = {2016: "2016: incomplete", 2026: "2026: Jan–Oct"}


def wilson(k, n, z=1.96):
    if n == 0:
        return (math.nan, math.nan, math.nan)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (p, c - h, c + h)


def med_ci(df, k="beviljade", n="beslutade"):
    ci = df.apply(lambda r: wilson(r[k], r[n]), axis=1, result_type="expand")
    df[["beviljandegrad", "ci_lag", "ci_hog"]] = ci
    return df


def dolj_sma(df, n="beslutade"):
    """Suppress cells below MIN_N in published tables."""
    df = df.copy()
    sma = df[n] < MIN_N
    for c in df.columns:
        if c not in (n,) and df[c].dtype.kind in "fi":
            df.loc[sma, c] = math.nan
    df.loc[sma, n] = math.nan
    df["dold"] = sma
    return df


def titel(ax, rubrik, under, tecken_per_tum=15):
    """Title with a wrapped subtitle that stays within the plot's width."""
    bredd = ax.figure.get_figwidth() * ax.get_position().width
    rader = [r for stycke in under.split("\n") for r in textwrap.wrap(stycke, int(bredd * tecken_per_tum))]
    ax.set_title(rubrik, loc="left", fontsize=12, fontweight="bold", color=TEXT, pad=10 + 12 * len(rader))
    ax.text(0, 1.02, "\n".join(rader), transform=ax.transAxes, fontsize=9, color=TEXT2, va="bottom")


def spara(fig, namn):
    fig.tight_layout()
    fig.savefig(FIG / f"{namn}.png")
    plt.close(fig)
    print(f"  {namn}.png")


def figur_population():
    df = pd.read_csv(PROJEKT / "checks" / "antal_per_status.csv")
    df["beslutade"] = df["Beviljad"] + df["Avslagen"]
    df["beviljade"] = df["Beviljad"]
    df = med_ci(df)
    df.to_csv(RES / "population_per_finansiar_ar.csv", index=False)

    fig, ax = plt.subplots(figsize=(8, 4.6))
    for fin in FINANSIARER:
        d = df[df.finansiar == fin]
        ax.plot(d.beslutsar, d.totalt, color=FARG[fin], lw=2, marker="o", ms=4, label=NAMN[fin])
    ax.legend(ncol=4, loc="upper left", bbox_to_anchor=(0, -0.1))
    ax.set_xticks(range(2016, 2027))
    ax.set_ylabel("Applications with a decision")
    ax.yaxis.set_major_formatter(matplotlib.ticker.StrMethodFormatter("{x:,.0f}"))
    titel(ax, "Applications per funder and decision year",
          "All applications in the GDP APIs (granted + rejected). 2016 is incomplete, 2026 covers Jan–Oct.")
    spara(fig, "01_applications_per_year")

    fig, ax = plt.subplots(figsize=(8, 4.6))
    for i, fin in enumerate(FINANSIARER):
        d = df[df.finansiar == fin]
        x = d.beslutsar + (i - 1.5) * 0.08
        ax.fill_between(d.beslutsar, d.ci_lag * 100, d.ci_hog * 100, color=FARG[fin], alpha=0.15, lw=0)
        ax.plot(d.beslutsar, d.beviljandegrad * 100, color=FARG[fin], lw=2, marker="o", ms=4, label=NAMN[fin])
    ax.set_xticks(range(2016, 2027))
    ax.set_ylabel("Grant rate (%)")
    ax.set_ylim(0, None)
    ax.legend(ncol=4, loc="upper left", bbox_to_anchor=(0, -0.1))
    titel(ax, "Grant rate per funder and decision year",
          "Granted / (granted + rejected), all applications. Bands: 95 % Wilson CI.")
    spara(fig, "02_grant_rate_per_year")
    return df


def figurer_stickprov(con):
    n = con.execute("SELECT count(*) FROM ansokan").fetchone()[0]
    stickprov = con.execute("SELECT bool_or(kallfil LIKE '%_sample%') FROM ansokan").fetchone()[0]
    if stickprov:
        under = f"Random sample, 50 applications per funder and year 2016–2026 (n = {n:,}). Indicative only."
    else:
        under = f"All applications with a decision 2016–Oct 2026 (n = {n:,})."
    pre = "sample_" if stickprov else ""

    # Research area (first stated SSIF subject), share of applications and grant rate
    df = con.execute("""
        SELECT a.finansiar, coalesce(m.ssif_niva1_namn, 'Missing') AS omrade,
               -- weights: 1 for the first subject; Vinnova 1/n per subject (its order is random, see 02)
               sum(coalesce(m.vikt_forsta, 1)) AS ansokningar,
               sum(coalesce(m.vikt_forsta, 1)) FILTER (a.status IN ('Beviljad','Avslagen')) AS beslutade,
               coalesce(sum(coalesce(m.vikt_forsta, 1)) FILTER (a.status = 'Beviljad'), 0) AS beviljade
        FROM ansokan a LEFT JOIN amne m ON m.ansokan_id = a.ansokan_id AND m.vikt_forsta > 0
        GROUP BY 1, 2""").df()
    df = med_ci(df)
    dolj_sma(df).sort_values(["finansiar", "omrade"]).to_csv(RES / f"{pre}grant_rate_ssif1_first_subject.csv", index=False)
    omraden = ["Naturvetenskap", "Teknik", "Medicin och hälsovetenskap", "Lantbruksvetenskap och veterinärmedicin",
               "Samhällsvetenskap", "Humaniora och konst", "Missing"]
    eng = {"Naturvetenskap": "Natural sciences", "Teknik": "Engineering and technology",
           "Medicin och hälsovetenskap": "Medical and health sciences",
           "Lantbruksvetenskap och veterinärmedicin": "Agricultural and veterinary sciences",
           "Samhällsvetenskap": "Social sciences", "Humaniora och konst": "Humanities and the arts",
           "Missing": "No subject stated"}
    blues = ["#0d366b", "#1c5cab", "#3987e5", "#86b6ef", "#b7d3f6", "#cde2fb", "#d9d8d3"]
    fig, ax = plt.subplots(figsize=(8, 3.8))
    for j, fin in enumerate(FINANSIARER):
        d = df[df.finansiar == fin].set_index("omrade").reindex(omraden).fillna(0)
        andel = d.ansokningar / d.ansokningar.sum() * 100
        vanster = 0
        for k, o in enumerate(omraden):
            ax.barh(j, andel[o], left=vanster, color=blues[k], height=0.6, edgecolor="#fcfcfb", lw=2,
                    label=eng[o] if j == 0 else None)
            if andel[o] >= 8:
                ax.text(vanster + andel[o] / 2, j, f"{andel[o]:.0f}", ha="center", va="center", fontsize=8,
                        color="white" if k < 3 else TEXT)
            vanster += andel[o]
    ax.set_yticks(range(len(FINANSIARER)), [NAMN[f] for f in FINANSIARER])
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.set_xlabel("Share of applications (%)")
    ax.grid(axis="y", visible=False)
    ax.legend(ncol=3, loc="upper left", bbox_to_anchor=(0, -0.22), fontsize=8)
    titel(ax, "Research area of applications (SSIF level 1, first stated subject)", under)
    spara(fig, f"03_{pre}research_area_share")

    # Grant rate by research area, pooled over years
    fig, ax = plt.subplots(figsize=(8, 4.8))
    d = df[(df.beslutade >= 20) & (df.omrade != "Missing")]
    for j, o in enumerate(omraden[:-1]):
        for i, fin in enumerate(FINANSIARER):
            r = d[(d.finansiar == fin) & (d.omrade == o)]
            if r.empty:
                continue
            y = j + (i - 1.5) * 0.18
            ax.plot([r.ci_lag.iloc[0] * 100, r.ci_hog.iloc[0] * 100], [y, y], color=FARG[fin], lw=2, alpha=0.5)
            ax.plot(r.beviljandegrad.iloc[0] * 100, y, "o", color=FARG[fin], ms=7, mec="#fcfcfb", mew=1.5,
                    label=NAMN[fin])
    ax.set_yticks(range(len(omraden) - 1), [eng[o] for o in omraden[:-1]])
    ax.invert_yaxis()
    ax.set_xlabel("Grant rate (%), 95 % Wilson CI")
    ax.set_xlim(0, None)
    h, l = ax.get_legend_handles_labels()
    uniq = dict(zip(l, h))
    ordning = [NAMN[f] for f in FINANSIARER if NAMN[f] in uniq]
    ax.legend([uniq[n] for n in ordning], ordning, ncol=4, loc="upper left", bbox_to_anchor=(0, -0.12))
    titel(ax, "Grant rate by research area (SSIF level 1, first stated subject)",
          under + "\nFunder × area cells with fewer than 20 decisions are hidden.")
    spara(fig, f"04_{pre}grant_rate_research_area")

    # Gender of main applicant
    df = con.execute("""
        SELECT finansiar, sokande_kon AS kon, count(*) AS ansokningar,
               count(*) FILTER (status IN ('Beviljad','Avslagen')) AS beslutade,
               count(*) FILTER (status = 'Beviljad') AS beviljade
        FROM ansokan WHERE sokande_kon IS NOT NULL GROUP BY 1, 2""").df()
    df = med_ci(df)
    dolj_sma(df).sort_values(["finansiar", "kon"]).to_csv(RES / f"{pre}grant_rate_gender.csv", index=False)
    fig, axs = plt.subplots(1, 2, figsize=(9, 3.8), gridspec_kw={"width_ratios": [1, 1.2]})
    ax = axs[0]
    andel = df.pivot(index="finansiar", columns="kon", values="ansokningar").reindex(FINANSIARER)
    kv = andel["Kvinna"] / andel.sum(axis=1) * 100
    ax.barh(range(4), kv, color=KON_FARG["Kvinna"], height=0.6)
    for j, v in enumerate(kv):
        ax.text(v + 1, j, f"{v:.0f} %", va="center", fontsize=9, color=TEXT)
    ax.axvline(50, color=TEXT2, lw=0.8, ls=":")
    ax.set_yticks(range(4), [NAMN[f] for f in FINANSIARER])
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.set_xlabel("Women among main applicants (%)")
    ax.grid(axis="y", visible=False)
    ax.set_title("Share of applications", loc="left", fontsize=10, color=TEXT)
    ax = axs[1]
    for j, fin in enumerate(FINANSIARER):
        for i, kon in enumerate(("Kvinna", "Man")):
            r = df[(df.finansiar == fin) & (df.kon == kon)]
            y = j + (i - 0.5) * 0.3
            ax.plot([r.ci_lag.iloc[0] * 100, r.ci_hog.iloc[0] * 100], [y, y], color=KON_FARG[kon], lw=2, alpha=0.5)
            ax.plot(r.beviljandegrad.iloc[0] * 100, y, "o", color=KON_FARG[kon], ms=7, mec="#fcfcfb", mew=1.5,
                    label={"Kvinna": "Women", "Man": "Men"}[kon] if j == 0 else None)
    ax.set_yticks(range(4), [NAMN[f] for f in FINANSIARER])
    ax.invert_yaxis()
    ax.set_xlim(0, None)
    ax.set_xlabel("Grant rate (%), 95 % Wilson CI")
    ax.legend(ncol=2, loc="upper left", bbox_to_anchor=(0, -0.18))
    ax.set_title("Grant rate", loc="left", fontsize=10, color=TEXT)
    fig.suptitle("Gender of main applicant", x=0.01, ha="left", fontsize=12, fontweight="bold", color=TEXT)
    fig.text(0.01, 0.9, under, fontsize=9, color=TEXT2)
    fig.tight_layout(rect=(0, 0, 1, 0.9))
    fig.savefig(FIG / f"05_{pre}gender.png")
    plt.close(fig)
    print(f"  05_{pre}gender.png")

    # Applicant organisations
    df = con.execute("""
        SELECT a.finansiar, l.namn, count(DISTINCT a.ansokan_id) AS ansokningar
        FROM ansokan a JOIN organisation o ON o.ansokan_id = a.ansokan_id AND o.sokande_org
        JOIN larosate l ON l.organisationsnummer = o.organisationsnummer
        GROUP BY 1, 2""").df()
    tot = con.execute("SELECT finansiar, count(*) n FROM ansokan GROUP BY 1").df().set_index("finansiar").n
    df["andel"] = df.apply(lambda r: r.ansokningar / tot[r.finansiar] * 100, axis=1)
    df[df.ansokningar >= MIN_N].sort_values(["finansiar", "namn"]).to_csv(RES / f"{pre}applicant_universities.csv", index=False)
    topp = df.groupby("namn").ansokningar.sum().sort_values(ascending=False).head(12).index
    fig, ax = plt.subplots(figsize=(8, 5.2))
    for i, fin in enumerate(FINANSIARER):
        d = df[df.finansiar == fin].set_index("namn").reindex(topp)
        ax.barh([j + (i - 1.5) * 0.2 for j in range(len(topp))], d.andel.fillna(0), height=0.18,
                color=FARG[fin], label=NAMN[fin])
    ax.set_yticks(range(len(topp)), topp, fontsize=8)
    ax.invert_yaxis()
    ax.set_xlabel("Share of the funder's applications (%)")
    ax.grid(axis="y", visible=False)
    ax.legend(ncol=4, loc="upper left", bbox_to_anchor=(0, -0.09))
    titel(ax, "Applicant universities (coordinating organisation)", under)
    spara(fig, f"06_{pre}universities")


def figur_larosaten_medel(con):
    """Granted funds per university (receiving organisation), split by funder."""
    df = con.execute("""
        SELECT l.namn, a.finansiar, sum(b.belopp) / 1e6 AS msek, count(DISTINCT b.ansokan_id) AS bidrag
        FROM beviljat_belopp b JOIN ansokan a USING (ansokan_id)
        JOIN larosate l ON l.organisationsnummer = b.organisationsnummer
        GROUP BY 1, 2""").df()
    tab = df.pivot(index="namn", columns="finansiar", values="msek").reindex(columns=FINANSIARER).fillna(0)
    tab["totalt"] = tab.sum(axis=1)
    tab = tab.sort_values("totalt", ascending=False)
    # Published table: cells resting on fewer than MIN_N grants are blanked (the figure uses all funds)
    bidrag = df.pivot(index="namn", columns="finansiar", values="bidrag").reindex(index=tab.index, columns=FINANSIARER).fillna(0)
    pub = tab.copy()
    pub[FINANSIARER] = pub[FINANSIARER].where(bidrag >= MIN_N)
    pub["totalt"] = pub.totalt.where(bidrag.sum(axis=1) >= MIN_N)
    pub.round(1).to_csv(RES / "university_funds_by_funder_msek.csv")
    topp = tab.head(25)
    andel = topp[FINANSIARER].div(topp.totalt, axis=0) * 100

    fig, ax = plt.subplots(figsize=(9, 8))
    vanster = np.zeros(len(topp))
    for fin in FINANSIARER:
        ax.barh(range(len(topp)), andel[fin], left=vanster, color=FARG[fin], height=0.72,
                edgecolor="#fcfcfb", lw=1.5, label=NAMN[fin])
        for j, v in enumerate(andel[fin]):
            if v >= 8:
                ax.text(vanster[j] + v / 2, j, f"{v:.0f}", ha="center", va="center", fontsize=7.5,
                        color="white" if fin in ("VR", "FORTE") else TEXT)
        vanster += andel[fin].values
    for j, t in enumerate(topp.totalt):
        ax.text(101.5, j, f"{t / 1000:,.1f} bn" if t >= 1000 else f"{t:,.0f} m", va="center", fontsize=8, color=TEXT2)
    ax.text(101.5, -1.1, "SEK total", fontsize=8, color=TEXT2)
    ax.set_yticks(range(len(topp)), topp.index, fontsize=8)
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.set_xlabel("Share of the university's granted funds from the four funders (%)")
    ax.grid(axis="y", visible=False)
    ax.legend(ncol=4, loc="upper left", bbox_to_anchor=(0, -0.06))
    titel(ax, "Where each university's funding comes from",
          "Granted funds to the receiving organisation, applications decided 2016–Oct 2026, 25 largest "
          "universities. Formas is underestimated: 22 % of its grants lack amounts in the API.")
    spara(fig, "09_university_funds_by_funder")


def figur_amnesgrupper(con):
    """Grant rate per SSIF subject group (3 digits): first stated subject and fractional (1/n per subject)."""
    df = con.execute("""
        SELECT a.finansiar, m.ssif_niva3 AS grupp, any_value(m.ssif_niva3_namn) AS namn,
               sum(m.vikt_forsta) AS beslutade_forsta,
               coalesce(sum(m.vikt_forsta) FILTER (a.status = 'Beviljad'), 0) AS beviljade_forsta,
               sum(1.0 / m.antal_amnen) AS beslutade_frak,
               sum(1.0 / m.antal_amnen) FILTER (a.status = 'Beviljad') AS beviljade_frak
        FROM ansokan a JOIN amne m USING (ansokan_id)
        WHERE a.status IN ('Beviljad', 'Avslagen') AND m.ssif_niva3 IS NOT NULL
        GROUP BY 1, 2""").df().fillna({"beviljade_frak": 0})
    for typ in ("forsta", "frak"):
        ci = df.apply(lambda r: wilson(r[f"beviljade_{typ}"], r[f"beslutade_{typ}"]), axis=1, result_type="expand")
        df[[f"grad_{typ}", f"lag_{typ}", f"hog_{typ}"]] = ci
    ut = df.copy()
    for typ in ("forsta", "frak"):
        sma = ut[f"beslutade_{typ}"] < MIN_N
        ut.loc[sma, [f"beslutade_{typ}", f"beviljade_{typ}", f"grad_{typ}", f"lag_{typ}", f"hog_{typ}"]] = math.nan
    ut.sort_values(["grupp", "finansiar"]).round(4).to_csv(RES / "grant_rate_ssif3.csv", index=False)

    grupper = sorted(df.grupp.unique())
    namn = df.groupby("grupp").namn.first()
    fig, axs = plt.subplots(1, 4, figsize=(13, 13), sharey=True)
    for ax, fin in zip(axs, FINANSIARER):
        d = df[df.finansiar == fin].set_index("grupp").reindex(grupper)
        for j, g in enumerate(grupper):
            r = d.loc[g]
            if not r.beslutade_forsta >= 20:
                continue
            ax.plot([r.lag_forsta * 100, r.hog_forsta * 100], [j, j], color=FARG[fin], lw=1.5, alpha=0.45)
            ax.plot(r.grad_forsta * 100, j, "o", color=FARG[fin], ms=5.5, mec="#fcfcfb", mew=1,
                    label="First subject" if j == 0 or not ax.get_legend_handles_labels()[0] else None)
            ax.plot(r.grad_frak * 100, j, "o", mfc="none", mec=TEXT2, ms=5.5, mew=1,
                    label="Fractional" if len(ax.get_legend_handles_labels()[0]) == 1 else None)
        ax.set_title(NAMN[fin], loc="left", fontsize=11, color=TEXT)
        ax.set_xlim(0, 70 if fin == "VINNOVA" else 40)
        ax.set_xlabel("Grant rate (%)")
        for j, g in enumerate(grupper):  # shade alternate research areas
            if int(g[0]) % 2 == 0:
                ax.axhspan(j - 0.5, j + 0.5, color="#f1f0ec", zorder=0, lw=0)
    axs[0].set_yticks(range(len(grupper)), [f"{g} {namn[g]}" for g in grupper], fontsize=7.5)
    axs[0].set_ylim(len(grupper) - 0.5, -0.5)
    axs[0].legend(loc="upper left", bbox_to_anchor=(0, -0.035), ncol=2, fontsize=8)
    fig.suptitle("Grant rate per SSIF subject group", x=0.01, y=0.995, ha="left", fontsize=13, fontweight="bold",
                 color=TEXT)
    fig.text(0.01, 0.972, "Decided applications 2016–Oct 2026. Filled: first stated subject, with 95 % Wilson CI. "
             "Hollow: fractional count (1/n per stated subject). Groups with fewer than 20 decisions are hidden. "
             "Shading alternates by research area.", fontsize=9, color=TEXT2, wrap=True)
    fig.tight_layout(rect=(0, 0, 1, 0.965))
    fig.savefig(FIG / "10_grant_rate_ssif3.png")
    plt.close(fig)
    print("  10_grant_rate_ssif3.png")


def main():
    FIG.mkdir(parents=True, exist_ok=True)
    print("Figures:")
    figur_population()
    con = duckdb.connect(str(DB), read_only=True)
    figurer_stickprov(con)
    figur_larosaten_medel(con)
    figur_amnesgrupper(con)
    con.close()


if __name__ == "__main__":
    main()
