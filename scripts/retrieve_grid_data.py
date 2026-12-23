# GeoMEC © 2025 by WSP Hellas (formerly E3Modelling)
# SPDX-License-Identifier: AGPL-3.0-or-later

import logging, warnings
import pandas as pd, geopandas as gpd, networkx as nx, pypsa
from shapely.geometry import Point

logging.disable(logging.WARNING)
warnings.filterwarnings("ignore")

# PyPSA-Eur default country set
COUNTRIES = "AL AT BA BE BG CH CZ DE DK EE ES FI FR GB GR HR HU IE IT LT LU LV ME MK NL NO PL PT RO RS SE SI SK XK".split()
ISO2NUTS = {"GB": "UK", "GR": "EL"}  # ISO country code -> NUTS country prefix

# Cases with fixed values: the run's countries must be the case's countries or any subset of them
FIXED_CASES = {
    "lombardy": {"IT"},
    "north_sea": {"FR", "DE", "DK", "NL", "NO", "UK", "BE"},
}
COLS = ["r", "r.1", "link", "idlines", "tplabel", "Value"]
LABEL_ORDER = {"capacity_MVA": 0, "reactance": 1}


def load_nuts(path_2024, path_2021):
    """NUTS 2024 for all countries + UK regions (old UK codes) from the 2021 file."""
    n24, n21 = (d if "id" in d.columns else d.rename(columns={"NUTS_ID": "id"})
                for d in (gpd.read_file(path_2024), gpd.read_file(path_2021)))
    nuts = pd.concat([n24, n21[n21.id.str.startswith("UK")]], ignore_index=True).to_crs(3035)
    nuts["cc"] = nuts.id.str[:2]
    return nuts


def map_buses(n, nuts):
    """Bus -> NUTS2: nearest polygon of the bus's own country (0 distance if inside).
    Same logic as PyPSA-Eur's busmap_for_admin_regions."""
    buses = n.buses[n.buses.country.isin(COUNTRIES)].copy()
    pts = gpd.GeoDataFrame(buses[["country"]], geometry=gpd.points_from_xy(buses.x, buses.y), crs=4326).to_crs(3035)
    region = pd.Series(index=buses.index, dtype=object)
    for c, grp in pts.groupby("country"):
        shapes = nuts[nuts.cc == ISO2NUTS.get(c, c)]
        if shapes.empty:  # country without NUTS polygons -> whole country as one region
            region[grp.index] = c + "00"
            continue
        j = gpd.sjoin_nearest(grp, shapes[["id", "geometry"]], how="left")
        region[grp.index] = j[~j.index.duplicated()]["id"]
    buses["region"] = region
    return buses


def ac_pairs(n, buses):
    """Lines crossing a NUTS2 border, aggregated per region pair."""
    lt = n.line_types
    L = n.lines[n.lines.bus0.isin(buses.index) & n.lines.bus1.isin(buses.index)].copy()
    # x computed from the line type, in Ohm at the line's own voltage
    L["x"] = L.type.map(lt.x_per_length) * L.length / L.num_parallel
    r0, r1 = L.bus0.map(buses.region), L.bus1.map(buses.region)
    L = L[r0 != r1]
    L["ra"] = pd.concat([r0, r1], axis=1).loc[L.index].min(axis=1)
    L["rb"] = pd.concat([r0, r1], axis=1).loc[L.index].max(axis=1)
    G = (L.groupby(["ra", "rb"])
           .agg(cap=("s_nom", "sum"), x=("x", lambda x: 1 / (1 / x).sum()))
           .reset_index().sort_values(["ra", "rb"]).reset_index(drop=True))
    G["id"] = ["e%04d%s-%s" % (i + 1, a, b) for i, (a, b) in enumerate(zip(G.ra, G.rb))]
    return G


