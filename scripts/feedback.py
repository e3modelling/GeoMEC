# GeoMEC © 2025 by WSP Hellas (formerly E3Modelling)
# SPDX-License-Identifier: AGPL-3.0-or-later

import re
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from openpyxl import load_workbook

from _utils import clean_cols, clean_nuts2, normalise_name

# Excel extracts saved without styles (e.g. Eurostat): openpyxl warns on every read; the values are not affected
warnings.filterwarnings("ignore", message="Workbook contains no default style", category=UserWarning)


# %% Paths and helpers
FEEDBACK_FILE = (
    Path(__file__).resolve().parent.parent
    / "data" / "zenodo" / "GeoMEC_base_data_1.0" / "feedback.xlsx"
)

def has_sheet(xlsx, sheet):
    with pd.ExcelFile(xlsx) as xf:
        output = sheet in xf.sheet_names
    return output


# %% Demand: settings

NO_DEMAND_SHEET = "NO"
NO_OFFICIAL_COMM_TO_IAMC = {"IndElec": "Final Energy|Industry|Electricity"}

FR_DEMAND_SHEET = "FR"
FR_DEMAND_COLS = "B,C,E,I:U"     # sector, energy, comm and the region columns FR10 ... FRM0
FR_SECTOR = "Residential"        # receives the merged sector
FR_MERGED_SECTOR = "Commercial"  # reported separately, same comm as Residential

IT_DEMAND_SHEET = "IT"
IT_SECTOR_TO_COMM = {"Industria": "IndElec", "Servizi": "BuildElec", "Domestico": "BuildElec",
                     "Agricoltura": "AgriElec"}
IT_PROVINCE_TO_NUTS2 = {"Bolzano/Bozen": "ITH1", "Trento": "ITH2"}
IT_REGION_TO_NUTS2 = {
    "Piemonte": "ITC1", "Valle D'Aosta": "ITC2", "Liguria": "ITC3", "Lombardia": "ITC4",
    "Veneto": "ITH3", "Friuli-Venezia Giulia": "ITH4", "Emilia-Romagna": "ITH5",
    "Toscana": "ITI1", "Umbria": "ITI2", "Marche": "ITI3", "Lazio": "ITI4",
    "Abruzzo": "ITF1", "Molise": "ITF2", "Campania": "ITF3", "Puglia": "ITF4",
    "Basilicata": "ITF5", "Calabria": "ITF6", "Sicilia": "ITG1", "Sardegna": "ITG2",
}


# %% Demand: Norway (sheet NO)
# Base year: the NUTS2 values of the sheet replace the calculated ones.
# Projections: the same values, as regional shares, split the national GENeSYS-MOD projection; model regions that
# are not in the sheet (e.g. NO0B) get a share of 0.

def load_no_official(base_year, path=FEEDBACK_FILE, sheet=NO_DEMAND_SHEET, comm_to_iamc=NO_OFFICIAL_COMM_TO_IAMC):
    """NUTS2 base year values of the sheet, only for the comms in comm_to_iamc."""
    df = pd.read_excel(path, sheet_name=sheet)
    df["comm"] = df["comm"].astype(str).str.strip()
    df["nr"] = df["nr"].astype(str).str.strip()
    df = df.loc[df["comm"].isin(list(comm_to_iamc))
                & (df["t"].astype(str) == str(base_year))
                & df["nr"].str.fullmatch(r"NO[0-9A-Z]{2}")].copy()
    df["Variable"] = df["comm"].map(comm_to_iamc)
    df["nuts_demand_GWh"] = pd.to_numeric(df["value"], errors="coerce")
    df = df.rename(columns={"nr": "Region"})[["Region", "Variable", "nuts_demand_GWh"]]
    return df.reset_index(drop=True)


def override_no_official_base(total_demand, no_base):
    """Base year: the rows (Region, Variable) of no_base replace the calculated ones."""
    df = total_demand.copy()
    pairs = set(zip(no_base["Region"], no_base["Variable"]))
    hit = pd.Series([(r, v) in pairs for r, v in zip(df["Region"], df["Variable"])], index=df.index)
    return pd.concat([df.loc[~hit], no_base], ignore_index=True)


def override_no_projection_shares(shares_no_uk, no_base):
    """Projections: NO shares of each Variable in no_base = its NUTS2 values / NO total."""
    out = shares_no_uk.copy()
    parts = []
    for var, grp in no_base.groupby("Variable"):
        official = grp.set_index("Region")["nuts_demand_GWh"]
        official = official / official.sum()
        rows = (out["country"] == "NO") & (out["Variable"] == var)
        if not rows.any():          # Variable not in GENeSYS-MOD: nothing to project
            continue
        regions = list(dict.fromkeys(list(out.loc[rows, "NUTS_ID"]) + list(official.index)))
        new = pd.DataFrame({"country": "NO", "NUTS_ID": regions, "Variable": var})
        new["shares"] = new["NUTS_ID"].map(official).fillna(0.0)
        out = out.loc[~rows]
        parts.append(new)
    return pd.concat([out] + parts, ignore_index=True)[list(shares_no_uk.columns)]

