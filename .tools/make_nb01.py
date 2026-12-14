import json
from pathlib import Path

cells = []
def md(s): cells.append({"cell_type": "markdown", "id": f"c{len(cells):02d}", "metadata": {}, "source": s.strip("\n")})
def code(s): cells.append({"cell_type": "code", "id": f"c{len(cells):02d}", "metadata": {}, "execution_count": None, "outputs": [], "source": s.strip("\n")})

md(r"""
# 01 · Who can get to work on Christmas?

Hospitals, nursing homes, restaurants and hotels stay open on Christmas, and the people who work there still have to get in. But on December 25 CTA, Pace and Metra all run a **Sunday or holiday schedule**, and many Pace routes don't run at all.

This notebook compares an ordinary Friday (**December 18, 2026**) with **Christmas Day (Friday, December 25)**:
1. How much service actually runs on each day.
2. From every neighborhood (block group) in the six counties, how many jobs can you reach **within 45 minutes by transit and walking**, leaving for a **7am shift** (departing 6:00-6:30am) and for an **11pm shift** (departing 10:00-10:30pm)?
3. The same for the jobs that are actually open on Christmas: **health care** and **restaurants and hotels**, weighted by where the people who do those jobs live.

**Choices up front (all in the settings cell):**
- **45 minutes door to door**, the usual commuting yardstick. Walking stretches up to 15 minutes. Sunday schedules start later in the morning, so section 4 also checks the 7am shift with **up to an hour**, to see whether the loss holds for people willing to leave earlier and ride longer.
- **Transit times are the median** over every departure minute in the half hour, so a single lucky connection doesn't count.
- **Jobs and workers:** Census LEHD LODES 2023, by block. *Where the jobs are* (WAC) and *where the workers live* (RAC), both by industry. "Health care" is NAICS 62 (health care and social assistance, `CNS16`); "restaurants and hotels" is NAICS 72 (accommodation and food services, `CNS18`).
- **Trips start where people live:** in each block group, the populated 2020 block nearest the population-weighted center (as in the childcare and warming-centers projects). Jobs are placed at each block group's job-weighted block.

**Reuses** the street network from `~/transit-access`, the December schedules from `~/warming-centers` (same files, so the routing engine loads its saved network in seconds), and block populations, place boundaries and car ownership already downloaded for `~/childcare-deserts`.

**To run:** Run All with the `geo` kernel. Routing is six runs (2 days × 2 shifts within 45 minutes, plus 2 days × the 7am shift within an hour) of about 8 minutes each, 45 minutes to an hour in all. Each run is saved to `results/` as it finishes and skipped on a rerun. For a quick check, set `TEST_ORIGINS = 200` (a few minutes; the numbers are only a sample).
""")

code(r"""
import io, os, sys, time, urllib.request, warnings, zipfile
from datetime import date, datetime, timedelta
from pathlib import Path

if "JAVA_HOME" not in os.environ:          # the routing engine runs in Java
    os.environ["JAVA_HOME"] = str(Path(sys.prefix) / "lib" / "jvm")
sys.argv += ["--max-memory", "5G"]
import pyproj
os.environ.setdefault("PROJ_DATA", pyproj.datadir.get_data_dir())

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import r5py

warnings.filterwarnings("ignore", category=DeprecationWarning)
pd.set_option("display.width", 160)

ROOT = Path(os.environ.get("XM_ROOT", Path.home() / "christmas-transit"))
RAW, OUT, FIG, RES = ROOT / "data" / "raw", ROOT / "data", ROOT / "figures", ROOT / "results"
for p in (RAW, FIG, RES):
    p.mkdir(parents=True, exist_ok=True)

# ---- settings ----
DAYS = {"regular Friday": date(2026, 12, 18), "Christmas": date(2026, 12, 25)}
SUNDAY = date(2026, 12, 20)                       # for the service comparison only
SHIFTS = {"7am shift": 6 * 60, "11pm shift": 22 * 60}   # departure window start, minutes after midnight
WINDOW = 30                                      # minutes of departures (median taken over them)
MAX_MIN = 45                                     # door to door
LONG_MIN = 60                                    # check: 7am shift with up to an hour
LOW_ACCESS = 1000                                # map: fewer health care jobs than this in reach on a normal day
WALK_MAX = 15                                    # minutes per walking stretch
CHUNK = 500
TEST_ORIGINS = None                              # e.g. 200 for a quick trial
INDUSTRIES = {"all jobs": "C000", "health care": "CNS16", "restaurants and hotels": "CNS18"}
COUNTIES = {"031": "Cook", "043": "DuPage", "089": "Kane", "097": "Lake", "111": "McHenry", "197": "Will"}
# ------------------
OSM = Path.home() / "transit-access" / "data" / "chicagoland.osm.pbf"
GTFS = sorted((Path.home() / "warming-centers" / "data" / "gtfs").glob("*.zip"))
CC_RAW = Path.home() / "childcare-deserts" / "data" / "raw"
print("r5py", r5py.__version__, "| streets:", OSM.exists(), "| schedules:", [g.name for g in GTFS])
""")

