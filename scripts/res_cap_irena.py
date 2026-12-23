from pathlib import Path
import argparse
import json
import re
import sys
import unicodedata
import pandas as pd
import geopandas as gpd
import requests
from openpyxl import load_workbook

# NOTE: All the run settings live inside main() (and can be overridden from the command line).

# ---- Column names (match your tracker headers) ----
COUNTRY_COL = "Country/Area"
REGION_COL  = "Region"
LON_COL     = "Longitude"
LAT_COL     = "Latitude"
STATE_COL   = "State/Province"
MAJOR_COL   = "Major area (prefecture, district)"
LOCAL_COL   = "Local area (taluk, county)"
CITY_COL    = "City"
STATUS_COL  = "Status"
CAP_COL     = "Capacity (MW)"
SOLAR_TECH_COL    = "Technology Type"
INSTALL_TRUTH_COL = "Installation Type"
INSTALL_OUT_COL   = "INSTALL_TYPE"

# ---- Debug prints (usually keep False) ----
DEBUG_WIND_CLASS = False
DEBUG_HYDRO = False
DEBUG_SOURCE = False


# ============ REFERENCE DATA / MAPPINGS (rarely edited) ============

IRENA_API_URL = (
    "https://pxweb.irena.org/api/v1/en/IRENASTAT/"
    "Power%20Capacity%20and%20Generation/Country_ELECCAP_2026_H1_v-PX%201.px"
)

# Wind/solar only. Hydro always comes from EUROSTAT.
IRENA_TECH = {
    "solar_pv":  "2",
    "solar_csp": "3",
    "wind_on":   "5",
    "wind_off":  "6",
}
IRENA_TECH_NAME = {
    "2": "Solar photovoltaic",
    "3": "Solar thermal energy",
    "5": "Onshore wind energy",
    "6": "Offshore wind energy",
}

IRENA_EU = {
    "AUT": ("AT", "Austria"),
    "BEL": ("BE", "Belgium"),
    "BGR": ("BG", "Bulgaria"),
    "HRV": ("HR", "Croatia"),
    "CYP": ("CY", "Cyprus"),
    "CZE": ("CZ", "Czechia"),
    "DNK": ("DK", "Denmark"),
    "EST": ("EE", "Estonia"),
    "FIN": ("FI", "Finland"),
    "FRA": ("FR", "France"),
    "DEU": ("DE", "Germany"),
    "GRC": ("EL", "Greece"),
    "HUN": ("HU", "Hungary"),
    "IRL": ("IE", "Ireland"),
    "ITA": ("IT", "Italy"),
    "LVA": ("LV", "Latvia"),
    "LTU": ("LT", "Lithuania"),
    "LUX": ("LU", "Luxembourg"),
    "MLT": ("MT", "Malta"),
    "NLD": ("NL", "Netherlands"),
    "POL": ("PL", "Poland"),
    "PRT": ("PT", "Portugal"),
    "ROU": ("RO", "Romania"),
    "SVK": ("SK", "Slovakia"),
    "SVN": ("SI", "Slovenia"),
    "ESP": ("ES", "Spain"),
    "SWE": ("SE", "Sweden"),
    "NOR": ("NO", "Norway"),
    "CHE": ("CH", "Switzerland"),
    "GBR": ("UK", "United Kingdom"),
    "ISL": ("IS", "Iceland"),
    "SRB": ("RS", "Serbia"),
    "BIH": ("BA", "Bosnia and Herzegovina"),
    "MKD": ("MK", "North Macedonia"),
    "MNE": ("ME", "Montenegro"),
    "ALB": ("AL", "Albania"),
    "XKX": ("XK", "Kosovo"),
    "TUR": ("TR", "Türkiye"),
    "MDA": ("MD", "Moldova"),
    "UKR": ("UA", "Ukraine"),
    "GEO": ("GE", "Georgia"),
}

EU_COUNTRIES_RAW = {
    "Austria", "Belgium", "Bulgaria", "Croatia", "Cyprus", "Czech Republic",
    "Denmark", "Estonia", "Finland", "France", "Germany", "Greece", "Hungary",
    "Ireland", "Italy", "Latvia", "Lithuania", "Luxembourg", "Malta",
    "Netherlands", "Poland", "Portugal", "Romania", "Slovakia", "Slovenia",
    "Spain", "Sweden",
    "Czechia", "Hellenic Republic", "Republic of Ireland",
}
EU_AREAS_RAW = {
    "Åland Islands", "Aland Islands",
    "Azores", "Madeira",
    "Canary Islands", "Canarias", "Islas Canarias",
    "Ceuta", "Melilla",
    "Guadeloupe", "Martinique", "French Guiana", "Guyane",
    "Réunion", "Reunion", "Mayotte",
}
AREA_TO_PARENT_RAW = {
    "Åland Islands": "Finland",
    "Aland Islands": "Finland",
    "Azores": "Portugal",
    "Madeira": "Portugal",
    "Canary Islands": "Spain",
    "Canarias": "Spain",
    "Islas Canarias": "Spain",
    "Ceuta": "Spain",
    "Melilla": "Spain",
    "Guadeloupe": "France",
    "Martinique": "France",
    "French Guiana": "France",
    "Guyane": "France",
    "Réunion": "France",
    "Reunion": "France",
    "Mayotte": "France",
}

HYDRO_COUNTRY_MAP = {
    "AL": "Albania", "AT": "Austria", "BE": "Belgium", "BG": "Bulgaria", "CY": "Cyprus", "CZ": "Czechia",
    "DE": "Germany", "DK": "Denmark", "EE": "Estonia", "EL": "Greece", "ES": "Spain", "FI": "Finland", "FR": "France",
    "HR": "Croatia", "HU": "Hungary", "IE": "Ireland", "IT": "Italy", "LT": "Lithuania", "LU": "Luxembourg", "LV": "Latvia",
    "MT": "Malta", "NL": "Netherlands", "PL": "Poland", "PT": "Portugal", "RO": "Romania", "SE": "Sweden", "SI": "Slovenia",
    "SK": "Slovakia", "NO": "Norway", "LI": "Liechtenstein", "BA": "Bosnia and Herzegovina", "ME": "Montenegro", "MD": "Moldova",
    "MK": "North Macedonia", "GE": "Georgia", "RS": "Serbia", "TR": "Türkiye", "XK": "Kosovo*", "CH": "Switzerland", "UK": "United Kingdom",
}

COUNTRIES: list[str] = []

# NUTS2 prefix (ISO2) -> country name. The country of a region is decided by its
# NUTS code, never by the tracker's "Country/Area" text, so that every region
# belongs to exactly one country and the shares inside a country sum to 1.
NUTS2_COUNTRY = dict(HYDRO_COUNTRY_MAP)
NUTS2_COUNTRY.update({iso2: name for _iso3, (iso2, name) in IRENA_EU.items()})


def _country_from_nuts(nuts_id):
    p = str(nuts_id).strip().upper()[:2]
    return NUTS2_COUNTRY.get(p)


def norm_key(x) -> str:
    if x is None or (isinstance(x, float) and pd.isna(x)):
        return ""
    s = str(x).strip().lower()
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = re.sub(r"[^\w]+", " ", s, flags=re.UNICODE)
    s = re.sub(r"\s+", " ", s).strip()
    return s