# %% 
UK_BASE_GWH = {
    "Distribution losses|Electricity": 28680,        # DistLossElec, estimated from Eurostat
    "Final Energy|Energy Sector|Electricity": 5067,  # EnSecElec, estimated from Eurostat
}
UK_ENSEC_HEAT_GWH = 3896                             # EnSecHeat, DUKES
 
 
def override_uk_base(base_year_df, ensec_heat_base):
    """For the base year, these fixed UK national values replace the calculated values."""
    rows = (base_year_df["Region"] == "UK") & base_year_df["Variable"].isin(UK_BASE_GWH)
    new = pd.DataFrame({"Model": "GeoMEC_N2 v0.1.0", "Region": "UK", "Variable": list(UK_BASE_GWH),
                        "Unit": "GWh", "2023": list(UK_BASE_GWH.values())})
    base_year_df = pd.concat([base_year_df.loc[~rows], new], ignore_index=True)
 
    uk_heat = pd.DataFrame({"country": ["UK"], "2023": [UK_ENSEC_HEAT_GWH * 3.6e-06]})  # GWh -> EJ
    ensec_heat_base = pd.concat([ensec_heat_base.loc[ensec_heat_base["country"] != "UK"], uk_heat],
                                ignore_index=True)
    return base_year_df, ensec_heat_base
# Demand: France (sheet FR)
# 1. Official values per comm; aggregated columns (FRC, FRD, ...) are split into NUTS2 with the base-year profile
#    of the demand input.
# 2. Row-wise regional shares.
# 3. Per comm and year the FR total is redistributed with these shares; all other rows are left untouched.

def read_official(path, sheet, cols, sector, merged_sector):
    """Official regional demand per comm, in GWh.

    Rows with an empty comm are dropped. The rows of merged_sector are added to
    the rows of sector with the same energy carrier: the official file reports
    households and tertiary separately, while the demand input has them together
    in the Build* commodities.
    """
    df = pd.read_excel(path, sheet_name=sheet, header=0, usecols=cols)
    df = df[df["sector"].notna()].copy()
    labels = ["sector", "energy", "comm"]
    for col in labels:
        df[col] = df[col].fillna("").astype(str).str.strip()
    regions = [c for c in df.columns if c not in labels]
    df[regions] = df[regions].apply(pd.to_numeric, errors="coerce").fillna(0.0)

    official = df[df["comm"] != ""].set_index("comm")
    extra = df[df["sector"] == merged_sector].set_index("energy")[regions]
    rows = official["sector"] == sector
    official.loc[rows, regions] += extra.reindex(official.loc[rows, "energy"]).to_numpy()
    return official[regions]


def read_demand(path):
    """Demand input file, with the original text of each value kept in 'text'."""
    df = pd.read_csv(path, dtype={"value": str})
    df["text"] = df["value"]
    df["value"] = df["value"].astype(float)
    df["key"] = df["comm"].str.strip()   # one commodity is written as 'TransOil '
    return df


def region_mapping(official_regions, demand_regions, country):
    """NUTS2 regions of the demand file covered by each column of the official table."""
    nuts2 = sorted(r for r in demand_regions if len(r) == 4 and r.startswith(country))
    return {col: [r for r in nuts2 if r.startswith(col)] for col in official_regions}


def build_nuts2_table(official, demand, mapping, base_year):
    """Official table expanded to full NUTS2 columns.

    A column already given on a NUTS2 region keeps its value (single child,
    share 1), an aggregated column is split with the base year profile.
    """
    base = demand[demand["t"] == base_year]
    base = base.pivot_table(index="key", columns="nr", values="value", aggfunc="sum")
    base = base.reindex(official.index)

    table = pd.DataFrame(index=official.index)
    for col, children in mapping.items():
        profile = base[children]
        table[children] = profile.div(profile.sum(axis=1), axis=0).mul(official[col], axis=0)
    return table


def build_shares(table):
    """Row-wise regional shares of the NUTS2-table."""
    return table.div(table.sum(axis=1), axis=0)


def reallocate(demand, shares):
    """Redistribute the demand input with the NUTS2 shares.

    Touched are only the rows whose comm is in the table and whose region is one
    of its NUTS2 columns. Per comm and year the total stays the same, only the
    regional split changes.
    """
    out = demand.copy()
    key = pd.MultiIndex.from_arrays([out["key"], out["nr"]])
    out["share"] = shares.stack().reindex(key).to_numpy()
    touched = out["share"].notna()

    totals = out[touched].groupby(["key", "t"])["value"].transform("sum")
    out.loc[touched, "value"] = totals * out.loc[touched, "share"]
    out.loc[touched, "text"] = out.loc[touched, "value"].astype(str)
    return out.drop(columns="share")


