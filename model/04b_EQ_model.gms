$title Geolocation Multi-Energy Carrier Model at NUTS2 Regional Level
$title GeoMEC ? 2025 by E3Modelling is licensed under GNU AGPL 3.0

$title Variable & Equations

$onText
This script includes the equations of the GeoMEC model
$offtext


*Equation to control the energy balance at the distribution nodes $(sameas(sys,"Heat"))
QEBAl(sysnode(sys,dist),r,h,t)..
    fh(h)*
    [sum(output_units(units,v,comm) $((dist_comm(dist,comm)=-1)
                                        and avail_plant(units,v,r,t)),
                                                 VOUTFLOW(units,v,comm,r,h,t))
    +
       sum(comm $sysdist(sys,comm), VNETIMPORTS(sys,comm,r,h,t))
    + sum(nr1,netimports_exog(nr1,r,dist,h,t))$sysnode(sys,dist)
    +
       VFLOWCUT_S_SL(sys,dist,r,h,t)
    ]
    =E=
    fh(h) *
    [demtot(sys,dist,r,h,t)+lostot(sys,dist,r,h,t)
    +
    sum(input_units(units,v,comm) $((dist_comm(dist,comm)=1)
                                        and avail_plant(units,v,r,t)),
                                                 VINFLOW(units,v,comm,r,h,t))
    +
       VFLOWCUT_D_SL(sys,dist,r,h,t)
    ]
;

$IFTHEN.CO2_NOTincluded not uelExist CO2
*Equation to define all CCS output as input for Und_st so to ensure this is accounted in emissions calculation
QCO2_inflow(r,h,t)..
    fh(h)*
    [sum(output_units(units,v,comm) $((dist_comm("CO2_node",comm)=-1)
                                        and avail_plant(units,v,r,t)),
                                                 VOUTFLOW(units,v,comm,r,h,t))
    ]
    =E=
    fh(h) *
    [sum(input_units(units,v,comm) $((dist_comm("CO2_node",comm)=1)
                                        and avail_plant(units,v,r,t)),
                                                 VINFLOW(units,v,comm,r,h,t))
    ];

$ENDIF.CO2_NOTincluded

*Inflows and outflows balance at each plant
QNBAl(output_units(units,v,comm),r,h,t) $(avail_plant(units,v,r,t) and o_pri(units,comm) and not stor(units))..
    fh(h) * sum(comm1 $input_units(units,v,comm1),VINFLOW(units,v,comm1,r,h,t))
    =E=
    fh(h) * (VOUTFLOW(units,v,comm,r,h,t) * techdata_units(units,v,r,"heatrate")
            )
;

*Secondary outflow from each plant
QNBAlsec(output_units(units,v,comm),r,h,t) $(avail_plant(units,v,r,t) and o_sec(units,comm) and not ccs(units))..
    fh(h) * sum(comm1 $o_pri(units,comm1),
         VOUTFLOW(units,v,comm1,r,h,t)* techdata_units(units,v,r,"Sec2Prim")
                )
    =G=
    fh(h) * (VOUTFLOW(units,v,comm,r,h,t)
            )
;

*Secondary outflow for CCS is CO2 capture, whose factor is in terms of energy input, such as emissions
QNBAlsec_CCS(output_units(units,v,comm),r,h,t) $(avail_plant(units,v,r,t) and o_sec(units,comm) and ccs(units))..
*    fh(h) * sum(comm1 $i_pri(units,comm1),
*         VINFLOW(units,v,comm1,r,h,t)* techdata_units(units,v,r,"Sec2Prim"))
    fh(h) * sum(comm1 $o_pri(units,comm1),
         VOUTFLOW(units,v,comm1,r,h,t)* techdata_units(units,v,r,"Sec2Prim") * techdata_units(units,v,r,"heatrate"))
*Old formulation
*    fh(h) * sum(comm1 $o_pri(units,comm1),
*         VOUTFLOW(units,v,comm1,r,h,t)* techdata_units(units,v,r,"Sec2Prim"))
    =e=
    fh(h) * (VOUTFLOW(units,v,comm,r,h,t)
            )
;

*Inflows and outflows balance at each plant 
QNBAlsto(units,v,comm,r,h,t) $(avail_plant(units,v,r,t) and output_units(units,v,comm)
                                and (stor(units) AND not (sameas(units, "Und_st")) AND not sameAs(units,"H2_tank") ))..
     sum(comm1 $input_units(units,v,comm1),
     fh(h--1)*VSTOR(units,v,comm1,r,h--1,t)*(1-techdata_units(units,v,r,"SelfConsumption"))
                                       -fh(h)*VSTOR(units,v,comm1,r,h,t)
                 +fh(h)*VINFLOW(units,v,comm1,r,h,t)/ techdata_units(units,v,r,"heatrate"))
    =E=
     (fh(h)*VOUTFLOW(units,v,comm,r,h,t)$output_units(units,v,comm)
            )
;

*Inflows and outflows balance at each plant 
QNBAlsto_SEASON(units,v,comm,r,t) $(avail_plant(units,v,r,t) AND sameAs(units,"H2_tank") and output_units(units,v,comm))..
     sum(comm1 $input_units(units,v,comm1),     
                 sum(h, fh(h)*VINFLOW(units,v,comm1,r,h,t)/ techdata_units(units,v,r,"heatrate")))
    =E=
     sum(h, fh(h)*VOUTFLOW(units,v,comm,r,h,t)$output_units(units,v,comm)
            )
;

**Transport/transmission equations
QINVTRANSCAP(sys,comm,idlines,r,r1,t)$maplines(sys,comm,idlines,r,r1)..
     VTRANSCAP(sys,comm,idlines,r,r1,t)
     =E=
     lines_param(sys,comm,idlines,r,r1,"Capacity")$(t.val le 2023 + 50)
    + sum(v,
          VINVTRANSCAP(sys,comm,idlines,v) * avail_trans(sys,comm,v,t));

QFLOW(sys,comm,idlines,h,t)$(comm_lines(sys,comm,idlines) and kactAC(idlines) and sameas(sys,"Elec") AND sum((r,r1), maplines(sys,comm,idlines,r,r1)))..
    fh(h) * sum(maplines(sys,comm,idlines,r,r1), VFLOW(maplines,h,t))
    =E=
    fh(h) * sum(r, VTHETA(r,h,t) * sum(idlines2, omega(idlines,idlines2,t) * Net(idlines2,r,t)))
;

QFLOW2(sys,comm,r,h,t)$(sysdist(sys,comm))..
    fh(h) * (sum(maplines(sys,comm,idlines,r1,r), VFLOW(maplines,h,t) )
            -
            sum(maplines(sys,comm,idlines,r,r1), VFLOW(maplines,h,t) ))
    =E=
    fh(h) * VNETIMPORTS(sys,comm,r,h,t);

QFLOW4(sys,comm,h,t)$(sysdist(sys,comm))..
   fh(h) * [  sum(r,  VNETIMPORTS(sys,comm,r,h,t)
            + sum((nr1,dist)$(dist_comm(dist,comm)=1),netimports_exog(nr1,r,dist,h,t)))
          ]
    =E=
    0
;

QFLOW5(sys,comm,idlines,r,r1,h,t)$(maplines(sys,comm,idlines,r,r1) AND not(sameas(sys,"CO2")))..
    fh(h) * VFLOW(sys,comm,idlines,r,r1,h,t)
    =l=
    fh(h) * VTRANSCAP(sys,comm,idlines,r,r1,t);

QFLOW6(sys,comm,idlines,r,r1,h,t)$(maplines(sys,comm,idlines,r,r1))..
    fh(h) * VFLOW(sys,comm,idlines,r,r1,h,t)
    =g=
    - fh(h) * VTRANSCAP(sys,comm,idlines,r,r1,t);

QFLOW_CO2(sys,comm,idlines,r,r1,t)$(maplines(sys,comm,idlines,r,r1) AND sameas(sys,"CO2"))..
    sum(h, fh(h) * VFLOW(sys,comm,idlines,r,r1,h,t))
    =l=
    VTRANSCAP(sys,comm,idlines,r,r1,t);

