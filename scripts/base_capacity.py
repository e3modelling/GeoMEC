# GeoMEC © 2025 by WSP Hellas (formerly E3Modelling)
# SPDX-License-Identifier: AGPL-3.0-or-later

from pathlib import Path
import re
import struct
import unicodedata
import warnings
import zipfile

import numpy as np
import pandas as pd
import geopandas as gpd
import openpyxl
from openpyxl.utils.cell import coordinate_to_tuple

import feedback
from _utils import clean_cols, clean_nuts2, filter_df_by_country, filter_df_by_nuts2


def region_table(nuts2_polys):
    # NUTS2 | NUTS0 of the model NUTS2
    output = pd.DataFrame({"NUTS2": nuts2_polys["NUTS_ID"].to_numpy(), "NUTS0": nuts2_polys["NUTS0"].to_numpy()})
    return output

def norm_token(text):
    # text in upper case, without accents and with single spaces
    text = unicodedata.normalize("NFKD", str(text or "").strip())
    text = "".join(char for char in text if not unicodedata.combining(char))
    output = re.sub(r"\s+", " ", text.upper()).strip()
    return output

def norm_label(label):
    # label in lower case with single spaces
    output = re.sub(r"\s+", " ", str(label if label is not None else "")).strip().lower()
    return output

def safe_float(value):
    # the value as a float (a text like "4,500" too); None if it is not a number
    try:
        return float(value)
    except (TypeError, ValueError):
        pass
    try:
        return float(str(value).strip().replace(",", ""))
    except ValueError:
        return None

def to_iso2(country, names, aliases):
    # NUTS0 code of a country label: a 2-letter code (aliases: GR -> EL, GB -> UK) or a country name in any case, with
    # accents, a trailing * (Kosovo*) or a note in brackets; None if it is not a country of names (EU aggregates, ...)
    if country is None or pd.isna(country):
        return None
    name = re.sub(r"[\*†‡]+$", "", re.sub(r"\s*\(.*\)\s*$", "", str(country).strip())).strip()
    if not name:
        return None
    token = norm_token(name)
    if re.fullmatch(r"[A-Z]{2}", token):
        return aliases.get(token, token)
    return names.get(token)

def to_nuts0(labels, names, aliases):
    # NUTS0 code of every country label of a Series (see to_iso2)
    output = pd.Series([to_iso2(label, names, aliases) for label in labels], index=labels.index, dtype=object)
    return output

def to_output(df, year):
    # NUTS2 | units | MW  ->  units | v | r | value (GW), summed per unit and region
    if df.empty:
        output = pd.DataFrame(columns=["units", "v", "r", "value"])
        return output
    out = pd.DataFrame({
        "units": df["units"].to_numpy(),
        "v": int(year),
        "r": df["NUTS2"].to_numpy(),
        "value": df["MW"].to_numpy(dtype=float) / 1000.0,
    })
    output = out.groupby(["units", "v", "r"], as_index=False)["value"].sum()
    return output


def read_eurostat_sheet(ws):
    # One sheet of a Eurostat extract: from row 5 one dimension per row (name in column A, value in column C) down to an
    # empty row, then the TIME row (a year in every second column from B), the GEO (Labels) row and one row per country
    # down to the next empty row; ':' = not available.
    # Returns label | year | MW | siec | operator (operator: None in extracts without an Operator/Trader dimension)
    rows = list(ws.iter_rows(values_only=True))
    end = 4
    while rows[end][0] is not None:
        end += 1
    dims = {row[0]: row[2] for row in rows[4:end]}
    years = {col: int(value) for col, value in enumerate(rows[end + 1]) if col > 0 and value not in (None, "")}

    records = []
    for row in rows[end + 3:]:
        if row[0] is None:
            break
        records += [(row[0], year, row[col]) for col, year in years.items()]
    table = pd.DataFrame(records, columns=["label", "year", "MW"])
    table["MW"] = pd.to_numeric(table["MW"].where(table["MW"] != ":"))
    table["siec"] = dims["Standard international energy product classification (SIEC)"]
    table["operator"] = dims.get("Operator/Trader")
    return table

def read_eurostat_extract(xlsx, other_sheets, names, aliases):
    # all the sheets of a Eurostat extract but other_sheets (Summary, own sheets): NUTS0 | year | MW | siec | operator
    wb = openpyxl.load_workbook(xlsx, data_only=True)
    table = pd.concat([read_eurostat_sheet(wb[name]) for name in wb.sheetnames if name not in other_sheets],
                      ignore_index=True)
    table["NUTS0"] = to_nuts0(table["label"], names, aliases)
    output = table.dropna(subset=["NUTS0"]).drop(columns="label").reset_index(drop=True)
    return output

def eurostat_values(table, products, operator=None):
    # NUTS0 | year | MW of the SIEC products, summed over the products (and of one operator, in an extract with an
    # Operator/Trader dimension); values not available are dropped
    rows = table.loc[table["siec"].isin(products)]
    if operator is not None:
        rows = rows.loc[rows["operator"] == operator]
    output = rows.dropna(subset=["MW"]).groupby(["NUTS0", "year"], as_index=False)["MW"].sum()
    return output

def nearest_year(years, year):
    # year -> year + 1 -> year - 1 -> year - 2 -> ... (None if none of them is in years)
    for candidate in [year, year + 1] + list(range(year - 1, 1999, -1)):
        if candidate in years:
            return candidate
    return None

def value_in_year(values, year):
    # NUTS0 -> MW of the year
    output = values.loc[values["year"] == year].groupby("NUTS0")["MW"].sum()
    return output

def value_latest_year(values, year):
    # NUTS0 -> MW of the latest year with a value, up to the year
    values = values.loc[values["year"] <= year]
    latest = values.loc[values["year"] == values.groupby("NUTS0")["year"].transform("max")]
    output = latest.groupby("NUTS0")["MW"].sum()
    return output

def value_nearest_year(values, year):
    # NUTS0 -> MW of the nearest year with a value: year -> year + 1 -> year - 1 -> year - 2 -> ...
    totals = {}
    for nuts0, country_values in values.groupby("NUTS0"):
        best_year = nearest_year(set(country_values["year"]), year)
        if best_year is not None:
            totals[nuts0] = float(country_values.loc[country_values["year"] == best_year, "MW"].sum())
    output = pd.Series(totals, dtype=float)
    return output

def eurostat_unit_totals(table, unit_products, year):
    # NUTS0 | units | MW: Eurostat capacity of the year, one SIEC product per unit
    frames = []
    for unit, product in unit_products.items():
        mw = value_in_year(eurostat_values(table, [product]), year)
        frames.append(pd.DataFrame({"NUTS0": mw.index, "units": unit, "MW": mw.to_numpy()}))
    output = pd.concat(frames, ignore_index=True)
    return output

def set_national_totals(totals, capacity_gw, nuts0):
    # national capacities in GW (e.g. the UK, which Eurostat does not report) replace the totals of the country and units
    manual = pd.DataFrame({"NUTS0": nuts0, "units": list(capacity_gw), "MW": [gw * 1000 for gw in capacity_gw.values()]})
    replaced = (totals["NUTS0"] == nuts0) & totals["units"].isin(manual["units"])
    output = pd.concat([totals.loc[~replaced], manual], ignore_index=True)
    return output

def eurostat_hydro_totals(table, products, year, ror_fixed_mw, pure_as_ror):
    # NUTS0 | units | MW: ROR = run-of-river, Lakes = pure hydro - run-of-river (>= 0), Pump = mixed + pumped.
    # Countries whose Eurostat run-of-river is not usable: ror_fixed_mw = {NUTS0: MW of ROR}, pure_as_ror = (NUTS0, ...)
    # whose pure hydro is all ROR (Lakes = 0)
    by_product = pd.DataFrame({
        name: value_in_year(eurostat_values(table, [product]), year) for name, product in products.items()
    }).fillna(0.0)
    ror = by_product["ror"].copy()
    for nuts0, mw in ror_fixed_mw.items():
        ror.loc[ror.index == nuts0] = float(mw)
    for nuts0 in pure_as_ror:
        ror.loc[ror.index == nuts0] = by_product.loc[by_product.index == nuts0, "pure"]
    lakes = (by_product["pure"] - ror).clip(lower=0.0)
    pump = by_product["mixed"] + by_product["pumped"]
    totals = pd.DataFrame({"ROR": ror, "Lakes": lakes, "Pump": pump}).rename_axis("NUTS0").reset_index()
    output = totals.melt(id_vars="NUTS0", var_name="units", value_name="MW")
    return output

def eurostat_nuclear_totals(table, plus, minus, year):
    # NUTS0 -> MW of the year: (SIEC, operator) plus minus the (SIEC, operator) of minus, >= 0; 0 = no total
    total = value_in_year(eurostat_values(table, [plus[0]], plus[1]), year)
    for product, operator in minus:
        total = total - value_in_year(eurostat_values(table, [product], operator), year).reindex(total.index).fillna(0.0)
    total = total.clip(lower=0.0)
    output = total.loc[total > 0]
    return output

def eurostat_bio_totals(table, products, year_rule, year):
    # NUTS0 -> MW of one bio fuel: the products summed, in the nearest year ("nearest": year -> year + 1 -> year - 1
    # -> ...) or the latest year up to the year ("latest")
    values = eurostat_values(table, products)
    if year_rule == "nearest":
        output = value_nearest_year(values, year)
        return output
    output = value_latest_year(values, year)
    return output

def read_nrg_bal_sheet(xlsx, sheet):
    # One country sheet of a Eurostat energy balance (nrg_bal_c): dimensions from row 5 down to an empty row, then the
    # TIME row (a year in every column from C), the label row and one row per balance item (column A) and product
    # (column B) down to the next empty row; ':' = not available. Returns nrg_bal | siec | year | GWh
    wb = openpyxl.load_workbook(xlsx, data_only=True)
    rows = list(wb[sheet].iter_rows(values_only=True))
    end = 4
    while rows[end][0] is not None:
        end += 1
    years = {col: int(value) for col, value in enumerate(rows[end + 1]) if col > 1}

    records = []
    for row in rows[end + 3:]:
        if row[0] is None:
            break
        records += [(row[0], row[1], year, row[col]) for col, year in years.items()]
    balance = pd.DataFrame(records, columns=["nrg_bal", "siec", "year", "GWh"])
    balance["GWh"] = pd.to_numeric(balance["GWh"].where(balance["GWh"] != ":"))
    return balance

def nrg_bal_chp_pp_split(balance, products, year, total_item, elec_only_items, chp_items):
    # (share CHP, share electricity-only) of the gross electricity production of the products, in the nearest year with
    # a production > 0 (year -> year + 1 -> year - 1 -> ...); None if no year has one
    rows = balance.loc[balance["siec"].isin(products)]
    total = rows.loc[rows["nrg_bal"] == total_item].groupby("year")["GWh"].sum()
    best_year = nearest_year(set(total.index[total > 0]), year)
    if best_year is None:
        return None
    in_year = rows.loc[rows["year"] == best_year]
    chp = in_year.loc[in_year["nrg_bal"].isin(chp_items), "GWh"].sum()
    elec_only = in_year.loc[in_year["nrg_bal"].isin(elec_only_items), "GWh"].sum()
    output = (chp / total[best_year], elec_only / total[best_year])
    return output

def read_idees_file(xlsx, sheets, year):
    # sheet -> row number -> (label of column A, value of the year) of a JRC-IDEES file; the years are in row 1
    wb = openpyxl.load_workbook(xlsx, data_only=True, read_only=True)
    output = {}
    for sheet in sheets:
        rows = list(wb[sheet].iter_rows(values_only=True))
        col = list(rows[0]).index(year)
        output[sheet] = {number: (row[0], row[col] if len(row) > col else None) for number, row in enumerate(rows, start=1)}
    wb.close()
    return output

def idees_value(idees, cc, sheet, rows):
    # sum of the values of the given rows of one sheet of one country
    output = sum(idees[cc][sheet][number][1] for number in rows)
    return output

def idees_totals(idees, sheet, rows):
    # NUTS0 -> MW: sum of the given rows of one sheet
    output = pd.Series({cc: idees_value(idees, cc, sheet, rows) for cc in idees}, dtype=float)
    return output

def idees_gas_totals(idees, sheet_by_set, rows_by_tech):
    # NUTS0 | Technology | Set | MW: one sheet per Set, rows summed per technology
    rows = [
        {"NUTS0": cc, "Technology": tech, "Set": setv, "MW": idees_value(idees, cc, sheet, tech_rows)}
        for cc in idees for setv, sheet in sheet_by_set.items() for tech, tech_rows in rows_by_tech.items()
    ]
    output = pd.DataFrame(rows, columns=["NUTS0", "Technology", "Set", "MW"])
    return output

