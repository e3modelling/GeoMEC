# GeoMEC © 2025 by WSP Hellas (formerly E3Modelling)
# SPDX-License-Identifier: AGPL-3.0-or-later

from pathlib import Path

import pandas as pd
from _utils import adapt_scenario_names

BIOMASS_FUELS = ["Biomass", "Gas_Bio", "Biofuel"]
CONSUMPTION_TYPE = "Use"
POWER_SECTORS = ["Power", "CHP"]
NON_DEMAND_SECTORS = ["Resources", "Trade"]  


def load_balance(path):
    """Read the energy balance and clean the column names."""
    df = pd.read_csv(path)
    df.columns = df.columns.str.strip()  # header contains 'Value ' with a trailing space
    return df


def _normalise(values):
    """Lower-case and drop spaces, underscores and hyphens for robust matching."""
    return (
        pd.Series(values)
        .astype(str)
        .str.lower()
        .str.replace(r"[\s_\-]", "", regex=True)
    )


def scenario_mask(df, scenario):
    """Boolean mask of rows whose scenario or model version contains `scenario`.

    Raises if nothing matches or if the substring matches more than one scenario.
    """
    key = _normalise([scenario]).iloc[0]
    mask = pd.Series(False, index=df.index)
    for col in ("PathwayScenario", "Model Version"):
        mask |= _normalise(df[col]).set_axis(df.index).str.contains(key, regex=False)

    matched = df.loc[mask, "PathwayScenario"].unique()
    if len(matched) == 0:
        raise ValueError(f"No scenario contains '{scenario}'")
    if len(matched) > 1:
        raise ValueError(f"'{scenario}' is ambiguous, it matches: {list(matched)}")
    return mask


def biomass_power_share(df, scenario):
    """Return a DataFrame (nr, t, value) with the Power+CHP share of biomass use."""
    bio = df[
        scenario_mask(df, scenario)
        & (df["Type"] == CONSUMPTION_TYPE)
        & df["Fuel"].isin(BIOMASS_FUELS)
        & ~df["Sector"].isin(NON_DEMAND_SECTORS)
    ].copy()
    if bio.empty:
        raise ValueError(f"No biomass consumption found for scenario '{scenario}'")

    bio["Value"] = bio["Value"].abs()  # consumption is stored as negative values

    total = bio.groupby(["Region", "Year"])["Value"].sum()
    power = (
        bio[bio["Sector"].isin(POWER_SECTORS)]
        .groupby(["Region", "Year"])["Value"]
        .sum()
    )

    share = (
        power.reindex(total.index, fill_value=0.0)
        .div(total)
        .rename("value")
        .reset_index()
        .rename(columns={"Region": "nr", "Year": "t"})
        .sort_values(["nr", "t"])
        .reset_index(drop=True)
    )
    return share


def main(input_path, output_path, scenario):
    df = load_balance(input_path)
    share = biomass_power_share(df, scenario)
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    share.to_csv(output_path, index=False)


if __name__ == "__main__":

    gen_mod_balances = snakemake.input.gen_mod_balances
    output_path = snakemake.output.biomass_shares

    input_scenario = snakemake.wildcards.scenario
    scenario = adapt_scenario_names(input_scenario)

    main(input_path=gen_mod_balances,
         output_path=output_path,
         scenario=scenario)
