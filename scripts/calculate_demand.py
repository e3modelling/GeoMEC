# GeoMEC © 2025 by WSP Hellas (formerly E3Modelling)
# SPDX-License-Identifier: AGPL-3.0-or-later

import os
import re
import sys

import numpy as np
import openpyxl
import pandas as pd

import feedback
import _utils

import feedback
from _utils import create_map, filter_df_by_nuts2, adapt_scenario_names


input_scenario = snakemake.wildcards.scenario
scenario = adapt_scenario_names(input_scenario)

selected_country = snakemake.params.countries # None -> all countries | a NUTS prefix (e.g. "IT", "EL", "UK") -> only that country
apply_feedback = True           # True -> regional statistics of feedback.py (NO, FR, IT)
use_adj_projections = True      # True -> projections with electricity adjustment | False -> raw projections

proj_years = ["2025", "2030", "2035", "2040", "2045", "2050", "2055", "2060"]
# Heat sectors (NUTS2) and the GENeSYS-MOD variable whose growth drives each one.
# "__CONST__" = kept constant across years (= base-year value).
heat_growth_var = {
    "Final Energy|Industry|Heat": "Final Energy|Industry",                                  # IndHeat
    "Final Energy|Residential and Commercial|Heat": "Final Energy|Residential and Commercial|Heat",  # BuildHeat
    "Final Energy|Agriculture|Heat": "__CONST__",                                           # AgriHeat (constant)
}

# Energy-sector heat -> national (NUTS0) EnSecHeat, base from Eurostat NRG_E/Heat,
# growth from Final Energy|Industry (same as IndHeat)
ensec_heat_var = "Final Energy|Energy Sector|Heat"        # IAMC var (GeoMEC: EnSecHeat)
ensec_heat_growth_var = "Final Energy|Industry"
ej_to_gwh = 1.0 / 3.6e-06

def adds_buildings_sectors(df):
    df.nrg_bal = df.nrg_bal.replace({'FC_OTH_HH_E': 'FC_BUI_E', 'FC_OTH_CP_E': 'FC_BUI_E'})
    df_grouped = df.groupby(['nrg_bal', 'siec', 'Region'], as_index=False).sum()
    return df_grouped


def group_carriers(df, components, base_year, agg_carrier):
    agg = (df[df['siec'].isin(components)]
           .groupby(['nrg_bal', 'Region'], as_index=False)[base_year].sum())
    agg['siec'] = agg_carrier
    agg = agg[["nrg_bal", "siec", "Region", base_year]]
    return agg


def aggregate_energy_forms(df, base_year):
    solid_bio_components = ['Primary solid biofuels', 'Charcoal', 'Renewable municipal waste', 'Non-renewable waste']
    liquid_bio_components = ['Pure biogasoline', 'Blended biogasoline', 'Pure biodiesels', 'Blended biodiesels',
                             'Pure bio jet kerosene', 'Blended bio jet kerosene', 'Other liquid biofuels']
    gas_components = ['Natural gas', 'Manufactured gases']
    solids_components = ['Solid fossil fuels', 'Peat and peat products']
    oil_components = ['Oil and petroleum products (excluding biofuel portion)', 'Oil shale and oil sands']
    solid_bio = group_carriers(df, solid_bio_components, base_year, 'Solid Biomass')
    liq_bio = group_carriers(df, liquid_bio_components, base_year, 'Liquid Biomass')
    gases = group_carriers(df, gas_components, base_year, 'Total Gases')
    solids = group_carriers(df, solids_components, base_year, 'Total Solids')
    oil_tot = group_carriers(df, oil_components, base_year, 'Total Oil')
    agg_df = pd.concat([df, solid_bio, liq_bio, gases, solids, oil_tot], ignore_index=True)
    return agg_df


def load_base_year_eurostat_demand(eurostat_demand, base_year, map_eurostat_IAMC):
    demand_eurostat = pd.read_csv(eurostat_demand)
    balances = ['FC_OTH_HH_E', 'FC_OTH_CP_E', 'FC_TRA_E', 'FC_IND_E', 'FC_OTH_AF_E']
    df_base = demand_eurostat.copy()
    df_base = df_base.loc[df_base.nrg_bal.isin(balances)].reset_index(drop=True)
    df_base = adds_buildings_sectors(df_base)
    df_base = df_base[['nrg_bal', 'siec', 'Region', base_year]]
    df_base = aggregate_energy_forms(df_base, base_year)
    df_base["Variable"] = df_base.apply(lambda r: map_eurostat_IAMC.get((r["nrg_bal"], r["siec"])), axis=1)
    df_base.dropna(subset=['Variable'], inplace=True)
    df_base.rename(columns={'Region': 'country'}, inplace=True)
    return df_base


def add_missing_carrier_shares(shares, shares_to_add):
    new_rows = []
    for idx, row in shares.iterrows():
        for key, replacements in shares_to_add.items():
            if key.lower() in row["Variable"].lower():
                for rep in replacements:
                    new_row = row.copy()
                    new_row["Variable"] = new_row["Variable"].replace(key, rep)
                    new_rows.append(new_row)
    df_new = pd.DataFrame(new_rows)
    output = pd.concat([shares, df_new], ignore_index=True)
    return output


def add_agricultural_sector(atlas_shares):
    buildings_shares = atlas_shares.loc[
        atlas_shares["Variable"].str.contains("Residential and Commercial", case=False, na=False)
    ].copy()
    agriculture_shares = buildings_shares.replace('Residential and Commercial', 'Agriculture', regex=True)
    output_shares = pd.concat([atlas_shares, agriculture_shares], ignore_index=True)
    return output_shares


def load_atlas_demand_shares(atlas_demand_shares, map_atlas_IAMC):
    atlas_shares = pd.read_csv(atlas_demand_shares)
    atlas_shares["Variable"] = atlas_shares.apply(lambda r: map_atlas_IAMC.get((r["activity"], r["carrier"])), axis=1)
    atlas_shares.dropna(subset=['Variable'], inplace=True)
    atlas_shares = atlas_shares.drop(columns=['activity', 'carrier', 'value'])
    atlas_shares_all_sectors = add_agricultural_sector(atlas_shares)
    matching_shares = {
        'Gases|Gas': ['Hydrogen'],
        'Electricity': ['Liquids|Electricity'],
        'Renewables': ['Gases|Biomass', 'Solids|Biomass', 'Liquids|Biomass', 'Solar', 'Geothermal'],
    }
    atlas_shares_complete = add_missing_carrier_shares(atlas_shares_all_sectors, matching_shares)
    return atlas_shares_complete


def calculate_nuts_base_year_eurostat_demand(eurostat_base_demand, shares_df):
    merged = eurostat_base_demand.merge(shares_df, on=['country', 'Variable'], how='inner')
    df_nuts = merged.copy()
    df_nuts['nuts_demand_GWh'] = df_nuts['2023'].mul(df_nuts["shares"], axis=0)
    df_nuts.drop(columns=['country', 'shares', 'nrg_bal', 'siec'], inplace=True)
    df_nuts.rename(columns={'NUTS_ID': 'Region'}, inplace=True)
    df_nuts = df_nuts[['Region', 'Variable', 'nuts_demand_GWh']]
    return df_nuts


def combine_drivers(driver1, driver2, w1, w2):
    merged = driver1.merge(driver2, on=['Region'], how='inner')
    merged['final_shares'] = (merged.shares_x * w1) + (merged.shares_y * w2)
    merged.drop(columns=['shares_x', 'shares_y'], inplace=True)
    merged.rename(columns={'final_shares': 'shares'}, inplace=True)
    return merged


def calculate_buildings_nuts_heat_demand(country, demand_buildings, hdd_shares, nuts2_pop_shares, mapping, base_year):
    hdd_shares_demand_buildings = pd.read_csv(hdd_shares)
    pop_shares = pd.read_csv(nuts2_pop_shares)
    if country == 'UK':
        pop_shares.rename(columns={'r': 'Region', 'shares_2018': 'shares'}, inplace=True)
    else:
        pop_shares.rename(columns={'r': 'Region', 'shares_2023': 'shares'}, inplace=True)
        pop_shares = pop_shares.dropna(subset='shares')
    driver_shares = combine_drivers(hdd_shares_demand_buildings, pop_shares, 0.5, 0.5)
    driver_shares['siec'] = 'Heat'
    heat_demand = demand_buildings.loc[(demand_buildings.siec == 'Heat')]
    driver_shares['country'] = driver_shares.Region.str[:2]
    heat_demand['country'] = country
    merged = heat_demand.merge(driver_shares, on=['country', 'siec'], how='right').drop('country', axis=1)
    merged['nuts_demand_GWh'] = merged[base_year] * merged['shares']
    merged.rename(columns={'siec': 'carrier'}, inplace=True)
    merged['Variable'] = merged.carrier.map(mapping)
    output = merged[['Region', 'Variable', 'nuts_demand_GWh']]
    return output


def calculate_fuels_demand_buildings(demand, country, nuts2_pop_shares, build_dem_mapping):
    fuels = ['Electricity', 'Total Gases', 'Oil and petroleum products (excluding biofuel portion)',
             'Biogases', 'Liquid Biomass', 'Solid Biomass', 'Total Solids', 'Geothermal', 'Solar thermal']
    fuels_demand = demand.loc[demand.siec.isin(fuels)]
    pop_shares = pd.read_csv(nuts2_pop_shares)
    pop_shares_country = pop_shares.loc[pop_shares.country == country].copy()
    merged = fuels_demand.merge(pop_shares_country, left_on=['country'], right_on=['country'], how='left')
    merged.rename(columns={'r': 'Region', 'siec': 'carrier'}, inplace=True)
    if country == 'UK':
        merged['nuts_demand_GWh'] = merged['2023'] * merged['shares_2018']
    else:
        merged = merged.dropna(subset='shares_2023')
        merged['nuts_demand_GWh'] = merged['2023'] * merged['shares_2023']
    merged['Variable'] = merged.carrier.map(build_dem_mapping)
    merged.dropna(subset=['Variable'], inplace=True)
    output = merged[['Region', 'Variable', 'nuts_demand_GWh']]
    return output


