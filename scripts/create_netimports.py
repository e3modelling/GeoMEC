# GeoMEC © 2025 by WSP Hellas (formerly E3Modelling)
# SPDX-License-Identifier: AGPL-3.0-or-later
"""
netimports_exog_MW.csv of a study case: the net imports of its countries, taken from the file of
the whole of Europe (netimports_europe_<year>.csv).
"""
import pandas as pd

# model code -> ENTSO-E code where they differ
ENTSOE_CODES = {"UK": "GB", "EL": "GR"}


def filter_net_imports(net_imports, countries):
    # Connections whose target (the importing bidding zone) is in one of the countries.
    target_country = net_imports["target"].str.split("_", n=1).str[0]
    for country in countries:
        if not (target_country == country).any():
            print(f"WARNING: no cross-border flows for {country} in the ENTSO-E data.")
    return net_imports[target_country.isin(countries)]


if __name__ == "__main__":
    # YAML reads an unquoted NO (Norway) as False
    countries = ["NO" if c is False else str(c).strip() for c in snakemake.params.countries]
    countries = [ENTSOE_CODES.get(c, c) for c in countries]
    net_imports = filter_net_imports(pd.read_csv(snakemake.input.europe), countries)
    if net_imports.empty:
        raise ValueError(f"No cross-border flows for {countries} in {snakemake.input.europe}.")
    net_imports.to_csv(snakemake.output.netimports, index=False)
