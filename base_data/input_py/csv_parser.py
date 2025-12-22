#%%
import pandas as pd
import os
import glob

#%%
def get_unique(files, mode):
    #Mode for selecting the unique data o for sectors, 1 for type
    map = {'sector':0,
            'type':1}
    parameter = map[mode]
    
    unique = []
    for file in files:
        name = os.path.basename(file)
        sector = name.split('_')[parameter]
        if sector not in unique:
            unique.append(sector) 
    return unique

def filter_df(file,nuts_level, countries):
    df = pd.read_csv(file)
    countries_to_check = '|'.join(countries)
    filt = df.loc[(df.NUTSlevel == nuts_level)
                    & df.NUTScode.str.contains(countries_to_check)]
    return filt

def create_dataframe(files, category,nuts_level,countries):
    data = [file for file in files if category in os.path.basename(file)]

    cat_df = pd.DataFrame(columns=['sector',
                                   'label',
                                   'r',
                                   't_all',
                                   'value'])

    for item in data:
        name = os.path.basename(item)
        sector = name.split('_')[0]
        label = '_'.join(name.split('_')[2:-2])
    
        df = filter_df(item,nuts_level,countries)
        df_t = df.melt(id_vars=["NUTScode",
                                "NUTSlevel"],
                       var_name="t_all",
                       value_name="value")
        df_t['sector'] = sector
        df_t['label'] = label

        df_t = df_t.rename(columns={'NUTScode': 'r'})

        df_t = df_t[['sector',
                     'label',
                     'r',
                     't_all',
                     'value']]
        
        cat_df = pd.concat([cat_df, df_t],
                           ignore_index=True)

    cat_df = cat_df.dropna()
    print(cat_df.head(50))
    return cat_df
        

def create_industrial_data(path,nuts_level,countries):
    categories = ['Energy intensity (toet of output)',
                    'Physical output (kt)',
                    'Energy consumption (ktoe)',
                    'Physical output (kt steel)']
    
    files = glob.glob(path + '/*.csv')
    
    for cat in categories:
        df = create_dataframe(files, cat, nuts_level,countries)
        name_file = f'{cat}.csv'
        save_file = os.path.join(save_path,name_file)
        df.to_csv(save_file, index=False)



# %%
if __name__ == '__main__':
    # Parameters________________________________
    path = os.path.dirname(os.getcwd())
    ind_data = os.path.join(path, 
                            'base_data',
                            'II-sim - Industrial data set') 
    save_path = os.path.join(path,
                                'base_data', 
                                'output_files')
    
    nuts_level = 2
    countries = ['EL']
# %%
    # Run scripts________________________________
    create_industrial_data(path=ind_data,
                           nuts_level=nuts_level,
                           countries=countries)

# %%
