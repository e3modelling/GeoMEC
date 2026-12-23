# GeoMEC © 2025 by WSP Hellas (formerly E3Modelling)
# SPDX-License-Identifier: AGPL-3.0-or-later

"""
Annual capacity factors per unit and country for GeoMEC.

Workflow
--------
1. Load base capacity (2023), efficiencies and Eurostat energy balances.
2. Build a generation table per unit and country:
   - EU countries: JRC-IDEES PowerGen files + wind_generation.xlsx.
   - UK / NO: Eurostat balances (split by base capacity, times efficiency),
     plus nrg_bal_c_NS.xlsx for CHP_Bio / Bio_Plant.
   - DH units: constant full-load hours.
3. Annual capacity factor = generation / (8760 * base capacity),
   except DH units (constants) and DH_Solar (share of the Sol_PV CF).
4. Export the result, a debug file with missing/zero values and a
   detailed calculation-check file.
"""

import re
from pathlib import Path

import pandas as pd


# Constants -----------------------------------------------------------------

HOURS_PER_YEAR = 8760
BASE_YEAR = 2023

OUTPUT_COLUMNS = ["units", "y", "r", "value"]

# Countries ---------------------------------------------------------------------
COUNTRY_NAME_TO_CODE = {
    "austria": "AT", "belgium": "BE", "bulgaria": "BG", "croatia": "HR", "cyprus": "CY",
    "czechia": "CZ", "czech republic": "CZ", "denmark": "DK", "estonia": "EE", "finland": "FI",
    "france": "FR", "germany": "DE", "greece": "EL", "hungary": "HU", "ireland": "IE",
    "italy": "IT", "latvia": "LV", "lithuania": "LT", "luxembourg": "LU", "malta": "MT",
    "netherlands": "NL", "poland": "PL", "portugal": "PT", "romania": "RO", "slovakia": "SK",
    "slovenia": "SI", "spain": "ES", "sweden": "SE", "norway": "NO", "united kingdom": "UK", "uk": "UK",
}
CODE_TO_COUNTRY_NAME = {
    code: name.title()
    for name, code in COUNTRY_NAME_TO_CODE.items()
    if name not in {"uk", "czech republic"}
}
ALL_COUNTRY_CODES = sorted(set(COUNTRY_NAME_TO_CODE.values()))
NORTH_SEA_CODES = ["BE", "DK", "DE", "FR", "NL", "NO", "SE", "UK"]

# Countries without a JRC-IDEES PowerGen file (handled with Eurostat data)
UK_NO_CODES = {"UK", "NO"}

GEOMEC_JRC_MAPPING = {
    "Bat": ("excel", "OverviewPG", "Y60"),
    "Bio_Plant": ("excel", "Thermal_ElecOnly", "Y54+Y59+Y60"),
    "CHP_Bio": ("excel", "Thermal_CHP", "Y54+Y59+Y60"),
    "CHP_CCGT_Gas": ("excel", "Thermal_CHP", "Y53+Y55"),
    "CHP_OCGT_Gas": ("excel", "Thermal_CHP", "Y53+Y55"),
    "CHP_Oil": ("excel", "Thermal", "Y56+Y57+Y58"),
    "CHP_Solids": ("excel", "Thermal_CHP", "Y51+Y52"),
    "Sol_CSP": ("excel", "OverviewPG", "Y55"),
    "DH_Bio": ("const", 4500 / HOURS_PER_YEAR),
    "DH_Elec": ("const", 500 / HOURS_PER_YEAR),
    "DH_largeHP": ("const", 4500 / HOURS_PER_YEAR),
    "DH_Gas": ("const", 4500 / HOURS_PER_YEAR),
    "DH_Geo": ("const", 6000 / HOURS_PER_YEAR),
    "DH_Oil": ("const", 4500 / HOURS_PER_YEAR),
    "DH_Solar": ("const", 4500 / HOURS_PER_YEAR),  # placeholder, overwritten by apply_dh_solar_from_pv
    "DH_Solids": ("const", 4500 / HOURS_PER_YEAR),
    "Gas_CCGT": ("excel", "Thermal_ElecOnly", "Y53+Y55"),
    "Gas_OCGT": ("excel", "Thermal_ElecOnly", "Y53+Y55"),
    "Geo_Plant": ("excel", "OverviewPG", "Y56"),
    "Lakes": ("excel", "OverviewPG", "Y58"),
    "ROR": ("excel", "OverviewPG", "Y58"),
    "Nucl": ("excel", "OverviewPG", "Y51"),
    "Pump": ("excel", "OverviewPG", "Y59"),
    "Sol_PV": ("excel", "OverviewPG", "Y54"),
    "Solids_Plant": ("excel", "Thermal_ElecOnly", "Y51+Y52"),
    "Tidal": ("excel", "OverviewPG", "Y57"),
    "Wind_On": ("wind", "Sheet 5"),
    "Wind_Off": ("wind", "Sheet 6"),
}

