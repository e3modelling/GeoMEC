# GeoMEC © 2025 by WSP Hellas (formerly E3Modelling)
# SPDX-License-Identifier: AGPL-3.0-or-later
"""
CapacityHist_RES.csv: installed on-grid capacity (GW) of solar PV, onshore and offshore wind per
country and year, from the IRENA capacity statistics (downloaded csv: country, technology,
grid connection, year, MW).
"""
import csv
import re
import unicodedata

import pandas as pd

FIRST_YEAR = 2000
GRID = "OnGrid"
TECHNOLOGIES = {
    "Solar photovoltaic": "Sol_PV",
    "Onshore wind energy": "Wind_On",
    "Offshore wind energy": "Wind_Off",
}
# IRENA country name -> model code (NUTS)
COUNTRIES = {
    "Albania": "AL", "Austria": "AT", "Belgium": "BE", "Bosnia and Herzegovina": "BA", "Bosnia Herzg": "BA",
    "Bulgaria": "BG", "Croatia": "HR", "Cyprus": "CY", "Czechia": "CZ", "Denmark": "DK", "Estonia": "EE",
    "Finland": "FI", "France": "FR", "Georgia": "GE", "Germany": "DE", "Greece": "EL", "Hungary": "HU",
    "Iceland": "IS", "Ireland": "IE", "Italy": "IT", "Kosovo": "XK", "Latvia": "LV", "Lithuania": "LT",
    "Luxembourg": "LU", "Malta": "MT", "Moldova": "MD", "Moldova Rep": "MD", "Montenegro": "ME",
    "Netherlands": "NL", "North Macedonia": "MK", "Norway": "NO", "Poland": "PL", "Portugal": "PT",
    "Romania": "RO", "Serbia": "RS", "Slovakia": "SK", "Slovenia": "SI", "Spain": "ES", "Sweden": "SE",
    "Switzerland": "CH", "Türkiye": "TR", "UK": "UK", "Ukraine": "UA", "United Kingdom": "UK",
}
COLUMNS = ["Country/area", "Technology", "Grid connection", "Country", "Tech", "Year",
           "Electricity capacity statistics"]


def name_key(name):
    # Lower case, without accents and punctuation: "Bosnia Herzg." -> "bosnia herzg".
    text = unicodedata.normalize("NFKD", str(name)).lower()
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[^\w]+", " ", text).strip()


def read_rows(path):
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            with open(path, encoding=encoding, newline="") as file:
                return list(csv.reader(file))
        except UnicodeDecodeError:
            continue


def read_irena(path):
    # On-grid capacity (GW) of the model countries: one row per country, technology and year of the file.
    codes = {name_key(name): code for name, code in COUNTRIES.items()}
    rows = []
    for row in read_rows(path):
        if len(row) < 5:
            continue
        country, technology, grid, year, value = (cell.strip() for cell in row[:5])
        if technology not in TECHNOLOGIES or grid != GRID or name_key(country) not in codes or not year.isdigit():
            continue
        try:
            capacity = float(value.replace(",", "")) / 1000
        except ValueError:      # "-", ":" or empty: no capacity
            capacity = 0.0
        rows.append((country, technology, codes[name_key(country)], int(year), capacity))
    if not rows:
        raise ValueError(f"No {GRID} solar/wind rows in {path}: it needs the columns country, technology, "
                         f"grid connection, year, MW.")
    return pd.DataFrame(rows, columns=["area", "technology", "code", "year", "capacity"])


def create_capacity_hist(path):
    data = read_irena(path)
    years = range(FIRST_YEAR, data["year"].max() + 1)
    missing = sorted(set(years) - set(data["year"]))
    if missing:
        raise ValueError(f"Years {missing} are not in {path}: download it from IRENA again with all the years.")
    missing = [t for t in TECHNOLOGIES if t not in set(data["technology"])]
    if missing:
        raise ValueError(f"{missing} not in {path}: download it from IRENA again with these technologies.")
    capacity = data.groupby(["code", "technology", "year"])["capacity"].sum()
    names = data.drop_duplicates("code").sort_values("area")
    rows = [(area, technology, GRID, code, tech, year, round(capacity.get((code, technology, year), 0.0), 6))
            for area, code in zip(names["area"], names["code"])
            for technology, tech in TECHNOLOGIES.items() for year in years]
    return pd.DataFrame(rows, columns=COLUMNS)


if __name__ == "__main__":
    capacity_hist = create_capacity_hist(snakemake.input.irena)
    capacity_hist.to_csv(snakemake.output.capacity_hist, index=False, float_format="%.10g")
    print(f"CapacityHist_RES: {capacity_hist['Country'].nunique()} countries, "
          f"{capacity_hist['Year'].min()}-{capacity_hist['Year'].max()}")
