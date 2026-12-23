# GeoMEC © 2025 by E3Modelling
# SPDX-License-Identifier: AGPL-3.0-or-later

import os
import re

configfile: 'config.yaml' 

resources_dir = config['resources_dir']  # Is it needed?

# Load data parameters_____________________________________________________
SCENARIOS = config['run_parameters']['scenario_name']
COUNTRIES = config['run_parameters']['countries']
BASE_YEAR = config['run_parameters']['base_year']
REPRESENTATIVE_DAYS = config['run_parameters']['representative_days']
SEGMENTS = config['run_parameters']['segments_day']

# Main paths_______________________________________________________________
STUDY_CASE = config['run_parameters']['study_case']
GEOMEC_BASE_DATA = os.path.join("data", "zenodo", "GeoMEC_base_data_1.0")
GEOMEC_MODEL_INPUT = os.path.join(GEOMEC_BASE_DATA, "model_data")
DEMAND_INPUT = os.path.join(GEOMEC_BASE_DATA, "demand_input")
RES_DIR = os.path.join(GEOMEC_BASE_DATA, "RES")
MAPPINGS = os.path.join(GEOMEC_BASE_DATA, 'mapping')
TIME_SERIES_DATA = os.path.join(GEOMEC_BASE_DATA, 'time_series')
TIME_SERIES_OUT_DIR = (
    "resources/{study_case}/{scenario}/time_series/"
    "{representative_days}day{segments}h"
)
RESOURCES_ALL = os.path.join('resources', 'all')

# Helper functions_________________________________________________________
def get_scenario_data(wildcards):
    return SCENARIO_NAMES.get(wildcards.scenario, wildcards.scenario)


# Wildcard constraints_____________________________________________________
wildcard_constraints:
    study_case="|".join(map(re.escape, STUDY_CASE)),
    scenario="|".join(map(re.escape, SCENARIOS)),


# Rules____________________________________________________________________
rule all:
    input:
        'resources/all/common/annual_capacity_factor.csv',
        'resources/all/common/base_capacity.csv',

        expand(
            'resources/{study_case}/common/{file}.csv',
            study_case=STUDY_CASE,
            file=['annual_capacity_factor', 'base_capacity'],
        ),

        expand(
            'resources/{study_case}/{scenario}/{file}.csv',
            study_case=STUDY_CASE,
            scenario=SCENARIOS,
            file=['fuel_price', 'input_demand_GWh', 'biomass_powsec_shares'],
        ),

        expand(
            TIME_SERIES_OUT_DIR + "/day.csv", 
            study_case=STUDY_CASE,
            scenario=SCENARIOS,
            representative_days=REPRESENTATIVE_DAYS,   
            segments=SEGMENTS,              
        ),

        expand(
            os.path.join(TIME_SERIES_DATA, '{study_case}', 'netimports_exog_MW.csv'),
            study_case=STUDY_CASE,
        ),
        
        expand(
            "resources/{study_case}/common/n0r.csv",
            study_case=STUDY_CASE
        ),

        expand(
            "resources/{study_case}/common/CapacityHist_RES.csv", 
            study_case=STUDY_CASE
        ),

        expand(
            "resources/{study_case}/common/03_Input_Labels_GeoMEC.csv",
            study_case=STUDY_CASE
        ),

        expand(
            'resources/{study_case}/common/lines_links_nuts2.csv',
            study_case=STUDY_CASE
        ),

        expand(
            'resources/{study_case}/{scenario}/CO2emissions.csv',
            scenario=SCENARIOS,
            study_case=STUDY_CASE,
        ),

        expand(
            'resources/{study_case}/common/sec2prim_hist.csv',
            study_case=STUDY_CASE
        ),

        expand(
            'resources/{study_case}/common/grosseffCHP_hist.csv',
            study_case=STUDY_CASE
        ),
        
rule get_fuel_prices:
    input:
        gen_mod_dir='data/zenodo/GENeSYS-MOD_EU-EnVis-2060_v1.2.0_native',
        mapping=os.path.join(MAPPINGS, 'fuel_mapping_genmod.csv') 
    output:
        fuel_price='resources/all/{scenario}/fuel_price.csv'
    params:
        countries=None
    script:
        'scripts/retrieve_scenario_data.py' 