def write_demand(out, path):
    """Demand input with the re-allocated values, in the original layout."""
    out[["comm", "nr", "t", "text"]].rename(columns={"text": "value"}).to_csv(path, index=False)


def reallocate_fr_demand(demand_file, base_year):
    """Re-allocates the FR rows of input_demand_GWh.csv (the file is overwritten)."""
    official = read_official(FEEDBACK_FILE, FR_DEMAND_SHEET, FR_DEMAND_COLS, FR_SECTOR, FR_MERGED_SECTOR)
    demand = read_demand(demand_file)
    mapping = region_mapping(official.columns, demand["nr"].unique(), "FR")
    table = build_nuts2_table(official, demand, mapping, base_year)
    shares = build_shares(table)
    corrected = reallocate(demand, shares)
    write_demand(corrected, demand_file)


# %% Demand: Italy (sheet IT)
# Sheet IT as a table comm x NUTS2 (GWh); per comm and year the IT total is redistributed with its row shares.

def read_it_official(path, sheet, region_to_nuts2, province_to_nuts2, sector_to_comm):
    """Sheet IT as a table: rows comm, columns NUTS2, values in GWh."""
    df = pd.read_excel(path, sheet_name=sheet)
    df["comm"] = df["Settore"].str.strip().map(sector_to_comm)               # Servizi + Domestico -> BuildElec
    df["nr"] = df["Provincia"].str.strip().map(province_to_nuts2)            # provinces that are a NUTS2 (Trentino)
    df["nr"] = df["nr"].fillna(df["Regione"].str.strip().map(region_to_nuts2))  # all other: Regione -> NUTS2
    table = df.pivot_table(index="comm", columns="nr", values="Consumo (GWh)", aggfunc="sum")
    return table


def reallocate_it_demand(demand_file):
    """Re-allocates the IT electricity rows of input_demand_GWh.csv (the file is overwritten)."""
    official = read_it_official(FEEDBACK_FILE, IT_DEMAND_SHEET, IT_REGION_TO_NUTS2, IT_PROVINCE_TO_NUTS2,
                                IT_SECTOR_TO_COMM)
    shares = build_shares(official)
    demand = read_demand(demand_file)
    corrected = reallocate(demand, shares)
    write_demand(corrected, demand_file)


# %% Capacity: national statistics (read by base_capacity.py while it computes)

# United Kingdom, not reported by Eurostat after 2019 (GW)
UK_RES_GW = {
    "Sol_PV": 17.574,    # DUKES 6.2
    "Wind_On": 15.532,   # DUKES 6.2
    "Wind_Off": 14.735,  # DUKES 6.2
}
UK_HYDRO_GW = 1.896      # DUKES 6.2, ROR and Lakes together, split with the HPPP mix
UK_PUMPED_GW = 2.744     # DUKES 5.7

# Norway: solar capacity per NUTS2 (MW); gives the NUTS2 shares and the national total of NO Sol_PV
NO_SOLAR_MW = {
    "NO02": 72.115, "NO06": 30.051, "NO07": 3.554,
    "NO08": 207.691, "NO09": 142.050, "NO0A": 143.421,
}

# United Kingdom: national totals of the thermal units (GW), spread over NUTS2 with the computed shares
UK_THERMAL_TOTALS_GW = {
    "Bio_Plant": 7.371227334,
    "CHP_Bio": 0.870772666,
    "CHP_CCGT_Gas": 8.595255634,
    "CHP_Oil": 1.4092449,
    "Gas_CCGT": 27.68365654,
    "Solids_Plant": 2.0457,
}
UK_DROP_PATTERN = "_ocgt"  # UK rows whose unit contains this are deleted


# %% Capacity: settings

FR_CAP_SHEET = "FR_res_cap"
FR_COUNTRY = "FR"
FR_CATEGORIES = ["Solar", "Wind"]  # hydro keeps the Eurostat / HPPP allocation
FR_EUROSTAT_UNITS = ["Wind_Off"]   # share in the category total taken from Eurostat

DK_CAP_SHEET = "DK"
DK_COLUMNS = {"share_offshore": "Wind_Off", "share_onshore": "Wind_On", "PV_shares": "Sol_PV"}
DE_CAP_SHEET = "DE"                # NUTS1 shares; within a NUTS1 the computed NUTS2 split is kept
DE_COMM = {"WindOnshore": "Wind_On", "WindOffshore": "Wind_Off", "SolarPV": "Sol_PV"}