QMAXIMPDEPENDENCY(sysnode(sys,dist),n0r,t)$(maximpdem(sys,n0r) gt 0)..
    sum(rtocall(r,n0r), sum(h, fh(h)* ( 
        sum(comm $sysdist(sys,comm), VNETIMPORTS(sys,comm,r,h,t))
        + sum(nr1,netimports_exog(nr1,r,dist,h,t))$sysnode(sys,dist)
    )))
    =l=
    maximpdem(sys,n0r) * sum(rtocall(r,n0r), sum(h, fh(h)*
    (
        demtot(sys,dist,r,h,t)+lostot(sys,dist,r,h,t)
        +
        sum(input_units(units,v,comm) $((dist_comm(dist,comm)=1)
                                            and avail_plant(units,v,r,t)),
                                                     VINFLOW(units,v,comm,r,h,t))
    )));
    

*Balance the ancillary services including RES balancing of wind and pv tech's, and other units capable of providing anc. services
QANCBAL(sysnode(sys,dist),ancillary(ancillary_all),r,h,t) $(sameAs(sys,"Elec"))..
    fh(h)*
    [sum((ancil_units,v)$(avail_plant(ancil_units,v,r,t) AND unit2ancillary(ancil_units,ancillary_all)),
                                 VANCIL(ancillary_all,ancil_units,v,r,h,t))
     + VANCILCUT_SL(sys,dist,ancillary_all,r,h,t)
     ]
    =G=
    fh(h)*anc_coeff(ancillary_all,t)*
    [demtot(sys,dist,r,h,t)
    +
    sum(input_units(units,v,comm) $((dist_comm(dist,comm)=1)
                                        and avail_plant(units,v,r,t)),
                                                 VINFLOW(units,v,comm,r,h,t))
   +
   Sum(output_units(units,v,comm)$(sameas(units,'Wind_On') or sameas(units,'Wind_Off') OR sameas(units,'Sol_PV')),
        VOUTFLOW(units,v,comm,r,h,t)*anc_coeff_RES(units,t) )$(sameas(ancillary_all,"aFRRup") or sameas(ancillary_all,"aFRRdn"))

    ]
;

*Maximum capacity that is available to offer ancillary services
QANCILCAP(units,v,ancillary(ancillary_all),r,h,t) $(avail_plant(units,v,r,t) AND unit2ancillary(units,ancillary_all))..
    fh(h) * [(VOP_UNITS(units,v,r,h,t) * techdata_units(units,v,r,ancillary_all))  $(uc_units(units)
                        )
           + (VINST_UNITS(units,v,r,t) * techdata_units(units,v,r,ancillary_all)/techdata_units(units,v,r,"size")) $(no_uc_units(units))
                    ]
    =G=
    fh(h) * VANCIL(ancillary_all,units,v,r,h,t)
 ;

*Maximun capacity constraint
QUNITMAX(units,v,r,h,t) $(avail_plant(units,v,r,t) AND not(sameas(units, "Und_st") OR sameas(units, "DAC") OR int(units)))..
    fh(h) * [(VOP_UNITS(units,v,r,h,t) * techdata_units(units,v,r,'size')) $(uc_units(units))
                        + (VINST_UNITS(units,v,r,t) * capacity_factor(units,v,r,h)) $(no_uc_units(units))]
    =G=
    fh(h)
    * [
         sum (comm $(output_units(units,v,comm) and o_pri(units,comm)), VOUTFLOW(units,v,comm,r,h,t))
      +  sum (comm $input_units(units,v,comm), VINFLOW(units,v,comm,r,h,t)
                                /techdata_units(units,v,r,"heatrate"))$(stor(units))
                         + sum(unit2ancillary(units,ancillary_up), VANCIL(ancillary_up,units,v,r,h,t))

    ]
;

*Hourly generation for intermittent generation sources
QUNITMAXINTU(units,v,r,h,t) $(avail_plant(units,v,r,t) and int(units))..
    fh(h) * [VINST_UNITS(units,v,r,t) * capacity_factor(units,v,r,h)]
    =E=
    fh(h)
    * [
         sum (comm $output_units(units,v,comm), VOUTFLOW(units,v,comm,r,h,t)
                 + VPLANT_CUT_SL(units,v,comm,r,h,t) )

      ]
;

*Maximum annual available power generation
QMAXOPER(units,v,r,t)$(avail_plant(units,v,r,t) and not int(units) and not stor(units) and not sameas(units, "DAC"))..
    [(VINST_UNITS_UC(units,v,r,t) * techdata_units(units,v,r,'size') * MaxEFLH("MaxEFLH",units,r,t)) $(uc_units(units))
    + VINST_UNITS(units,v,r,t) * MaxEFLH("MaxEFLH",units,r,t)$(no_uc_units(units))]
    =G=
    Sum((comm,h)$(output_units(units,v,comm) and o_pri(units,comm)), fh(h)*VOUTFLOW(units,v,comm,r,h,t))
;

*Stored energy equation
QSTOMAX(stor(units),v,r,h,t) $(avail_plant(units,v,r,t) AND stor(units) AND not(sameas(units, "Und_st")) AND not(sameAs(units,"H2_tank")))..
    fh(h) * techdata_units(units,v,r,'Stocycle')*
       [(VOP_UNITS(units,v,r,h,t) * techdata_units(units,v,r,'size')) $(uc_units(units))
       + (VINST_UNITS(units,v,r,t) ) $(no_uc_units(units))]
    =G=
    fh(h)
    * [
         sum (comm $input_units(units,v,comm), VSTOR(units,v,comm,r,h,t) )
    ]
;

*Stored energy equation (proxy) for H2 (seasonal) - what remains in storage per day, should be lower than storage size
QSTOMAX_SEASON(stor(units),v,r,day,t) $(avail_plant(units,v,r,t) AND sameAs(units,"H2_tank"))..
    sum(comm1 $input_units(units,v,comm1), sum(maphday(h,day),
        fh(h)*VINFLOW(units,v,comm1,r,h,t)/ techdata_units(units,v,r,"heatrate")))
    -
    sum(comm1 $output_units(units,v,comm1), sum(maphday(h,day),
        fh(h)*VOUTFLOW(units,v,comm1,r,h,t)))
    =l=    
    VINST_UNITS(units,v,r,t) * techdata_units(units,v,r,'Stocycle')
;

*Max utilisation of capacities (when defined on annual basis) 
QUNITMAX_ANNUALTECH(units,v,r,t) $(avail_plant(units,v,r,t) AND (sameas(units, "Und_st") OR sameas(units, "DAC")))..
    VINST_UNITS(units,v,r,t)
    =G=
    sum(h, fh(h)
    * [
         sum(comm1 $input_units(units,v,comm1), VINFLOW(units,v,comm1,r,h,t)/ techdata_units(units,v,r,"heatrate"))$sameas(units, "Und_st")
         +
         sum(comm1 $output_units(units,v,comm1), VOUTFLOW(units,v,comm1,r,h,t))$sameas(units, "DAC")
    ])
;

*Minimum capacity level constraint
QUNITMIN(uc_units,v,r,h,t) $avail_plant(uc_units,v,r,t)..
    fh(h) * [(sum(comm $(elec_output(uc_units,v,comm) and o_pri(uc_units,comm)), VOUTFLOW(uc_units,v,comm,r,h,t))
                    - Sum(unit2ancillary(uc_units,ancillary_down), VANCIL(ancillary_down,uc_units,v,r,h,t))
                        )
                    ]
    =G=
    fh(h) * [VOP_UNITS(uc_units,v,r,h,t) *
                    techdata_units(uc_units,v,r,'size') *
                    techdata_units(uc_units,v,r,"techn_min")]
    ;

*Maximum annual available power generation
QMINOPER(units,v,r,t)$(avail_plant(units,v,r,t) and not (int(units) AND not(unit_type(units,"Thermal"))) and not stor(units) AND MinEFLH(units,v,r,t) gt 0)..
    [(VINST_UNITS_UC(units,v,r,t) * techdata_units(units,v,r,'size') * MinEFLH(units,v,r,t)) $(uc_units(units))
    + VINST_UNITS(units,v,r,t) * MinEFLH(units,v,r,t)$(no_uc_units(units) AND not sameas(units, "DAC"))]
    + (VINST_UNITS(units,v,r,t) * MinEFLH(units,v,r,t)/8760)$(sameas(units, "DAC"))
    -
    MINHOURS_SL(units,v,r,t)
    =L=
    Sum((comm,h)$(output_units(units,v,comm) and o_pri(units,comm)), fh(h)*VOUTFLOW(units,v,comm,r,h,t))
;

*Ramping down rate constraints
QRAMPDOWN(uc_units(units),v,comm,r,h,t)$(avail_plant(units,v,r,t) and output_units(units,v,comm))..
    VOP_UNITS(units,v,r,h--1,t) * ramp_down(units,r,v)
    + VSHUTDOWN(units,v,r,h,t)*techdata_units(units,v,r,'size')
    =G=
      VOUTFLOW(units,v,comm,r,h--1,t)
    - VOUTFLOW(units,v,comm,r,h,t)