rule calculate_biomass_power_sector_shares:
    input:
        gen_mod_balances = os.path.join(
            'data',
            'zenodo',
            'GENeSYS-MOD_EU-EnVis-2060_v1.2.0_native',
            'output_annual_energy_balance.csv'
        )
    output:
        biomass_shares = 'resources/all/{scenario}/biomass_powsec_shares.csv'
    script:
        'scripts/calculate_biomass_power_share.py'

rule base_capacity:
    input:
        nuclear_eurostat_file = os.path.join(GEOMEC_BASE_DATA, "base_cap_nuclear_eurostat.xlsx"),
        nrg_bal_file = os.path.join(GEOMEC_BASE_DATA, "nrg_bal_c_NS.xlsx"),  
        idees_dir = os.path.join(GEOMEC_BASE_DATA, "IDEES_2023"),
        hdd_EU_file = os.path.join(GEOMEC_BASE_DATA, "HDD_shares_NUTS2.csv"),
        hdd_no_file = os.path.join(GEOMEC_BASE_DATA, "HDD_norway_shares_nuts2.csv"),  
        hdd_uk_file = os.path.join(GEOMEC_BASE_DATA, "HDD_shares_uk.csv"),
        hdd_file = os.path.join(GEOMEC_BASE_DATA, "HDD_shares_NUTS2.csv"),
        no_balance_file = os.path.join(GEOMEC_BASE_DATA, "DH_uk_no", "NO-Energy-balance-sheets-April2025-edition.xlsb"),
        uk_dukes_file = os.path.join(GEOMEC_BASE_DATA, "DH_uk_no", "DUKES_1.1.xlsx"),
        nuts_file = os.path.join(GEOMEC_BASE_DATA,'shape_files',"nuts2_shapes.shp"),
        offshore_file = os.path.join(GEOMEC_BASE_DATA,'shape_files', "NUTS2_offshore_regions.shp"),
        powerplants_file = os.path.join(GEOMEC_BASE_DATA,  "powerplants_updated.csv"),
        feedback_file = os.path.join(GEOMEC_BASE_DATA, 'feedback.xlsx'), # all the plants (has the Battery rows)
        population_file = os.path.join(DEMAND_INPUT, "nuts2_population_shares_2018_2023.csv"),
        nuts2_list_file = os.path.join(DEMAND_INPUT, "list_NUTS2_2024_w_UK.csv"),
        dh_mapping_file = os.path.join(MAPPINGS, "mapping_DH.xlsx"),
        wind_file = os.path.join(RES_DIR, "Global-Wind-Power-Tracker-February-2025.xlsx"),
        solar_file = os.path.join(RES_DIR, "Global-Solar-Power-Tracker-February-2025.xlsx"),
        hppp_file = os.path.join(RES_DIR, "HPPP_database_v06112024.xlsx"),
        eurostat_file = os.path.join(RES_DIR, "base_cap_EUROSTAT.xlsx"),
        battery_cap_file = os.path.join(RES_DIR, "base_cap_batteries.xlsx"),
        eurostat_hydro_file = os.path.join(RES_DIR,  "base_cap_EUROSTAT_HYDRO.xlsx"),
        enspreso_bio = os.path.join(RES_DIR, "ENSPRESO_BIOMASS.xlsx"),
    output:
        base_capacity = 'resources/all/common/base_capacity.csv',
    params:
        countries='all',
        base_year = BASE_YEAR
    
    script:
        'scripts/base_capacity.py'

rule create_countries_n0r_parameter:
    output:
        "resources/{study_case}/common/n0r.csv"
    params:
        countries=lambda wildcards: COUNTRIES
    run:
        import pandas as pd

        pd.DataFrame(params.countries, columns=["n0r"]).to_csv(
            output[0], index=False
        )