NO_CAP_SHEET = "NO_res_cap"
NO_CAP_UNITS = ["Lakes", "ROR", "Pump"]

IT_RES_SHEET = "IT_cap_res"
IT_RES_COLS = {"sol": "Sol_PV", "wind": "Wind_On+Wind_Off", "geo": "Geo_Plant"}
IT_RES_MW_TO_GW = 1 / 1000
IT_THERMAL_SHEET = "IT_cap_thermal"
IT_THERMAL_UNITS = [  # all IT rows of these units are replaced by the sheet; DH units keep the computed values
    "Gas_CCGT", "Gas_OCGT", "CHP_CCGT_Gas", "CHP_OCGT_Gas", "CHP_Oil", "CHP_Solids", "Solids_Plant",
    "Bio_Plant", "CHP_Bio", "Nucl", "CCS_Solids", "CCS_Gas", "CCS_Bio",
]
IT_ZERO_UNITS = ["Bat"]

UNITS_ALLOWED = [
    "Solids_Plant", "Gas_CCGT", "Gas_OCGT", "CCS_Solids", "CCS_Gas", "CCS_Bio", "CHP_CCGT_Gas",
    "CHP_OCGT_Gas", "CHP_Solids", "CHP_Bio", "CHP_Oil", "Sol_PV", "Wind_On", "Wind_Off", "Lakes",
    "ROR", "Geo_Plant", "Bio_Plant", "Nucl", "DH_Gas", "DH_Solids", "DH_Oil", "DH_Bio", "DH_Geo",
    "DH_Elec", "DH_largeHP", "DH_Solar", "DAC", "Bat", "H2_ElecAlk", "Sol_CSP", "Pump", "Tidal", "H2_ElecPEM",
    "H2_Stm", "Sabatier", "Fisch_trops", "Biogas", "D_res", "H2_tank",
]
UNIT_ALIASES = {
    "csp_pv": "Sol_CSP", "chp_gas_ccgt": "CHP_CCGT_Gas", "chp_gas_ocgt": "CHP_OCGT_Gas",
    "nuclear": "Nucl", "battery": "Bat",
}
OUT_FINAL_COLS = ["units", "v", "r", "value"]
OUT_COLS = ["units", "v", "r", "Value"]
CAP_COL = "Capacity (MW)"

UNIT_TO_CATEGORY = {
    "Sol_PV": "Solar", "Sol_CSP": "Solar",
    "Wind_On": "Wind", "Wind_Off": "Wind",
    "Lakes": "Hydro", "ROR": "Hydro", "Pump": "Hydro",
}


# %% Capacity: common

def normalize_unit_names(df: pd.DataFrame, allowed: list[str], aliases: dict[str, str]) -> pd.DataFrame:
    # case-insensitive match to the final spelling (e.g. geo_plant -> Geo_Plant, csp_pv -> Sol_CSP)
    lookup = {u.lower(): u for u in allowed}
    lookup.update(aliases)
    out = df.copy()
    out["units"] = out["units"].astype(str).str.strip().map(lambda u: lookup.get(u.lower(), u))
    return out


def replace_units(base, new, prefix, units):
    """Deletes all rows of the country for these units and adds the rows of `new` for these units."""
    old = base["r"].str.startswith(prefix) & base["units"].isin(units)
    new = new.loc[new["units"].isin(units) & new["r"].astype(str).str.startswith(prefix) & (new["value"] > 0)]
    return pd.concat([base.loc[~old], new[OUT_FINAL_COLS]], ignore_index=True)


def zero_units(base, units, prefix):
    """Capacity 0 for these units of the country (the rows are deleted)."""
    rows = base["units"].isin(units) & base["r"].str.startswith(prefix)
    return base.loc[~rows]


# %% Capacity: France (sheet FR_res_cap)
# Regional totals (GW) per region group (one to three NUTS2) and category, split over the units and NUTS2 of the
# group with the tracker plants. Applied inside the RES block of base_capacity.py.

def read_feedback_capacity(xlsx_file, sheet):
    # Reads the regional capacities of the feedback sheet in GW, with the NUTS2 regions of every region group
    ws = load_workbook(xlsx_file, data_only=True)[sheet]
    header_row = [row for row in range(1, ws.max_row + 1) if ws.cell(row=row, column=1).value == 'NUTS2'][0]
    rows = range(header_row + 1, ws.max_row + 1)
    # NUTS2 codes of the reference list in columns A-B, keyed by region name
    lookup = {normalise_name(ws.cell(row=r, column=2).value): ws.cell(row=r, column=1).value for r in rows}
    category_rows = [row for row in rows if ws.cell(row=row, column=3).value]
    records = []
    for col in range(4, ws.max_column + 1):
        # Region names written above the header; a group can merge up to 3 NUTS2 regions
        names = [ws.cell(row=row, column=col).value for row in range(1, header_row)]
        members = [lookup[normalise_name(name)] for name in names if name]
        for row in category_rows:
            records.append({
                'GROUP': ws.cell(row=header_row, column=col).value,
                'NUTS_ID': members,
                'CATEGORY': str(ws.cell(row=row, column=3).value).strip(),
                'GROUP_GW': ws.cell(row=row, column=col).value,
            })
    return pd.DataFrame(records).explode('NUTS_ID', ignore_index=True)


