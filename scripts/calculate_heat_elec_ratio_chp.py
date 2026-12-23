# GeoMEC © 2025 by WSP Hellas (formerly E3Modelling)
# SPDX-License-Identifier: AGPL-3.0-or-later

import pandas as pd

# Positional CSV columns (as in the Excel SUMPRODUCT): A=nrg_bal, B=SIEC, C=country
COL_NRG, COL_SIEC, COL_GEO = 0, 1, 2
YEAR_COL = 11                    # L = 2023
YEAR_COL_OVERRIDE = {"UK": 7}    # H = 2019
EXCEL_LAST_ROW = 116000          # Excel reads CSV rows 2:116000

ELEC = ["GEP_MAPCHP", "GEP_APCHP"]   # CHP electricity
HEAT = ["GHP_MAPCHP", "GHP_APCHP"]   # CHP heat
FUELS = ["Solids", "NatGas", "Oil", "Biomass"]
MANUAL_OVERRIDES = {("DE", "Solids"): 0.5}   # sec2prim!C4 "changed manually"

# Eurostat products (SIEC) that make up each fuel (Mapping sheet); other products are ignored
FUEL_PRODUCTS = {
    "Solids": [
        "Solid fossil fuels",
        "Manufactured gases",
        "Peat and peat products",
        "Oil shale and oil sands",
    ],
    "NatGas": [
        "Natural gas",
    ],
    "Oil": [
        "Oil and petroleum products (excluding biofuel portion)",
    ],
    "Biomass": [
        "Primary solid biofuels",
        "Charcoal",
        "Pure biogasoline",
        "Blended biogasoline",
        "Pure biodiesels",
        "Blended biodiesels",
        "Pure bio jet kerosene",
        "Blended bio jet kerosene",
        "Other liquid biofuels",
        "Biogases",
        "Renewable municipal waste",
        "Non-renewable waste",
    ],
}
# Inverted lookup: product -> fuel
PRODUCT_TO_FUEL = {product: fuel for fuel, products in FUEL_PRODUCTS.items() for product in products}


def compute_sec2prim(csv_path, countries):
    raw = pd.read_csv(csv_path, header=None, dtype=str, keep_default_na=False,
                      skiprows=1, nrows=EXCEL_LAST_ROW - 1)

    df = pd.DataFrame({
        "ind": raw[COL_NRG].str.upper(),       # Excel "=" is case-insensitive
        "country": raw[COL_GEO].str.upper(),
        "fuel": raw[COL_SIEC].str.upper().map({k.upper(): v for k, v in PRODUCT_TO_FUEL.items()}),
    })
    # Year column depends on the country (UK uses 2019)
    df["value"] = raw[YEAR_COL]
    for ctry, col in YEAR_COL_OVERRIDE.items():
        df.loc[df["country"] == ctry, "value"] = raw[col]

    df = df[df["ind"].isin(ELEC + HEAT) & df["country"].isin(countries) & df["fuel"].notna()]
    df["value"] = pd.to_numeric(df["value"].replace("", "0"), errors="coerce")
    if df["value"].isna().any():
        bad = df.loc[df["value"].isna(), ["ind", "country"]].drop_duplicates().values.tolist()
        raise ValueError(f"Non-numeric values (Excel: #VALUE!) for {bad}")

    tot = (df.assign(kind=df["ind"].map(lambda i: "elec" if i in ELEC else "heat"))
             .pivot_table(index=["kind", "country"], columns="fuel", values="value", aggfunc="sum")
             .reindex(pd.MultiIndex.from_product([["elec", "heat"], countries]), columns=FUELS)
             .fillna(0.0))
    elec, heat = tot.loc["elec"], tot.loc["heat"]

    s2p = heat / elec.where(elec != 0)
    for (ctry, fuel), v in MANUAL_OVERRIDES.items():
        if ctry in s2p.index:
            s2p.loc[ctry, fuel] = v
    s2p.loc["All"] = elec.sum() / heat.sum()   # inverted ratio, kept as in Excel
    s2p.index.name = "country"
    # Long format: nr, prim, value (empty value where Excel gives "")
    return (s2p.reset_index()
               .melt(id_vars="country", var_name="comm", value_name="value")
               .rename(columns={"country": "nr"}))


if __name__ == "__main__":
    if "snakemake" in globals():
        sec2prim = compute_sec2prim(snakemake.input.balances, 
                                    snakemake.params.countries)
        sec2prim.to_csv(snakemake.output.sec2prim_hist, 
                        index=False, 
                        float_format="%.2f")
    else:
        import sys
        print(compute_sec2prim(sys.argv[1], sys.argv[2].split(",")))
