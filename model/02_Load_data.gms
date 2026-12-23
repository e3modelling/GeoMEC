$title Geolocation Multi-Energy Carrier Model at NUTS2 Regional Level
$title GeoMEC � 2025 by E3Modelling is licensed under GNU AGPL 3.0

$title      Load data
$onText
Script to load the different sets, maps and parameters from input files
$offtext

* Creates a gdx input folder in case it does not exist yet___________________________________________________
$if not dexist "%inputgdx_common%" $call mkdir "%inputgdx_common%"
$if not dexist "%inputgdx_scen%"   $call mkdir "%inputgdx_scen%"
$if not dexist "%inputgdx_ts%"     $call mkdir "%inputgdx_ts%"


*Labels
$set csvFile "%input_common%03_Input_Labels_GeoMEC.csv"
$set gdxFile "%inputgdx_common%03_Input_Labels_GeoMEC.gdx"
$call csv2gdx "%csvFile%" id=tplabels output="%gdxFile%" useHeader=Y index=1
$gdxIn %gdxFile%
$Load tplabels
$gdxIn

*\%NDAY%\

*_________loading hour-dependent sets and parametera____________________________
*days set
$set csvFile "%input_ts%day.csv"
$set gdxFile "%inputgdx_ts%day.gdx"
$call csv2gdx "%csvFile%" id=day output="%gdxFile%" useHeader=Y index=1
$gdxIn %gdxFile%
$Load day
$gdxIn


*hours set
$set csvFile "%input_ts%h.csv"
$set gdxFile "%inputgdx_ts%h.gdx"
$call csv2gdx "%csvFile%" id=h output="%gdxFile%" useHeader=Y index=1
$gdxIn %gdxFile%
$Load h_all=h, h=h
$gdxIn




*mapping hours-set
$set csvFile "%input_ts%maphday.csv"
$set gdxFile "%inputgdx_ts%maphday.gdx"
$call csv2gdx "%csvFile%" id=maphday output="%gdxFile%" useHeader=Y index=1,2
$gdxIn %gdxFile%
$Load maphday
$gdxIn



*(real) hours represented by each hour
$set csvFile "%input_ts%fh.csv"
$set gdxFile "%inputgdx_ts%fh.gdx"
$call csv2gdx "%csvFile%" id=fh output="%gdxFile%" useHeader=Y index=1 values=2
$gdxIn %gdxFile%
$Load fh
$gdxIn



*_________loading SETS__________________________________________________________
*Input Sets

$call gdxxrw i=%input_common%00_Input_Sets_GeoMEC.xlsx o=%inputgdx_common%00_Input_Sets_GeoMEC.gdx index='index!A1' 
$gdxin %inputgdx_common%00_Input_Sets_GeoMEC.gdx
$LoadM nr, n0r,n2r, rcoastal, rports, rtocall,rtoc, bz, bzconn, nrtobz, comm, prim, sec, dem, los, fuel, 
$LoadM limit_fuel, sys,dtocom, transport, ctotrans, dem_sec, sectocom,
$LoadM units, t_all, t, dist, gridcomm
$LoadM demnode, sysdist, stordist, dist_comm, sysnode, sectodem, RES
$LoadM type, limit_type, unit_type, i_pri,i_sec,i_thi,o_pri,o_sec,o_thi,lvl
$LoadM lvl_type,ancillary_all, ancillary_up, ancillary_down
$gdxIn

$set csvFile "%input_common%n0.csv"
$set gdxFile "%inputgdx_common%n0.gdx"
$call csv2gdx "%csvFile%" id=n0 output="%gdxFile%" useHeader=Y index=1
$gdxIn %gdxFile%
$Load n0
$gdxIn


