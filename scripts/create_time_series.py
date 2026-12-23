# GeoMEC © 2025 by WSP Hellas (formerly E3Modelling)
# SPDX-License-Identifier: AGPL-3.0-or-later

import dataclasses
import glob
import json
import os

import numpy as np
import pandas as pd
import pycountry
from tsam.api import aggregate
from tsam.config import ClusterConfig, SegmentConfig


# %% Hourly data and representative days
national_cf_types = ["pv_national_current", "wind_offshore_current", "wind_onshore_current"]
# column used when a country has no <country>_<cf type> column in the ninja file
# (no offshore fallback: a country without wind_offshore_current, e.g. Italy, has no offshore in the clustering)
cf_fallbacks = {"wind_onshore_current": "wind_national_current"}
# Demand of the countries that are not in load_profiles (the North Sea / Lombardy files): ENTSO-E
# Power Statistics, Monthly Hourly Load Values (entsoe.eu/data/power-stats), one year, UTC.
# Model code -> ENTSO-E code where they differ (the model uses the NUTS codes UK and EL).
entsoe_code_aliases = {"UK": "GB", "EL": "GR"}
# a country with more missing hours than this share in the ENTSO-E file is not used
entsoe_max_missing_share = 0.05


def normalize_df(df):
    # Every column divided by its maximum (columns of zeros stay zero).
    return df.div(df.max().replace(0, 1), axis="columns").fillna(0)


# exact date formats tried after ISO: month first and day first, with or without seconds / time
month_first_formats = [f"%m{sep}%d{sep}{year}{time}" for sep in "/-." for year in ("%Y", "%y")
                       for time in (" %H:%M:%S", " %H:%M", "")]
day_first_formats = [f"%d{sep}%m{sep}{year}{time}" for sep in "/-." for year in ("%Y", "%y")
                     for time in (" %H:%M:%S", " %H:%M", "")]


def read_with_formats(unique_text, formats):
    # The first format that reads every value exactly, as (format, dates), or (None, None).
    for date_format in formats:
        parsed = pd.to_datetime(unique_text, format=date_format, errors="coerce")
        if parsed.notna().all():
            return date_format, parsed
    return None, None


def parse_datetimes(values, what):
    text = pd.Series(values).astype(str).str.strip()
    unique_text = pd.Series(text.unique())      # long files repeat every time; read each one once
    examples = unique_text.head(5).tolist()
    parsed = pd.to_datetime(unique_text, format="ISO8601", errors="coerce")
    if parsed.isna().any():
        month_first, month_first_dates = read_with_formats(unique_text, month_first_formats)
        day_first, day_first_dates = read_with_formats(unique_text, day_first_formats)
        if month_first and day_first:
            raise ValueError(f"{what}: the dates can be read both as month/day and as day/month "
                             f"({month_first} or {day_first}), the order cannot be known. Examples: {examples}")
        if not (month_first or day_first):
            raise ValueError(f"{what}: the dates are not year-month-day, month/day/year or day/month/year. "
                             f"Examples: {examples}")
        parsed = month_first_dates if month_first else day_first_dates
    dates = text.map(dict(zip(unique_text, parsed)))
    jumps = dates.diff() > pd.Timedelta(hours=2)
    if jumps.any():
        i = int(np.flatnonzero(jumps.to_numpy())[0])
        raise ValueError(f"{what}: the time jumps forward from {text.iloc[i - 1]!r} to {text.iloc[i]!r} "
                         f"(rows {i} and {i + 1}); check the dates of the file.")
    return dates