;

*Ramping up rate constraints
QRAMPUP(uc_units(units),v,comm,r,h,t)$(avail_plant(units,v,r,t) and output_units(units,v,comm))..
    VOP_UNITS(units,v,r,h--1,t)*ramp_up(units,r,v)
    + VSTARTUP(units,v,r,h,t)*techdata_units(units,v,r,"size")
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
    Sum(h1 $(((h.pos-min_uptime(units,r,v) <= h1.pos)
                and (h1.pos <= h.pos)
                and (h1.pos <= last(h))
                and (h1.pos >= first(h)))
                or ((h1.pos >= last(h)+h.pos-min_uptime(units,r,v))
                     and (h1.pos >= h.pos))), VSTARTUP(units,v,r,h1,t))
;

*Minimun technical downtime constraint
QMINDOWN(uc_units(units),v,r,h,t) $avail_plant(units,v,r,t)..
    VINST_UNITS_UC(units,v,r,t) - VOP_UNITS(units,v,r,h,t)
    =G=
    Sum(h1 $(((h.pos-min_downtime(units,r,v) <= h1.pos)
                and (h1.pos <= h.pos)
                and (h1.pos <= last(h))
                and (h1.pos >= first(h)))
                or ((h1.pos >= last(h)+h.pos-min_downtime(units,r,v))
                    and (h1.pos >= h.pos))) , VSHUTDOWN(units,v,r,h,t))
 ;

*Condition linking units in operation and installed
QOPINST(uc_units,v,r,h,t) $avail_plant(uc_units,v,r,t)..
    VINST_UNITS_UC(uc_units,v,r,t)
    =G=
    VOP_UNITS(uc_units,v,r,h,t)
 ;

*Installed power plants from commissionings and decommissionings (Install capacity in each year is equal
*to the capacity of commissioned units)
QINSTALL(units,v,r,t) $(avail_plant(units,v,r,t) AND v.val gt 2023)..
    [VCOMM_UNITS_UC(units,v,r) * surv_plant(units,v,r,t)  $uc_units(units)
    + VCOMM_UNITS(units,v,r) * surv_plant(units,v,r,t)    $no_uc_units(units)]
    =E=
    [VINST_UNITS_UC(units,v,r,t) $uc_units(units)
    + VINST_UNITS(units,v,r,t )  $no_uc_units(units)]
;

*Maximum limits to new capacities
QMAXCAP(type,r,t)$((limit_type(type) AND not(lvl_type(type))) AND max_potential(type,r,t) ne inf)..
    1.01*max_potential(type,r,t)
    =G=
     [sum((uc_units,v) $(unit_type(uc_units,type)
                            and avail_plant(uc_units,v,r,t)), VINST_UNITS_UC(uc_units,v,r,t) * techdata_units(uc_units,v,r,"Size")
                  *(1+(tper-1)$(sameas(uc_units,"Und_st")))
                                )

    + sum((no_uc_units,v) $(unit_type(no_uc_units,type)
                            and avail_plant(no_uc_units,v,r,t)), VINST_UNITS(no_uc_units,v,r,t)
         *(1+(tper-1)$(sameas(no_uc_units,"Und_st")))
                            )
                        ]
;

* Maximum capacity additions
QMAXCAPADD_NUTS0(sys,dist,n0r,type,v)$(sysnode(sys,dist) AND (Max_capadditions(sys,dist,n0r,type,v) ne 9999) AND sameAs(sys,"ELEC")
                                        AND (sameAs(type,"Gas") OR sameAs(type,"Solids") OR sameAs(type,"Biomass") OR sameAs(type,"Oil")) 
                                        )..
    Max_capadditions(sys,dist,n0r,type,v)
    =G=
    sum(r$rtoc(r,n0r),
        sum((units) $(unit_type(units,type) and sum(comm$((dist_comm(dist,comm)=-1) AND output_units(units,v,comm)), 1) gt 0),
            (VCOMM_UNITS_UC(units,v,r) * techdata_units(units,v,r,"Size"))$uc_units(units)
            +
            VCOMM_UNITS(units,v,r)$no_uc_units(units)
    ));
    

$IFTHEN.CO2_included uelExist CO2
*Equation to define all CCS output as input for Und_st so to ensure this is accounted in emissions calculation
QCO2_MAXInjection(r,t)..
    max_CO2injection("CO2_underground",r,t)
    =G=
    sum((no_uc_units,v) $(avail_plant(no_uc_units,v,r,t) AND sameas(no_uc_units,"Und_st")), VINST_UNITS(no_uc_units,v,r,t)
                                );

$ENDIF.CO2_included

