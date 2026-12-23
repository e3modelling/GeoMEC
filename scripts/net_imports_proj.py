# GeoMEC © 2025 by WSP Hellas (formerly E3Modelling)
# SPDX-License-Identifier: AGPL-3.0-or-later

from pathlib import Path
import numpy as np
import pandas as pd
import pycountry

def name_to_code(name):
    # GENeSYS-MOD country names -> codes of the energy balance file
    manual = {'United Kingdom': 'UK', 'Greece': 'GR', 'Turkey': 'TR', 'Non-EU-Balkans': 'ME'}
    if name in manual:
        return manual[name]
    return pycountry.countries.lookup(name).alpha_2  # raises on an unknown name, so no link is dropped silently

def read_genesys_balance(path, scenario, countries):
    df = pd.read_csv(path, usecols=['Model Version', 'Region', 'Sector', 'Fuel', 'Type', 'Year', 'Value'])
    df = df[
        (df['Model Version'] == scenario) &
        (df['Region'].isin(countries)) &
        (df['Sector'] == 'Trade') &
        (df['Fuel'] == 'Power') &
        (df['Type'].isin(['Import', 'Export'])) &
        (df['Year'] != 2018)].copy()

    df['Value'] = df['Value'] * 277.778  # PJ -> GWh
    output = df.pivot_table(index=['Region', 'Year'], columns='Type', values='Value', aggfunc='sum', fill_value=0).reset_index()
    output = output.rename(columns={'Region': 'nr', 'Year': 't', 'Import': 'Value_imp', 'Export': 'Value_exp'})
    output.columns.name = None
    return output[['nr', 't', 'Value_imp', 'Value_exp']]

def read_link_capacity(genesys_mod, scenario):
    df = pd.read_excel(genesys_mod)
    df = df[df['Variable'].astype(str).str.strip() == 'Network|Electricity|Capacity']
    df = df[df['Scenario'].astype(str).str.strip().str.startswith(scenario)].copy()
    year_cols = [col for col in df.columns if str(col).isdigit()]

    df[['source', 'target']] = df['Region'].astype(str).str.split('>', expand=True)
    names = pd.unique(pd.concat([df['source'], df['target']]).str.strip())
    codes = {n: name_to_code(n) for n in names}
    df['source'] = df['source'].str.strip().map(codes)
    df['target'] = df['target'].str.strip().map(codes)

    long = df.melt(id_vars=['source', 'target'], value_vars=year_cols, var_name='t', value_name='capacity')
    long['t'] = long['t'].astype(int)
    long['capacity'] = pd.to_numeric(long['capacity'], errors='raise')
    return long.dropna(subset=['capacity'])

def capacity_growth(long, base_year):
    # both directions per link: directional value kept, reverse only fills a missing direction
    rev = long.rename(columns={'source': 'target', 'target': 'source'})
    long = pd.concat([long, rev], ignore_index=True).drop_duplicates(['source', 'target', 't'], keep='first')

    # capacity in the base year (linear interpolation if the base year is not a model year)
    wide = long.pivot_table(index=['source', 'target'], columns='t', values='capacity')
    wide = wide.reindex(columns=sorted(set(wide.columns) | {base_year})).interpolate(axis=1, method='index', limit_area='inside')
    cap_base = wide[base_year].rename('capacity_base').reset_index()

    growth = long.merge(cap_base, on=['source', 'target'], how='left')
    growth['growth_factor'] = growth['capacity'] / growth['capacity_base']
    growth['growth_factor'] = growth['growth_factor'].replace([float('inf'), float('-inf')], float('nan')).fillna(1.0)  # no base capacity -> historical pattern only
    return growth[['source', 'target', 't', 'capacity_base', 'capacity', 'growth_factor']]