def remove_isolated_spikes(df, what, factor=1.8):
    """
    One-hour errors in hourly data: a value more than factor times both neighbouring hours,
    or less than 1/factor of both, is replaced by the mean of the two neighbours. Demand
    does not jump by 80% for one hour and back; such hours are data errors (e.g. Denmark,
    22/10/2024 14:00: 9070 MW between 4856 and 4830 MW) and would become the annual peak
    that the demand is divided by. df must be sorted in time. Prints every replaced hour.
    """
    df = df.copy()
    for col in df.columns:
        values = pd.to_numeric(df[col], errors="coerce").astype(float)
        before, after = values.shift(1), values.shift(-1)
        up = (values > factor * before) & (values > factor * after)
        down = (values * factor < before) & (values * factor < after)
        spikes = (before > 0) & (after > 0) & (up | down)
        for i in np.flatnonzero(spikes.to_numpy()):
            print(f"WARNING {what} {col}: {df.index[i]} = {values.iloc[i]:.6g} between "
                  f"{before.iloc[i]:.6g} and {after.iloc[i]:.6g}, replaced by "
                  f"{(before.iloc[i] + after.iloc[i]) / 2:.6g}.")
        df[col] = values.where(~spikes, (before + after) / 2)
    return df


def load_time_series_ntnu(ntnu_load_profiles, base_year):
    """
    Hourly demand divided by its annual peak. Two formats: Italy (columns Datetime, nr, load:
    the NUTS2 regions are summed to IT) or one column per country with the time in the first
    column. 29 February is removed, the dates are moved to base_year and one-hour spikes removed.
    """
    load_raw = pd.read_csv(ntnu_load_profiles, sep=None, engine="python")
    load_raw.columns = load_raw.columns.astype(str).str.strip()
    if {"Datetime", "nr", "load"}.issubset(load_raw.columns):
        load_raw["Datetime"] = parse_datetimes(load_raw["Datetime"], "Demand (Italy)")
        load_raw["load"] = pd.to_numeric(load_raw["load"], errors="coerce").fillna(0)
        load_prof = load_raw.groupby("Datetime")["load"].sum().to_frame(name="IT")
    else:
        time_column = load_raw.columns[0]
        load_prof = load_raw.drop(columns=[time_column]).apply(pd.to_numeric, errors="coerce")
        load_prof.index = parse_datetimes(load_raw[time_column], "Demand")
    load_prof = load_prof[~((load_prof.index.month == 2) & (load_prof.index.day == 29))]
    load_prof.index = load_prof.index.map(lambda timestamp: timestamp.replace(year=int(base_year)))
    load_prof = load_prof.groupby(level=0).mean()      # sorted in time, one row per hour
    load_prof = remove_isolated_spikes(load_prof, "Demand")
    if len(load_prof) != 8760:
        raise ValueError(f"The demand has {len(load_prof)} hours, not 8760: check {ntnu_load_profiles}.")
    return normalize_df(load_prof)


def read_entsoe_load(entsoe_load):
    """
    Hourly load per country (MW) from ENTSO-E, one column per ENTSO-E country code. Two formats:
    the Power Statistics file monthly_hourly_load_values_<year>.csv (one row per country and
    hour: DateUTC, CountryCode, Value_ScaleTo100 or Value) or one column per country with the
    time in the first column.
    """
    raw = pd.read_csv(entsoe_load)
    raw.columns = raw.columns.astype(str).str.strip()
    if {"DateUTC", "CountryCode"}.issubset(raw.columns):
        value_column = "Value_ScaleTo100" if "Value_ScaleTo100" in raw.columns else "Value"
        raw["DateUTC"] = pd.to_datetime(raw["DateUTC"].astype(str).str.strip(), format="%d-%m-%Y %H:%M")
        raw[value_column] = pd.to_numeric(raw[value_column], errors="coerce")
        return raw.pivot_table(index="DateUTC", columns="CountryCode", values=value_column, aggfunc="mean")
    time_column = raw.columns[0]
    load = raw.drop(columns=[time_column]).apply(pd.to_numeric, errors="coerce")
    load.index = parse_datetimes(raw[time_column], "ENTSO-E demand")
    return load


