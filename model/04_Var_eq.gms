$title Geolocation Multi-Energy Carrier Model at NUTS2 Regional Level
$title GeoMEC © 2025 by E3Modelling is licensed under GNU AGPL 3.0

$title Variable & Equations

$onText
This script includes the variables & equations definition, and
includes the equations of the GeoMEC model
$offtext

* _________ Variables Definition _______________________________________________
Variable
  VTCOST                                                    Total cost of the model [MEUR]
  VNETIMPORTS(sys,comm,nr,h_all,t_all)                      Net imports of a commodity (it must take on count all the possible connections of the region) [GW\GtCO2]
  VFLOW(sys,comm,idlines,nr,nr,h_all,t_all)                 Cross-border flow trade [GW\GtCO2]
  VTHETA(nr,h_all,t_all)                                    Phase angle theta
;

Positive Variables
  VOUTFLOW         (units,v,comm,nr,h_all,t_all)            Energy output flow of a commodity [GWoutput\GtCO2 per hour]
  VINFLOW          (units,v,comm,nr,h_all,t_all)            Energy input flow of a commodity [GWinput\hour]
  VSTOR            (units,v,comm,nr,h_all,t_all)            Energy stored in unit [GWh\GtCO2 stored per hour]
  VTRADEFLOW       (sys,comm,link,nr,r,h_all,t_all)         Trade flow of commodity from region to region [GW\GtCO2 traded per hour]
  VMAXTRADE        (sys,comm,link,nr,r1,t_all)              Maximun trade
  VFLOWCUT_D_SL    (sys,dist,nr,h_all,t_all)                Flow-cut to each of the demand nodes in case of unsufficiente generation
  VFLOWCUT_S_SL    (sys,dist,nr,h_all,t_all)                Flow-cut to each of the demand nodes in case of unsufficiente generation
  VANCIL           (ancillary_all,units,v,nr,h_all,t_all)   delivery of ancillary services by a production plant [GW elec per hour]
  VANCILCUT_SL     (sys,dist,ancillary_all,nr,h_all,t_all)  Cut of ancillary services [GW elec per hour]
  VPLANT_CUT_SL    (units,v,comm,nr,h_all,t_all)            Cut of production of a power plant [GW elec per hour]
  VCOMM_UNITS      (units,v,nr)                             Investment per plant technology commissioned in year v in region r
  VINST_UNITS      (units,v,nr,t_all)                       Net installed capacity in region r [GWoutput per hour - GtCO2 per hour]
  VINVESTMENT      (units,v,nr,t_all)                       Investment in GW of a unit in region r
  VINST_CAP        (type,nr,t_all)                          Installed capacity for all unit types per year in region r inGW
  VFUEL_CONS       (units,v,comm,nr,t_all)                  fuel consumption of an unit [GW fuel per hour]
  VCO2_EMISSION    (nr,t_all)                               Annual tons of CO2 emissions in power generation [GtCO2]
  VCAPITALCOSTS    (nr,t_all)                               Annual capital costs of region [MEUR]
  VFIXEDOMCOSTS    (nr,t_all)                               Annual fixed total costs of a region [MEUR]
  VFUELCOSTS       (nr,t_all)                               Annual fuel costs of a region r [MEUR]
  VVARNONFUELCOSTS (nr,t_all)                               Annual variable non fuel costs of a region [MEUR]
  VEMISSIONCOSTS   (nr,t_all)                               Annual emission costs of a region [MEUR]
  VIMPORTCOSTS     (nr,t_all)                               Annual import costs of a region [MEUR]
  VLEVUNITS        (units,lvl,v,nr,t_all)                   Investment at each level of the cost-supply curve [GW]
  VINVTRANSCAP     (sys,comm,idlines,nr,nr,v)               Investments in transmission capacities [GW\GtnCO2]
  VTRANSCAP        (sys,comm,idlines,nr,nr,t_all)           Transmission capacity
  VCUTCOST_SL      (nr,t_all)                               Annual slack variable costs of a region [MEUR]
  VCAPNUTS0_SL     (type,nr,t_all)                          Additional capacity required wrt NUTS0 model - slack variable [GW\GtCO2]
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
  QEBAL(sys,dist,r,h,t_all)                                 Equation to control the energy balance at the distribution nodes
  QNBAL(units,v,comm,r,h,t_all)                             Equation to control the inflow and outflow balance in the generation nodes
  QNBALsec(units,v,comm,r,h,t_all)                          Equation to control the inflow and outflow balance in the generation nodes
  QNBALsto(units,v,comm,r,h,t_all)                          Equation to control the inflow and outflow balance in storage nodes
  QNETWORKBAL(sys,comm,r,h,t_all)                           Equation controlling the flow balandce between regions for each of the  systems
  QTRADE_LIMIT(sys,comm,link,r,r,h,t_all)                   Equation to limit the trade
  QANCBAL(sys,dist,ancillary_all,r,h,t_all)                 Balance the ancillary services
  QANCILCAP(units,v,ancillary_all,r,h,t_all)                Maximum capacity that is available to offer ancillary services
  QUNITMAX(units,v,r,h,t_all)                               Maximun capacity constraint
  QUNITMAXINTU(units,v,r,h,t_all)                           Hourly pattern constraint for intermittent nodes
  QSTOMAX(units,v,r,h,t_all)                                Maximun energy stored constraint
  QUNITMIN(units,v,r,h,t_all)                               Minimum stable generation capacity constraint??
  QMAXOPER(units,v,r,t_all)                                 Maximum annual available power generation
  QOPINST(units,v,r,h,t_all)                                Condition linking units in operation and installed
  QINSTALL(units,v,r,t_all)                                 Installed power plants from commissionings and decommissionings
  QMAXRESOURCE(comm,r,t_all)                                Maximun natural resource
  QMAXCAP(type,r,t_all)                                     Maximum limits to new capacities
  QCAP_NUTS0(type,r,t_all)                                  Installed capacities from NUTS0 model
  QTechLevels(type,v,nr,t_all)                              Sum of capacity levels
  QMaxTechLevels(type,lvl,nr,t_all)                         Maximum potential per capacity level
  QCO2EMISSION(r,t_all)                                     Annual CO2 emissions of utility power plants per year
  QCO2MAX(nr,t_all)                                         Exogenous maximun CO2 emissions in the power sector
  QCapitalCosts(r,t_all)                                    Capital costs function of region for the year t
  QFixedOMCosts(r,t_all)                                    Fixed total costs of a region for the year t
  QVariableNonFuelCosts(r,t_all)                            Variable non fuel costs of a region for the year t
  QFuelCosts(r,t_all)                                       Fuel costs of each region for the year t
  QEmissionCosts(r,t_all)                                   CO2 emission costs
  QIMPORTCOSTS(r,t_all)                                     Import costs
  QSLACKCOST(r,t_all)                                       Load cuts costs
  QFLOW(sys,comm,idlines,h,t_all)                           Flow-based trade
  QFLOW2(sys,comm,r,h,t_all)                                Linking flow and net imports
  QFLOW4(sys,comm,h,t_all)                                  Ensure net imports equal zero
  QFLOW5(sys,comm,idlines,r,r1,h,t_all)                     DC power flow equations
  QFLOW6(sys,comm,idlines,r,r1,h,t_all)                     DC power flow equations
  QINVTRANSCAP(sys,comm,idlines,r,r1,t_all)                 Investment in transmission capacities
  QRAMPDOWN(units,v,comm,r,h,t_all)                         Ramping down rate constraint
  QRAMPUP(units,v,comm,r,h,t_all)                           Ramping up rate constraint
  QSTARTUP(units,v,r,h,t_all)                               Start up operation constraint
  QSTARTSHUT(units,v,r,h,t_all)                             Start-up and shut-down operation constraint
  QMINUP(units,v,r,h,t_all)                                 Minimun technical uptime constraint
  QMINDOWN(units,v,r,h,t_all)                               Minimun technical downtime constraint