md(r"""
## 1 · How much service runs on Christmas?

Straight from the schedules: trips and routes running on each day, per agency. A **route** counts if it has at least one trip that day.
""")

code(r"""
def read_gtfs(z):
    f = zipfile.ZipFile(z)
    rd = lambda n: (pd.read_csv(io.BytesIO(f.read(n)), dtype=str, skipinitialspace=True)
                    if n in f.namelist() else pd.DataFrame())
    return {n: rd(f"{n}.txt") for n in ["calendar", "calendar_dates", "trips", "routes"]}

def services_on(g, day):
    ds, wd, s = day.strftime("%Y%m%d"), day.strftime("%A").lower(), set()
    cal, cd = g["calendar"], g["calendar_dates"]
    if len(cal):
        s |= set(cal[(cal.start_date <= ds) & (cal.end_date >= ds) & (cal[wd] == "1")].service_id)
    if len(cd):
        d = cd[cd.date == ds]
        s |= set(d[d.exception_type == "1"].service_id)
        s -= set(d[d.exception_type == "2"].service_id)
    return s

feeds = {z.name.split("_")[0].upper(): read_gtfs(z) for z in GTFS}
check_days = {"Fri Dec 18": DAYS["regular Friday"], "Sun Dec 20": SUNDAY, "Christmas (Fri Dec 25)": DAYS["Christmas"]}
rows, route_sets = [], {}
for agency, g in feeds.items():
    for lab, d in check_days.items():
        t = g["trips"][g["trips"].service_id.isin(services_on(g, d))]
        route_sets[(agency, lab)] = set(t.route_id)
        rows.append({"agency": agency, "day": lab, "trips": len(t), "routes": t.route_id.nunique()})
service = pd.DataFrame(rows).pivot(index="agency", columns="day", values=["trips", "routes"])
service = service.reindex(columns=list(check_days), level=1)
display(service)
for agency in feeds:
    a, b = route_sets[(agency, "Fri Dec 18")], route_sets[(agency, "Christmas (Fri Dec 25)")]
    print(f"{agency}: {len(a - b)} of {len(a)} Friday routes don't run on Christmas "
          f"({100 * len(a - b) / max(len(a), 1):.0f}%)")
""")

md(r"""
**Early morning.** Sunday schedules start later. Routes with a trip starting by 6:00am, and trips starting between 5:30 and 6:30am (the window for a 7am shift).
""")

code(r"""
early = []
for agency, g in feeds.items():
    z = [p for p in GTFS if p.name.split("_")[0].upper() == agency][0]
    st = pd.read_csv(zipfile.ZipFile(z).open("stop_times.txt"), dtype=str, skipinitialspace=True,
                     usecols=["trip_id", "departure_time"])
    h = st.departure_time.str.split(":", expand=True).astype(int)
    first = (h[0] * 60 + h[1]).groupby(st.trip_id).min()
    for lab in ["Fri Dec 18", "Christmas (Fri Dec 25)"]:
        t = g["trips"][g["trips"].service_id.isin(services_on(g, check_days[lab]))]
        f = first.reindex(t.trip_id).to_numpy()
        early.append({"agency": agency, "day": lab, "routes running by 6am": t.route_id[f < 360].nunique(),
                      "trips starting 5:30-6:30am": int(((f >= 330) & (f < 390)).sum())})
early = pd.DataFrame(early).set_index(["agency", "day"])
display(early)
""")