def fill_missing_hours(series, what):
    """
    Missing hours of an hourly demand series: gaps of up to 3 hours are interpolated, longer
    gaps take the same hour one week before (else one week after, then two weeks), so a
    missing day keeps the shape of a day. Prints how many hours were filled.
    """
    missing = series.isna()
    if not missing.any():
        return series
    gap_length = missing.groupby(series.notna().cumsum()).transform("sum")
    filled = series.interpolate(method="time", limit_area="inside").where(missing & (gap_length <= 3), series)
    for days in (7, -7, 14, -14):
        filled = filled.fillna(series.shift(freq=pd.Timedelta(days=days)).reindex(series.index))
    filled = filled.interpolate(method="time", limit_direction="both")
    print(f"WARNING {what}: {int(missing.sum())} missing hours filled "
          f"(longest gap {int(gap_length[missing].max())} hours).")
    return filled


def load_time_series_entsoe(entsoe_load, countries, base_year):
    """
    Hourly demand of the countries divided by its annual peak, from the ENTSO-E file. The model
    codes UK and EL are looked up as GB and GR. A country with more than entsoe_max_missing_share
    of the hours missing is left out (e.g. GB in 2023, published only in part after Brexit);
    shorter gaps are filled. 29 February is removed, the dates are moved to base_year and
    one-hour spikes removed. Countries not in the file are not in the result.
    """
    load = read_entsoe_load(entsoe_load)
    year = int(load.index.year.value_counts().idxmax())
    full_year = pd.date_range(f"{year}-01-01", f"{year}-12-31 23:00", freq="h")
    load = load.groupby(level=0).mean().reindex(full_year)
    profiles = {}
    for country in countries:
        code = country if country in load.columns else entsoe_code_aliases.get(country)
        if code not in load.columns:
            continue
        series = load[code]
        if series.isna().mean() > entsoe_max_missing_share:
            print(f"WARNING: {code} has data for only {int(series.notna().sum())} of {len(series)} hours "
                  f"in the ENTSO-E file, not used.")
            continue
        profiles[country] = fill_missing_hours(series, f"ENTSO-E demand {code}")
    if not profiles:
        return pd.DataFrame()
    load_prof = pd.DataFrame(profiles)
    load_prof = load_prof[~((load_prof.index.month == 2) & (load_prof.index.day == 29))]
    load_prof.index = load_prof.index.map(lambda timestamp: timestamp.replace(year=int(base_year)))
    load_prof = remove_isolated_spikes(load_prof, "ENTSO-E demand")
    print(f"Demand from the ENTSO-E file ({year}): {', '.join(load_prof.columns)}")
    return normalize_df(load_prof)


def country_name_to_iso2_dynamic(name):
    # Country name or code -> two-letter code, UK for the United Kingdom as in the model.
    name = str(name).strip()
    if len(name) == 2 and name.isalpha():
        return name.upper()
    try:
        code = pycountry.countries.lookup(name).alpha_2
    except LookupError:
        print(f"WARNING: {name} is not a country name, column kept as it is.")
        return name
    return "UK" if code == "GB" else code


def rename_demand_columns_to_codes(dem_prof):
    return dem_prof.rename(columns=country_name_to_iso2_dynamic)


def filter_columns_cp(df, countries, cf_type):
    # The columns <country>_<cf type> of the selected countries and capacity factor types.
    df = df.loc[:, df.columns.str.contains("|".join(countries))]
    return df.loc[:, df.columns.str.contains("|".join(cf_type))]


def average_time_series(df, base_year):
    # Multi-year hourly data -> one year of 8,760 hours (mean of every hour of the year, 29 February removed).
    data_no_leap = df[~((df.index.month == 2) & (df.index.day == 29))]
    typical_year = data_no_leap.groupby([data_no_leap.index.month, data_no_leap.index.day,
                                         data_no_leap.index.hour]).mean()
    typical_year.index = pd.date_range(f"{base_year}-01-01", periods=len(typical_year), freq="h")
    return typical_year