*Installed capacity from the NUTS0 results
QCAP_NUTS0(limit_type(type),r,t)..
    cap_nuts0(type,r,t)+VCAPNUTS0_SL(type,r,t)
    =E=
     [sum((uc_units,v) $(unit_type(uc_units,type)
                            and avail_plant(uc_units,v,r,t)), VINST_UNITS_UC(uc_units,v,r,t) * techdata_units(uc_units,v,r,"Size")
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
    +
    VRESOURCE_SL(limit_fuel,r,t)
    =G=
    sum((units,v,comm,h) $(input_units(units,v,limit_fuel)
                            and avail_plant(units,v,r,t)
                            and output_units(units,v,comm) AND o_pri(units,comm)),
                                VOUTFLOW(units,v,comm,r,h,t) * techdata_units(units,v,r,"heatrate") * fh(h))
;

* Maximun natural resource
QMAXRESOURCE_PowSec(limit_fuel,n0r,t)$(sameAs(limit_fuel,"Biomass"))..
    sum(r$rtoc(r,n0r), max_resource(limit_fuel,r,t) * (1 - resource_non_energy(limit_fuel)) * Biomass_PowsecShare(n0r,t)
    +
    VRESOURCE_SL(limit_fuel,r,t) )
    =G=
    sum(r$rtoc(r,n0r), sum((units,v,comm,h) $(input_units(units,v,limit_fuel)
                            and avail_plant(units,v,r,t)
                            and output_units(units,v,comm) AND o_pri(units,comm)),
                                VOUTFLOW(units,v,comm,r,h,t) * techdata_units(units,v,r,"heatrate") * fh(h)
    ))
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
    
QINSTALL_LEV(units,lvl,v,r,t) $(avail_plant(units,v,r,t) AND no_uc_units(units) AND sum(lvl_type(type), unit_type(units,type)) and v.val gt 2023)..
    VCOMM_LEVUNITS(units,lvl,v,r) * surv_plant(units,v,r,t)
    =E=
    VLEVUNITS(units,lvl,v,r,t)
;

QINSTALL_LEV_base(units,lvl,v,r,t) $(avail_plant(units,v,r,t) AND no_uc_units(units) AND sum(lvl_type(type), unit_type(units,type)) and v.val eq 2023)..
    VLEVUNITS(units,lvl,v,r,v)
    =G=
    VLEVUNITS(units,lvl,v,r,t)
;

*Annual CO2 emissions
QCO2EMISSION(r,t)..
    VCO2_EMISSION(r,t)
    =E=
     sum((units,v,comm,h) $(avail_plant(units,v,r,t) and input_units(units,v,comm)),
         fh(h)*   (
                           VINFLOW(units,v,comm,r,h,t) * emission_factor(units,v,r,comm,t)$(emission_factor(units,v,r,comm,t) gt 0)
                     ))
    -
*    sum((units,v,comm,h) $(avail_plant(units,v,r,t) and sameas(units,"Und_st") and input_units(units,v,comm)),
*         fh(h)*  ( VINFLOW(units,v,comm,r,h,t) ))
    sum((units,v,comm,h) $(avail_plant(units,v,r,t) and output_units(units,v,comm) AND (dist_comm("CO2_node",comm)=-1)),
         fh(h)* VOUTFLOW(units,v,comm,r,h,t) )   
;

*Annual CO2 emissions
QCO2EMISSION_PAY(r,t)..
    VCO2_EMISSION_PAY(r,t)
    =E=
     sum((units,v,comm,h) $(avail_plant(units,v,r,t) and input_units(units,v,comm)),
         fh(h)*   (
                    VINFLOW(units,v,comm,r,h,t) *
                         (emission_factor(units,v,r,comm,t) - techdata_units(units,v,r,"Sec2Prim")$(CCS(units)))$((emission_factor(units,v,r,comm,t) - techdata_units(units,v,r,"Sec2Prim")$(CCS(units))) gt 0)
                     ))    
;

*Maximum CO2 emissions - policy limit either national or regional
QCO2MAX(nr,t)$((n0(nr) or r(nr)) and (pCO2Pol("MaxCO2",nr,t) lt 99999))..
    pCO2Pol("MaxCO2",nr,t)
    =G=
    sum(r$rtocall(r,nr), VCO2_EMISSION(r,t))$n0(nr)
    +
    VCO2_EMISSION(nr,t)$r(nr)
;

*$ontext
*Minimum H2 production in terms of industrial demand
QH2PRODMIN(sysnode(sys,dist),r,t)$(minprod(sys,r) gt 0)..
    sum(h, fh(h)*
        sum(output_units(units,v,comm) $((dist_comm(dist,comm)=-1)
                                        and avail_plant(units,v,r,t) AND not(stor(units))),
                                                 VOUTFLOW(units,v,comm,r,h,t))    
    )
    =G=
    minprod(sys,r) * 
        sum(comm1$(sectodem(comm1,'industry') and dtocom(sys,comm1)), input_dem(comm1,r,t))
;
*$offtext

**Cost calculations
* Capital Costs Equation
QCapitalCosts(r,t)..
    VCAPITALCOSTS(r,t)
    =E=
    sum((uc_units,v) $avail_plant(uc_units,v,r,t),
         (VINST_UNITS_UC(uc_units,v,r,t) * surve_plant(uc_units,v,r,t) * techdata_units(uc_units,v,r,"Size")
             * techdata_units(uc_units,v,r,"Capital") * annuity_factor(uc_units,v,r,t)
         )
*         /(1+techdata_units(uc_units,v,r,'Stocycle')$stor(uc_units))
            )
    +   sum((no_uc_units,v) $avail_plant(no_uc_units,v,r,t),
         (VINST_UNITS(no_uc_units,v,r,t) * surve_plant(no_uc_units,v,r,t)
             * techdata_units(no_uc_units,v,r,'Capital') * annuity_factor(no_uc_units,v,r,t)
            )
*            /(1+techdata_units(no_uc_units,v,r,'Stocycle')$stor(no_uc_units))
            )
    + sum((units,type,lvl,v) $(avail_plant(units,v,r,t) and no_uc_units(units) and unit_type(units,type) and lvl_type(type)),
            VLEVUNITS(units,lvl,v,r,t) * techdata_units(units,v,r,"Capital")
                 *annuity_factor(units,v,r,t)*(lvl_struct(r,type,lvl,"Price",v)-1))
*                 *annuity_factor(units,v,r,t) * lvl_difPriceCurve(r,type,lvl,"Price",v))
;

* Fuel costs equation
QFuelCosts(r,t)..
    VFUELCOSTS(r,t)
    =E=
    sum(prim, sum((units,v) $(input_units(units,v,prim)$(avail_plant(units,v,r,t))),
                               sum(h, fh(h)* VINFLOW(units,v,prim,r,h,t)) * sum(n0r$rtoc(r,n0r),fuel_price(prim,n0r,t))
                    )
        )
;

* Capital Costs Equation
QFixedOMCosts(r,t)..
    VFIXEDOMCOSTS(r,t)
    =E=
      sum((uc_units,v) $avail_plant(uc_units,v,r,t),
         (VINST_UNITS_UC(uc_units,v,r,t) * surve_plant(uc_units,v,r,t) * techdata_units(uc_units,v,r,"Size")
             * techdata_units(uc_units,v,r,"FixedOMCost")
         )
*         /(1+techdata_units(uc_units,v,r,'Stocycle')$stor(uc_units))
            )
    +   sum((no_uc_units,v) $avail_plant(no_uc_units,v,r,t),
         (VINST_UNITS(no_uc_units,v,r,t) * surve_plant(no_uc_units,v,r,t)
             * techdata_units(no_uc_units,v,r,'FixedOMCost')
            )
*            /(1+techdata_units(no_uc_units,v,r,'Stocycle')$stor(no_uc_units))
            )
;


* Variable Non Fuel Costs
QVariableNonFuelCosts(r,t)..
    VVARNONFUELCOSTS(r,t)
    =E=
    sum(output_units(units,v,comm)$(avail_plant(units,v,r,t) AND o_pri(units,comm)),
                               sum(h, fh(h)* VOUTFLOW(units,v,comm,r,h,t)) * techdata_units(units,v,r,"VariableNonFuelCost")
        )
    +
    sum(input_units(units,v,comm)$(avail_plant(units,v,r,t) AND i_pri(units,comm) AND sameas(units,"Und_st")),
                               sum(h, fh(h)* VINFLOW(units,v,comm,r,h,t)) * techdata_units(units,v,r,"VariableNonFuelCost")
*    sum((units,v,lvl)$(avail_plant(units,v,r,t) AND sameas(units,"Und_st")), VLEVUNITS(units,lvl,v,r,t) * CO2store_varnonfuelcost(r,lvl)
        )
;

*RES value - support for Renewables
QRENVALUE(r,t)..
VRENVALUE(r,t)
    =E=
    sum(output_units(units,v,comm)$(avail_plant(units,v,r,t) AND o_pri(units,comm) AND int(units) AND not(unit_type(units,"Biomass")) AND elec_units(units) ),
                               sum(n0r$rtoc(r,n0r), sum(h, fh(h)* VOUTFLOW(units,v,comm,r,h,t)) * renValue_e(n0r,t) )
        )
    +
    sum(output_units(units,v,comm)$(avail_plant(units,v,r,t) AND o_pri(units,comm) AND unit_type(units,"Biomass") AND elec_units(units) ),
                               sum(n0r$rtoc(r,n0r), sum(h, fh(h)* VOUTFLOW(units,v,comm,r,h,t)) * renValue_ebio(n0r,t) )
        )
    +
    sum(output_units(units,v,comm)$(avail_plant(units,v,r,t) AND o_pri(units,comm) AND unit_type(units,"Renewables") AND DH(units) ),
                               sum(n0r$rtoc(r,n0r), sum(h, fh(h)* VOUTFLOW(units,v,comm,r,h,t)) * renValue_h(n0r,t) )
        )    
;

* Emissions costs
QEmissionCosts(r,t)..
    VEMISSIONCOSTS(r,t)
    =E=
    VCO2_EMISSION_PAY(r,t) * sum(n0r$rtoc(r,n0r),pCO2Pol('CarbonPrice',n0r,t))    
;

* Transport costs
*Since flow does not have vintage, just assume the one from 2023
*For fixed costs, to have vintage, use investments instead of installed capacity
*For variable costs, charge all to the exporter region
QTRANSCOSTS(r,t)..
    VTRANSCOSTS(r,t)
    =E=
    sum((v,maplines(sys,comm,idlines,r,r1)),
        VINVTRANSCAP(sys,comm,idlines,v) * surve_trans(sys,comm,v,t)
         * lines_param(sys,comm,idlines,r,r1,"length") * tech_data_trans(sys,comm,v,idlines,r,r1,"Capital") *annuity_factor_trans(sys,comm,v,t) ) / 2
    +
    sum((v,maplines(sys,comm,idlines,r,r1)),
          VINVTRANSCAP(sys,comm,idlines,v) * surve_trans(sys,comm,v,t)
          * lines_param(sys,comm,idlines,r,r1,"length") * tech_data_trans(sys,comm,v,idlines,r,r1,"FixedOMCost")) / 2
    +
    sum(maplines(sys,comm,idlines,r,r1), sum(h, 
        fh(h) * VFLOW(sys,comm,idlines,r,r1,h,t) * tech_data_trans(sys,comm,t,idlines,r,r1,"VariableNonFuelCost") ))
    +
    CO2_Tran_costs(r,t) * sum((units,v,comm,h) $(avail_plant(units,v,r,t) and sameas(units,"Und_st") and input_units(units,v,comm)),
         fh(h)*  VINFLOW(units,v,comm,r,h,t) )
;

*Cost associated to slack variables
QSLACKCOST(r,t)..
    VCUTCOST_SL(r,t)
    =E=
    sum((sysnode(sys,dist),h),  fh(h)*
                  (
                         VFLOWCUT_D_SL(sys,dist,r,h,t)*voll(sys,dist,r,t) *0.6
                   +     VFLOWCUT_S_SL(sys,dist,r,h,t)*voll(sys,dist,r,t)                    
                   ))
    +sum(h, fh(h) * sum ((sys,dist,units,v,comm) $(output_units(units,v,comm) AND sysnode(sys,dist) AND (dist_comm(dist,comm)=-1) AND (sameAs(units,"ROR") OR sameAs(units,"Bio_Plant"))),
                        VPLANT_CUT_SL(units,v,comm,r,h,t) * voll(sys,dist,r,t) *0.1)
      )
    +sum(limit_fuel,
        VRESOURCE_SL(limit_fuel,r,t)*sum(n0r$rtoc(r,n0r),fuel_price(limit_fuel,n0r,t))*2
        )
    +sum((sysnode(sys,dist),h)$(sameAs(sys,"Elec")),  fh(h) *
                  (
                         sum(ancillary,VANCILCUT_SL(sys,dist,ancillary,r,h,t)) *voll(sys,dist,r,t) *0.9
                 )
                                            )
    +sum((sysnode(sys,dist),units,v,h)$(avail_plant(units,v,r,t) and not (int(units) AND not(unit_type(units,"Thermal"))) and not stor(units) AND MinEFLH(units,v,r,t) gt 0),
        MINHOURS_SL(units,v,r,t) * voll(sys,dist,r,t) *0.5
    )
$if %NUTS0BIND%=="1"   +sum(limit_type(type), VCAPNUTS0_SL(type,r,t))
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
                         + VTRANSCOSTS(r,t)
                         - VRENVALUE(r,t)
                         + VCUTCOST_SL(r,t)
                        )
        )