# Hydro: the JRC total (OverviewPG!Y58) is split between Lakes and ROR
HYDRO_TOTAL_CELL = ("OverviewPG", "Y58")

# wind_generation.xlsx layout (0-based): country names in column A, values in column R
WIND_UNITS = {"Wind_On", "Wind_Off"}
WIND_ROWS = slice(14, 53)
WIND_NAME_COL = 0
WIND_VALUE_COL = 17
SPECIAL_WIND_COUNTRY_NAMES = {"UK": "United Kingdom", "NO": "Norway"}

# Eurostat ------------------------------------------------------------------------
SPECIAL_EUROSTAT_YEARS = {"UK": 2019, "NO": 2023}
EUROSTAT_NRG_BAL = "TI_E"
EUROSTAT_SIEC_FILTER = [
    "Primary solid biofuels", "Biogases", "Natural gas", "Oil shale and oil sands",
    "Solid fossil fuels", "Solar thermal", "Geothermal", "Hydro", "Nuclear heat",
    "Solar photovoltaic", "Tide, wave, ocean", "Renewable municipal waste", "Wind",
    "Manufactured gases", "Non-renewable waste", "Oil and petroleum products",
]

# UK / NO: unit -> Eurostat siecs (None = DH unit with constant capacity factor)
UK_NO_GROUPS = {
    "CHP_CCGT_Gas": ["Natural gas", "Manufactured gases"],
    "CHP_OCGT_Gas": ["Natural gas", "Manufactured gases"],
    "Gas_CCGT": ["Natural gas", "Manufactured gases"],
    "Gas_OCGT": ["Natural gas", "Manufactured gases"],
    "CHP_Oil": ["Oil shale and oil sands", "Oil and petroleum products"],
    "CHP_Solids": ["Solid fossil fuels"],
    "Solids_Plant": ["Solid fossil fuels"],
    "Sol_CSP": ["Solar thermal"],
    "DH_Bio": None,
    "DH_Elec": None,
    "DH_largeHP": None,
    "DH_Gas": None,
    "DH_Geo": None,
    "DH_Oil": None,
    "DH_Solar": None,
    "DH_Solids": None,
    "Geo_Plant": ["Geothermal"],
    "Lakes": ["Hydro"],
    "ROR": ["Hydro"],
    "Pump": ["Hydro"],
    "Nucl": ["Nuclear heat"],
    "Sol_PV": ["Solar photovoltaic"],
    "Tidal": ["Tide, wave, ocean"],
    "Wind_On": ["Wind"],
    "Wind_Off": ["Wind"],
}

DH_UNITS = {
    "DH_Bio", "DH_Elec", "DH_Gas", "DH_Geo", "DH_Oil",
    "DH_Solar", "DH_Solids", "DH_largeHP",
}

# DH_Solar annual CF is not a constant: it is a share of the Sol_PV annual CF
# of the same country
DH_SOLAR_PV_SHARE = 0.8

# UK / NO: CHP_Bio and Bio_Plant generation comes from nrg_bal_c_NS.xlsx.
# There is no JRC-IDEES PowerGen file for UK/NO, so CHP_Bio and Bio_Plant are
# not taken from UK_NO_GROUPS (eurostat TI_E * efficiency). They are computed
# directly from "Gross electricity production" (an output, so no efficiency is
# needed) for the combined siec set Biogases + Primary solid biofuels + waste.
BIO_UNITS = {"CHP_Bio", "Bio_Plant"}
NRG_BAL_SHEET_BY_COUNTRY = {"NO": "Sheet 6", "UK": "Sheet 7"}
BIO_WASTE_SIECS = ["Biogases", "Primary solid biofuels", "Renewable municipal waste", "Non-renewable waste"]
NRG_BAL_TOTAL_LABEL = "Gross electricity production"
NRG_BAL_ELEC_MAIN_LABEL = "Gross electricity production - main activity producer electricity only"
NRG_BAL_ELEC_AUTO_LABEL = "Gross electricity production - autoproducer electricity only"
NRG_BAL_CHP_MAIN_LABEL = "Gross electricity production - main activity producer combined heat and power"
NRG_BAL_CHP_AUTO_LABEL = "Gross electricity production - autoproducer combined heat and power"
NRG_BAL_SHARE_TOLERANCE = 0.01  # relative tolerance for chp + elec == total