def rename_cf_country_codes(columns):
    # The ninja file uses GB for the United Kingdom, the model UK: GB_pv_national_current -> UK_pv_national_current.
    return ["UK_" + c[3:] if c.startswith("GB_") else c for c in map(str, columns)]


def add_missing_cf_columns(cf_df, countries, cf_type):
    """
    Some countries have no <country>_wind_onshore_current in the ninja file: Italy has only
    wind_national_current (today's fleet, almost all onshore). The missing column is filled
    from cf_fallbacks, under the usual name. Italy has no offshore wind today, so its
    offshore is left out of the clustering.
    """
    cf_df = cf_df.copy()
    for country in countries:
        for cf in cf_type:
            target = f"{country}_{cf}"
            if target in cf_df.columns or cf not in cf_fallbacks:
                continue
            source = f"{country}_{cf_fallbacks[cf]}"
            if source in cf_df.columns:
                cf_df[target] = cf_df[source]
            else:
                print(f"WARNING: {target} is not in the capacity factor file and neither is {source}.")
    return cf_df


def load_capacity_factors(ninja_cf, countries, cf_type, base_year):
    # National capacity factors of the selected countries (ninja file), one year of 8,760 hours.
    cf_df = pd.read_csv(ninja_cf, parse_dates=["time"]).set_index("time")
    cf_df.columns = rename_cf_country_codes(cf_df.columns)
    cf_df = add_missing_cf_columns(cf_df, countries, cf_type)
    return filter_columns_cp(average_time_series(cf_df, base_year), countries, cf_type)


def segment_lengths(n_segments, n_hours=24):
    # Hours in each segment of a day, e.g. 8 segments -> [3]*8, 5 segments -> [5, 5, 5, 5, 4].
    return [len(b) for b in np.array_split(np.arange(n_hours), n_segments)]


def fix_segments(result, df, n_segments):
    # The same equal segments in every representative day (e.g. 8 segments of 3 hours).
    clustering = result.clustering
    durations = tuple(segment_lengths(n_segments, clustering.n_timesteps_per_period))
    assignments = tuple(np.repeat(np.arange(n_segments), durations).tolist())
    fixed = dataclasses.replace(clustering,
                                segment_assignments=(assignments,) * clustering.n_clusters,
                                segment_durations=(durations,) * clustering.n_clusters)
    return fixed.apply(df)


def cluster_representative_days(df_combined, n_representative_days, n_segments):
    # k-medoids representative days (tsam) with equal segments. Returns the tsam result and the days per cluster.
    result = aggregate(
        df_combined,
        n_clusters=n_representative_days,
        period_duration="1D",
        temporal_resolution="1h",
        cluster=ClusterConfig(method="kmedoids", representation="medoid"),
        segments=SegmentConfig(n_segments=n_segments, representation="mean"))
    result = fix_segments(result, df_combined, n_segments)
    return result, result.cluster_counts


def extract_representatives_with_h(result):
    # Values of the representative days, one row per time step h = 1 ... K*S.
    reps = result.cluster_representatives.reset_index()
    reps = reps.drop(columns=["level_0", "level_1", "Segment Step", "Segment Duration", "Period", "TimeStep"],
                     errors="ignore")
    reps.insert(0, "h", np.arange(1, len(reps) + 1))
    return reps


def create_frequency_map(cluster_weights_dict, n_segments):
    """
    Time step h, its representative day and fh = days in the cluster x hours of the segment
    (same split as fix_segments: a 5-segment day gets 5, 5, 5, 5, 4 hours).
    """
    weights = pd.DataFrame(cluster_weights_dict.items(), columns=["day", "freq"])
    weights["day"] = weights["day"].astype(int) + 1
    frequency_map = weights.loc[weights.index.repeat(n_segments)].reset_index(drop=True)
    frequency_map["h"] = np.arange(1, len(frequency_map) + 1)
    frequency_map["fh"] = frequency_map["freq"].astype(float) * np.tile(segment_lengths(n_segments), len(weights))
    return frequency_map[["h", "day", "fh"]]