rule calculate_annual_capacity_factors:
    input:
        base_capacity = os.path.join('resources', 'all', 'common', 'base_capacity.csv'),
        energy_balances = os.path.join(DEMAND_INPUT, 'complete_energy_balances_eurostat_GWh.csv'),
        idees_data = os.path.join(GEOMEC_BASE_DATA, 'IDEES_2023'),
        pp_efficiency = os.path.join(GEOMEC_BASE_DATA,'base_year_power_plant_efficiencies.csv'),
        energy_bal_NO_UK = os.path.join(GEOMEC_BASE_DATA, 'nrg_bal_c_NS.xlsx'),
        wind_generation = os.path.join(RES_DIR, 'wind_generation.xlsx'),
    output:
        annual_capacity_factors = 'resources/all/common/annual_capacity_factor.csv'
    params:
        base_year = BASE_YEAR
    script:
        'scripts/annual_cap_factor.py'


rule calculate_demand:
    input:
        gen_mod_data = os.path.join(
            'data',
            'zenodo',
            'GENeSYS-MOD_EU-EnVis-2060_v1.4.0_native',
            'EU-EnVis-2060_GENeSYS-MOD_pathways_v1.4.0.xlsx'
        ),
        eurostat_demand = os.path.join(DEMAND_INPUT, 'complete_energy_balances_eurostat_GWh.csv'),
        nuts2_pop_shares = os.path.join(DEMAND_INPUT, 'nuts2_population_shares_2018_2023.csv'),
        industry_disaggregation_shares = os.path.join(DEMAND_INPUT, 'industry_nuts2_disaggregation_shares.csv'),
        atlas_demand_shares = os.path.join(DEMAND_INPUT, 'atlas_demand_2019_shares.csv'),
        other_balances = os.path.join(DEMAND_INPUT, 'other_demand_components.csv'),
        eurostat_xlsx = os.path.join(DEMAND_INPUT, 'nrg_cb_e__custom_22173505_spreadsheet.xlsx'),
        uk_demand_data = os.path.join(DEMAND_INPUT, 'ECUK_2024_Consumption_tables_kToe_reduced.csv'),
        industry_disaggregation_shares_UK = os.path.join(DEMAND_INPUT, 'industry_nuts2_disaggregation_shares_UK.csv'),
        uk_renewable_bio_bal = os.path.join(DEMAND_INPUT, 'UK_renewable_and_waste_commodity_balances.csv'),
        nuts2_list_file = os.path.join(DEMAND_INPUT, 'list_NUTS2_2024_w_UK.csv'),
        hdd_shares_norway = os.path.join(GEOMEC_BASE_DATA, 'HDD_norway_shares_nuts2.csv'),
        hdd_shares_uk = os.path.join(GEOMEC_BASE_DATA, 'HDD_shares_uk.csv'),
        feedback_file = os.path.join(GEOMEC_BASE_DATA, 'feedback.xlsx'), # all the plants (has the Battery rows)
        geomec_iamc_map = os.path.join(MAPPINGS, 'mapping_IAMC_GeoMEC.csv'),
    
    output:
        demand = 'resources/all/{scenario}/input_demand_GWh.csv'
    
    params:
        base_year = BASE_YEAR,
        countries = None,

    script:
        'scripts/calculate_demand.py'

# rule retrieve_exogenous_flows:
#     output:
#         imports_exog = os.path.join(TIME_SERIES_DATA, '{study_case}', 'netimports_exog_MW.csv')
#     params:
#         countries=COUNTRIES,
#         base_year = BASE_YEAR,
#     script:
#         'scripts/retrieve_data_ENTSO_E.py'