;

*Equation to control the energy balance at the distribution nodes
QEBAl(sysnode(sys,dist),r,h,t)..
    fh(h)*
    [sum(output_units(units,v,comm) $((dist_comm(dist,comm)=-1)
                                        and avail_plant(units,v,r,t)),
                                                 VOUTFLOW(units,v,comm,r,h,t))
    +
       sum(comm $sysdist(sys,comm), VNETIMPORTS(sys,comm,r,h,t))
    + sum(nr1,netimports_x(nr1,r,dist,h,t))$sysnode(sys,dist)
    +
       VFLOWCUT_S_SL(sys,dist,r,h,t)
    ]
    =E=
    fh(h) *
    [demtot(sys,dist,r,h,t)
    +
    sum(input_units(units,v,comm) $((dist_comm(dist,comm)=1)
                                        and avail_plant(units,v,r,t)),
                                                 VINFLOW(units,v,comm,r,h,t))
    +
       VFLOWCUT_D_SL(sys,dist,r,h,t)
    ]
;

*Inflows and outflows balance at each plant
QNBAl(output_units(units,v,comm),r,h,t) $(avail_plant(units,v,r,t) and o_pri(units,comm) and not stor(units))..
    fh(h) * sum(comm1 $input_units(units,v,comm1),VINFLOW(units,v,comm1,r,h,t))
    =E=
    fh(h) * (VOUTFLOW(units,v,comm,r,h,t) * techdata_units(units,v,"heatrate")
            )