def country_codes(values):
    # Country codes from config.yaml; YAML reads an unquoted NO (Norway) as False, turned back into "NO".
    return ["NO" if value is False else str(value).strip() for value in values]


def load_clustering_input(load_profiles, entsoe_load, ninja_cf, countries, base_year):
    """
    The hourly data the representative days are selected from (8,760 hours of base_year):
    the demand of every country divided by its annual peak and the national capacity
    factors. The demand comes from load_profiles (the North Sea / Lombardy files, optional);
    the countries that are not in it come from the ENTSO-E file. Returns the demand and the
    demand together with the capacity factors.
    """
    if load_profiles:
        dem_prof = rename_demand_columns_to_codes(load_time_series_ntnu(load_profiles, base_year))
    else:
        dem_prof = pd.DataFrame(index=pd.date_range(f"{base_year}-01-01", periods=8760, freq="h"))
    missing = [c for c in countries if c not in dem_prof.columns]
    if missing and entsoe_load:
        dem_prof = dem_prof.join(load_time_series_entsoe(entsoe_load, missing, base_year), how="left")
    for c in countries:
        if c not in dem_prof.columns:
            print(f"WARNING: {c} is not in the demand files, demand set to 0.")
            dem_prof[c] = 0.0
    dem_prof = dem_prof[countries]
    cf_prof = load_capacity_factors(ninja_cf, countries, national_cf_types, base_year)
    return dem_prof, pd.concat([dem_prof, cf_prof], axis=1).fillna(0)


# %% Model inputs

def save_time_mapping_files(cluster_weights_dict, save_path, n_segments):
    # h.csv, day.csv, fh.csv and maphday.csv: the time structure of the model.
    frequency_map = create_frequency_map(cluster_weights_dict, n_segments)
    frequency_map[["h"]].to_csv(os.path.join(save_path, "h.csv"), index=False)
    frequency_map[["day"]].drop_duplicates().to_csv(os.path.join(save_path, "day.csv"), index=False)
    frequency_map[["h", "fh"]].to_csv(os.path.join(save_path, "fh.csv"), index=False)
    frequency_map[["h", "day"]].to_csv(os.path.join(save_path, "maphday.csv"), index=False)


def create_demand_time_series_long(typical_day_all, demand_columns):
    # Demand per country (nr) and time step (h), normalised to the annual peak (GAMS dem_patt).
    return typical_day_all[["h"] + list(demand_columns)].melt(id_vars=["h"], var_name="nr", value_name="Value")


def downsample_df_from_existing_clustering(df, clustering):
    # Hourly data of one year -> values of the representative days (same days and segments).
    return extract_representatives_with_h(clustering.apply(df.fillna(0)))


def prepare_cross_border_datetime(flows, base_year):
    """
    Time of every row of the cross-border flows: from the column datetime (time-zone offset
    removed) or from the hour number h / hour (from 0 or 1). 29 February is removed and the
    dates are moved to base_year.
    """
    flows = flows.copy()
    if "datetime" in flows.columns:
        # keep only "YYYY-MM-DD HH:MM:SS" (drops any time-zone part: +01:00, +0100, +01, Z);
        # rows in another format: only a final +HH:MM or Z is removed
        raw = flows["datetime"].astype(str).str.strip()
        text = raw.str.extract(r"(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2})", expand=False)
        other = text.isna()
        text[other] = raw[other].str.replace(r"([+-]\d{2}:\d{2}|Z)$", "", regex=True).str.strip()
        flows["datetime"] = parse_datetimes(text, "Cross-border flows")
    else:
        hours = pd.to_numeric(flows["h" if "h" in flows.columns else "hour"])
        if hours.min() == 1:
            hours = hours - 1
        flows["datetime"] = pd.Timestamp(f"{base_year}-01-01") + pd.to_timedelta(hours, unit="h")
    flows = flows[~((flows["datetime"].dt.month == 2) & (flows["datetime"].dt.day == 29))].copy()
    flows["datetime"] = flows["datetime"].map(lambda d: d.replace(year=int(base_year)))
    return flows