# Case-insensitive unit names
# Unit names coming from the CSV files (base_capacity, Efficiency) are matched
# to the script names regardless of capitalisation (e.g. "Geo_plant" -> "Geo_Plant").
# Units that do not exist in the script are only stripped.
UNIT_CANONICAL = {
    unit.lower(): unit
    for unit in [*GEOMEC_JRC_MAPPING, *UK_NO_GROUPS, *DH_UNITS, "CHP_Bio", "Bio_Plant"]
}


# %% Generic helpers -------------------------------------------------------------

def _read_csv(path: Path) -> pd.DataFrame:
    """Read a CSV file and strip whitespace from the column names."""
    df = pd.read_csv(path)
    df.columns = df.columns.str.strip()
    return df


def _strip(series: pd.Series) -> pd.Series:
    """Convert a Series to string and strip whitespace."""
    return series.astype(str).str.strip()


def _to_number(value):
    """Convert a single value to a number (NaN if not convertible)."""
    return pd.to_numeric(pd.Series([value]), errors="coerce").iloc[0]


def _numeric_sum(series: pd.Series) -> float:
    """Sum of a Series after numeric conversion; NaN counts as 0."""
    return float(pd.to_numeric(series, errors="coerce").fillna(0).sum())


def normalize_unit(unit) -> str:
    """Return the canonical unit name (case-insensitive match)."""
    name = str(unit).strip()
    return UNIT_CANONICAL.get(name.lower(), name)


# Loaders ---------------------------------------------------------------------

def load_base_capacity_2023(path: Path) -> pd.DataFrame:
    """Base capacity for BASE_YEAR, aggregated per unit and country (first two letters of r)."""
    df = _read_csv(path)
    df["v"] = pd.to_numeric(df["v"], errors="coerce")
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    df["r"] = _strip(df["r"])
    df["units"] = df["units"].map(normalize_unit)

    df = df[df["v"] == BASE_YEAR].copy()
    df["n0"] = df["r"].str[:2]
    df = (
        df.groupby(["units", "n0"], as_index=False)["value"]
        .sum()
        .rename(columns={"n0": "r"})
    )
    df["y"] = BASE_YEAR
    return df[OUTPUT_COLUMNS]


def load_base_capacity_countries(path: Path, year: int = BASE_YEAR) -> list[str]:
    """
    Reads base_capacity.csv and returns the list of countries (first two
    letters of r) that exist for v == year (default 2023).
    """
    df = _read_csv(path)
    df["v"] = pd.to_numeric(df["v"], errors="coerce")
    df = df[df["v"] == year].copy()
    countries = _strip(df["r"]).str[:2]
    return sorted(countries.dropna().unique().tolist())


def load_efficiency_prepared(path: Path) -> pd.DataFrame:
    """Efficiency.csv (units, v, r, value) for BASE_YEAR, averaged per unit and country."""
    df = _read_csv(path)
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    df["v"] = pd.to_numeric(df["v"], errors="coerce")

    df = df[df["v"] == BASE_YEAR].copy()
    df["units"] = df["units"].map(normalize_unit)
    df["r"] = _strip(df["r"]).str[:2]
    return df.groupby(["units", "v", "r"], dropna=False)["value"].mean().reset_index()


def load_eurostat_filtered(path: Path, country_codes: list[str]) -> pd.DataFrame:
    """Eurostat balances filtered to TI_E, the relevant siecs and the selected countries."""
    df = _read_csv(path)
    mask = (
        (_strip(df["nrg_bal"]) == EUROSTAT_NRG_BAL)
        & _strip(df["siec"]).isin(EUROSTAT_SIEC_FILTER)
        & _strip(df["Region"]).isin(country_codes)
    )
    return df[mask].copy()