def calculate_fuels_demand_industry(demand_industry, country, industry_disaggregation_shares, ind_dem_mapping=None):
    fuels = ['Electricity', 'Total Gases', 'Heat', 'Oil and petroleum products (excluding biofuel portion)',
             'Biogases', 'Liquid Biomass', 'Solid Biomass', 'Total Solids', 'Geothermal', 'Solar thermal']
    fuel_demand_industry = demand_industry.loc[demand_industry.siec.isin(fuels)]
    fuel_demand_industry.rename(columns={'siec': 'carrier', 'Region': 'country'}, inplace=True)
    shares_ind = pd.read_csv(industry_disaggregation_shares)
    if country == 'UK':
        shares_ind['final_shares'] = shares_ind.shares_emp
        shares_ind.drop(columns=['shares_emp'], inplace=True)
        fuel_demand_industry['Variable'] = fuel_demand_industry.carrier.map(ind_dem_mapping)
    else:
        shares_ind['final_shares'] = (shares_ind.shares_gva * 0.5) + (shares_ind.shares_emp * 0.5)
        shares_ind.drop(columns=['shares_gva', 'shares_emp'], inplace=True)
    shares_ind['country'] = shares_ind.Region.str[:2]
    merged = fuel_demand_industry.merge(shares_ind, on=['country'], how='left')
    merged['nuts_demand_GWh'] = merged['2023'] * merged['final_shares']
    output = merged[['Region', 'Variable', 'nuts_demand_GWh']]
    return output


def calculate_fuels_demand_transport(demand_transport, country, nuts2_pop_shares, trans_dem_mapping=None):
    fuels = ['Electricity', 'Total Gases', 'Heat', 'Oil and petroleum products (excluding biofuel portion)',
             'Biogases', 'Liquid Biomass', 'Solid Biomass', 'Total Solids', 'Geothermal', 'Solar thermal']
    fuels_demand_transport = demand_transport.loc[demand_transport.siec.isin(fuels)]
    fuels_demand_transport.rename(columns={'siec': 'carrier', 'Region': 'country'}, inplace=True)
    pop_shares = pd.read_csv(nuts2_pop_shares)
    pop_shares_no = pop_shares.loc[pop_shares.country == country].copy()
    merged = fuels_demand_transport.merge(pop_shares_no, on=['country'], how='left')
    if country == 'UK':
        merged['nuts_demand_GWh'] = merged['2023'] * merged['shares_2018']
        merged['Variable'] = merged.carrier.map(trans_dem_mapping)
    else:
        merged['nuts_demand_GWh'] = merged['2023'] * merged['shares_2023']
    merged.rename(columns={'r': 'Region'}, inplace=True)
    output = merged[['Region', 'Variable', 'nuts_demand_GWh']]
    return output


def calculate_fuels_demand_agriculture(demand_agriculture, country, nuts2_pop_shares, agri_dem_mapping=None):
    fuels = ['Electricity', 'Total Gases', 'Natural gas', 'Heat',
             'Oil and petroleum products (excluding biofuel portion)', 'Biogases', 'Liquid Biomass',
             'Solid Biomass', 'Total Solids', 'Geothermal', 'Solar thermal', 'Renewables and biofuels']
    fuels_demand_agriculture = demand_agriculture.loc[demand_agriculture.siec.isin(fuels)]
    fuels_demand_agriculture.rename(columns={'siec': 'carrier', 'Region': 'country'}, inplace=True)
    pop_shares = pd.read_csv(nuts2_pop_shares)
    pop_shares_no = pop_shares.loc[pop_shares.country == country].copy()
    merged = fuels_demand_agriculture.merge(pop_shares_no, on=['country'], how='left')
    if country == 'UK':
        merged['nuts_demand_GWh'] = merged['2023'] * merged['shares_2018']
        merged['Variable'] = merged.carrier.map(agri_dem_mapping)
    else:
        merged['nuts_demand_GWh'] = merged['2023'] * merged['shares_2023']
    merged.rename(columns={'r': 'Region'}, inplace=True)
    sorted_output = merged[['Region', 'Variable', 'nuts_demand_GWh']]
    final_output = sorted_output.dropna(subset='nuts_demand_GWh')
    return final_output


def calculate_norway_base_year_demand(eurostat_base_demand, hdd_shares_norway, nuts2_pop_shares,
                                      build_dem_mapping, industry_disaggregation_shares, base_year):
    nor_data = eurostat_base_demand.loc[eurostat_base_demand.country == 'NO']
    building_sectors = ['FC_BUI_E']
    df_buildings = nor_data.loc[nor_data.nrg_bal.isin(building_sectors)]
    demand_buildings = (df_buildings.groupby(['country', 'siec'])[base_year].sum()).reset_index()
    heat_demand_buildings_nuts = calculate_buildings_nuts_heat_demand(
        country='NO', demand_buildings=demand_buildings, hdd_shares=hdd_shares_norway,
        nuts2_pop_shares=nuts2_pop_shares, mapping=build_dem_mapping, base_year=base_year)
    fuels_demand_buildings = calculate_fuels_demand_buildings(
        demand=demand_buildings, country='NO', nuts2_pop_shares=nuts2_pop_shares, build_dem_mapping=build_dem_mapping)
    industry_sector = ['FC_IND_E']
    demand_industry = nor_data.loc[nor_data.nrg_bal.isin(industry_sector)]
    demand_industry.drop(columns=['nrg_bal'], inplace=True)
    demand_industry_nuts = calculate_fuels_demand_industry(
        demand_industry=demand_industry, country='NO', industry_disaggregation_shares=industry_disaggregation_shares)
    transport_sector = ['FC_TRA_E']
    demand_transport = nor_data.loc[nor_data.nrg_bal.isin(transport_sector)]
    demand_transport.drop(columns=['nrg_bal'], inplace=True)
    demand_transport_nuts = calculate_fuels_demand_transport(
        demand_transport=demand_transport, country='NO', nuts2_pop_shares=nuts2_pop_shares)
    agriculture_sector = ['FC_OTH_AF_E']
    demand_agriculture = nor_data.loc[nor_data.nrg_bal.isin(agriculture_sector)]
    demand_agriculture.drop(columns=['nrg_bal'], inplace=True)
    demand_agriculture_nuts = calculate_fuels_demand_agriculture(
        demand_agriculture=demand_agriculture, country='NO', nuts2_pop_shares=nuts2_pop_shares)
    norway_demand = pd.concat([heat_demand_buildings_nuts, fuels_demand_buildings, demand_industry_nuts,
                               demand_transport_nuts, demand_agriculture_nuts])
    return norway_demand

def merges_transport_demand_uk(df_uk):
    trans = df_uk.loc[df_uk.sector == 'Transport'].copy()
    trans["fuel"] = trans["carrier"].str.split("-").str[1].str.strip()
    trans = trans.groupby(['fuel', 'sector']).sum().reset_index()
    trans.drop(columns=['carrier'], inplace=True)
    trans.rename(columns={'fuel': 'carrier'}, inplace=True)
    trans["carrier"] = trans["carrier"].str.capitalize()
    df_wo_trans = df_uk.loc[df_uk.sector != 'Transport']
    output = pd.concat([df_wo_trans, trans], ignore_index=True)
    return output


def group_uk_carriers(df_uk, components, agg_carrier):
    combined = (df_uk[df_uk['carrier'].isin(components)].groupby('sector').sum().reset_index())
    combined['carrier'] = agg_carrier
    filt = df_uk[~df_uk['carrier'].isin(combined)]
    uk_comb = pd.concat([filt, combined], ignore_index=True)
    return uk_comb


def aggregate_uk_energy_forms(df_uk):
    solid_components = ['Coal', 'Coke and breeze', 'Other solid fuels']
    gas_components = ['Coke oven gas', 'Town gas', 'Natural gas']
    df_uk = group_uk_carriers(df_uk, solid_components, 'Total Solids')
    df_uk = group_uk_carriers(df_uk, gas_components, 'Total Gases')
    return df_uk


def load_biomass_demand_uk(uk_renewable_bio_bal):
    ren_bal = pd.read_csv(uk_renewable_bio_bal)
    bal_filt = ren_bal.loc[(ren_bal.Primary_group == 'Demand') &
                           (ren_bal.Subgroup == 'Final consumption') &
                           (ren_bal.Aggregate_type == 'sum') &
                           (ren_bal.Year == 2022)]
    bal_filt['demand_GWh'] = bal_filt['Energy'].astype(float) * 11.63
    bal_filt = bal_filt.rename(columns={'Fuel': 'carrier', 'Category': 'sector', 'Year': 'year'})
    bal_filt = bal_filt[['carrier', 'sector', 'demand_GWh']].reset_index(drop=True)
    bal_filt.dropna(subset='sector', inplace=True)
    return bal_filt


def aggregate_biomass_uk(df_uk, uk_renewable_bio_bal):
    df_bio = load_biomass_demand_uk(uk_renewable_bio_bal)
    biogas_components = ['Anaerobic digestion', 'Landfill gas', 'Sewage gas']
    liquid_components = ['Liquid biofuels']
    solid_components = ['Animal biomass', 'Non-renewable waste', 'Plant biomass', 'Renewable waste', 'Waste wood']
    df_bio = group_uk_carriers(df_bio, biogas_components, 'Biogases')
    df_bio = group_uk_carriers(df_bio, liquid_components, 'Liquid Biomass')
    df_bio = group_uk_carriers(df_bio, solid_components, 'Solid Biomass')
    df_bio.rename(columns={'demand_GWh': '2023'}, inplace=True)
    df_out = pd.concat([df_uk, df_bio], ignore_index=True)
    return df_out


def modify_carriers_uk(df_uk, uk_renewable_bio_bal):
    uk_df_trans = merges_transport_demand_uk(df_uk)
    uk_df_complete = aggregate_uk_energy_forms(uk_df_trans)
    uk_df_complete = aggregate_biomass_uk(df_uk, uk_renewable_bio_bal)
    map_c = {'Petroleum products': 'Oil and petroleum products (excluding biofuel portion)',
             'Petroleum': 'Oil and petroleum products (excluding biofuel portion)',
             'Bioenergy & waste': 'Renewables and biofuels'}
    uk_df_complete['carrier'] = uk_df_complete['carrier'].replace(map_c)
    return uk_df_complete


