"""Dark figures for the bergstromgis.com page, built from notebook 01's saved results.

Run after notebook 01:   ~/miniconda3/envs/geo/bin/python make_figures.py
Writes figures/service_dark.png, health_7am_map_dark.png and hero_dark.png (1200x630 card).
An optional argument sends the output to another folder.
"""
import sys
from pathlib import Path

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
RES = ROOT / "results"
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "figures"
OUT.mkdir(parents=True, exist_ok=True)
UTM = 26916
BG_ZIP = Path.home() / "transit-access" / "data" / "raw" / "cb_2024_17_bg_500k.zip"
PLACE_ZIP = Path.home() / "childcare-deserts" / "data" / "raw" / "cb_2024_17_place_500k.zip"
COUNTIES = {"031": "Cook", "043": "DuPage", "089": "Kane", "097": "Lake", "111": "McHenry", "197": "Will"}
CREDIT = "Map by Brian Bergstrom  ·  December 2026  ·  bergstromgis.com"
SOURCES = "Schedules: CTA, Pace, Metra (GTFS, Dec 13, 2026). Jobs and workers: Census LEHD LODES 2023."

# bergstromgis.com brand tokens
BG, TEXT, SUB, MUTED, LAND = "#120D0B", "#F1E7D6", "#D8CAB4", "#B4A28C", "#2A201B"
# loss ramp: one orange hue, lighter = bigger loss (validated as an ordinal ramp on BG)
LOSS = ["#b8461a", "#e76624", "#f5a36a", "#fbd2b0"]          # 5-25, 25-50, 50-75, 75-100% lost
SAME, LOW, FEW = "#2a5d8f", "#3a2f29", "#1f1815"
BLUE, GREY, ORANGE = "#338ced", "#8f8f8f", "#e76624"         # Friday, Sunday, Christmas
HALO = [pe.withStroke(linewidth=3, foreground=BG)]
plt.rcParams.update({"font.family": "DejaVu Sans", "text.color": TEXT, "axes.edgecolor": MUTED,
                     "xtick.color": MUTED, "ytick.color": MUTED, "axes.labelcolor": MUTED})

# ---- 1 · Service by day ------------------------------------------------------------------------
svc = pd.read_csv(RES / "service_by_day.csv", header=[0, 1], index_col=0)["routes"]
days = [("Fri Dec 18", "Regular Friday", BLUE), ("Sun Dec 20", "Sunday", GREY), ("Christmas (Fri Dec 25)", "Christmas", ORANGE)]
agencies = [("CTA", "CTA buses and trains"), ("PACE", "Pace suburban buses"), ("METRA", "Metra lines")]
fig, axes = plt.subplots(1, 3, figsize=(8, 5.2), facecolor=BG, gridspec_kw={"width_ratios": [1, 1, 1]})
fig.subplots_adjust(left=0.04, right=0.98, top=0.68, bottom=0.2, wspace=0.25)
for ax, (code, name) in zip(axes, agencies):
    ax.set_facecolor(BG)
    v = [svc.loc[code, d] for d, *_ in days]
    ax.bar(range(3), v, width=0.66, color=[c for *_, c in days])
    for x, y in enumerate(v):
        ax.text(x, y + max(v) * 0.03, f"{y:.0f}", ha="center", va="bottom", fontsize=13, color=TEXT,
                fontweight="bold" if x == 2 else "normal")
    ax.set_xticks(range(3), ["Friday", "Sunday", "Christmas"], fontsize=10.5)
    ax.tick_params(axis="x", length=0, pad=6)
    ax.set_yticks([])
    for sp in ("top", "right", "left"):
        ax.spines[sp].set_visible(False)
    ax.set_ylim(0, max(v) * 1.18)
    ax.set_title(name, loc="left", fontsize=12.5, color=TEXT, fontweight="bold")
fig.text(0.04, 0.965, "On Christmas, Pace runs fewer routes\nthan on a normal Sunday", fontsize=18,
         fontweight="bold", va="top", linespacing=1.2)
fig.text(0.04, 0.815, "Routes with at least one trip that day, December 2026", fontsize=12, color=SUB, va="top")
fig.text(0.04, 0.015, SOURCES.split(" Jobs")[0] + "\n" + CREDIT.replace("Map", "Chart"), fontsize=9.5, color=MUTED, va="bottom",
         linespacing=1.5)
fig.savefig(OUT / "service_dark.png", dpi=150, facecolor=BG)
plt.close(fig)
print("wrote", OUT / "service_dark.png")

# ---- 2 · Map: health care jobs within 45 min, 7am shift ---------------------------------------
acc = pd.read_csv(RES / "full_access_by_block_group.csv", dtype={"bg": str}).set_index("bg")
bgs = gpd.read_file(f"zip://{BG_ZIP}")
bgs = bgs[bgs.COUNTYFP.isin(COUNTIES)].set_index("GEOID").to_crs(UTM)
I = "health care"
m = bgs.join(acc[[f"regular Friday | 7am shift | {I}", f"Christmas | 7am shift | {I}", f"workers: {I}"]]
             .set_axis(["reg", "xm", "w"], axis=1), how="left")