def historical_flows(df, base_year):
    df = df[df['datetime'].str[:4].astype(int) == base_year].copy()  # local time year, the +01:00 hours stay in 2023

    # bidding zones -> countries (DE_LU -> DE, NO_2 -> NO, DK_1 -> DK, IT_NORD -> IT, GB -> UK)
    df = df.rename(columns={'source': 'source_bz', 'target': 'target_bz'})
    df['nr_1'] = df['source_bz'].str[:2].str.upper().replace({'EL': 'GR', 'GB': 'UK'})
    df['nr_2'] = df['target_bz'].str[:2].str.upper().replace({'EL': 'GR', 'GB': 'UK'})

    # every zone border hour split into imports (>0) and exports (<0), nothing netted between different zone borders
    df['imports_hist'] = df['value'].clip(lower=0)
    df['exports_hist'] = (-df['value']).clip(lower=0)
    hist_bz_df = df.groupby(['nr_1', 'nr_2', 'source_bz', 'target_bz'], as_index=False)[['imports_hist', 'exports_hist']].sum()
    hist_bz_df[['imports_hist', 'exports_hist']] = hist_bz_df[['imports_hist', 'exports_hist']] / 1000  # MWh -> GWh
    return hist_bz_df

def read_historical_flows(netimports_path, base_year):
    df = pd.read_csv(netimports_path, usecols=['datetime', 'source', 'target', 'value'])
    return historical_flows(df, base_year)

def orient_borders(hist_bz_df, countries):
    # one row per zone border: partner -> group country, alphabetical by country if both are in the group
    hist = hist_bz_df.copy()
    flip = hist['nr_1'].isin(countries) & (~hist['nr_2'].isin(countries) | (hist['nr_1'] > hist['nr_2']))
    for a, b in [('nr_1', 'nr_2'), ('source_bz', 'target_bz'), ('imports_hist', 'exports_hist')]:
        hist.loc[flip, [a, b]] = hist.loc[flip, [b, a]].to_numpy()

    # internal borders are in the time series twice (mirrored), the mean keeps the flow once
    bz_borders = hist.groupby(['nr_1', 'nr_2', 'source_bz', 'target_bz'], as_index=False).agg(
        imports_hist=('imports_hist', 'mean'), exports_hist=('exports_hist', 'mean'), n_records=('imports_hist', 'size'))
    borders = bz_borders.groupby(['nr_1', 'nr_2'], as_index=False)[['imports_hist', 'exports_hist']].sum()
    return borders, bz_borders

def ras_balance(detail, balance_df, max_iter, tol):
    # directed flows of every border: source -> target (imports of target) and target -> source (exports of target)
    n = len(detail)
    flows = pd.concat([
        detail[['nr_1', 'nr_2', 't', 'weight_imp']].set_axis(['exporter', 'importer', 't', 'x'], axis=1),
        detail[['nr_2', 'nr_1', 't', 'weight_exp']].set_axis(['exporter', 'importer', 't', 'x'], axis=1)], ignore_index=True)
    targets = {
        'importer': balance_df.set_index(['nr', 't'])['Value_imp'],
        'exporter': balance_df.set_index(['nr', 't'])['Value_exp'].abs()}

    for iteration in range(1, max_iter + 1):
        # flows into each group country scaled to its imports, then flows out of it to its exports (countries outside the group are free)
        for side, target in targets.items():
            sums = flows.groupby([side, 't'])['x'].sum()
            factor = (target.rename_axis([side, 't']).reindex(sums.index) / sums).where(sums > 0, 1.0).fillna(1.0)
            flows['x'] = flows['x'] * factor.reindex(pd.MultiIndex.from_frame(flows[[side, 't']])).to_numpy()

        imp_sum = flows.groupby(['importer', 't'])['x'].sum().rename_axis(['nr', 't'])
        deviation = (imp_sum.reindex(targets['importer'].index) - targets['importer']).abs().max()
        if deviation < tol:
            break

    print(f'RAS: {iteration} iterations, max deviation {deviation:.2e} GWh')
    return flows['x'].iloc[:n].to_numpy(), flows['x'].iloc[n:].to_numpy()

