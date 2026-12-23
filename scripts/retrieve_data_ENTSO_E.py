# GeoMEC © 2025 by WSP Hellas (formerly E3Modelling)
# SPDX-License-Identifier: AGPL-3.0-or-later


import logging
import numpy as np
import os
import requests
import pandas as pd

from entsoe.entsoe import EntsoePandasClient
from entsoe.exceptions import NoMatchingDataError
from entsoe.mappings import NEIGHBOURS

from _utils import save_df_as_file
# %%
# NOTE: In public code get variable from .env
ENTSOE_API_KEY='17dbd587-5e74-46db-b875-15626ab80412'
client= EntsoePandasClient(api_key=ENTSOE_API_KEY)

logger = logging.getLogger(__name__)

def create_year_time_stamp(base_year):
    start = pd.Timestamp(f'{base_year}0101',
                         tz='Europe/Brussels')
    next_year = str(int(base_year) + 1)
    end = pd.Timestamp(f'{next_year}0101',
                         tz='Europe/Brussels')
    return start, end

def get_neighbouring_countries(countries):
    # Flter selected neighbouring countries from all possible ones
    # Outflow parameter specifies if the flow is from the coutries to the neighbours
    # (exports) or from the neighbours to the countries (imports)
        # Drop outdated or unwanted keys
    drop_bz_keys = [
        'DE_AT_LU', 
        'RS', 
        'BY'
        ]
    [NEIGHBOURS.pop(bidding_zone, None) for bidding_zone in drop_bz_keys]

    connections  = {k: v 
                for k, v in NEIGHBOURS.items()
                if k.split("_", 1)[0] in countries
                }

    return connections

def get_parameters_df(df):
    # Creates dict with the parameters
    param = {}
    # Gets parameters from df to ensure consistency with other df's
    param['time_delta'] = pd.to_timedelta(np.diff(df.index).min())
    try:
        param['n_columns'] = len(df.columns)
    except:
        param['n_columns'] = 0
    return param

def fix_columns_flow_df(df, source, target):
    try:
        df.index = pd.to_datetime(df['index'])
        new_df = df.drop(columns = ['index'])
        return new_df
    except:
        logger.info(f'{source}->{target} Dataframe has more than 1 column')

def check_flow_df(cb_flow, from_country, to_country):
    # Calculates df parameters
    par = get_parameters_df(cb_flow)

    if par['n_columns'] > 0:
        cb_flow = fix_columns_flow_df(cb_flow, from_country, to_country)

    elif par['time_delta'] != pd.Timedelta(hours=1):
        cb_flow = cb_flow.resample('h').mean()

    else:
        return cb_flow
    
    return cb_flow

def get_cross_border_physical_flow(client, from_country, to_country, start, end):
    cb_flow = client.query_crossborder_flows(country_code_from=from_country , 
                                                country_code_to=to_country, 
                                                start=start, 
                                                end=end)
    
    final_flow_df = check_flow_df(cb_flow, 
                                  from_country=from_country, 
                                  to_country=to_country)
    return final_flow_df

def calculate_unidirectionl_cross_border_flow(client, country, neighbor, start, end, mode):
    flows_mode = {
        'imports': (neighbor, country),
        'exports': (country, neighbor)
        }
    try:
        source, target = flows_mode[mode]
    except KeyError:
        raise ValueError('Mode should be either "exports" or "imports".')
    
    print(f' Mode:{mode}  Calculating {source}->{target}')

    flow_df = get_cross_border_physical_flow(client=client,
                                                from_country=source, 
                                                to_country=target, 
                                                start=start, 
                                                end=end)
    
    return flow_df

def calculate_net_cross_border_flow(client, country, neighbor, start, end):
    flow_exports = get_cross_border_physical_flow(client=client,
                                                from_country=country, 
                                                to_country=neighbor, 
                                                start=start, 
                                                end=end)
    flow_imports = get_cross_border_physical_flow(client=client,
                                                from_country=neighbor, 
                                                to_country=country, 
                                                start=start, 
                                                end=end)
    
    print(f' Calculating {neighbor} -> {country} net import flow')
    
    net_imports = flow_imports - flow_exports    # type: ignore
    return net_imports

