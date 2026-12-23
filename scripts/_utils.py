# GeoMEC © 2025 by WSP Hellas (formerly E3Modelling)
# SPDX-License-Identifier: AGPL-3.0-or-later

import datetime
import os
import re
import unicodedata

import geopandas as gpd
import pandas as pd

import gams.transfer as gt

def create_country_code_to_name_mapping(country_code_mapping, from_code_to_name=True):
    # Creates a mapping from country code to country name
    mapping_df = pd.read_csv(country_code_mapping)
    if from_code_to_name:
        mapping = dict(zip(mapping_df['Code'], mapping_df['Country']))
    else:
        mapping = dict(zip(mapping_df['Country'], mapping_df['Code']))
    return mapping

def create_nuts_gdf(shape_file, crs):
    # Reads the files, creates the geodatasframe and changes crs
    gdf_nuts = gpd.read_file(shape_file)
    gdf_nuts = gdf_nuts.to_crs(crs)
    return gdf_nuts

def create_nodes_gdf(data, crs):
    # Reads the files, creates the geodataframe and changes crs
    # First check if the input is already a dataframe
    if isinstance(data, pd.DataFrame):
        df = data.copy()
    else:
        df = pd.read_csv(data, sep=',')
    gdf = gpd.GeoDataFrame(df, 
                           geometry=gpd.points_from_xy(df.lon, df.lat), 
                           crs='EPSG:4326')
    gdf = gdf.to_crs(crs)
    return gdf

def calculate_point_in_polygon(buses, regions, nuts_level):
    # Selects the level of the NUTS Regions
    regions = regions.loc[regions.LEVL_CODE==nuts_level]
    # Calculates the Point in Polygon (PIP) query 
    pip_gdf = gpd.tools.sjoin(buses, 
                              regions, 
                              predicate="within", 
                              how='left')
    # Drops unnecesary columns 
    drop_columns = [
        'index_right', 
        'CNTR_CODE', 
        'NAME_LATN',
        'NUTS_NAME',
        'MOUNT_TYPE', 
        'URBN_TYPE', 
        'COAST_TYPE', 
        'LEVL_CODE'
        ]
    pip_gdf.drop(columns = drop_columns,
                 inplace=True)
    return pip_gdf

def allocate_nodes_to_nuts(nodes_df, shape_file, nuts_level, crs):
    buses_gdf = create_nodes_gdf(nodes_df, crs)

    regions_gdf = create_nuts_gdf(shape_file, crs)
    # Calculates the gdf with the points in polygon
    allocation_df = calculate_point_in_polygon(buses_gdf, 
                                               regions_gdf, 
                                               nuts_level)
    return allocation_df

def check_if_list(param):
    if isinstance(param, list):
        return param
    else:
        return [param]

def NUTS_shapes_from_shp(shape_file:str, country_code:list, nuts_level) -> gpd.GeoDataFrame:
    # Opens shp file
    shape = gpd.read_file(shape_file)
    # Filters the shp file by region and country
    nuts_level = check_if_list(nuts_level)
    nuts_shape = shape.loc[shape.LEVL_CODE.isin(nuts_level)]
    if country_code=='all':
        return nuts_shape
    else:
        country_shape = nuts_shape.loc[nuts_shape.CNTR_CODE.isin(country_code)]
        return country_shape


# DEC0 (Saarland) that Excel turned into a date: "Dec-00", 2000-12-01, 01/12/2000, 12/1/2000, 36861
dec0_as_date = re.compile(r"DEC-?0{1,2}|2000-12-01( 00:00:00)?|0?1/12/(2000|00)|12/0?1/(2000|00)|36861(\.0)?")

def clean_cols(df):
    df = df.copy()
    df.columns = df.columns.astype(str).str.replace(r"\s+", " ", regex=True).str.strip()
    return df

def normalise_name(name):
    # lower case, without accents and punctuation, so that labels of different sources can be matched
    text = unicodedata.normalize("NFKD", str(name).strip().lower())
    text = "".join(char for char in text if not unicodedata.combining(char))
    output = re.sub(r"\s+", " ", re.sub(r"[^\w]+", " ", text)).strip()
    return output