def allocate_trade(balance_df, borders, growth_df, beta, max_iter, tol):
    # one row per border: nr_1 = source, nr_2 = target, imports / exports seen from the target
    countries = balance_df['nr'].unique()
    detail = borders[borders['nr_2'].isin(countries)].merge(balance_df[['t']].drop_duplicates(), how='cross')

    g_imp = growth_df.rename(columns={'source': 'nr_1', 'target': 'nr_2', 'growth_factor': 'gf_imp'})[['nr_1', 'nr_2', 't', 'gf_imp']]
    g_exp = growth_df.rename(columns={'source': 'nr_2', 'target': 'nr_1', 'growth_factor': 'gf_exp'})[['nr_1', 'nr_2', 't', 'gf_exp']]
    detail = detail.merge(g_imp, on=['nr_1', 'nr_2', 't'], how='left').merge(g_exp, on=['nr_1', 'nr_2', 't'], how='left')
    detail[['gf_imp', 'gf_exp']] = detail[['gf_imp', 'gf_exp']].fillna(1.0)  # border not in GENeSYS-MOD -> historical pattern only

    detail['beta'] = beta
    detail['weight_imp'] = detail['imports_hist'] * detail['gf_imp'] ** beta
    detail['weight_exp'] = detail['exports_hist'] * detail['gf_exp'] ** beta

    # weights scaled so that every group country gets exactly its GENeSYS-MOD imports and exports
    detail['imports_proj'], detail['exports_proj'] = ras_balance(detail, balance_df, max_iter, tol)
    detail['net_imports'] = detail['imports_proj'] - detail['exports_proj']

    detail_df = detail[['nr_1', 'nr_2', 't', 'beta',
                        'imports_hist', 'exports_hist',
                        'gf_imp', 'gf_exp',
                        'weight_imp', 'weight_exp',
                        'imports_proj', 'exports_proj', 'net_imports']].sort_values(['nr_2', 't', 'nr_1']).reset_index(drop=True)
    allocation_df = detail_df[['nr_1', 'nr_2', 't', 'imports_proj', 'exports_proj', 'net_imports']]
    return allocation_df, detail_df

def validate_allocation(balance_df, detail_df):
    # imports / exports of each country from all its borders, whichever side of the row it is on
    flows = pd.concat([
        detail_df[['nr_1', 'nr_2', 't', 'imports_proj']].set_axis(['exporter', 'importer', 't', 'x'], axis=1),
        detail_df[['nr_2', 'nr_1', 't', 'exports_proj']].set_axis(['exporter', 'importer', 't', 'x'], axis=1)], ignore_index=True)
    imports = flows.groupby(['importer', 't'])['x'].agg(imports_final='sum', n_partners='count').rename_axis(['nr_2', 't'])
    exports = flows.groupby(['exporter', 't'])['x'].sum().rename('exports_final').rename_axis(['nr_2', 't'])
    totals = imports.join(exports).reset_index()
    totals['net_final'] = totals['imports_final'] - totals['exports_final']

    check = balance_df.rename(columns={'nr': 'nr_2', 'Value_imp': 'imports_expected'})
    check['exports_expected'] = check['Value_exp'].abs()
    check['net_expected'] = check['imports_expected'] + check['Value_exp']  # imports - exports of the balance file
    check['net_positive'] = check['net_expected'] > 0
    check = check.merge(totals, on=['nr_2', 't'], how='left')  # starts from the balance, so a missing country-year shows up

    check['diff_imports'] = check['imports_final'] - check['imports_expected']
    check['diff_exports'] = check['exports_final'] - check['exports_expected']
    check['diff_net'] = check['net_final'] - check['net_expected']
    check['ok'] = (
        (check['diff_imports'].abs() < 1e-6) &
        (check['diff_exports'].abs() < 1e-6) &
        (check['diff_net'].abs() < 1e-6))

    return check[['nr_2', 't', 'n_partners',
                  'imports_expected', 'exports_expected', 'net_expected', 'net_positive',
                  'imports_final', 'exports_final', 'net_final',
                  'diff_imports', 'diff_exports', 'diff_net', 'ok']]