def hvdc_pairs(n, buses, nuts):
    """Follow each DC cable to the AC bus at both ends:
    AC bus - converter - DC bus - DC cable(s) - DC bus - converter - AC bus."""
    lk = n.links
    dclines = lk[lk.carrier == "DC"]
    dc2ac = {}
    for _, r in lk[lk.carrier != "DC"].iterrows():
        dcb, acb = (r.bus0, r.bus1) if n.buses.at[r.bus0, "carrier"] == "DC" else (r.bus1, r.bus0)
        dc2ac.setdefault(dcb, acb)
    adj = {}
    for name, r in dclines.iterrows():
        adj.setdefault(r.bus0, []).append((r.bus1, name))
        adj.setdefault(r.bus1, []).append((r.bus0, name))

    def region_of(b):
        if b in dc2ac and dc2ac[b] in buses.index:
            return buses.at[dc2ac[b], "region"]
        # fallback: region of the DC bus by its own location
        c = n.buses.at[b, "country"]
        if c not in COUNTRIES:
            return None
        sh = nuts[nuts.cc == ISO2NUTS.get(c, c)]
        if sh.empty:
            return c + "00"
        p = gpd.GeoDataFrame(geometry=[Point(n.buses.at[b, "x"], n.buses.at[b, "y"])], crs=4326).to_crs(3035)
        return gpd.sjoin_nearest(p, sh[["id", "geometry"]]).id.iloc[0]

    recs, seen = [], set()
    for name, r in dclines.iterrows():
        if name in seen:
            continue
        chain, ends, pn = [name], [], [r.p_nom]
        for start in (r.bus0, r.bus1):  # walk through intermediate DC buses (no converter, two cables)
            cur, came = start, name
            while cur not in dc2ac and len(adj.get(cur, [])) == 2:
                cur, came = [(b, l) for b, l in adj[cur] if l != came][0]
                chain.append(came)
                pn.append(dclines.at[came, "p_nom"])
            ends.append(cur)
        seen.update(chain)
        ra, rb = region_of(ends[0]), region_of(ends[1])
        if ra and rb and ra != rb:
            recs.append(dict(ra=min(ra, rb), rb=max(ra, rb), p_nom=min(pn)))
    H = (pd.DataFrame(recs).groupby(["ra", "rb"]).agg(cap=("p_nom", "sum"))
           .reset_index().sort_values(["ra", "rb"]).reset_index(drop=True))
    H["x"] = 0.0
    H["id"] = ["e%04d%s-%s" % (2001 + i, a, b) for i, (a, b) in enumerate(zip(H.ra, H.rb))]
    return H


def run_pairs(P, countries, first_id):
    """Keep only the pairs whose two regions are both in the run's countries, and number them again."""
    if countries:
        run = {ISO2NUTS.get(c, c) for c in countries}
        P = P[P.ra.str[:2].isin(run) & P.rb.str[:2].isin(run)].reset_index(drop=True)
        P["id"] = ["e%04d%s-%s" % (first_id + i, a, b) for i, (a, b) in enumerate(zip(P.ra, P.rb))]
    return P


def to_long(df):
    """Each pair in both directions, one capacity row and one reactance row."""
    rows = []
    for _, r in df.iterrows():
        for r0, r1 in ((r.ra, r.rb), (r.rb, r.ra)):
            rows.append((r0, r1, f"{r0}-{r1}", r.id, "capacity_MVA", int(round(r.cap))))
            rows.append((r0, r1, f"{r0}-{r1}", r.id, "reactance", round(float(r.x), 2)))
    out = pd.DataFrame(rows, columns=COLS)
    return out.sort_values(
        ["r", "r.1", "tplabel"],
        key=lambda s: s.map(LABEL_ORDER) if s.name == "tplabel" else s,
        kind="stable")


