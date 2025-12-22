$title Geolocation Multi-Energy Carrier Model at NUTS2 Regional Level
$title GeoMEC © 2025 by E3Modelling is licensed under GNU AGPL 3.0

$Title      Reporting Script for GAMS users
$ontext
This script accompanies the detailed output in IAMC format, which is done via
python routines; it is mainly for modellers and user that prefer GAMS
$offtext

Parameter   report2                                     auxiliary parameter for reporting in excel file
            report_per_region(*,r,t_all)                Report of the annual demand per region and per system
            report_generation_mix                       Parameter to report the generation mix of each region
            report_capacity_inst                        auxiliary parameter for reporting capacity
            report_fuel_cons(r,comm,t_all)              Report for fuel consumption
            report_trade(sys,comm,link,r,r,t_all)       Parameter to report the trade
            report_ancil                                Parameter to report the generation mix of each region

;
$onmulti
Set h_all/all/;
$offmulti

Singleton set h_tot(h_all) /all/;

*Annual quantities
demtot(sys,dist,r,'all',t)$sysnode(sys,dist)=
         sum(h,fh(h)*demtot(sys,dist,r,h,t));
VFLOWCUT_D_SL.L(sys,dist,r,'all',t)$sysnode(sys,dist)=
         sum(h,fh(h)*VFLOWCUT_D_SL.L(sys,dist,r,h,t));
VFLOWCUT_S_SL.L(sys,dist,r,'all',t)$sysnode(sys,dist)=
         sum(h,fh(h)*VFLOWCUT_S_SL.L(sys,dist,r,h,t));
VINFLOW.L(units,v,comm,r,'all',t)
         $(avail_plant(units,v,r,t) and input_units(units,v,comm))=
                                 sum(h,fh(h)*VINFLOW.L(units,v,comm,r,h,t));
VOUTFLOW.L(units,v,comm,r,'all',t)
         $(avail_plant(units,v,r,t) and output_units(units,v,comm))=
                                 sum(h,fh(h)*VOUTFLOW.L(units,v,comm,r,h,t));

VSTOR.L(units,v,comm,r,'all',t)
          $(avail_plant(units,v,r,t) and input_units(units,v,comm))=
                                 sum(h,fh(h)*VSTOR.L(units,v,comm,r,h,t));
VNETIMPORTS.L(sys,comm,r,'all',t)$sysdist(sys,comm)=
         sum(h,fh(h)*  VNETIMPORTS.L(sys,comm,r,h,t));

netimports_x(nr1,r,dist,'all',t)=
         sum(h,fh(h)*netimports_x(nr1,r,dist,h,t));

* Report to check that supply and demand are matching __________________________
report2('Final Demand',sys,dist,r,h_all,'GWh',t)$sysnode(sys,dist)=demtot(sys,dist,r,h_all,t);
report2('Inflows',sys,dist,r,h_all,'GWh',t)$sysnode(sys,dist)=
         sum(input_units(units,v,comm) $((dist_comm(dist,comm)=1)
                                        and avail_plant(units,v,r,t)),
                                                 VINFLOW.L(units,v,comm,r,h_all,t));
report2('Inflows-PtoX',sys,dist,r,h_all,'GWh',t)$sysnode(sys,dist)=
         sum(input_units(units,v,comm) $((dist_comm(dist,comm)=1) and PtoX(units)
                                        and avail_plant(units,v,r,t)),
                                                 VINFLOW.L(units,v,comm,r,h_all,t));
report2('Inflows-Storage',sys,dist,r,h_all,'GWh',t)$sysnode(sys,dist)=
         sum(input_units(units,v,comm) $((dist_comm(dist,comm)=1) and stor(units)
                                        and avail_plant(units,v,r,t)),
                                                 VINFLOW.L(units,v,comm,r,h_all,t));
report2('Total Demand',sys,dist,r,h_all,'GWh',t)$sysnode(sys,dist)=
         report2('Final Demand',sys,dist,r,h_all,'GWh',t)+
         report2('Inflows',sys,dist,r,h_all,'GWh',t);
report2('Total Supply',sys,dist,r,h_all,'GWh',t)$sysnode(sys,dist)= eps;
report2('NetImports',sys,dist,r,h_all,'GWh',t)$sysnode(sys,dist)=
         sum(comm $sysdist(sys,comm), VNETIMPORTS.L(sys,comm,r,h_all,t))
         + sum(nr1,netimports_x(nr1,r,dist,h_all,t));