def run_cross_border_downsampling(cross_border_flows, base_year, clustering, save_path):
    """
    netimports_bz_GW.csv: net imports with non-modelled countries per connection and time
    step, in GW (input in MW). Missing hours are 0. A connection given in both directions is
    downsampled once and the reverse direction gets the opposite sign.
    """
    flows = pd.read_csv(cross_border_flows)
    flows.columns = flows.columns.astype(str).str.strip()
    flows = prepare_cross_border_datetime(flows, base_year)
    flows["value"] = pd.to_numeric(flows["value"], errors="coerce").fillna(0)
    full_year = pd.date_range(f"{base_year}-01-01", periods=8760, freq="h")
    series = {}
    for (source, target), connection in flows.groupby(["source", "target"]):
        values = connection.groupby("datetime")["value"].mean()
        missing = len(full_year.difference(values.index))
        if missing:
            print(f"WARNING: {source}->{target} has no data for {missing} of the 8760 hours, set to 0.")
        series[(source, target)] = values.reindex(full_year, fill_value=0).to_frame("value")

    downsampled, done = [], set()
    for (source, target), values in series.items():
        if (source, target) in done:
            continue
        flow = downsample_df_from_existing_clustering(values, clustering)
        flow = flow.assign(source=source, target=target, dist="Elec_node", t=base_year, value=flow["value"] * 1e-3)
        flow = flow[["source", "target", "dist", "h", "t", "value"]]
        downsampled.append(flow)
        done.add((source, target))
        if (target, source) in series:
            mismatch = (values["value"] + series[(target, source)]["value"]).abs().max()
            if mismatch > 1e-6:
                print(f"WARNING: {source}->{target} and {target}->{source} are not exact opposites "
                      f"(max |sum| = {mismatch:.6g} MW); {source}->{target} is used for both.")
            downsampled.append(flow.assign(source=target, target=source, value=-flow["value"]))
            done.add((target, source))
    pd.concat(downsampled, ignore_index=True).to_csv(os.path.join(save_path, "netimports_bz_GW.csv"), index=False)


def save_cf_xlsx_with_index(df, folder_path, file_name, data_sheet_name, par_name):
    # NUTS2 capacity factors as xlsx with an Index sheet for GDXXRW (parameter par_name).
    index_sheet = pd.DataFrame([["", "", "", "RDIM", "CDIM"],
                                ["PAR", par_name, f"{data_sheet_name}!A1", 1, 1]])
    with pd.ExcelWriter(os.path.join(folder_path, f"{file_name}.xlsx"), engine="openpyxl") as writer:
        index_sheet.to_excel(writer, sheet_name="Index", index=False, header=False)
        df.to_excel(writer, sheet_name=data_sheet_name, index=False)


def detect_time_column(df, file):
    # The time column of a capacity factor file: time, datetime, timestamp, date or hour.
    names = ["time", "datetime", "timestamp", "date", "hour"]
    lower = {c.lower(): c for c in df.columns}
    for name in names:
        if name in lower:
            return lower[name]
    for c in df.columns:
        if any(name in c.lower() for name in names):
            return c
    raise ValueError(f"No time/hour/datetime column found in {file}. Columns: {list(df.columns)}")