;

*Secondary outflow from each plant
QNBAlsec(output_units(units,v,comm),r,h,t) $(avail_plant(units,v,r,t) and o_sec(units,comm) and not stor(units))..
    fh(h) * sum(comm1 $o_pri(units,comm1),
         VOUTFLOW(units,v,comm1,r,h,t)* techdata_units(units,v,"Sec2Prim")
                )
    =E=
    fh(h) * (VOUTFLOW(units,v,comm,r,h,t)
            )
;

*Inflows and outflows balance at each plant
QNBAlsto(units,v,comm,r,h,t) $(avail_plant(units,v,r,t) and stor(units) and (output_units(units,v,comm) or sameas(units, "Und_st")))..
     sum(comm1 $input_units(units,v,comm1),
     fh(h--1)*VSTOR(units,v,comm1,r,h--1,t)*(1-techdata_units(units,v,"SelfConsumption"))
                                       -fh(h)*VSTOR(units,v,comm1,r,h,t)
                 +fh(h)*VINFLOW(units,v,comm1,r,h,t)/ techdata_units(units,v,"heatrate"))
    =E=
     (fh(h)*VOUTFLOW(units,v,comm,r,h,t)$output_units(units,v,comm)
            )
;


* Equation controlling the flow balandce between regions for each of the  systems
QNETWORKBAL(sys,comm,r,h,t) $(sysdist(sys,comm) and not sameas(sys,"Elec"))..
    fh(h) * [sum(grid(sys,comm,link,r1,r), VTRADEFLOW(sys,comm,link,r1,r,h,t))
    -
    sum(grid(sys,comm,link,r,r1), VTRADEFLOW(sys,comm,link,r,r1,h,t))
    ]
    =E=
    fh(h) * VNETIMPORTS(sys,comm,r,h,t)
;

QINVTRANSCAP(sys,comm,idlines,r,r1,t)$maplines(sys,comm,idlines,r,r1)..
     VTRANSCAP(sys,comm,idlines,r,r1,t)
     =E=
     lines_param(sys,comm,idlines,r,r1,"Capacity")
    + sum(v$(v.val le t.val),
          VINVTRANSCAP(sys,comm,idlines,r,r1,v));

*Equation to limit the imports in case of DC interconnectors or other carriers
QTRADE_LIMIT(sys,comm,link,r,r1,h,t) $grid(sys,comm,link,r,r1)..
    fh(h) * VMAXTRADE(sys,comm,link,r,r1,t)
    =G=
    fh(h) * VTRADEFLOW(sys,comm,link,r,r1,h,t)
;

QFLOW(sys,comm,idlines,h,t)$(comm_lines(sys,comm,idlines) and kactAC(idlines) and sameas(sys,"Elec"))..
    fh(h) * sum(maplines(sys,comm,idlines,r,r1), VFLOW(maplines,h,t))
    =E=
    fh(h) * sum(r, VTHETA(r,h,t) * sum(idlines2, omega(idlines,idlines2,t) * Net(idlines2,r,t)))
;

QFLOW2(sys,comm,r,h,t)$(sysdist(sys,comm) and sameas(sys,"Elec"))..
    fh(h) * (sum(maplines(sys,comm,idlines,r1,r), VFLOW(maplines,h,t) )
            -
            sum(maplines(sys,comm,idlines,r,r1), VFLOW(maplines,h,t) ))
    =E=
    fh(h) * VNETIMPORTS(sys,comm,r,h,t);