# %% Excel readers ---------------------------------------------------------------

def cell_to_idx(cell: str) -> tuple[int, int]:
    """Convert an Excel cell reference (e.g. 'Y58') to 0-based (row, col)."""
    match = re.fullmatch(r"([A-Z]+)(\d+)", cell.upper())
    if not match:
        raise ValueError(f"Invalid cell reference: {cell}")

    col_letters, row = match.groups()
    col = 0
    for letter in col_letters:
        col = col * 26 + (ord(letter) - ord("A") + 1)
    return int(row) - 1, col - 1


def read_cell(xls, sheet: str, cell: str) -> float:
    """Read a single numeric cell from an Excel sheet."""
    row, col = cell_to_idx(cell)
    df = pd.read_excel(xls, sheet_name=sheet, header=None, usecols=range(col + 1), nrows=row + 1)
    return float(pd.to_numeric(df.iat[row, col], errors="coerce"))


def eval_expr(xls, sheet: str, expr: str) -> float:
    """Evaluate a sum of cells, e.g. 'Y54+Y59+Y60'."""
    return sum(read_cell(xls, sheet, cell.strip()) for cell in expr.split("+"))


def read_wind_value(wind_generation_path: Path, sheet_name: str, cc: str) -> float:
    """Wind generation of a country from wind_generation.xlsx."""
    df = pd.read_excel(wind_generation_path, sheet_name=sheet_name, header=None)
    country_name = SPECIAL_WIND_COUNTRY_NAMES.get(cc, CODE_TO_COUNTRY_NAME[cc]).strip().lower()

    names = _strip(df.iloc[WIND_ROWS, WIND_NAME_COL]).str.lower()
    values = pd.to_numeric(df.iloc[WIND_ROWS, WIND_VALUE_COL], errors="coerce")

    mask = names == country_name
    if not mask.any():
        raise ValueError(f"Country '{country_name}' not found in {sheet_name}")
    return float(values[mask].iloc[0])


# Capacity / efficiency lookups -----------------------------------------------

def get_cap(base_capacity_df: pd.DataFrame, unit: str, region: str) -> float:
    """Base capacity of a unit in a region (0 if missing)."""
    mask = (base_capacity_df["units"] == unit) & (base_capacity_df["r"] == region)
    return _numeric_sum(base_capacity_df.loc[mask, "value"])


def get_efficiency(efficiency_df: pd.DataFrame, unit: str, region: str) -> float:
    """Mean efficiency of a unit in a region (1.0 if missing or 0)."""
    if not {"units", "r", "value"}.issubset(efficiency_df.columns):
        return 1.0

    mask = (efficiency_df["units"] == unit) & (_strip(efficiency_df["r"]) == region)
    values = efficiency_df.loc[mask, "value"]
    if values.empty:
        return 1.0

    efficiency = float(pd.to_numeric(values, errors="coerce").fillna(0).mean())
    return efficiency if efficiency != 0 else 1.0


def split_lakes_ror(total_value: float, region: str, base_capacity_df: pd.DataFrame) -> tuple[float, float]:
    """Split hydro generation between Lakes and ROR proportionally to base capacity."""
    lakes = get_cap(base_capacity_df, "Lakes", region)
    ror = get_cap(base_capacity_df, "ROR", region)
    total = lakes + ror
    if total == 0:
        return total_value / 2, total_value / 2
    return total_value * lakes / total, total_value * ror / total


def get_region_total_for_siecs(eurostat_df: pd.DataFrame, region: str, siecs: list[str]) -> float:
    """Eurostat total of a region for a set of siecs, in the region's special year."""
    year_col = str(SPECIAL_EUROSTAT_YEARS[region])
    if year_col not in eurostat_df.columns:
        raise KeyError(f"Column '{year_col}' not found in Eurostat file")

    mask = (_strip(eurostat_df["Region"]) == region) & _strip(eurostat_df["siec"]).isin(siecs)
    return _numeric_sum(eurostat_df.loc[mask, year_col])


def split_group_total(region: str, units: list[str], total_value: float,
                      base_capacity_df: pd.DataFrame) -> dict[str, float]:
    """Split a total between units proportionally to base capacity (equal split if all 0)."""
    caps = {unit: get_cap(base_capacity_df, unit, region) for unit in units}
    cap_sum = sum(caps.values())
    if cap_sum == 0:
        equal = total_value / len(units) if units else 0.0
        return {unit: equal for unit in units}
    return {unit: total_value * cap / cap_sum for unit, cap in caps.items()}