few = m.w.fillna(0) < 20
low = ~few & (m.reg.fillna(0) < 1000)
lost = 100 * (1 - m.xm / m.reg)
cls = pd.cut(lost.where(~few & ~low), [-1000, 5, 25, 50, 75, 100.01], labels=False)
counties = bgs.dissolve("COUNTYFP")
places = gpd.read_file(f"zip://{PLACE_ZIP}").to_crs(UTM)
chicago = places[places.NAME.eq("Chicago")].union_all()
LABELS = {"Chicago": (-87.5, 41.88), "Evanston": (-87.6, 42.06), "Skokie": (-87.83, 42.04),
          "Berwyn": (-87.9, 41.84), "Evergreen Park": (-87.79, 41.71), "Waukegan": (-87.92, 42.37),
          "Elgin": (-88.4, 42.04), "Aurora": (-88.42, 41.76), "Joliet": (-88.17, 41.52)}
LABELS = dict(zip(LABELS, gpd.GeoSeries(gpd.points_from_xy(*zip(*LABELS.values())), crs=4326).to_crs(UTM)))


def loss_map(ax, labels=True):
    # edges drawn in the fill colour, so no hairline seams show between block groups
    m[few].plot(ax=ax, color=FEW, edgecolor=FEW, linewidth=0.2)
    m[low].plot(ax=ax, color=LOW, edgecolor=LOW, linewidth=0.2)
    m[cls.eq(0)].plot(ax=ax, color=SAME, edgecolor=SAME, linewidth=0.2)
    for k, c in enumerate(LOSS, start=1):
        m[cls.eq(k)].plot(ax=ax, color=c, edgecolor=c, linewidth=0.2)
    counties.boundary.plot(ax=ax, color=BG, linewidth=1.6)
    gpd.GeoSeries([chicago], crs=UTM).boundary.plot(ax=ax, color=MUTED, linewidth=1.1)
    if labels:
        for name, p in LABELS.items():
            ax.text(p.x, p.y, name, fontsize=10.5 if name != "Chicago" else 12, ha="center", va="center",
                    color=TEXT, path_effects=HALO, fontweight="bold" if name == "Chicago" else "normal")
    ax.set_axis_off()


fig = plt.figure(figsize=(8, 10.4), facecolor=BG)
ax = fig.add_axes([0.0, 0.07, 1.0, 0.82])
loss_map(ax)
hs = [plt.Rectangle((0, 0), 1, 1, color=c) for c in LOSS[::-1] + [SAME, LOW, FEW]]
hs.append(plt.Line2D([], [], color=MUTED, linewidth=1.6))
ls = ["75-100% lost", "50-75%", "25-50%", "5-25%", "about the same",
      "little transit access\neven on a normal day", "fewer than 20 health\ncare workers live here", "Chicago city limits"]
leg = fig.legend(hs, ls, loc="upper left", bbox_to_anchor=(0.03, 0.385), frameon=False, fontsize=11.5, labelcolor=TEXT,
                 handlelength=1.6, labelspacing=0.5, title="Health care jobs within reach",
                 title_fontproperties={"size": 12, "weight": "bold"}, alignment="left")
leg.get_title().set_color(TEXT)
fig.text(0.03, 0.975, "Getting to a 7am hospital shift on Christmas", fontsize=20.5, fontweight="bold", color=TEXT, va="top")
fig.text(0.03, 0.932, "Health care jobs within 45 minutes by transit, Christmas vs a regular Friday,\n"
         "where health care workers live", fontsize=12.5, color=SUB, va="top", linespacing=1.4)
fig.text(0.03, 0.014, "Leaving 6:00-6:30am. Little transit access: fewer than 1,000 health care jobs in reach on Friday, Dec 18.\n"
         + SOURCES + "\n" + CREDIT, fontsize=9, color=MUTED, va="bottom", linespacing=1.5)
fig.savefig(OUT / "health_7am_map_dark.png", dpi=150, facecolor=BG)
plt.close(fig)
print("wrote", OUT / "health_7am_map_dark.png")

# ---- 3 · Hero card, 1200 x 630 -----------------------------------------------------------------
fig = plt.figure(figsize=(8, 4.2), dpi=150, facecolor=BG)
ax = fig.add_axes([0.55, 0.02, 0.43, 0.96])
loss_map(ax, labels=False)
fig.text(0.05, 0.84, "Who can get to work\non Christmas?", fontsize=21, fontweight="bold", color=TEXT, va="top",
         linespacing=1.15)
fig.text(0.05, 0.53, "Pace runs 36 of its 134 routes on Christmas.\nGetting to a 7am shift, suburban transit riders\n"
         "can reach two thirds fewer health care jobs.", fontsize=10, color=SUB, va="top", linespacing=1.5)
for i, (c, l) in enumerate([(LOSS[3], "lose 75-100% of jobs in reach"), (LOSS[1], "lose 25-50%"),
                            (SAME, "about the same")]):
    y = 0.27 - i * 0.055
    fig.patches.append(plt.Rectangle((0.05, y), 0.022, 0.035, color=c, transform=fig.transFigure))
    fig.text(0.082, y + 0.004, l, fontsize=8.5, color=TEXT)
fig.text(0.05, 0.04, "bergstromgis.com", fontsize=8, color=MUTED)
fig.savefig(OUT / "hero_dark.png", dpi=150, facecolor=BG)
plt.close(fig)
print("wrote", OUT / "hero_dark.png")
