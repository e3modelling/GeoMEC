# GeoMEC © 2025 by WSP Hellas (formerly E3Modelling)
# SPDX-License-Identifier: AGPL-3.0-or-later

import pandas as pd

countries = snakemake.params.countries
region_columns = snakemake.params.region_columns
codes = tuple([countries] if isinstance(countries, str) else countries)

for name, input_file in snakemake.input.items():
    output_file = snakemake.output[name]

    df = pd.read_csv(input_file, dtype=str, keep_default_na=False)

    columns = [col for col in region_columns if col in df.columns]
    if not columns:
        raise ValueError(f'{input_file} has none of the columns {region_columns}')

    # Keep a row only if every region column belongs to the study case
    mask = pd.Series(True, index=df.index)
    for col in columns:
        mask &= df[col].str.startswith(codes)

    filtered = df[mask]

    if filtered.empty:
        raise ValueError(f'No rows left in {input_file} for {codes}')

    filtered.to_csv(output_file, index=False)