md(r"""
Which Pace routes stop for Christmas? Pace is the suburbs' bus system, so this is where the gap is likely to be biggest.
""")

code(r"""
pr = feeds["PACE"]["routes"].set_index("route_id")
gone = sorted(route_sets[("PACE", "Fri Dec 18")] - route_sets[("PACE", "Christmas (Fri Dec 25)")])
pace_gone = pr.loc[gone, ["route_short_name", "route_long_name"]]
print(len(pace_gone), "Pace routes run on Friday, Dec 18 but not on Christmas. First 30:")
display(pace_gone.head(30))
""")

md(r"""
## 2 · Where people live and where the jobs are

- **Workers by home** (LODES RAC) and **jobs by workplace** (LODES WAC), 2023, by block, added up by block group. Downloaded once from the Census Bureau.
- **Households without a car** (ACS 2024 5-year, `B25044`), from the childcare project's download.
- **Place names** (Census places) so results can be read by town.
""")

code(r"""
def lodes(kind):
    f = RAW / f"il_{kind}_S000_JT00_2023.csv.gz"
    if not f.exists():
        url = f"https://lehd.ces.census.gov/data/lodes/LODES8/il/{kind}/il_{kind}_S000_JT00_2023.csv.gz"
        urllib.request.urlretrieve(url, f)
        print("downloaded", f.name)
    geo = "w_geocode" if kind == "wac" else "h_geocode"
    d = pd.read_csv(f, dtype={geo: str}, usecols=[geo] + list(INDUSTRIES.values())).rename(columns={geo: "block"})
    return d[d.block.str[2:5].isin(COUNTIES)]

wac, rac = lodes("wac"), lodes("rac")

blk = pd.read_csv(CC_RAW / "blocks2020_chicagoland.csv", dtype={"GEOID": str})
blk["bg"] = blk.GEOID.str[:12]
pts = blk.set_index("GEOID")[["INTPTLAT", "INTPTLON"]]

def weighted_point(g, w):
    # the block nearest the weighted center of the block group
    lat, lon = np.average(g.INTPTLAT, weights=g[w]), np.average(g.INTPTLON, weights=g[w])
    i = ((g.INTPTLAT - lat) ** 2 + ((g.INTPTLON - lon) * np.cos(np.radians(lat))) ** 2).idxmin()
    return pd.Series({"lat": g.INTPTLAT[i], "lon": g.INTPTLON[i]})

# origins: where people live
home = blk[blk.POP100 > 0].groupby("bg").apply(weighted_point, w="POP100", include_groups=False)
home["pop"] = blk.groupby("bg").POP100.sum()
r = rac.assign(bg=rac.block.str[:12]).groupby("bg")[list(INDUSTRIES.values())].sum()
for name, col in INDUSTRIES.items():
    home[f"workers: {name}"] = r[col].reindex(home.index).fillna(0)

# destinations: where the jobs are (job-weighted block; blocks without a point fall back to the block group's home point)
w = wac.merge(pts, left_on="block", right_index=True, how="left")
w["bg"] = w.block.str[:12]
have = w.dropna(subset=["INTPTLAT"])
work = have[have.C000 > 0].groupby("bg").apply(weighted_point, w="C000", include_groups=False)
jobs = w.groupby("bg")[list(INDUSTRIES.values())].sum()
missing = jobs.index.difference(work.index).intersection(home.index)
work = pd.concat([work, home.loc[missing, ["lat", "lon"]]])
for name, col in INDUSTRIES.items():
    work[f"jobs: {name}"] = jobs[col].reindex(work.index).fillna(0)
work = work[work["jobs: all jobs"] > 0]
print(f"jobs not placed (block group has no location): {jobs.C000.sum() - work['jobs: all jobs'].sum():,.0f}")

veh = pd.read_csv(CC_RAW / "acs2024_bg_vehicles.csv", dtype=str)
veh.index = veh.state + veh.county + veh.tract + veh["block group"]
veh = veh[["B25044_001E", "B25044_003E", "B25044_010E"]].apply(pd.to_numeric, errors="coerce")
home["households"] = veh.B25044_001E.reindex(home.index).fillna(0)
home["no_car"] = (veh.B25044_003E + veh.B25044_010E).reindex(home.index).fillna(0)

# place names and county
home["county"] = home.index.str[2:5].map(COUNTIES)
places = gpd.read_file(f"zip://{CC_RAW / 'cb_2024_17_place_500k.zip'}")[["NAME", "geometry"]].to_crs(4326)
hp = gpd.GeoDataFrame(home, geometry=gpd.points_from_xy(home.lon, home.lat), crs=4326)
hp = gpd.sjoin(hp, places, how="left", predicate="within")
hp = hp[~hp.index.duplicated()]
home["place"] = hp.NAME.fillna("unincorporated " + home.county)
home["area"] = np.where(home.place.eq("Chicago"), "Chicago", "Suburbs")

display(pd.DataFrame({"block groups (homes)": home.groupby("area").size(),
                      "people": home.groupby("area")["pop"].sum(),
                      **{f"workers: {n}": home.groupby("area")[f"workers: {n}"].sum() for n in INDUSTRIES},
                      "households with no car": home.groupby("area").no_car.sum()}).astype(int))
display(work[[f"jobs: {n}" for n in INDUSTRIES]].sum().astype(int).to_frame("jobs in the six counties"))
""")