def calculate_region_capacity(plants, regions):
    # Plant capacity per NUTS2 region and model technology, for the given regions only
    capacity = plants.loc[plants.NUTS_ID.isin(regions)]
    capacity = capacity.groupby(['NUTS_ID', 'UNIT'], as_index=False)[CAP_COL].sum()
    capacity['CATEGORY'] = capacity.UNIT.map(UNIT_TO_CATEGORY)
    return capacity


def calculate_category_split(national_totals, country):
    # Share of every technology in the national total of its category (e.g. Wind_Off in Wind), from Eurostat;
    # national_totals: NUTS0 | UNIT | Capacity (MW), country: NUTS0 code
    split = national_totals.loc[national_totals.NUTS0 == country].copy()
    split['CATEGORY'] = split.UNIT.map(UNIT_TO_CATEGORY)
    split['SPLIT'] = split[CAP_COL] / split.groupby('CATEGORY')[CAP_COL].transform('sum')
    return split[['UNIT', 'SPLIT']]


def allocate_feedback_capacity(feedback, plants, year, category_split):
    # Splits every feedback value over the technologies and NUTS2 regions of its group; the plants only give shares
    capacity = calculate_region_capacity(plants, feedback.NUTS_ID.unique())

    # Technologies with a Eurostat split: national total = feedback category total x Eurostat share,
    # spread over the NUTS2 regions with the plant shares; the rest of each group goes to the other technologies
    groups = feedback[['GROUP', 'NUTS_ID']].drop_duplicates()
    category_gw = feedback.drop_duplicates(['GROUP', 'CATEGORY']).groupby('CATEGORY').GROUP_GW.sum()
    split = capacity.merge(category_split, on='UNIT').merge(groups, on='NUTS_ID')
    split_share = split[CAP_COL] / split.groupby('UNIT')[CAP_COL].transform('sum')
    split['Value'] = split.CATEGORY.map(category_gw) * split.SPLIT * split_share
    split_gw = split.groupby(['GROUP', 'CATEGORY'], as_index=False)['Value'].sum()
    remaining = feedback.merge(split_gw.rename(columns={'Value': 'SPLIT_GW'}), on=['GROUP', 'CATEGORY'], how='left')
    remaining['GROUP_GW'] = remaining.GROUP_GW - remaining.SPLIT_GW.fillna(0)
    capacity = capacity.loc[~capacity.UNIT.isin(category_split.UNIT)]

    located = remaining.merge(capacity, on=['NUTS_ID', 'CATEGORY'])
    unit_mw = located.groupby(['GROUP', 'UNIT'])[CAP_COL].transform('sum')
    category_mw = located.groupby(['GROUP', 'CATEGORY'])[CAP_COL].transform('sum')
    # Share of every NUTS2 region within its group, per technology: sums to 1 over the 2-3 merged regions
    located['REGION_SHARE'] = located[CAP_COL] / unit_mw
    # Share of every technology within the group category (e.g. Sol_PV and Sol_CSP in Solar): sums to 1
    located['TECH_SHARE'] = unit_mw / category_mw
    located['Value'] = located.GROUP_GW * located.TECH_SHARE * located.REGION_SHARE

    # Groups without any plant take the national technology mix, split equally over their regions
    mix = capacity.groupby(['CATEGORY', 'UNIT'], as_index=False)[CAP_COL].sum()
    mix['MIX'] = mix[CAP_COL] / mix.groupby('CATEGORY')[CAP_COL].transform('sum')
    covered = located[['GROUP', 'CATEGORY']].drop_duplicates()
    empty = remaining.merge(covered, on=['GROUP', 'CATEGORY'], how='left', indicator=True)
    empty = empty.loc[empty['_merge'] == 'left_only'].drop(columns='_merge')
    empty['MEMBERS'] = empty.groupby(['GROUP', 'CATEGORY']).NUTS_ID.transform('count')
    empty = empty.merge(mix[['CATEGORY', 'UNIT', 'MIX']], on='CATEGORY')
    empty['Value'] = empty.GROUP_GW * empty.MIX / empty.MEMBERS

    allocation = pd.concat([located, empty, split], ignore_index=True)
    allocation['v'] = year
    allocation = allocation.rename(columns={'UNIT': 'units', 'NUTS_ID': 'r'})
    allocation = allocation.groupby(OUT_COLS[:3], as_index=False)['Value'].sum()
    allocation['Value'] = allocation.Value.round(9)
    return allocation