def idees_chp_pp_split(idees, chp_sheet, pp_sheet, rows):
    # NUTS0 -> (share CHP, share electricity-only) of the net capacity of one fuel; countries with 0 in both are left out
    split = {}
    for cc in idees:
        chp = idees_value(idees, cc, chp_sheet, rows)
        elec_only = idees_value(idees, cc, pp_sheet, rows)
        if chp + elec_only > 0:
            split[cc] = (chp / (chp + elec_only), elec_only / (chp + elec_only))
    return split

def idees_country_files(idees_dir, idees_file):
    # (country, PowerGen file) of every country folder of idees_dir; folders that are not a country code (EU27) and
    # countries without the file are skipped
    files = []
    for folder in sorted(path for path in idees_dir.iterdir() if path.is_dir()):
        cc = folder.name.strip().upper()
        xlsx = folder / idees_file.format(cc=cc)
        if re.fullmatch(r"[A-Z]{2}", cc) and xlsx.exists():
            files.append((cc, xlsx))
    return files

def bio_chp_pp_splits(idees, chp_sheet, pp_sheet, idees_rows, nrg_bal, products, year, total_item, elec_only_items,
                      chp_items):
    # NUTS0 -> (share CHP, share electricity-only) of one bio fuel: IDEES (EU27) and the energy balances (UK, NO)
    splits = idees_chp_pp_split(idees, chp_sheet, pp_sheet, idees_rows)
    for cc, balance in nrg_bal.items():
        split = nrg_bal_chp_pp_split(balance, products, year, total_item, elec_only_items, chp_items)
        if split is not None:
            splits[cc] = split
    return splits

def idees_dh_heat(idees, cc, sheet, first_row, last_row):
    # label (lower case, single spaces) -> heat production (GWh) of the rows first_row ... last_row of the DistHeat sheet
    output = {norm_label(idees[cc][sheet][number][0]): idees[cc][sheet][number][1] for number in range(first_row, last_row + 1)}
    return output

def idees_pv_hours(idees, cc, sheet, rows):
    # full-load hours of solar PV = rate of use of its gross capacity x 8760 (None if the rate is 0)
    rate = idees_value(idees, cc, sheet, rows)
    output = rate * 8760.0 if rate else None
    return output

def read_battery_totals(xlsx, sheet, status_col, country_col, power_col, status, names, aliases):
    # NUTS0 -> MW of the projects of the battery list with the given status
    projects = clean_cols(pd.read_excel(xlsx, sheet_name=sheet))
    projects = projects.loc[projects[status_col].map(norm_token) == norm_token(status)]
    nuts0 = to_nuts0(projects[country_col], names, aliases)
    output = (pd.to_numeric(projects[power_col], errors="coerce") * 1000.0).groupby(nuts0).sum()
    return output

def read_capacity_factor_hours(ws, year, names, aliases):
    # NUTS0 -> full-load hours (= annual capacity factor x 8760) of a sheet with the columns n0 (country), value and
    # v (year), e.g. sol_an_cap_fac of mapping_DH
    rows = list(ws.iter_rows(values_only=True))
    head = [str(cell).strip().lower() if cell is not None else "" for cell in rows[0]]
    i_cc, i_val = head.index("n0"), head.index("value")
    i_v = head.index("v") if "v" in head else None
    output = {}
    for row in rows[1:]:
        cf = safe_float(row[i_val]) if len(row) > i_val else None
        if row[i_cc] is None or cf is None or (i_v is not None and safe_float(row[i_v]) != float(year)):
            continue
        output[to_iso2(row[i_cc], names, aliases)] = cf * 8760.0
    return output

def read_dh_mapping(xlsx, year, names, aliases):
    # label | units | hours from row 2 of the first sheet of mapping_DH (columns A-C): IDEES DistHeat row -> DH unit and
    # operating hours. The hours are a number, or the name of a sheet of the same file with the annual capacity factor per
    # country (e.g. sol_an_cap_fac; hours = dict NUTS0 -> value x 8760), or a text with "PV" ("same as PV": the rate of
    # use of solar PV of the country in IDEES x 8760; hours = "PV"). Rows without a unit are sub-totals and are not used
    wb = openpyxl.load_workbook(xlsx, data_only=True)
    rows = []
    for label, unit, hours in wb.worksheets[0].iter_rows(min_row=2, max_col=3, values_only=True):
        if label is None or unit is None or not str(unit).strip():
            continue
        name = str(hours).strip()
        if safe_float(hours) is not None:
            hours_value = safe_float(hours)
        elif name in wb.sheetnames:
            hours_value = read_capacity_factor_hours(wb[name], year, names, aliases)
        elif "PV" in name.upper():
            hours_value = "PV"
        else:
            continue
        rows.append({"label": str(label).strip(), "units": str(unit).strip(), "hours": hours_value})
    output = pd.DataFrame(rows, columns=["label", "units", "hours"])
    return output

def dh_hours_by_unit(mapping, fuel_units, direct_units, default_hours):
    # unit -> operating hours of the units of the energy balances (fuels and direct cells) from mapping_DH: the lowest of
    # the numeric hours of the unit; a fuel unit without hours takes default_hours, a direct unit without hours is not used
    output = {}
    for unit in list(fuel_units) + list(direct_units):
        hours = sorted({float(value) for value in mapping.loc[mapping["units"] == unit, "hours"] if isinstance(value, (int, float))})
        if hours:
            output[unit] = hours[0]
        elif unit in fuel_units:
            output[unit] = default_hours
    return output

def idees_dh_capacity(idees, mapping, heat_sheet, first_row, last_row, pv_sheet, pv_rows, eu27_pv_hours):
    # NUTS0 | units | GWh | hours | MW, one row per mapped DistHeat row (a row not in IDEES is skipped): MW = heat (GWh) /
    # operating hours. Hours "PV": rate of use of solar PV of the country x 8760 (the EU27 hours if the country has no
    # rate); hours from a capacity factor sheet: the hours of the country (a country without hours: not converted)
    rows = []
    for cc in idees:
        heat = idees_dh_heat(idees, cc, heat_sheet, first_row, last_row)
        pv_hours = idees_pv_hours(idees, cc, pv_sheet, pv_rows)
        if not pv_hours:
            pv_hours = eu27_pv_hours
        for label, unit, mapped_hours in mapping[["label", "units", "hours"]].itertuples(index=False):
            if norm_label(label) not in heat:
                continue
            gwh = heat[norm_label(label)] or 0.0
            if isinstance(mapped_hours, dict):
                hours = mapped_hours.get(cc)
            elif isinstance(mapped_hours, str):
                hours = pv_hours
            else:
                hours = mapped_hours
            if not hours:
                continue
            rows.append({"NUTS0": cc, "units": unit, "GWh": gwh, "hours": hours, "MW": gwh / hours * 1000.0})
    output = pd.DataFrame(rows, columns=["NUTS0", "units", "GWh", "hours", "MW"])
    return output

def xlsb_records(data):
    # records of a part of an .xlsb file: type and size are integers written in groups of 7 bits
    pos = 0
    while pos < len(data):
        rtype = data[pos]
        pos += 1
        if rtype & 0x80:
            rtype = (rtype & 0x7F) | ((data[pos] & 0x7F) << 7)
            pos += 1
        size, shift = 0, 0
        for _ in range(4):
            byte = data[pos]
            pos += 1
            size |= (byte & 0x7F) << shift
            shift += 7
            if not byte & 0x80:
                break
        yield rtype, data[pos:pos + size]
        pos += size

def xlsb_text(data, pos):
    length = struct.unpack_from("<I", data, pos)[0]
    text = data[pos + 4: pos + 4 + 2 * length].decode("utf-16-le")
    end = pos + 4 + 2 * length
    return text, end

def xlsb_rk(raw):
    if raw & 2:  # integer of 30 bits with sign
        value = float((raw >> 2) - (1 << 30) if raw & 0x80000000 else raw >> 2)
    else:  # first 30 bits of a double
        value = struct.unpack("<d", struct.pack("<Q", (raw & 0xFFFFFFFC) << 32))[0]
    if raw & 1:
        output = value / 100
        return output
    return value

def xlsb_sheet_targets(archive):
    # relationship id -> part of the zip, from the relationships of the workbook
    rels = archive.read("xl/_rels/workbook.bin.rels").decode("utf-8")
    targets = {}
    for rel in re.findall(r"<Relationship\b[^>]*>", rels):
        rel_id, target = re.search(r'Id="([^"]+)"', rel), re.search(r'Target="([^"]+)"', rel)
        targets[rel_id.group(1)] = "xl/" + re.sub(r"^/?(xl/)?", "", target.group(1))
    return targets

def xlsb_sheet_part(archive, sheet):
    # part of the zip that holds the sheet
    targets = xlsb_sheet_targets(archive)
    part = None
    for rtype, record in xlsb_records(archive.read("xl/workbook.bin")):
        if rtype == 0x9C:  # sheet: state, id, relationship id, name
            rel_id, pos = xlsb_text(record, 8)
            if xlsb_text(record, pos)[0] == sheet:
                part = targets[rel_id]
    return part

def xlsb_shared_strings(archive):
    output = [xlsb_text(record, 1)[0] for rtype, record in xlsb_records(archive.read("xl/sharedStrings.bin")) if rtype == 0x13]
    return output

def xlsb_cell_value(rtype, record, strings):
    # value of a cell record: rk, number, formula number, shared text, or text
    if rtype == 0x02:
        output = xlsb_rk(struct.unpack_from("<I", record, 8)[0])
    elif rtype in (0x05, 0x09):
        output = struct.unpack_from("<d", record, 8)[0]
    elif rtype == 0x07:
        output = strings[struct.unpack_from("<I", record, 8)[0]]
    else:
        output = xlsb_text(record, 8)[0]
    return output

def read_xlsb_cells(path, sheet):
    # (row, column) from 0 -> number or text of every cell of an .xlsb sheet (no pyxlsb needed)
    cell_types = (0x02, 0x05, 0x06, 0x07, 0x08, 0x09)  # rk, number, text, shared text, formulas
    with zipfile.ZipFile(path) as archive:
        part = xlsb_sheet_part(archive, sheet)
        strings = xlsb_shared_strings(archive)
        cells, row = {}, -1
        for rtype, record in xlsb_records(archive.read(part)):
            if rtype == 0x00:  # row
                row = struct.unpack_from("<I", record, 0)[0]
            elif rtype in cell_types:
                col = struct.unpack_from("<I", record, 0)[0]
                cells[(row, col)] = xlsb_cell_value(rtype, record, strings)
    return cells

def read_cells(path, sheet, refs):
    # values of Excel cells (e.g. "E18") of a sheet of an .xlsb or .xlsx file
    if path.suffix == ".xlsb":
        cells = read_xlsb_cells(path, sheet)
        output = {ref: cells.get(tuple(index - 1 for index in coordinate_to_tuple(ref))) for ref in refs}
        return output
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    output = {ref: wb[sheet][ref].value for ref in refs}
    wb.close()
    return output

def heat_residual(exponent, fuel_gwh, heat_gwh, eff):
    output = sum(eff[fuel] ** exponent * fuel_gwh[fuel] for fuel in fuel_gwh) - heat_gwh
    return output

def solve_x(fuel_gwh, heat_gwh, eff):
    # x such that sum(eff_fuel ** x * fuel) = heat sold (bisection); None if there is no solution
    x_low, x_high = 0.0, 10.0
    f_low = heat_residual(x_low, fuel_gwh, heat_gwh, eff)
    if f_low * heat_residual(x_high, fuel_gwh, heat_gwh, eff) > 0:
        for x_high in (20.0, 30.0, 40.0, 50.0):
            if f_low * heat_residual(x_high, fuel_gwh, heat_gwh, eff) <= 0:
                break
        else:
            return None

    for _ in range(60):
        x_mid = 0.5 * (x_low + x_high)
        f_mid = heat_residual(x_mid, fuel_gwh, heat_gwh, eff)
        if f_low * f_mid <= 0:
            x_high = x_mid
        else:
            x_low, f_low = x_mid, f_mid
        if abs(f_mid) < 1e-9:
            break
    output = 0.5 * (x_low + x_high)
    return output