def allocate_bz(allocation_df, bz_borders):
    # each country border split over its zone borders with the 2023 zone shares, imports and exports separately
    bz = bz_borders.copy()
    bz['bz_share_imp'] = bz['imports_hist'] / bz.groupby(['nr_1', 'nr_2'])['imports_hist'].transform('sum')
    bz['bz_share_exp'] = bz['exports_hist'] / bz.groupby(['nr_1', 'nr_2'])['exports_hist'].transform('sum')

    country = allocation_df.rename(columns={'imports_proj': 'imports_country', 'exports_proj': 'exports_country', 'net_imports': 'net_country'})
    bz = bz.merge(country, on=['nr_1', 'nr_2'], how='inner')

    bz['imports_proj'] = bz['bz_share_imp'] * bz['imports_country']
    bz['exports_proj'] = bz['bz_share_exp'] * bz['exports_country']
    bz['net_imports'] = bz['imports_proj'] - bz['exports_proj']

    return bz[['source_bz', 'target_bz', 'nr_1', 'nr_2', 't',
               'imports_hist', 'exports_hist', 'bz_share_imp', 'bz_share_exp',
               'imports_country', 'exports_country', 'net_country',
               'imports_proj', 'exports_proj', 'net_imports']].sort_values(['nr_2', 't', 'nr_1', 'source_bz', 'target_bz']).reset_index(drop=True)

def validate_bz(allocation_df, bz_df):
    totals = bz_df.groupby(['nr_1', 'nr_2', 't'], as_index=False).agg(
        n_bz_borders=('source_bz', 'count'), imports_bz=('imports_proj', 'sum'), exports_bz=('exports_proj', 'sum'), net_bz=('net_imports', 'sum'))
    check = allocation_df.merge(totals, on=['nr_1', 'nr_2', 't'], how='left')  # starts from the country borders, so a lost border shows up
    check['diff_net'] = check['net_bz'] - check['net_imports']
    check['ok'] = (
        ((check['imports_bz'] - check['imports_proj']).abs() < 1e-6) &
        ((check['exports_bz'] - check['exports_proj']).abs() < 1e-6) &
        (check['diff_net'].abs() < 1e-6))
    return check[['nr_1', 'nr_2', 't', 'n_bz_borders', 'imports_proj', 'imports_bz', 'exports_proj', 'exports_bz',
                  'net_imports', 'net_bz', 'diff_net', 'ok']]

def validate_flows(bz_borders, allocation_df, bz_df, n_years):
    # every zone border of the time series once in every output year, the same for the country borders
    years = bz_df.groupby(['source_bz', 'target_bz'], as_index=False).agg(n_years=('t', 'nunique'), n_rows=('t', 'size'))
    check = bz_borders.merge(years, on=['source_bz', 'target_bz'], how='left')
    check[['n_years', 'n_rows']] = check[['n_years', 'n_rows']].fillna(0).astype(int)
    check['ok'] = (check['n_years'] == n_years) & (check['n_rows'] == n_years)

    # no border as both A -> B and B -> A
    once = {}
    for name, df, cols in [('countries', allocation_df, ['nr_1', 'nr_2']), ('bz', bz_df, ['source_bz', 'target_bz'])]:
        pair = pd.DataFrame(np.sort(df[cols].to_numpy(), axis=1), columns=['a', 'b'])
        pair['t'] = df['t'].to_numpy()
        once[name] = pair.groupby(['a', 'b', 't']).size().max() == 1
    return check, once