QFLOW4(sys,comm,h,t)$(sysdist(sys,comm) and sameas(sys,"Elec"))..
   fh(h) * [  sum(r,  VNETIMPORTS(sys,comm,r,h,t)
            + sum((nr1,dist)$(dist_comm(dist,comm)=1),netimports_x(nr1,r,dist,h,t)))
          ]
    =E=
    0
;

QFLOW5(sys,comm,idlines,r,r1,h,t)$(maplines(sys,comm,idlines,r,r1) and (sysdist(sys,comm) and sameas(sys,"Elec")))..
    fh(h) * VFLOW(sys,comm,idlines,r,r1,h,t)
    =l=
    fh(h) * VTRANSCAP(sys,comm,idlines,r,r1,t);

QFLOW6(sys,comm,idlines,r,r1,h,t)$(maplines(sys,comm,idlines,r,r1) and (sysdist(sys,comm) and sameas(sys,"Elec")))..
    fh(h) * VFLOW(sys,comm,idlines,r,r1,h,t)
    =g=
    - fh(h) * VTRANSCAP(sys,comm,idlines,r,r1,t);

*Balance the ancillary services including RES balancing of wind and pv tech's, and other units capable of providing anc. services
QANCBAL(sysnode(sys,dist),ancillary(ancillary_all),r,h,t) $(sysnode("Elec","Elec_node"))..
    fh(h)*
    [sum((ancil_units,v)$avail_plant(ancil_units,v,r,t),
                                 VANCIL(ancillary_all,ancil_units,v,r,h,t))
     + VANCILCUT_SL(sys,dist,ancillary,r,h,t)
     ]
    =G=
    fh(h)*anc_coeff(ancillary_all,t)*
    [demtot(sys,dist,r,h,t)
    +
    sum(output_units(units,v,comm) $((dist_comm(dist,comm)=1)
                                        and avail_plant(units,v,r,t)),
                                                 VINFLOW(units,v,comm,r,h,t))
   +
   Sum(output_units(units,v,comm)$(sameas(units,'Wind_On') or sameas(units,'Wind_Off') OR sameas(units,'Sol_PV')),
        VOUTFLOW(units,v,comm,r,h,t)*anc_coeff_RES(units,t) )$(sameas(ancillary_all,"aFRRup") or sameas(ancillary_all,"aFRRdn"))

    ]
;

*Maximum capacity that is available to offer ancillary services
QANCILCAP(units,v,ancillary(ancillary_all),r,h,t) $avail_plant(units,v,r,t)..
    fh(h) * [(VOP_UNITS(units,v,r,h,t) * techdata_units(units,v,ancillary_all))  $(uc_units(units)
                        )
           + (VINST_UNITS(units,v,r,t) * techdata_units(units,v,ancillary_all)/techdata_units(units,v,"size")) $(no_uc_units(units))
                    ]
    =G=
    fh(h) * VANCIL(ancillary_all,units,v,r,h,t)
 ;

*Maximun capacity constraint
QUNITMAX(units,v,r,h,t) $avail_plant(units,v,r,t)..
    fh(h) * [(VOP_UNITS(units,v,r,h,t) * techdata_units(units,v,'size')) $(uc_units(units))
                        + (VINST_UNITS(units,v,r,t) * capacity_factor(units,h)) $(no_uc_units(units))]
    =G=
    fh(h)
    * [
         sum (comm $(output_units(units,v,comm) and o_pri(units,comm)), VOUTFLOW(units,v,comm,r,h,t))
      +  sum (comm $input_units(units,v,comm), VINFLOW(units,v,comm,r,h,t)
                                /techdata_units(units,v,"heatrate"))$(stor(units))
                         + sum(ancillary_up, VANCIL(ancillary_up,units,v,r,h,t))

    ]
;

*Hourly generation for intermittent generation sources
QUNITMAXINTU(units,v,r,h,t) $(avail_plant(units,v,r,t) and int(units))..
    fh(h) * [VINST_UNITS(units,v,r,t) * capacity_factor(units,h)]
    =E=
    fh(h)
    * [
         sum (comm $output_units(units,v,comm), VOUTFLOW(units,v,comm,r,h,t)
                 + VPLANT_CUT_SL(units,v,comm,r,h,t) )

      ]
