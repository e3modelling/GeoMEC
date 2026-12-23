# GeoMEC © 2025 by WSP Hellas (formerly E3Modelling)
# SPDX-License-Identifier: AGPL-3.0-or-later

import pandas as pd

REQUIRED_COLUMNS = ["scenario", "tplabel", "r", "t", "value"]


def filter_co2_prices(input_file, output_file, scenario):
    df = pd.read_excel(input_file, engine="openpyxl")

    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"{input_file} is missing columns: {missing}")

    df["scenario"] = df["scenario"].astype(str).str.strip()

    df_scen = df[df["scenario"] == scenario]
    if df_scen.empty:
        available = sorted(df["scenario"].unique())
        raise ValueError(
            f"Scenario '{scenario}' not found in {input_file}. "
            f"Available scenarios: {available}"
        )

    df_scen = (
        df_scen.drop(columns="scenario")
        .sort_values(["tplabel", "r", "t"])
        .reset_index(drop=True)
    )
    df_scen["t"] = df_scen["t"].astype(int)

    df_scen.to_csv(output_file, index=False)


if __name__ == "__main__":
    filter_co2_prices(
        input_file=snakemake.input.co2_prices,
        output_file=snakemake.output.pco2pol,
        scenario=snakemake.wildcards.scenario,
    )
