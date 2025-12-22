* ____________________________________________________________________________
*   ____            __  __ _____ ____
*  / ___| ___  ___ |  \/  | ____/ ___|
* | |  _ / _ \/ _ \| |\/| |  _|| |
* | |_| |  __/ (_) | |  | | |__| |___
*  \____|\___|\___/|_|  |_|_____\____|
*
* ____________________________________________________________________________

$title Geolocation Multi-Energy Carrier Model at NUTS2 Regional Level
$title GeoMEC © 2025 by E3Modelling is licensed under GNU AGPL 3.0

option  profile=10;
option  sysout = off;
option  LP  = xpress;
option  MIP  = xpress;
*options  decimals=7;
option  solveopt = MERGE;
option  bratio = 0.0;
option  solprint = off;
options limrow=1000;
options limcol=1000;
option  iterlim = 10000000;
option  reslim  = 10000000;
option  domlim  = 1000;
option  solvelink=5;
$ setenv gdxcompress 1

$onText
Model developed as part of the European Horizon project iDesignRES
$offText

* _______________________________ Model Paths _______________________________

$setglobal SCENARIO         "results"
$if not set SCENARIO        $set SCENARIO    "NECPEssentials_v1.2_EL_2040_000"
$setglobal GMECpath         "\GeoMEC_v0"
$setglobal GMECmodel        "%GMECpath%\model\"
$setglobal inputxls         "%GMECpath%\base_data\output_files\%SCENARIO%"
$setglobal inputgdx         "%GMECpath%\base_data\output_gdx\%SCENARIO%"
$setglobal outputgdx        "%GMECpath%\results\%SCENARIO%"
* ________________________________ User Options ________________________________

$if not set MIPTYPE         $set MIPTYPE    0
$if not set NUTS0BIND       $set NUTS0BIND  0
$if not set FULLHO          $set FULLHO     1
* ________________________________ Model Run ________________________________

$include %GMECmodel%01_DEF.gms
$include %GMECmodel%02_LOAD_DATA.gms
$include %GMECmodel%03_PAR_ASSIGNMENT.gms
$include %GMECmodel%04_VAR_EQ.gms
$include %GMECmodel%05_REP.gms

