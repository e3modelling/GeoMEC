#%%
import pandas as pd
import os

from eurostat import get_data_df

# %%
def get_gdp(countries, base_data_path, save=True):
    # Gets the data from eurostat
    df = get_data_df('nama_10r_2gdp')
    gdp = df.loc[df['unit'] == 'MIO_EUR']

    # Filters the data by country
    regex = '|'.join(countries)
    gdp = gdp.loc[gdp['geo\TIME_PERIOD'].str.contains(regex)]  #Change by isin()

    # Gets national and regional data
    gdp_nuts0 = gdp.loc[gdp['geo\TIME_PERIOD'].str.len() == 2]
    gdp_nuts2 = gdp.loc[gdp['geo\TIME_PERIOD'].str.len() == 4]

    #Modify them to get the csv ready for GeoMEC
    gdp_nuts0 = gdp_nuts0.rename(columns={'geo\TIME_PERIOD': 'r'})
    gdp_nuts2 = gdp_nuts2.rename(columns={'geo\TIME_PERIOD': 'r'})

    gdp_nuts0.drop(columns=['freq', 'unit'], inplace=True)
    gdp_nuts2.drop(columns=['freq', 'unit'], inplace=True)
    
    gdp_nuts0.reset_index(drop=True, inplace=True)
    gdp_nuts2.reset_index(drop=True, inplace=True)

    if save:
        path_gdp_0 = os.path.join(base_data_path, 'output_files','gdp_nuts0.csv')
        path_gdp_2 = os.path.join(base_data_path, 'output_files', 'gdp_nuts2.csv')

        gdp_nuts0.to_csv(path_gdp_0)
        gdp_nuts2.to_csv(path_gdp_2)

    return gdp_nuts0, gdp_nuts2

def get_population(countries, nuts2_pop_path, base_data_path, save=True):
    df = get_data_df('demo_gind')
    pop_nuts0 = df.loc[df['indic_de'] == 'AVG']

    pop_nuts0 = pop_nuts0.loc[pop_nuts0['geo\TIME_PERIOD'].isin(countries)]
    pop_nuts0 = pop_nuts0.rename(columns={'geo\TIME_PERIOD': 'r'})
    pop_nuts0.drop(columns=['freq', 'indic_de'], inplace=True)

    pop_nuts2 = pd.read_csv(nuts2_pop_path, thousands='.')
    pop_nuts2 = pop_nuts2.rename(columns={'area': 'r',
                                          'pop':'value'})
    
    pop_nuts0.reset_index(drop=True, inplace=True)
    pop_nuts2.reset_index(drop=True, inplace=True)

    if save:
        path_gdp_0 = os.path.join(base_data_path, 'output_files','pop_nuts0.csv')
        path_gdp_2 = os.path.join(base_data_path, 'output_files', 'pop_nuts2.csv')

        pop_nuts0.to_csv(path_gdp_0, index=False)
        pop_nuts2.to_csv(path_gdp_2, index=False)

    return pop_nuts0,pop_nuts2





# %%
if __name__ == '__main__':

    #Parameters________________
    path = os.path.dirname(os.getcwd())
    base_data_path= os.path.join(path, 'base_data')
    nuts2_pop_path = os.path.join(base_data_path,'nuts2_population_2024.csv')

    countries = ['EL']


    #Run script________________





# %%