rule create_time_series:
    input:
        cf_folder = os.path.join(TIME_SERIES_DATA, 'capacity_factors'),
        ninja_cf = os.path.join(TIME_SERIES_DATA, 'capacity_factors', 'ninja_pv_wind_profiles_singleindex.csv'),
        buildings_data = os.path.join(TIME_SERIES_DATA, 'buildings_data'),
        load_profiles = os.path.join(TIME_SERIES_DATA, '{study_case}', 'load_time_series.csv'),
        entsoe_load = os.path.join(TIME_SERIES_DATA, 'monthly_hourly_load_values_2023.csv'),
        cross_border_flows = os.path.join(TIME_SERIES_DATA, '{study_case}', 'netimports_exog_MW.csv'),
        annual_demand = os.path.join('resources', 'all', '{scenario}', 'input_demand_GWh.csv'),
    output:
        day = os.path.join(TIME_SERIES_OUT_DIR, 'day.csv'),
        h = os.path.join(TIME_SERIES_OUT_DIR, 'h.csv'),
        maphday = os.path.join(TIME_SERIES_OUT_DIR, 'maphday.csv'),
        fh = os.path.join(TIME_SERIES_OUT_DIR, 'fh.csv'),
        demand_time_series = os.path.join(TIME_SERIES_OUT_DIR, 'demand_time_series.csv'),
        netimports = os.path.join(TIME_SERIES_OUT_DIR, 'netimports_bz_GW.csv'),
        pv_cf = os.path.join(TIME_SERIES_OUT_DIR, 'pv_capacity_factors_nuts2.xlsx'),
        wind_onshore_cf = os.path.join(TIME_SERIES_OUT_DIR, 'wind_onshore_capacity_factors_nuts2.xlsx'),
        wind_offshore_cf = os.path.join(TIME_SERIES_OUT_DIR, 'wind_offshore_capacity_factors_nuts2.xlsx'),
        buildings_demand_profiles = os.path.join(TIME_SERIES_OUT_DIR, 'buildings_demand_profiles.csv'),
    params:
        countries = COUNTRIES,
        base_year = BASE_YEAR,
    script:
        'scripts/create_time_series.py'

rule filter_common_files_by_country:
    input:
        base_capacity = 'resources/all/common/base_capacity.csv',
        annual_capacity_factors = 'resources/all/common/annual_capacity_factor.csv'
    output:
        base_capacity = 'resources/{study_case}/common/base_capacity.csv',
        annual_capacity_factors = 'resources/{study_case}/common/annual_capacity_factor.csv'
    params:
        countries = COUNTRIES,
        region_columns = ['nr', 'r', 'n0']
    script:
        'scripts/filter_files_by_country.py'

rule filter_scenario_files_by_country:
    input:
        fuel_price='resources/all/{scenario}/fuel_price.csv',
        biomass_shares = 'resources/all/{scenario}/biomass_powsec_shares.csv',
        demand = 'resources/all/{scenario}/input_demand_GWh.csv',
    output:
        fuel_price='resources/{study_case}/{scenario}/fuel_price.csv',
        biomass_shares = 'resources/{study_case}/{scenario}/biomass_powsec_shares.csv',
        demand = 'resources/{study_case}/{scenario}/input_demand_GWh.csv',
    params:
        countries = COUNTRIES,
        region_columns = ['nr', 'r', 'n0']
    script:
        'scripts/filter_files_by_country.py'

rule filter_co2_prices:
    input:
        co2_prices = os.path.join(GEOMEC_BASE_DATA, 'CO2_prices.xlsx'),
    output:
        pco2pol = 'resources/all/{scenario}/CO2emissions.csv',
    script:
        'scripts/co2_prices.py'

rule propagate_and_filter_common_study_files:
    input:
        capacity_hist_res=os.path.join(GEOMEC_MODEL_INPUT, "CapacityHist_RES.csv"),
        elec_final_energy=os.path.join(GEOMEC_MODEL_INPUT, "elec_FinalEnergy_annualHist.csv"),
        max_potential=os.path.join(GEOMEC_MODEL_INPUT, "max_potential.csv"),
        max_resource=os.path.join(GEOMEC_MODEL_INPUT, "max_resource.csv"),
        nuts2_distances=os.path.join(GEOMEC_MODEL_INPUT, "nuts2_distances_long.csv"),
        offshore_elec_lines=os.path.join(GEOMEC_MODEL_INPUT, "offshore_elec_lines.csv"),
    output:
        "resources/{study_case}/common/CapacityHist_RES.csv",
        "resources/{study_case}/common/elec_FinalEnergy_annualHist.csv",
        "resources/{study_case}/common/max_potential.csv",
        "resources/{study_case}/common/max_resource.csv",
        "resources/{study_case}/common/nuts2_distances_long.csv",
        "resources/{study_case}/common/offshore_elec_lines.csv",
    params:
        countries= COUNTRIES
    script:
        "scripts/propagate_study_case_files.py"