md(r"""
## 3 · Route

Six travel-time tables: each day × each shift within 45 minutes, plus each day for the 7am shift within an hour. Every home block group to every job block group; only pairs within reach are kept.
""")

code(r"""
origins = gpd.GeoDataFrame({"id": home.index}, geometry=gpd.points_from_xy(home.lon, home.lat), crs=4326)
if TEST_ORIGINS:
    origins = origins.sample(TEST_ORIGINS, random_state=1)
dest = gpd.GeoDataFrame({"id": work.index}, geometry=gpd.points_from_xy(work.lon, work.lat), crs=4326)
tag = "test" if TEST_ORIGINS else "full"
RUNS = {(d, s, MAX_MIN): RES / f"ttm_{tag}_{d.replace(' ', '-')}_{s.split()[0]}.parquet" for d in DAYS for s in SHIFTS}
RUNS |= {(d, "7am shift", LONG_MIN): RES / f"ttm_{tag}_{d.replace(' ', '-')}_7am_{LONG_MIN}min.parquet" for d in DAYS}
print(f"{len(origins):,} origins, {len(dest):,} destinations, {sum(not p.exists() for p in RUNS.values())} runs to do")

if any(not p.exists() for p in RUNS.values()) and "network" not in globals():   # load once per kernel
    t0 = time.time()
    network = r5py.TransportNetwork(OSM, GTFS)
    print(f"network ready in {time.time() - t0:.0f} s")

for (d, s, mx), out in RUNS.items():
    if out.exists():
        print(f"{d}, {s}, {mx} min: already done"); continue
    dep = datetime.combine(DAYS[d], datetime.min.time()) + timedelta(minutes=SHIFTS[s])
    t1, parts = time.time(), []
    for i in range(0, len(origins), CHUNK):
        ttm = r5py.TravelTimeMatrix(network, origins=origins.iloc[i:i + CHUNK], destinations=dest, departure=dep,
                                    departure_time_window=timedelta(minutes=WINDOW),
                                    transport_modes=[r5py.TransportMode.TRANSIT, r5py.TransportMode.WALK],
                                    max_time=timedelta(minutes=mx), max_time_walking=timedelta(minutes=WALK_MAX))
        parts.append(pd.DataFrame(ttm).dropna(subset=["travel_time"]))
        print(f"  {d}, {s}, {mx} min: {min(i + CHUNK, len(origins)):,} of {len(origins):,} origins, {time.time() - t1:.0f} s")
    pd.concat(parts).to_parquet(out)
    print(f"{d}, {s}, {mx} min: done in {time.time() - t1:.0f} s")
""")