def balance_dh_capacity(cc, balance, ktoe_to_gwh, efficiencies, hours_by_unit, fuel_units):
    # DH capacity of a country from its energy balance (cells in ktoe): oil / gas / bio input and heat sold -> heat per
    # fuel (efficiency ** x, x such that the heat adds up to the heat sold; x = 1 if there is no solution) -> MW = heat /
    # operating hours; balance["direct"]: unit -> cells whose heat / operating hours gives the MW of the unit (e.g. NO
    # DH_Elec); a direct unit without operating hours in hours_by_unit is not used
    cells = balance["cells"]
    direct = balance.get("direct", {})
    refs = [ref for ref_list in list(cells.values()) + list(direct.values()) for ref in ref_list]
    vals = read_cells(balance["path"], balance["sheet"], refs)

    fuel_gwh = {fuel: abs(sum(vals[ref] for ref in cells[fuel])) * ktoe_to_gwh for fuel in fuel_units}
    heat_sold = sum(vals[ref] for ref in cells["heat_sold"]) * ktoe_to_gwh
    exponent = solve_x(fuel_gwh, heat_sold, efficiencies)
    if exponent is None:
        exponent = 1.0

    rows = []
    for fuel, unit in fuel_units.items():
        gwh = efficiencies[fuel] ** exponent * fuel_gwh[fuel]
        rows.append({"NUTS0": cc, "units": unit, "GWh": gwh, "hours": hours_by_unit[unit],
                     "MW": gwh / hours_by_unit[unit] * 1000.0})
    for unit, unit_refs in direct.items():
        if unit not in hours_by_unit:
            continue
        gwh = abs(sum(vals[ref] for ref in unit_refs)) * ktoe_to_gwh
        rows.append({"NUTS0": cc, "units": unit, "GWh": gwh, "hours": hours_by_unit[unit],
                     "MW": gwh / hours_by_unit[unit] * 1000.0})
    output = pd.DataFrame(rows, columns=["NUTS0", "units", "GWh", "hours", "MW"])
    return output

def read_nuts2_regions(shape_file, nuts2_list_file, crs):
    # NUTS_ID | NUTS0 | geometry of the polygons of the shapes that are NUTS2 of the model list
    regions = gpd.read_file(shape_file).to_crs(crs)[["NUTS_ID", "geometry"]]
    model = pd.read_csv(nuts2_list_file)["NUTS_ID"]
    regions = regions.loc[regions["NUTS_ID"].isin(model)].reset_index(drop=True)
    regions["NUTS0"] = regions["NUTS_ID"].str[:2]
    return regions

#%% FUNCTIONS: DISAGGREGATION - POWERPLANTS.CSV

def read_powerplants(csv_file, country_columns, names, aliases):
    # powerplants.csv with NUTS0 (from the first of country_columns that the file has) and MW (= Capacity); a blank
    # Fueltype, Set or Technology is "", a blank DateIn / DateOut is NaN and a blank Capacity is 0
    plants = clean_cols(pd.read_csv(csv_file, low_memory=False))
    for column in ("Fueltype", "Set", "Technology"):
        plants[column] = plants[column].fillna("").astype(str).str.strip() if column in plants.columns else ""
    if "DateOut" not in plants.columns:
        plants["DateOut"] = np.nan
    for column in ("DateIn", "DateOut"):
        plants[column] = pd.to_numeric(plants[column], errors="coerce")
    plants["MW"] = pd.to_numeric(plants["Capacity"], errors="coerce").fillna(0.0)
    country_column = next(column for column in country_columns if column in plants.columns)
    plants["NUTS0"] = to_nuts0(plants[country_column], names, aliases)
    return plants

def select_plants(pp, fuels, year):
    # plants of the given fuel types that operate in the year; blank DateIn / DateOut = operating
    fuel_plants = pp.loc[pp["Fueltype"].isin(fuels)]
    operating = (fuel_plants["DateIn"].isna() | (fuel_plants["DateIn"] <= year)) \
        & (fuel_plants["DateOut"].isna() | (fuel_plants["DateOut"] > year))
    output = fuel_plants.loc[operating].copy()
    return output

def spread_unmatched(key, mw, weights, regions, keys):
    # NUTS2 | keys | MW of the unmatched MW of one (NUTS0, group): proportional to the matched plants of the same key,
    # else evenly over the NUTS2 of the country; empty if the country has no NUTS2
    same = np.logical_and.reduce([weights[key_name].to_numpy() == key_value for key_name, key_value in zip(keys, key)])
    matched = weights.loc[same & (weights["Weight"] > 0).to_numpy()]
    if not matched.empty:
        output = matched[["NUTS2"] + keys].assign(MW=matched["Weight"].to_numpy() * mw)
        return output
    output = regions.loc[regions["NUTS0"] == key[0], ["NUTS2"]].copy()
    for key_name, key_value in zip(keys, key):
        output[key_name] = key_value
    output["MW"] = mw / len(output) if len(output) else 0.0
    output = output[["NUTS2"] + keys + ["MW"]]
    return output

def redistribute_unmatched(matched, unmatched, nuts2_polys, group_cols):
    # matched: NUTS2 | NUTS0 | <group_cols> | MW, unmatched: NUTS0 | <group_cols> | MW (plants outside every NUTS2 of
    # their country). The unmatched MW go to the NUTS2 of their country, proportionally to the matched plants of the
    # same (NUTS0, group), or evenly if there are none; a country without NUTS2 in the model gets nothing
    keys = ["NUTS0"] + list(group_cols)
    parts = [matched[["NUTS2"] + keys + ["MW"]]]
    if unmatched.empty:
        output = parts[0]
        return output

    weights = matched.groupby(keys + ["NUTS2"], as_index=False)["MW"].sum()
    weights["Weight"] = weights["MW"] / weights.groupby(keys)["MW"].transform("sum")
    regions = region_table(nuts2_polys)
    mw_by_key = unmatched.groupby(keys)["MW"].sum()
    allocations = [spread_unmatched(key if isinstance(key, tuple) else (key,), mw, weights, regions, keys)
                   for key, mw in mw_by_key.items() if mw > 0]
    parts += [alloc for alloc in allocations if not alloc.empty]
    output = pd.concat(parts, ignore_index=True)
    return output

def join_plants_to_nuts2(plants, nuts2_polys):
    # the plants with a valid point (lon, lat) with their NUTS2 (NUTS2; NaN outside every NUTS2) and NUTS0 (the country of
    # the plant, else the country of its NUTS2). A point on the border of two NUTS2 counts once. A point in a NUTS2 of
    # another country (wrong coordinates, e.g. a Czech plant in DED4) counts as outside every NUTS2
    lon = pd.to_numeric(plants["lon"], errors="coerce")
    lat = pd.to_numeric(plants["lat"], errors="coerce")
    valid = lon.notna() & lat.notna() & (lat.abs() <= 90) & (lon.abs() <= 180)
    points = gpd.GeoDataFrame(plants.loc[valid], geometry=gpd.points_from_xy(lon[valid], lat[valid]), crs="EPSG:4326")
    joined = gpd.sjoin(points.to_crs(nuts2_polys.crs), nuts2_polys[["NUTS_ID", "geometry"]], predicate="intersects", how="left")
    joined = joined.loc[~joined.index.duplicated()]
    polygon_country = joined["NUTS_ID"].str[:2]
    other_country = (joined["NUTS_ID"].notna() & joined["NUTS0"].notna() & (polygon_country != joined["NUTS0"])).to_numpy(dtype=bool)
    joined["NUTS2"] = joined["NUTS_ID"].where(~other_country)
    joined["NUTS0"] = joined["NUTS0"].where(joined["NUTS0"].notna(), polygon_country)
    return joined

def plants_to_nuts2(plants, nuts2_polys, group_cols=()):
    # NUTS2 | NUTS0 | <group_cols> | MW of the plants (plants without a valid point are dropped); a plant outside every
    # NUTS2 of its own country (offshore, or a point in another country) is spread over the NUTS2 of its country
    cols = ["NUTS2", "NUTS0"] + list(group_cols) + ["MW"]
    if plants.empty:
        output = pd.DataFrame(columns=cols)
        return output

    joined = join_plants_to_nuts2(plants, nuts2_polys)
    matched = joined.loc[joined["NUTS2"].notna(), cols]
    unmatched = joined.loc[joined["NUTS2"].isna(), ["NUTS0"] + list(group_cols) + ["MW"]]
    out = redistribute_unmatched(matched, unmatched, nuts2_polys, group_cols)
    output = out.groupby(["NUTS2", "NUTS0"] + list(group_cols), as_index=False)["MW"].sum()
    return output

def nearest_nuts2(unmatched, nuts2_polys, max_km):
    # NUTS2 | NUTS0 | MW of plants outside every NUTS2: the nearest NUTS2 within max_km, the rest is dropped
    cols = ["NUTS2", "NUTS0", "MW"]
    if unmatched.empty:
        output = pd.DataFrame(columns=cols)
        return output
    points = gpd.GeoDataFrame(unmatched[["MW"]], geometry=gpd.points_from_xy(unmatched["lon"], unmatched["lat"]), crs="EPSG:4326")
    nearest = gpd.sjoin_nearest(points.to_crs(nuts2_polys.crs), nuts2_polys[["NUTS_ID", "geometry"]], how="left",
                                max_distance=max_km * 1000.0)
    nearest = nearest.loc[~nearest.index.duplicated()].dropna(subset=["NUTS_ID"])
    output = pd.DataFrame({
        "NUTS2": nearest["NUTS_ID"].astype(str).to_numpy(),
        "NUTS0": nearest["NUTS_ID"].astype(str).str[:2].to_numpy(),
        "MW": nearest["MW"].to_numpy(),
    })
    return output

def battery_plants_nuts2(plants, nuts2_polys, max_km):
    # NUTS2 | NUTS0 | MW of the battery plants: the NUTS2 the point lies in, else the nearest NUTS2 within max_km, else the
    # plant is dropped (no plants: empty)
    cols = ["NUTS2", "NUTS0", "MW"]
    if plants.empty:
        output = pd.DataFrame(columns=cols)
        return output
    joined = join_plants_to_nuts2(plants, nuts2_polys)
    matched = joined.loc[joined["NUTS2"].notna(), cols]
    near = nearest_nuts2(joined.loc[joined["NUTS2"].isna()], nuts2_polys, max_km)
    output = pd.concat([matched, near], ignore_index=True)
    return output

def normalize_technology(technology, ocgt_also):
    # Technology of a gas plant: CCGT (also "combined cycle") or OCGT (also "open cycle" and the words of ocgt_also);
    # blank or another technology (e.g. "not found"): ""
    token = norm_token(technology)
    if "CCGT" in token or ("COMBINED" in token and "CYCLE" in token):
        return "CCGT"
    if "OCGT" in token or ("OPEN" in token and "CYCLE" in token) or token in ocgt_also:
        return "OCGT"
    return ""

def gas_plants_nuts2(pp, nuts2_polys, year, fuel, techs, sets, ocgt_also):
    # NUTS2 | NUTS0 | Technology | Set | MW of the gas plants with a Technology of techs (after normalize_technology) or
    # an unknown one (""), and a Set of sets or a blank Set (""); the unknown parts are split later (split_unknown_gas).
    # Plants with another Set (e.g. Store) are not used
    plants = select_plants(pp, (fuel,), year)
    plants["Technology"] = plants["Technology"].apply(normalize_technology, ocgt_also=ocgt_also)
    plants = plants.loc[plants["Technology"].isin(tuple(techs) + ("",)) & plants["Set"].isin(tuple(sets) + ("",))]
    output = plants_to_nuts2(plants, nuts2_polys, group_cols=("Technology", "Set"))
    return output

def read_enspreso_shares(xlsx, sheet, year, bcom_keep, nuts2_recode, model_regions, top_n):
    # NUTS2 | NUTS0 | MW (= share): wood-fuel potential of the top_n NUTS2 per country, shares renormalised to 1 (all the
    # scenarios of the sheet summed); old NUTS2 codes are recoded, codes that are not model regions are not used
    df = pd.read_excel(xlsx, sheet_name=sheet, usecols=["Year", "NUTS0", "NUTS2", "B-Com", "NUTS2 Potential available by Bio Commodity"])
    rows = df.loc[(pd.to_numeric(df["Year"], errors="coerce") == int(year)) & df["B-Com"].astype(str).str.strip().isin(bcom_keep)].copy()
    rows["NUTS0"] = rows["NUTS0"].astype(str).str.strip().str.upper().replace({"GR": "EL"})
    rows["NUTS2"] = clean_nuts2(rows["NUTS2"]).astype(str).replace(nuts2_recode)
    rows["potential"] = pd.to_numeric(rows["NUTS2 Potential available by Bio Commodity"], errors="coerce")
    potential = rows.groupby(["NUTS0", "NUTS2"], as_index=False)["potential"].sum()
    potential = potential.loc[potential["NUTS2"].isin(model_regions) & (potential["potential"] > 0)]
    potential = potential.sort_values(["NUTS0", "potential"], ascending=[True, False]).groupby("NUTS0").head(top_n).copy()
    potential["MW"] = potential["potential"] / potential.groupby("NUTS0")["potential"].transform("sum")
    output = potential[["NUTS2", "NUTS0", "MW"]].reset_index(drop=True)
    return output

