* ____________________________________________________________________________
*   ____            __  __ _____ ____
*  / ___| ___  ___ |  \/  | ____/ ___|
* | |  _ / _ \/ _ \| |\/| |  _|| |
* | |_| |  __/ (_) | |  | | |__| |___
*  \____|\___|\___/|_|  |_|_____\____|
*
* ____________________________________________________________________________

$title Report - Geolocation Multi-Energy Carrier Model at NUTS2 Regional Level
$title GeoMEC ? 2025 by E3Modelling is licensed under GNU AGPL 3.0


** - - - Dollar Control Options - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -
*Dollar Control Options Affecting Program Control
*$ offOrder
*Dollar Control Options Affecting the Input Comment Format
$ eolcom //

* _______________________________ Model Paths _______________________________

$setglobal SCENARIO         "NECP_Essentials_v1"
$if not set SCENARIO        $set SCENARIO    "GoRES_NS_v1" //GoRES_NS_v1, NECP_Essentials_v1, REPowerEU, Trinity
$setglobal NDAY         "8day8h" //1day12h, 2day8h, 3day6h
$if not set NDAY        $set NDAY    "8day8h"
$setglobal GMECpath         "D:\Projects\212_iDesignRES\05_Model\GeoMEC_v1_North_Sea"
$setglobal GMECmodel        "%GMECpath%\model\"
$setglobal inputxls         "%GMECpath%\base_data\output_files\%SCENARIO%\"
$setglobal inputgdx         "%GMECpath%\base_data\output_gdx\%SCENARIO%\"
$setglobal outputgdx        "%GMECpath%\results\%SCENARIO%"

*Define parameters and variables
$include %GMECmodel%01_DEF.gms
$include %GMECmodel%04a_VAR_EQ_def.gms


* _________Initialize parameters _______________________________________________
$gdxIn "out_gdx\20261128 - further adjustments 4\GeoMEC_NS_%SCENARIO%_%NDAY%.gdx"
$LoadM sys,dist, sysnode, nr, r, n0r, h_all, h, t_all, t, lvl, type, lvl_type
$LoadM units, uc_units, no_uc_units, ccs, stor, elec_units, int, DH, PtoX, CHP
$LoadM comm, prim, fuel, tplabels, ancillary_all, ancillary, idlines, demnode, o_sec
$LoadM avail_plant, input_units, output_units, sysdist, dist_comm, maplines, unit2ancillary, unit_type, o_pri, i_pri, rtoc, surve_trans, rtocall
$LoadM fh, demtot, lostot, netimports_exog, techdata_units, emission_factor, lvl_struct, surve_plant, interest_rate, fuel_price, renValue_e, renValue_ebio, renValue_h
$LoadM tech_data_trans_all, lines_param, tech_data_trans, anc_coeff, anc_coeff_RES, input_dem
$LoadM VFLOWCUT_D_SL, VFLOWCUT_S_SL, VANCIL, VANCILCUT_SL, VPLANT_CUT_SL, VINFLOW, VOUTFLOW, VNETIMPORTS, VINST_UNITS_UC, VINST_UNITS, VFLOW
$LoadM VCOMM_UNITS_UC, VCOMM_UNITS, VCOMM_LEVUNITS, VINVTRANSCAP, VCO2_EMISSION
$LoadM QEBAL
$gdxIn


*Run report
$include %GMECmodel%05_REP.gms



execute_unload 'out_gdx\GeoMEC_NS_%SCENARIO%_%NDAY%_ExpostReport.gdx';