md(r"""
## 4 · Jobs within 45 minutes

For each home block group: the jobs it can reach, for each day and shift. Then the **change on Christmas**, averaged over the people who'd make that trip: all workers for all jobs, health care workers (by where they live) for health care jobs, and restaurant and hotel workers for restaurant and hotel jobs.

A worker-weighted average of percentage changes would let tiny numbers swing it, so the change is the ratio of the weighted totals: *Christmas access ÷ regular Friday access − 1*.
""")

code(r"""
def access(mx):
    a = {}
    for (d, s, m), p in RUNS.items():
        if m != mx:
            continue
        t = pd.read_parquet(p)
        t = t[t.travel_time <= mx]
        for name in INDUSTRIES:
            a[(d, s, name)] = (t.assign(j=t.to_id.map(work[f"jobs: {name}"])).groupby("from_id").j.sum()
                               .reindex(origins.id).fillna(0))
    a = pd.DataFrame(a)
    a.columns.names = ["day", "shift", "jobs"]
    return a

acc, acc_long = access(MAX_MIN), access(LONG_MIN)
H = home.loc[origins.id]

def summary(h, a):
    rows = {}
    for s in a.columns.get_level_values("shift").unique():
        for name in INDUSTRIES:
            w = h[f"workers: {name}"]
            reg, xm = (a[("regular Friday", s, name)] * w).sum() / w.sum(), (a[("Christmas", s, name)] * w).sum() / w.sum()
            rows[(s, name)] = {"regular Friday": reg, "Christmas": xm, "change %": 100 * (xm / reg - 1) if reg else np.nan}
    return pd.DataFrame(rows).T

print("Average jobs within 45 minutes by transit, for the workers in that industry, by where they live")
display(summary(H, acc).round({"regular Friday": 0, "Christmas": 0, "change %": 1}))
""")

md(r"""
**What if you leave earlier and ride up to an hour?** The 7am shift again, with 60 minutes door to door instead of 45, next to the 45-minute result. If Christmas still costs a big share of jobs with an hour, the loss isn't just about a slower trip.
""")

code(r"""
cmp = {}
for k, m in {"All six counties": H.area.notna(), "Chicago": H.area.eq("Chicago"), "Suburbs": H.area.eq("Suburbs")}.items():
    for lab, a in {f"{MAX_MIN} min": acc, f"{LONG_MIN} min": acc_long}.items():
        cmp[(k, lab)] = summary(H[m], a[m.to_numpy()]).loc["7am shift", "change %"]
cmp = pd.DataFrame(cmp)
print("7am shift: change in jobs within reach on Christmas (%), by commute limit")
display(cmp.round(1))
""")

md(r"""
## 5 · Chicago vs the suburbs, and by county
""")

code(r"""
parts = {"Chicago": H.area.eq("Chicago"), "Suburbs": H.area.eq("Suburbs")} | {c: H.county.eq(c) for c in COUNTIES.values()}
by_area = pd.concat({k: summary(H[m], acc[m.to_numpy()])["change %"] for k, m in parts.items()}, axis=1)
print("Change in jobs reachable within 45 minutes on Christmas vs a regular Friday (%)")
display(by_area.round(0))
""")

md(r"""
## 6 · Cut off

Averages hide the people who lose almost everything. Here: the share of workers in each industry whose Christmas access is **less than half** of their regular-Friday access, and the share who can reach **no job at all** in their industry within 45 minutes (among those who can reach at least one on a regular Friday).
""")