def test_numerical_example(beta, max_iter, tol):
    # docx example (Italy, 2023 base year) run through the same functions as the real data
    hours = [f'2023-01-01 {h:02d}:00:00+01:00' for h in range(5)]
    ts = pd.DataFrame({
        'datetime': hours,
        'source': ['CH', 'CH', 'SI', 'FR', 'FR'],
        'target': 'IT_NORD',
        'value': [20000, -10000, 20000, 10000, -15000]})  # MW in one hour = MWh -> imports CH 20, SI 20, FR 10 / exports CH 10, FR 15 GWh
    borders, bz_borders = orient_borders(historical_flows(ts, 2023), ['IT'])

    cap = pd.DataFrame({
        'source': ['CH'] * 3 + ['SI'] * 3 + ['FR'] * 3,
        'target': 'IT',
        't': [2023, 2025, 2030] * 3,
        'capacity': [2, 3, 5, 4, 5, 5, 1, 2, 2]})  # one direction only, the reverse is filled by capacity_growth
    growth_df = capacity_growth(cap, 2023)

    balance_df = pd.DataFrame({'nr': 'IT', 't': [2025, 2030], 'Value_imp': [40.0, 50.0], 'Value_exp': [-20.0, -60.0]})
    allocation_df, detail_df = allocate_trade(balance_df, borders, growth_df, beta, max_iter, tol)
    check_df = validate_allocation(balance_df, detail_df)

    # values of the docx tables (imports, exports, net rounded to 1 decimal as in the docx)
    docx = pd.DataFrame({
        'nr_1': ['CH', 'SI', 'FR'] * 2,
        't': [2025] * 3 + [2030] * 3,
        'gf_docx': [1.5, 1.25, 2.0, 2.5, 1.25, 2.0],
        'weight_imp_docx': [30, 25, 20, 50, 25, 20],
        'weight_exp_docx': [15, 0, 30, 25, 0, 30],
        'imports_docx': [16.0, 13.3, 10.7, 26.3, 13.2, 10.5],
        'exports_docx': [6.7, 0.0, 13.3, 27.3, 0.0, 32.7],
        'net_docx': [9.3, 13.3, -2.6, -1.0, 13.2, -22.2]})
    test = docx.merge(detail_df, on=['nr_1', 't'], how='left')
    test['ok'] = (
        ((test['gf_imp'] - test['gf_docx']).abs() < 1e-9) &
        ((test['gf_exp'] - test['gf_docx']).abs() < 1e-9) &
        ((test['weight_imp'] - test['weight_imp_docx']).abs() < 1e-9) &
        ((test['weight_exp'] - test['weight_exp_docx']).abs() < 1e-9) &
        (test['imports_proj'].round(1) == test['imports_docx']) &
        (test['exports_proj'].round(1) == test['exports_docx']) &
        ((test['imports_proj'].round(1) - test['exports_proj'].round(1)).round(1) == test['net_docx']))  # docx net = rounded imports - rounded exports
    test['totals_ok'] = check_df['ok'].all()
    return test[['nr_1', 't', 'gf_imp', 'gf_exp', 'weight_imp', 'weight_exp',
                 'imports_proj', 'imports_docx', 'exports_proj', 'exports_docx',
                 'net_imports', 'net_docx', 'ok', 'totals_ok']]

def run_pipeline(balance_path, genesys_mod, netimports_path, scenario, countries, base_year, beta, max_iter, tol):
    balance_df = read_genesys_balance(balance_path, scenario, countries)
    borders, bz_borders = orient_borders(read_historical_flows(netimports_path, base_year), countries)
    growth_df = capacity_growth(read_link_capacity(genesys_mod, scenario), base_year)
    allocation_df, detail_df = allocate_trade(balance_df, borders, growth_df, beta, max_iter, tol)
    check_df = validate_allocation(balance_df, detail_df)
    bz_df = allocate_bz(allocation_df, bz_borders)
    bz_check_df = validate_bz(allocation_df, bz_df)
    flow_check_df, once = validate_flows(bz_borders, allocation_df, bz_df, balance_df['t'].nunique())
    return allocation_df, detail_df, check_df, bz_df, bz_check_df, flow_check_df, once



