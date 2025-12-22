$title Geolocation Multi-Energy Carrier Model at NUTS2 Regional Level
$title GeoMEC © 2025 by E3Modelling is licensed under GNU AGPL 3.0

$title      Load data
$onText
Script to load the different sets, maps and parameters from input files
$offtext

* Creates a gdx input folder in case it does not exist yet___________________________________________________
execute 'if not exist "%inputgdx%" mkdir "%inputgdx%"';

*_________loading SETS__________________________________________________________
$gdxin %inputgdx%Sets_GeoMEC.gdx
$LoadM nr, comm, prim, sec, dem, fuel, sys, dtocom, transport, ctotrans, dem_sec, sectocom,
$LoadM units, n0, r, rtoc,  link, linkcy, topo, syslink, coastal, t_all, t, yearlag, dist, gridcomm
$LoadM demnode, sysdist, stordist, dist_comm, sysnode, sectodem, RES, utor, h_all=h,h, fh
$LoadM type, limit_type, limit_fuel, unit_type, fh, day,tplabels, utov
$LoadM i_pri,i_sec,i_thi,o_pri,o_sec,o_thi
$gdxin
;

* ______________________________________ * loading load data from excel file ___
$call gdxxrw i=%inputxls%regionalised_elec_load_2035_GR.xlsx o=%inputgdx%regionalised_elec_load_2035_GR.gdx index='index!A1'
$gdxin  %inputgdx%demtot.gdx
$LoadM load, reg_ratio
$gdxIn

$gdxin %inputgdx%Grid_parameters.gdx
$LoadM idlines,maplines,lines_param,comm_lines,kactAC,omega,Net,capex_trans
$gdxin

$gdxin %inputgdx%NL_CSC.gdx
$LoadM lvl,lvl_type,lvl_struct
$gdxin

$gdxin %inputgdx%techdata_units.gdx
$LoadM techdata_units
$gdxin

$gdxin %inputgdx%fuel_price.gdx
$LoadM fuel_price
$gdxin

$gdxin %inputgdx%capacity_factor.gdx
$LoadM capacity_factor
$gdxin

$gdxin %inputgdx%res_base_raw.gdx
$LoadM res_base_raw
$gdxin

$gdxin %inputgdx%res_base_nat.gdx
$LoadM res_base_nat
$gdxin

$gdxin %inputgdx%max_resource.gdx
$LoadM max_resource
$gdxin

$gdxin %inputgdx%max_potential.gdx
$LoadM max_potential
$gdxin

$gdxin %inputgdx%pCO2Pol.gdx
$LoadM pCO2Pol
$gdxin

$gdxin %inputgdx%netimports_exog.gdx
$LoadM netimports_exog
$gdxin

$gdxin %inputgdx%anc_coeff.gdx
$LoadM anc_coeff
$gdxin