def dh_const_value(unit: str) -> float:
    """Constant annual capacity factor (full-load hours / 8760) of a DH unit."""
    return float(GEOMEC_JRC_MAPPING[unit][1])


def dh_full_load_hours(unit: str) -> int:
    """Full-load hours of a DH unit, as defined in GEOMEC_JRC_MAPPING."""
    return int(round(dh_const_value(unit) * HOURS_PER_YEAR))


# nrg_bal_c_NS.xlsx (UK / NO bio) ---------------------------------------------

def load_nrg_bal_sheet(xlsx: Path, sheet: str) -> tuple[pd.DataFrame, dict[int, int]]:
    """Return the data rows below the TIME row and a {column index: year} mapping."""
    raw = pd.read_excel(xlsx, sheet_name=sheet, header=None)

    is_time_row = _strip(raw.iloc[:, 0]).str.upper() == "TIME"
    if not is_time_row.any():
        raise KeyError(f"TIME row not found in {sheet}")
    time_row = int(is_time_row.to_numpy().argmax())

    col_to_year: dict[int, int] = {}
    for col, value in enumerate(raw.iloc[time_row].tolist()):
        if col < 2 or pd.isna(value):
            continue
        text = str(value).strip()
        if re.fullmatch(r"\d{4}(\.0)?", text):
            col_to_year[col] = int(float(text))

    data = raw.iloc[time_row + 1:].reset_index(drop=True)
    return data, col_to_year


def nrg_bal_value(data: pd.DataFrame, col_to_year: dict[int, int], bal_label: str,
                   siecs: list[str], year: int) -> float:
    """Sum of a balance row for the given siecs and year (0 if the year is missing)."""
    col = next((c for c, y in col_to_year.items() if y == year), None)
    if col is None:
        return 0.0

    mask = (data.iloc[:, 0] == bal_label) & data.iloc[:, 1].isin(siecs)
    values = pd.to_numeric(data.loc[mask].iloc[:, col], errors="coerce").dropna()
    return float(values.sum())


def build_uk_no_bio_generation_from_nrg_bal(country_codes: list[str], nrg_bal_xlsx: Path) -> pd.DataFrame:
    """
    For UK/NO, CHP_Bio and Bio_Plant generation is taken directly from the
    "Gross electricity production" rows of nrg_bal_c_NS.xlsx (already an
    electricity output, so it is not multiplied by Efficiency), for the
    combined siec set BIO_WASTE_SIECS (Biogases + Primary solid biofuels +
    Renewable/Non-renewable waste). The total is split between CHP and
    electricity-only plants using the shares of the same balance rows.
    """
    rows = []
    for region in (cc for cc in country_codes if cc in NRG_BAL_SHEET_BY_COUNTRY):
        sheet = NRG_BAL_SHEET_BY_COUNTRY[region]
        year = SPECIAL_EUROSTAT_YEARS[region]
        data, col_to_year = load_nrg_bal_sheet(nrg_bal_xlsx, sheet)

        def balance(label: str) -> float:
            return nrg_bal_value(data, col_to_year, label, BIO_WASTE_SIECS, year)

        total = balance(NRG_BAL_TOTAL_LABEL)
        chp = balance(NRG_BAL_CHP_MAIN_LABEL) + balance(NRG_BAL_CHP_AUTO_LABEL)
        elec = balance(NRG_BAL_ELEC_MAIN_LABEL) + balance(NRG_BAL_ELEC_AUTO_LABEL)

        if total > 0:
            if abs((chp + elec) - total) > NRG_BAL_SHARE_TOLERANCE * total:
                print(f"WARNING[nrg_bal bio/waste] {region} year={year}: "
                      f"chp+elec ({chp + elec:.3f}) != total ({total:.3f})")
            chp_share, elec_share = chp / total, elec / total
        else:
            chp_share, elec_share = 0.0, 0.0

        rows.append({"units": "CHP_Bio", "y": BASE_YEAR, "r": region, "value": total * chp_share})
        rows.append({"units": "Bio_Plant", "y": BASE_YEAR, "r": region, "value": total * elec_share})

    return pd.DataFrame(rows, columns=OUTPUT_COLUMNS)