def load_uk_demand_data(uk_demand_data, uk_renewable_bio_bal):
    df_uk = pd.read_csv(uk_demand_data)
    df_uk['sector'] = df_uk['sector'].str.strip()
    df_uk['carrier'] = df_uk.carrier.str.strip()
    numeric_cols = df_uk.select_dtypes(include="number").columns
    df_uk[numeric_cols] = df_uk[numeric_cols] * 11.63
    df_uk = modify_carriers_uk(df_uk, uk_renewable_bio_bal)
    df_uk['country'] = 'UK'
    df_uk.rename(columns={'carrier': 'siec'}, inplace=True)
    return df_uk


def get_buildings_demand_uk(df_uk):
    demand_buildings = df_uk.loc[df_uk.sector.isin(['Domestic', 'Services and other final users'])]
    demand_buildings_total = demand_buildings.groupby(['siec', 'country']).sum().drop(columns='sector')
    demand_buildings_total.reset_index(inplace=True)
    return demand_buildings_total


def calculate_uk_base_year_demand(uk_demand_data, uk_renewable_bio_bal, hdd_shares_uk, nuts2_pop_shares,
                                  base_year, build_dem_mapping, industry_disaggregation_shares_UK,
                                  ind_dem_mapping, trans_dem_mapping):
    df_uk = load_uk_demand_data(uk_demand_data, uk_renewable_bio_bal)
    demand_buildings = get_buildings_demand_uk(df_uk)
    heat_demand_buildings_nuts = calculate_buildings_nuts_heat_demand(
        country='UK', demand_buildings=demand_buildings, hdd_shares=hdd_shares_uk,
        nuts2_pop_shares=nuts2_pop_shares, mapping=build_dem_mapping, base_year=base_year)
    fuels_demand_buildings = calculate_fuels_demand_buildings(
        demand=demand_buildings, country='UK', nuts2_pop_shares=nuts2_pop_shares, build_dem_mapping=build_dem_mapping)
    demand_industry = df_uk.loc[df_uk.sector == 'Industry']
    demand_industry_nuts = calculate_fuels_demand_industry(
        demand_industry=demand_industry, country='UK',
        industry_disaggregation_shares=industry_disaggregation_shares_UK, ind_dem_mapping=ind_dem_mapping)
    demand_transport = df_uk.loc[df_uk.sector == 'Transport']
    demand_transport_nuts = calculate_fuels_demand_transport(
        demand_transport=demand_transport, country='UK', nuts2_pop_shares=nuts2_pop_shares,
        trans_dem_mapping=trans_dem_mapping)
    demand_agriculture = df_uk.loc[df_uk.sector == 'Agriculture']
    demand_agriculture_nuts = calculate_fuels_demand_agriculture(
        demand_agriculture=demand_agriculture, country='UK', nuts2_pop_shares=nuts2_pop_shares,
        agri_dem_mapping=agri_dem_mapping)
    uk_demand = pd.concat([heat_demand_buildings_nuts, fuels_demand_buildings, demand_industry_nuts,
                           demand_transport_nuts, demand_agriculture_nuts])
    return uk_demand

def add_other_energy_balances(other_balances, map_extra_balances):
    df = pd.read_csv(other_balances)
    df["Variable"] = df.apply(lambda r: map_extra_balances.get((r["nrg_bal"], r["siec"])), axis=1)
    df.rename(columns={'siec': 'carrier', '2023': 'nuts_demand_GWh'}, inplace=True)
    output = df[['Region', 'Variable', 'nuts_demand_GWh']]
    return output


def adds_national_values(df):
    nat_val = df.copy()
    nat_val['country'] = nat_val.Region.str[:2]
    nuts_0 = nat_val.groupby(['country', 'Variable'])['nuts_demand_GWh'].sum().reset_index()
    nuts_0['Region'] = nuts_0['country']
    nuts_0.drop(columns='country', inplace=True)
    output = pd.concat([df, nuts_0], ignore_index=True)
    return output


def adds_missing_columns(output_base_year, base_year):
    output_base_year.rename(columns={'nuts_demand_GWh': base_year}, inplace=True)
    output_base_year['Unit'] = 'GWh'
    output_base_year['Model'] = 'GeoMEC_N2 v0.1.0'
    output_base_year = output_base_year[['Model', 'Region', 'Variable', 'Unit', base_year]]
    output_base_year = output_base_year[~(
        output_base_year["Variable"].str.contains("Transport", na=False) &
        output_base_year["2023"].isna())]
    return output_base_year


# In-script GeoMEC aliases: a NEW IAMC variable inherits the GeoMEC label of an
# existing one, so it is kept in the IAMC->GeoMEC conversion.
# Other Sector|Electricity -> same GeoMEC commodity as Agriculture|Electricity (AgriElec).
extra_iamc_to_geomec_alias = {
    "Final Energy|Other Sector|Electricity": "Final Energy|Agriculture|Electricity",
}

# Variables kept at NUTS0; all other variables are NUTS2.
# GeoMEC labels: DistLossHeat, DistLossGas, ExpElec/Heat/Gas, ImpElec/Heat/Gas,
# EnSecElec/Heat/Gas.
national_keep_vars = {
    "Distribution losses|Heat",
    "Distribution losses|Natural gas",
    "Distribution losses|Electricity",
    "Exports|Electricity",
    "Exports|Heat",
    "Exports|Natural",          # map_extra_balances label for Exports natural gas
    "Exports|Natural gas",
    "Imports|Electricity",
    "Imports|Heat",
    "Imports|Natural gas",
    "Final Energy|Energy Sector|Electricity",
    "Final Energy|Energy Sector|Heat",
    "Demand|Natural gas|Energy Sector",
}


def drop_nuts0_sector_rows(df, region_col="Region", var_col="Variable"):
    """Keep NUTS0 (2-letter region) rows only for the national balances above;
    every other NUTS0 row is dropped. All NUTS2 rows are kept."""
    reg = df[region_col].astype(str)
    is_nuts0 = reg.str.fullmatch(r"[A-Z]{2}").fillna(False)
    keep_national = df[var_col].isin(national_keep_vars)
    return df.loc[~is_nuts0 | keep_national].copy()


def convert_iamc_to_geomec_long(df, map_file_path):
    # IAMC variables that are not in the GeoMEC map are dropped
    df_out = df.copy()
    map_iamc_to_geomec = create_map(map_file_path=map_file_path, source='iamc', target='geomec')
    # apply in-script aliases (reuse an existing variable's GeoMEC code)
    for new_var, base_var in extra_iamc_to_geomec_alias.items():
        if new_var not in map_iamc_to_geomec and base_var in map_iamc_to_geomec:
            map_iamc_to_geomec[new_var] = map_iamc_to_geomec[base_var]

    df_out['comm'] = df_out['Variable'].map(map_iamc_to_geomec)
    df_out = df_out.dropna(subset=['comm'])
    df_out = drop_nuts0_sector_rows(df_out)
    year_cols = [col for col in df_out.columns if str(col).isdigit()]
    df_long = df_out.melt(id_vars=['comm', 'Region'], value_vars=year_cols, var_name='t', value_name='value')
    df_long = df_long.rename(columns={'Region': 'nr'})
    df_long = df_long.dropna(subset=['value'])
    df_long = df_long[['comm', 'nr', 't', 'value']]
    return df_long


def get_base_year_eurostat_demand(eurostat_demand, base_year, uk_demand_data, map_eurostat_IAMC, map_atlas_IAMC,
                                  nuts2_pop_shares, build_dem_mapping, hdd_shares_norway, hdd_shares_uk,
                                  industry_disaggregation_shares, industry_disaggregation_shares_UK,
                                  ind_dem_mapping, trans_dem_mapping, other_balances, map_extra_balances,
                                  atlas_demand_shares, no_official_base=None):
    # no_official_base: NUTS2 base-year values of national stakeholders (feedback.load_no_official); None = not used
    eurostat_base_demand = load_base_year_eurostat_demand(eurostat_demand, base_year, map_eurostat_IAMC)
    shares_df = load_atlas_demand_shares(atlas_demand_shares, map_atlas_IAMC)
    nuts_base_demand = calculate_nuts_base_year_eurostat_demand(eurostat_base_demand, shares_df)
    norway_base_data = calculate_norway_base_year_demand(
        eurostat_base_demand=eurostat_base_demand, hdd_shares_norway=hdd_shares_norway,
        nuts2_pop_shares=nuts2_pop_shares, build_dem_mapping=build_dem_mapping,
        industry_disaggregation_shares=industry_disaggregation_shares, base_year=base_year)
    uk_base_data = calculate_uk_base_year_demand(
        uk_demand_data=uk_demand_data, uk_renewable_bio_bal=uk_renewable_bio_bal, hdd_shares_uk=hdd_shares_uk,
        nuts2_pop_shares=nuts2_pop_shares, base_year=base_year,
        industry_disaggregation_shares_UK=industry_disaggregation_shares_UK, build_dem_mapping=build_dem_mapping,
        ind_dem_mapping=ind_dem_mapping, trans_dem_mapping=trans_dem_mapping)
    extra_balances = add_other_energy_balances(other_balances, map_extra_balances)
    total_demand = pd.concat([nuts_base_demand, norway_base_data, uk_base_data, extra_balances], ignore_index=True)
    if no_official_base is not None:
        total_demand = feedback.override_no_official_base(total_demand, no_official_base)
    output_base_year = adds_national_values(total_demand)
    output_base_year = adds_missing_columns(output_base_year, base_year)
    # remove exact duplicate rows (e.g. national balances that adds_national_values re-aggregates)
    output_base_year = output_base_year.drop_duplicates(keep='first').reset_index(drop=True)
    return output_base_year

def safe_div(a, b):
    a = pd.to_numeric(a, errors="coerce")
    b = pd.to_numeric(b, errors="coerce")
    out = a / b
    return out.replace([np.inf, -np.inf], np.nan)

def create_matching_pattern_from_dict(dictionary):
    return re.compile(r'\b(?:' + '|'.join(re.escape(k) for k in dictionary) + r')\b')

