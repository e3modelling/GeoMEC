#%%
import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import os
import pandas as pd
import rasterio

from osgeo import gdal, ogr, osr
from operator import itemgetter
from pathlib import Path
from pyproj import Transformer
from rasterstats import zonal_stats
from scipy.spatial import cKDTree
from shapely.geometry import Point, Polygon, LineString, MultiLineString, GeometryCollection
from shapely.ops import unary_union

from matplotlib import cm
from matplotlib.colors import ListedColormap


# %%
def check_path(path:str):
    # Function to check if path is correct
    if os.path.isfile(path):
        print(f'Load {path}')
    else:
        print(f'{path} is not a file')

def NUTS_shape(shape_file:str, country_code:list, NUTS_level:int) -> gpd.GeoDataFrame:
    # Opens shp file
    shape = gpd.read_file(shape_file)
    # Filters the shp file by region and country
    shape = shape.loc[(shape.LEVL_CODE == NUTS_level)
                        & (shape.CNTR_CODE.isin(country_code))]
    return shape

def calculate_nuts_values(tiff_path, shape):
    # Opens raster file
    raster = rasterio.open(tiff_path)
    # Reprojects shp in case crs is not matchin
    if shape.crs != raster.crs:
        shape = shape.to_crs(raster.crs)
    # Calculates the values
    stats = zonal_stats(vectors=shape,            
                        raster=tiff_path,         
                        stats=["sum"],   
                        geojson_out=True)

    #Convert to GeoDataFrame
    gdf_stats = gpd.GeoDataFrame.from_features(stats)
    # Gets only the values per region
    df = gdf_stats[['NUTS_ID',"sum"]]
    df = df.rename(columns={'sum':'value'})
    return df


def calculate_offshore_nuts_values_1(tiff_path, shape):

    with rasterio.open(tiff_path) as src:
        raster = src.read(1)
        transform = src.transform
        crs = src.crs

        # Only keep non-NaN cells
        rows, cols = np.where(~np.isnan(raster))
        xs, ys = rasterio.transform.xy(transform, rows, cols)
        raster_points = np.column_stack([xs, ys])

    # Convert raster points to GeoDataFrame
    raster_gdf = gpd.GeoDataFrame(
        {"value": raster[rows, cols]},
        geometry=[Point(x, y) for x, y in raster_points],
        crs=crs
    )
    
    points = raster_gdf.geometry.to_list()
    polys = shape.geometry.to_list()
    

    # Calculate the closest region for each of the points, and stores them in a  dictionary
    mapping_points = {}

    for point in points:
        min_poly = min(polys, key=point.distance)
        mapping_points[point] = shape.loc[shape.geometry == min_poly].NUTS_ID.values[0]
    
    raster_gdf["NUTS_ID"] = raster_gdf["geometry"].map(mapping_points)
    results = raster_gdf.groupby('NUTS_ID').value.sum()
    return results

def adapt_wind(df):
    df.rename(columns={'NUTS_ID':'r'},
                inplace=True)
    df.value = df.value/1000
    df['type'] = 'Wind_Onshore'
    df = df[['type', 'r', 'value']]
    return df

def get_enspreso_wind_potentials_NUTS(dir, mode, shp_path, country_codes, NUTS_level, wind_scenario):
    # gets the shape file for the selected countries and NUTS level
    shape = NUTS_shape(shape_file=shp_path,
                        country_code=country_codes, 
                        NUTS_level=NUTS_level)
    
    # Calculates the NUTS2 values of the rasters
    tiff_path = os.path.join(dir, wind_scenario)
    
    if mode == 'onshore':
        results = calculate_nuts_values(tiff_path, shape)

    if mode == 'offshore':
        results = calculate_offshore_nuts_values(tiff_path, shape)

    results = adapt_wind(results)
    return results

#TODO
def offshore_regions(shp_path, country_codes, NUTS_level):
    shape = NUTS_shape(shape_file=shp_path,
                        country_code=country_codes, 
                        NUTS_level=NUTS_level)
    