def read_hdd(csv_file, nuts2_recode):
    # NUTS2 | hdd of an HDD share file (columns Region, shares)
    hdd = pd.read_csv(csv_file, dtype=str)
    hdd = pd.DataFrame({
        "NUTS2": clean_nuts2(hdd["Region"]).replace(nuts2_recode),
        "hdd": pd.to_numeric(hdd["shares"]),
    })
    output = hdd.groupby("NUTS2", as_index=False)["hdd"].mean()
    return output

def read_dh_shares(pop_csv, pop_share_cols, hdd_csv, hdd_overrides, nuts2_recode, model_regions):
    # NUTS2 | NUTS0 | share: 0.5 population + 0.5 HDD, normalised per country; a region without an HDD share gets no
    # DH (e.g. NO0B); a country without any HDD: population only. pop_share_cols: the first one with a value per region
    pop = pd.read_csv(pop_csv, dtype=str)
    share = pd.to_numeric(pop[pop_share_cols[0]], errors="coerce")
    for share_col in pop_share_cols[1:]:  # e.g. no 2023 shares for UK -> 2018
        share = share.fillna(pd.to_numeric(pop[share_col], errors="coerce"))
    pop = pd.DataFrame({"NUTS2": clean_nuts2(pop["r"]).astype(str), "pop": share})
    pop = pop.loc[pop["NUTS2"].isin(model_regions)].copy()  # the file also has rows like ALXX
    pop["NUTS0"] = pop["NUTS2"].str[:2]

    hdd = read_hdd(hdd_csv, nuts2_recode)
    for cc, csv_file in hdd_overrides.items():
        hdd = pd.concat([hdd.loc[hdd["NUTS2"].str[:2] != cc], read_hdd(csv_file, nuts2_recode)], ignore_index=True)

    df = pop.merge(hdd, on="NUTS2", how="left")
    any_hdd = df["hdd"].notna().groupby(df["NUTS0"]).transform("any").astype(bool)
    df["raw"] = np.where(any_hdd, 0.5 * df["pop"] + 0.5 * df["hdd"], df["pop"]).astype(float)
    df["share"] = df["raw"] / df.groupby("NUTS0")["raw"].transform("sum")
    output = df.loc[df["share"].notna() & (df["share"] > 0), ["NUTS2", "NUTS0", "share"]].reset_index(drop=True)
    return output

def read_gem_tracker(xlsx, sheets, region, extra_countries, names, aliases):
    # plants of the GEM tracker sheets in the region, plus the plants of extra_countries (modelled countries that GEM
    # puts in another region); NUTS0 from Country/Area, MW = Capacity (MW)
    tracker = pd.concat([pd.read_excel(xlsx, sheet_name=sheet) for sheet in sheets], ignore_index=True)
    tracker = tracker.loc[(tracker["Region"] == region) | tracker["Country/Area"].isin(extra_countries)].copy()
    tracker["NUTS0"] = to_nuts0(tracker["Country/Area"], names, aliases)
    tracker["MW"] = tracker["Capacity (MW)"]
    return tracker

def plants_in_regions(plants, regions):
    # NUTS2 of every plant: the region its point lies in, else the first region its point touches (border); NaN outside
    points = gpd.GeoDataFrame(plants, geometry=gpd.points_from_xy(plants["Longitude"], plants["Latitude"]), crs="EPSG:4326")
    points = points.to_crs(regions.crs)
    within = gpd.sjoin(points, regions[["NUTS_ID", "geometry"]], predicate="within", how="left").drop(columns="index_right")
    border = within.loc[within["NUTS_ID"].isna()].drop(columns="NUTS_ID")
    touching = gpd.sjoin(border, regions[["NUTS_ID", "geometry"]], predicate="intersects", how="left")
    touching = touching.loc[~touching.index.duplicated()]
    within["NUTS_ID"] = within["NUTS_ID"].fillna(touching["NUTS_ID"])
    output = pd.DataFrame(within.drop(columns="geometry")).rename(columns={"NUTS_ID": "NUTS2"})
    return output

def move_to_own_country(plants):
    # A plant counts only in the regions of its own country: a plant whose point lies in a region of another country
    # (e.g. German offshore farms in the Dutch offshore region NL12) takes the region of the nearest plant of the same
    # country and unit that lies in its own country (none: filled later from its admin area)
    moved = plants.copy()
    region_country = moved["NUTS2"].astype(str).str[:2]
    foreign = (moved["NUTS2"].notna() & moved["NUTS0"].notna() & (region_country != moved["NUTS0"])).to_numpy()
    at_home = (moved["NUTS2"].notna() & (region_country == moved["NUTS0"])).to_numpy()
    lat = moved["Latitude"].to_numpy(dtype=float)
    lon = moved["Longitude"].to_numpy(dtype=float)
    units, owns = moved["units"].to_numpy(), moved["NUTS0"].to_numpy(dtype=object)
    regions = moved["NUTS2"].to_numpy(dtype=object)
    new_regions = regions.copy()
    for idx in np.flatnonzero(foreign):
        near = np.flatnonzero(at_home & (owns == owns[idx]) & (units == units[idx]))
        if len(near):
            dist = (lat[near] - lat[idx]) ** 2 + ((lon[near] - lon[idx]) * np.cos(np.radians(lat[idx]))) ** 2
            new_regions[idx] = regions[near[np.argmin(dist)]]
        else:
            new_regions[idx] = None
    moved["NUTS2"] = new_regions
    return moved

def first_mode(values):
    # most common value (the first in sorted order when several are as common)
    output = values.mode().iat[0]
    return output

def most_common(values):
    # most common value (NaN if there is none)
    counts = values.value_counts()
    output = counts.idxmax() if not counts.empty else np.nan
    return output

def fill_nuts2_from_admin(plants, admin_cols, country_col):
    # NUTS2 of the plants without one: the most common NUTS2 of the located plants of the same admin area of the same
    # country (admin_cols in order; country_col = the whole country); empty admin fields are not used
    filled = plants.copy()
    country = filled[country_col].astype("string")
    for column in admin_cols:
        filled["admin_key"] = country if column == country_col else country + "|" + filled[column].astype("string")
        located = filled.dropna(subset=["NUTS2", "admin_key"])
        lookup = located.groupby("admin_key")["NUTS2"].agg(first_mode)
        filled["NUTS2"] = filled["NUTS2"].fillna(filled["admin_key"].map(lookup))
    output = filled.drop(columns="admin_key")
    return output

def operating_plants(plants, status):
    # plants with the given status that have a NUTS2; every NUTS2 takes the most common country of its plants, per unit
    operating = plants.loc[(plants["Status"] == status) & plants["NUTS2"].notna()].copy()
    operating["NUTS0"] = operating.groupby(["NUTS2", "units"])["NUTS0"].transform(most_common)
    return operating

def nuts2_shares(plants):
    # NUTS0 | units | NUTS2 | share: capacity share of every NUTS2 within its country and unit
    shares = plants.groupby(["NUTS0", "units", "NUTS2"], as_index=False)["MW"].sum()
    shares["share"] = shares["MW"] / shares.groupby(["NUTS0", "units"])["MW"].transform("sum")
    output = shares[["NUTS0", "units", "NUTS2", "share"]]
    return output

def replace_shares(shares, mw_by_nuts2, nuts0, unit):
    # the shares of one country and unit are replaced by the shares of the given MW per NUTS2
    manual = pd.DataFrame({"NUTS0": nuts0, "units": unit, "NUTS2": list(mw_by_nuts2), "MW": list(mw_by_nuts2.values())})
    manual["share"] = manual["MW"] / manual["MW"].sum()
    replaced = (shares["NUTS0"] == nuts0) & (shares["units"] == unit)
    output = pd.concat([shares.loc[~replaced], manual[shares.columns]], ignore_index=True)
    return output

def read_hppp(xlsx, sheet, type_units, nuts2_fixes):
    # NUTS0 | NUTS2 | units | MW of the hydro plant database; nuts2_fixes: (country_code, NUTS2) -> right NUTS2
    # NOTE: some NUTS2 codes of HPPP are not NUTS 2024 (BA00, PT16, PT18) -> see the NOTE at hppp_nuts2_fixes in MAIN
    plants = pd.read_excel(xlsx, sheet_name=sheet)
    for (code, wrong), right in nuts2_fixes.items():
        plants.loc[(plants["country_code"] == code) & (plants["NUTS2"] == wrong), "NUTS2"] = right
    output = pd.DataFrame({
        "NUTS0": plants["country_code"],
        "NUTS2": plants["NUTS2"],
        "units": plants["type"].map(type_units),
        "MW": plants["installed_capacity_MW"],
    })
    return output

def hydro_mix(plants, nuts0):
    # units | share of Lakes and ROR in the non pumped hydro capacity of one country
    non_pumped = plants.loc[(plants["NUTS0"] == nuts0) & plants["units"].isin(["Lakes", "ROR"])]
    mix = non_pumped.groupby("units")["MW"].sum()
    output = mix / mix.sum()
    return output

def fill_missing_hydro_shares(shares, totals, plants, related_units):
    # a country with a hydro total but no HPPP plant of that unit: shares of its plants of the related units, else of
    # all its hydro plants (none: not allocated)
    have = set(zip(shares["NUTS0"], shares["units"]))
    wanted = totals.loc[(totals["MW"] > 0) & totals["units"].isin(list(related_units))]
    extra = []
    for nuts0, unit in sorted(set(zip(wanted["NUTS0"], wanted["units"])) - have):
        for source_units in (related_units[unit], tuple(related_units)):
            source = plants.loc[(plants["NUTS0"] == nuts0) & plants["units"].isin(source_units)]
            if not source.empty:
                break
        if source.empty:
            continue
        mw_by_nuts2 = source.groupby("NUTS2")["MW"].sum()
        extra.append(pd.DataFrame({"NUTS0": nuts0, "units": unit, "NUTS2": mw_by_nuts2.index,
                                   "share": (mw_by_nuts2 / mw_by_nuts2.sum()).to_numpy()}))
    output = pd.concat([shares] + extra, ignore_index=True)
    return output

def model_only(totals, nuts2_polys):
    # totals of the countries that have NUTS2 in the model (the modelled countries)
    output = totals.loc[totals.index.isin(set(nuts2_polys["NUTS0"]))]
    return output

def prepare_pattern(df):
    # NUTS2 | NUTS0 | MW, one row per region
    cols = ["NUTS2", "NUTS0", "MW"]
    if df.empty:
        output = pd.DataFrame(columns=cols)
        return output
    output = df[cols].astype({"MW": float}).groupby(["NUTS2", "NUTS0"], as_index=False)["MW"].sum()
    return output

def fill_missing_countries(shares, other_shares, countries):
    # shares + the rows of other_shares of the countries that have no plants in shares
    base = prepare_pattern(shares)
    other = prepare_pattern(other_shares)
    no_plants = set(countries) - set(base.loc[base["MW"] > 0, "NUTS0"])
    output = pd.concat([base, other.loc[other["NUTS0"].isin(no_plants)]], ignore_index=True)
    return output

def country_weights(cc, pattern, regions):
    # NUTS2 | MW weights of one country: its pattern, else all its NUTS2 with the same weight
    plants = pattern.loc[(pattern["NUTS0"] == cc) & (pattern["MW"] > 0)]
    output = plants if not plants.empty else regions.loc[regions["NUTS0"] == cc].assign(MW=1.0)
    return output

def scale_to_totals(pattern, totals, nuts2_polys, no_total):
    """
    pattern: NUTS2 | NUTS0 | MW  (where the capacity goes)
    totals:  NUTS0 -> MW         (how much capacity each country has)

    - A country with a total: the total is spread with its pattern; without pattern evenly over the NUTS2 of the
      country. A total of 0 gives 0.
    - A country with a pattern but no total: the pattern MW as they are (no_total="raw") or dropped (no_total="drop").
    Returns NUTS2 | NUTS0 | MW
    """
    prepared = prepare_pattern(pattern)
    regions = region_table(nuts2_polys)
    parts = []
    for cc, mw in totals.loc[totals > 0].items():
        weights = country_weights(cc, prepared, regions)
        if not weights.empty:
            parts.append(pd.DataFrame({
                "NUTS2": weights["NUTS2"].to_numpy(),
                "NUTS0": cc,
                "MW": (weights["MW"] / weights["MW"].sum() * mw).to_numpy(),
            }))
    if no_total == "raw":
        parts.append(prepared.loc[~prepared["NUTS0"].isin(totals.index) & (prepared["MW"] > 0)])
    if not parts:
        output = pd.DataFrame(columns=["NUTS2", "NUTS0", "MW"])
        return output
    output = pd.concat(parts, ignore_index=True)
    return output

def allocate_totals(pattern, totals, nuts2_polys, no_total, unit):
    # NUTS2 | NUTS0 | MW | units: the totals of the modelled countries spread with the pattern
    output = scale_to_totals(pattern, model_only(totals, nuts2_polys), nuts2_polys, no_total).assign(units=unit)
    return output

