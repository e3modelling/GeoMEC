* ____________________________________________________________________________
*   ____            __  __ _____ ____
*  / ___| ___  ___ |  \/  | ____/ ___|
* | |  _ / _ \/ _ \| |\/| |  _|| |
* | |_| |  __/ (_) | |  | | |__| |___
*  \____|\___|\___/|_|  |_|_____\____|
*
* ____________________________________________________________________________

$title Geolocation Multi-Energy Carrier Model at NUTS2 Regional Level
$title GeoMEC ? 2025 by E3Modelling is licensed under GNU AGPL 3.0

option  profile=10;
option  sysout = on;
option  LP  = xpress;
option  MIP  = xpress;
*options  decimals=7;
option  solveopt = MERGE;
option  bratio = 0.0;
option  solprint = off;
options limrow=120;
options limcol=100;
option  iterlim = 10000000;
option  reslim  = 10000000;
option  domlim  = 1000;
option  solvelink=5;

*option datacheck = 2;

*gamschk: tool for model debugging output. this is activated if you use it as the default lp solver instead of cplex.
*option lp = gamschk;


$ setenv gdxcompress 1

$onText
Model developed as part of the European Horizon project iDesignRES
Scenarios: GoRES_NS_v1, GoRES_NS_v1_reduced
$offText

** - - - Dollar Control Options - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -
*Dollar Control Options Affecting Program Control
*$ offOrder
*Dollar Control Options Affecting the Input Comment Format
$ eolcom //

* _______________________________ Model Paths _______________________________

$setglobal STUDY_CASE           "north_sea"
$setglobal SCENARIO             "GoRES"
$if not set SCENARIO            $set SCENARIO    "GoRES" //Go RES, NECP Essentials
$setglobal NDAY                 %NDAY% //1day12h, 2day8h, 3day6h
$if not set NDAY                $set NDAY    "10day12h"
$setglobal GMECpath             "C:\GeoMEC"
$setglobal GMECmodel            "%GMECpath%\model\"
$setglobal input_common         "%GMECpath%\resources\%STUDY_CASE%\common\"
$setglobal input_scen           "%GMECpath%\resources\%STUDY_CASE%\%SCENARIO%\"
$setglobal input_ts             "%input_scen%time_series\%NDAY%\"
$setglobal inputgdx_scen        "%GMECpath%\resources_gdx\%STUDY_CASE%\%SCENARIO%\"
$setglobal inputgdx_common      "%GMECpath%\resources_gdx\%STUDY_CASE%\common\"
$setglobal inputgdx_ts          "%inputgdx_scen%%NDAY%\"
*$setglobal outputgdx           "%GMECpath%\out_gdx\GeoMEC_NS_%SCENARIO%_%NDAY%_testing"
$setglobal outputgdx            "%GMECpath%\results\GeoMEC_%STUDY_CASE%_%SCENARIO%_%NDAY%"


* ________________________________ User Options ________________________________

$if not set MIPTYPE         $set MIPTYPE    0
$if not set NUTS0BIND       $set NUTS0BIND  0
$if not set FULLHO          $set FULLHO     1
* ________________________________ Model Run ________________________________

$include %GMECmodel%01_DEF.gms
$include %GMECmodel%02_LOAD_DATA.gms
$stop
$include %GMECmodel%03_PAR_ASSIGNMENT.gms
$include %GMECmodel%03b_Assump_%SCENARIO%.gms

*$include %GMECmodel%04_VAR_EQ.gms
$include %GMECmodel%04a_VAR_EQ_def.gms
$include %GMECmodel%04b_EQ_model.gms
$include %GMECmodel%05_REP.gms