;
*Stored energy equation
QSTOMAX(units,v,r,h,t) $avail_plant(units,v,r,t)..
    fh(h) * max_hours('Stocycle',units,t)*
       [(VOP_UNITS(units,v,r,h,t) * techdata_units(units,v,'size')) $(uc_units(units))
       + (VINST_UNITS(units,v,r,t) * capacity_factor(units,h)) $(no_uc_units(units))]
    =G=
    fh(h)
    * [
         sum (comm $input_units(units,v,comm), VSTOR(units,v,comm,r,h,t) )
    ]
;

*Minimum capacity level constraint
QUNITMIN(uc_units,v,r,h,t) $avail_plant(uc_units,v,r,t)..
    fh(h) * [(sum(comm $(elec_output(uc_units,v,comm) and o_pri(uc_units,comm)), VOUTFLOW(uc_units,v,comm,r,h,t))
                    - Sum(ancillary_down, VANCIL(ancillary_down,uc_units,v,r,h,t))
                        )
                    ]
    =G=
    fh(h) * [VOP_UNITS(uc_units,v,r,h,t) *
                    techdata_units(uc_units,v,'size') *
                    techdata_units(uc_units,v,"techn_min")]
    ;

*Maximum annual available power generation
QMAXOPER(elec_units(units),v,r,t)$avail_plant(units,v,r,t)..
    [(VINST_UNITS_UC(units,v,r,t) * techdata_units(units,v,'size') * max_hours("max_oper",units,t)) $(uc_units(units))
    + VINST_UNITS(units,v,r,t) * max_hours("max_oper",units,t)$(no_uc_units(units))]
    =G=
    Sum((comm,h)$(output_units(units,v,comm) and o_pri(units,comm)), fh(h)*VOUTFLOW(units,v,comm,r,h,t))
;

*Ramping down rate constraints
QRAMPDOWN(uc_units(units),v,comm,r,h,t)$(avail_plant(units,v,r,t) and output_units(units,v,comm))..
    VOP_UNITS(units,v,r,h--1,t) * ramp_down(units,v)
    + VSHUTDOWN(units,v,r,h,t)*techdata_units(units,v,'size')
    =G=
      VOUTFLOW(units,v,comm,r,h--1,t)
    - VOUTFLOW(units,v,comm,r,h,t)
;

*Ramping up rate constraints
QRAMPUP(uc_units(units),v,comm,r,h,t)$(avail_plant(units,v,r,t) and output_units(units,v,comm))..
    VOP_UNITS(units,v,r,h--1,t)*ramp_up(units,v)
    + VSTARTUP(units,v,r,h,t)*techdata_units(units,v,"size")
    =G=
      VOUTFLOW(units,v,comm,r,h,t)
    - VOUTFLOW(units,v,comm,r,h--1,t)
;

*Start-up operation constrain
QSTARTUP(uc_units(units),v,r,h,t)$avail_plant(units,v,r,t)..
    VOP_UNITS(units,v,r,h,t)-VOP_UNITS(units,v,r,h--1,t)
    =E=
    VSTARTUP(units,v,r,h,t) - VSHUTDOWN(units,v,r,h,t)
;

*Start-up and shut-down operation constraints
QSTARTSHUT(uc_units(units),v,r,h,t) $avail_plant(units,v,r,t)..
    VINST_UNITS_UC(units,v,r,t)
    =G=
    VSTARTUP(units,v,r,h,t) + VSHUTDOWN(units,v,r,h,t)
;

*Minimun technical uptime constraint
QMINUP(uc_units(units),v,r,h,t) $avail_plant(units,v,r,t)..
    VOP_UNITS(units,v,r,h,t)
    =G=
    Sum(h1 $(((h.pos-min_uptime(units,v) <= h1.pos)
                and (h1.pos <= h.pos)
                and (h1.pos <= last(h))
                and (h1.pos >= first(h)))
                or ((h1.pos >= last(h)+h.pos-min_uptime(units,v))
                     and (h1.pos >= h.pos))), VSTARTUP(units,v,r,h1,t))
;