code(r"""
def cut_off(h, a):
    rows = {}
    for s in a.columns.get_level_values("shift").unique():
        for name in INDUSTRIES:
            w, reg, xm = h[f"workers: {name}"], a[("regular Friday", s, name)], a[("Christmas", s, name)]
            ok = reg > 0
            rows[(s, name)] = {"workers who can reach any on a regular Friday": w[ok].sum(),
                               "% lose more than half": 100 * w[ok & (xm < reg / 2)].sum() / w[ok].sum(),
                               "% reach none on Christmas": 100 * w[ok & (xm == 0)].sum() / w[ok].sum()}
    return pd.DataFrame(rows).T

cut = pd.concat({"Chicago": cut_off(H[H.area.eq("Chicago")], acc[H.area.eq("Chicago").to_numpy()]),
                 "Suburbs": cut_off(H[H.area.eq("Suburbs")], acc[H.area.eq("Suburbs").to_numpy()])})
display(cut.round(1))
cut_long = pd.concat({"Chicago": cut_off(H[H.area.eq("Chicago")], acc_long[H.area.eq("Chicago").to_numpy()]),
                      "Suburbs": cut_off(H[H.area.eq("Suburbs")], acc_long[H.area.eq("Suburbs").to_numpy()])})
print(f"Same for the 7am shift with up to {LONG_MIN} minutes:")
display(cut_long.round(1))
""")

md(r"""
## 7 · Households without a car

The people who depend on transit most. For each shift: households without a car, weighted the same way, and how many all-industry jobs they can reach.
""")

code(r"""
rows = {}
for k, m in {"Chicago": H.area.eq("Chicago"), "Suburbs": H.area.eq("Suburbs")}.items():
    w = H.no_car[m]
    for s in SHIFTS:
        reg = (acc.loc[m.to_numpy(), ("regular Friday", s, "all jobs")].to_numpy() * w).sum() / w.sum()
        xm = (acc.loc[m.to_numpy(), ("Christmas", s, "all jobs")].to_numpy() * w).sum() / w.sum()
        rows[(k, s)] = {"households with no car": w.sum(), "jobs in reach, regular Friday": reg,
                        "jobs in reach, Christmas": xm, "change %": 100 * (xm / reg - 1)}
nocar = pd.DataFrame(rows).T
display(nocar.round(1))
""")

md(r"""
## 8 · Map: health care jobs within reach for a 7am shift

The change on Christmas in health care jobs reachable within 45 minutes, by block group. Two greys, so "no change" isn't confused with "no transit to begin with":
- **Darker grey:** fewer than 1,000 health care jobs within reach by transit even on a regular Friday (of about 584,000 in the region). Christmas can't take much away from these places; transit barely works there on a normal day.
- **Lighter grey:** fewer than 20 health care workers live there.
""")

code(r"""
bgs = gpd.read_file(f"zip://{Path.home() / 'transit-access' / 'data' / 'raw' / 'cb_2024_17_bg_500k.zip'}")
bgs = bgs[bgs.COUNTYFP.isin(COUNTIES)].set_index("GEOID").to_crs(26916)
S, I = "7am shift", "health care"
m = bgs.join(pd.DataFrame({"reg": acc[("regular Friday", S, I)].to_numpy(), "xm": acc[("Christmas", S, I)].to_numpy(),
                           "w": H[f"workers: {I}"].to_numpy()}, index=origins.id), how="left")
m["chg"] = np.where(m.reg > 0, 100 * (m.xm / m.reg - 1), np.nan)
few, low = m.w.fillna(0) < 20, m.reg.fillna(0) < LOW_ACCESS
m.loc[few | low, "chg"] = np.nan
BINS, LABELS = [-100.01, -75, -50, -25, -5, 1000], ["lost 75-100%", "50-75%", "25-50%", "5-25%", "about the same"]
COLORS = ["#7f2704", "#d94801", "#fd8d3c", "#fdd0a2", "#deebf7"]
fig, ax = plt.subplots(figsize=(9, 11))
m[few].plot(ax=ax, color="#ececec", linewidth=0)
m[~few & low].plot(ax=ax, color="#bdbdbd", linewidth=0)
cls = pd.cut(m.chg, BINS, labels=False)
for k, c in enumerate(COLORS):
    if (cls == k).any():
        m[cls == k].plot(ax=ax, color=c, linewidth=0)
bgs.dissolve("COUNTYFP").boundary.plot(ax=ax, color="white", linewidth=1)
ax.legend([plt.Rectangle((0, 0), 1, 1, color=c) for c in COLORS + ["#bdbdbd", "#ececec"]],
          LABELS + [f"under {LOW_ACCESS:,} in reach even on a normal day", "fewer than 20 health care workers"],
          loc="lower left", frameon=False, title="Health care jobs within 45 min,\nChristmas vs a regular Friday", alignment="left")
ax.set_title("Getting to a 7am health care shift on Christmas by transit", loc="left")
ax.set_axis_off()
fig.savefig(FIG / f"{tag}_health_7am_change_map.png", dpi=150, bbox_inches="tight")
plt.show()
""")

