$title Geolocation Multi-Energy Carrier Model at NUTS2 Regional Level
$title GeoMEC ? 2025 by E3Modelling is licensed under GNU AGPL 3.0

$title Variable & Equations

$onText
This script includes the variables & equations definition
$offtext

* _________ Variables Definition _______________________________________________
Variable
  VTCOST                                                    Total cost of the model [MEUR]
  VNETIMPORTS(sys,comm,nr,h_all,t_all)                      Net imports of a commodity (it must take on count all the possible connections of the region) [GW\GtCO2]
  VTHETA(nr,h_all,t_all)                                    Phase angle theta
  VCO2_EMISSION    (nr,t_all)                               Annual tons of CO2 emissions in power generation [MtCO2]
;

Positive Variables
  VOUTFLOW         (units,v,comm,nr,h_all,t_all)            Energy output flow of a commodity [GWoutput\MtCO2 per hour]
  VINFLOW          (units,v,comm,nr,h_all,t_all)            Energy input flow of a commodity [GWinput\hour]
  VSTOR            (units,v,comm,nr,h_all,t_all)            Energy stored in unit [GWh\MtCO2 stored per hour]
  VFLOW(sys,comm,idlines,nr,nr,h_all,t_all)                 Cross-border flow trade [GWh\MtCO2]
  VFLOWCUT_D_SL    (sys,dist,nr,h_all,t_all)                Flow-cut to each of the demand nodes in case of unsufficiente generation
  VFLOWCUT_S_SL    (sys,dist,nr,h_all,t_all)                Flow-cut to each of the demand nodes in case of unsufficiente generation
  VANCIL           (ancillary_all,units,v,nr,h_all,t_all)   delivery of ancillary services by a production plant [GW elec per hour]
  VANCILCUT_SL     (sys,dist,ancillary_all,nr,h_all,t_all)  Cut of ancillary services [GW elec per hour]
  VPLANT_CUT_SL    (units,v,comm,nr,h_all,t_all)            Cut of production of a power plant [GW elec per hour]
  MINHOURS_SL      (units,v,nr,t_all)                         Cut of minimum production of a power plant [GW elec per hour]
  VCOMM_UNITS      (units,v,nr)                             Investment per plant technology commissioned in year v in region r
  VINST_UNITS      (units,v,nr,t_all)                       Net installed capacity in region r [GWoutput per hour - MtCO2 per hour]
  VFUEL_CONS       (units,v,comm,nr,t_all)                  fuel consumption of an unit [GW fuel per hour]  
  VCO2_EMISSION_PAY    (nr,t_all)                               Annual CO2 emissions in power generation that pay CO2 price [MtCO2]
  VCAPITALCOSTS    (nr,t_all)                               Annual capital costs of region [MEUR]
  VFIXEDOMCOSTS    (nr,t_all)                               Annual fixed total costs of a region [MEUR]
  VFUELCOSTS       (nr,t_all)                               Annual fuel costs of a region r [MEUR]
  VVARNONFUELCOSTS (nr,t_all)                               Annual variable non fuel costs of a region [MEUR]
  VEMISSIONCOSTS   (nr,t_all)                               Annual emission costs of a region [MEUR]
  VTRANSCOSTS     (nr,t_all)                               Annual import costs of a region [MEUR]
  VLEVUNITS        (units,lvl,v,nr,t_all)                   Investment at each level of the cost-supply curve [GW]
  VCOMM_LEVUNITS   (units,lvl,v,nr)                         Investment at each level of the cost-supply curve [GW]
  VINVTRANSCAP     (sys,comm,idlines,v)               Investments in transmission capacities [GW\GtnCO2]
  VTRANSCAP        (sys,comm,idlines,nr,nr,t_all)           Transmission capacity
  VCUTCOST_SL      (nr,t_all)                               Annual slack variable costs of a region [MEUR]
  VCAPNUTS0_SL     (type,nr,t_all)                          Additional capacity required wrt NUTS0 model - slack variable [GW\MtCO2]
  VRESOURCE_SL      (comm,nr,t_all)                        Additional resources - slack variable [GWh]
  VRENVALUE         (nr,t_all)                                   REN value - support for renewables [MEUR]
$if %MIPTYPE%=="1" ;
$if %MIPTYPE%=="1" Integer Variables
*___________Unit Commitment Variables___________________________________________
  VINST_UNITS_UC   (units,v,nr,t_all)                       Number of installed units available [No]
  VOP_UNITS        (units,v,nr,h_all,t_all)                 Number of units in operation in an hour [No]
  VSHUTDOWN        (units,v,nr,h_all,t_all)                 Number of units shut down in an hour [No]
  VSTARTUP         (units,v,nr,h_all,t_all)                 Number of units started up in an hour [No]
  VCOMM_UNITS_UC   (units,v,nr)                             Number of units of a certain technology and vintage commissioned  [No]
;

* _________ Equations Definition _______________________________________________
Equations
  QOBJECTIVE                                                Equation to calculate net costs
  QEBAL(sys,dist,nr,h,t_all)                                 Equation to control the energy balance at the distribution nodes
$IFTHEN.CO2_NOTincluded not uelExist CO2
    QCO2_inflow(nr,h,t_all)                                 Equation to define all CCS output as input for Und_st so to ensure this is accounted in emissions calculation 