def clean_DEC0_value(v):
    # one NUTS2 code read from a file: text, without spaces, upper case; DEC0 written as a date (text or a date
    # cell of an xlsx) becomes DEC0 again; empty cells stay empty
    if v is None or (not isinstance(v, str) and pd.isna(v)):
        return v
    if isinstance(v, datetime.date):
        if (v.year, v.month) == (2000, 12):
            return "DEC0"
        output = str(v)
        return output
    s = str(v).strip().upper()
    if dec0_as_date.fullmatch(s):
        return "DEC0"
    return s

def clean_nuts2(values):
    output = pd.Series(values).map(clean_DEC0_value)
    return output

def filter_df_by_nuts2(df, nuts2_list_file, region_column='Region', value_column='value'):
    valid_nuts = pd.read_csv(nuts2_list_file)['NUTS_ID']
    # Flags NUTS2 codes (valid country prefix + 2 characters) missing from the list
    regions = df[region_column].astype(str)
    is_nuts2 = (regions.str.len() == 4) & regions.str[:2].isin(valid_nuts.str[:2])
    drop_mask = is_nuts2 & ~regions.isin(valid_nuts)
    nonzero_df = df.loc[drop_mask & df[value_column].fillna(0).ne(0)]
    if not nonzero_df.empty:
        print(f'NUTS2 not in list with non-zero {value_column}:\n{nonzero_df.to_string(index=False)}')
    return df.loc[~drop_mask].reset_index(drop=True)

def filter_df_by_country(df:pd.DataFrame, country_codes:list, region_column:str='Region') -> pd.DataFrame:
    country_df = df.copy()
    country_df['country'] = country_df[region_column].str[:2]
    filt_df = country_df[country_df.country.isin(country_codes)]
    output_df = filt_df.drop(columns='country')
    return output_df

def create_map(map_file_path:str, source:str, target:str) -> dict:
    f_map = pd.read_csv(map_file_path)
    d_map = dict(zip(f_map[source], f_map[target]))    
    return d_map

def save_df_as_csv(df, save_dir, file_name, index=False):
    file_path = os.path.join(save_dir,
                             f'{file_name}.csv')
    df.to_csv(file_path,
              index=index)
    
def save_single_param_gdx(df, param_name, output_folder):
    m = gt.Container()

    dimensions = df.columns[:-1].to_list()
    m.addParameter(name=param_name,
                   domain=dimensions,  
                   records=df, 
                           )
    file_path = os.path.join(output_folder,
                             f'{param_name}.gdx')
    m.write(file_path)

def save_df_as_file(df, name, output_folder, mode:str):
    # Function to save a df as csv, gdx or both based on the mode selected
    # 'gdx' , 'csv' or 'both'

    if mode == 'gdx':
        save_single_param_gdx(df=df, 
                              param_name=name, 
                              output_folder=output_folder)
    elif mode == 'csv':
        save_df_as_csv(df=df, 
                       save_dir=output_folder, 
                       file_name=name, 
                       index=False)
    elif mode == 'both':
        save_single_param_gdx(df=df, 
                              param_name=name, 
                              output_folder=output_folder)
        save_df_as_csv(df=df, 
                       save_dir=output_folder, 
                       file_name=name, 
                       index=False)
    else:
        raise Exception("Posible modes: 'gdx', 'csv' or 'both'")

def get_countries(countries):

    if isinstance(countries, list):
        return countries
    
    if isinstance(countries, str):
        if countries == "north_sea":
            ns = ['DE', 'BE', 'NL', 'NO', 'DK', 'UK', 'FR']
            return ns
        if countries == 'lombardy':
            it = ['IT']
            return it
        else:
            raise ValueError(
                f"Unknown region '{countries}'. Use 'north_sea', 'lombardy' or a list of country codes."
            )

def adapt_scenario_names(scenario_name):
    # Function to adapt the scenario names to the GENeSYS-MOD names
    map_scenario_names = {"GoRES": "Go RES",
                          "NECP_Essentials": "NECP"}
    if scenario_name in map_scenario_names.keys():
        new_scenario_name = map_scenario_names[scenario_name]
        return new_scenario_name
    else:
        return scenario_name
    