rule propagate_and_filter_scenario_study_files:
    input:
        'resources/all/{scenario}/CO2emissions.csv'
    output:
        'resources/{study_case}/{scenario}/CO2emissions.csv'
    params:
        countries= COUNTRIES
    script:
        "scripts/propagate_study_case_files.py"

rule propagate_model_files:
    input:
        labels=os.path.join(GEOMEC_MODEL_INPUT, "03_Input_Labels_GeoMEC.csv"),
        sets=os.path.join(GEOMEC_MODEL_INPUT, "00_Input_Sets_GeoMEC.xlsx"),
        techdata=os.path.join(GEOMEC_MODEL_INPUT, "01_Input_Techdata_GeoMEC.xlsx"),
        co2_h2_data=os.path.join(GEOMEC_MODEL_INPUT, "CO2_H2_data.xlsx"),
        anc_coeff=os.path.join(GEOMEC_MODEL_INPUT, "anc_coeff.csv"),
        anc_coeff_res=os.path.join(GEOMEC_MODEL_INPUT, "anc_coeff_RES.csv"),
        transelec_profiles=os.path.join(GEOMEC_MODEL_INPUT, "transElec_hourly_profiles.csv"),
    output:
        labels="resources/{study_case}/common/03_Input_Labels_GeoMEC.csv",
        sets="resources/{study_case}/common/00_Input_Sets_GeoMEC.xlsx",
        techdata="resources/{study_case}/common/01_Input_Techdata_GeoMEC.xlsx",
        co2_h2_data="resources/{study_case}/common/CO2_H2_data.xlsx",
        anc_coeff="resources/{study_case}/common/anc_coeff.csv",
        anc_coeff_res="resources/{study_case}/common/anc_coeff_RES.csv",
        transelec_profiles="resources/{study_case}/common/transElec_hourly_profiles.csv",
    run:
        import shutil

        for name in input.keys():
            shutil.copy2(input[name], output[name])

rule get_lines_links_data:
    input:
        base=os.path.join(GEOMEC_BASE_DATA, 'grid_data', 'base.nc'),
        nuts2024=os.path.join(GEOMEC_BASE_DATA, 'grid_data', 'NUTS_RG_01M_2024_4326_LEVL_2.geojson'),
        nuts2021=os.path.join(GEOMEC_BASE_DATA, 'grid_data', 'NUTS_RG_01M_2021_4326_LEVL_2.geojson'),
        north_sea=os.path.join(GEOMEC_BASE_DATA, 'grid_data', 'north_sea', 'lines_links_nuts2.csv'),
        lombardy=os.path.join(GEOMEC_BASE_DATA, 'grid_data', 'lombardy', 'lines_links_nuts2.csv'),
    output:
        csv='resources/{study_case}/common/lines_links_nuts2.csv',
    params:
        countries=COUNTRIES,
    script:
        'scripts/grid_data.py'

rule calculate_heat_elec_ratio_chp:
    input:
        balances=os.path.join(GEOMEC_BASE_DATA, 'complete_energy_balances_eurostat_GWh_with2025.csv')
    output:
        sec2prim_hist='resources/{study_case}/common/sec2prim_hist.csv'
    params:
        countries=COUNTRIES
    script:
        "scripts/calculate_heat_elec_ratio_chp.py"

rule get_chp_efficiency:
    input:
        balances=os.path.join(GEOMEC_BASE_DATA, 'complete_energy_balances_eurostat_GWh_with2025.csv')
    output:
        chp_eff='resources/{study_case}/common/grosseffCHP_hist.csv'
    params:
        countries=COUNTRIES,
        base_year=2023,
    script:
        "scripts/chp_efficiency.py"