;

model GeoMEC    /         QOBJECTIVE
                          QEBAL
$If not uelExist CO2    QCO2_inflow
                          QNBAL,QNBALsec,QNBALsec_CCS
                          QNBALsto, QNBAlsto_SEASON
                            QINVTRANSCAP
                          QFLOW, QFLOW2, QFLOW4
                          QFLOW5, QFLOW_CO2
*                          QFLOW6
*                          QMAXIMPDEPENDENCY
                          QANCBAL
                          QANCILCAP
                          QUNITMAX,QUNITMAXINTU
                          QSTOMAX,QSTOMAX_SEASON
                          QUNITMAX_ANNUALTECH
*                            QSTARTUP,QSTARTSHUT
*                        QMINUP,QMINDOWN, 
$if %NUTS0BIND%=="1"      QCAP_NUTS0
                            QUNITMIN, QRAMPDOWN, QRAMPUP
                          QMAXOPER
                          QMINOPER
                          QINSTALL
                          QOPINST
                          QMAXCAP
                          QMAXCAPADD_NUTS0
$If uelExist CO2          QCO2_MAXInjection
                          QTechLevels, QMaxTechLevels
                        QINSTALL_LEV, QINSTALL_LEV_base
                          QMAXRESOURCE, QMAXRESOURCE_PowSec
                          QCO2EMISSION, QCO2EMISSION_PAY
                          QCO2MAX
                          QH2PRODMIN
                          QCapitalCosts
                          QFixedOMCosts
                          QVariableNonFuelCosts
                          QFuelCosts
                          QEmissionCosts
                          QTRANSCOSTS
                          QSLACKCOST
                          QRENVALUE
                    /
;

$ontext
* _________Initialize parameters _______________________________________________
$gdxIn "%GMECmodel%\GeoMEC_NS_base.gdx"
$LoadM VOUTFLOW, VINFLOW, VSTOR, VFLOW, VCOMM_UNITS, VANCIL, VCOMM_LEVUNITS, VINVTRANSCAP
$LoadM VPLANT_CUT_SL, MINHOURS_SL , VFLOWCUT_D_SL, VFLOWCUT_S_SL, VANCILCUT_SL, VCUTCOST_SL, VRESOURCE_SL
*$loadM VINST_UNITS, VFUEL_CONS, VLEVUNITS, VTRANSCAP    
*$loadM VCO2_EMISSION   
*$loadM VCAPITALCOSTS   
*$loadM VFIXEDOMCOSTS   
*$loadM VFUELCOSTS      
*$loadM VVARNONFUELCOSTS
*$loadM VEMISSIONCOSTS  
*$loadM VTRANSCOSTS 
*$loadM VCAPNUTS0_SL   
*$loadM VRENVALUE
$gdxIn
* _________________________________________________________Initialize parameters _____
$offtext

*$stop

* Sets the initial base capacity, already commisioned in base year
*This will only work for historical capacities
VINST_UNITS_UC.fx(uc_units,v,r,t) $ (avail_plant(uc_units,v,r,t) AND base_cap_t(uc_units,r,v,t) gt 0 AND v.val eq 2023)
                                                = base_cap_t(uc_units,r,v,t)/techdata_units(uc_units,"2023",r,"Size");
VINST_UNITS_UC.fx(uc_units,v,r,t) $ (avail_plant(uc_units,v,r,t) AND base_cap_t(uc_units,r,v,t) eq 0 AND v.val eq 2023)
                                                = 0;
VINST_UNITS.fx(no_uc_units,v,r,t) $ (avail_plant(no_uc_units,v,r,t) AND v.val eq 2023)
                                                = base_cap_t(no_uc_units,r,v,t);
                                               
*Fix capacity additions in 2025
VCOMM_UNITS.fx(units,"2025",r)$(sameas(units,"Sol_PV") OR sameas(units,"Wind_On") OR sameas(units,"Wind_Off"))
    = max(0, CapacityHist_RES(r,units,"2025") - base_cap_t(units,r,"2023","2025"));
VCOMM_UNITS.fx(units,"2025",r)$(sameas(units,"Bat"))
    = exo_capadd(units,r,"2025");
*Gas capacity additions based on national values
VCOMM_UNITS_UC.fx(uc_units,"2025",r)$(input_units(uc_units,"2025","NatGas") OR input_units(uc_units,"2025","Solids"))
    = exo_capadd(uc_units,r,"2025")/techdata_units(uc_units,"2025",r,"Size");
*Biomass assume a maximum increase of 10% of capacity in 2023
VCOMM_UNITS_UC.up(uc_units,t,r)$(input_units(uc_units,"2025","Biomass") AND t.val eq 2025)
    = 0.1*base_cap_t(uc_units,r,"2023","2023")/techdata_units(uc_units,t,r,"Size");
VCOMM_UNITS_UC.up(uc_units,t,r)$(input_units(uc_units,"2025","Biomass") AND t.val eq 2030)
    = 0.1*base_cap_t(uc_units,r,"2023","2023")/techdata_units(uc_units,t,r,"Size");
VCOMM_UNITS.up(no_uc_units,t,r)$(input_units(no_uc_units,"2025","Biomass") AND t.val eq 2025)
    = 0.1*base_cap_t(no_uc_units,r,"2023","2023");
*Do not allow investments in oil
VCOMM_UNITS_UC.up(uc_units,v,r)$(input_units(uc_units,v,"Oil") AND v.val ge 2025 AND elec_units(uc_units))
    = 0;
    
*Nuclear capacity additions
*Fix until 2035; assume minimum bound afterwards to allow for additional investments
VCOMM_UNITS_UC.fx("Nucl",v,r)$(nuc_capadd(r,v) eq 0) = 0;
VCOMM_UNITS_UC.fx("Nucl",v,r)$(v.val le 2035 AND nuc_capadd(r,v) gt 0) = nuc_capadd(r,v)/techdata_units("Nucl",v,r,"Size");
VCOMM_UNITS_UC.lo("Nucl",v,r)$(v.val ge 2040 AND nuc_capadd(r,v) gt 0) = nuc_capadd(r,v)/techdata_units("Nucl",v,r,"Size");
VCOMM_UNITS_UC.up("Nucl",v,r)$(v.val ge 2040 AND nuc_capadd(r,v) gt 0) = 1.2 * nuc_capadd(r,v)/techdata_units("Nucl",v,r,"Size");
    
*Constraints on H2 use in gas plants
*Only newer plants and only after 2035
VINFLOW.fx(units,v,comm,r,h,t)$(avail_plant(units,v,r,t) AND (v.val eq 2023 OR t.val le 2030) AND input_units(units,t,comm) AND sameAs(comm,"H2Dist")) = 0;