def add_missing_carrier_shares_proj(atlas_shares):
    matching_shares = {'Gases|Gas': 'Hydrogen', 'Electricity': 'Liquids|Electricity', 'Liquids|Fossil': 'Liquids|Oil'}
    pattern = create_matching_pattern_from_dict(matching_shares)
    matched_rows = atlas_shares.copy()
    matched_rows = matched_rows[matched_rows['Variable'].str.contains(pattern, regex=True, na=False)]
    matched_rows['Variable'] = matched_rows['Variable'].str.replace(
        pattern, lambda m: matching_shares[m.group(0)], regex=True)
    atlas_shares = pd.concat([atlas_shares, matched_rows], ignore_index=True)

    gas_to_biomass_gas = {
        'Final Energy|Industry|Gases|Gas': 'Final Energy|Industry|Gases|Biomass',
        'Final Energy|Residential and Commercial|Gases|Gas': 'Final Energy|Residential and Commercial|Gases|Biomass',
    }
    extra = []
    for src, tgt in gas_to_biomass_gas.items():
        tmp = atlas_shares.loc[atlas_shares['Variable'].eq(src)].copy()
        if not tmp.empty:
            tmp['Variable'] = tgt
            extra.append(tmp)
    if extra:
        atlas_shares = pd.concat([atlas_shares] + extra, ignore_index=True)

    oil_to_biomass = {'Final Energy|Transportation|Liquids|Oil': 'Final Energy|Transportation|Liquids|Biomass'}
    extra = []
    for src, tgt in oil_to_biomass.items():
        tmp = atlas_shares.loc[atlas_shares['Variable'].eq(src)].copy()
        if not tmp.empty:
            tmp['Variable'] = tgt
            extra.append(tmp)
    if extra:
        atlas_shares = pd.concat([atlas_shares] + extra, ignore_index=True)

    solid_rows = atlas_shares[atlas_shares['Variable'].str.contains(r'\|Solids\|Coal$', regex=True, na=False)].copy()
    if len(solid_rows) > 0:
        biomass_rows = solid_rows.copy()
        biomass_rows['Variable'] = biomass_rows['Variable'].str.replace(r'\|Solids\|Coal$', '|Solids|Biomass', regex=True)
        atlas_shares = pd.concat([atlas_shares, biomass_rows], ignore_index=True)

    atlas_shares = atlas_shares.drop_duplicates(subset=['NUTS_ID', 'country', 'Variable'], keep='first')
    return atlas_shares


def load_atlas_demand_shares_proj(atlas_demand_shares, map_atlas_IAMC):
    atlas_shares = pd.read_csv(atlas_demand_shares)
    atlas_shares["Variable"] = atlas_shares.apply(lambda r: map_atlas_IAMC.get((r["activity"], r["carrier"])), axis=1)
    atlas_shares.dropna(subset=['Variable'], inplace=True)
    atlas_shares = atlas_shares.drop(columns=['activity', 'carrier', 'value'])
    atlas_shares = add_missing_carrier_shares_proj(atlas_shares)
    solid_rows = atlas_shares[atlas_shares['Variable'].str.contains(r'\|Solids\|Coal$', regex=True, na=False)].copy()
    if len(solid_rows) > 0:
        biomass_rows = solid_rows.copy()
        biomass_rows['Variable'] = biomass_rows['Variable'].str.replace(r'\|Solids\|Coal$', '|Solids|Biomass', regex=True)
        atlas_shares = pd.concat([atlas_shares, biomass_rows], ignore_index=True)
    return atlas_shares


def load_gen_mod_demand(gen_mod_data, nuts0_mapping):
    if str(gen_mod_data).lower().endswith((".xlsx", ".xls")):
        gen_mod_df = pd.read_excel(gen_mod_data, engine="openpyxl")
    else:
        gen_mod_df = pd.read_csv(gen_mod_data)
    gen_mod_df = gen_mod_df.drop(columns=['2018'], errors='ignore')
    final_energy = gen_mod_df.loc[gen_mod_df['Variable'].str.contains('Final Energy', na=False)].copy()
    final_energy.loc[:, 'country'] = final_energy['Region'].map(nuts0_mapping)
    if 'Scenario' in final_energy.columns:
        final_energy = final_energy[final_energy['Scenario'].str.contains(scenario)].copy()
    return final_energy


def calculate_nuts_projections_atlas(gen_mod_df, atlas_shares):
    year_cols = proj_years
    projections = gen_mod_df.merge(atlas_shares, on=['country', 'Variable'], how='inner')
    df_nuts = projections.copy()
    df_nuts[year_cols] = df_nuts[year_cols].mul(df_nuts["shares"], axis=0)
    df_nuts.drop(columns=['Region', 'shares', 'country'], inplace=True)
    df_nuts.rename(columns={'NUTS_ID': 'Region'}, inplace=True)
    if "Model" not in df_nuts.columns:
        df_nuts["Model"] = np.nan
    df_nuts = df_nuts[['Model', 'Scenario', 'Region', 'Variable', 'Unit'] + year_cols]
    return df_nuts


def vars_by_prefix(gen_mod_df, prefix):
    return gen_mod_df.loc[gen_mod_df["Variable"].str.startswith(prefix, na=False), "Variable"].dropna().drop_duplicates()


def cross_join_shares_with_vars(shares_df, var_series):
    return shares_df.merge(pd.DataFrame({"Variable": var_series}), how="cross")


def build_no_uk_shares_for_projections(gen_mod_df, nuts2_pop_shares, hdd_shares_norway, hdd_shares_uk,
                                       industry_disaggregation_shares, industry_disaggregation_shares_UK):
    pop = pd.read_csv(nuts2_pop_shares)
    pop_no = pop.loc[pop["country"] == "NO", ["r", "shares_2023"]].rename(columns={"r": "NUTS_ID", "shares_2023": "shares"})
    pop_no["country"] = "NO"
    pop_uk = pop.loc[pop["country"] == "UK", ["r", "shares_2018"]].rename(columns={"r": "NUTS_ID", "shares_2018": "shares"})
    pop_uk["country"] = "UK"

    hdd_no = pd.read_csv(hdd_shares_norway).rename(columns={"Region": "NUTS_ID"})
    hdd_no["country"] = "NO"
    hdd_uk = pd.read_csv(hdd_shares_uk).rename(columns={"Region": "NUTS_ID"})
    hdd_uk["country"] = "UK"

    heat_no = hdd_no.merge(pop_no, on=["country", "NUTS_ID"], how="inner", suffixes=("_hdd", "_pop"))
    heat_no["shares"] = 0.5 * heat_no["shares_hdd"] + 0.5 * heat_no["shares_pop"]
    heat_no = heat_no[["country", "NUTS_ID", "shares"]]
    heat_uk = hdd_uk.merge(pop_uk, on=["country", "NUTS_ID"], how="inner", suffixes=("_hdd", "_pop"))
    heat_uk["shares"] = 0.5 * heat_uk["shares_hdd"] + 0.5 * heat_uk["shares_pop"]
    heat_uk = heat_uk[["country", "NUTS_ID", "shares"]]

    ind_no = pd.read_csv(industry_disaggregation_shares).copy()
    ind_no["country"] = ind_no["Region"].astype(str).str[:2]
    ind_no = ind_no.loc[ind_no["country"] == "NO"].copy()
    ind_no["shares"] = 0.5 * ind_no["shares_gva"] + 0.5 * ind_no["shares_emp"]
    ind_no = ind_no.rename(columns={"Region": "NUTS_ID"})[["country", "NUTS_ID", "shares"]]

    ind_uk = pd.read_csv(industry_disaggregation_shares_UK).copy()
    ind_uk["country"] = ind_uk["Region"].astype(str).str[:2]
    ind_uk = ind_uk.loc[ind_uk["country"] == "UK"].copy()
    ind_uk["shares"] = ind_uk["shares_emp"]
    ind_uk = ind_uk.rename(columns={"Region": "NUTS_ID"})[["country", "NUTS_ID", "shares"]]

    vars_build = vars_by_prefix(gen_mod_df, "Final Energy|Residential and Commercial|")
    vars_ind = vars_by_prefix(gen_mod_df, "Final Energy|Industry|")
    vars_tra = vars_by_prefix(gen_mod_df, "Final Energy|Transportation|")
    vars_build_heat = vars_build[vars_build.str.contains("|Heat", regex=False)]
    vars_build_other = vars_build[~vars_build.str.contains("|Heat", regex=False)]

    sh_no = pd.concat([
        cross_join_shares_with_vars(heat_no, vars_build_heat),
        cross_join_shares_with_vars(pop_no, vars_build_other),
        cross_join_shares_with_vars(ind_no, vars_ind),
        cross_join_shares_with_vars(pop_no, vars_tra),
    ], ignore_index=True)
    sh_uk = pd.concat([
        cross_join_shares_with_vars(heat_uk, vars_build_heat),
        cross_join_shares_with_vars(pop_uk, vars_build_other),
        cross_join_shares_with_vars(ind_uk, vars_ind),
        cross_join_shares_with_vars(pop_uk, vars_tra),
    ], ignore_index=True)
    return pd.concat([sh_no, sh_uk], ignore_index=True)


def calculate_nuts_projections_no_uk(gen_mod_df, shares_no_uk_df):
    year_cols = proj_years
    gm = gen_mod_df.loc[gen_mod_df["country"].isin(["NO", "UK"])].copy()
    merged = gm.merge(shares_no_uk_df, on=["country", "Variable"], how="inner")
    merged[year_cols] = merged[year_cols].mul(merged["shares"], axis=0)
    out = merged.copy()
    out.drop(columns=["Region", "country", "shares"], inplace=True, errors="ignore")
    out.rename(columns={"NUTS_ID": "Region"}, inplace=True)
    if "Model" not in out.columns:
        out["Model"] = np.nan
    out = out[["Model", "Scenario", "Region", "Variable", "Unit"] + year_cols]
    return out