def replace_country_rows(base_capacity, country_capacity, country_code, units):
    # Replaces the rows of one country and the given technologies with a separately computed allocation
    replaced = (base_capacity['r'].str[:2] == country_code) & base_capacity['units'].isin(units)
    kept = base_capacity.loc[~replaced]
    allocation = pd.concat([kept, country_capacity], ignore_index=True)
    return allocation.sort_values(OUT_COLS[:3]).reset_index(drop=True)


def apply_fr_res_feedback(res_capacity, plants, national_totals, year):
    """RES allocation (units, v, r, Value) with FR solar and wind taken from FR_res_cap."""
    feedback = read_feedback_capacity(FEEDBACK_FILE, FR_CAP_SHEET)
    feedback = feedback.loc[feedback.CATEGORY.isin(FR_CATEGORIES)]
    units = [unit for unit, category in UNIT_TO_CATEGORY.items() if category in FR_CATEGORIES]
    category_split = calculate_category_split(national_totals, FR_COUNTRY)
    category_split = category_split.loc[category_split.UNIT.isin(FR_EUROSTAT_UNITS)]
    fr_capacity = allocate_feedback_capacity(feedback, plants, year, category_split)
    return replace_country_rows(res_capacity, fr_capacity, FR_COUNTRY, units)


# %% Capacity: Denmark and Germany (sheets DK, DE)
# The country total of every unit is kept; only its NUTS2 split changes.

def read_feedback_shares(
    xlsx: Path, dk_sheet: str, dk_columns: dict[str, str], de_sheet: str, de_comm: dict[str, str]
) -> pd.DataFrame:
    # units | region | share of the feedback sheets. DK: NUTS2 shares, one column per unit. DE: NUTS1 shares of the
    # rows 'Share of installed capacity' (unit from column 'comm'); Wind_Off from the NUTS2 table (NUTS2 | NUTS1 | Share)
    rows = []
    dk = clean_cols(pd.read_excel(xlsx, sheet_name=dk_sheet))
    for col, unit in dk_columns.items():
        for region, share in zip(clean_nuts2(dk.iloc[:, 0]), pd.to_numeric(dk[col], errors="coerce")):
            if pd.notna(region) and pd.notna(share):
                rows.append((unit, region, float(share)))

    raw = pd.read_excel(xlsx, sheet_name=de_sheet, header=None)
    text = raw.apply(lambda c: c.map(lambda v: "" if pd.isna(v) else str(v).strip()))  # empty cells -> ""
    header, comm_col, offshore = None, None, []
    for i in range(len(raw)):
        cells = text.iloc[i].tolist()
        if "comm" in cells:
            header, comm_col = cells, cells.index("comm")
        elif header is not None and cells[0] == "Share of installed capacity" and cells[comm_col] in de_comm:
            for j, code in enumerate(header):
                share = pd.to_numeric(raw.iat[i, j], errors="coerce")
                if re.fullmatch(r"DE[0-9A-G]", code) and pd.notna(share):
                    rows.append((de_comm[cells[comm_col]], code, float(share)))
        elif cells[0] == "NUTS2" and "Share" in cells:
            k = i + 1
            while k < len(raw) and re.fullmatch(r"DE[0-9A-G][0-9A-Z]", text.iat[k, 0]):
                offshore.append(("Wind_Off", text.iat[k, 0], float(pd.to_numeric(raw.iat[k, cells.index("Share")], errors="coerce"))))
                k += 1
    out = pd.DataFrame(rows, columns=["units", "region", "share"])
    if offshore:  # DE offshore per coastal NUTS2 instead of per NUTS1
        out = out.loc[~((out["units"] == "Wind_Off") & out["region"].str.startswith("DE"))]
        out = pd.concat([out, pd.DataFrame(offshore, columns=out.columns)], ignore_index=True)
    return out


def apply_feedback_shares(base: pd.DataFrame, shares: pd.DataFrame, model_regions: set[str], year: int) -> pd.DataFrame:
    # the country total of every unit is kept and split with the feedback shares; a NUTS1 share is split further
    # over its NUTS2 with the values of the script in that NUTS1 (evenly over its NUTS2 if the script has none)
    out = base.copy()
    shares = shares.assign(country=shares["region"].str[:2])
    for (cc, unit), g in shares.groupby(["country", "units"]):
        rows = out["r"].str.startswith(cc) & (out["units"] == unit)
        total = out.loc[rows, "value"].sum()
        if total <= 0:  # no capacity in the output to split: the shares are not used
            continue
        new = []
        for region, w in zip(g["region"], g["share"] / g["share"].sum()):
            if len(region) == 4:
                new.append((region, total * w))
                continue
            inside = out.loc[rows & out["r"].str.startswith(region)]
            if inside["value"].sum() > 0:
                new += [(r, total * w * v / inside["value"].sum()) for r, v in zip(inside["r"], inside["value"])]
            else:
                regs = sorted(r for r in model_regions if r.startswith(region) and len(r) == 4)
                new += [(r, total * w / len(regs)) for r in regs]
        new = pd.DataFrame(new, columns=["r", "value"]).groupby("r", as_index=False)["value"].sum()
        out = pd.concat([out.loc[~rows], new.assign(units=unit, v=int(year))[OUT_FINAL_COLS]], ignore_index=True)
    return out