def allocate_oil(oil_plants, fallback_plants, totals, nuts2_polys, not_scaled, unit):
    # IDEES oil MW per country spread with the oil plants (a country without oil plants: with the fallback plants);
    # the countries of not_scaled and the countries without IDEES keep the powerplants MW
    totals = model_only(totals, nuts2_polys)
    totals = totals.loc[~totals.index.isin(not_scaled)]
    shares = fill_missing_countries(oil_plants, fallback_plants, totals.index)
    output = scale_to_totals(shares, totals, nuts2_polys, no_total="raw").assign(units=unit)
    return output

def allocate_nuclear(plants, totals, nuts2_polys, unit):
    # Eurostat nuclear MW per country spread with the nuclear plants; a Eurostat total without plants in the country is
    # not allocated, plants without a Eurostat total keep the powerplants MW
    totals = model_only(totals, nuts2_polys)
    with_plants = totals.index.isin(set(plants.loc[plants["MW"] > 0, "NUTS0"]))
    output = scale_to_totals(plants, totals.loc[with_plants], nuts2_polys, no_total="raw").assign(units=unit)
    return output

def allocate_solids(plants, totals_by_set, statistics_split, nuts2_polys, units_by_set):
    # IDEES net capacity of each Set spread with the plants of that Set: the plants with the Set (scaled down where they
    # add up to more than the IDEES MW of the Set) and every plant with a blank Set split into a CHP and a PP part with the
    # CHP / PP share of its country (IDEES; without IDEES: its plants with Set CHP / PP). A country without plants of the
    # Set: with the plants of the other Set, without any plant: evenly. Countries without IDEES keep the powerplants MW
    known = plants.loc[plants["Set"] != ""]
    blank = plants.loc[plants["Set"] == ""]
    split = country_chp_pp_split(sorted(set(blank["NUTS0"])), statistics_split, known, "CHP", "PP")
    blank_parts = split_blank_set(blank, split, {"CHP": "CHP", "PP": "PP"})
    parts = []
    for setv, unit in units_by_set.items():
        totals = model_only(totals_by_set[setv], nuts2_polys)
        set_plants = cap_to_totals(known.loc[known["Set"] == setv], totals)
        set_blank = blank_parts.loc[blank_parts["Set"] == setv]
        other_set_plants = known.loc[known["Set"] != setv]
        shares = fill_missing_countries(pd.concat([set_plants, set_blank], ignore_index=True), other_set_plants, totals.index)
        parts.append(scale_to_totals(shares, totals, nuts2_polys, no_total="raw").assign(units=unit))
    output = pd.concat(parts, ignore_index=True)
    return output

def allocate_dh(country_capacity, shares):
    # NUTS2 | units | MW: DH capacity per country and unit spread with the population / HDD shares (countries without
    # shares get nothing)
    by_unit = country_capacity.groupby(["NUTS0", "units"], as_index=False)["MW"].sum()
    output = by_unit.merge(shares, on="NUTS0", how="inner")
    output["MW"] = output["MW"] * output["share"]
    return output

def category_in_powerplants(tech, setv, present, other_tech, other_set):
    # where the IDEES MW of (tech, setv) go: itself if it is in powerplants, else other technology / same Set, else
    # same technology / other Set, else other technology / other Set
    for cat in ((tech, setv), (other_tech[tech], setv), (tech, other_set[setv]), (other_tech[tech], other_set[setv])):
        if cat in present:
            return cat
    return None

def category_weights(first, second, plant_ids):
    # weight of every (plant, category) row: first normalised per plant; a plant whose first weights are all 0: second
    # normalised; whose second weights are all 0 too: the same weight for each of its categories
    first_sum = first.groupby(plant_ids).transform("sum")
    second_sum = second.groupby(plant_ids).transform("sum")
    count = first.groupby(plant_ids).transform("size")
    output = (first / first_sum).where(first_sum > 0, (second / second_sum).where(second_sum > 0, 1.0 / count))
    return output

def split_unknown_gas(unknown, known, idees_gas, categories):
    # NUTS2 | NUTS0 | Technology | Set | MW of the gas plants with a blank Set and / or an unknown technology (""): every
    # plant split over the categories (technology, Set) that match the rest of it, in proportion to the IDEES MW of those
    # categories in its country (step 3 of uk_bio_steps); without IDEES MW (e.g. NO, UK): to the MW of the plants of its
    # country in those categories (known), else the same MW for each category
    keys = ["NUTS0", "cat_tech", "cat_set"]
    renamed = {"Technology": "cat_tech", "Set": "cat_set", "MW": "weight"}
    unknown = unknown.reset_index(drop=True)
    unknown["plant"] = unknown.index
    cand = unknown.merge(categories.rename(columns=renamed), how="cross")
    match = ((cand["Technology"] == "") | (cand["Technology"] == cand["cat_tech"])) \
        & ((cand["Set"] == "") | (cand["Set"] == cand["cat_set"]))
    cand = cand.loc[match].reset_index(drop=True)
    idees_mw = cand[keys].merge(idees_gas.rename(columns=renamed), on=keys, how="left")["weight"].fillna(0.0)
    known_mw = known.groupby(["NUTS0", "Technology", "Set"], as_index=False)["MW"].sum().rename(columns=renamed)
    plants_mw = cand[keys].merge(known_mw, on=keys, how="left")["weight"].fillna(0.0)
    cand["MW"] = cand["MW"].astype(float) * category_weights(idees_mw, plants_mw, cand["plant"])
    output = cand[["NUTS2", "NUTS0", "cat_tech", "cat_set", "MW"]].rename(columns={"cat_tech": "Technology", "cat_set": "Set"})
    return output

def allocate_gas(base, idees_gas, nuts2_polys, other_tech, other_set, units, not_scaled):
    """
    IDEES gives the MW per country, technology (CCGT / OCGT) and Set (CHP / PP); powerplants gives where they go: the
    NUTS2 shares within each (country, technology, Set).

    - Every plant with a blank Set and / or an unknown technology is split over the categories that match the rest of
      it (e.g. a CCGT plant with a blank Set: CCGT CHP / CCGT PP; a plant with neither: all four) with the IDEES MW of
      those categories in its country; without IDEES (e.g. NO and UK): with its plants of those categories. The plants
      with a technology and a Set are scaled down where a category adds up to more than the MW it receives.
    - MW only go to categories (technology + Set) and NUTS2 that exist in powerplants; nothing is copied.
    - A category without plants: its IDEES MW go to the first that exists of other technology / same Set -> same
      technology / other Set -> other technology / other Set.
    - A country without any gas plant in powerplants (e.g. CY, LU, MT): its IDEES MW are spread evenly over its NUTS2.
    - IDEES 0 gives 0. The countries of not_scaled and the countries without IDEES keep the powerplants MW as they are.
    Returns NUTS2 | NUTS0 | Technology | Set | MW | units, units = units[(Set, Technology)]
    """
    cols = ["NUTS2", "NUTS0", "Technology", "Set", "MW"]
    keys = ["NUTS2", "NUTS0", "Technology", "Set"]
    idees_gas = idees_gas.loc[~idees_gas["NUTS0"].isin(not_scaled)]
    is_known = (base["Technology"] != "") & (base["Set"] != "")
    known = base.loc[is_known]
    categories = pd.DataFrame([(tech, setv) for setv, tech in units], columns=["Technology", "Set"])
    unknown_parts = split_unknown_gas(base.loc[~is_known], known, idees_gas, categories)
    base = pd.concat([known, unknown_parts], ignore_index=True).groupby(keys, as_index=False)["MW"].sum()

    present = {}
    for n0, tech, setv in base.loc[base["MW"] > 0, ["NUTS0", "Technology", "Set"]].itertuples(index=False):
        present.setdefault(n0, set()).add((tech, setv))
    regions = region_table(nuts2_polys)

    targets = {}
    no_plants = []
    for cc, country_idees in idees_gas.groupby("NUTS0"):
        cats = present.get(cc, set())
        if cats:
            for tech, setv, mw in country_idees[["Technology", "Set", "MW"]].itertuples(index=False):
                key = (cc,) + category_in_powerplants(tech, setv, cats, other_tech, other_set)
                targets[key] = targets.get(key, 0.0) + mw
            continue
        country_idees = country_idees.loc[country_idees["MW"] > 0]
        n2 = regions.loc[regions["NUTS0"] == cc, ["NUTS2"]]
        if country_idees.empty or n2.empty:
            continue
        spread = country_idees.merge(n2, how="cross")
        spread["MW"] = spread["MW"] / len(n2)
        no_plants.append(spread[cols])

    base = pd.concat([cap_to_targets(known, targets), unknown_parts], ignore_index=True).groupby(keys, as_index=False)["MW"].sum()
    cat_mw = base.groupby(["NUTS0", "Technology", "Set"])["MW"].transform("sum")
    base["share_in_cat"] = (base["MW"] / cat_mw).where(cat_mw > 0, 0.0)
    target = pd.DataFrame([(cc, tech, setv, mw) for (cc, tech, setv), mw in targets.items()],
                          columns=["NUTS0", "Technology", "Set", "IDEES_MW"])
    merged = base.merge(target, on=["NUTS0", "Technology", "Set"], how="left", validate="many_to_one")
    use_idees = merged["NUTS0"].isin(set(idees_gas["NUTS0"]))
    merged["MW"] = np.where(use_idees, merged["share_in_cat"] * merged["IDEES_MW"].fillna(0.0), merged["MW"])
    output = pd.concat([merged[cols]] + no_plants, ignore_index=True)
    output["units"] = [units[(setv, tech)] for setv, tech in zip(output["Set"], output["Technology"])]
    return output

def split_from_plants(cc, plants, set_chp, set_pp):
    # (share CHP, share PP) of the MW of the plants of a country; None if it has none
    country_plants = plants.loc[plants["NUTS0"] == cc]
    chp = country_plants.loc[country_plants["Set"] == set_chp, "MW"].sum()
    elec_only = country_plants.loc[country_plants["Set"] == set_pp, "MW"].sum()
    output = (chp / (chp + elec_only), elec_only / (chp + elec_only)) if chp + elec_only > 0 else None
    return output

def country_chp_pp_split(countries, statistics_split, plants, set_chp, set_pp):
    # NUTS0 | share_chp | share_pp of one fuel: national statistics (IDEES, energy balance) -> the MW of the plants of the
    # country with Set CHP / PP (e.g. NO, UK) -> all CHP
    rows = []
    for cc in countries:
        split = statistics_split.get(cc)
        if split is None:
            split = split_from_plants(cc, plants, set_chp, set_pp)
        if split is None:
            split = (1.0, 0.0)
        rows.append({"NUTS0": cc, "share_chp": split[0], "share_pp": split[1]})
    output = pd.DataFrame(rows, columns=["NUTS0", "share_chp", "share_pp"]).set_index("NUTS0")
    return output

def split_blank_set(blank, split, sets):
    # step 3 of uk_bio_steps: every plant with a blank Set (rows of NUTS2 | NUTS0 | ... | MW) as a CHP part and a PP part,
    # with the CHP / PP share of its country (split: NUTS0 | share_chp | share_pp); sets: {"CHP": Set, "PP": Set}
    parts = [blank.assign(Set=sets[setv], MW=blank["MW"].astype(float) * blank["NUTS0"].map(split[share_col]).fillna(0.0))
             for setv, share_col in (("CHP", "share_chp"), ("PP", "share_pp"))]
    output = pd.concat(parts, ignore_index=True)
    return output

def cap_to_totals(plants, totals):
    # NUTS2 | NUTS0 | MW of the plants of one Set, scaled down in the countries where they add up to more than the national
    # total of the Set (totals: NUTS0 -> MW; step 2 of uk_bio_steps); countries without a total are not changed
    plants = plants.copy()
    country_sum = plants.groupby("NUTS0")["MW"].transform("sum").astype(float)
    country_total = plants["NUTS0"].map(totals).astype(float)
    plants["MW"] = plants["MW"].astype(float) * (country_total / country_sum).where(country_sum > country_total, 1.0)
    output = plants
    return output

def cap_to_targets(plants, targets):
    # NUTS2 | NUTS0 | Technology | Set | MW of the gas plants with a Set, scaled down where a category (country, technology,
    # Set) adds up to more than the MW it receives (targets: (NUTS0, Technology, Set) -> MW; step 2 of uk_bio_steps);
    # categories without a target are not changed
    keys = ["NUTS0", "Technology", "Set"]
    plants = plants.copy()
    cat_sum = plants.groupby(keys)["MW"].transform("sum").astype(float)
    target = pd.Series([targets.get(key, np.nan) for key in zip(plants["NUTS0"], plants["Technology"], plants["Set"])],
                       index=plants.index, dtype=float)
    plants["MW"] = plants["MW"].astype(float) * (target / cat_sum).where(cat_sum > target, 1.0)
    output = plants
    return output