def build_growth_factors(gen_mod_df, variable):
    """National growth factors of a GENeSYS-MOD variable, relative to 2025 (=1).
    Chained year-over-year is equivalent to this. Returns Scenario, country, f_<year>."""
    gm = gen_mod_df.loc[gen_mod_df["Variable"] == variable].copy()
    gm = gm[gm["Scenario"].str.contains(scenario)].copy()
    gm = gm.dropna(subset=["country", "Scenario"])
    gm = gm[["Scenario", "country"] + proj_years].copy()
    gm[proj_years] = gm[proj_years].apply(pd.to_numeric, errors="coerce")
    gm = gm.groupby(["Scenario", "country"], as_index=False)[proj_years].sum(min_count=1)
    denom = pd.to_numeric(gm["2025"], errors="coerce").replace(0, np.nan)
    fallback = gm[proj_years].replace(0, np.nan).bfill(axis=1).iloc[:, 0]
    denom = denom.fillna(fallback)
    factors = gm[["Scenario", "country"]].copy()
    for y in proj_years:
        factors[f"f_{y}"] = safe_div(gm[y], denom)
    factors["f_2025"] = 1.0
    return factors


def apply_growth(base_rows, gen_mod_df, growth_var):
    """base_rows has 'country' and a '2023' base value. 2025 = 2023; later years scaled
    by growth_var factors. growth_var '__CONST__' keeps the base value in every year."""
    out = base_rows.copy()
    base_val = pd.to_numeric(out["2023"], errors="coerce")
    out["2025"] = base_val
    if growth_var == "__CONST__":
        for y in proj_years:
            out[y] = base_val
        return out
    f = build_growth_factors(gen_mod_df, growth_var)
    out["Scenario"] = scenario
    out = out.merge(f, on=["Scenario", "country"], how="left")
    base_val = pd.to_numeric(out["2023"], errors="coerce")
    for y in proj_years:
        if y == "2025":
            out[y] = base_val
        else:
            out[y] = base_val * pd.to_numeric(out[f"f_{y}"], errors="coerce")
    return out


def build_heat_projections_from_baseyear(base_year_EJ, gen_mod_df, ensec_heat_base=None):
    cols = ["Scenario", "Region", "Variable", "Unit"] + proj_years + ["country"]
    parts = []

    # NUTS2 heat sectors, each with its own GENeSYS growth (Agriculture kept constant)
    for hvar, gvar in heat_growth_var.items():
        bh = base_year_EJ.loc[base_year_EJ["Variable"] == hvar].copy()
        if bh.empty:
            continue
        if "country" not in bh.columns:
            bh["country"] = bh["Region"].astype(str).str[:2]
        bh = bh.drop(columns=["Scenario"], errors="ignore")
        bh["Scenario"] = scenario
        bh = apply_growth(bh, gen_mod_df, gvar)
        parts.append(bh[cols])

    # EnSecHeat at NUTS0 (base from Eurostat NRG_E/Heat), growth from Final Energy|Industry
    if ensec_heat_base is not None and not ensec_heat_base.empty:
        eh = ensec_heat_base.copy()          # columns: country, 2023 (EJ)
        eh["Region"] = eh["country"]
        eh["Variable"] = ensec_heat_var
        eh["Unit"] = "EJ/yr"
        eh["Scenario"] = scenario
        eh = apply_growth(eh, gen_mod_df, ensec_heat_growth_var)
        parts.append(eh[cols])

    if not parts:
        return pd.DataFrame(columns=cols)
    return pd.concat(parts, ignore_index=True)


def load_ensec_heat_base(eurostat_demand, base_year):
    """Energy-sector heat base year (NUTS0) from Eurostat: nrg_bal=NRG_E, siec=Heat.
    Converted GWh -> EJ/yr to match base_year_EJ."""
    df = pd.read_csv(eurostat_demand)
    d = df.loc[(df["nrg_bal"] == "NRG_E") & (df["siec"] == "Heat")].copy()
    if d.empty:
        return pd.DataFrame(columns=["country", "2023"])
    d = d.groupby("Region", as_index=False)[base_year].sum()
    d = d.rename(columns={"Region": "country", base_year: "2023"})
    d["2023"] = pd.to_numeric(d["2023"], errors="coerce") * 3.6e-06
    return d


def replace_heat_in_projections(nuts_projections, heat_proj):
    if heat_proj.empty:
        return nuts_projections
    keys = ["Scenario", "Region", "Variable", "Unit"]
    year_cols = proj_years
    base_cols = keys + year_cols + ["country"]
    np0 = nuts_projections.copy()
    hp = heat_proj.copy()
    for c in base_cols:
        if c not in np0.columns:
            np0[c] = np.nan
        if c not in hp.columns:
            hp[c] = np.nan
    heat_keys = hp[keys].drop_duplicates().copy()
    heat_keys["_replace_heat"] = 1
    np_marked = np0.merge(heat_keys, on=keys, how="left")
    np_keep = np_marked.loc[np_marked["_replace_heat"].isna()].drop(columns=["_replace_heat"])
    out = pd.concat([np_keep[base_cols], hp[base_cols]], ignore_index=True)
    out = out.drop_duplicates(subset=keys, keep="last")
    return out


def change_units_base_year(df):
    df_EJ = df.copy()
    numeric_cols = df_EJ.select_dtypes(include="number").columns
    df_EJ[numeric_cols] = df_EJ[numeric_cols] * 3.6e-06
    df_EJ['country'] = df.Region.str[:2]
    df_EJ['Unit'] = 'EJ/yr'
    return df_EJ


def GENeSYS_MOD_nuts2_projections_atlas(gen_mod_data, nuts0_mapping, atlas_demand_shares, map_atlas_IAMC,
                                        nuts2_pop_shares=None, hdd_shares_norway=None, hdd_shares_uk=None,
                                        industry_disaggregation_shares=None, industry_disaggregation_shares_UK=None,
                                        base_year_EJ=None, ensec_heat_base=None, no_official_base=None):
    gen_mod_df = load_gen_mod_demand(gen_mod_data, nuts0_mapping)
    atlas_shares = load_atlas_demand_shares_proj(atlas_demand_shares, map_atlas_IAMC)
    nuts_projections = calculate_nuts_projections_atlas(gen_mod_df, atlas_shares)

    if (nuts2_pop_shares is not None and hdd_shares_norway is not None and hdd_shares_uk is not None and
            industry_disaggregation_shares is not None and industry_disaggregation_shares_UK is not None):
        shares_no_uk = build_no_uk_shares_for_projections(
            gen_mod_df=gen_mod_df, nuts2_pop_shares=nuts2_pop_shares, hdd_shares_norway=hdd_shares_norway,
            hdd_shares_uk=hdd_shares_uk, industry_disaggregation_shares=industry_disaggregation_shares,
            industry_disaggregation_shares_UK=industry_disaggregation_shares_UK)
        if no_official_base is not None:
            shares_no_uk = feedback.override_no_projection_shares(shares_no_uk, no_official_base)
        no_uk_proj = calculate_nuts_projections_no_uk(gen_mod_df=gen_mod_df, shares_no_uk_df=shares_no_uk)
        combined = pd.concat([nuts_projections, no_uk_proj], ignore_index=True)
        keys = ["Model", "Scenario", "Region", "Variable", "Unit"]
        year_cols = proj_years
        for k in keys:
            if k not in combined.columns:
                combined[k] = np.nan
        combined = combined.drop_duplicates(subset=keys, keep="last")
        combined = combined[keys + year_cols]
        nuts_projections = combined

    if base_year_EJ is not None:
        heat_proj = build_heat_projections_from_baseyear(base_year_EJ, gen_mod_df, ensec_heat_base=ensec_heat_base)
        nuts_projections = nuts_projections.copy()
        nuts_projections["country"] = nuts_projections["Region"].astype(str).str[:2]
        nuts_projections = replace_heat_in_projections(nuts_projections, heat_proj)
        nuts_projections = nuts_projections.drop(columns=["country"], errors="ignore")
        keys = ["Model", "Scenario", "Region", "Variable", "Unit"]
        year_cols = proj_years
        for c in keys + year_cols:
            if c not in nuts_projections.columns:
                nuts_projections[c] = np.nan
        nuts_projections = nuts_projections[keys + year_cols]

    if base_year_EJ is not None and isinstance(base_year_EJ, pd.DataFrame) and "Model" in base_year_EJ.columns:
        models = base_year_EJ["Model"].dropna().unique()
        model_value = str(models[0]) if len(models) > 0 else "GeoMEC_N2 v0.1.0"
    else:
        model_value = "GeoMEC_N2 v0.1.0"

    nuts_projections = nuts_projections.copy()
    nuts_projections["Model"] = model_value
    if "Scenario" in nuts_projections.columns:
        nuts_projections = nuts_projections.drop(columns=["Scenario"])
    final_cols = ["Model", "Region", "Variable", "Unit"] + proj_years
    for c in final_cols:
        if c not in nuts_projections.columns:
            nuts_projections[c] = np.nan
    nuts_projections = nuts_projections[final_cols]

    for y in proj_years:
        nuts_projections[y] = pd.to_numeric(nuts_projections[y], errors="coerce") * ej_to_gwh
    nuts_projections["Unit"] = "GWh"
    return nuts_projections

# PROJECTIONS - assembly with the base year


def combine_duplicate_rows(df):
    """One row per (Region, Variable): duplicates are merged by summing each
    year (NaN-aware), so e.g. Agriculture with 2023 from the base year and future years
    from the adjustment become a single complete row. No duplicates."""
    year_cols = [c for c in df.columns if str(c).isdigit()]
    keys = ["Region", "Variable"]
    meta = df.groupby(keys, as_index=False)[["Model", "Unit"]].first()
    yrs = df.groupby(keys, as_index=False)[year_cols].sum(min_count=1)
    out = meta.merge(yrs, on=keys)
    return out[["Model", "Region", "Variable", "Unit"] + year_cols]

def add_uk_corrections(df):
    # Function to add corrections to UK demands
    corrections = {
        ("DistLossElec", "UK", "2023"): 28680,      # Estimated from Eurostat
        ("EnSecElec", "UK", "2023"): 5067,          # Estimated from Eurostat
        ("EnSecHeat", "UK", "2023"): 3896,          # From DUKES
    }
    df = df.set_index(["comm", "nr", "t"])

    for k, v in corrections.items():
        df.loc[k, "value"] = v

    output = df.reset_index()
    return output

