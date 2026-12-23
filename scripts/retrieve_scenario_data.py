# GeoMEC © 2025 by WSP Hellas (formerly E3Modelling)
# SPDX-License-Identifier: AGPL-3.0-or-later

import os
import pandas as pd
import numpy as np
import requests
import zipfile
import tarfile

from _utils import create_map, adapt_scenario_names
# %%
def download_zenodo_data(url):
    response = requests.get(url)
    if response.status_code == 200:
        r = response.json()
        name = r["metadata"]["title"]

        print("Title:", name)
        print("Creators:", r["metadata"]["creators"])        
        return r  

    else:
        print("Error:", response.status_code, response.text)

def download_zenodo_file(f, path):
    #Retrieves the data from the selected zenodo record
    file_url = f["links"]["self"]
    file_name = f["key"]

    output_path = os.path.join(path, file_name)

    print(f"Downloading: {file_name}")

    with requests.get(file_url, stream=True) as r:
        r.raise_for_status()
        with open(output_path, "wb") as f:
            for chunk in r.iter_content(chunk_size=8192):
                f.write(chunk)

    return output_path

def decompress_file(path):
    dirname, filename = os.path.split(path)
    #TODO: Delete the compressed foler!!

    # ZIP
    if filename.endswith(".zip"):
        print(f"Decompressing ZIP: {filename}")
        with zipfile.ZipFile(path, "r") as z:
            z.extractall(dirname)
        return

    # TAR.GZ or TGZ
    elif filename.endswith(".tar.gz") or filename.endswith(".tgz"):
        print(f"Decompressing TAR.GZ: {filename}")
        with tarfile.open(path, "r:gz") as t:
            t.extractall(dirname)
        return

    # TAR
    elif filename.endswith(".tar"):
        print(f"Decompressing TAR: {filename}")
        with tarfile.open(path, "r:") as t:
            t.extractall(dirname)
        return
    
    else: 
        print(f"No decompression needed: {filename}")

def retrieve_zenodo(record_id,path, dir_name):
    #Url to retrieve
    url = f"https://zenodo.org/api/records/{record_id}"

    #Gets record metadata
    data = download_zenodo_data(url)

    #Creates path for the data
    zen_path = os.path.join(path, dir_name)
    os.makedirs(zen_path, exist_ok=True) 

    files = [download_zenodo_file(f, zen_path) for f in data["files"]] # type: ignore
    for file in files:
        decompress_file(file)

def fix_country_codes(df):
    # Function to fix the country codes
    mapping = {'GR': 'EL'}

    for old_key, new_key in mapping.items():
        df.loc[df['Region'].str.contains(old_key,
                                              na=False), 'Region'] = new_key
    
    return df

def calculate_weight_solids(zenodo_path, scenario_name, countries):
    file_path = os.path.join(zenodo_path, 'output_annual_energy_balance.csv')
    df_consumption = pd.read_csv(file_path)
    df_filt = filter_dataframe(df_consumption,
                               scenario_name,
                               countries)
    
    df_filt = df_filt.loc[(df_filt.Type == 'Use')
                          ]
    fuel_solids = ['Lignite', 'Hardcoal']
    df_solids = df_filt.loc[df_filt.Fuel.isin(fuel_solids)]

    con_dict = {}
    for (region, year), df_y in df_solids.groupby(['Region', 'Year']):  
        y_dict = {}

        for fuel in fuel_solids:
            demands = df_y.loc[df_y.Fuel == fuel]['Value '].values
            result = sum(abs(demand) for demand in demands)
            y_dict[fuel] = result
        con_dict[(region, int(year))] = y_dict  

    weights_dictionary = {}
    for y,d in con_dict.items():
        total_consumption = sum(d.values())
        year_w = {fuel:(value/total_consumption if total_consumption > 0 else np.nan)  
                  for fuel,value in d.items()}
        weights_dictionary[y] = year_w

    weights_df = pd.DataFrame.from_dict(weights_dictionary, 
                                        orient="index")
    weights_df.index = pd.MultiIndex.from_tuples(weights_df.index, 
                                                 names=['Region', 'Year'])

    return weights_df

def wa_price_solids(df, zenodo_path, scenario_name, countries):
    #Function to calculate the Weighted Average of the parameters
    #where solids are involved

    weights = calculate_weight_solids(zenodo_path, 
                                      scenario_name, 
                                      countries)
    
    fuels_to_merge = list(weights.keys())

    # Filters the dataframe with the fuels which need to be merged
    df_prices_pivot = df.pivot(index= ['Region', 'Year'], 
                               columns='Fuel', 
                               values='price_eur_kwh')

    w = weights.reindex(df_prices_pivot.index) 

    df_prices_pivot['Solids'] = (df_prices_pivot['Lignite'] * w['Lignite']      
                                 + df_prices_pivot['Hardcoal'] * w['Hardcoal']  
                                )

    df_solids = df_prices_pivot[['Solids']].reset_index().melt(id_vars=['Region', 'Year'], 
                                                               value_vars='Solids', 
                                                               var_name='Fuel', 
                                                               value_name='price_eur_kwh'
                                                            )
    df_combined = pd.concat([df, df_solids], ignore_index=True)

    df_combined.drop(df[df['Fuel'].isin(fuels_to_merge)].index, inplace=True)
    return df_combined

def wa_emission_factors(df, zenodo_path, scenario_name, countries):
    weights = calculate_weight_solids(zenodo_path, 
                                      scenario_name, 
                                      countries)
    coeff = weights.iloc[0].to_dict()

    total = 0
    for f,w in coeff.items():
        value = df.loc[df["Fuel"] == f, 'Emission factor (Mtn Co2/GWh_f)'].iloc[0]
        total += value*w

    return total 