if __name__ == '__main__':
    #Global Parameters___
    project_dir = Path('GeoMEC_v0')
    base_dir = project_dir / 'base_data-E3-LP-27'
    balance_path = base_dir / 'GENeSYS-MOD_EU-EnVis-2060_v1.2.0_native' / 'output_annual_energy_balance.csv'
    genesys_mod = base_dir / 'Zenodo_GENeSYS-MOD' / 'EU-EnVis-2060_GENeSYS-MOD_pathways_v1.2.0.xlsx'
    out_dir = project_dir / 'output_files'

    #Parameters ___
    scenario = 'Go RES v1.2'
    base_year = 2023
    beta = 1.0
    max_iter = 10000  # RAS iterations
    tol = 1e-9  # RAS tolerance in GWh
    code_rename = {'GR': 'EL'}  # output country codes as in the previous version
    runs = {
        'IT': {
            'countries': ['IT'],
            'net_imports': base_dir / 'it' / 'netimports_exog_MW.csv'},
        'NS': {
            'countries': ['DE', 'BE', 'NL', 'NO', 'DK', 'UK', 'FR'],
            'net_imports': base_dir / 'ns' / 'netimports_exog_MW.csv'}}

    #Run Script ___
    test_df = test_numerical_example(beta, max_iter, tol)
    print(test_df.round(3).to_string(index=False))
    print(f"Numerical example: {test_df['ok'].sum()}/{len(test_df)} border-years reproduce the docx, totals ok: {test_df['totals_ok'].all()}")

    for group, cfg in runs.items():
        print(f'Running group: {group}')
        allocation_df, detail_df, check_df, bz_df, bz_check_df, flow_check_df, once = run_pipeline(
            balance_path, genesys_mod, cfg['net_imports'], scenario, cfg['countries'], base_year, beta, max_iter, tol)

        print(f"{group}: {check_df['ok'].sum()}/{len(check_df)} country-years match the balance file (imports, exports and net)")
        print(f"{group}: {bz_check_df['ok'].sum()}/{len(bz_check_df)} country border-years match their bidding zone sum")
        print(f"{group}: {flow_check_df['ok'].sum()}/{len(flow_check_df)} zone borders of the time series once in every output year")
        print(f"{group}: every border only once -> countries: {once['countries']}, bz: {once['bz']}")
        print(f"{group}: 2023 flow on the borders of the time series {flow_check_df[['imports_hist', 'exports_hist']].sum().sum():,.1f} GWh, "
              f"used in the allocation {detail_df.drop_duplicates(['nr_1', 'nr_2'])[['imports_hist', 'exports_hist']].sum().sum():,.1f} GWh")
        negative = check_df.loc[~check_df['net_positive'], ['nr_2', 't', 'net_expected']]
        print(f"{group}: {len(negative)}/{len(check_df)} country-years with negative GENeSYS-MOD net imports")
        print(negative.to_string(index=False))

        allocation_df = allocation_df.replace({'nr_1': code_rename, 'nr_2': code_rename})
        detail_df = detail_df.replace({'nr_1': code_rename, 'nr_2': code_rename})
        check_df = check_df.replace({'nr_2': code_rename})
        bz_df = bz_df.replace({'nr_1': code_rename, 'nr_2': code_rename})
        bz_check_df = bz_check_df.replace({'nr_1': code_rename, 'nr_2': code_rename})
        flow_check_df = flow_check_df.replace({'nr_1': code_rename, 'nr_2': code_rename})

        group_dir = out_dir / f'{group.lower()}_net_imports'
        group_dir.mkdir(parents=True, exist_ok=True)

        # countries
        proj_net_imports = allocation_df.rename(columns={'nr_1': 'source', 'nr_2': 'target', 'net_imports': 'value'})
        proj_net_imports[['source', 'target', 't', 'value']].to_csv(group_dir / 'proj_net_imports.csv', index=False)
        allocation_df.to_csv(group_dir / 'proj_net_imports_by_pair.csv', index=False)
        detail_df.to_csv(group_dir / 'net_imports_detail.csv', index=False)
        check_df.to_csv(group_dir / 'net_imports_proj_check.csv', index=False)

        # bidding zones
        proj_net_imports_bz = bz_df.rename(columns={'source_bz': 'source', 'target_bz': 'target', 'net_imports': 'value'})
        proj_net_imports_bz[['source', 'target', 't', 'value']].to_csv(group_dir / 'proj_net_imports_bz.csv', index=False)
        bz_df.to_csv(group_dir / 'net_imports_bz_detail.csv', index=False)
        bz_check_df.to_csv(group_dir / 'net_imports_bz_check.csv', index=False)
        flow_check_df.to_csv(group_dir / 'net_imports_flow_check.csv', index=False)
