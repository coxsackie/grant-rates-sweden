"""Image for sharing (LinkedIn, 1200 x 627 px): grant rate per funder and decision year, complete years only.
Reads results/population_per_finansiar_ar.csv; writes results/figures/share_grant_rate.png."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROT = Path(__file__).resolve().parent.parent
d = pd.read_csv(ROT / "results" / "population_per_finansiar_ar.csv")
d = d[(d.beslutsar >= 2017) & (d.beslutsar <= d.beslutsar.max() - 1)]  # complete years
FIN = [("VR", "VR", "#2a78d6"), ("FORTE", "Forte", "#eb6834"),
       ("FORMAS", "Formas", "#1baf7a"), ("VINNOVA", "Vinnova", "#eda100")]  # dashboard order and colours
INK, MUTED, GRID = "#1a1a19", "#6b6a65", "#ecebe7"

fig = plt.figure(figsize=(12, 6.27), dpi=100)
fig.patch.set_facecolor("white")
ax = fig.add_axes([0.07, 0.17, 0.72, 0.58])
slut = []
for kod, namn, farg in FIN:
    g = d[d.finansiar == kod].sort_values("beslutsar")
    ax.plot(g.beslutsar, g.beviljandegrad * 100, color=farg, lw=3, solid_capstyle="round")
    ax.plot(g.beslutsar.iloc[-1], g.beviljandegrad.iloc[-1] * 100, "o", ms=9, color=farg, mec="white", mew=2)
    slut.append([g.beviljandegrad.iloc[-1] * 100, namn, farg, g.beviljandegrad.iloc[-1] * 100])
# Direct labels at the line ends, nudged apart so they never overlap
slut.sort()
for i in range(1, len(slut)):
    slut[i][0] = max(slut[i][0], slut[i - 1][0] + 4.2)
ar = d.beslutsar.max()
for y, namn, farg, v in slut:
    ax.annotate("●", (ar, y), xytext=(14, 0), textcoords="offset points", va="center", fontsize=15,
                color=farg, annotation_clip=False)  # colour key next to the label; the text stays in ink
    ax.annotate(f"{namn} {v:.0f} %", (ar, y), xytext=(32, 0), textcoords="offset points", va="center",
                fontsize=17, color=INK, fontweight="bold", annotation_clip=False)
ax.set_xlim(2016.7, ar + 0.3)
ax.set_ylim(0, max(d.beviljandegrad) * 100 * 1.12)
ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0f} %")
ax.set_xticks(range(2017, ar + 1))
ax.tick_params(colors=MUTED, labelsize=14, length=0)
ax.grid(axis="y", color=GRID, lw=1)
for s in ax.spines.values():
    s.set_visible(False)
ax.spines["bottom"].set_visible(True)
ax.spines["bottom"].set_color("#c9c8c2")

fig.text(0.07, 0.90, "Hur stor är chansen att få ett forskningsbidrag?", fontsize=28, color=INK, fontweight="bold")
fig.text(0.07, 0.82, f"Andel beviljade av alla beslutade ansökningar, 2017–{ar}", fontsize=17, color=MUTED)
fig.text(0.07, 0.05, "Källa: finansiärernas öppna data (GDP).  Mer per område, lärosäte och kön:",
         fontsize=13, color=MUTED)
fig.text(0.07, 0.015, "coxsackie.github.io/grant-rates-sweden-site", fontsize=13, color=INK, fontweight="bold")
ut = ROT / "results" / "figures" / "share_grant_rate.png"
fig.savefig(ut, dpi=100, facecolor="white")
print(f"wrote {ut}")