*Minimun technical downtime constraint
QMINDOWN(uc_units(units),v,r,h,t) $avail_plant(units,v,r,t)..
    VINST_UNITS_UC(units,v,r,t) - VOP_UNITS(units,v,r,h,t)
    =G=
    Sum(h1 $(((h.pos-min_downtime(units,v) <= h1.pos)
                and (h1.pos <= h.pos)
                and (h1.pos <= last(h))
                and (h1.pos >= first(h)))
                or ((h1.pos >= last(h)+h.pos-min_downtime(units,v))
                    and (h1.pos >= h.pos))) , VSHUTDOWN(units,v,r,h,t))
 ;

*Condition linking units in operation and installed
QOPINST(uc_units,v,r,h,t) $avail_plant(uc_units,v,r,t)..
    VINST_UNITS_UC(uc_units,v,r,t)
    =G=
    VOP_UNITS(uc_units,v,r,h,t)
 ;

*Installed power plants from commissionings and decommissionings (Install capacity in each year is equal
*to the capactiy of commissioned units)
QINSTALL(units,v,r,t) $avail_plant(units,v,r,t)..
    [VCOMM_UNITS_UC(units,v,r) * surv_plant(units,v,t)  $uc_units(units)
    + VCOMM_UNITS(units,v,r) * surv_plant(units,v,t)    $no_uc_units(units)]
    =E=
    [VINST_UNITS_UC(units,v,r,t) $uc_units(units)
    + VINST_UNITS(units,v,r,t )  $no_uc_units(units)]
;

*Maximum limits to new capacities
QMAXCAP(limit_type(type),r,t)..
    max_potential(type,r,t)
    =G=
     [sum((uc_units,v) $(unit_type(uc_units,type)
                            and avail_plant(uc_units,v,r,t)), VINST_UNITS_UC(uc_units,v,r,t) * techdata_units(uc_units,v,"Size")
                  *(1+(tper-1)$(sameas(uc_units,"Und_st")))
                                )

    + sum((no_uc_units,v) $(unit_type(no_uc_units,type)
                            and avail_plant(no_uc_units,v,r,t)), VINST_UNITS(no_uc_units,v,r,t)
         *(1+(tper-1)$(sameas(no_uc_units,"Und_st")))
                            )
                        ]
;
*Installed capacity from the NUTS0 results
QCAP_NUTS0(limit_type(type),r,t)..
    cap_nuts0(type,r,t)+VCAPNUTS0_SL(type,r,t)
    =E=
     [sum((uc_units,v) $(unit_type(uc_units,type)
                            and avail_plant(uc_units,v,r,t)), VINST_UNITS_UC(uc_units,v,r,t) * techdata_units(uc_units,v,"Size")
                  *(1+(tper-1)$(sameas(uc_units,"Und_st")))
                                )

    + sum((no_uc_units,v) $(unit_type(no_uc_units,type)
                            and avail_plant(no_uc_units,v,r,t)), VINST_UNITS(no_uc_units,v,r,t)
         *(1+(tper-1)$(sameas(no_uc_units,"Und_st")))
                            )
                        ]
;

* Maximun natural resource
QMAXRESOURCE(limit_fuel,r,t)..
    max_resource(limit_fuel,r,t) * (1 - resource_non_energy(limit_fuel))
    =G=
    sum((units,v,comm,h) $(input_units(units,v,limit_fuel)
                            and avail_plant(units,v,r,t)
                            and output_units(units,v,comm)),
                                VOUTFLOW(units,v,comm,r,h,t) * techdata_units(units,v,"heatrate") * fh(h))
;
*Non-linear cost-supply curve for investment
QTechLevels(lvl_type(type),v,r,t)..
    sum(no_uc_units $(unit_type(no_uc_units,type)
                            and avail_plant(no_uc_units,v,r,t)), VINST_UNITS(no_uc_units,v,r,t)
                            )
    =E=
    sum(no_uc_units$(unit_type(no_uc_units,type)
                            and avail_plant(no_uc_units,v,r,t)), Sum(lvl, VLEVUNITS(no_uc_units,lvl,v,r,t) )
                            )
    ;

QMaxTechLevels(lvl_type(type),lvl,r,t)..
    lvl_struct(r,type,lvl,"Quantity",t)
    =G=
    sum((no_uc_units,v) $(unit_type(no_uc_units,type)
                            and avail_plant(no_uc_units,v,r,t)), VLEVUNITS(no_uc_units,lvl,v,r,t)
                            )
    ;