def add_base_year_to_projections(projections, base_year_df, base_year='2023'):
    # outer join, so that all base-year rows (e.g. Agriculture, Solar, Geothermal) keep their 2023 value
    # even if they have no projection years.
    by = base_year_df[['Region', 'Variable', 'Model', 'Unit', base_year]].copy()
    out = projections.merge(by, on=['Region', 'Variable'], how='outer', suffixes=('', '_by'))
    out['Model'] = out['Model'].fillna(out['Model_by'])
    out['Unit'] = out['Unit'].fillna(out['Unit_by'])
    cols = ['Model', 'Region', 'Variable', 'Unit', base_year] + proj_years
    for c in cols:
        if c not in out.columns:
            out[c] = np.nan
    return out[cols]


def load_gen_mod_national_raw(gen_mod_data, nuts0_mapping):
    """National GENeSYS-MOD Final Energy rows (keeps ALL year cols incl. 2018)."""
    if str(gen_mod_data).lower().endswith((".xlsx", ".xls")):
        gm = pd.read_excel(gen_mod_data, engine="openpyxl")
    else:
        gm = pd.read_csv(gen_mod_data)
    gm = gm.loc[gm['Variable'].str.contains('Final Energy', na=False)].copy()
    if 'Scenario' in gm.columns:
        gm = gm[gm['Scenario'].str.contains(scenario)].copy()
    gm['country'] = gm['Region'].map(nuts0_mapping)
    year_cols = [c for c in gm.columns if str(c).isdigit()]
    return gm, year_cols


# ELECTRICITY ADJUSTMENT (Eurostat-based)
#   share_missing[country,sector] from Eurostat(2018) - GENeSYS(2018)
#   Diff_gen_elec[country,year] = Final Energy|Electricity - sum(sectors)  (GENeSYS, EJ->GWh)
#   adjusted sector elec = projection + Diff_gen_elec * share_missing[sector]
#   (national amount split to NUTS2 by within-sector regional share)
eurostat_year = 2018
eurostat_elec_siec_label = "Electricity"

# Eurostat label -> IAMC sector (electricity). Multiple labels sum into one IAMC row.
# The Eurostat total is the sum of these sub-sectors. NRG_E (Energy sector) is intentionally not here:
# the energy sector is represented on the heat side as EnSecHeat instead.
eurostat_nrgbal_to_iamc = {
    "Final consumption - industry sector - energy use": "Final Energy|Industry|Electricity",
    "Final consumption - other sectors - agriculture and forestry - energy use": "Final Energy|Other Sector|Electricity",
    "Final consumption - other sectors - fishing - energy use": "Final Energy|Other Sector|Electricity",
    "Final consumption - other sectors - households - energy use": "Final Energy|Residential and Commercial|Electricity",
    "Final consumption - other sectors - commercial and public services - energy use": "Final Energy|Residential and Commercial|Electricity",
    "Final consumption - transport sector - energy use": "Final Energy|Transportation|Electricity",
}

iamc_elec_sectors = [
    "Final Energy|Industry|Electricity",
    "Final Energy|Transportation|Electricity",
    "Final Energy|Other Sector|Electricity",
    "Final Energy|Residential and Commercial|Electricity",
]
iamc_elec_total = "Final Energy|Electricity"
# sectors that exist in the NUTS2 projections (Other Sector is created here)
elec_sectors_in_proj = [
    "Final Energy|Industry|Electricity",
    "Final Energy|Transportation|Electricity",
    "Final Energy|Residential and Commercial|Electricity",
]
elec_other_sector = "Final Energy|Other Sector|Electricity"     # GENeSYS/share key
elec_other_output = "Final Energy|Agriculture|Electricity"      # output label (matches base year / AgriElec)


def load_eurostat_from_xlsx(path, year=eurostat_year, nuts0_mapping=None):
    """Read a Eurostat databrowser xlsx export of nrg_cb_e (one sheet per nrg_bal).
    Each data sheet: nrg_bal label at row6/colC, siec at row7, unit at row8,
    TIME header at row10 (years in alternating columns), country rows from row12."""
    wb = openpyxl.load_workbook(path, data_only=True)
    name2code = dict(nuts0_mapping or {})
    out = []
    for sh in wb.sheetnames:
        if not sh.lower().startswith("sheet"):
            continue
        rows = list(wb[sh].iter_rows(values_only=True))
        if len(rows) < 12:
            continue
        nrg_bal_label = rows[5][2] if len(rows[5]) > 2 else None
        unit = rows[7][2] if len(rows[7]) > 2 else None
        # find the column of the requested year in the TIME row (index 9)
        time_row = rows[9]
        ycol = next((j for j, v in enumerate(time_row) if str(v).strip() == str(year)), None)
        if ycol is None or nrg_bal_label is None:
            continue
        for r in rows[11:]:
            geo_label = r[0]
            if geo_label is None:
                continue
            code = name2code.get(str(geo_label).strip())
            if code is None:                       # skip EU/Euro-area aggregates, footers, unmapped
                continue
            val = r[ycol] if ycol < len(r) else None
            out.append({"geo": code, "geo_label": geo_label,
                        "nrg_bal_label": nrg_bal_label, "siec_label": eurostat_elec_siec_label,
                        "unit": unit, "value": pd.to_numeric(val, errors="coerce")})
    tidy = pd.DataFrame(out)
    return tidy


def build_eurostat_elec_by_sector(tidy):
    df = tidy.copy()
    if "siec_label" in df.columns:
        df = df.loc[df["siec_label"] == eurostat_elec_siec_label]
    df["Variable"] = df["nrg_bal_label"].map(eurostat_nrgbal_to_iamc)
    df = df.dropna(subset=["Variable"])
    out = df.groupby(["geo", "Variable"], as_index=False)["value"].sum(min_count=1)
    out = out.rename(columns={"geo": "country", "value": "eurostat_2018"})
    return out


def genesys_elec_2018_by_sector(gen_mod_data, nuts0_mapping):
    gm, _ = load_gen_mod_national_raw(gen_mod_data, nuts0_mapping)
    col = "2018" if "2018" in gm.columns else (2018 if 2018 in gm.columns else None)
    g = gm.loc[gm["Variable"].isin(iamc_elec_sectors + [iamc_elec_total])].copy()
    if col is None:
        g["genesys_2018_GWh"] = np.nan
    else:
        g["genesys_2018_GWh"] = pd.to_numeric(g[col], errors="coerce") * ej_to_gwh
    out = g.groupby(["country", "Variable"], as_index=False)["genesys_2018_GWh"].sum(min_count=1)
    return out


def build_share_missing_table(eurostat_elec, genesys_2018):
    valid = set(genesys_2018["country"].dropna().unique())
    m = eurostat_elec.merge(genesys_2018, on=["country", "Variable"], how="outer")
    m = m.loc[m["country"].isin(valid)].copy()
    m["eurostat_2018"] = pd.to_numeric(m["eurostat_2018"], errors="coerce").fillna(0.0)
    m["genesys_2018_GWh"] = pd.to_numeric(m["genesys_2018_GWh"], errors="coerce").fillna(0.0)
    # Eurostat total row = sum of the sub-sectors (no 'FC' total code in nrg_bal_c)
    subtot = m.loc[m["Variable"].isin(iamc_elec_sectors)].groupby("country")["eurostat_2018"].sum()
    mask_tot = m["Variable"] == iamc_elec_total
    m.loc[mask_tot, "eurostat_2018"] = m.loc[mask_tot, "country"].map(subtot).fillna(0.0).values
    m["diff"] = m["eurostat_2018"] - m["genesys_2018_GWh"]
    sub = m.loc[m["Variable"].isin(iamc_elec_sectors)]
    dsum = sub.groupby("country")["diff"].sum().rename("diff_subsum").reset_index()
    m = m.merge(dsum, on="country", how="left")
    m["share_missing"] = m["diff"] / m["diff_subsum"].replace(0, np.nan)
    return m


def year_column(gm, y):
    # column of year y in gm: as text, as integer, or None
    if y in gm.columns:
        return y
    if int(y) in gm.columns:
        return int(y)
    return None


def compute_diff_gen_elec(gen_mod_data, nuts0_mapping):
    gm, _ = load_gen_mod_national_raw(gen_mod_data, nuts0_mapping)

    g = gm.loc[gm["Variable"].isin(iamc_elec_sectors + [iamc_elec_total])].copy()
    rows = []
    for c, sub in g.groupby("country"):
        for y in proj_years:
            cc = year_column(gm, y)
            if cc is None:
                continue
            tot = pd.to_numeric(sub.loc[sub["Variable"] == iamc_elec_total, cc], errors="coerce").sum()
            ss = pd.to_numeric(sub.loc[sub["Variable"].isin(iamc_elec_sectors), cc], errors="coerce").sum()
            rows.append({"country": c, "year": y, "diff_gen_elec_GWh": (tot - ss) * ej_to_gwh})
    return pd.DataFrame(rows)


def national_addition(c, sec, y, diffw, sm):
    # national amount added to sector sec of country c in year y: Diff_gen_elec x share_missing
    d = diffw.at[c, y] if (c in diffw.index and y in diffw.columns) else 0.0
    d = 0.0 if pd.isna(d) else d
    s = sm.get((c, sec), 0.0)
    s = 0.0 if pd.isna(s) else s
    return d * s