*Constraints on CCS
VCOMM_UNITS_UC.fx(uc_units,v,r)$(v.val le 2025 AND CCS(uc_units)) = 0;
VCOMM_UNITS.fx("DAC",v,r)$(v.val le 2025) = 0;
VCOMM_UNITS_UC.up(uc_units,v,r)$(v.val eq 2030 AND CCS(uc_units)) = 1;
VCOMM_UNITS.up("DAC",v,r)$(v.val eq 2030) = 0.05;
VCOMM_UNITS_UC.up(uc_units,v,r)$(v.val eq 2035 AND CCS(uc_units)) = 1;
VCOMM_UNITS.up("DAC",v,r)$(v.val eq 2035) = 0.1;
    
$IFTHEN.CO2_included uelExist CO2
*General constraint on capacity deployment
*Assume 1% of storage and scale for the size of power sector CCS in NS in all storage (~60% of powsec CCS and powsec CCS about 1/3 of all storage)
    VCOMM_UNITS.up("Und_st",v,r) = 0.01 * CO2store_param(r,"MaxCO2") * 0.2;
*    VCOMM_LEVUNITS.up(units,lvl,v,r)$(sameAs(units,"Und_st") and sum(type$(unit_type(units,type) AND lvl_type(type)), 1) gt 0)
*    = 0.01 * CO2store_potential(r,lvl) *0.2;
    
*Some fixed investments
    VCOMM_UNITS.fx("Und_st",v,"NL32")$(v.val eq 2025) = 2.5;
    VCOMM_UNITS.fx("Und_st",v,"NO0A")$(v.val eq 2025) = 1.5; //Northern lights
    VCOMM_UNITS.fx("Und_st",v,"NO0A")$(v.val eq 2030) = 3.5; //Northern lights extension
    VCOMM_UNITS.fx("Und_st",v,"DK03")$(v.val eq 2030) = 0.4; //Greensand project

*Constraints on CO2 storage development
    VCOMM_UNITS.fx("Und_st",v,r)$(v.val eq 2023) = 0; 
    VCOMM_UNITS.fx("Und_st",v,r)$((rtoc(r,"DK")) AND v.val le 2025) = 0;
    VCOMM_UNITS.fx("Und_st",v,r)$((rtoc(r,"UK")) AND v.val le 2025) = 0;
    VCOMM_UNITS.fx("Und_st",v,r)$(rtoc(r,"DE") AND v.val le 2035) = 0;
$ENDIF.CO2_included

**Realistic constraints
*Constraints on biomass
*Allow slack but bound it
VRESOURCE_SL.up(limit_fuel,r,t) = 0.1 * max_resource(limit_fuel,r,t);
*VRESOURCE_SL.up(limit_fuel,r,t)$(sameAs(limit_fuel,"Biomass") AND rtoc(r,"UK")) = 2*max_resource(limit_fuel,r,t);
*VRESOURCE_SL.up(limit_fuel,r,t)$(sameAs(limit_fuel,"Biomass") AND sameAs(r,"UKE2")) = 10*max_resource(limit_fuel,r,t);
VRESOURCE_SL.up(limit_fuel,r,t)$(sameAs(limit_fuel,"Biomass"))
    = max(0.1 * max_resource(limit_fuel,r,t),
        sum(units$(unit_type(units,"Biomass")), base_cap_t(units,r,"2023","2023") * techdata_units(units,"2023",r,"heatrate")) * 8760*0.45
        -
        max_resource(limit_fuel,r,t)
        );

*Limit DH expansion
*There is already a constraint for DH bio included in all bio plants (see above)
VCOMM_UNITS.up(units,v,r)$(DH(units) AND not(sameAS(units,"DH_Bio")) AND v.val eq 2025 AND v.val le tmax) = 0.05*smax(h, demtot("Heat","Heat_node",r,h,v));
VCOMM_UNITS.up(units,v,r)$(DH(units) AND v.val ge 2030 AND v.val le tmax) = 0.1*smax(h, demtot("Heat","Heat_node",r,h,v));
VCOMM_UNITS.up(units,v,r)$(sameAs(units,"DH_Elec") AND v.val ge 2030 AND v.val le tmax) = 0.1*smax(h, demtot("Heat","Heat_node",r,h,v));
VCOMM_UNITS.up(units,v,r)$(sameAs(units,"DH_largeHP") AND v.val ge 2030 AND v.val le tmax) = 0.5*smax(h, demtot("Heat","Heat_node",r,h,v));
*Do not allow investments in oil DH
*VCOMM_UNITS.up(no_uc_units,v,r)$(input_units(no_uc_units,v,"Oil") AND v.val ge 2030 AND DH(no_uc_units)) = 0;
    
*Constrains on electric grid
VINVTRANSCAP.up(sys,comm,idlines,v)$(sysdist(sys,comm) and sameas(sys,"ELEC") AND sum(maplines(sys,comm,idlines,r,r1), 1) gt 0 AND v.val eq 2023) = 0;
*Internal links
VINVTRANSCAP.up(sys,comm,idlines,v)$(sysdist(sys,comm) and sameas(sys,"ELEC") AND not(comm_lines_crossborder(sys,comm,idlines)) AND v.val eq 2025) = 2;
VINVTRANSCAP.up(sys,comm,idlines,v)$(sysdist(sys,comm) and sameas(sys,"ELEC") AND not(comm_lines_crossborder(sys,comm,idlines)) AND v.val ge 2030 AND v.val le 2040) = 5;
VINVTRANSCAP.up(sys,comm,idlines,v)$(sysdist(sys,comm) and sameas(sys,"ELEC") AND not(comm_lines_crossborder(sys,comm,idlines)) AND v.val ge 2045 AND v.val le 2050) = 10;
*Cross-border links
VINVTRANSCAP.up(sys,comm,idlines,v)$(sysdist(sys,comm) and sameas(sys,"ELEC") AND comm_lines_crossborder(sys,comm,idlines) AND v.val eq 2025) = 1;
VINVTRANSCAP.up(sys,comm,idlines,v)$(sysdist(sys,comm) and sameas(sys,"ELEC") AND comm_lines_crossborder(sys,comm,idlines) AND v.val ge 2030 AND v.val le 2040) = 2;
VINVTRANSCAP.up(sys,comm,idlines,v)$(sysdist(sys,comm) and sameas(sys,"ELEC") AND comm_lines_crossborder(sys,comm,idlines) AND v.val ge 2045 AND v.val le 2050) = 3;

*Constraints on H2 grid
$IFTHEN.H2_included uelExist H2
*Fix investments and flows when there is no demand
VINVTRANSCAP.fx(sys,comm,idlines,v)$(sysdist(sys,comm) and sameas(sys,"H2") AND sum(maplines(sys,comm,idlines,r,r1), 1) gt 0
                                        AND (sum((r,h,dist)$sysnode(sys,dist), demtot(sys,dist,r,h,v)) eq 0)) = 0;
VCOMM_UNITS.fx(units,v,r)$((sameas(units,"H2_tank") OR sameas(units,"H2_ElecAlk")) AND
                            (sum((r1,h,sys,dist)$(sysnode(sys,dist) AND sameas(sys,"H2")), demtot(sys,dist,r1,h,v)) eq 0) ) = 0;
*VFLOW.fx(sys,comm,idlines,r,r1,h,t)$(sysdist(sys,comm) and sameas(sys,"H2") AND maplines(sys,comm,idlines,r,r1)
*                                        AND (sum((n2r,h1,dist)$sysnode(sys,dist), demtot(sys,dist,n2r,h1,t)) eq 0)) = 0;
*VOUTFLOW.fx(units,v,comm,r,h,t)$(sameas(units,"H2_ElecAlk") AND output_units(units,v,comm)
*                                        AND (sum((n2r,h1,sysnode(sys,dist))$(sameas(sys,"H2")), demtot(sys,dist,n2r,h1,t)) eq 0)) = 0;

*Until 2045 consider only links that are included in the H2 reference grid
*Investments after 2050 are free
*Commissioning year divided by 2 as it is reported in both directions
VINVTRANSCAP.fx(sys,comm,idlines,v)$(sysdist(sys,comm) and sameas(sys,"H2") AND sum(maplines(sys,comm,idlines,r,r1), 1) gt 0
                                        AND sum((r,r1)$maplines(sys,comm,idlines,r,r1), lines_param(sys,comm,idlines,r,r1,"Commissioning"))/2 eq 0
                                        AND v.val le 2045) = 0;
VINVTRANSCAP.fx(sys,comm,idlines,v)$(sysdist(sys,comm) and sameas(sys,"H2") AND sum(maplines(sys,comm,idlines,r,r1), 1) gt 0
                                        AND (sum((r,r1)$maplines(sys,comm,idlines,r,r1), lines_param(sys,comm,idlines,r,r1,"Commissioning"))/2 gt 0)
                                        AND (sum((r,r1)$maplines(sys,comm,idlines,r,r1), lines_param(sys,comm,idlines,r,r1,"Commissioning"))/2 gt v.val)) = 0;
                                        