md(r"""
## 9 · Hardest hit places

Towns (and Chicago as a whole) ranked by the **number of health care workers** who lose more than half of their reachable health care jobs on Christmas, for a 7am shift. Towns that cross county lines (Aurora, Elgin, Bolingbrook...) are counted once; the county shown is where most of their health care workers live. Only places with at least 200 health care workers.
""")

code(r"""
d = pd.DataFrame({"place": H.place.to_numpy(), "county": H.county.to_numpy(), "w": H[f"workers: {I}"].to_numpy(),
                  "reg": acc[("regular Friday", S, I)].to_numpy(), "xm": acc[("Christmas", S, I)].to_numpy()})
d["lose_half"] = (d.reg > 0) & (d.xm < d.reg / 2)
main_county = d.groupby(["place", "county"]).w.sum().reset_index().sort_values("w").groupby("place").county.last()
g = d.groupby("place").apply(lambda x: pd.Series({
    "health care workers": x.w.sum(),
    "losing more than half": x.w[x.lose_half].sum(),
    "avg jobs in reach, regular Friday": (x.reg * x.w).sum() / max(x.w.sum(), 1),
    "avg jobs in reach, Christmas": (x.xm * x.w).sum() / max(x.w.sum(), 1)}), include_groups=False)
g["change %"] = 100 * (g["avg jobs in reach, Christmas"] / g["avg jobs in reach, regular Friday"] - 1)
g["% losing more than half"] = 100 * g["losing more than half"] / g["health care workers"]
g.insert(0, "county", main_county)
worst = g[g["health care workers"] >= 200].sort_values("losing more than half", ascending=False).head(25)
display(worst.round(0))
""")

md(r"""
## 10 · Save
""")

code(r"""
service.to_csv(RES / "service_by_day.csv")
pace_gone.to_csv(RES / "pace_routes_not_running_christmas.csv")
early.to_csv(RES / "early_morning_service.csv")
summary(H, acc).to_csv(RES / f"{tag}_access_summary.csv")
cmp.to_csv(RES / f"{tag}_7am_45_vs_{LONG_MIN}min.csv")
cut_long.to_csv(RES / f"{tag}_cut_off_7am_{LONG_MIN}min.csv")
by_area.to_csv(RES / f"{tag}_change_by_area.csv")
cut.to_csv(RES / f"{tag}_cut_off.csv")
nocar.to_csv(RES / f"{tag}_no_car.csv")
g.to_csv(RES / f"{tag}_places_health_7am.csv")
out = home.loc[origins.id].copy()
for col in acc.columns:
    out[" | ".join(col)] = acc[col].to_numpy()
for col in acc_long.columns:
    out[" | ".join(col) + f" | {LONG_MIN} min"] = acc_long[col].to_numpy()
out.drop(columns=["lat", "lon"]).to_csv(RES / f"{tag}_access_by_block_group.csv")
print("saved to", RES)
""")

nb = {"cells": cells, "metadata": {"kernelspec": {"display_name": "Python 3 (geo)", "language": "python", "name": "python3"}},
      "nbformat": 4, "nbformat_minor": 5}
out = Path(__file__).resolve().parents[1] / "notebooks" / "01-christmas-transit.ipynb"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(nb, indent=1))
print("wrote", out)