def apply_electricity_adjustment(proj, share_missing, diff_gen):
    df = proj.copy()
    df["country"] = df["Region"].astype(str).str[:2]
    has2023 = "2023" in df.columns
    yrs = [y for y in proj_years if y in df.columns]
    diffw = diff_gen.pivot(index="country", columns="year", values="diff_gen_elec_GWh")
    sm = {(r.country, r.Variable): r.share_missing for r in share_missing.itertuples()}

    parts = []
    for sec in elec_sectors_in_proj:
        sub = df.loc[df["Variable"] == sec].copy()
        if sub.empty:
            continue
        for y in yrs:
            csum = sub.groupby("country")[y].transform("sum").replace(0, np.nan)
            rshare = (pd.to_numeric(sub[y], errors="coerce") / csum).fillna(0.0)
            addn = sub["country"].map(lambda c, s=sec, yy=y: national_addition(c, s, yy, diffw, sm))
            sub[y] = pd.to_numeric(sub[y], errors="coerce").fillna(0.0) + rshare * addn
        parts.append(sub)

    # Other Sector: split like agriculture/Res&Com (Res&Com regional shares)
    rc = df.loc[df["Variable"] == "Final Energy|Residential and Commercial|Electricity"].copy()
    if not rc.empty:
        os_rows = rc[["Model", "Region", "Unit", "country"]].drop_duplicates().copy()
        os_rows["Variable"] = elec_other_output   # labelled as Agriculture (matches base year / AgriElec)
        if has2023:
            os_rows["2023"] = 0.0
        for y in yrs:
            csum = rc.groupby("country")[y].transform("sum").replace(0, np.nan)
            rshare = (pd.to_numeric(rc[y], errors="coerce") / csum).fillna(0.0)
            share_by_region = dict(zip(rc["Region"], rshare))
            addn = os_rows["country"].map(lambda c, yy=y: national_addition(c, elec_other_sector, yy, diffw, sm))
            os_rows[y] = os_rows["Region"].map(share_by_region).fillna(0.0).values * addn.values
        parts.append(os_rows)

    adj = pd.concat(parts, ignore_index=True) if parts else df.iloc[0:0].copy()
    rest = df.loc[~df["Variable"].isin(elec_sectors_in_proj + [elec_other_sector, elec_other_output])].copy()
    out = pd.concat([rest, adj], ignore_index=True)
    keep = ["Model", "Region", "Variable", "Unit"] + (["2023"] if has2023 else []) + yrs
    for c in keep:
        if c not in out.columns:
            out[c] = np.nan
    return out[keep]

def keep_country(df, region_col, selected_country):
    """Rows of selected_country only (all rows if selected_country is None)."""
    if not selected_country:
        return df
    return df.loc[df[region_col].astype(str).str.startswith(selected_country)].reset_index(drop=True)


def use_feedback(code, apply_feedback, selected_country):
    """True if the corrections of a country are applied in this run."""
    return apply_feedback and selected_country in (None, code)


#%%
# CONFIG
base_year = str(snakemake.params.base_year)

eurostat_demand = snakemake.input.eurostat_demand
nuts2_pop_shares = snakemake.input.nuts2_pop_shares
gen_mod_data = snakemake.input.gen_mod_data
hdd_shares_norway = snakemake.input.hdd_shares_norway
industry_disaggregation_shares = snakemake.input.industry_disaggregation_shares
uk_demand_data = snakemake.input.uk_demand_data
uk_renewable_bio_bal = snakemake.input.uk_renewable_bio_bal
hdd_shares_uk = snakemake.input.hdd_shares_uk
industry_disaggregation_shares_UK = snakemake.input.industry_disaggregation_shares_UK
atlas_demand_shares = snakemake.input.atlas_demand_shares
other_balances = snakemake.input.other_balances
geo_iamc_map = snakemake.input.geomec_iamc_map

nuts2_list_file = snakemake.input.nuts2_list_file # NUTS2 of the model

# Eurostat databrowser xlsx export ocf nrg_cb_e (2018 electricity per sector) for the electricity adjustment
eurostat_xlsx = snakemake.input.eurostat_xlsx

# Output folder: demand_input/final_input_demand/<scenario>/ (a single country gets its own sub-folder)
scenario_folder = {"NECP Essentials v1.4.0": "NECP", "Go RES v1.4.0": "GoRES", "EU Trinity v1.4.0":"EU Trinity", "REPowerEU++ v1.4.0":"REPowerEU++"}
out_path = snakemake.output.demand

nuts0_mapping = {"Austria": "AT", "Belgium": "BE", "Bulgaria": "BG", "Croatia": "HR", "Czechia": "CZ",
                 "Denmark": "DK", "Estonia": "EE", "Finland": "FI", "France": "FR", "Germany": "DE",
                 "Greece": "EL", "Hungary": "HU", "Ireland": "IE", "Italy": "IT", "Latvia": "LV",
                 "Lithuania": "LT", "Luxembourg": "LU", "Netherlands": "NL", "Norway": "NO", "Poland": "PL",
                 "Portugal": "PT", "Romania": "RO", "Slovakia": "SK", "Slovenia": "SI", "Spain": "ES",
                 "Sweden": "SE", "Switzerland": "CH", "Turkey": "TR", "United Kingdom": "UK"}

ind_dem_mapping = {'Electricity': 'Final Energy|Industry|Electricity',
                   'Natural gas': 'Final Energy|Industry|Gases|Gas',
                   'Heat': 'Final Energy|Industry|Heat',
                   'Solid fossil fuels': 'Final Energy|Industry|Solids|Coal',
                   'Total Solids': 'Final Energy|Transportation|Solids|Coal',
                   'Solid Biomass': 'Final Energy|Transportation|Solids|Biomass',
                   'Biogases': 'Final Energy|Industry|Gases|Biomass',
                   'Liquid biofuels': 'Final Energy|Industry|Liquids|Biomass',
                   'Liquid Biomass': 'Final Energy|Transportation|Liquids|Biomass',
                   'Oil and petroleum products (excluding biofuel portion)': 'Final Energy|Industry|Liquids|Oil',
                   'Hydrogen': 'Final Energy|Industry|Hydrogen'}

build_dem_mapping = {'Heat': 'Final Energy|Residential and Commercial|Heat',
                     'Electricity': 'Final Energy|Residential and Commercial|Electricity',
                     'Total Gases': 'Final Energy|Residential and Commercial|Gases|Gas',
                     'Oil and petroleum products (excluding biofuel portion)': 'Final Energy|Residential and Commercial|Liquids|Oil',
                     'Total Solids': 'Final Energy|Residential and Commercial|Solids|Coal',
                     'Solid Biomass': 'Final Energy|Residential and Commercial|Solids|Biomass',
                     'Liquid Biomass': 'Final Energy|Transportation|Liquids|Biomass',
                     'Biogases': 'Final Energy|Residential and Commercial|Gases|Biomass'}

trans_dem_mapping = {'Electricity': 'Final Energy|Transportation|Electricity',
                     'Oil and petroleum products (excluding biofuel portion)': 'Final Energy|Transportation|Liquids|Oil',
                     'Natural gas': 'Final Energy|Transportation|Gases|Gas',
                     'Total Solids': 'Final Energy|Transportation|Solids|Coal',
                     'Solid Biomass': 'Final Energy|Transportation|Solids|Biomass',
                     'Liquid biofuels': 'Final Energy|Transportation|Liquids|Biomass',
                     'Liquid Biomass': 'Final Energy|Transportation|Liquids|Biomass',
                     'Biogases': 'Final Energy|Transportation|Gases|Biomass'}

agri_dem_mapping = {'Heat': 'Final Energy|Agriculture|Heat',
                    'Electricity': 'Final Energy|Agriculture|Electricity',
                    'Oil and petroleum products (excluding biofuel portion)': 'Final Energy|Agriculture|Liquids|Oil',
                    'Natural gas': 'Final Energy|Agriculture|Gases|Gas',
                    'Coal': 'Final Energy|Agriculture|Solids|Coal',
                    'Renewables and biofuels': 'Final Energy|Agriculture|Solids|Biomass',
                    'Liquid biofuels': 'Final Energy|Agriculture|Liquids|Biomass',
                    'Liquid Biomass': 'Final Energy|Agriculture|Liquids|Biomass',
                    'Biogases': 'Final Energy|Agriculture|Gases|Biomass'}

map_atlas_IAMC = {('ind', 'electricity'): 'Final Energy|Industry|Electricity',
                  ('ind', 'gas'): 'Final Energy|Industry|Gases|Gas',
                  ('ind', 'heat'): 'Final Energy|Industry|Heat',
                  ('ind', 'nuclear'): 'Final Energy|Industry|Heat|Nuclear',
                  ('ind', 'oil'): 'Final Energy|Industry|Liquids|Oil',
                  ('ind', 'renewables'): 'Final Energy|Industry|Renewables',
                  ('ind', 'solid'): 'Final Energy|Industry|Solids|Coal',
                  ('oth', 'electricity'): 'Final Energy|Residential and Commercial|Electricity',
                  ('oth', 'gas'): 'Final Energy|Residential and Commercial|Gases|Gas',
                  ('oth', 'nuclear'): 'Final Energy|Residential and Commercial|Heat|Nuclear',
                  ('oth', 'heat'): 'Final Energy|Residential and Commercial|Heat',
                  ('oth', 'oil'): 'Final Energy|Residential and Commercial|Liquids|Oil',
                  ('oth', 'renewables'): 'Final Energy|Residential and Commercial|Renewables',
                  ('oth', 'solid'): 'Final Energy|Residential and Commercial|Solids|Coal',
                  ('tra', 'electricity'): 'Final Energy|Transportation|Electricity',
                  ('tra', 'gas'): 'Final Energy|Transportation|Gases|Gas',
                  ('tra', 'heat'): 'Final Energy|Transportation|Gases|Heat',
                  ('tra', 'nuclear'): 'Final Energy|Transportation|Heat|Nuclear',
                  ('tra', 'oil'): 'Final Energy|Transportation|Liquids|Oil',
                  ('tra', 'renewables'): 'Final Energy|Transportation|Renewables',
                  ('tra', 'solid'): 'Final Energy|Transportation|Solids|Coal'}

# Projections: same atlas map as the base year, except ('tra', 'heat').
map_atlas_IAMC_proj = dict(map_atlas_IAMC)
map_atlas_IAMC_proj[('tra', 'heat')] = 'Final Energy|Transportation|Heat'