*VTRANSCAP.fx(sys,comm,idlines,r,r1,t)$(sysdist(sys,comm) and sameas(sys,"H2") AND maplines(sys,comm,idlines,r,r1)
*                                        AND lines_param(sys,comm,idlines,r,r1,"Commissioning") eq 0 AND t.val le 2045) = 0;
*VTRANSCAP.fx(sys,comm,idlines,r,r1,t)$(sysdist(sys,comm) and sameas(sys,"H2") AND maplines(sys,comm,idlines,r,r1) 
*                                        AND (lines_param(sys,comm,idlines,r,r1,"Commissioning") gt 0)
*                                        AND (t.val lt lines_param(sys,comm,idlines,r,r1,"Commissioning"))) = 0;
$ENDIF.H2_included

                                             
$IFTHEN.CO2_included uelExist CO2
**Additional constraints for CO2
*Fix investments and flows when there is no demand
*VINVTRANSCAP.fx(sys,comm,idlines,v)$(sysdist(sys,comm) and sameas(sys,"CO2") AND sum(maplines(sys,comm,idlines,r,r1), 1) gt 0
*                                        AND v.val le 2035) = 0;
*VFLOW.fx(sys,comm,idlines,r,r1,h,t)$(sysdist(sys,comm) and sameas(sys,"CO2") AND maplines(sys,comm,idlines,r,r1)
*                                        AND t.val le 2035) = 0;

*Do not allow for slack demand
VFLOWCUT_D_SL.fx(sys,dist,r,h,t)$(sameAs(sys,"CO2")) =0;
$ENDIF.CO2_included

**Logic constraints
*the following bound should work normally, but it might happen that capacity factors is zero when downsampling for few days, so applying this bound might lead to an infeasibiltiy
*VINST_UNITS.fx(units,v,r,t)$(avail_plant(units,v,r,t) AND int(units) AND sum(h, capacity_factor(units,v,r,h)) eq 0) = 0;
VINST_UNITS.fx(units,v,r,t)$(avail_plant(units,v,r,t) AND sum(limit_fuel$input_units(units,v,limit_fuel), 1) gt 0 AND no_uc_units(units)
                            AND sum((t1,limit_fuel)$(input_units(units,v,limit_fuel)), max_resource(limit_fuel,r,t1)) eq 0) = 0; 
VINST_UNITS_UC.fx(units,v,r,t)$(avail_plant(units,v,r,t) AND sum(limit_fuel$input_units(units,v,limit_fuel), 1) gt 0 AND uc_units(units)
                            AND sum((t1,limit_fuel)$(input_units(units,v,limit_fuel)), max_resource(limit_fuel,r,t1)) eq 0) = 0;
*VINFLOW.fx(units,v,comm,r,h,t)$(input_units(units,v,comm) AND avail_plant(units,v,r,t) AND no_uc_units(units) AND VINST_UNITS.up(units,v,r,t) eq 0) = 0;
*VINFLOW.fx(units,v,comm,r,h,t)$(input_units(units,v,comm) AND avail_plant(units,v,r,t) AND uc_units(units) AND VINST_UNITS_UC.up(units,v,r,t) eq 0) = 0;
*VOUTFLOW.fx(units,v,comm,r,h,t)$(output_units(units,v,comm) AND avail_plant(units,v,r,t) AND no_uc_units(units) AND VINST_UNITS.up(units,v,r,t) eq 0) = 0;
*VOUTFLOW.fx(units,v,comm,r,h,t)$(output_units(units,v,comm) AND avail_plant(units,v,r,t) AND uc_units(units) AND VINST_UNITS_UC.up(units,v,r,t) eq 0) = 0;
*VLEVUNITS.fx(units,lvl,v,r,t)$(avail_plant(units,v,r,t) and no_uc_units(units) and sum(type$(unit_type(units,type) AND lvl_type(type)), 1) gt 0
*                            AND VINST_UNITS.up(units,v,r,t) eq 0) = 0;
*VANCIL.fx(ancillary_all,units,v,r,h,t)$(avail_plant(units,v,r,t) and unit2ancillary(units,ancillary_all) AND ancillary(ancillary_all)
*                            AND VINST_UNITS.up(units,v,r,t) eq 0) = 0;
$IFTHEN.CO2_NOTincluded not uelExist CO2
*VINST_UNITS.fx(units,v,r,t)$(avail_plant(units,v,r,t) AND no_uc_units(units) AND sameAs(units,"Und_st")) = 0; 
$ENDIF.CO2_NOTincluded


**Test
*VFLOW.lo("ELEC","ElecGrid","e0117FR10-FRB0","FRB0","FR10",h,t) = 1;
*VCOMM_UNITS_UC.lo(units,v,"BE10")$(sameAs(units,"CHP_CCGT_Gas") AND v.val eq 2025) = 1000;
*VOUTFLOW.lo(units,v,comm,r,h,t)$(avail_plant(units,v,r,t) AND output_units(units,v,comm) AND sameAs(r,"BE32") and sameAs(units,"Gas_CCGT") AND sameAs(comm,"ElecGasCCGT") AND v.val eq 2023) = 0.01;
*VOUTFLOW.lo(units,v,comm,r,h,t)$(avail_plant(units,v,r,t) AND output_units(units,v,comm) AND sameAs(r,"BE10") and sameAs(units,"CCS_Gas") AND sameAs(comm,"ElecCCSGas") AND v.val eq 2030) = 0.5;
*VOUTFLOW.lo(units,v,comm,r,h,t)$(avail_plant(units,v,r,t) AND output_units(units,v,comm) AND sameAs(r,"BE10") and sameAs(units,"H2_ElecAlk") AND v.val eq 2035) = 0.1;
*techdata_units(no_uc_units,v,r,'Capital')$(sameAs(no_uc_units,"Wind_On")) = 10 * techdata_units(no_uc_units,v,r,'Capital');
*techdata_units(no_uc_units,v,r,'Capital')$(sameAs(no_uc_units,"Wind_Off")) = 10 * techdata_units(no_uc_units,v,r,'Capital');
*techdata_units(no_uc_units,v,r,'Capital')$(sameAs(no_uc_units,"Sol_PV")) = 10 * techdata_units(no_uc_units,v,r,'Capital');
*techdata_units(no_uc_units,v,r,'Capital')$(sameAs(no_uc_units,"Sol_PV") AND rtoc(r,"DE")) = 3.9 * techdata_units(no_uc_units,v,r,'Capital');
*fuel_price("NatGas",n0r,t)$(t.val eq 2025) = 0.1*fuel_price("NatGas",n0r,t);
*pCO2Pol('CarbonPrice',n0r,t)$(t.val ge 2025) = 0.1*pCO2Pol('CarbonPrice',n0r,t);
*lvl_struct(r,type,lvl,"Price",v)$(lvl_type(type) AND v.val eq 2025) = 10;
*VINST_UNITS.fx("DH_Gas",v,r,t)$(avail_plant("DH_Gas",v,r,t) AND v.val eq 2025) = 0;
*VINST_UNITS.fx("Und_st",v,r,t)$(avail_plant("Und_st",v,r,t) AND sameAs(r,"BE10") AND v.val eq 2030) = 2;
*VCOMM_UNITS.lo(units,v,"ITC2")$(sameAs(units,"H2_ElecAlk") AND v.val eq 2035) = 1;
*VOUTFLOW.lo(units,v,comm,r,h,t)$(avail_plant(units,v,r,t) AND output_units(units,v,comm) AND sameAs(r,"ITC2") and sameAs(units,"H2_ElecAlk") AND v.val eq 2035) = 0.1;
*VOP_UNITS.lo(units,"2023","BE32",h,"2023")$(sameAs(units,"Gas_CCGT")) = 0.1;
*VANCILCUT_SL.fx(sys,dist,ancillary,r,h,t)$(sysnode(sys,dist) AND sameAs(sys,"Elec")) = 0;
*VOUTFLOW.lo(units,v,comm,r,h,t)$(avail_plant(units,v,r,t) AND output_units(units,v,comm) AND sameAs(r,"DK01") and sameAs(units,"CHP_Bio") AND o_sec(units,comm) AND v.val eq 2023) = 0.05;
*VFLOW.up("ELEC","ElecGrid","e0186NO06-NO07","NO06","NO07",h,t) = 0;
*VFLOW.up("ELEC","ElecGrid","e0186NO06-NO07","NO07","NO06",h,t) = 0;
*VOUTFLOW.lo(units,v,comm,r,h,t)$(avail_plant(units,v,r,t) AND output_units(units,v,comm) AND sameAs(r,"UKM6") and sameAs(units,"Bio_Plant") AND o_pri(units,comm) AND v.val eq 2023) = 0.7;
*VOUTFLOW.lo(units,v,comm,r,h,t)$(avail_plant(units,v,r,t) AND output_units(units,v,comm) AND sameAs(r,"DEC0") and sameAs(units,"DAC") AND o_pri(units,comm) AND v.val eq 2040) = 0.001;
*VOUTFLOW.lo(units,v,comm,r,h,t)$(avail_plant(units,v,r,t) AND output_units(units,v,comm) AND sameAs(r,"DEC0") and sameAs(units,"CCS_Solids") AND o_pri(units,comm) AND v.val eq 2040) = 0.001;
*Do not allow curtailmnete in certain plants
*MINHOURS_SL.fx(units,v,r,t)$(avail_plant(units,v,r,t) AND sameAs(units,"Bio_Plant") AND t.val eq 2023) = 0;