# Generation table ------------------------------------------------------------

def _group_units_by_siecs() -> dict[tuple[str, ...], list[str]]:
    """Group the UK_NO_GROUPS units that share the same set of siecs (DH units excluded)."""
    groups: dict[tuple[str, ...], list[str]] = {}
    for unit, siecs in UK_NO_GROUPS.items():
        if siecs is not None:
            groups.setdefault(tuple(sorted(siecs)), []).append(unit)
    return groups


def build_uk_no_generation_from_eurostat(country_codes, eurostat_df, base_capacity_df, efficiency_df,
                                         wind_generation_path: Path) -> pd.DataFrame:
    """
    UK / NO generation from Eurostat: the total of each siec group is split
    between its units by base capacity and multiplied by efficiency.
    NO wind comes from wind_generation.xlsx. DH units use constant CFs.
    """
    special_regions = [cc for cc in country_codes if cc in UK_NO_CODES]
    if not special_regions:
        return pd.DataFrame(columns=OUTPUT_COLUMNS)

    siec_group_to_units = _group_units_by_siecs()
    rows = []

    def add_row(unit: str, region: str, value: float) -> None:
        rows.append({"units": unit, "y": BASE_YEAR, "r": region, "value": value})

    for region in special_regions:
        # Eurostat siec groups
        for siec_group, units in siec_group_to_units.items():
            if region == "NO":
                units = [u for u in units if u not in WIND_UNITS]
            if not units:
                continue

            total_value = get_region_total_for_siecs(eurostat_df, region, list(siec_group))
            split_values = split_group_total(region, units, total_value, base_capacity_df)
            for unit, value in split_values.items():
                add_row(unit, region, value * get_efficiency(efficiency_df, unit, region))

        # NO wind: from wind_generation.xlsx
        if region == "NO":
            for unit in ("Wind_On", "Wind_Off"):
                sheet = GEOMEC_JRC_MAPPING[unit][1]
                efficiency = get_efficiency(efficiency_df, unit, region)
                add_row(unit, region, read_wind_value(wind_generation_path, sheet, region) * efficiency)

        # DH units: same constant capacity factors as the other countries
        for unit, siecs in UK_NO_GROUPS.items():
            if siecs is None:
                add_row(unit, region, dh_const_value(unit))

    return pd.DataFrame(rows)


def _build_jrc_generation_rows(cc: str, xls, base_capacity_df: pd.DataFrame,
                               wind_generation_path: Path) -> list[dict]:
    """Generation rows of an EU country from its JRC-IDEES PowerGen file."""
    hydro_total = eval_expr(xls, *HYDRO_TOTAL_CELL)
    lakes_value, ror_value = split_lakes_ror(hydro_total, cc, base_capacity_df)

    rows = []
    for unit, spec in GEOMEC_JRC_MAPPING.items():
        source = spec[0]
        if unit == "Lakes":
            value = lakes_value
        elif unit == "ROR":
            value = ror_value
        elif source == "const":
            value = float(spec[1])
        elif source == "wind":
            value = read_wind_value(wind_generation_path, spec[1], cc)
        else:
            value = eval_expr(xls, spec[1], spec[2])
        rows.append({"units": unit, "y": BASE_YEAR, "r": cc, "value": value})
    return rows


def build_generation_table(country_codes, base_capacity_df, eurostat_df, efficiency_df,
                           thermal_dir: Path, wind_generation_path: Path, nrg_bal_xlsx: Path) -> pd.DataFrame:
    """Annual generation per unit and country (DH units contain the constant CF)."""
    rows = []
    for cc in country_codes:
        if cc in UK_NO_CODES:
            continue
        jrc_path = thermal_dir / cc / f"JRC-IDEES-2023_PowerGen_{cc}.xlsx"
        if not jrc_path.exists():
            continue
        xls = pd.ExcelFile(jrc_path)
        rows.extend(_build_jrc_generation_rows(cc, xls, base_capacity_df, wind_generation_path))

    uk_no_df = build_uk_no_generation_from_eurostat(
        country_codes, eurostat_df, base_capacity_df, efficiency_df, wind_generation_path
    )
    uk_no_bio_df = build_uk_no_bio_generation_from_nrg_bal(country_codes, nrg_bal_xlsx)

    generation_df = pd.concat(
        [pd.DataFrame(rows, columns=OUTPUT_COLUMNS), uk_no_df, uk_no_bio_df],
        ignore_index=True,
    )
    if generation_df.empty:
        return generation_df

    generation_df["units"] = generation_df["units"].map(normalize_unit)

    # Keep DH units and unit/country pairs that exist in base capacity
    valid_pairs = set(zip(base_capacity_df["units"].map(normalize_unit), _strip(base_capacity_df["r"])))
    pairs = zip(_strip(generation_df["units"]), _strip(generation_df["r"]))
    in_base_capacity = pd.Series([pair in valid_pairs for pair in pairs], index=generation_df.index)
    keep_mask = generation_df["units"].isin(DH_UNITS) | in_base_capacity

    return generation_df[keep_mask].copy()