# %% Capacity: Norway (sheet NO_res_cap)

def read_fixed_rows(xlsx: Path, sheet: str, year: int) -> pd.DataFrame | None:
    # units | v | r | value (GW) of a feedback sheet laid out as  unit | NUTS2 | capacity in GW  (e.g. NO_res_cap:
    # Hydro | NUTS2 | Capacity (GW)); None without the sheet
    if not has_sheet(xlsx, sheet):
        return None
    raw = pd.read_excel(xlsx, sheet_name=sheet, header=None)
    text = raw.apply(lambda c: c.map(lambda v: "" if pd.isna(v) else str(v).strip()))
    head = next(i for i in range(len(raw)) if "NUTS2" in text.iloc[i].tolist())
    c =text.iloc[head].tolist().index("NUTS2")  # unit in the column before, capacity in the column after
    d = pd.DataFrame({
        "units": text.iloc[head + 1:, c - 1].to_numpy(),
        "r": clean_nuts2(raw.iloc[head + 1:, c]).to_numpy(),
        "value": pd.to_numeric(raw.iloc[head + 1:, c + 1], errors="coerce").to_numpy(),
    })
    d = d.loc[(d["units"] != "") & d["r"].notna() & d["value"].notna()].copy()
    d = normalize_unit_names(d.assign(v=int(year)), UNITS_ALLOWED, UNIT_ALIASES)
    return d[OUT_FINAL_COLS].reset_index(drop=True)


def replace_country_units(base: pd.DataFrame, new: pd.DataFrame, prefix: str, units: list[str]) -> pd.DataFrame:
    # all rows of the country for these units are dropped and replaced by the fixed rows of a feedback sheet
    new = new.loc[new["units"].isin(units) & new["r"].astype(str).str.startswith(prefix)]
    old = base["r"].str.startswith(prefix) & base["units"].isin(units)
    return pd.concat([base.loc[~old], new[OUT_FINAL_COLS]], ignore_index=True)


# %% Capacity: Italy (sheets IT_cap_res, IT_cap_thermal)
# IT_cap_res (MW per region): Sol_PV, Geo_Plant and wind replace the IT rows; Wind_Off stays where it was and the
# rest of the wind value is Wind_On; a joined row (ITH1+ITH2) is split with the values before the correction.
# IT_cap_thermal (GW per NUTS2): all IT rows of the thermal units are replaced by the rows of the sheet.

def read_it_cap_res(xlsx, sheet, region_cols, mw_to_gw):
    """Regional table of IT_cap_res in GW, indexed by the NUTS2 as written in the sheet; rows end at TOTAL."""
    if not has_sheet(xlsx, sheet):
        return None
    raw = pd.read_excel(xlsx, sheet_name=sheet, header=None)
    text = raw.apply(lambda c: c.map(lambda v: "" if pd.isna(v) else str(v).strip()))
    hits = np.argwhere(text.apply(lambda c: c.str.lower()).to_numpy() == "nuts2")
    head, c_nuts = int(hits[0][0]), int(hits[0][1])
    header = text.iloc[head].tolist()
    rows = {}
    for i in range(head + 1, len(raw)):
        key = text.iat[i, c_nuts].upper().replace(" ", "")
        if not key:
            continue
        if key == "TOTAL":
            break
        vals = pd.to_numeric(raw.iloc[i, [header.index(c) for c in region_cols]], errors="coerce").fillna(0.0)
        rows[key] = pd.Series(vals.to_numpy(dtype=float) * mw_to_gw, index=region_cols)
    table = pd.DataFrame(rows).T
    return table


def split_joined_regions(values: pd.Series, before: pd.Series) -> pd.Series:
    # NUTS2 -> value; a joined key (ITH1+ITH2) is split with the shares of its NUTS2 in `before` (the values before
    # the feedback), evenly if they had nothing
    out: dict[str, float] = {}
    for key, value in values.items():
        regions = [r for r in str(key).split("+") if r]
        w = before.reindex(regions).fillna(0.0)
        w = w / w.sum() if w.sum() > 0 else pd.Series(1.0 / len(regions), index=regions)
        for r in regions:
            out[r] = out.get(r, 0.0) + float(value) * float(w[r])
    return pd.Series(out, dtype=float)