def allocate_bio_fuel(totals, statistics_split, plants, fallback, enspreso_shares, nuts2_polys, sets, units):
    # one bio fuel: country total split into CHP / PP, spread over NUTS2 with the plants of the fuel and Set: the plants
    # with a Set (scaled down where they add up to more than the national total of the Set) and every plant with a blank
    # Set split into a CHP and a PP part with the CHP / PP share of its country. A country without plants of the fuel and
    # Set: the ENSPRESO potential (fallback "enspreso") or the plants of the fuel of the other Set (fallback "other_set");
    # without those either: evenly over its NUTS2. Returns NUTS2 | NUTS0 | MW | units
    totals = model_only(totals, nuts2_polys)
    split = country_chp_pp_split(list(totals.index), statistics_split, plants, sets["CHP"], sets["PP"])
    blank_parts = split_blank_set(plants_to_nuts2(plants.loc[plants["Set"] == ""], nuts2_polys), split, sets)
    set_plants = {setv: plants_to_nuts2(plants.loc[plants["Set"] == sets[setv]], nuts2_polys) for setv in ("CHP", "PP")}
    parts = []
    for setv, share_col, other_set in (("CHP", "share_chp", "PP"), ("PP", "share_pp", "CHP")):
        set_totals = totals * split[share_col].reindex(totals.index).fillna(0.0)
        set_blank = blank_parts.loc[blank_parts["Set"] == sets[setv], ["NUTS2", "NUTS0", "MW"]]
        shares = pd.concat([cap_to_totals(set_plants[setv], set_totals), set_blank], ignore_index=True)
        other_shares = enspreso_shares if fallback == "enspreso" else set_plants[other_set]
        shares = fill_missing_countries(shares, other_shares, set_totals.index)
        alloc = scale_to_totals(shares, set_totals, nuts2_polys, no_total="drop")
        parts.append(alloc.assign(units=units[setv]))
    output = pd.concat(parts, ignore_index=True)
    return output

def set_sum(steps, column):
    # sum of a column over all the rows of the same Set
    output = steps.groupby("Set")[column].transform("sum")
    return output

def spread_rest(steps, set_total, column):
    # the rest of the national total of every Set (total - sum of column) spread with the weights of column; a Set
    # without weights gets nothing
    weights = set_sum(steps, column)
    rest = set_total - weights
    output = (rest * steps[column] / weights).where(weights > 0, 0.0)
    return output

def uk_bio_steps(plants, totals_mw, min_mw):
    # NUTS2 | Fueltype | Set | step1 ... step8 | final (MW), one row per NUTS2 x fuel x Set, from the bio plants per NUTS2
    # (NUTS2 | Fueltype | Set | MW, Set PP, CHP or blank) and the national MW per Set (totals_mw), in the steps of
    # "Biomass cap allocation - example.xlsx":
    #   1 plants with a Set (PP / CHP) per NUTS2, fuel and Set
    #   2 scaled down if they exceed the national total of the Set
    #   3 plants with a blank Set, split into PP / CHP with the national PP / CHP shares
    #   4 step 2 + step 3
    #   5 the rest of the national total, spread with the weights of step 4
    #   6 step 4 + step 5 (= national total)
    #   7 values below min_mw set to 0
    #   8 the MW removed in step 7, spread with the weights of step 7 (final = step 7 + step 8 = national total)
    keys = ["NUTS2", "Fueltype"]
    total = pd.Series(totals_mw, dtype=float)
    share = total / total.sum()
    known = plants.loc[plants["Set"].isin(total.index)].groupby(keys + ["Set"], as_index=False)["MW"].sum()
    blank = plants.loc[plants["Set"] == ""].groupby(keys, as_index=False)["MW"].sum()
    steps = plants[keys].drop_duplicates().merge(pd.DataFrame({"Set": list(total.index)}), how="cross")
    steps = steps.merge(known.rename(columns={"MW": "step1"}), on=keys + ["Set"], how="left")
    steps = steps.merge(blank.rename(columns={"MW": "blank"}), on=keys, how="left").fillna({"step1": 0.0, "blank": 0.0})
    set_total = steps["Set"].map(total)
    step1_sum = set_sum(steps, "step1")
    steps["step2"] = steps["step1"] * (set_total / step1_sum).where(step1_sum > set_total, 1.0)
    steps["step3"] = steps["blank"] * steps["Set"].map(share)
    steps["step4"] = steps["step2"] + steps["step3"]
    steps["step5"] = spread_rest(steps, set_total, "step4")
    steps["step6"] = steps["step4"] + steps["step5"]
    steps["step7"] = steps["step6"].where(steps["step6"] >= min_mw, 0.0)
    steps["step8"] = spread_rest(steps, set_total, "step7")
    steps["final"] = steps["step7"] + steps["step8"]
    output = steps
    return output

def allocate_uk_bio(plants, nuts2_polys, totals_mw, min_mw, units):
    # NUTS2 | NUTS0 | MW | units of the UK bio: the plants (Biogas, Solid Biomass, Waste) per NUTS2 and fuel, the
    # national DUKES MW per Set (totals_mw) spread with uk_bio_steps; units: Set -> unit
    nuts2_plants = plants_to_nuts2(plants, nuts2_polys, group_cols=("Fueltype", "Set"))
    steps = uk_bio_steps(nuts2_plants, totals_mw, min_mw)
    by_set = steps.groupby(["NUTS2", "Set"], as_index=False)["final"].sum()
    output = pd.DataFrame({
        "NUTS2": by_set["NUTS2"].to_numpy(),
        "NUTS0": by_set["NUTS2"].str[:2].to_numpy(),
        "MW": by_set["final"].to_numpy(),
        "units": by_set["Set"].map(units).to_numpy(),
    })
    return output

def allocate_res(shares, totals, year, country_codes):
    # units | v | r | Value (GW): national total x NUTS2 share, modelled countries only
    allocation = shares.merge(totals, on=["NUTS0", "units"])
    allocation["Value"] = allocation["share"] * allocation["MW"] / 1000
    allocation["v"] = year
    allocation = allocation.rename(columns={"NUTS2": "r"})[["units", "v", "r", "Value"]]
    allocation = filter_df_by_country(allocation, country_codes, region_column="r")
    allocation = allocation.groupby(["units", "v", "r"], as_index=False)["Value"].sum()
    allocation["Value"] = allocation["Value"].round(9)
    output = allocation.sort_values(["units", "v", "r"]).reset_index(drop=True)
    return output

def merge_base_capacity(capacity_by_tech, country_codes):
    # all technologies together, modelled countries only, one row per (units, v, r)
    base = pd.concat([df[["units", "v", "r", "value"]] for df in capacity_by_tech.values() if not df.empty],
                     ignore_index=True)
    output = base.loc[base["r"].str[:2].isin(country_codes)].groupby(["units", "v", "r"], as_index=False)["value"].sum()
    return output

def drop_zeros_and_sort(base):
    # final table: rows with zero capacity dropped, sorted by units, v, r
    base = base.loc[base["value"].abs() >= 1e-12]
    output = base.sort_values(["units", "v", "r"], kind="stable").reset_index(drop=True)
    return output

def select_country(base, country):
    # "ALL" = every country, else only the NUTS2 of that country
    if country == "ALL":
        return base
    output = base.loc[base["r"].str.startswith(country)].reset_index(drop=True)
    return output

def write_output(base, output_name):
    # output_files/base_capacity.csv, or base_capacity_<country>.csv for a single country
    base.to_csv(output_name,
                index=False)
    print(base.groupby("units")["value"].agg(["count", "sum"]).round(3).to_string())
    print(f"[OK] {f'{output_name}.csv'} ({len(base)} rows)")