*Techno-economic data
$set xlsxFile "%input_common%01_Input_TechData_GeoMEC.xlsx"
$set gdxFile "%inputgdx_common%01_Input_TechData_GeoMEC.gdx"
*$call csv2gdx "%csvFile%" id=tech_data output="%gdxFile%" useHeader=Y index=1,2,3,4,5,6,7,8
$call gdxxrw i=%xlsxFile% o=%gdxFile% index='index!A1'
$gdxIn %gdxFile%
$Load techdata_units=techdata_new, techdata_exog, tech_data_trans_all, invfac_sup, renValue_e, renValue_ebio, renValue_h
$Load nuc_basecap_t, nuc_capadd, capexo_fuel, Max_capadditions
$gdxin

*Electricity to heat ratio
$set csvFile "%input_common%sec2prim_hist.csv"
$set gdxFile "%inputgdx_common%sec2prim_hist.gdx"
$call csv2gdx "%csvFile%" id=sec2prim_hist output="%gdxFile%" useHeader=Y index=1,2 values=3
$gdxIn %gdxFile%
$Load sec2prim_hist
$gdxIn

*CHP Efficiency
$set csvFile "%input_common%grosseffCHP_hist.csv"
$set gdxFile "%inputgdx_common%grosseffCHP_hist.gdx"
$call csv2gdx "%csvFile%" id=grosseffCHP_hist output="%gdxFile%" useHeader=Y index=1,2 values=3
$gdxIn %gdxFile%
$Load grosseffCHP_hist
$gdxIn

*PV capacity factors
$set xlsxFile "%input_ts%pv_capacity_factors_nuts2.xlsx"
$set gdxFile "%inputgdx_ts%pv_capacity_factors_nuts2.gdx"
$call gdxxrw i=%xlsxFile% o=%gdxFile% index='index!A1'
$gdxIn %gdxFile%
$Load pv_capfac_h
$gdxin

*Offshore capacity factors
$set xlsxFile "%input_ts%wind_offshore_capacity_factors_nuts2.xlsx"
$set gdxFile "%inputgdx_ts%wind_offshore_capacity_factors_nuts2.gdx"
$call gdxxrw i=%xlsxFile% o=%gdxFile% index='index!A1'
$gdxIn %gdxFile%
$Load wf_capfac_h
$gdxin

*Onshore capacity factors
$set xlsxFile "%input_ts%wind_onshore_capacity_factors_nuts2.xlsx"
$set gdxFile "%inputgdx_ts%wind_onshore_capacity_factors_nuts2.gdx"
$call gdxxrw i=%xlsxFile% o=%gdxFile% index='index!A1'
$gdxIn %gdxFile%
$Load wo_capfac_h
$gdxin

*Base capacity
$set csvFile "%input_common%base_capacity.csv"
$set gdxFile "%inputgdx_common%base_capacity.gdx"
$call csv2gdx "%csvFile%" id=base_cap output="%gdxFile%" useHeader=Y index=1,3,2 values=4
$gdxIn %gdxFile%
$Load base_cap
$gdxin

*Maximum resource
$set csvFile "%input_common%max_resource.csv"
$set gdxFile "%inputgdx_common%max_resource.gdx"
$call csv2gdx "%csvFile%" id=max_resource output="%gdxFile%" useHeader=Y index=1,2,3 values=4
$gdxIn %gdxFile%
$Load max_resource
$gdxin

*power sector share of biomass
$set csvFile "%input_scen%biomass_powsec_shares.csv"
$set gdxFile "%inputgdx_scen%biomass_powsec_shares.gdx"
$call csv2gdx "%csvFile%" id=Biomass_PowsecShare output="%gdxFile%" useHeader=Y index=1,2 values=3
$gdxIn %gdxFile%
$Load Biomass_PowsecShare
$gdxin

*Maximum potential
$set csvFile "%input_common%max_potential.csv"
$set gdxFile "%inputgdx_common%max_potential.gdx"
$call csv2gdx "%csvFile%" id=max_potential output="%gdxFile%" useHeader=Y index=1,2,3 values=4
$gdxIn %gdxFile%
$Load max_potential
$gdxin