report2('Outflows',sys,dist,r,h_all,'GWh',t)$sysnode(sys,dist)=
        sum(output_units(units,v,comm) $((dist_comm(dist,comm)=-1)
                                        and avail_plant(units,v,r,t)),
                                                 VOUTFLOW.L(units,v,comm,r,h_all,t));
report2('Outflows-Storage',sys,dist,r,h_all,'GWh',t)$sysnode(sys,dist)=
        sum(output_units(units,v,comm) $((dist_comm(dist,comm)=-1) and stor(units)
                                        and avail_plant(units,v,r,t)),
                                                 VOUTFLOW.L(units,v,comm,r,h_all,t));
report2('FlowCut-D',sys,dist,r,h_all,'GWh',t)$sysnode(sys,dist)=
        VFLOWCUT_D_SL.L(sys,dist,r,h_all,t)+eps;
report2('FlowCut-S',sys,dist,r,h_all,'GWh',t)$sysnode(sys,dist)=
        VFLOWCUT_S_SL.L(sys,dist,r,h_all,t)+eps;
report2('Total Supply',sys,dist,r,h_all,'GWh',t)$sysnode(sys,dist)=
         report2('NetImports',sys,dist,r,h_all,'GWh',t)+
         report2('Outflows',sys,dist,r,h_all,'GWh',t);

report2(type,sys,dist,r,h_all,'GWh',t)$sysnode(sys,dist)=
            Sum((units,v,comm) $(avail_plant(units,v,r,t) and (dist_comm(dist,comm)=-1)
                 and output_units(units,v,comm) and unit_type(units,type)),
                                                 VOUTFLOW.L(units,v,comm,r,h_all,t)
             )
;

* Report to see the annual generation mix  ______________________________________________________________________
report_generation_mix(dist,type,r,t) =
         Sum((units,v,comm) $(avail_plant(units,v,r,t) and (dist_comm(dist,comm)=-1)
                 and output_units(units,v,comm) and unit_type(units,type)),
                                                 VOUTFLOW.L(units,v,comm,r,h_tot,t)
             )
;
report_generation_mix(dist,type,n0,t) =
 sum(r$rtoc(r,n0), report_generation_mix(dist,type,r,t));

* Installed capacity report ______________________________________________________________________________________
report_capacity_inst('All','GW',units,r,t)=
         sum(v $avail_plant(units,v,r,t),
                  VINST_UNITS.L(units,v,r,t)$no_uc_units(units)
                 +VINST_UNITS_UC.L(units,v,r,t) * techdata_units(units,v,"Size")$uc_units(units)) ;
report_capacity_inst('Type','GW',type,r,t)=
         sum((units,v) $(avail_plant(units,v,r,t) and unit_type(units,type)),
                  VINST_UNITS.L(units,v,r,t)$no_uc_units(units)
                 +VINST_UNITS_UC.L(units,v,r,t) * techdata_units(units,v,"Size")$uc_units(units)) ;
report_capacity_inst('All','GW',units,n0,t)=
         sum(r$rtoc(r,n0),report_capacity_inst('All','GW',units,r,t));
report_capacity_inst('Type','GW',type,n0,t)=
         sum(r$rtoc(r,n0),report_capacity_inst('Type','GW',type,r,t));

* Report the annual fuel consumption  _______________________________________________________________________________
report_fuel_cons(r,fuel(comm),t) = sum((units,v) $(avail_plant(units,v,r,t)
                                    and input_units(units,v,comm)),
                                         VINFLOW.L(units,v,comm,r,h_tot,t));

* Trade flows report _________________________________________________________________________________________________
report_trade(sys,comm,linkcy(link,r1,r),t) =

    sum(h $grid(sys,comm,linkcy),
                VTRADEFLOW.L(sys,comm,link,r1,r,h,t) * fh(h)
                )
;

* Ancillary report ________________ _______________________________________________________________________
report_ancil(ancillary_all,units,r,t)     =
    sum(v $(v.val le t.val), sum(h, fh(h) * VANCIL.l(ancillary_all,units,v,r,h,t) )) ;


* Saves the results________________________________________________________
execute 'if not exist "%outputgdx%" mkdir "%outputgdx%"';
execute_unload '%outputgdx%%SCENARIO%.gdx';