EU_COUNTRIES  = {norm_key(x) for x in EU_COUNTRIES_RAW}
EU_AREAS      = {norm_key(x) for x in EU_AREAS_RAW}
EU_TOKENS     = EU_COUNTRIES | EU_AREAS
AREA_TO_PARENT = {norm_key(k): v for k, v in AREA_TO_PARENT_RAW.items()}

def _value_counts_mode(s: pd.Series):
    s = s.dropna()
    if s.empty:
        return None
    return s.value_counts().idxmax()

ALIASES = {
    norm_key("Hellenic Republic"): norm_key("Greece"),
    norm_key("Czech Republic"): norm_key("Czechia"),
    norm_key("Republic of Ireland"): norm_key("Ireland"),
    norm_key("Türkiye"): norm_key("Turkey"),
    norm_key("United Kingdom of Great Britain and Northern Ireland"): norm_key("United Kingdom"),
}
def _country_join_key(x) -> str:
    k = norm_key(x)
    if k in AREA_TO_PARENT:
        k = norm_key(AREA_TO_PARENT[k])
    return ALIASES.get(k, k)

def _norm_str(x) -> str:
    if x is None:
        return ""
    s = str(x).strip()
    s = re.sub(r"\s+", " ", s)
    return s.casefold()


def eu_keep_filter(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["IS_EU_NUTS"] = out["NUTS_ID"].notna() if "NUTS_ID" in out.columns else False
    if COUNTRY_COL in out.columns:
        out["_country_norm"] = out[COUNTRY_COL].map(norm_key)
        out["IS_EU_COUNTRY_OR_AREA"] = out["_country_norm"].isin(EU_TOKENS)
    else:
        out["_country_norm"] = ""
        out["IS_EU_COUNTRY_OR_AREA"] = False
    out["EU_KEEP"] = out["IS_EU_NUTS"] | out["IS_EU_COUNTRY_OR_AREA"]
    return out.loc[out["EU_KEEP"]].copy()

def filter_by_config_countries(df: pd.DataFrame) -> pd.DataFrame:
    if not COUNTRIES:
        return df
    if "NUTS_ID" not in df.columns:
        return df
    pref = df["NUTS_ID"].astype(str).str.strip().str[:2].str.upper()
    return df.loc[pref.isin(set(COUNTRIES))].copy()


def clean_cols(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = (
        df.columns.astype(str)
        .str.replace(" ", " ", regex=False)
        .str.strip()
        .str.replace(r"\s+", " ", regex=True)
    )
    return df

def read_excel_sheets(xlsx_path: Path) -> list[str]:
    return list(pd.ExcelFile(xlsx_path).sheet_names)

def load_layer(f: str, nuts_level: int, crs_out="EPSG:3035") -> gpd.GeoDataFrame:
    g = gpd.read_file(f)
    if g.crs is None:
        g = g.set_crs(crs_out)
    g = g.to_crs(crs_out)
    if "NUTS_ID" not in g.columns:
        for cand in ["NUTS2_ID", "NUTS2", "CODE", "ID"]:
            if cand in g.columns:
                g = g.rename(columns={cand: "NUTS_ID"})
                break
    if "NUTS_ID" not in g.columns:
        raise KeyError(f"NUTS_ID not found in {f}. Columns: {list(g.columns)}")
    if "LEVL_CODE" in g.columns:
        g = g.loc[g["LEVL_CODE"] == nuts_level].copy()
        g = g[["NUTS_ID", "LEVL_CODE", "geometry"]]
    else:
        g = g[["NUTS_ID", "geometry"]].copy()
        g["LEVL_CODE"] = nuts_level
        g = g[["NUTS_ID", "LEVL_CODE", "geometry"]]
    return g[["NUTS_ID", "LEVL_CODE", "geometry"]].copy()

def make_points_gdf(df: pd.DataFrame, lon_col: str, lat_col: str, crs_in="EPSG:4326") -> gpd.GeoDataFrame:
    df = df.copy()
    df[lon_col] = pd.to_numeric(df[lon_col], errors="coerce")
    df[lat_col] = pd.to_numeric(df[lat_col], errors="coerce")
    df = df.dropna(subset=[lon_col, lat_col])
    df = df.loc[(df[lat_col].abs() <= 90) & (df[lon_col].abs() <= 180)].copy()
    return gpd.GeoDataFrame(df, geometry=gpd.points_from_xy(df[lon_col], df[lat_col]), crs=crs_in)

def assign_nuts(
    df: pd.DataFrame,
    nuts_gdf: gpd.GeoDataFrame,
    lon_col=LON_COL,
    lat_col=LAT_COL,
    crs_in="EPSG:4326",
    crs_out="EPSG:3035",
) -> gpd.GeoDataFrame:
    df = clean_cols(df)
    if lon_col not in df.columns or lat_col not in df.columns:
        raise KeyError(f"Missing coord columns: {lat_col}, {lon_col}. Have: {list(df.columns)}")
    pts = make_points_gdf(df, lon_col=lon_col, lat_col=lat_col, crs_in=crs_in).to_crs(crs_out)
    j = (
        gpd.sjoin(pts, nuts_gdf[["NUTS_ID", "geometry"]], predicate="within", how="left")
        .drop(columns=["index_right"], errors="ignore")
    )
    miss = j["NUTS_ID"].isna()
    if miss.any():
        j2 = (
            gpd.sjoin(j.loc[miss], nuts_gdf[["NUTS_ID", "geometry"]], predicate="intersects", how="left")
            .drop(columns=["index_right"], errors="ignore")
        )
        if "NUTS_ID_right" in j2.columns:
            src = "NUTS_ID_right"
        elif "NUTS_ID" in j2.columns:
            src = "NUTS_ID"
        else:
            candidates = [c for c in j2.columns if c.startswith("NUTS_ID")]
            if not candidates:
                raise KeyError(f"No NUTS_ID-like column in intersects join. Columns: {list(j2.columns)}")
            src = candidates[0]
        j.loc[miss, "NUTS_ID"] = j2[src].to_numpy()
    return j


def classify_wind_installation(wind_pts: gpd.GeoDataFrame, offshore_gdf: gpd.GeoDataFrame | None) -> gpd.GeoDataFrame:
    w = wind_pts.copy()
    w[INSTALL_OUT_COL] = "Wind_On"
    if INSTALL_TRUTH_COL in w.columns:
        t = (
            w[INSTALL_TRUTH_COL]
            .astype(str)
            .str.replace(" ", " ", regex=False)
            .str.strip()
            .str.casefold()
        )
        is_on = t.eq("onshore") | t.str.contains(r"\bonshore\b", regex=True, na=False)
        is_off = t.eq("offshore") | t.str.contains(r"\boffshore\b", regex=True, na=False)
        w.loc[is_off, INSTALL_OUT_COL] = "Wind_Off"
        w.loc[is_on,  INSTALL_OUT_COL] = "Wind_On"
        if DEBUG_WIND_CLASS:
            print("[DEBUG][CLASSIFY] truth ON =", int(is_on.sum()), "OFF =", int(is_off.sum()), flush=True)
        return w
    if offshore_gdf is None or offshore_gdf.empty or w.empty:
        return w
    jj = gpd.sjoin(
        w, offshore_gdf[["NUTS_ID", "geometry"]], predicate="within", how="left",
    ).drop(columns=["index_right"], errors="ignore")
    offshore_mask = jj["NUTS_ID_right"].notna() if "NUTS_ID_right" in jj.columns else jj["NUTS_ID"].notna()
    w.loc[offshore_mask.to_numpy(), INSTALL_OUT_COL] = "Wind_Off"
    return w


def fill_missing_from_admin_fields(joined: pd.DataFrame) -> pd.DataFrame:
    out = joined.copy()
    if "NUTS_ID" not in out.columns:
        out["NUTS_ID"] = pd.NA

    def add_norm(col, newcol):
        out[newcol] = out[col].map(norm_key) if col in out.columns else ""

    add_norm(COUNTRY_COL, "_cn")
    add_norm(STATE_COL, "_st")
    add_norm(MAJOR_COL, "_mj")
    add_norm(LOCAL_COL, "_lc")
    add_norm(CITY_COL, "_ct")

    for col, key in ((STATE_COL, "_st"), (MAJOR_COL, "_mj"), (COUNTRY_COL, "_cn")):
        if col not in out.columns:
            continue
        m = (
            out.loc[out["NUTS_ID"].notna() & (out[key] != ""), [key, "NUTS_ID"]]
            .groupby(key)["NUTS_ID"]
            .agg(_value_counts_mode)
        )
        miss = out["NUTS_ID"].isna() & (out[key] != "")
        fill = out.loc[miss, key].map(m)
        ok = fill.notna()
        if ok.any():
            out.loc[fill.index[ok], "NUTS_ID"] = fill.loc[fill.index[ok]].to_numpy()
    return out


def compute_nuts_shares_operating_by_install(df: pd.DataFrame) -> pd.DataFrame:
    d = df.copy()
    for col in ("NUTS_ID", STATUS_COL, CAP_COL, COUNTRY_COL, INSTALL_OUT_COL):
        if col not in d.columns:
            raise KeyError(f"Missing '{col}' for install shares computation.")
    d[STATUS_COL] = d[STATUS_COL].astype(str)
    d["_status_norm"] = d[STATUS_COL].map(norm_key)
    d[CAP_COL] = pd.to_numeric(d[CAP_COL], errors="coerce")
    d["_country_norm_orig"] = d[COUNTRY_COL].map(norm_key)
    d["_country_label_orig"] = d[COUNTRY_COL].astype(str).str.strip()
    d["_country_label_orig"] = d["_country_label_orig"].mask(d["_country_label_orig"].isin(["", "nan", "None"]), pd.NA)
    d["_country_label_group"] = d["_country_norm_orig"].map(AREA_TO_PARENT).fillna(d["_country_label_orig"])
    d = d.loc[
        d["NUTS_ID"].notna()
        & d["_status_norm"].str.contains(r"\boperat", regex=True, na=False)
        & d[CAP_COL].notna()
    ].copy()
    # Country is decided by the NUTS2 code, not by the tracker's country text.
    d["_country_label_group"] = d["NUTS_ID"].map(_country_from_nuts).fillna(d["_country_label_group"])
    d = filter_by_config_countries(d)
    if d.empty:
        return pd.DataFrame(columns=["NUTS_ID", "COUNTRY_LABEL", INSTALL_OUT_COL, "COUNTRY_TOTAL_MW", "SHARE_IN_COUNTRY"])
    base = (
        d.groupby(["NUTS_ID", INSTALL_OUT_COL], as_index=False)[CAP_COL]
        .sum()
        .rename(columns={CAP_COL: "BASE_CAPACITY_MW"})
    )
    country_label = (
        d.groupby(["NUTS_ID", INSTALL_OUT_COL])["_country_label_group"]
        .agg(_value_counts_mode)
        .rename("COUNTRY_LABEL")
        .reset_index()
    )
    base = base.merge(country_label, on=["NUTS_ID", INSTALL_OUT_COL], how="left")
    base["COUNTRY_TOTAL_MW"] = base.groupby(["COUNTRY_LABEL", INSTALL_OUT_COL])["BASE_CAPACITY_MW"].transform("sum")
    base["SHARE_IN_COUNTRY"] = base["BASE_CAPACITY_MW"] / base["COUNTRY_TOTAL_MW"]
    return base[["NUTS_ID", "COUNTRY_LABEL", INSTALL_OUT_COL, "COUNTRY_TOTAL_MW", "SHARE_IN_COUNTRY"]].copy()


def _solar_tech_group(v: object) -> str:
    s = norm_key(v)
    if not s:
        return "PV"
    if "thermal" in s or "csp" in s or "concentr" in s:
        return "CSP"
    return "PV"


def compute_nuts_shares_operating_solar_by_tech(df: pd.DataFrame) -> pd.DataFrame:
    d = df.copy()
    for col in ("NUTS_ID", STATUS_COL, CAP_COL, COUNTRY_COL):
        if col not in d.columns:
            raise KeyError(f"Missing '{col}' for solar shares computation.")
    if SOLAR_TECH_COL not in d.columns:
        d[SOLAR_TECH_COL] = "PV"
    d[STATUS_COL] = d[STATUS_COL].astype(str)
    d["_status_norm"] = d[STATUS_COL].map(norm_key)
    d[CAP_COL] = pd.to_numeric(d[CAP_COL], errors="coerce")
    d["_country_norm_orig"] = d[COUNTRY_COL].map(norm_key)
    d["_country_label_orig"] = d[COUNTRY_COL].astype(str).str.strip()
    d["_country_label_orig"] = d["_country_label_orig"].mask(d["_country_label_orig"].isin(["", "nan", "None"]), pd.NA)
    d["_country_label_group"] = d["_country_norm_orig"].map(AREA_TO_PARENT).fillna(d["_country_label_orig"])
    d["SOLAR_TECH"] = d[SOLAR_TECH_COL].map(_solar_tech_group)
    d = d.loc[
        d["NUTS_ID"].notna()
        & d["_status_norm"].str.contains(r"\boperat", regex=True, na=False)
        & d[CAP_COL].notna()
    ].copy()
    # Country is decided by the NUTS2 code, not by the tracker's country text.
    d["_country_label_group"] = d["NUTS_ID"].map(_country_from_nuts).fillna(d["_country_label_group"])
    d = filter_by_config_countries(d)
    if d.empty:
        return pd.DataFrame(
            columns=[
                "NUTS_ID", "COUNTRY_LABEL", "SOLAR_TECH",
                "COUNTRY_TOTAL_MW", "COUNTRY_TECH_TOTAL_MW",
                "TECH_SHARE_IN_COUNTRY", "SHARE_IN_COUNTRY_TECH",
            ]
        )
    base = (
        d.groupby(["NUTS_ID", "SOLAR_TECH"], as_index=False)[CAP_COL]
        .sum()
        .rename(columns={CAP_COL: "BASE_TECH_MW"})
    )
    country_label = (
        d.groupby(["NUTS_ID", "SOLAR_TECH"])["_country_label_group"]
        .agg(_value_counts_mode)
        .rename("COUNTRY_LABEL")
        .reset_index()
    )
    base = base.merge(country_label, on=["NUTS_ID", "SOLAR_TECH"], how="left")
    base["COUNTRY_TECH_TOTAL_MW"] = base.groupby(["COUNTRY_LABEL", "SOLAR_TECH"])["BASE_TECH_MW"].transform("sum")
    base["COUNTRY_TOTAL_MW"] = base.groupby(["COUNTRY_LABEL"])["BASE_TECH_MW"].transform("sum")
    base["TECH_SHARE_IN_COUNTRY"] = base["COUNTRY_TECH_TOTAL_MW"] / base["COUNTRY_TOTAL_MW"].replace({0: pd.NA})
    base["SHARE_IN_COUNTRY_TECH"] = base["BASE_TECH_MW"] / base["COUNTRY_TECH_TOTAL_MW"].replace({0: pd.NA})
    return base[
        [
            "NUTS_ID", "COUNTRY_LABEL", "SOLAR_TECH",
            "COUNTRY_TOTAL_MW", "COUNTRY_TECH_TOTAL_MW",
            "TECH_SHARE_IN_COUNTRY", "SHARE_IN_COUNTRY_TECH",
        ]
    ].copy()


# ==================== EUROSTAT: WIND / SOLAR ====================

def _to_float_euro(v):
    if v is None:
        return None
    s = str(v).strip()
    if (not s) or (s == ":"):
        return None
    s = s.replace(",", "")
    try:
        return float(s)
    except Exception:
        return None

def _infer_tech_from_c6(ws) -> str | None:
    v = ws["C6"].value
    if v is None:
        return None
    t = str(v).strip().lower().replace(" ", " ")
    t = re.sub(r"\s+", " ", t)
    if "wind on" in t or t == "wind on shore":
        return "wind_on"
    if "wind off" in t or t == "wind off shore":
        return "wind_off"
    if "solar" in t or "photovoltaic" in t or "pv" in t:
        return "solar"
    return None

def _find_time_row(ws, search_rows: int = 200) -> int | None:
    for r in range(1, search_rows + 1):
        v = ws.cell(row=r, column=1).value
        if v is None:
            continue
        if str(v).strip().casefold() == "time":
            return r
    return None

def _get_year_value(ws, r: int, c: int):
    if c is None:
        return None
    v = _to_float_euro(ws.cell(row=r, column=c).value)
    if v is not None:
        return v
    if c > 1:
        v = _to_float_euro(ws.cell(row=r, column=c - 1).value)
        if v is not None:
            return v
    v = _to_float_euro(ws.cell(row=r, column=c + 1).value)
    if v is not None:
        return v
    return None

def _parse_year_cols_time_row(ws, time_row: int, start_col: int = 2, max_col: int = 21) -> dict:
    col_by_year: dict[int, int] = {}
    for c in range(start_col, max_col + 1):
        v = ws.cell(row=time_row, column=c).value
        if v is None:
            continue
        s = str(v).strip()
        if (not s) or (s == ":"):
            continue
        try:
            y = int(float(s))
        except Exception:
            continue
        if 1900 <= y <= 2100:
            col_by_year[y] = min(col_by_year.get(y, c), c)
    return col_by_year

def extract_eurostat_wind_solar_prefer_year(
    eurostat_xlsx: Path,
    prefer_year: int = 2023,
    fallback_year: int = 2024,
    max_col: int = 21,
) -> dict:
    """Returns {'wind_on': df, 'wind_off': df, 'solar': df} with COUNTRY_LABEL / CAP_SOURCE_MW / YEAR."""
    wb = load_workbook(eurostat_xlsx, data_only=True)
    out = {"wind_on": [], "wind_off": [], "solar": []}
    for sh in wb.sheetnames:
        ws = wb[sh]
        tech = _infer_tech_from_c6(ws)
        if tech is None:
            continue
        time_row = _find_time_row(ws)
        if time_row is None:
            continue
        if str(ws.cell(row=time_row, column=1).value or "").strip().casefold() != "time":
            continue
        col_by_year = _parse_year_cols_time_row(ws, time_row=time_row, start_col=2, max_col=max_col)
        c_pref = col_by_year.get(int(prefer_year))
        c_fall = col_by_year.get(int(fallback_year))
        if (c_pref is None) and (c_fall is None):
            continue
        for r in range(time_row + 1, time_row + 800):
            country_cell = ws.cell(row=r, column=1).value
            if country_cell is None:
                continue
            country = str(country_cell).strip()
            if (not country) or (country.lower() in ("nan", "none")):
                continue
            if country.casefold().startswith("special value"):
                break
            val = None
            year_used = None
            if c_pref is not None:
                v = _get_year_value(ws, r, c_pref)
                if v is not None:
                    val, year_used = v, int(prefer_year)
            if (val is None) and (c_fall is not None):
                v = _get_year_value(ws, r, c_fall)
                if v is not None:
                    val, year_used = v, int(fallback_year)
            if val is None:
                continue
            out[tech].append({"COUNTRY_LABEL": country, "CAP_SOURCE_MW": float(val), "YEAR": int(year_used)})

    def dedup(df: pd.DataFrame) -> pd.DataFrame:
        if df.empty:
            return df
        df = df.sort_values(["COUNTRY_LABEL", "YEAR"], ascending=[True, False])
        return df.drop_duplicates(subset=["COUNTRY_LABEL"], keep="first").reset_index(drop=True)

    return {k: dedup(pd.DataFrame(v)) for k, v in out.items()}


# ==================== EUROSTAT: HYDRO ====================

def _is_number(x) -> bool:
    if x is None:
        return False
    try:
        float(x)
        return True
    except Exception:
        return False

def _find_hydro_time_row(ws, search_rows: int = 250) -> int | None:
    for r in range(1, search_rows + 1):
        v = ws.cell(row=r, column=1).value
        if v is None:
            continue
        if str(v).strip().casefold() == "time":
            return r
    return None

def _parse_year_cols(ws, time_row: int, start_col: int = 2, max_col: int = 300) -> list:
    cols = []
    for c in range(start_col, max_col + 1):
        v = ws.cell(row=time_row, column=c).value
        if v is None:
            continue
        s = str(v).strip()
        if not s or s == ":":
            continue
        try:
            y = int(float(s))
        except Exception:
            continue
        if 1900 <= y <= 2100:
            cols.append(c)
    return cols

def _get_last_nonempty_numeric_in_row(ws, row_idx: int, year_cols: list):
    last_val = None
    for c in year_cols:
        v = ws.cell(row=row_idx, column=c).value
        if _is_number(v):
            last_val = float(v)
    return last_val

def read_eurostat_hydro_totals(eurostat_path: Path) -> dict:
    """Returns {country_norm: {'pure': x, 'mixed': y, 'pumped': z}} in MW."""
    wb = load_workbook(eurostat_path, data_only=True)
    totals: dict[str, dict[str, float]] = {}
    wanted_c6 = {
        "pure hydro power": "pure",
        "mixed hydro power": "mixed",
        "pumped hydro power": "pumped",
    }
    wanted_c8 = {"main activity producers", "autoproducers"}
    for sh in wb.sheetnames:
        if _norm_str(sh) == "summary":
            continue
        ws = wb[sh]
        c6 = _norm_str(ws["C6"].value)
        c8 = _norm_str(ws["C8"].value)
        if c6 not in wanted_c6 or c8 not in wanted_c8:
            continue
        kind = wanted_c6[c6]
        time_row = _find_hydro_time_row(ws)
        if time_row is None:
            continue
        year_cols = _parse_year_cols(ws, time_row=time_row, start_col=2, max_col=300)
        if not year_cols:
            continue
        for r in range(time_row + 1, time_row + 800):
            country_cell = ws.cell(row=r, column=1).value
            if country_cell is None or str(country_cell).strip() == "":
                continue
            country = str(country_cell).strip()
            if country.casefold().startswith("special value"):
                break
            val = _get_last_nonempty_numeric_in_row(ws, row_idx=r, year_cols=year_cols)
            if val is None:
                continue
            ck = _norm_str(country)
            if ck not in totals:
                totals[ck] = {"pure": 0.0, "mixed": 0.0, "pumped": 0.0}
            totals[ck][kind] += float(val)
    if DEBUG_HYDRO:
        print("[DEBUG][HYDRO][EUROSTAT] countries parsed =", len(totals), flush=True)
    return totals


def build_hydro_geomec_df(
    hppp_xlsx: Path,
    sheet_name: str,
    eurostat_hydro_xlsx: Path,
    year: int,
) -> pd.DataFrame:
    country_map = HYDRO_COUNTRY_MAP
    df = pd.read_excel(hppp_xlsx, sheet_name=sheet_name, engine="openpyxl",
                       engine_kwargs={"data_only": True})
    required = ["country_code", "NUTS2", "type", "installed_capacity_MW"]
    miss = [c for c in required if c not in df.columns]
    if miss:
        print("[WARN][HYDRO] missing required columns in HPPP:", miss, flush=True)
        return pd.DataFrame(columns=["units", "v", "r", "Value"])
    for c in ["country_code", "NUTS2", "type"]:
        df[c] = df[c].astype("string").str.strip()
    df["installed_capacity_MW"] = pd.to_numeric(df["installed_capacity_MW"], errors="coerce")
    df = df.dropna(subset=["country_code", "NUTS2", "type", "installed_capacity_MW"]).copy()
    # Country is decided by the NUTS2 code, not by HPPP's country_code (they disagree
    # for some border plants, e.g. country_code=CH with NUTS2=ITC4).
    df["country_code"] = df["NUTS2"].astype(str).str.strip().str.upper().str[:2]
    df["country"] = df["country_code"].map(country_map).astype("string")
    map_gams = {"HDAM": "Lakes", "HROR": "ROR", "HPHS": "Pump"}
    df["type_gams"] = df["type"].map(map_gams)
    df = df.dropna(subset=["type_gams", "country", "NUTS2"]).copy()

    nuts2 = df.groupby(["country_code", "country", "NUTS2", "type_gams"], as_index=False)["installed_capacity_MW"].sum()
    nuts2["sum_per_country_type_MW"] = nuts2.groupby(["country_code", "type_gams"])["installed_capacity_MW"].transform("sum")
    nuts2["share_in_country_type"] = nuts2["installed_capacity_MW"] / nuts2["sum_per_country_type_MW"]
    nuts2.loc[nuts2["sum_per_country_type_MW"] == 0, "share_in_country_type"] = pd.NA

    euro_tot = read_eurostat_hydro_totals(eurostat_hydro_xlsx)

    old = (
        nuts2.groupby(["country_code", "country", "type_gams"], as_index=False)["sum_per_country_type_MW"]
        .first()
        .pivot_table(index=["country_code", "country"], columns="type_gams", values="sum_per_country_type_MW", aggfunc="first")
        .reset_index()
    )
    for col in ["Lakes", "ROR", "Pump"]:
        if col not in old.columns:
            old[col] = 0.0
    old["nonpump_old_total"] = old["Lakes"].fillna(0.0) + old["ROR"].fillna(0.0)
    old["lakes_share_in_nonpump"] = old["Lakes"].fillna(0.0) / old["nonpump_old_total"].replace({0: pd.NA})
    old["ror_share_in_nonpump"] = old["ROR"].fillna(0.0) / old["nonpump_old_total"].replace({0: pd.NA})
    share_lookup = {}
    for _, r in old.iterrows():
        ck = _norm_str(r["country"])
        share_lookup[ck] = {
            "lakes_share": float(r["lakes_share_in_nonpump"]) if pd.notna(r["lakes_share_in_nonpump"]) else None,
            "ror_share": float(r["ror_share_in_nonpump"]) if pd.notna(r["ror_share_in_nonpump"]) else None,
        }

    def new_country_total(country_name: str, type_gams: str):
        ck = _norm_str(country_name)
        e = euro_tot.get(ck)
        if e is None:
            return None
        pure = float(e.get("pure", 0.0))
        mixed = float(e.get("mixed", 0.0))
        pumped = float(e.get("pumped", 0.0))
        sh = share_lookup.get(ck, {})
        lakes_sh = sh.get("lakes_share")
        ror_sh = sh.get("ror_share")
        if type_gams == "Lakes":
            return None if lakes_sh is None else pure * lakes_sh
        if type_gams == "ROR":
            return None if ror_sh is None else pure * ror_sh
        if type_gams == "Pump":
            return pumped + mixed
        return None

    nuts2["new_sum_per_country_type_MW"] = nuts2.apply(lambda r: new_country_total(r["country"], r["type_gams"]), axis=1)
    nuts2["new_installed_MW"] = nuts2["share_in_country_type"] * nuts2["new_sum_per_country_type_MW"]
    out = nuts2.loc[nuts2["new_installed_MW"].notna()].copy()
    out["units"] = out["type_gams"]
    out["v"] = str(int(year))
    out["r"] = out["NUTS2"].astype(str).str.strip().str.upper()
    out["Value"] = (pd.to_numeric(out["new_installed_MW"], errors="coerce") / 1000.0).map(lambda x: f"{float(x):.9f}")
    return out[["units", "v", "r", "Value"]].copy()


# ==================== IRENA: WIND / SOLAR ====================

def _irena_grid_spec(grid: str):
    g = str(grid).strip().lower().replace("-", "").replace("_", "").replace(" ", "")
    if g in ("both", "all", "onoff", "ongridoffgrid"):
        return {"OnGrid", "OffGrid"}, ["0", "1"], "OnGrid+OffGrid"
    if g in ("offgrid", "off"):
        return {"OffGrid"}, ["1"], "OffGrid"
    if g in ("ongrid", "on"):
        return {"OnGrid"}, ["0"], "OnGrid"
    raise ValueError(f"Invalid grid setting: {grid!r}. Use 'ongrid', 'offgrid', or 'both'.")

def _irena_post_query(tech_codes: list, year: int, grid: str, verify_ssl: bool = True) -> dict:
    year_idx = str(int(year) - 2000)
    _names, grid_values, _label = _irena_grid_spec(grid)
    body = {
        "query": [
            {"code": "Country/area", "selection": {"filter": "item", "values": list(IRENA_EU.keys())}},
            {"code": "Technology", "selection": {"filter": "item", "values": tech_codes}},
            {"code": "Grid connection", "selection": {"filter": "item", "values": grid_values}},
            {"code": "Year", "selection": {"filter": "item", "values": [year_idx]}},
        ],
        "response": {"format": "json-stat2"},
    }
    if not verify_ssl:
        verify = False
        try:
            import urllib3
            urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
        except Exception:
            pass
    else:
        verify = True
        injected = False
        try:
            import truststore
            truststore.inject_into_ssl()
            injected = True
        except Exception:
            injected = False
        if not injected:
            try:
                import certifi
                verify = certifi.where()
            except Exception:
                verify = True
    r = requests.post(IRENA_API_URL, data=json.dumps(body),
                      headers={"Content-Type": "application/json"}, timeout=120, verify=verify)
    r.raise_for_status()
    return r.json()

def _parse_jsonstat2_caps(js: dict) -> dict:
    dims = js["id"]
    sizes = js["size"]
    values = js["value"]
    strides = [1] * len(sizes)
    for i in range(len(sizes) - 2, -1, -1):
        strides[i] = strides[i + 1] * sizes[i + 1]

    def idx_map(dim):
        return js["dimension"][dim]["category"]["index"]

    pos = {d: idx_map(d) for d in dims}
    di = {d: i for i, d in enumerate(dims)}
    out: dict[str, dict[str, float]] = {}
    for iso3 in list(pos["Country/area"].keys()):
        c = pos["Country/area"][iso3]
        for tcode in list(pos["Technology"].keys()):
            t = pos["Technology"][tcode]
            acc = None
            for gcode in list(pos["Grid connection"].keys()):
                g = pos["Grid connection"][gcode]
                for ycode in list(pos["Year"].keys()):
                    y = pos["Year"][ycode]
                    coord = [0] * len(dims)
                    coord[di["Country/area"]] = c
                    coord[di["Technology"]] = t
                    coord[di["Grid connection"]] = g
                    coord[di["Year"]] = y
                    flat = sum(coord[i] * strides[i] for i in range(len(dims)))
                    v = values[flat] if flat < len(values) else None
                    if v is not None:
                        acc = (acc or 0.0) + float(v)
            if acc is not None:
                out.setdefault(iso3, {})[tcode] = acc
    return out

def _irena_csv_label_to_iso3() -> dict:
    m = {norm_key(name): iso3 for iso3, (_iso2, name) in IRENA_EU.items()}
    m.update({"uk": "GBR", "bosnia herzg": "BIH", "moldova rep": "MDA", "turkiye": "TUR"})
    return m

def read_irena_csv(path: Path, year: int, grid: str) -> dict:
    import csv
    label2iso3 = _irena_csv_label_to_iso3()
    name2code = {v: k for k, v in IRENA_TECH_NAME.items()}
    grid_ok, _codes, _label = _irena_grid_spec(grid)
    rows = None
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            with open(path, encoding=enc) as fh:
                rows = list(csv.reader(fh))
            break
        except UnicodeDecodeError:
            continue
    if rows is None:
        raise RuntimeError(f"Could not decode IRENA CSV: {path}")
    caps: dict[str, dict[str, float]] = {}
    for row in rows:
        if len(row) < 5:
            continue
        country, tech, grid_v, yr, val = (row[0].strip(), row[1].strip(),
                                          row[2].strip(), row[3].strip(), row[4].strip())
        if yr != str(int(year)):
            continue
        code = name2code.get(tech)
        if code is None:
            continue
        if grid_v not in grid_ok:
            continue
        iso3 = label2iso3.get(norm_key(country))
        if iso3 is None:
            continue
        if val in ("", "-", ":"):
            continue
        try:
            mw = float(val.replace(",", ""))
        except ValueError:
            continue
        caps.setdefault(iso3, {})
        caps[iso3][code] = caps[iso3].get(code, 0.0) + mw
    return caps

def fetch_irena_year(year: int, grid: str, source_mode: str = "file",
                     csv_path=None, verify_ssl: bool = True) -> dict:
    if source_mode == "file":
        if csv_path is None:
            raise RuntimeError("IRENA input='file' but the CSV path is not set/found.")
        caps = read_irena_csv(Path(csv_path), year=year, grid=grid)
    else:
        js = _irena_post_query(list(IRENA_TECH.values()), year=year, grid=grid, verify_ssl=verify_ssl)
        caps = _parse_jsonstat2_caps(js)
    if DEBUG_SOURCE:
        print(f"[DEBUG][IRENA] year={year} grid={grid} countries={len(caps)}", flush=True)
    return caps

def irena_to_ws(caps: dict) -> dict:
    """{'wind_on','wind_off','solar_pv','solar_csp'} -> df(COUNTRY_LABEL, CAP_SOURCE_MW)."""
    out: dict[str, list] = {"wind_on": [], "wind_off": [], "solar_pv": [], "solar_csp": []}
    for iso3, (_iso2, name) in IRENA_EU.items():
        tb = caps.get(iso3, {})
        for key in out.keys():
            code = IRENA_TECH[key]
            if code in tb:
                out[key].append({"COUNTRY_LABEL": name, "CAP_SOURCE_MW": float(tb[code])})
    return {k: pd.DataFrame(v) for k, v in out.items()}


# ==================== TRACKER SHARES ====================

def build_shares_from_trackers(
    wind_xlsx: Path,
    solar_xlsx: Path,
    nuts2_on: gpd.GeoDataFrame,
    nuts2_off: gpd.GeoDataFrame,
    crs_out: str = "EPSG:3035",
):
    wind_parts = []
    for sh in read_excel_sheets(wind_xlsx):
        df = clean_cols(pd.read_excel(wind_xlsx, sheet_name=sh))
        if REGION_COL in df.columns:
            df = df.loc[df[REGION_COL] == "Europe"].copy()
        if LON_COL not in df.columns or LAT_COL not in df.columns:
            continue
        j = assign_nuts(df, nuts2_on, lon_col=LON_COL, lat_col=LAT_COL, crs_in="EPSG:4326", crs_out=crs_out)
        j = fill_missing_from_admin_fields(j)
        j = eu_keep_filter(j)
        j = classify_wind_installation(j, nuts2_off)
        off = j.loc[j[INSTALL_OUT_COL] == "Wind_Off"].copy()
        if not off.empty:
            off2 = assign_nuts(
                off.drop(columns=["NUTS_ID"], errors="ignore"), nuts2_off,
                lon_col=LON_COL, lat_col=LAT_COL, crs_in="EPSG:4326", crs_out=crs_out,
            )
            off2 = fill_missing_from_admin_fields(off2)
            off2 = eu_keep_filter(off2)
        else:
            off2 = off
        on = j.loc[j[INSTALL_OUT_COL] == "Wind_On"].copy()
        wind_parts.append(pd.concat([on, off2], ignore_index=True).drop(columns=["geometry"], errors="ignore"))
    wind_df = pd.concat(wind_parts, ignore_index=True) if wind_parts else pd.DataFrame()
    if wind_df.empty:
        wind_shares = pd.DataFrame(columns=["NUTS_ID", "COUNTRY_LABEL", INSTALL_OUT_COL, "COUNTRY_TOTAL_MW", "SHARE_IN_COUNTRY"])
    else:
        wind_shares = compute_nuts_shares_operating_by_install(wind_df)

    solar_parts = []
    for sh in read_excel_sheets(solar_xlsx):
        df = clean_cols(pd.read_excel(solar_xlsx, sheet_name=sh))
        if REGION_COL in df.columns:
            df = df.loc[df[REGION_COL] == "Europe"].copy()
        if LON_COL not in df.columns or LAT_COL not in df.columns:
            continue
        solar_parts.append(df)
    solar_df0 = pd.concat(solar_parts, ignore_index=True) if solar_parts else pd.DataFrame()
    if solar_df0.empty:
        solar_shares = pd.DataFrame(
            columns=[
                "NUTS_ID", "COUNTRY_LABEL", "SOLAR_TECH",
                "COUNTRY_TOTAL_MW", "COUNTRY_TECH_TOTAL_MW",
                "TECH_SHARE_IN_COUNTRY", "SHARE_IN_COUNTRY_TECH",
            ]
        )
    else:
        j = assign_nuts(solar_df0, nuts2_on, lon_col=LON_COL, lat_col=LAT_COL, crs_in="EPSG:4326", crs_out=crs_out)
        j = fill_missing_from_admin_fields(j)
        j = eu_keep_filter(j)
        solar_shares = compute_nuts_shares_operating_solar_by_tech(j.drop(columns=["geometry"], errors="ignore"))
    return wind_shares, solar_shares


# ==================== ALLOCATION -> GEOMEC CSV ====================

def allocate_geomec_csv(
    wind_shares: pd.DataFrame,
    solar_shares: pd.DataFrame,
    ws: dict,
    source: str,
    hydro_out_df,
    out_csv: Path,
    year: int,
):
    def _merge_cap(s: pd.DataFrame, m):
        if m is not None and not m.empty:
            s = s.copy()
            s["_k"] = s["COUNTRY_LABEL"].map(_country_join_key)
            m2 = m.copy()
            m2["_k"] = m2["COUNTRY_LABEL"].map(_country_join_key)
            s = s.merge(m2[["_k", "CAP_SOURCE_MW"]], on="_k", how="left").drop(columns=["_k"])
            s["CAP_SOURCE_MW"] = pd.to_numeric(s.get("CAP_SOURCE_MW"), errors="coerce")
        else:
            s = s.copy()
            s["CAP_SOURCE_MW"] = pd.NA
        return s

    def _alloc_wind(wind_sh) -> pd.DataFrame:
        if wind_sh is None or wind_sh.empty:
            return pd.DataFrame(columns=["units", "v", "r", "Value"])
        outs = []
        for unit_label, key in {"Wind_On": "wind_on", "Wind_Off": "wind_off"}.items():
            s = wind_sh.loc[wind_sh[INSTALL_OUT_COL] == unit_label].copy()
            if s.empty:
                continue
            s = _merge_cap(s, ws.get(key))
            cap_src = pd.to_numeric(s["CAP_SOURCE_MW"], errors="coerce")
            cap_trk = pd.to_numeric(s["COUNTRY_TOTAL_MW"], errors="coerce")
            s["CAP_USED_MW"] = cap_src.fillna(cap_trk)
            zero_off = (unit_label == "Wind_Off") & cap_src.notna() & (cap_src == 0)
            if zero_off.any():
                s.loc[zero_off, "CAP_USED_MW"] = cap_trk.loc[zero_off]
            s = s.loc[s["CAP_USED_MW"].notna()].copy()
            s["ALLOC_GW"] = (s["SHARE_IN_COUNTRY"].astype(float) * s["CAP_USED_MW"]) / 1000.0
            tmp = (s.groupby("NUTS_ID", as_index=False)["ALLOC_GW"].sum()
                     .rename(columns={"NUTS_ID": "r", "ALLOC_GW": "Value"}))
            tmp["units"] = unit_label
            tmp["v"] = str(int(year))
            tmp["Value"] = tmp["Value"].map(lambda x: f"{float(x):.9f}")
            outs.append(tmp[["units", "v", "r", "Value"]])
        return pd.concat(outs, ignore_index=True) if outs else pd.DataFrame(columns=["units", "v", "r", "Value"])

    def _alloc_solar(solar_sh) -> pd.DataFrame:
        if solar_sh is None or solar_sh.empty:
            return pd.DataFrame(columns=["units", "v", "r", "Value"])
        outs = []
        for tech_key, unit_label in {"PV": "Sol_PV", "CSP": "Sol_CSP"}.items():
            s = solar_sh.loc[solar_sh["SOLAR_TECH"] == tech_key].copy() if "SOLAR_TECH" in solar_sh.columns else solar_sh.copy()
            if s.empty:
                continue
            if source == "irena":
                # IRENA reports PV and Solar-thermal separately -> use the tech total directly.
                s = _merge_cap(s, ws.get("solar_pv" if tech_key == "PV" else "solar_csp"))
                cap_tech = pd.to_numeric(s["CAP_SOURCE_MW"], errors="coerce")
            else:
                # EUROSTAT reports one solar total -> split it by the tracker's tech share.
                s = _merge_cap(s, ws.get("solar"))
                cap_all = pd.to_numeric(s["CAP_SOURCE_MW"], errors="coerce")
                cap_tech = cap_all * pd.to_numeric(s.get("TECH_SHARE_IN_COUNTRY"), errors="coerce")
            cap_trk = pd.to_numeric(s.get("COUNTRY_TECH_TOTAL_MW"), errors="coerce")
            s["CAP_USED_MW"] = cap_tech.fillna(cap_trk)
            s["SHARE_IN_COUNTRY_TECH"] = pd.to_numeric(s.get("SHARE_IN_COUNTRY_TECH"), errors="coerce")
            s = s.loc[s["CAP_USED_MW"].notna() & s["SHARE_IN_COUNTRY_TECH"].notna()].copy()
            if s.empty:
                continue
            s["ALLOC_GW"] = (s["SHARE_IN_COUNTRY_TECH"].astype(float) * s["CAP_USED_MW"]) / 1000.0
            tmp = (s.groupby("NUTS_ID", as_index=False)["ALLOC_GW"].sum()
                     .rename(columns={"NUTS_ID": "r", "ALLOC_GW": "Value"}))
            tmp["units"] = unit_label
            tmp["v"] = str(int(year))
            tmp["Value"] = tmp["Value"].map(lambda x: f"{float(x):.9f}")
            outs.append(tmp[["units", "v", "r", "Value"]])
        return pd.concat(outs, ignore_index=True) if outs else pd.DataFrame(columns=["units", "v", "r", "Value"])

    parts = [_alloc_solar(solar_shares), _alloc_wind(wind_shares)]
    if hydro_out_df is not None and not hydro_out_df.empty:
        parts.append(hydro_out_df[["units", "v", "r", "Value"]].copy())
    final = pd.concat(parts, ignore_index=True)
    final = final.sort_values(["units", "v", "r"], kind="stable")
    if COUNTRIES:
        pref = final["r"].astype(str).str.strip().str[:2].str.upper()
        final = final.loc[pref.isin(set(COUNTRIES))].copy()
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    final.to_csv(out_csv, index=False, encoding="utf-8-sig")
    print(f"[INFO] {out_csv.name}: " + ", ".join(
        f"{k}={v}" for k, v in final["units"].value_counts().sort_index().items()), flush=True)
    return final


# ==================== MAIN ====================

def _find_project_root(p: Path, data_dirname: str) -> Path:
    for cand in [p.parent, *p.parents]:
        if cand.name.lower() == "geomec_v0":
            return cand
    for cand in [p.parent, *p.parents]:
        if (cand / data_dirname).exists():
            return cand
    return p.parents[2]


def main(argv=None):
    global COUNTRIES

    # ============================================================
    # ==================== USER SETTINGS =========================
    #   Defaults; every one can be overridden from the command line.
    # ============================================================

    # --- Project location ---
    PROJECT_ROOT = None                 # None -> auto-detect
    DATA_DIRNAME = "base_data-E3-LP-27"

    # --- What to run ---
    YEARS_OUT = [2023, 2025]            # one output CSV per year
    COUNTRIES_SELECT = []               # NUTS2 prefixes, e.g. ["IT","NO","UK"]; [] = all (Greece = "EL")

    # --- Data source for WIND + SOLAR ("irena" or "eurostat") ---
    SOURCE = "irena"
    # EUROSTAT wind/solar only goes up to this year; later years fall back to IRENA (and skip hydro).
    EUROSTAT_LAST_YEAR = 2024

    # --- Hydro (ALWAYS EUROSTAT) ---
    WITH_HYDRO = True                   # hydro is written only for years <= EUROSTAT_LAST_YEAR

    # --- IRENA options ---
    IRENA_INPUT = "file"                # "file" (downloaded CSV, no internet) or "api" (live PxWeb)
    IRENA_CSV_PATH = None               # None -> auto-find *C-ELECCAP*.csv in res/
    IRENA_GRID = "both"                 # "ongrid", "offgrid", or "both"
    IRENA_VERIFY_SSL = True             # only for "api"

    HPPP_SHEET = "PPdatabase"
    # ==================== END USER SETTINGS =====================

    # ---- Command line overrides ----
    ap = argparse.ArgumentParser(
        description="Build NUTS2 base capacities (Sol_PV, Sol_CSP, Wind_On, Wind_Off, Lakes, ROR, Pump).")
    ap.add_argument("--years", "-y", nargs="+", type=int, default=None,
                    help=f"Years to build, e.g. --years 2023 2025 (default {YEARS_OUT})")
    ap.add_argument("--source", "-s", choices=["irena", "eurostat"], default=None,
                    help=f"Source for wind + solar country totals (default {SOURCE}). Hydro is always EUROSTAT.")
    ap.add_argument("--countries", "-c", nargs="+", default=None,
                    help="NUTS2 prefixes to keep, e.g. --countries IT NO UK (default: all)")
    ap.add_argument("--grid", "-g", choices=["ongrid", "offgrid", "both"], default=None,
                    help=f"IRENA grid connection (default {IRENA_GRID})")
    ap.add_argument("--irena-input", choices=["file", "api"], default=None,
                    help=f"Read IRENA from a downloaded CSV or the live API (default {IRENA_INPUT})")
    ap.add_argument("--irena-csv", default=None, help="Explicit path to the downloaded IRENA CSV")
    ap.add_argument("--no-hydro", action="store_true", help="Do not write hydro rows")
    ap.add_argument("--no-ssl-verify", action="store_true", help="Bypass SSL verification (IRENA api only)")
    ap.add_argument("--data-dir", default=None, help=f"Data directory name (default {DATA_DIRNAME})")
    ap.add_argument("--project-root", default=None, help="Folder containing the data directory")
    args = ap.parse_args(argv)

    if args.years:            YEARS_OUT = args.years
    if args.source:           SOURCE = args.source
    if args.countries is not None: COUNTRIES_SELECT = args.countries
    if args.grid:             IRENA_GRID = args.grid
    if args.irena_input:      IRENA_INPUT = args.irena_input
    if args.irena_csv:        IRENA_CSV_PATH = args.irena_csv
    if args.no_hydro:         WITH_HYDRO = False
    if args.no_ssl_verify:    IRENA_VERIFY_SSL = False
    if args.data_dir:         DATA_DIRNAME = args.data_dir
    if args.project_root:     PROJECT_ROOT = args.project_root

    COUNTRIES = [str(c).strip().upper() for c in COUNTRIES_SELECT if str(c).strip()]

    # ---- Paths ----
    here = Path(__file__).resolve()
    proj_root = Path(PROJECT_ROOT) if PROJECT_ROOT else _find_project_root(here, DATA_DIRNAME)
    res_dir = proj_root / DATA_DIRNAME / "res"

    out_dir             = proj_root / DATA_DIRNAME / "output_files"/ "IRENA"
    wind_xlsx           = res_dir / "Global-Wind-Power-Tracker-February-2025.xlsx"
    solar_xlsx          = res_dir / "Global-Solar-Power-Tracker-February-2025.xlsx"
    hppp_xlsx           = res_dir / "HPPP_database_v06112024.xlsx"
    eurostat_ws_xlsx    = res_dir / "base_cap_EUROSTAT.xlsx"
    eurostat_hydro_xlsx = res_dir / "base_cap_EUROSTAT_HYDRO.xlsx"
    nuts_onshore_file   = proj_root / DATA_DIRNAME / "shape_files" / "nuts2_shapes.shp"
    nuts_offshore_file  = proj_root / DATA_DIRNAME / "shape_files" / "NUTS2_offshore_regions.shp"
    out_dir.mkdir(parents=True, exist_ok=True)

    if IRENA_INPUT == "file" and IRENA_CSV_PATH is None:
        hits = sorted(res_dir.glob("*C-ELECCAP*.csv")) or sorted(res_dir.glob("*ELECCAP*.csv"))
        IRENA_CSV_PATH = str(hits[0]) if hits else None

    print(f"[INFO] years={YEARS_OUT} source={SOURCE} countries={COUNTRIES or 'ALL'} "
          f"grid={IRENA_GRID} hydro={WITH_HYDRO}", flush=True)

    nuts2_on  = load_layer(str(nuts_onshore_file),  nuts_level=2, crs_out="EPSG:3035")
    nuts2_off = load_layer(str(nuts_offshore_file), nuts_level=2, crs_out="EPSG:3035")

    # Shares are year-independent -> computed once.
    wind_shares, solar_shares = build_shares_from_trackers(
        wind_xlsx, solar_xlsx, nuts2_on, nuts2_off, crs_out="EPSG:3035")

    for year in YEARS_OUT:
        year = int(year)
        src = SOURCE
        hydro_this_year = WITH_HYDRO

        # EUROSTAT has no data past EUROSTAT_LAST_YEAR -> use IRENA and skip hydro.
        if year > EUROSTAT_LAST_YEAR:
            if src == "eurostat":
                print(f"[WARN] {year}: EUROSTAT has no data after {EUROSTAT_LAST_YEAR} -> using IRENA.", flush=True)
                src = "irena"
            if hydro_this_year:
                print(f"[WARN] {year}: hydro needs EUROSTAT -> hydro skipped for {year}.", flush=True)
                hydro_this_year = False

        # ---- country totals for wind + solar ----
        if src == "irena":
            if IRENA_INPUT == "file" and IRENA_CSV_PATH is None:
                raise RuntimeError(f"No IRENA CSV found in {res_dir}. "
                                   f"Put the downloaded *C-ELECCAP*.csv there or use --irena-csv / --irena-input api.")
            caps = fetch_irena_year(year, grid=IRENA_GRID, source_mode=IRENA_INPUT,
                                    csv_path=IRENA_CSV_PATH, verify_ssl=IRENA_VERIFY_SSL)
            ws = irena_to_ws(caps)
        else:
            if not eurostat_ws_xlsx.exists():
                raise RuntimeError(f"EUROSTAT wind/solar file not found: {eurostat_ws_xlsx}")
            ws = extract_eurostat_wind_solar_prefer_year(
                eurostat_ws_xlsx, prefer_year=year, fallback_year=min(year + 1, EUROSTAT_LAST_YEAR), max_col=21)

        # ---- hydro (always EUROSTAT) ----
        hydro_out = None
        if hydro_this_year and hppp_xlsx.exists() and eurostat_hydro_xlsx.exists():
            hydro_out = build_hydro_geomec_df(
                hppp_xlsx=hppp_xlsx, sheet_name=HPPP_SHEET,
                eurostat_hydro_xlsx=eurostat_hydro_xlsx, year=year)
            if hydro_out is None or hydro_out.empty:
                hydro_out = None
        elif hydro_this_year:
            missing = [str(p) for p in (hppp_xlsx, eurostat_hydro_xlsx) if not p.exists()]
            print(f"[WARN] hydro skipped, missing: {missing}", flush=True)

        out_csv = out_dir / f"base_cap_res_{year}.csv"
        allocate_geomec_csv(
            wind_shares=wind_shares, solar_shares=solar_shares,
            ws=ws, source=src, hydro_out_df=hydro_out, out_csv=out_csv, year=year)


if __name__ == "__main__":
    main()