if __name__ == "__main__":
    # Excel extracts saved without styles (e.g. Eurostat): openpyxl warns on every read; the values are not affected
    warnings.filterwarnings("ignore", message="Workbook contains no default style", category=UserWarning)

    output_name = snakemake.output.base_capacity

    # totals
    eurostat_file = Path(snakemake.input.eurostat_file) # nrg_inf_epcrw: wind, solar, geothermal, bio
    eurostat_hydro_file = Path(snakemake.input.eurostat_hydro_file) # nrg_inf_epcrw: pure, run-of-river, mixed, pumped
    nuclear_eurostat_file = Path(snakemake.input.nuclear_eurostat_file)  # nrg_inf_epc: by fuel and operator
    nrg_bal_file = Path(snakemake.input.nrg_bal_file)  # energy balances, CHP / PP split of bio for UK and NO
    idees_dir = Path(snakemake.input.idees_dir) # IDEES_2023/<CC>/JRC-IDEES-2023_PowerGen_<CC>.xlsx
    battery_totals_file = Path(snakemake.input.battery_cap_file) 
    dh_mapping_file = Path(snakemake.input.dh_mapping_file) 
    no_balance_file = Path(snakemake.input.no_balance_file)
    uk_dukes_file = Path(snakemake.input.uk_dukes_file)
    # disaggregation
    nuts_file = Path(snakemake.input.nuts_file)
    offshore_file = Path(snakemake.input.offshore_file)
    nuts2_list_file = Path(snakemake.input.nuts2_list_file)  # NUTS2 of the model
    powerplants_csv = Path(snakemake.input.powerplants_file)  # all the plants (has the Battery rows)
    enspreso_file = Path(snakemake.input.enspreso_bio)
    population_file = Path(snakemake.input.population_file)
    hdd_file = Path(snakemake.input.hdd_EU_file)
    hdd_no_file = Path(snakemake.input.hdd_no_file)
    hdd_uk_file = Path(snakemake.input.hdd_uk_file)
    wind_file = Path(snakemake.input.wind_file)
    solar_file = Path(snakemake.input.solar_file)
    hppp_file = Path(snakemake.input.hppp_file)

    # Run options ___
    country = snakemake.params.countries  # "all" = all countries; a NUTS prefix (e.g. "IT", "EL", "UK") = only that country
    apply_feedback = True  # national statistics and regional statistics of feedback.py

    # Parameters ___
    year = snakemake.params.base_year
    country = country.upper()
    crs = "EPSG:3035"
    model_countries = [  # modelled countries (NUTS prefix)
        "AL", "AT", "BA", "BE", "BG", "CH", "CY", "CZ", "DE", "DK", "EE", "EL", "ES", "FI",
        "FR", "HR", "HU", "IE", "IS", "IT", "LI", "LT", "LU", "LV", "ME", "MK", "MT", "NL",
        "NO", "PL", "PT", "RO", "RS", "SE", "SI", "SK", "TR", "UK", "XK",
    ]

    # Mappings ___
    # Country names (upper case, without accents) of the sources (Eurostat, powerplants.csv, battery list, GEM trackers)
    # -> NUTS0 code; a 2-letter code is used as it is (aliases below)
    country_names = {
        "ALAND ISLANDS": "FI", "ALBANIA": "AL", "AUSTRIA": "AT", "BELGIUM": "BE", "BOSNIA AND HERZEGOVINA": "BA",
        "BULGARIA": "BG", "CROATIA": "HR", "CYPRUS": "CY", "CZECHIA": "CZ", "CZECH REPUBLIC": "CZ",
        "DENMARK": "DK", "ESTONIA": "EE", "FINLAND": "FI", "FRANCE": "FR", "GEORGIA": "GE",
        "GERMANY": "DE", "GREECE": "EL", "HUNGARY": "HU", "ICELAND": "IS", "IRELAND": "IE",
        "ITALY": "IT", "KOSOVO": "XK", "LATVIA": "LV", "LIECHTENSTEIN": "LI", "LITHUANIA": "LT",
        "LUXEMBOURG": "LU", "MALTA": "MT", "MOLDOVA": "MD", "MONTENEGRO": "ME", "NETHERLANDS": "NL",
        "NORTH MACEDONIA": "MK", "MACEDONIA": "MK", "NORWAY": "NO", "POLAND": "PL", "PORTUGAL": "PT",
        "ROMANIA": "RO", "SERBIA": "RS", "SLOVAKIA": "SK", "SLOVENIA": "SI", "SPAIN": "ES",
        "SWEDEN": "SE", "SWITZERLAND": "CH", "TURKEY": "TR", "TURKIYE": "TR", "UKRAINE": "UA",
        "UNITED KINGDOM": "UK",
    }
    iso2_aliases = {"GR": "EL", "GB": "UK"}
    # Old NUTS2 codes (NUTS 2013 / 2016) of ENSPRESO and the HDD shares -> the current code of the same region. Only
    # regions that were renamed or merged; split regions (e.g. UKM2, UKM3, PL12, IE01, LT00) have no single new code
    nuts2_recode = {
        # France (NUTS 2016)
        "FR21": "FRF2", "FR22": "FRE2", "FR23": "FRD2", "FR24": "FRB0", "FR25": "FRD1", "FR26": "FRC1",
        "FR30": "FRE1", "FR41": "FRF3", "FR42": "FRF1", "FR43": "FRC2", "FR51": "FRG0", "FR52": "FRH0",
        "FR53": "FRI3", "FR61": "FRI1", "FR62": "FRJ2", "FR63": "FRI2", "FR71": "FRK2", "FR72": "FRK1",
        "FR81": "FRJ1", "FR82": "FRL0", "FR83": "FRM0",
        # Netherlands (NUTS 2021)
        "NL31": "NL35", "NL33": "NL36",
        # Germany: regions merged / renamed in NUTS 2016
        "DE41": "DE40", "DE42": "DE40", "DED1": "DED4", "DED3": "DED5",
        "DEE1": "DEE0", "DEE2": "DEE0", "DEE3": "DEE0",
        # Greece, Poland, Slovenia (NUTS 2016)
        "EL11": "EL51", "EL12": "EL52", "EL13": "EL53", "EL14": "EL61", "EL21": "EL54", "EL22": "EL62",
        "EL23": "EL63", "EL24": "EL64", "EL25": "EL65",
        "PL11": "PL71", "PL33": "PL72", "PL31": "PL81", "PL32": "PL82", "PL34": "PL84",
        "SI01": "SI03", "SI02": "SI04",
    }

    # Settings: totals ___
    # Sheets of the Eurostat extracts that are not Eurostat data (Sheet1 of the nuclear file: own calculation)
    eurostat_other_sheets = ["Summary"]
    nuclear_other_sheets = ["Summary", "Sheet1"]
    # Eurostat nrg_inf_epcrw: SIEC product of every wind and solar unit, of the hydro totals and of the geothermal total
    wind_solar_products = {
        "Wind_On": "Wind on shore", "Wind_Off": "Wind off shore",
        "Sol_PV": "Solar photovoltaic", "Sol_CSP": "Solar thermal",
    }
    hydro_products = {
        "pure": "Pure hydro power", "ror": "Run-of-river hydro power",
        "mixed": "Mixed hydro power", "pumped": "Pumped hydro power",
    }
    hydro_ror_fixed_mw = {"FR": 11118.0}  # Eurostat run-of-river not usable: national ROR in MW, Lakes = pure - ROR
    hydro_pure_as_ror = ("NL",)  # all the pure hydro is ROR, Lakes = 0
    geothermal_product = "Geothermal"  # latest year up to the year
    # Eurostat nrg_inf_epc (SIEC, operator): nuclear = nuclear and other fuels - other fuels, of the year
    nuclear_plus = ("Nuclear fuels and other fuels n.e.c.", "Main activity producers")
    nuclear_minus = [("Other fuels n.e.c.", "Main activity producers"), ("Other fuels n.e.c.", "Autoproducers")]
    # Bio fuels: Eurostat products and year rule ("nearest": year -> year + 1 -> year - 1 -> ...; "latest": latest
    # year up to the year), IDEES row of the CHP / PP split, energy-balance products of the UK / NO split. Every fuel is
    # spread over NUTS2 with its plants of powerplants_updated.csv; fallback = what a country without plants of the fuel
    # and Set uses: "enspreso" (wood-fuel potential) or "other_set" (the plants of the fuel of the other Set)
    bio_fuels = {
        "Biogas": {
            "eurostat": ["Pure biogasoline", "Pure biodiesels", "Other liquid biofuels", "Biogases"],
            "year_rule": "nearest", "idees_rows": (18,), "nrg_bal": ["Biogases"], "fallback": "enspreso",
        },
        "Solid Biomass": {
            "eurostat": ["Solid biofuels"], "year_rule": "latest", "idees_rows": (23,),
            "nrg_bal": ["Primary solid biofuels", "Charcoal"], "fallback": "other_set",
        },
        "Waste": {
            "eurostat": ["Waste"], "year_rule": "latest", "idees_rows": (24,),
            "nrg_bal": ["Renewable municipal waste", "Non-renewable municipal waste"], "fallback": "enspreso",
        },
    }
    # Energy balances nrg_bal_c (sheet per country) for the CHP / PP split of bio in the UK and NO
    nrg_bal_sheets = {"NO": "Sheet 6", "UK": "Sheet 7"}
    nrg_bal_total = "Gross electricity production"
    nrg_bal_elec_only = [
        "Gross electricity production - main activity producer electricity only",
        "Gross electricity production - autoproducer electricity only",
    ]
    nrg_bal_chp = [
        "Gross electricity production - main activity producer combined heat and power",
        "Gross electricity production - autoproducer combined heat and power",
    ]
    # JRC-IDEES 2023 PowerGen (EU27): row numbers (label of column A in the comment)
    idees_file = "JRC-IDEES-2023_PowerGen_{cc}.xlsx"
    idees_gas_sheets = {"CHP": "CapNet_CHP", "PP": "CapNet_ElecOnly"}  # net capacity per Set
    idees_gas_rows = {
        "CCGT": (51,),  # Gas turbine combined cycle
        "OCGT": (56, 61, 66, 87),  # Gas turbine + Steam turbine + Internal combustion engine + Derived gas power plants
    }
    idees_oil_sheet = "CapNet"  # all oil capacity -> CHP_Oil
    idees_oil_rows = (92, 97, 118)  # Refinery gas + Diesel oil + Fuel oil power plants
    idees_thermal_sheets = {"CHP": "Thermal_CHP", "PP": "Thermal_ElecOnly"}  # solids and the bio CHP / PP split
    idees_solids_rows = (15, 16)  # "Total net capacities (MW)": Coal + Lignite
    idees_dh_sheet = "DistHeat"
    idees_dh_rows = (3, 25)  # heat production (GWh) per fuel, rows 3-25 of DistHeat
    idees_pv_sheet = "OverviewPG"
    idees_pv_rows = (30,)  # "Rate of use (gross capacity)" of Solar photovoltaics: solar thermal hours = rate x 8760
    # Battery list: operational projects per country (GW)
    battery_sheet = 0
    battery_status_col, battery_country_col, battery_power_col = "Project status", "Country", "Power (GW)"
    battery_status = "Operational"
    # District heating: MW = heat (GWh) / operating hours of mapping_DH; UK and NO from their energy balances (ktoe)
    dh_default_hours = 4500.0  # hours of a fuel unit of the energy balances that has none in mapping_DH
    dh_balances = {
        "NO": {"path": no_balance_file, "sheet": "2023",
               "cells": {"oil": ["AD23"], "gas": ["BA23", "U23"], "bio": ["BB23", "BU23"], "heat_sold": ["BY53"]},
               "direct": {"DH_largeHP": ["BT142"], "DH_Elec": ["BZ142"]}},
        "UK": {"path": uk_dukes_file, "sheet": "2023",
               "cells": {"oil": ["E18"], "gas": ["F18"], "bio": ["G18"], "heat_sold": ["J18"]}},
    }
    dh_balance_units = {"oil": "DH_Oil", "gas": "DH_Gas", "bio": "DH_Bio"}
    dh_efficiencies = {"oil": 0.950001, "gas": 0.959997, "bio": 0.900001}
    ktoe_to_gwh = 11.63
    # National statistics of feedback.py: UK RES and hydro (GW), NO solar per NUTS2 (MW)
    uk_res_gw, uk_hydro_gw, uk_pumped_gw = feedback.UK_RES_GW, feedback.UK_HYDRO_GW, feedback.UK_PUMPED_GW
    no_solar_mw = feedback.NO_SOLAR_MW

    # Settings: disaggregation ___
    # powerplants.csv
    powerplants_country_columns = ("Country", "country", "NUTS0", "ISO2")  # the first one that the file has
    not_scaled_to_idees = {"NO", "UK"}  # gas and oil: never scaled to IDEES, powerplants MW as they are
    gas_fuel = "Natural Gas"
    gas_techs = ("CCGT", "OCGT")
    gas_ocgt_also = ("STEAM TURBINE", "COMBUSTION ENGINE")  # counted as OCGT, as in IDEES
    gas_sets = ("CHP", "PP")
    gas_units = {("CHP", "CCGT"): "CHP_CCGT_Gas", ("CHP", "OCGT"): "CHP_OCGT_Gas", ("PP", "CCGT"): "Gas_CCGT", ("PP", "OCGT"): "Gas_OCGT"}
    gas_other_tech = {"CCGT": "OCGT", "OCGT": "CCGT"}  # used when a category has no plants in powerplants
    gas_other_set = {"CHP": "PP", "PP": "CHP"}
    oil_fuel, oil_fallback_fuel, oil_unit = "Oil", "Hard Coal", "CHP_Oil"  # no oil plants: the shares of hard coal
    nuclear_fuel, nuclear_plants_year, nuclear_unit = "Nuclear", 2022, "Nucl"  # plants operating in 2022 with a DateIn
    solids_fuels = ("Hard Coal", "Lignite")
    solids_units = {"CHP": "CHP_Solids", "PP": "Solids_Plant"}
    bio_sets = {"CHP": "CHP", "PP": "PP"}
    bio_units = {"CHP": "CHP_Bio", "PP": "Bio_Plant"}
    # UK bio: the DUKES totals of feedback.py per Set spread with the UK bio plants (uk_bio_steps), not with Eurostat
    uk_bio_country = "UK"
    uk_bio_totals_mw = {bio_sets[setv]: feedback.UK_THERMAL_TOTALS_GW[unit] * 1000.0 for setv, unit in bio_units.items()}
    uk_bio_units = {bio_sets[setv]: unit for setv, unit in bio_units.items()}
    uk_bio_min_mw = 50.0  # NUTS2 x fuel values below this are set to 0 and spread again (steps 7-8)
    geothermal_fuel, geothermal_unit = "Geothermal", "Geo_Plant"
    battery_fuels = ("Battery", "Batteries")
    battery_nearest_km = 10.0  # battery plants outside every NUTS2 go to the nearest one within this distance
    battery_unit = "Bat"
    # ENSPRESO wood-fuel potential (Biogas and Waste in the countries without plants of the fuel and Set)
    enspreso_sheet = "ENER - NUTS2 BioCom E"
    enspreso_year = 2020
    enspreso_bcom = ("Fuelwood Res", "FuelwoodRW")
    enspreso_top_n = 3  # the 3 NUTS2 with the highest potential per country
    # District heating shares: 0.5 population + 0.5 HDD
    pop_share_cols = ["shares_2023", "shares_2018"]  # first one with a value per region
    hdd_overrides = {"NO": hdd_no_file, "UK": hdd_uk_file}  # country HDD files used instead of the general one
    # RES trackers
    gem_region = "Europe"
    gem_extra_countries = ["Türkiye", "Cyprus"]  # modelled countries that GEM puts in Asia
    gem_status = "operating"
    gem_admin_cols = ["State/Province", "Major area (prefecture, district)", "Country/Area"]
    wind_sheets = ["Global-Wind-Power-Tracker-Febru"]
    wind_installation_units = {  # a blank Installation Type counts as "Unknown"
        "Onshore": "Wind_On", "Unknown": "Wind_On",
        "Offshore hard mount": "Wind_Off", "Offshore floating": "Wind_Off", "Offshore mount unknown": "Wind_Off",
    }
    solar_sheets = ["20 MW+", "1-20 MW"]
    solar_technology_units = {"PV": "Sol_PV", "Assumed PV": "Sol_PV", "Solar Thermal": "Sol_CSP"}
    hppp_sheet = "PPdatabase"
    hppp_type_units = {"HDAM": "Lakes", "HROR": "ROR", "HPHS": "Pump"}
    hppp_nuts2_fixes = {("DE", "CH03"): "DE13"}  # Saeckingen pumped storage (DE) is in Bad Saeckingen, not in Switzerland
    # NOTE (to fix): HPPP has NUTS2 codes that are not in the NUTS 2024 model list. The Eurostat total is spread with the
    # HPPP shares, so part of it goes to these codes and is dropped at the end by filter_df_by_nuts2 (only the print
    # "NUTS2 not in list with non-zero value"); the shares of the other NUTS2 are not renormalised:
    #   BA00 = country code (NUTS 2024: BA01, BA02, BA03), 15 plants, 2000 MW -> no BA hydro in the output
    #        (Eurostat 2023 lost: Lakes 1842 MW, Pump 420 MW)
    #   PT16 = Centro of NUTS 2021 (now PT19 / PT1D), 12 plants, 848 MW, e.g. Aguieira, Castelo do Bode, Cabril
    #   PT18 = Alentejo of NUTS 2021 (now PT1C / PT1D), 4 plants, 732 MW, e.g. Alqueva, Fratel, Belver
    #        -> PT hydro only in PT11 (Eurostat 2023 lost: Lakes 615 MW, Pump 796 MW, ROR 460 MW)
    #   In total about 4.1 GW of hydro.
    # Fix: put each of the 31 plants in its NUTS 2024 region with the coordinates of the GEM hydropower tracker
    # (res/Global-Hydropower-Tracker-April-2025.xlsx has 18 of them, about 3.26 GW; the 13 small ones, about 320 MW,
    # from powerplants.csv or by hand) and write the result here per plant (HPPP id -> NUTS2).
    # Also: the Eurostat run-of-river of BA is 0, so all its pure hydro is Lakes (like FR / NL in hydro_ror_fixed_mw).
    # hydro units whose plants spread the total when a country has no plant of its own unit
    hydro_related_units = {"Lakes": ("ROR",), "ROR": ("Lakes",), "Pump": ("Lakes", "ROR")}

    # 1. TOTALS PER COUNTRY ___
    # Eurostat
    eurostat_res = read_eurostat_extract(eurostat_file, eurostat_other_sheets, country_names, iso2_aliases)
    eurostat_hydro = read_eurostat_extract(eurostat_hydro_file, eurostat_other_sheets, country_names, iso2_aliases)
    eurostat_nuclear = read_eurostat_extract(nuclear_eurostat_file, nuclear_other_sheets, country_names, iso2_aliases)
    wind_solar_totals = eurostat_unit_totals(eurostat_res, wind_solar_products, year)
    wind_solar_totals = set_national_totals(wind_solar_totals, uk_res_gw, "UK")
    wind_solar_totals = set_national_totals(wind_solar_totals, {"Sol_PV": sum(no_solar_mw.values()) / 1000}, "NO")
    hydro_totals = eurostat_hydro_totals(eurostat_hydro, hydro_products, year, hydro_ror_fixed_mw, hydro_pure_as_ror)
    geothermal_totals = value_latest_year(eurostat_values(eurostat_res, [geothermal_product]), year)
    nuclear_totals = eurostat_nuclear_totals(eurostat_nuclear, nuclear_plus, nuclear_minus, year)
    bio_totals = {
        fuel: eurostat_bio_totals(eurostat_res, cfg["eurostat"], cfg["year_rule"], year) for fuel, cfg in bio_fuels.items()
    }
    # IDEES
    idees_sheets = list(idees_gas_sheets.values()) + [idees_oil_sheet] + list(idees_thermal_sheets.values()) \
        + [idees_dh_sheet, idees_pv_sheet]
    idees = {cc: read_idees_file(xlsx, idees_sheets, year) for cc, xlsx in idees_country_files(idees_dir, idees_file)}
    idees_eu27_file = idees_dir / "EU27" / idees_file.format(cc="EU27")  # PV hours for the countries without a rate of use
    eu27_pv_hours = None
    if idees_eu27_file.exists():
        eu27 = {"EU27": read_idees_file(idees_eu27_file, [idees_pv_sheet], year)}
        eu27_pv_hours = idees_pv_hours(eu27, "EU27", idees_pv_sheet, idees_pv_rows)
    gas_totals = idees_gas_totals(idees, idees_gas_sheets, idees_gas_rows)
    oil_totals = idees_totals(idees, idees_oil_sheet, idees_oil_rows)
    solids_totals = {setv: idees_totals(idees, sheet, idees_solids_rows) for setv, sheet in idees_thermal_sheets.items()}
    # CHP / PP split of the solids plants with a blank Set: IDEES (coal + lignite)
    solids_split = idees_chp_pp_split(idees, idees_thermal_sheets["CHP"], idees_thermal_sheets["PP"], idees_solids_rows)
    # bio CHP / PP split: energy balances (UK, NO) and IDEES
    nrg_bal = {cc: read_nrg_bal_sheet(nrg_bal_file, sheet) for cc, sheet in nrg_bal_sheets.items()}
    bio_splits = {
        fuel: bio_chp_pp_splits(idees, idees_thermal_sheets["CHP"], idees_thermal_sheets["PP"], cfg["idees_rows"], nrg_bal,
                                cfg["nrg_bal"], year, nrg_bal_total, nrg_bal_elec_only, nrg_bal_chp)
        for fuel, cfg in bio_fuels.items()
    }
    # batteries
    battery_totals = read_battery_totals(battery_totals_file, battery_sheet, battery_status_col, battery_country_col,
                                         battery_power_col, battery_status, country_names, iso2_aliases)
    # district heating: IDEES DistHeat (EU27) and the energy balances (UK, NO)
    dh_mapping = read_dh_mapping(dh_mapping_file, year, country_names, iso2_aliases)
    dh_direct_units = sorted({unit for balance in dh_balances.values() for unit in balance.get("direct", {})})
    dh_hours = dh_hours_by_unit(dh_mapping, list(dh_balance_units.values()), dh_direct_units, dh_default_hours)
    dh_totals = pd.concat(
        [idees_dh_capacity(idees, dh_mapping, idees_dh_sheet, *idees_dh_rows, idees_pv_sheet, idees_pv_rows, eu27_pv_hours)]
        + [balance_dh_capacity(cc, balance, ktoe_to_gwh, dh_efficiencies, dh_hours, dh_balance_units)
           for cc, balance in dh_balances.items()],
        ignore_index=True,
    )

    # 2. DISAGGREGATION: NUTS2 REGIONS AND POWERPLANTS.CSV ___
    nuts2_polys = read_nuts2_regions(nuts_file, nuts2_list_file, crs)
    offshore_polys = read_nuts2_regions(offshore_file, nuts2_list_file, crs)
    model_regions = set(nuts2_polys["NUTS_ID"]) | set(offshore_polys["NUTS_ID"])
    pp = read_powerplants(powerplants_csv, powerplants_country_columns, country_names, iso2_aliases)

    gas_plants = gas_plants_nuts2(pp, nuts2_polys, year, gas_fuel, gas_techs, gas_sets, gas_ocgt_also)
    oil_plants = plants_to_nuts2(select_plants(pp, (oil_fuel,), year), nuts2_polys)
    oil_fallback_plants = plants_to_nuts2(select_plants(pp, (oil_fallback_fuel,), year), nuts2_polys)
    solids_selected = select_plants(pp, solids_fuels, year)
    solids_plants = plants_to_nuts2(solids_selected.loc[solids_selected["Set"].isin(list(solids_units) + [""])],
                                    nuts2_polys, group_cols=("Set",))
    nuclear_selected = select_plants(pp, (nuclear_fuel,), nuclear_plants_year)
    nuclear_plants = plants_to_nuts2(nuclear_selected.loc[nuclear_selected["DateIn"].notna()], nuts2_polys)
    geothermal_plants = plants_to_nuts2(select_plants(pp, (geothermal_fuel,), year), nuts2_polys)
    battery_plants = battery_plants_nuts2(select_plants(pp, battery_fuels, year), nuts2_polys, battery_nearest_km)
    bio_plants = {fuel: select_plants(pp, (fuel,), year) for fuel in bio_fuels}
    uk_bio_plants = select_plants(pp, tuple(bio_fuels), year)
    uk_bio_plants = uk_bio_plants.loc[uk_bio_plants["NUTS0"] == uk_bio_country]
    enspreso_shares = read_enspreso_shares(enspreso_file, enspreso_sheet, enspreso_year, enspreso_bcom, nuts2_recode,
                                           model_regions, enspreso_top_n)
    dh_shares = read_dh_shares(population_file, pop_share_cols, hdd_file, hdd_overrides, nuts2_recode, model_regions)

    # 3. DISAGGREGATION: RES TRACKERS ___
    wind = read_gem_tracker(wind_file, wind_sheets, gem_region, gem_extra_countries, country_names, iso2_aliases)
    wind["units"] = wind["Installation Type"].fillna("Unknown").map(wind_installation_units)
    wind_plants = pd.concat([
        plants_in_regions(wind.loc[wind["units"] == "Wind_On"], nuts2_polys),
        plants_in_regions(wind.loc[wind["units"] == "Wind_Off"], offshore_polys),
    ], ignore_index=True)
    wind_plants = fill_nuts2_from_admin(move_to_own_country(wind_plants), gem_admin_cols, "Country/Area")
    solar = read_gem_tracker(solar_file, solar_sheets, gem_region, gem_extra_countries, country_names, iso2_aliases)
    solar["units"] = solar["Technology Type"].map(solar_technology_units)
    solar_plants = fill_nuts2_from_admin(move_to_own_country(plants_in_regions(solar, nuts2_polys)), gem_admin_cols,
                                         "Country/Area")
    wind_operating = operating_plants(wind_plants, gem_status)
    solar_operating = operating_plants(solar_plants, gem_status)
    # Norway: solar shares from the capacities per NUTS2 of feedback.py (the GEM solar tracker has no data)
    solar_shares = replace_shares(nuts2_shares(solar_operating), no_solar_mw, "NO", "Sol_PV")
    tracker_shares = pd.concat([nuts2_shares(wind_operating), solar_shares], ignore_index=True)

    hydro_plants = read_hppp(hppp_file, hppp_sheet, hppp_type_units, hppp_nuts2_fixes)
    # UK hydro (no Eurostat): ROR + Lakes of the national statistics split with the HPPP mix of the UK
    uk_hydro_gw_by_unit = (hydro_mix(hydro_plants, "UK") * uk_hydro_gw).to_dict() | {"Pump": uk_pumped_gw}
    hydro_totals = set_national_totals(hydro_totals, uk_hydro_gw_by_unit, "UK")
    hydro_shares = fill_missing_hydro_shares(nuts2_shares(hydro_plants), hydro_totals, hydro_plants, hydro_related_units)

    # 4. ALLOCATION: TOTALS SPREAD OVER THE NUTS2 ___
    gas = to_output(allocate_gas(gas_plants, gas_totals, nuts2_polys, gas_other_tech, gas_other_set, gas_units,
                                 not_scaled_to_idees), year)
    oil = to_output(allocate_oil(oil_plants, oil_fallback_plants, oil_totals, nuts2_polys, not_scaled_to_idees, oil_unit), year)
    nuclear = to_output(allocate_nuclear(nuclear_plants, nuclear_totals, nuts2_polys, nuclear_unit), year)
    solids = to_output(allocate_solids(solids_plants, solids_totals, solids_split, nuts2_polys, solids_units), year)
    # bio: Eurostat totals for every country but the UK; UK: DUKES totals spread with its plants (uk_bio_steps)
    bio = to_output(pd.concat([
        allocate_bio_fuel(bio_totals[fuel].drop(uk_bio_country, errors="ignore"), bio_splits[fuel], bio_plants[fuel],
                          cfg["fallback"], enspreso_shares, nuts2_polys, bio_sets, bio_units)
        for fuel, cfg in bio_fuels.items()
    ] + [allocate_uk_bio(uk_bio_plants, nuts2_polys, uk_bio_totals_mw, uk_bio_min_mw, uk_bio_units)],
        ignore_index=True), year)
    geothermal = to_output(allocate_totals(geothermal_plants, geothermal_totals, nuts2_polys, "drop", geothermal_unit), year)
    batteries = to_output(allocate_totals(battery_plants, battery_totals, nuts2_polys, "drop", battery_unit), year)
    dh = to_output(allocate_dh(dh_totals, dh_shares), year)

    res = pd.concat([
        allocate_res(tracker_shares, wind_solar_totals, year, model_countries),
        allocate_res(hydro_shares, hydro_totals, year, model_countries),
    ], ignore_index=True)
    # France: solar and wind from the regional statistics of feedback.xlsx (FR_res_cap)
    res_plants = pd.concat([wind_operating, solar_operating], ignore_index=True)[["NUTS2", "units", "MW"]]
    if apply_feedback:
        res = feedback.apply_fr_res_feedback(
            res,
            res_plants.rename(columns={"NUTS2": "NUTS_ID", "units": "UNIT", "MW": feedback.CAP_COL}),
            wind_solar_totals.rename(columns={"units": "UNIT", "MW": feedback.CAP_COL}),
            year,
        )
    res = res.rename(columns={"Value": "value"})

    # 5. MERGE, FEEDBACK AND OUTPUT ___
    capacity_by_tech = {
        "gas": gas, "oil": oil, "nuclear": nuclear, "bio": bio, "geothermal": geothermal,
        "batteries": batteries, "dh": dh, "res": res, "solids": solids,
    }
    merged = merge_base_capacity(capacity_by_tech, model_countries)
    with_feedback = merged
    if apply_feedback:
        with_feedback = feedback.apply_capacity_feedback(merged, model_regions, year)
    in_nuts2_list = filter_df_by_nuts2(with_feedback, nuts2_list_file, region_column="r", value_column="value")
    sorted_capacity = drop_zeros_and_sort(in_nuts2_list)
    country_capacity = select_country(sorted_capacity, country)
    write_output(country_capacity, output_name)