def set_cf_datetime_index(df, time_col, base_year, file):
    # Time index from an hour number (from 0 or 1) or from dates.
    hours = pd.to_numeric(df[time_col], errors="coerce")
    if "hour" in time_col.lower() and hours.notna().all():
        if hours.min() == 1:
            hours = hours - 1
        index = pd.Timestamp(f"{base_year}-01-01") + pd.to_timedelta(hours, unit="h")
    else:
        index = parse_datetimes(df[time_col], f"{os.path.basename(str(file))}, column {time_col}")
    df = df.drop(columns=[time_col])
    df.index = index
    return df


def file_picker_local(folder, file_type, substring):
    files = glob.glob(os.path.join(folder, f"*{file_type}"))
    return [file for file in files if substring.lower() in os.path.basename(file).lower()]


def join_cf_files(files, base_year):
    # Capacity factor files side by side, each one averaged to one year of 8,760 hours.
    if not files:
        raise FileNotFoundError("No capacity factor files found.")
    years = []
    for file in files:
        df = pd.read_csv(file, sep=None, engine="python")
        df.columns = df.columns.astype(str).str.strip()
        df = set_cf_datetime_index(df, detect_time_column(df, file), base_year, file)
        years.append(average_time_series(df.apply(pd.to_numeric, errors="coerce"), base_year))
    return pd.concat(years, axis=1)


def load_nuts2_pv_cf(cf_folder, base_year):
    # PV files: name with Solar (or else nuts2).
    files = file_picker_local(cf_folder, ".csv", "Solar") or file_picker_local(cf_folder, ".csv", "nuts2")
    return join_cf_files(files, base_year)


def load_nuts2_wind_cf(cf_folder, base_year):
    # Wind files: name with Wind and onshore / offshore.
    files = file_picker_local(cf_folder, ".csv", "Wind")
    onshore = join_cf_files([f for f in files if "onshore" in os.path.basename(f).lower()], base_year)
    offshore = join_cf_files([f for f in files if "offshore" in os.path.basename(f).lower()], base_year)
    return onshore, offshore


def load_expected_nuts2_list(reference_file, countries):
    # The NUTS2 regions of the selected countries: column nr of the annual demand file.
    codes = pd.read_csv(reference_file)["nr"].dropna().astype(str).str.strip()
    return sorted({c for c in codes if len(c) >= 4 and c.startswith(tuple(countries))})


def align_cf_to_expected_nuts(df, expected_nuts2):
    # One column per expected NUTS2 region, in that order; regions missing in the file are 0.
    return df.loc[:, ~df.columns.duplicated()].reindex(columns=expected_nuts2, fill_value=0.0)


def downsample_nuts_cf(cf_folder, clustering, save_path, base_year, expected_nuts2):
    # NUTS2 PV, onshore and offshore wind capacity factors with the same representative days and segments.
    onshore, offshore = load_nuts2_wind_cf(cf_folder, base_year)
    for df, file_name, sheet, par_name in [
            (load_nuts2_pv_cf(cf_folder, base_year), "pv_capacity_factors_nuts2", "pv_capacity_factors_nuts2",
             "pv_capfac_h"),
            (onshore, "wind_onshore_capacity_factors_nuts2", "wo", "wo_capfac_h"),
            (offshore, "wind_offshore_capacity_factors_nuts2", "wf", "wf_capfac_h")]:
        downsampled = downsample_df_from_existing_clustering(align_cf_to_expected_nuts(df, expected_nuts2),
                                                             clustering)
        save_cf_xlsx_with_index(downsampled, save_path, file_name, sheet, par_name)


# carriers of the buildings data and their name in the model (Sys)
building_carriers = {"Electricity": "Elec", "Heat": "Heat", "Hydrogen": "H2"}


def load_building_demand(file_path, base_year):
    """
    Hourly demand of the buildings of one NUTS2 region (one json file per region, one table
    per building type): all building types added up, one column per carrier of
    building_carriers. 29 February is removed and the dates are moved to base_year.
    """
    with open(file_path) as file:
        data = json.load(file)
    demand = sum(pd.DataFrame(list(hours.values())).set_index("Datetime")[list(building_carriers)]
                 for hours in data.values())
    demand.index = pd.to_datetime(demand.index)
    demand = demand[~((demand.index.month == 2) & (demand.index.day == 29))]
    demand.index = demand.index.map(lambda timestamp: timestamp.replace(year=int(base_year)))
    return demand