# Capacity factors ------------------------------------------------------------

def _prepare_base_capacity(base_capacity_df: pd.DataFrame) -> pd.DataFrame:
    """Base capacity with stripped regions and value renamed to base_capacity."""
    cap = base_capacity_df.copy()
    cap["r"] = _strip(cap["r"])
    return cap.rename(columns={"value": "base_capacity"})[["units", "r", "base_capacity"]]


def build_capacity_factor_table(generation_df: pd.DataFrame, base_capacity_df: pd.DataFrame) -> pd.DataFrame:
    """CF = generation / (8760 * base capacity); DH units are kept as they are."""
    df = generation_df.copy()
    df["r"] = _strip(df["r"])
    df = df.merge(_prepare_base_capacity(base_capacity_df), on=["units", "r"], how="left")
    df["n0"] = df["r"]

    non_dh_mask = ~df["units"].isin(DH_UNITS)
    denominator = HOURS_PER_YEAR * pd.to_numeric(df["base_capacity"], errors="coerce")
    df.loc[non_dh_mask, "value"] = df.loc[non_dh_mask, "value"] / denominator[non_dh_mask]

    no_capacity = df["base_capacity"].isna() | (df["base_capacity"] == 0)
    df.loc[non_dh_mask & no_capacity, "value"] = pd.NA

    return df[["units", "y", "n0", "value"]]


def apply_dh_solar_from_pv(capacity_factor_df: pd.DataFrame, pv_share: float) -> pd.DataFrame:
    """DH_Solar annual CF = pv_share * Sol_PV annual CF of the same country (sol_an_cap_fac)."""
    df = capacity_factor_df.copy()
    sol_pv_cf = pd.to_numeric(df.loc[df["units"] == "Sol_PV"].set_index("n0")["value"], errors="coerce")

    dh_solar_mask = df["units"] == "DH_Solar"
    df.loc[dh_solar_mask, "value"] = df.loc[dh_solar_mask, "n0"].map(sol_pv_cf) * pv_share

    missing = df.loc[dh_solar_mask & df["value"].isna(), "n0"].tolist()
    if missing:
        print(f"WARNING[DH_Solar] no Sol_PV capacity factor for: {missing}")
    return df


# Exports ---------------------------------------------------------------------

def export_annual_capacity_factor(df: pd.DataFrame, out_path: Path) -> None:
    """Write annual_capacity_factor.csv (column y renamed to v)."""
    df.rename(columns={"y": "v"}).to_csv(out_path, index=False)
    print(f"Saved: {out_path}")