*Annual CO2 emissions
QCO2EMISSION(r,t)..
    VCO2_EMISSION(r,t)
    =E=
     sum((units,v,comm,h) $(avail_plant(units,v,r,t) and input_units(units,v,comm)),
         fh(h)*   (
                           VINFLOW(units,v,comm,r,h,t) * emission_factor(units,v,comm,t)$(emission_factor(units,v,comm,t) ge 0)
                     ))
-     sum((units,v,comm,h) $(avail_plant(units,v,r,t) and sameas(units,"Und_st")),
         fh(h)*  (
                          VINFLOW(units,v,comm,r,h,t)$input_units(units,v,comm)

                     ))
;

*Maximum CO2 emissions - policy limit either national or regional
QCO2MAX(nr,t)$((n0(nr) or r(nr)) and (pCO2Pol("MaxCO2",nr,t) lt 99999))..
    pCO2Pol("MaxCO2",nr,t) =G= sum(r$rtocall(nr,r), VCO2_EMISSION(r,t))
;


* Capital Costs Equation
QCapitalCosts(r,t)..
    VCAPITALCOSTS(r,t)
    =E=
    sum((uc_units,v) $avail_plant(uc_units,v,r,t),
         (VINST_UNITS_UC(uc_units,v,r,t) * surve_plant(uc_units,v,t) * techdata_units(uc_units,v,"Size")
             * techdata_units(uc_units,v,"Capital") * annuity_factor(uc_units,v,t)
         )/(1+max_hours('Stocycle',uc_units,t)$stor(uc_units))
            )
    +   sum((no_uc_units,v) $avail_plant(no_uc_units,v,r,t),
         (VINST_UNITS(no_uc_units,v,r,t) * surve_plant(no_uc_units,v,t)
             * techdata_units(no_uc_units,v,'Capital') * annuity_factor(no_uc_units,v,t)
            )/(1+max_hours('Stocycle',no_uc_units,t)$stor(no_uc_units))
            )
    + sum((units,type,lvl,v) $(avail_plant(units,v,r,t) and no_uc_units(units) and unit_type(units,type) and lvl_type(type)),
            VLEVUNITS(units,lvl,v,r,t) * techdata_units(units,v,"Capital")
                 *annuity_factor(units,v,t)*(lvl_struct(r,type,lvl,"Price",t)-1))
;

* Fuel costs equation
QFuelCosts(r,t)..
    VFUELCOSTS(r,t)
    =E=
    sum(prim, sum((units,v) $(input_units(units,v,prim)$(avail_plant(units,v,r,t))),
                               sum(h, fh(h)* VINFLOW(units,v,prim,r,h,t)) * fuel_price(prim,t)
                    )
        )
;

* Capital Costs Equation
QFixedOMCosts(r,t)..
    VFIXEDOMCOSTS(r,t)
    =E=
      sum((uc_units,v) $avail_plant(uc_units,v,r,t),
         (VINST_UNITS_UC(uc_units,v,r,t) * surve_plant(uc_units,v,t) * techdata_units(uc_units,v,"Size")
             * techdata_units(uc_units,v,"FixedOMCost") * annuity_factor(uc_units,v,t)
         )/(1+max_hours('Stocycle',uc_units,t)$stor(uc_units))
            )
    +   sum((no_uc_units,v) $avail_plant(no_uc_units,v,r,t),
         (VINST_UNITS(no_uc_units,v,r,t) * surve_plant(no_uc_units,v,t)
             * techdata_units(no_uc_units,v,'FixedOMCost') * annuity_factor(no_uc_units,v,t)
            )/(1+max_hours('Stocycle',no_uc_units,t)$stor(no_uc_units))
            )
;


* Variable Non Fuel Costs
QVariableNonFuelCosts(r,t)..
    VVARNONFUELCOSTS(r,t)
    =E=
    sum((uc_units,v) $avail_plant(uc_units,v,r,t),
           VINST_UNITS_UC(uc_units,v,r,t) * techdata_units(uc_units,v,"Size")
                         * techdata_units(uc_units,v,"VariableNonFuelCost")
                            )
    + sum((no_uc_units,v) $avail_plant(no_uc_units,v,r,t),
           VINST_UNITS(no_uc_units,v,r,t) * techdata_units(no_uc_units,v,"VariableNonFuelCost")
                            )