def fix_country_codes(df):
    # Function to fix the country codes
    mapping = {'GR': 'EL'}

    for old_key, new_key in mapping.items():
        df.loc[df['country_code'].str.contains(old_key,
                                              na=False), 'country_code'] = new_key
    
    return df

def adapt_solar_potentials(df):

    new_columns = {'Capacity (GWe)_PV - roof/facades':'Solar_PV_roof_facades',
                     'Capacity (GWe)_PV - ground':'Solar_PV_ground',
                     'Capacity (GWe)_CSP - before storage':'Solar_th'}

    df.rename(columns=new_columns,
                inplace=True)
    
    df['Solar_PV'] = (df['Solar_PV_roof_facades']
                         + df['Solar_PV_ground']
                        )
    capacity_cols = ['Solar_PV_roof_facades',
                     'Solar_PV_ground',
                     'Solar_PV',
                     'Solar_th']
    
    df_long = df.melt(id_vars=["r"], 
                      value_vars=capacity_cols,    
                      var_name="type",
                      value_name="value")
    
    df_long = df_long[['type', 'r', 'value']]
    
    return df_long
    
def get_enspreso_solar_potentials_NUTS(solar_dir, country_codes):
    enspreso_data = os.path.join(solar_dir,'ENSPRESO_SOLAR_PV_CSP.csv')
    df = pd.read_csv(enspreso_data,
                     skiprows=1,
                     header=[0,1])
    df.columns = [f"{lvl1}_{lvl2}" for lvl1, lvl2 in df.columns]

    new_names = {'Unnamed: 0_level_0_NUTS2 OLD':'r_old',
                 'Unnamed: 1_level_0_NUTS2 NEW':'r',
                 'Unnamed: 2_level_0_Code':'country_code', 
                 'Unnamed: 3_level_0_Country':'country',
                 'Unnamed: 4_level_0_Capacity Factor':'capacity_factor',
                 'Capacity (GWe)_PV - roof/facades':'Capacity (GWe)_PV - roof/facades', 
                 'Unnamed: 6_level_0_PV - ground':'Capacity (GWe)_PV - ground',
                 'Unnamed: 7_level_0_CSP - before storage':'Capacity (GWe)_CSP - before storage',
                 'Power production (TWh)_PV - roof/facades':'Power production (TWh)_PV - roof/facades',
                 'Unnamed: 9_level_0_PV - ground':'Power production (TWh)_PV - ground',
                 'Unnamed: 10_level_0_CSP - before storage':'Power production (TWh)_CSP  before storage'}
    
    df.rename(columns=new_names,
                inplace=True)
    
    capacity = df.loc[:, ~df.columns.str.contains("Power")]
    capacity = fix_country_codes(capacity)

    filtered = capacity.loc[capacity.country_code.isin(country_codes)]

    final = adapt_solar_potentials(filtered)
    return final

def calculate_capacity_potentials(potentials_path, 
                                  shp_path, country_codes, 
                                  NUTS_level, 
                                  wind_scenario_onshore, 
                                  wind_scenario_offshore,
                                  save_path):
    # Paths
    on_dir = os.path.join(potentials_path,'Wind Onshore') 
    off_dir = os.path.join(potentials_path,'Wind Onshore')  
    solar_dir = os.path.join(potentials_path,'Solar')



    wind_onshore = get_enspreso_wind_potentials_NUTS(dir=on_dir, 
                                                     mode='onshore',
                                                     shp_path = shp_path,
                                                     country_codes = country_codes,
                                                     wind_scenario = wind_scenario_onshore,
                                                     NUTS_level = NUTS_level)
    
    # wind_offshore = get_enspreso_wind_potentials_NUTS(dir=off_dir, 
    #                                                  mode='offshore',
    #                                                  shp_path = shp_path,
    #                                                  country_codes = country_codes,
    #                                                  wind_scenario = wind_scenario_offshore,
    #                                                  NUTS_level = NUTS_level)
    
    solar = get_enspreso_solar_potentials_NUTS(solar_dir, country_codes)

    output = pd.concat([wind_onshore,
                        #wind_offshore,
                         solar],
                        axis=0, 
                        ignore_index=True)
    output = output.round(4)
    
    #Saves the output
    save_file = os.path.join(save_path,'max_potential.csv')
    output.to_csv(save_file, index=False)  