def create_buildings_demand_profiles(buildings_data, countries, base_year, clustering, save_path):
    """
    buildings_demand_profiles.csv (GAMS dem_build_patt): demand of the buildings per carrier
    (Sys), time step (h) and NUTS2 region (nr), divided by its annual peak, with the same
    representative days and segments as the other model inputs.
    """
    files = sorted(f for f in glob.glob(os.path.join(buildings_data, "**", "*.json"), recursive=True)
                   if os.path.basename(f)[:2] in countries)
    profiles = []
    for file in files:
        demand = normalize_df(load_building_demand(file, base_year))
        profile = downsample_df_from_existing_clustering(demand, clustering).rename(columns=building_carriers)
        profile = profile.melt(id_vars="h", var_name="Sys", value_name="Value")
        profile["nr"] = os.path.splitext(os.path.basename(file))[0]
        profiles.append(profile[["Sys", "h", "nr", "Value"]])
    pd.concat(profiles, ignore_index=True).to_csv(os.path.join(save_path, "buildings_demand_profiles.csv"),
                                                  index=False)


def create_time_series(load_profiles, entsoe_load, ninja_cf, cf_folder, cross_border_flows, annual_demand,
                       buildings_data, countries, base_year, n_representative_days, n_segments, output_dir):
    # Selects the representative days and writes the model inputs in output_dir.
    dem_prof, df_combined = load_clustering_input(load_profiles, entsoe_load, ninja_cf, countries, base_year)
    result, weights = cluster_representative_days(df_combined, n_representative_days, n_segments)
    save_time_mapping_files(weights, output_dir, n_segments)
    demand_time_series = create_demand_time_series_long(extract_representatives_with_h(result), dem_prof.columns)
    demand_time_series.to_csv(os.path.join(output_dir, "demand_time_series.csv"), index=False)
    run_cross_border_downsampling(cross_border_flows, base_year, result.clustering, output_dir)
    downsample_nuts_cf(cf_folder, result.clustering, output_dir, base_year,
                       load_expected_nuts2_list(annual_demand, countries))
    create_buildings_demand_profiles(buildings_data, countries, base_year, result.clustering, output_dir)


# %% Run

if __name__ == "__main__":
    # Paths____________________________________________
    # load_profiles (North Sea / Lombardy demand) is optional: the countries not in it, or all
    # of them when it is left out, take their demand from entsoe_load
    load_profiles = getattr(snakemake.input, "load_profiles", None)
    entsoe_load = getattr(snakemake.input, "entsoe_load", None)
    ninja_cf = snakemake.input.ninja_cf
    cf_folder = snakemake.input.cf_folder
    cross_border_flows = snakemake.input.cross_border_flows
    annual_demand = snakemake.input.annual_demand
    buildings_data = snakemake.input.buildings_data
    output_dir = os.path.dirname(snakemake.output.h)

    # Parameters_______________________________________
    countries = country_codes(snakemake.params.countries)
    base_year = str(snakemake.params.base_year)
    n_representative_days = int(snakemake.wildcards.representative_days)
    n_segments = int(snakemake.wildcards.segments)

    create_time_series(load_profiles=load_profiles,
                       entsoe_load=entsoe_load,
                       ninja_cf=ninja_cf,
                       cf_folder=cf_folder,
                       cross_border_flows=cross_border_flows,
                       annual_demand=annual_demand,
                       buildings_data=buildings_data,
                       countries=countries,
                       base_year=base_year,
                       n_representative_days=n_representative_days,
                       n_segments=n_segments,
                       output_dir=output_dir)

# %%