map_eurostat_IAMC = {('FC_IND_E', 'Electricity'): 'Final Energy|Industry|Electricity',
                     ('FC_IND_E', 'Heat'): 'Final Energy|Industry|Heat',
                     ('FC_IND_E', 'Total Gases'): 'Final Energy|Industry|Gases|Gas',
                     ('FC_IND_E', 'Total Oil'): 'Final Energy|Industry|Liquids|Oil',
                     ('FC_IND_E', 'Liquid Biomass'): 'Final Energy|Industry|Liquids|Biomass',
                     ('FC_IND_E', 'Solid Biomass'): 'Final Energy|Industry|Solids|Biomass',
                     ('FC_IND_E', 'Biogases'): 'Final Energy|Industry|Gases|Biomass',
                     ('FC_IND_E', 'Total Solids'): 'Final Energy|Industry|Solids|Coal',
                     ('FC_IND_E', 'Geothermal'): 'Final Energy|Industry|Geothermal',
                     ('FC_IND_E', 'Solar thermal'): 'Final Energy|Industry|Solar',
                     ('FC_BUI_E', 'Electricity'): 'Final Energy|Residential and Commercial|Electricity',
                     ('FC_BUI_E', 'Heat'): 'Final Energy|Residential and Commercial|Heat',
                     ('FC_BUI_E', 'Total Gases'): 'Final Energy|Residential and Commercial|Gases|Gas',
                     ('FC_BUI_E', 'Total Oil'): 'Final Energy|Residential and Commercial|Liquids|Oil',
                     ('FC_BUI_E', 'Liquid Biomass'): 'Final Energy|Residential and Commercial|Liquids|Biomass',
                     ('FC_BUI_E', 'Solid Biomass'): 'Final Energy|Residential and Commercial|Solids|Biomass',
                     ('FC_BUI_E', 'Biogases'): 'Final Energy|Residential and Commercial|Gases|Biomass',
                     ('FC_BUI_E', 'Total Solids'): 'Final Energy|Residential and Commercial|Solids',
                     ('FC_BUI_E', 'Geothermal'): 'Final Energy|Residential and Commercial|Geothermal',
                     ('FC_BUI_E', 'Solar thermal'): 'Final Energy|Residential and Commercial|Solar',
                     ('FC_TRA_E', 'Electricity'): 'Final Energy|Transportation|Electricity',
                     ('FC_TRA_E', 'Total Gases'): 'Final Energy|Transportation|Gases|Gas',
                     ('FC_TRA_E', 'Total Oil'): 'Final Energy|Transportation|Liquids|Oil',
                     ('FC_TRA_E', 'Liquid Biomass'): 'Final Energy|Transportation|Liquids|Biomass',
                     ('FC_TRA_E', 'Solid Biomass'): 'Final Energy|Transportation|Solids|Biomass',
                     ('FC_TRA_E', 'Biogases'): 'Final Energy|Transportation|Gases|Biomass',
                     ('FC_TRA_E', 'Total Solids'): 'Final Energy|Transportation|Solids|Coal',
                     ('FC_TRA_E', 'Geothermal'): 'Final Energy|Transportation|Geothermal',
                     ('FC_TRA_E', 'Solar thermal'): 'Final Energy|Transportation|Solar',
                     ('FC_OTH_AF_E', 'Electricity'): 'Final Energy|Agriculture|Electricity',
                     ('FC_OTH_AF_E', 'Heat'): 'Final Energy|Agriculture|Heat',
                     ('FC_OTH_AF_E', 'Total Gases'): 'Final Energy|Agriculture|Gases|Gas',
                     ('FC_OTH_AF_E', 'Total Oil'): 'Final Energy|Agriculture|Liquids|Oil',
                     ('FC_OTH_AF_E', 'Liquid Biomass'): 'Final Energy|Agriculture|Liquids|Biomass',
                     ('FC_OTH_AF_E', 'Solid Biomass'): 'Final Energy|Agriculture|Solids|Biomass',
                     ('FC_OTH_AF_E', 'Biogases'): 'Final Energy|Agriculture|Gases|Biomass',
                     ('FC_OTH_AF_E', 'Total Solids'): 'Final Energy|Agriculture|Solids|Coal',
                     ('FC_OTH_AF_E', 'Geothermal'): 'Final Energy|Agriculture|Geothermal',
                     ('FC_OTH_AF_E', 'Solar thermal'): 'Final Energy|Agriculture|Solar'}

map_extra_balances = {('DL', 'Electricity'): 'Distribution losses|Electricity',
                      ('DL', 'Heat'): 'Distribution losses|Heat',
                      ('DL', 'Natural gas'): 'Distribution losses|Natural gas',
                      ('EXP', 'Electricity'): 'Exports|Electricity',
                      ('EXP', 'Heat'): 'Exports|Heat',
                      ('EXP', 'Natural gas'): 'Exports|Natural',
                      ('IMP', 'Electricity'): 'Imports|Electricity',
                      ('IMP', 'Heat'): 'Imports|Heat',
                      ('IMP', 'Natural gas'): 'Imports|Natural gas',
                      ('ener_sector', 'Electricity'): 'Final Energy|Energy Sector|Electricity',
                      ('ener_sector', 'Heat'): 'Final Energy|Energy Sector|Heat',
                      ('ener_sector', 'Natural gas'): 'Demand|Natural gas|Energy Sector'}


#%%
# RUN

selected_country = str(selected_country).strip().upper() if selected_country else None
if selected_country:  # a single country gets its own sub-folder
    out_path = os.path.join(out_path, selected_country)

no_official_base = (feedback.load_no_official(base_year)
                    if use_feedback("NO", apply_feedback, selected_country) else None)

# BASE YEAR
base_year_df = get_base_year_eurostat_demand(
    eurostat_demand=eurostat_demand, base_year=base_year, uk_demand_data=uk_demand_data,
    map_eurostat_IAMC=map_eurostat_IAMC, map_atlas_IAMC=map_atlas_IAMC, nuts2_pop_shares=nuts2_pop_shares,
    build_dem_mapping=build_dem_mapping, hdd_shares_norway=hdd_shares_norway, hdd_shares_uk=hdd_shares_uk,
    industry_disaggregation_shares=industry_disaggregation_shares,
    industry_disaggregation_shares_UK=industry_disaggregation_shares_UK,
    ind_dem_mapping=ind_dem_mapping, trans_dem_mapping=trans_dem_mapping,
    other_balances=other_balances, map_extra_balances=map_extra_balances,
    atlas_demand_shares=atlas_demand_shares, no_official_base=no_official_base,
)

# PROJECTIONS
ensec_heat_base = load_ensec_heat_base(eurostat_demand, base_year)   # NUTS0 EnSecHeat base (NRG_E/Heat), EJ
# UK: fixed national value
base_year_df, ensec_heat_base = feedback.override_uk_base(base_year_df, ensec_heat_base)
# align base-year EnSecHeat (Demand|Heat|Energy Sector) with the NRG_E/Heat source so 2023 == 2025
if not ensec_heat_base.empty:
    ensec_heat_rows = ensec_heat_base.copy()
    ensec_heat_rows["Region"] = ensec_heat_rows["country"]
    ensec_heat_rows["Variable"] = ensec_heat_var
    ensec_heat_rows["Unit"] = "GWh"
    ensec_heat_rows["Model"] = "GeoMEC_N2 v0.1.0"
    ensec_heat_rows["2023"] = pd.to_numeric(ensec_heat_rows["2023"], errors="coerce") / 3.6e-06   # EJ -> GWh
    base_year_df = base_year_df.loc[base_year_df["Variable"] != ensec_heat_var].copy()
    base_year_df = pd.concat([base_year_df, ensec_heat_rows[["Model", "Region", "Variable", "Unit", "2023"]]],
                             ignore_index=True)
base_year_EJ = change_units_base_year(base_year_df)
nuts2_proj = GENeSYS_MOD_nuts2_projections_atlas(
    gen_mod_data=gen_mod_data, nuts0_mapping=nuts0_mapping, atlas_demand_shares=atlas_demand_shares,
    map_atlas_IAMC=map_atlas_IAMC_proj, nuts2_pop_shares=nuts2_pop_shares, hdd_shares_norway=hdd_shares_norway,
    hdd_shares_uk=hdd_shares_uk, industry_disaggregation_shares=industry_disaggregation_shares,
    industry_disaggregation_shares_UK=industry_disaggregation_shares_UK, base_year_EJ=base_year_EJ,
    ensec_heat_base=ensec_heat_base, no_official_base=no_official_base,)

# Eurostat-based ELECTRICITY adjustment (on the projection years)
if use_adj_projections:
    eurostat_tidy = load_eurostat_from_xlsx(eurostat_xlsx, nuts0_mapping=nuts0_mapping)
    eurostat_elec = build_eurostat_elec_by_sector(eurostat_tidy)
    genesys_2018 = genesys_elec_2018_by_sector(gen_mod_data, nuts0_mapping)
    share_missing = build_share_missing_table(eurostat_elec, genesys_2018)
    diff_gen_elec = compute_diff_gen_elec(gen_mod_data, nuts0_mapping)
    proj_future = apply_electricity_adjustment(nuts2_proj, share_missing, diff_gen_elec)
else:
    proj_future = nuts2_proj

# base-year (2023) column
proj = add_base_year_to_projections(proj_future, base_year_df, base_year='2023')

# keep only the allowed national balances at NUTS0; everything else NUTS2
proj = drop_nuts0_sector_rows(proj).reset_index(drop=True)
# one row per (Region, Variable): base year 2023 and adjusted projections merged
proj = combine_duplicate_rows(proj)

# full model input base year 2023 + projections
input_demand_GWh = convert_iamc_to_geomec_long(proj, geo_iamc_map)
input_demand_GWh = filter_df_by_nuts2(input_demand_GWh, nuts2_list_file, region_column='nr', value_column='value')
input_demand_GWh = add_uk_corrections(input_demand_GWh)
input_demand_GWh.to_csv(out_path, index=False)

# regional statistics of national stakeholders: FR and IT re-allocation (input_demand_GWh.csv is overwritten)
if use_feedback("FR", apply_feedback, selected_country):
    feedback.reallocate_fr_demand(out_path, int(base_year))
if use_feedback("IT", apply_feedback, selected_country):
    feedback.reallocate_it_demand(out_path)

if selected_country:
    keep_country(pd.read_csv(out_path, dtype={"value": str}), "nr", selected_country).to_csv(out_path, index=False)

#%%