def biomass_potential(potentials_path, potential_scenario, save_path):
    potential_biomass_file = os.path.join(potentials_path,
                                          'Biomass',
                                          'ENSPRESO_BIOMASS.csv')
    
    bio_df = pd.read_csv(potential_biomass_file)
    bio_df = bio_df.loc[bio_df.NUTS0.isin(countries)]

    bio_scen = bio_df.loc[bio_df.Scenario == potential_scenario]
    aggregated = bio_scen.groupby(['NUST2', 'Year'],
                                   as_index=False)['NUTS2 Potential available by Bio Commodity'].sum()
    
    #Drops the missing values 
    aggregated = aggregated[aggregated['NUST2'] != '-']

    # Interpolate the values to get the 5 years steps
    value_cols = aggregated.select_dtypes('number').columns.drop('Year')

    output = (aggregated
                .sort_values(['NUST2', 'Year'])
                .groupby(['NUST2'], group_keys=False)
                .apply(
                    lambda g: (
                        g.set_index('Year')
                        .reindex(range(g.Year.min(), g.Year.max() + 1, 5))
                        .assign(**{
                            col: lambda x, c=col: x[c].interpolate()
                            for col in value_cols
                        })
                        .ffill()
                        .bfill()
                        .reset_index()
                        )
                    )
                )
    
    
    output.rename(columns={'NUST2':'r',
                              'Year':'t',
                              'NUTS2 Potential available by Bio Commodity':'value'},
                    inplace=True)
    
    output['value'] = output['value']*277.778
    output['comm'] = 'Biomass'

    output = output[['comm', 'r', 't','value']]
    output = output.round(4)

    #Saves the output
    save_file = os.path.join(save_path,'max_resource.csv')
    output.to_csv(save_file, index=False)  
    
    return output
    

def calculate_fuel_potentials(potentials_path, potential_scenario, save_path):
    bio_pot  = biomass_potential(potentials_path=potentials_path,
                                    potential_scenario=potential_scenario, 
                                    save_path=save_path)
    
    # In case of more fuels need to be calculated as max_resource
    # the fuctions can be included here

    return bio_pot
    
    

# %%
if __name__ == '__main__':
    # Input data _________________________________________________________
    path  = os.path.dirname(os.getcwd())  
    potentials_path = os.path.join(path, 'base_data', 'potentials')
    shp_path = os.path.join(path, 
                            'base_data', 
                            'shape_files', 
                            'NUTS_RG_01M_2024_3035.shp')
    
    save_path = os.path.join(path, 'base_data', 'output_files')

    countries = ['EL']
    NUTS_level = 2

    wind_scenario_onshore = 'OnWind_Ref_CapMW_CF20plus_EIGL.tif'  #Parameter to choose the scenario file
    wind_scenario_offshore = 'enspreso2_offshore_wind_floating_REF_MW_CF30.tif'
    biomass_scenario = 'ENS_Med' #String
#%%
    # Run script__________________________________________________________
    calculate_capacity_potentials(potentials_path = potentials_path, 
                                  shp_path = shp_path,
                                  country_codes = countries, 
                                  NUTS_level = NUTS_level, 
                                  wind_scenario_onshore = wind_scenario_onshore, 
                                  wind_scenario_offshore = wind_scenario_offshore,
                                  save_path=save_path)
    calculate_fuel_potentials(potentials_path=potentials_path,
                                    potential_scenario=biomass_scenario, 
                                    save_path=save_path)
    

# %%