def describe_source(unit: str, region: str) -> str:
    """
    Describes where the value of each unit comes from, using the labels of
    GEOMEC_JRC_MAPPING / UK_NO_GROUPS.
    """
    if unit == "DH_Solar":
        return f"{DH_SOLAR_PV_SHARE} * Sol_PV annual capacity factor ({region})"
    if unit in DH_UNITS:
        return f"const {dh_full_load_hours(unit)}/{HOURS_PER_YEAR} (GEOMEC_JRC_MAPPING)"

    if region in UK_NO_CODES:
        year = SPECIAL_EUROSTAT_YEARS.get(region, "")
        if unit in BIO_UNITS:
            sheet = NRG_BAL_SHEET_BY_COUNTRY.get(region, "")
            return (f"nrg_bal_c_NS.xlsx[{sheet}] 'Gross electricity production' "
                    f"siec={BIO_WASTE_SIECS} year={year} -> split CHP/elec-only shares")
        if unit in WIND_UNITS and region == "NO":
            sheet = GEOMEC_JRC_MAPPING[unit][1]
            return f"wind_generation.xlsx[{sheet}] rows 15-53 col 18 * Efficiency"
        siecs = UK_NO_GROUPS.get(unit, "not in UK_NO_GROUPS")
        return (f"eurostat nrg_bal=TI_E siec={siecs} year={year} "
                f"-> split_group_total(base_capacity) * Efficiency")

    spec = GEOMEC_JRC_MAPPING.get(unit)
    if spec is None:
        return "not in GEOMEC_JRC_MAPPING"
    if spec[0] == "const":
        return f"const {round(spec[1] * HOURS_PER_YEAR)}/{HOURS_PER_YEAR}"
    if spec[0] == "wind":
        return f"wind_generation.xlsx[{spec[1]}] rows 15-53 col 18"

    jrc_source = f"JRC-IDEES-2023_PowerGen_{region}.xlsx[{spec[1]}]!{spec[2]}"
    if unit in {"Lakes", "ROR"}:
        return f"{jrc_source} -> split_lakes_ror"
    return jrc_source

# Main workflow ---------------------------------------------------------------

def run_annual_capacity_factor(run_geo,
                               base_capacity_path: Path,
                               efficiency_path: Path,
                               eurostat_balances_path: Path,
                               thermal_dir: Path,
                               wind_generation_path: Path,
                               nrg_bal_xlsx: Path,
                               out_path: Path) -> dict:
    """Run the full annual capacity factor workflow (standalone mode)."""
    country_codes = run_geo if isinstance(run_geo, list) else [run_geo]

    base_capacity_df = load_base_capacity_2023(base_capacity_path)
    efficiency_df = load_efficiency_prepared(efficiency_path)
    eurostat_balances_df = load_eurostat_filtered(eurostat_balances_path, country_codes)

    generation_df = build_generation_table(
        country_codes,
        base_capacity_df,
        eurostat_balances_df,
        efficiency_df,
        thermal_dir,
        wind_generation_path,
        nrg_bal_xlsx,
    )
    capacity_factor_df = build_capacity_factor_table(generation_df, base_capacity_df)
    capacity_factor_df = apply_dh_solar_from_pv(capacity_factor_df, DH_SOLAR_PV_SHARE)

    export_annual_capacity_factor(capacity_factor_df, out_path)

    calc_check_df = pd.DataFrame()

    return {
        "run_mode": "standalone",
        "country_codes": country_codes,
        "base_capacity_df": base_capacity_df,
        "efficiency_df": efficiency_df,
        "eurostat_balances_df": eurostat_balances_df,
        "generation_df": generation_df,
        "capacity_factor_df": capacity_factor_df,
        "calc_check_df": calc_check_df,
        "has_uk": "UK" in country_codes,
        "has_no": "NO" in country_codes,
    }


# Run -------------------------------------------------------------------------

if __name__ == "__main__":
    # Paths____________________________________________

    THERMAL_DIR = Path(snakemake.input.idees_data)
    BASE_CAPACITY_PATH = Path(snakemake.input.base_capacity)
    EFFICIENCY_PATH = Path(snakemake.input.pp_efficiency)
    EUROSTAT_BALANCES_PATH = Path(snakemake.input.energy_balances)
    WIND_GENERATION_PATH = Path(snakemake.input.wind_generation)
    NRG_BAL_NS_XLSX = Path(snakemake.input.energy_bal_NO_UK)
    OUTPUT_PATH = Path(snakemake.output.annual_capacity_factors)

    # Parameters_______________________________________
    RUN_YEAR = snakemake.params.base_year

    # All countries of base_capacity for v == RUN_YEAR
    RUN_GEO = load_base_capacity_countries(BASE_CAPACITY_PATH, RUN_YEAR)

    data = run_annual_capacity_factor(
        run_geo=RUN_GEO,
        base_capacity_path=BASE_CAPACITY_PATH,
        efficiency_path=EFFICIENCY_PATH,
        eurostat_balances_path=EUROSTAT_BALANCES_PATH,
        thermal_dir=THERMAL_DIR,
        wind_generation_path=WIND_GENERATION_PATH,
        nrg_bal_xlsx=NRG_BAL_NS_XLSX,
        out_path=OUTPUT_PATH
    )