;

* Emissions costs
QEmissionCosts(r,t)..
    VEMISSIONCOSTS(r,t)
    =E=
    VCO2_EMISSION(r,t) * sum(n0$rtoc(r,n0),pCO2Pol('CarbonPricePower',n0,t));
;

* Import costs
QIMPORTCOSTS(r,t)..
    VIMPORTCOSTS(r,t)
    =E=
    sum((sys,comm,link,r1,h) $grid(sys,comm,link,r,r1),
                                VMAXTRADE(sys,comm,link,r,r1,t)
                                    * fh(h)
                                    * import_price(sys)
                                )
   +sum(v$(v.val le t.val),
    sum(maplines(sys,comm,idlines,r,r1),
        VINVTRANSCAP(sys,comm,idlines,r,r1,t)
         * lines_param(sys,comm,idlines,r,r1,"length") * capex_trans(sys,comm) ))
;
*Cost associated to slack variables
QSLACKCOST(r,t)..
    VCUTCOST_SL(r,t)
    =E=
    sum((sysnode(sys,dist),h),  fh(h) *voll(sys,dist,r,t)*
                  (
                         VFLOWCUT_D_SL(sys,dist,r,h,t)
                   +     VFLOWCUT_S_SL(sys,dist,r,h,t)
                   +  0.1*sum(ancillary,VANCILCUT_SL(sys,dist,ancillary,r,h,t))
                 )
                                            )
   +sum(limit_type(type), VCAPNUTS0_SL(type,r,t))
;


*Equation to calculate net costs
QObjective..
    VTCOST
    =E=
    sum(t, (1+sd_rate)**(-t.val + yearbasis)
                * sum(r, VCAPITALCOSTS(r,t)
                         + VFUELCOSTS(r,t)
                         + VVARNONFUELCOSTS(r,t)
                         + VFIXEDOMCOSTS(r,t)
                         + VEMISSIONCOSTS(r,t)
                         + VIMPORTCOSTS(r,t)
                         + VCUTCOST_SL(r,t)
                        )
        )
;

model GeoMEC    /         QOBJECTIVE
                          QEBAL
                          QNBAL,QNBALsec,QNBALsto
                          QNETWORKBAL
                          QTRADE_LIMIT,QINVTRANSCAP
                          QFLOW, QFLOW2, QFLOW4
                          QFLOW5, QFLOW6
                          QANCBAL
                          QANCILCAP
                          QUNITMAX,QUNITMAXINTU
                          QSTOMAX
$if %MIPTYPE%=="1"        QUNITMIN,QSTARTUP,QSTARTSHUT
$if %MIPTYPE%=="1"        QRAMPDOWN,QRAMPUP,QMINUP,QMINDOWN
$if %NUTS0BIND%=="1"      QCAP_NUTS0
                          QMAXOPER
                          QINSTALL
                          QOPINST
                          QMAXCAP
                          QTechLevels
                          QMaxTechLevels
                          QMAXRESOURCE
                          QCO2EMISSION
                          QCO2MAX
                          QCapitalCosts
                          QFixedOMCosts
                          QVariableNonFuelCosts
                          QFuelCosts
                          QEmissionCosts
                          QIMPORTCOSTS
                          QSLACKCOST
                    /
;


* Sets the initial base capacity, already commisioned in base year
*This will only work for historical capacities
VINST_UNITS_UC.fx(uc_units,v,r,t) $ (avail_plant(uc_units,v,r,t) AND base_capacity(uc_units,v))
                                                = base_capacity(uc_units,v);

VINST_UNITS.fx(no_uc_units,v,r,t) $ (avail_plant(no_uc_units,v,r,t) AND sum(r1, base_cap_res(no_uc_units,v,r1)))
                                                = base_cap_res(no_uc_units,v,r);

* _________Model solve statement _______________________________________________
$if %MIPTYPE%=="0" option LP=xpress; geomec.optfile=1; geomec.holdfixed=1;
$if %MIPTYPE%=="0" solve GeoMEC min VTCOST using lp;

$if %MIPTYPE%=="1" option MIP=xpress; geomec.optfile=1; geomec.holdfixed=1;
$if %MIPTYPE%=="1" solve GeoMEC min VTCOST using lp;

Rep_run("Status","Baseyear")=GeoMEC.modelstat;