def apply_it_cap_res(base, table, cols, cc, year):
    out = base.copy()
    before = base.loc[base["r"].str.startswith(cc)]

    def by_region(units):
        return before.loc[before["units"].isin(units)].groupby("r")["value"].sum()

    def replace(unit, values):
        nonlocal out
        rows = out["r"].str.startswith(cc) & (out["units"] == unit)
        new = pd.DataFrame({"units": unit, "v": int(year), "r": values.index.astype(str),
                            "value": values.to_numpy(dtype=float)})
        out = pd.concat([out.loc[~rows], new.loc[new["value"] > 0, OUT_FINAL_COLS]], ignore_index=True)

    for key, unit in (("sol", "Sol_PV"), ("geo", "Geo_Plant")):
        replace(unit, split_joined_regions(table[cols[key]], by_region([unit])))
    wind = split_joined_regions(table[cols["wind"]], by_region(["Wind_On", "Wind_Off"]))
    off_before = by_region(["Wind_Off"])
    off = off_before.reindex(wind.index).fillna(0.0).clip(upper=wind)  # Wind_Off at most the wind of the sheet
    outside = off_before.loc[~off_before.index.isin(wind.index)]  # Wind_Off in NUTS2 that are not in the sheet: kept
    replace("Wind_Off", pd.concat([off, outside]))
    replace("Wind_On", wind - off)
    return out


def read_unit_sheet(xlsx, sheet, year):
    """units | v | r | value (GW) of a sheet with these columns, e.g. IT_cap_thermal."""
    if not has_sheet(xlsx, sheet):
        return None
    d = clean_cols(pd.read_excel(xlsx, sheet_name=sheet))
    d.columns = [c.lower() for c in d.columns]
    d = d.dropna(subset=["units", "r"]).copy()
    d["r"] = clean_nuts2(d["r"]).astype(str)
    d["v"] = int(year)
    d["value"] = pd.to_numeric(d["value"], errors="coerce").fillna(0.0)
    return normalize_unit_names(d, UNITS_ALLOWED, UNIT_ALIASES)[OUT_FINAL_COLS].reset_index(drop=True)


# %% Capacity: United Kingdom (national statistics)

def scale_country_units(base: pd.DataFrame, prefix: str, totals_gw: dict[str, float]) -> pd.DataFrame:
    # national total (GW) of each unit of a country, spread over its NUTS2 with the shares of this script
    out = base.copy()
    for unit, total in totals_gw.items():
        rows = out["r"].str.startswith(prefix) & (out["units"] == unit)
        computed = out.loc[rows, "value"].sum()
        if computed <= 0:  # no NUTS2 in this script to spread the total: not allocated
            continue
        out.loc[rows, "value"] = out.loc[rows, "value"] / computed * total
    return out


def drop_units_like(base: pd.DataFrame, prefix: str, pattern: str) -> pd.DataFrame:
    # deletes the rows of the country whose unit contains the pattern (any case)
    mask = base["r"].str.startswith(prefix) & base["units"].str.lower().str.contains(pattern.lower())
    return base.loc[~mask]


# %% Capacity: corrections after the merge of the technologies

def apply_capacity_feedback(base, model_regions, year):
    """Corrections of the merged base capacity (units, v, r, value in GW), in this order:
    DK / DE shares, NO hydro, IT RES, IT thermal units, IT batteries, UK thermal totals and OCGT."""
    shares = read_feedback_shares(FEEDBACK_FILE, DK_CAP_SHEET, DK_COLUMNS, DE_CAP_SHEET, DE_COMM)
    base = apply_feedback_shares(base, shares, model_regions, year)

    no_hydro = read_fixed_rows(FEEDBACK_FILE, NO_CAP_SHEET, year)
    if no_hydro is not None:
        base = replace_country_units(base, no_hydro, "NO", NO_CAP_UNITS)

    it_res = read_it_cap_res(FEEDBACK_FILE, IT_RES_SHEET, list(IT_RES_COLS.values()), IT_RES_MW_TO_GW)
    if it_res is not None:
        base = apply_it_cap_res(base, it_res, IT_RES_COLS, "IT", year)
    it_thermal = read_unit_sheet(FEEDBACK_FILE, IT_THERMAL_SHEET, year)
    if it_thermal is not None:
        base = replace_units(base, it_thermal, "IT", IT_THERMAL_UNITS)
    base = zero_units(base, IT_ZERO_UNITS, "IT")

    base = scale_country_units(base, "UK", UK_THERMAL_TOTALS_GW)
    return drop_units_like(base, "UK", UK_DROP_PATTERN)
