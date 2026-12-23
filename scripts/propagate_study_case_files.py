# GeoMEC © 2025 by WSP Hellas (formerly E3Modelling)
# SPDX-License-Identifier: AGPL-3.0-or-later 


import os
import shutil
import re

import pandas as pd

FILTER_COLUMNS = {
    'CapacityHist_RES.csv': ['Country'],
    'CO2emissions.csv': ['r'],
    'elec_FinalEnergy_annualHist.csv': ['r'],
    'max_potential.csv': ['r'],
    'max_resource.csv': ['r'],
    'nuts2_distances_long.csv': ['NUTS_ID_from', 'NUTS_ID_to'],
    'offshore_elec_lines.csv': ['idlines'],
}


def read_header_line(path):
    """Return the first line of the file exactly as written."""
    with open(path, encoding='utf-8-sig') as f:
        return f.readline()


def get_separator(header_line):
    """Return the separator used in the header line (',' ';' or tab)."""
    return max([',', ';', '\t'], key=header_line.count)


def filter_csv(source, target, columns, countries):
    """Save to `target` only the rows of `source` linked to `countries`."""
    file_name = os.path.basename(source)
    header_line = read_header_line(source)
    sep = get_separator(header_line)

    df = pd.read_csv(source, sep=sep, dtype=str, keep_default_na=False,
                     encoding='utf-8-sig')

    # Columns are looked up by NAME, never by position
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise ValueError(
            f'{file_name}: column(s) {missing} not found. '
            f'Columns in the file: {list(df.columns)}'
        )

    pattern = '|'.join(re.escape(c) for c in countries)

    keep = pd.Series(False, index=df.index)
    for col in columns:
        keep |= df[col].str.strip().str.upper().str.contains(pattern, regex=True)
        

    # Write the original header line unchanged, then the kept rows
    with open(target, 'w', encoding='utf-8', newline='') as f:

        f.write(header_line)
        df[keep].to_csv(f, sep=sep, index=False, header=False, lineterminator='\n')

    print(f'Filtered {file_name}: {keep.sum()} of {len(df)} rows kept')
    if keep.sum() == 0:
        print(f'WARNING: {file_name} is empty after filtering. '
              f'Check that {columns} contain country codes like {countries[0]}.')


if __name__ == '__main__': 

    countries = tuple(str(c).strip().upper() for c in snakemake.params.countries)
    print(f'Countries: {countries}')

    # Each output path, found by its file NAME (not by order)
    target_by_name = {os.path.basename(p): p for p in snakemake.output}

    for source in snakemake.input:
        name = os.path.basename(source)
        target = target_by_name[name]
        os.makedirs(os.path.dirname(target), exist_ok=True)

        if name in FILTER_COLUMNS:
            filter_csv(source, target, FILTER_COLUMNS[name], countries)
        else:
            shutil.copy2(source, target)
            print(f'Copied {name}')