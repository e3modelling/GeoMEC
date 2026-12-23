# GeoMEC © 2025 by WSP Hellas (formerly E3Modelling)
# SPDX-License-Identifier: AGPL-3.0-or-later

import pandas as pd

FUELS = ["Solids", "NatGas", "Oil", "Biomass"]

CHP_FLOWS = {
    "GEP_MAPCHP": "output",       # Gross electricity production - main activity CHP
    "GEP_APCHP": "output",        # Gross electricity production - autoproducer CHP
    "GHP_MAPCHP": "output",       # Gross heat production - main activity CHP
    "GHP_APCHP": "output",        # Gross heat production - autoproducer CHP
    "TI_EHG_MAPCHP_E": "input",   # Transformation input - main activity CHP
    "TI_EHG_APCHP_E": "input",    # Transformation input - autoproducer CHP
}

FUEL_MAPPING = {
    "Solid fossil fuels": "Solids",
    "Manufactured gases": "Solids",
    "Peat and peat products": "Solids",
    "Oil shale and oil sands": "Solids",

    "Natural gas": "NatGas",

    "Oil and petroleum products (excluding biofuel portion)": "Oil",

    "Primary solid biofuels": "Biomass",
    "Charcoal": "Biomass",
    "Pure biogasoline": "Biomass",
    "Blended biogasoline": "Biomass",
    "Pure biodiesels": "Biomass",
    "Blended biodiesels": "Biomass",
    "Pure bio jet kerosene": "Biomass",
    "Blended bio jet kerosene": "Biomass",
    "Other liquid biofuels": "Biomass",
    "Biogases": "Biomass",
    "Renewable municipal waste": "Biomass",
    "Non-renewable waste": "Biomass",
}


def read_balance(path, year):
    """Read the Eurostat CSV and keep balance, fuel, country and the value of
    the chosen year (2019 for the UK)."""
    raw = pd.read_csv(path, sep=None, engine="python", dtype=str)

    data = raw.iloc[:, [0, 1, 2]].copy()
    data.columns = ["balance", "eurostat_fuel", "country"]
    for col in ["balance", "eurostat_fuel", "country"]:
        data[col] = data[col].str.strip()

    data["value"] = raw[str(year)]

    # UK: no data after 2019, so always use 2019
    is_uk = data["country"] == "UK"
    data.loc[is_uk, "value"] = raw.loc[is_uk, "2019"]

    data["value"] = pd.to_numeric(data["value"], errors="coerce").fillna(0)
    return data


def calculate_chp_efficiency(data, countries):
    """Return a table with the CHP efficiency for every country and fuel."""
    data = data.assign(
        flow=data["balance"].map(CHP_FLOWS),
        fuel=data["eurostat_fuel"].map(FUEL_MAPPING),
    )

    # Keep only CHP rows with a known fuel, for the selected countries
    chp = data.dropna(subset=["flow", "fuel"])
    chp = chp[chp["country"].isin(countries)]

    # One row per (country, fuel), with an 'output' and an 'input' column
    all_combinations = pd.MultiIndex.from_product([countries, FUELS], names=["country", "fuel"])
    totals = (
        chp.groupby(["country", "fuel", "flow"])["value"].sum()
        .unstack("flow")
        .reindex(index=all_combinations, columns=["output", "input"])
        .fillna(0)
    )

    # Efficiency = output / input (left empty when there is no input, like #DIV/0! in Excel)
    fuel_input = totals["input"].where(totals["input"] > 0)
    totals["value"] = totals["output"] / fuel_input

    output = totals["value"].reset_index()
    output_new_cols = output.rename(columns={
        'country':'nr',
        'fuel':'comm',
    })

    return output_new_cols


if __name__ == "__main__":
    if "snakemake" in globals():
        input_file = snakemake.input.balances
        output_file = snakemake.output.chp_eff
        countries = snakemake.params.countries
        year = snakemake.params.base_year

    balance = read_balance(input_file, year)
    efficiency = calculate_chp_efficiency(balance, countries)
    efficiency.to_csv(output_file, index=False)

    print(f"Saved {output_file}")
    print(efficiency.to_string(index=False))