***-------------------------------------------------------------
*** Scale equations and Variables
***-------------------------------------------------------------
*One should modify the model so the absolute value of the constraint matrix coefficients are centered around one including the derivatives of any nonlinear
*terms (at the starting point). This involves manipulating variable and equation scaling. The target of this manipulation is after scaling when dividing
*the largest matrix coefficient by the smallest the ratio should be no more than 1000 to 10000 ie the coefficient would span from 0.01 to 100 or
*something like that. See https://www.gams.com/blog/2017/08/scaling/ for further details
*To identify the coefficients, run the model with option gamschk in file 00_Main
*The model won't find a solution but different reporting matrixes will be generated.
*Focus on D. Scaling - Maximum & Minimum Coefficients by Block
*To scale, use .scale in equations and variables. In equations it divides the coefficient, in variables it multiplies the coeff

*Switch on the scale option
GeoMEC.scaleopt = 1 ;

*Since a recurrent coefficient is the numer of hours per representative hour, calculate the average
n_avehours =8760 / card(h);

QEBAl.scale(sysnode(sys,dist),r,h,t) = n_avehours;
$IFTHEN.CO2_NOTincluded not uelExist CO2 
    QCO2_inflow.scale(r,h,t) = n_avehours;
$ENDIF.CO2_NOTincluded
QNBAl.scale(output_units(units,v,comm),r,h,t) $(avail_plant(units,v,r,t) and o_pri(units,comm) and not stor(units)) = n_avehours;
QNBAlsec.scale(output_units(units,v,comm),r,h,t) $(avail_plant(units,v,r,t) and o_sec(units,comm) and not ccs(units)) = n_avehours;
QNBALsec_CCS.scale(output_units(units,v,comm),r,h,t) $(avail_plant(units,v,r,t) and o_sec(units,comm) AND ccs(units)) = n_avehours/10;
QNBAlsto.scale(units,v,comm,r,h,t) $(avail_plant(units,v,r,t) and output_units(units,v,comm)
                                        and (stor(units) AND not (sameas(units, "Und_st")) AND not sameAs(units,"H2_tank"))) = n_avehours;
QNBAlsto_SEASON.scale(units,v,comm,r,t) $(avail_plant(units,v,r,t) AND sameAs(units,"H2_tank") and output_units(units,v,comm)) = n_avehours;
QFLOW.scale(sys,comm,idlines,h,t)$(comm_lines(sys,comm,idlines) and kactAC(idlines) and sameas(sys,"Elec") AND sum((r,r1), maplines(sys,comm,idlines,r,r1)))
    = n_avehours;
QFLOW2.scale(sys,comm,r,h,t)$(sysdist(sys,comm)) = n_avehours;
QFLOW4.scale(sys,comm,h,t)$(sysdist(sys,comm)) = n_avehours;
QFLOW5.scale(sys,comm,idlines,r,r1,h,t)$(maplines(sys,comm,idlines,r,r1) AND not(sameas(sys,"CO2"))) = n_avehours;
QFLOW_CO2.scale(sys,comm,idlines,r,r1,t)$(maplines(sys,comm,idlines,r,r1) AND sameas(sys,"CO2")) = n_avehours;
*QMAXIMPDEPENDENCY.scale(sysnode(sys,dist),n0r,t)$(maximpdem(sys,n0r) gt 0) = n_avehours;
QANCBAL.scale(sysnode(sys,dist),ancillary(ancillary_all),r,h,t) $(sameAs(sys,"Elec")) = n_avehours;
QANCILCAP.scale(units,v,ancillary(ancillary_all),r,h,t) $(avail_plant(units,v,r,t) AND unit2ancillary(units,ancillary_all)) = n_avehours;
QUNITMAX.scale(units,v,r,h,t) $(avail_plant(units,v,r,t) AND not(sameas(units, "Und_st") OR sameas(units, "DAC"))) = n_avehours;
QUNITMAXINTU.scale(units,v,r,h,t) $(avail_plant(units,v,r,t) and int(units)) = n_avehours;
QSTOMAX.scale(stor(units),v,r,h,t) $(avail_plant(units,v,r,t) AND stor(units) AND not(sameas(units, "Und_st")) AND not sameAs(units,"H2_tank"))= n_avehours;
QSTOMAX_SEASON.scale(stor(units),v,r,day,t) $(avail_plant(units,v,r,t) AND sameAs(units,"H2_tank")) = n_avehours;
QUNITMAX_ANNUALTECH.scale(units,v,r,t) $(avail_plant(units,v,r,t) AND (sameas(units, "Und_st") OR sameas(units, "DAC")))=
    n_avehours/10;
QUNITMIN.scale(uc_units,v,r,h,t) $avail_plant(uc_units,v,r,t) = n_avehours/10;
QMAXOPER.scale(units,v,r,t)$(avail_plant(units,v,r,t) and not int(units) and not stor(units) and not sameas(units, "DAC")) = n_avehours;
QMINOPER.scale(units,v,r,t)$(avail_plant(units,v,r,t) and not (int(units) AND not(unit_type(units,"Thermal"))) and not stor(units) AND MinEFLH(units,v,r,t) gt 0) = n_avehours/10;
QMAXRESOURCE.scale(limit_fuel,r,t) = n_avehours;
QMAXRESOURCE_PowSec.scale(limit_fuel,n0r,t)$(sameAs(limit_fuel,"Biomass")) = n_avehours;
QH2PRODMIN.scale(sysnode(sys,dist),r,t)$(minprod(sys,r) gt 0) = n_avehours;
QCO2EMISSION.scale(r,t) = n_avehours/10;
*QCO2EMISSION_PAY.scale(r,t) = n_avehours/100;
QCapitalCosts.scale(r,t) = 100;
QFixedOMCosts.scale(r,t) = 100;
QVariableNonFuelCosts.scale(r,t) = n_avehours;
QFuelCosts.scale(r,t) = 10;
QEmissionCosts.scale(r,t) = 100;
QTRANSCOSTS.scale(r,t) = 10;
QSLACKCOST.scale(r,t) = n_avehours;
QRENVALUE.scale(r,t) = n_avehours/100;

*Capital costs from DAC are in 1000* magnitude of other capital costs
*VINST_UNITS.scale("DAC",v,r,t) = 1/1000;
*VCO2_EMISSION.scale(r,t) = 100;
VFLOWCUT_S_SL.scale(sys,dist,r,h,t)$(sysnode(sys,dist)) = 1/100;
VFLOWCUT_S_SL.scale(sys,dist,r,h,t)$(sysnode(sys,dist)) = 1/100;
VRESOURCE_SL.scale(limit_fuel,r,t) = n_avehours;
 


* _________Model solve statement _______________________________________________
$if %MIPTYPE%=="0" geomec.optfile=1; geomec.holdfixed=1;
*$if %MIPTYPE%=="0" option LP=cplex; geomec.optfile=1; geomec.holdfixed=1;
$if %MIPTYPE%=="0" solve GeoMEC min VTCOST using lp;

$if %MIPTYPE%=="1" option MIP=xpress; geomec.optfile=1; geomec.holdfixed=1;
$if %MIPTYPE%=="1" solve GeoMEC min VTCOST using lp;

Rep_run("Status","Baseyear")=GeoMEC.modelstat;