$ENDIF.CO2_NOTincluded
  QNBAL(units,v,comm,nr,h,t_all)                             Equation to control the inflow and outflow balance in the generation nodes
  QNBALsec(units,v,comm,nr,h,t_all)                          Equation to control the inflow and outflow balance in the generation nodes
  QNBALsec_CCS(units,v,comm,nr,h,t_all)                      Equation to control the inflow and outflow balance in the generation nodes
  QNBALsto(units,v,comm,nr,h,t_all)                          Equation to control the inflow and outflow balance in storage nodes
  QNBAlsto_SEASON(units,v,comm,nr,t_all) 
  QANCBAL(sys,dist,ancillary_all,nr,h,t_all)                 Balance the ancillary services
  QANCILCAP(units,v,ancillary_all,nr,h,t_all)                Maximum capacity that is available to offer ancillary services
  QUNITMAX(units,v,nr,h,t_all)                               Maximun capacity constraint
  QUNITMAXINTU(units,v,nr,h,t_all)                           Hourly pattern constraint for intermittent nodes
  QSTOMAX(units,v,nr,h,t_all)                                Maximun energy stored constraint
  QSTOMAX_SEASON(units,v,nr,day,t)                          Maximun energy stored constraint for seasonal storage
  QUNITMAX_ANNUALTECH(units,v,nr,t_all)                           Maximun CO2 stored constraint
  QUNITMIN(units,v,nr,h,t_all)                               Minimum stable generation capacity constraint??
  QMAXOPER(units,v,nr,t_all)                                 Maximum annual available power generation
  QMINOPER(units,v,nr,t)                                      Minimum annual available power generation
  QOPINST(units,v,nr,h,t_all)                                Condition linking units in operation and installed
  QINSTALL(units,v,nr,t_all)                                 Installed power plants from commissionings and decommissionings
  QMAXRESOURCE(comm,nr,t_all)                                Maximun natural resource
  QMAXRESOURCE_PowSec(comm,nr,t_all)                                Maximun biomass resource for the power sector
  QMAXCAP(type,nr,t_all)                                     Maximum limits to new capacities
  QMAXCAPADD_NUTS0(sys,dist,nr,type,t_all)                                     Maximum limits to new capacities
$IFTHEN.CO2_included uelExist CO2
  QCO2_MAXInjection(nr,t_all)                                    Maximum CO2 injection
$ENDIF.CO2_included
  QCAP_NUTS0(type,nr,t_all)                                  Installed capacities from NUTS0 model
  QTechLevels(type,v,nr,t_all)                               Sum of capacity levels
  QMaxTechLevels(type,lvl,nr,t_all)                          Maximum potential per capacity level
  QINSTALL_LEV(units,lvl,v,nr,t_all)                             Installed power plants with capaciy levels
  QINSTALL_LEV_base(units,lvl,v,nr,t_all)                             Installed power plants with capaciy levels in base year
  QCO2EMISSION(nr,t_all)                                     Annual CO2 emissions of utility power plants per year
  QCO2EMISSION_PAY(nr,t_all)                                     Annual CO2 emissions of utility power plants per year (for which to pay the CO2 price) 
  QCO2MAX(nr,t_all)                                          Exogenous maximun CO2 emissions in the power sector
  QH2PRODMIN(sys,dist,nr,t_all)                             Minimum local production
  QCapitalCosts(nr,t_all)                                    Capital costs function of region for the year t
  QFixedOMCosts(nr,t_all)                                    Fixed total costs of a region for the year t
  QVariableNonFuelCosts(nr,t_all)                            Variable non fuel costs of a region for the year t
  QFuelCosts(nr,t_all)                                       Fuel costs of each region for the year t
  QEmissionCosts(nr,t_all)                                   CO2 emission costs
  QTRANSCOSTS(nr,t_all)                                     Import costs
  QSLACKCOST(nr,t_all)                                       Load cuts costs
  QFLOW(sys,comm,idlines,h,t_all)                            Flow-based trade
  QFLOW2(sys,comm,nr,h,t_all)                                Linking flow and net imports
  QFLOW4(sys,comm,h,t_all)                                   Ensure net imports equal zero
  QFLOW5(sys,comm,idlines,nr,nr,h,t_all)                     DC power flow equations
  QFLOW6(sys,comm,idlines,nr,nr,h,t_all)                     DC power flow equations
  QFLOW_CO2(sys,comm,idlines,nr,nr,t_all)                     CO2 flow contraint on capacity
  QMAXIMPDEPENDENCY(sys,dist,nr,t_all)                     Maximum import dependency per country
  QINVTRANSCAP(sys,comm,idlines,nr,nr,t_all)                 Investment in transmission capacities
  QRAMPDOWN(units,v,comm,nr,h,t_all)                         Ramping down rate constraint
  QRAMPUP(units,v,comm,nr,h,t_all)                           Ramping up rate constraint
  QSTARTUP(units,v,nr,h,t_all)                               Start up operation constraint
  QSTARTSHUT(units,v,nr,h,t_all)                             Start-up and shut-down operation constraint
  QMINUP(units,v,nr,h,t_all)                                 Minimun technical uptime constraint
  QMINDOWN(units,v,nr,h,t_all)                               Minimun technical downtime constraint
  QRENVALUE(nr,t_all)                                               REN value - support for renewables [MEUR]
;