def fuel_prices_geomec(df, fuel_mapping):
    #Adapts the dataframe to be complying with Geomec
    map = create_map(fuel_mapping,
                     source='genmod',
                     target='geomec')
    #Replace the matching values, drops and rename columns
    df.Fuel = df.Fuel.replace(map)
    df = df.rename(columns={'Fuel': 'comm',
                            'Region': 'nr',
                            'Year':'t_all',
                            'price_eur_kwh': 'value'})
    return df

def filter_dataframe(df,scenario_name, countries):
    df = fix_country_codes(df)
    #Choose scenario
    df_filt = df[df['Model Version'].str.contains(scenario_name)]
    #Filters by country
    if countries is not None:
            df_filt = df_filt.loc[
            df_filt['Region'].isin(countries)
            ].copy()
    #df_filt = df_filt.loc[df_filt.Region.isin(countries)]
    df_filt = df_filt.copy()
    return df_filt

def interpolate_prices(prices, Value, start_year, end_year, target_year):
    rows = []
    for (region, fuel), df_fuel in prices.groupby(["Region", "Fuel"]):
        v_start = df_fuel.loc[df_fuel["Year"] == start_year, Value].iloc[0]
        v_end = df_fuel.loc[df_fuel["Year"] == end_year, Value].iloc[0]
        v_target = v_start + (v_end - v_start) * ((target_year - start_year) / (end_year - start_year))

        rows.append({
            "Region": region,
            "Fuel": fuel,
            "Year": target_year,
            Value: v_target
        })

    return pd.DataFrame(rows)


def get_fuel_prices( zenodo_path, scenario_name, countries, save_path,fuel_mapping):
    file = os.path.join(zenodo_path,'output_endogenous_fuelcosts.csv')

    # Open the file and fix the country codes
    df = pd.read_csv(file)
    df_scen = filter_dataframe(df,
                               scenario_name, 
                               countries)
    
    
    # Transform it into eur/kwh
    df_scen = df_scen[df_scen.Unit == 'Fuel Costs in MEUR/PJ']
    df_scen['price_eur_kwh'] = df_scen['Value ']*0.0036
    
    # Gets output
    prices = df_scen[['Fuel',
                      'Region',
                      'Year',
                      'price_eur_kwh']].reset_index(drop=True)
 
    # Calculates the weighted average of missing parameters first
    output = wa_price_solids(prices, 
                            zenodo_path, 
                            scenario_name, 
                            countries)

    output_2023 = interpolate_prices(
        prices=output,
        Value="price_eur_kwh",
        start_year=2018,
        end_year=2025,
        target_year=2023
    )
    output = output[output["Year"] != 2023]
    output = pd.concat([output, output_2023], ignore_index=True)
    output = fuel_prices_geomec(output, fuel_mapping)

    #Saves the output
    output.to_csv(save_path, 
                  index=False)

    return output

def get_emissions_factors(path, scenario_name, countries, save_path):
    # Open emissions data
    path_emi = os.path.join(path,'emission_factors_data.csv')
    emi_df = pd.read_csv(path_emi,
                         skiprows=2,
                         names=['Fuel',
                                'Emission factor (t CO2/TJ)',
                                'Net calorific value (TJ/Gg)',
                                'Source',
                                'Emission factor (tCO2/ktoe)'])
    
    emi_df.replace('— ', np.nan, inplace=True)
    emi_df['Emission factor (Mtn Co2/GWh_f)'] = emi_df['Emission factor (t CO2/TJ)'].astype(float) * 3.6 / 1e6
    emi_df['Fuel'] =  emi_df['Fuel'].str.strip()

    #Creates a dataframe with the emissions data
    fuels_map = {'Gas/Diesel oil': 'Oil',
                 'Anthracite': 'Hardcoal',
                 'Lignite': 'Lignite',
                 'Natural gas': 'NatGas',
                 'Peat': 'Biomass'
                }
    fuels = list(fuels_map.keys())

    emissions =  emi_df.loc[emi_df.Fuel.isin(fuels)]
    emissions['Fuel'] = emissions['Fuel'].replace(fuels_map)

    emi_wa = wa_emission_factors(emissions,
                                zenodo_path,
                                scenario_name, 
                                countries)
    
    final = emissions[['Fuel', 'Emission factor (Mtn Co2/GWh_f)']]

    drop_fuels = ['Lignite', 'Hardcoal']
    final = final[~final.Fuel.isin(drop_fuels)]

    final.rename(columns={'Fuel':'prim',
                           'Emission factor (Mtn Co2/GWh_f)':'value'},
                  inplace=True)
    
    new_row = pd.Series({"prim": "Solids", "value": emi_wa})

    output = pd.concat([final, new_row.to_frame().T], ignore_index=True)

    #Saves the output
    save_file = os.path.join(save_path,'emission_factor_fuel.csv')
    output.to_csv(save_file, index=False)    
   
    return output

#%%
if __name__=='__main__':

    #Global Parameters___________________
    input_scenario = snakemake.wildcards.scenario
    scenario_name = adapt_scenario_names(input_scenario)
    
    countries = snakemake.params.countries

    #Mapping ____________________________
    fuel_mapping = snakemake.input.mapping

    #Paths_______________________________
    zenodo_path = snakemake.input.gen_mod_dir
    save_path = snakemake.output.fuel_price

    # Run script ________________________
    get_fuel_prices(zenodo_path=zenodo_path,
                    scenario_name=scenario_name,
                    countries=countries,
                    save_path=save_path,
                    fuel_mapping=fuel_mapping)



# %%