def calculate_cross_border_flow(client, country, neighbor, start, end, mode):
    if mode in ['exports', 'imports']:
        flow_df = calculate_unidirectionl_cross_border_flow(client, 
                                                            country, 
                                                            neighbor, 
                                                            start, 
                                                            end, 
                                                            mode)
    if mode == 'net':
        flow_df = calculate_net_cross_border_flow(client, 
                                                  country, 
                                                  neighbor, 
                                                  start, 
                                                  end)

    else:
        raise ValueError('mode should be either "net", "exports" or "imports".')
    
    return flow_df

def calculate_all_physical_crossborder_flows(client, base_year, start, end, countries, mode):
    cross_border_connections = get_neighbouring_countries(countries)
    all_cb_flows = {}
    for country, neighbours in cross_border_connections.items():
        
        # Creates a dataframe to store the flows from each source
        dt_index = pd.date_range(f'{base_year}-01-01', 
                                 periods=8760, 
                                 freq="h",
                                 tz='Europe/Brussels')
        crossborder_flows = pd.DataFrame(index=dt_index)
        for neighbor in neighbours:
            logger.info(f'Retrieving {country} -> {neighbor}')
            try:
                flow_df = calculate_cross_border_flow(client=client,
                                                      country=country, 
                                                      neighbor=neighbor, 
                                                      start=start, 
                                                      end=end, 
                                                      mode=mode)
            except NoMatchingDataError:
                logger.warning(f'{country} -> {neighbor} : No Data Avaliable')
                continue

            crossborder_flows[neighbor] = flow_df
        
        all_cb_flows[country] = crossborder_flows
    
    return all_cb_flows

def create_df_from_flows_dict(cross_border_trades_dict, mode):
    df_to_concat = []

    if mode == 'exports':
        for source, flows in cross_border_trades_dict.items():
            targets = flows.columns
            flows['source'] = source
            flows_datetime = flows.reset_index(names='datetime')
            melt_df = pd.melt(flows_datetime, 
                            id_vars=['source',
                                    'datetime' ], 
                            value_vars=targets)
            final_df = melt_df.rename(columns={'variable':'target'})
            df_to_concat.append(final_df)

    if mode in ['imports', 'net']:
        for target, flows in cross_border_trades_dict.items():
            sources = flows.columns
            flows['target'] = target
            flows_datetime = flows.reset_index(names='datetime')
            melt_df = pd.melt(flows_datetime, 
                            id_vars=['target',
                                    'datetime' ], 
                            value_vars=sources)
            final_df = melt_df.rename(columns={'variable':'source'})
            df_to_concat.append(final_df)

    else: 
        raise ValueError('Mode should be either "net", "exports" or "imports".')

    concat_df = pd.concat(df_to_concat,
                          ignore_index=True)
    
    output_df = concat_df[['datetime',
                           'source',
                           'target',
                           'value']]
    return output_df

def drop_national_trade_flows(cross_border_trades_df):
    international_flows = cross_border_trades_df[
        cross_border_trades_df['source'].str.split('_', n=1).str[0]
        != cross_border_trades_df['target'].str.split('_', n=1).str[0]
        ].reset_index(drop=True)
    return international_flows

def obtain_year_crossborder_flows(base_year, countries, mode, save_file=None):
    client= EntsoePandasClient(api_key=ENTSOE_API_KEY)
    # Gets time boundaries
    start,end = create_year_time_stamp(base_year)
    # Calculates cross border trades
    cross_border_trades_dict = calculate_all_physical_crossborder_flows(client, 
                                                                        base_year, 
                                                                        start, 
                                                                        end, 
                                                                        countries,
                                                                        mode)
    # Build dataframe with the dictionary data
    cross_border_trades_df = create_df_from_flows_dict(cross_border_trades_dict,
                                                       mode)
    # Drops intra-country trades
    international_cross_border_trades_df = drop_national_trade_flows(cross_border_trades_df)
    
    # Save the dataframe 
    if save_file:
        international_cross_border_trades_df.to_csv(
            save_file,
            ignore_index=True
        )

    return international_cross_border_trades_df


# %%
if __name__ == '__main__':
    # Query parameters______________________
    base_year = snakemake.params.base_year
    countries = snakemake.params.countries

    # Paths________________________________
    output_file = snakemake.output.imports_exog


# %%
    # RUN ___________________________________
    cross_border_trades_df = obtain_year_crossborder_flows(base_year, 
                                                           countries, 
                                                           mode='net', 
                                                           save_file=output_file)


# %%