*Links & lines for the power grid
$set csvFile "%input_common%lines_links_nuts2.csv"
$set gdxFile "%inputgdx_common%lines_links_nuts2.gdx"
$call csv2gdx "%csvFile%" output="%gdxFile%" id=lines_links useHeader=Y index=1,2,3,4,5 values=6
$gdxIn %gdxFile%
$Load link=dim3,idlines=dim4, lines_links
$gdxin

*Offshore power lines
$set csvFile "%input_common%offshore_elec_lines.csv"
$set gdxFile "%inputgdx_common%offshore_elec_lines.gdx"
$call csv2gdx "%csvFile%" output="%gdxFile%" id=offshore_elec_lines useHeader=Y index=1
$gdxIn %gdxFile%
$Load offshore_elec_lines
$gdxin

*Ancillary service co-efficients
$set csvFile "%input_common%anc_coeff.csv"
$set gdxFile "%inputgdx_common%anc_coeff.gdx"
$call csv2gdx "%csvFile%" output="%gdxFile%" id=anc_coeff useHeader=Y index=1,2 values=3
$gdxIn %gdxFile%
$Load anc_coeff
$gdxin

*Ancillary service co-efficients for RES
$set csvFile "%input_common%anc_coeff_RES.csv"
$set gdxFile "%inputgdx_common%anc_coeff_RES.gdx"
$call csv2gdx "%csvFile%" output="%gdxFile%" id=anc_coeff_RES useHeader=Y index=1,2 values=3
$gdxIn %gdxFile%
$Load anc_coeff_RES
$gdxin

*Energy demand (annual per energy carrier and sector)
$set csvFile "%input_scen%input_demand_GWh.csv"
$set gdxFile "%inputgdx_scen%input_demand_GWh.gdx"
$call csv2gdx "%csvFile%" output="%gdxFile%" id=input_dem useHeader=Y index=1,2,3 values=4
$gdxIn %gdxFile%
$Load input_dem
$gdxin

*Historic electricity demand (to scale demand in 2025)
$set csvFile "%input_common%elec_FinalEnergy_annualHist.csv"
$set gdxFile "%inputgdx_common%elec_FinalEnergy_annualHist.gdx"
$call csv2gdx "%csvFile%" output="%gdxFile%" id=elec_FinalEnergy_annualHist useHeader=Y index=1,2 values=3
$gdxIn %gdxFile%
$Load elec_FinalEnergy_annualHist
$gdxin

*Load pattern
$set csvFile "%input_ts%demand_time_series.csv"
$set gdxFile "%inputgdx_ts%demand_time_series.gdx"
$call csv2gdx "%csvFile%" output="%gdxFile%" id=dem_patt useHeader=Y index=1,2 values=3
$gdxIn %gdxFile%
$Load dem_patt
$gdxin

*Electric transport load pattern
$set csvFile "%input_common%transElec_hourly_profiles.csv"
$set gdxFile "%inputgdx_common%transElec_hourly_profiles.gdx"
$call csv2gdx "%csvFile%" output="%gdxFile%" id=dem_transelec_patt_allh useHeader=Y index=1 values=2
$gdxIn %gdxFile%
$Load dem_transelec_patt_allh
$gdxin

*Upper level of CO2
$set csvFile "%input_common%CO2emissions.csv"
$set gdxFile "%inputgdx_common%CO2emissions.gdx"
$call csv2gdx "%csvFile%" output="%gdxFile%" id=pCO2Pol useHeader=Y index=1,2,3 values=4
$gdxIn %gdxFile%
$Load pCO2Pol
$gdxin

*Annual capacity factor
$set csvFile "%input_common%annual_capacity_factor.csv"
$set gdxFile "%inputgdx_common%annual_capacity_factor.gdx"
$call csv2gdx "%csvFile%" output="%gdxFile%" id=capfac_ann useHeader=Y index=1,2,3 values=4
$gdxIn %gdxFile%
$Load capfac_ann
$gdxin


