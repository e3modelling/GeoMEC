#%%

import os
import pandas as pd
import numpy as np
import requests
import zipfile
import tarfile
import gzip
import shutil


# %%

def download_zenodo_data(url):
    response = requests.get(url)
    if response.status_code == 200:
        r = response.json()
        name = r["metadata"]["title"]

        print("Title:", name)
        print("Creators:", r["metadata"]["creators"])

    else:
        print("Error:", response.status_code, response.text)

    return r  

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

    # GZ (single file)
    elif filename.endswith(".gz") and not filename.endswith(".tar.gz"):
        print(f"Decompressing GZ: {filename}")
        output_path = os.path.join(dirname, filename[:-3])
        with gzip.open(path, "rb") as f_in, open(output_path, "wb") as f_out:
            shutil.copyfileobj(f_in, f_out)
        return
    
    else: 
        print(f"No decompression needed: {filename}")

def retrieve_zenodo_GenMOD(record_id,path):
    #Url to retrieve
    url = f"https://zenodo.org/api/records/{record_id}"

    #Gets record metadata
    data = download_zenodo_data(url)

    #Creates path for the data
    zen_path = os.path.join(path, 'base_data', 'Zenodo_GENeSYS-MOD')
    os.makedirs(zen_path, exist_ok=True) 

    files = [download_zenodo_file(f, zen_path) for f in data["files"]]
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

    #TODO: Find more elegant/direct way of calculating the weights

    con_dict = {}
    for year,df_y in df_solids.groupby('Year'):
        y_dict = {}

        for fuel in fuel_solids:
            demands = df_y.loc[df_y.Fuel == fuel]['Value '].values
            result = sum(abs(demand) for demand in demands)
            y_dict[fuel] = result
        con_dict[year] = y_dict

    weights_dictionary = {}
    for y,d in con_dict.items():
        total_consumption = sum(d.values())
        year_w = {fuel:(value/total_consumption) for fuel,value in d.items()}
        weights_dictionary[y] = year_w

    weights_df = pd.DataFrame.from_dict(weights_dictionary, 
                                        orient="index")

    return weights_df


def wa_price_solids(df, zenodo_path, scenario_name, countries):
    #Function to calculate the Weighted Average of the parameters
    #where solids are involved

    weights = calculate_weight_solids(zenodo_path, 
                                      scenario_name, 
                                      countries)
    
    fuels_to_merge = list(weights.keys())

    # Filters the dataframe with the fuels which need to be merged
    df_prices_pivot = df.pivot(index='Year', 
                               columns='Fuel', 
                               values='price_eur_kwh')


    weights.index = weights.index.astype(int)  # make sure Year is int
    weights = weights.loc[df_prices_pivot.index]  # align years

    df_prices_pivot['Solids'] = (df_prices_pivot['Lignite'] * weights['Lignite'] 
                                 + df_prices_pivot['Hardcoal'] * weights['Hardcoal']
                                )
    
    df_solids = df_prices_pivot[['Solids']].reset_index().melt(id_vars='Year', 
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
        
def create_map(df,fuel_mapping):
    f_map = pd.read_csv(fuel_mapping)
    d_map = dict(zip(f_map['GenMOD'], f_map['GeoMEC']))    
    return d_map

def fuel_prices_geomec(df, fuel_mapping):
    #Adapts the dataframe to be complying with Geomec
    map = create_map(df,fuel_mapping)
    #Calcualtes the wa of lignitie and hardcoal
    # df = wa_solids(df)
    #Replace the matching values, drops and rename columns
    df.Fuel = df.Fuel.replace(map)
    df = df.rename(columns={'Fuel': 'prim',
                            'Year':'t_all',
                            'price_eur_kwh': 'value'})
    return df

def filter_dataframe(df,scenario_name, countries):
    df = fix_country_codes(df)
    #Choose scenario
    df_filt = df.loc[df['Model Version'] == scenario_name]
    #Filters by country
    df_filt = df_filt.loc[df_filt.Region.isin(countries)]
    df_filt = df_filt.copy()
    return df_filt


def get_fuel_prices( zenodo_path, scenario_name, countries, save_path,fuel_mapping):
    file = os.path.join(zenodo_path,'output_endogenous_fuelcosts.csv')

    # Open the file and fix the country codes
    df = pd.read_csv(file)
    df_scen = filter_dataframe(df,
                               scenario_name, 
                               countries)
    # Transform it into eur/kwh
    df_scen = df_scen[df_scen.Unit == 'Fuel Costs in MEUR/PJ']
    df_scen['price_eur_kwh'] = df_scen['Value ']*0.036
    
    # Gets output
    prices = df_scen[['Fuel',
                      'Year',
                      'price_eur_kwh']].reset_index(drop=True)
 

    # Calculates the weighted average of missing parameters
    output = wa_price_solids(prices, 
                            zenodo_path, 
                            scenario_name, 
                            countries)

    # Adequates the parameter to GeoMECS input
    output = fuel_prices_geomec(output, fuel_mapping)

    #Saves the output
    save_file = os.path.join(save_path,'fuel_price.csv')
    output.to_csv(save_file, index=False)

    return output

def get_emissions_factors(path, scenario_name, countries, save_path,fuel_mapping):
    # Open emissions data
    path_emi = os.path.join(path,'base_data','emission_factors_data.csv')
    emi_df = pd.read_csv(path_emi,
                         skiprows=2,
                         names=['Fuel',
                                'Emission factor (t CO2/TJ)',
                                'Net calorific value (TJ/Gg)',
                                'Source',
                                'Emission factor (tCO2/ktoe)'])
    
    emi_df.replace('— ', np.nan, inplace=True)
    emi_df['Emission factor (Mtn Co2/GWh_f)'] = emi_df['Emission factor (t CO2/TJ)'].astype(float) * 3.6 / 1e6
    emi_df.Fuel =  emi_df.Fuel.str.strip()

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
    scenario_name = 'Go RES v1.2'
    countries = ['EL']

    path = os.path.dirname(os.getcwd())
    zenodo_path = os.path.join(path, 'base_data','Zenodo_GENeSYS-MOD') #change in a future iteration to fetch it directly (Maybe creating it from the name of the zenodo record)
    save_path = os.path.join(path, 'base_data', 'output_files')

    #Parameters _________________________
    record_id = '17249700'

    #File names _________________________
    fuel_prices = 'output_endogenous_fuelcosts' #In future write the path to the correct file inside the input data file

    #Mapping ____________________________
    fuel_mapping = os.path.join(path, 'base_data','fuels_mapping_GenMOD.csv')



# %%
    # Run script ________________________
    get_fuel_prices(zenodo_path=zenodo_path,
                    scenario_name=scenario_name,
                    countries=countries,
                    save_path=save_path,
                    fuel_mapping=fuel_mapping)



# %%