def read_fixed(path):
    """Read a PyPSA case file (r, r, link, idlines, tplabel, Value) and keep its rows exactly as they
    are. Only if a connection is missing its reverse direction, that row is added."""
    f = pd.read_csv(path, sep=None, engine="python", dtype=str, skip_blank_lines=True).dropna(how="all")
    f = f.iloc[:, :6]
    f.columns = COLS
    for c in ["r", "r.1", "link", "idlines"]:
        f[c] = f[c].str.strip().str.replace("Dec-00", "DEC0")  # undo Excel's date conversion of DEC0
    f["tplabel"] = f.tplabel.str.strip()
    f["Value"] = pd.to_numeric(f.Value)
    have = set(zip(f["r"], f["r.1"], f.idlines, f.tplabel))
    missing = [(r1, r0, f"{r1}-{r0}", i, t, v)
               for r0, r1, _, i, t, v in f[COLS].itertuples(index=False)
               if (r1, r0, i, t) not in have]
    if missing:
        print(f"{path}: added {len(missing)} missing reverse-direction rows")
        f = pd.concat([f, pd.DataFrame(missing, columns=COLS)], ignore_index=True)
    return f.reset_index(drop=True)


def pick_case(countries):
    """Name of the case that contains all of the run's countries, else None."""
    run = {ISO2NUTS.get(c, c) for c in (countries or [])}
    if not run:
        return None
    for name, cs in FIXED_CASES.items():
        if run <= cs:
            return name
    return None


def keep_countries(f, countries):
    """Keep only the connections whose two regions are both in the run's countries."""
    run = {ISO2NUTS.get(c, c) for c in countries}
    cc0 = f["r"].str[:2].replace(ISO2NUTS)
    cc1 = f["r.1"].str[:2].replace(ISO2NUTS)
    return f[cc0.isin(run) & cc1.isin(run)].reset_index(drop=True)


def main(base, nuts2024, nuts2021, out_csv, countries=None, fixed_files=None):
    case = pick_case(countries)
    if case:
        path = (fixed_files or {}).get(case)
        if not path:
            raise ValueError(f"countries match '{case}', but no {case} file was given")
        out = read_fixed(path)
        if {ISO2NUTS.get(c, c) for c in countries} != FIXED_CASES[case]:  # subset of the case
            out = keep_countries(out, countries)
        if out.empty:
            raise ValueError(f"no connections for {sorted(countries)} in the {case} file: {path}")
        out.columns = ["r", "r", "link", "idlines", "tplabel", "Value"]
        out.to_csv(out_csv, index=False)
        print(f"fixed values: {case} -> {path} ({len(out)} rows, {out.idlines.nunique()} connections)")
        return

    n = pypsa.Network(base)
    nuts = load_nuts(nuts2024, nuts2021)
    buses = map_buses(n, nuts)
    G = run_pairs(ac_pairs(n, buses), countries, 1)
    H = run_pairs(hvdc_pairs(n, buses, nuts), countries, 2001)
    if G.empty and H.empty:
        raise ValueError(f"no connections between NUTS2 regions for {countries} in {base}")
    out = pd.concat([to_long(G), to_long(H)], ignore_index=True)

    regs = set(G.ra) | set(G.rb) | set(H.ra) | set(H.rb)
    g = nx.Graph()
    g.add_edges_from(zip(G.ra, G.rb))
    g.add_edges_from(zip(H.ra, H.rb))
    print(f"computed - AC pairs: {len(G)}, HVDC pairs: {len(H)}, regions: {len(regs)}, "
          f"connected components: {nx.number_connected_components(g)}")
    run = {ISO2NUTS.get(c, c) for c in (countries or COUNTRIES)}
    print("regions with buses but no connection:", sorted(x for x in set(buses.region) - regs if x[:2] in run))

    out.columns = ["r", "r", "link", "idlines", "tplabel", "Value"]
    out.to_csv(out_csv, index=False)
    print(f"written: {len(out)} rows, {out.idlines.nunique()} connections")


main(snakemake.input.base, snakemake.input.nuts2024, snakemake.input.nuts2021,
     snakemake.output.csv,
     countries=snakemake.params.countries,
     fixed_files={"north_sea": snakemake.input.north_sea, "lombardy": snakemake.input.lombardy})