*Fuel prices
$set csvFile "%input_scen%fuel_price.csv"
$set gdxFile "%inputgdx_scen%fuel_price.gdx"
$call csv2gdx "%csvFile%" output="%gdxFile%" id=fuel_price useHeader=Y index=1,2,3 values=4
$gdxIn %gdxFile%
$Load fuel_price
$gdxin


*Distances 
$set csvFile "%input_common%nuts2_distances_long.csv"
$set gdxFile "%inputgdx_common%nuts2_distance.gdx"
$call csv2gdx "%csvFile%" output="%gdxFile%" id=nuts2_distance useHeader=Y index=1,2 values=3
$gdxIn %gdxFile%
$Load nuts2_distance
$gdxin

*CO2 and H2 network data
*Techno-economic data
$set xlsxFile "%input_common%CO2_H2_data.xlsx"
$set gdxFile "%inputgdx_common%CO2_H2_data.gdx"
$call gdxxrw i=%xlsxFile% o=%gdxFile% index='index!A1'
$gdxIn %gdxFile%
$Load onshorepipes, offshorepipes, CO2store_param, H2_refgrid_param, H2_refgrid, CO2store_potential, CO2store_varnonfuelcost
$gdxin

**Gas network topology 
*$set csvFile "%inputxls%gas_network.csv"
*$set gdxFile "%inputgdx%gas_network.gdx"
*$call csv2gdx "%csvFile%" output="%gdxFile%" id=gas_network useHeader=Y index=1,2
*$gdxIn %gdxFile%
*$Load gas_network
*$gdxin

*Horuly net imports with non-modelled countries (for base year)
$set csvFile "%input_ts%netimports_bz_GW.csv"
$set gdxFile "%inputgdx_ts%netimports_bz.gdx"
$call csv2gdx "%csvFile%" output="%gdxFile%" id=netimports_bz useHeader=Y index=1,2,3,4,5 values=6
$gdxIn %gdxFile%
$Load netimports_bz
$gdxin

*Net imports projections with non-modelled countries
$set csvFile "%input_common%proj_net_imports.csv"
$set gdxFile "%inputgdx_common%proj_net_imports.gdx"
$call csv2gdx "%csvFile%" output="%gdxFile%" id=proj_netimports_bz useHeader=Y index=1,2,3 values=4
$gdxIn %gdxFile%
$Load proj_netimports_bz
$gdxin

*RES historic capacity
$set csvFile "%input_common%CapacityHist_RES.csv"
$set gdxFile "%inputgdx_common%CapacityHist_RES.gdx"
$call csv2gdx "%csvFile%" output="%gdxFile%" id=CapacityHist_RES useHeader=Y index=4,5,6 values=7
$gdxIn %gdxFile%
$Load CapacityHist_RES
$gdxin

*Buildings demand profiles
$set csvFile "%input_ts%buildings_demand_profiles.csv"
$set gdxFile "%inputgdx_ts%buildings_demand_profiles.gdx"
$call csv2gdx "%csvFile%" output="%gdxFile%" id=dem_build_patt useHeader=Y index=1,2,3 values=4
$gdxIn %gdxFile%
$Load dem_build_patt
$gdxin



$ontext
* ______________________________________ * loading load data from excel file ___
$call gdxxrw i=%inputxls%regionalised_elec_load_2035_GR.xlsx o=%inputgdx%regionalised_elec_load_2035_GR.gdx index='index!A1'
$gdxin  %inputgdx%demtot.gdx
$LoadM load, reg_ratio
$gdxIn

$gdxin %inputgdx%Grid_parameters.gdx
$LoadM idlines,maplines,lines_param,comm_lines,kactAC,omega,Net,capex_trans
$gdxin

$gdxin %inputgdx%NL_CSC.gdx
$LoadM lvl_struct
$gdxin


$gdxin %inputgdx%capacity_factor.gdx
$LoadM capacity_factor
$gdxin

$gdxin %inputgdx%pCO2Pol.gdx
$LoadM pCO2Pol
$gdxin

$offtext