$title Geolocation Multi-Energy Carrier Model at NUTS2 Regional Level
$title GeoMEC ? 2025 by E3Modelling is licensed under GNU AGPL 3.0

$Title      Reporting Script for GAMS users
$ontext
This script accompanies the detailed output in IAMC format, which is done via
python routines; it is mainly for modellers and user that prefer GAMS
$offtext

Parameter   report2                                     auxiliary parameter for reporting in excel file
            report2_nuts0                                     auxiliary parameter for reporting in excel file
            report_input                                Parameter to report the input for every technology
            report_generation_mix
            report_capacity_inst                        auxiliary parameter for reporting capacity
            report_emi                                  auxiliary parameter for reporting emissions
            report_fuel_cons(nr,comm,t_all)              Report for fuel consumption
            report_trade(sys,comm,nr,nr,t_all)       Parameter to report the trade
            report_ancil                                Parameter to report the generation mix of each region
            report_costs

;

*Present value adjustment factor
parameter    adjfac;

*This factor corrects discounted annual flows represented only at five-year intervals.
*It is calculated as the ratio between the present-value factor for annual observations and that for five-year observations over the technology’s economic lifetime.
*$macro crf(r,n) (r*(1+r)**n)/((1+r)**n - 1) //Capital Recovery Factor
$macro npv_af(r,n) (((1+r)**n - 1)/(r*(1+r)**n))/(((1+((1+r)**5-1))**(n/5) - 1)/(((1+r)**5-1)*(1+((1+r)**5-1))**(n/5))) //NPV adjustment factor
*$macro npv_af(r,n) ((1+((1+r)^5-1))**(n/5)-1) //NPV adjustment factor
*((1+((1+r)^5-1))**(n/5) - 1)
*adjfac = npv_af(interest_rate,techdata_units("Wind_On","2023","ITH5",'Econ_lifetime'));
*adjfac = npv_af(0.08,15);

*$stop



$onmulti
Set h_all/all/;
$offmulti

Singleton set h_tot(h_all) /all/;

*Annual quantities
demtot(sys,dist,r,'all',t)$sysnode(sys,dist)=
         sum(h,fh(h)*demtot(sys,dist,r,h,t));
lostot(sys,dist,r,'all',t)$sysnode(sys,dist)=
         sum(h,fh(h)*lostot(sys,dist,r,h,t));         
VFLOWCUT_D_SL.L(sys,dist,r,'all',t)$sysnode(sys,dist)=
         sum(h,fh(h)*VFLOWCUT_D_SL.L(sys,dist,r,h,t));
VFLOWCUT_S_SL.L(sys,dist,r,'all',t)$sysnode(sys,dist)=
         sum(h,fh(h)*VFLOWCUT_S_SL.L(sys,dist,r,h,t));
VINFLOW.L(units,v,comm,r,'all',t)
         $(avail_plant(units,v,r,t) and input_units(units,v,comm))=
                                 sum(h,fh(h)*VINFLOW.L(units,v,comm,r,h,t));
VANCIL.L(ancillary_all,units,v,r,'all',t)
         $(avail_plant(units,v,r,t) AND unit2ancillary(units,ancillary_all))=
                                 sum(h,fh(h)*VANCIL.L(ancillary_all,units,v,r,h,t));
VANCILCUT_SL.L(sys,dist,ancillary(ancillary_all),r,'all',t)$(sameAs(sys,"Elec"))=
                                 sum(h,fh(h)*VANCILCUT_SL.L(sys,dist,ancillary_all,r,h,t));
VOUTFLOW.L(units,v,comm,r,'all',t)
         $(avail_plant(units,v,r,t) and output_units(units,v,comm))=
                                 sum(h,fh(h)*VOUTFLOW.L(units,v,comm,r,h,t));
VPLANT_CUT_SL.L(units,v,comm,r,'all',t)
         $(avail_plant(units,v,r,t) and output_units(units,v,comm))=
                                 sum(h,fh(h)*VPLANT_CUT_SL.L(units,v,comm,r,h,t));                                 

VNETIMPORTS.L(sys,comm,r,'all',t)$sysdist(sys,comm)=
         sum(h,fh(h)*  VNETIMPORTS.L(sys,comm,r,h,t));

VFLOW.L(sys,comm,idlines,r,r1,"all",t)$maplines(sys,comm,idlines,r,r1)=
 sum(h,fh(h)*VFLOW.L(sys,comm,idlines,r,r1,h,t));
 
instcap(units,v,r,t)$(uc_units(units)) = VINST_UNITS_UC.l(units,v,r,t) * techdata_units(units,v,r,"Size");
instcap(units,v,r,t)$(no_uc_units(units)) = VINST_UNITS.l(units,v,r,t);

netimports_exog(nr1,r,dist,'all',t)=
         sum(h,fh(h)*netimports_exog(nr1,r,dist,h,t));
         
price(sys,dist,r,h,t) = QEBAL.m(sys,dist,r,h,t);
price(sys,dist,r,"all",t)$(sum(h, demtot(sys,dist,r,h,t)) gt 0)
    = sum(h, fh(h) * price(sys,dist,r,h,t) *
          [demtot(sys,dist,r,h,t)+lostot(sys,dist,r,h,t)
          +
          sum(input_units(units,v,comm) $((dist_comm(dist,comm)=1)
                                              and avail_plant(units,v,r,t)),
                                                       VINFLOW.l(units,v,comm,r,h,t))
          ])
           / sum(h, fh(h) *
                [demtot(sys,dist,r,h,t)+lostot(sys,dist,r,h,t)
                +
                sum(input_units(units,v,comm) $((dist_comm(dist,comm)=1)
                                                    and avail_plant(units,v,r,t)),
                                                             VINFLOW.l(units,v,comm,r,h,t))
                ]);
         
*Emissions per technology
emissions_tech(units,v,r,t)$(avail_plant(units,v,r,t))
    = sum(comm$(input_units(units,v,comm)),
         sum(h, fh(h)* VINFLOW.l(units,v,comm,r,h,t)) *
               (emission_factor(units,v,r,comm,t) - techdata_units(units,v,r,"Sec2Prim")$ccs(units))
         );

***----------------------------------------------------------------------------------------------


*Report costs
report_costs("Prod",units,v,r,'Disc','CAPEX')
    = (VCOMM_UNITS_UC.l(units,v,r) * techdata_units(units,v,r,"Size") * techdata_units(units,v,r,"Capital"))$(uc_units(units))
    +
    (VCOMM_UNITS.l(units,v,r) * techdata_units(units,v,r,"Capital"))$no_uc_units(units)
    +
    sum(lvl, sum(type$(lvl_type(type) AND unit_type(units,type)), VCOMM_LEVUNITS.l(units,lvl,v,r) *
        techdata_units(units,v,r,"Capital")*(lvl_struct(r,type,lvl,"Price",v)-1)))
        ;
report_costs("Prod",units,v,r,t,'FixedOMCost')$surve_plant(units,v,r,t)
*    = (VINST_UNITS_UC.l(units,v,r,t) * techdata_units(units,v,r,"Size") * techdata_units(units,v,r,"FixedOMCost")
*    )$(uc_units(units))
*    +
*    ((VINST_UNITS.l(units,v,r,t) * techdata_units(units,v,r,'FixedOMCost')
*            )/(1+techdata_units(units,v,r,'Stocycle')$stor(units))
*            )$no_uc_units(units);
    = ((VINST_UNITS_UC.l(units,v,r,t) * surve_plant(units,v,r,t) * techdata_units(units,v,r,"Size")
             * techdata_units(units,v,r,"FixedOMCost")
         )/(1+techdata_units(units,v,r,'Stocycle')$stor(units))
         )$(uc_units(units))
    +
    ((VINST_UNITS.l(units,v,r,t) * surve_plant(units,v,r,t)
             * techdata_units(units,v,r,'FixedOMCost')
            )/(1+techdata_units(units,v,r,'Stocycle')$stor(units))
            )$no_uc_units(units)
            ;
     
report_costs("Prod",units,v,r,'Disc','FixedOMCost')
    = npv_af(interest_rate,techdata_units(units,v,r,'Econ_lifetime'))
        *sum(t$surve_plant(units,v,r,t), (1+interest_rate)**(-t.val + v.val) *
            report_costs("Prod",units,v,r,t,'FixedOMCost'));

report_costs("Prod",units,v,r,t,'VariableNonFuelCosts')$surve_plant(units,v,r,t)
*    = (VINST_UNITS_UC.l(units,v,r,t) * techdata_units(units,v,r,"Size") * techdata_units(units,v,r,"VariableNonFuelCost")
*    )$(uc_units(units))
*    +
*    ((VINST_UNITS.l(units,v,r,t) * techdata_units(units,v,r,'VariableNonFuelCost')
*            )/(1+techdata_units(units,v,r,'Stocycle')$stor(units))
*            )$no_uc_units(units);
    = sum(comm$(o_pri(units,comm)),
                               sum(h, fh(h)* VOUTFLOW.l(units,v,comm,r,h,t)) * techdata_units(units,v,r,"VariableNonFuelCost")
        )
    +
    sum(comm$(i_pri(units,comm) AND sameas(units,"Und_st")),
                               sum(h, fh(h)* VINFLOW.l(units,v,comm,r,h,t)) * techdata_units(units,v,r,"VariableNonFuelCost")
        );

report_costs("Prod",units,v,r,'Disc','VariableNonFuelCosts')
    = npv_af(interest_rate,techdata_units(units,v,r,'Econ_lifetime'))
        * sum(t$surve_plant(units,v,r,t), (1+interest_rate)**(-t.val + v.val) *report_costs("Prod",units,v,r,t,'VariableNonFuelCosts'));

report_costs("Prod",units,v,r,t,'FuelCosts')$surve_plant(units,v,r,t)
    = sum(prim$(input_units(units,v,prim)),
                               VINFLOW.l(units,v,prim,r,'all',t) * sum(n0r$rtoc(r,n0r),fuel_price(prim,n0r,t))
                    );
                    
report_costs("Prod",units,v,r,'Disc','FuelCosts')
    = npv_af(interest_rate,techdata_units(units,v,r,'Econ_lifetime'))
        *sum(t$surve_plant(units,v,r,t), (1+interest_rate)**(-t.val + v.val) *report_costs("Prod",units,v,r,t,'FuelCosts'));

report_costs("Prod",units,v,r,t,'EmissionCosts')$surve_plant(units,v,r,t)
    = sum((comm,h) $(input_units(units,v,comm)),
         fh(h)*   (
                           VINFLOW.l(units,v,comm,r,h,t) * emission_factor(units,v,r,comm,t)$(emission_factor(units,v,r,comm,t) gt 0)
                     ));
    
report_costs("Prod",units,v,r,'Disc','EmissionCosts')
    = npv_af(interest_rate,techdata_units(units,v,r,'Econ_lifetime'))
        *sum(t$surve_plant(units,v,r,t), (1+interest_rate)**(-t.val + v.val) * report_costs("Prod",units,v,r,t,'EmissionCosts'));

report_costs("Prod",units,v,r,t,'RenValue')$surve_plant(units,v,r,t)
    = sum(output_units(units,v,comm)$(o_pri(units,comm) ),
                               sum(n0r$rtoc(r,n0r), sum(h, fh(h)* VOUTFLOW.l(units,v,comm,r,h,t)) * renValue_e(n0r,t) )
        )$(int(units) AND not(unit_type(units,"Biomass")) AND elec_units(units))
    +
    sum(output_units(units,v,comm)$(o_pri(units,comm) ),
                               sum(n0r$rtoc(r,n0r), sum(h, fh(h)* VOUTFLOW.l(units,v,comm,r,h,t)) * renValue_ebio(n0r,t) )
        )$(unit_type(units,"Biomass") AND elec_units(units))
    +
    sum(output_units(units,v,comm)$(o_pri(units,comm) ),
                               sum(n0r$rtoc(r,n0r), sum(h, fh(h)* VOUTFLOW.l(units,v,comm,r,h,t)) * renValue_h(n0r,t) )
        )$(unit_type(units,"Renewables") AND DH(units))  ;

report_costs("Prod",units,v,r,'Disc','RenValue')
    = npv_af(interest_rate,techdata_units(units,v,r,'Econ_lifetime'))
        * sum(t$surve_plant(units,v,r,t), (1+interest_rate)**(-t.val + v.val) *report_costs("Prod",units,v,r,t,'RenValue'));


report_costs("Prod",units,v,r,t,'Gen Electricity')$surve_plant(units,v,r,t)
    = sum(comm$(output_units(units,v,comm) AND dist_comm("Elec_node",comm) eq -1), VOUTFLOW.l(units,v,comm,r,'all',t));

report_costs("Prod",units,v,r,'Disc','Gen Electricity')
    = npv_af(interest_rate,techdata_units(units,v,r,'Econ_lifetime'))
        *sum(t$surve_plant(units,v,r,t), (1+interest_rate)**(-t.val + v.val) *report_costs("Prod",units,v,r,t,'Gen Electricity'));
    
report_costs("Prod",units,v,r,t,'Gen Heat')$surve_plant(units,v,r,t)
    = sum(comm$(output_units(units,v,comm) AND dist_comm("Heat_node",comm) eq -1), VOUTFLOW.l(units,v,comm,r,'all',t));

report_costs("Prod",units,v,r,'Disc','Gen Heat')
    = npv_af(interest_rate,techdata_units(units,v,r,'Econ_lifetime'))
        *sum(t$surve_plant(units,v,r,t), (1+interest_rate)**(-t.val + v.val) *report_costs("Prod",units,v,r,t,'Gen Heat'));
   
report_costs("Prod",units,v,r,'Disc','LCOE')$(report_costs("Prod",units,v,r,'Disc','Gen Electricity') gt 0)
    = (report_costs("Prod",units,v,r,'Disc','CAPEX')
    + (report_costs("Prod",units,v,r,'Disc','FixedOMCost')
    + report_costs("Prod",units,v,r,'Disc','VariableNonFuelCosts') + report_costs("Prod",units,v,r,'Disc','FuelCosts')
    + report_costs("Prod",units,v,r,'Disc','EmissionCosts'))
    ) / report_costs("Prod",units,v,r,'Disc','Gen Electricity');

report_costs("Network",sys,v,r,'Disc','CAPEX')
    = sum(maplines(sys,comm,idlines,r,r1),
            VINVTRANSCAP.l(sys,comm,idlines,v)
            * lines_param(sys,comm,idlines,r,r1,"length") * tech_data_trans(sys,comm,v,idlines,r,r1,"Capital") ) / 2
    ;
    
report_costs("Network",sys,v,r,t,'FixedOMCost')$(sum(comm$surve_trans(sys,comm,v,t), 1) gt 0 )
    = sum(maplines(sys,comm,idlines,r,r1),
          VINVTRANSCAP.l(sys,comm,idlines,v) * surve_trans(sys,comm,v,t)
          * lines_param(sys,comm,idlines,r,r1,"length") * tech_data_trans(sys,comm,v,idlines,r,r1,"FixedOMCost")) / 2
    ;
    
report_costs("Network",sys,v,r,'Disc','FixedOMCost')
    = npv_af(interest_rate,tech_data_trans_all(sys,v,"Econ_lifetime"))
        *sum((comm,t)$surve_trans(sys,comm,v,t), (1+interest_rate)**(-t.val + v.val) *
            report_costs("Network",sys,v,r,t,'FixedOMCost'));
        
report_costs("Network",sys,"--",r,t,'VariableNonFuelCosts')
    = sum(maplines(sys,comm,idlines,r,r1), sum(h, 
        fh(h) * VFLOW.l(sys,comm,idlines,r,r1,h,t) * tech_data_trans(sys,comm,t,idlines,r,r1,"VariableNonFuelCost") ))
    ;
    
*report_costs("Network",sys,"--",r,'Disc','VariableNonFuelCosts')
*    = npv_af(interest_rate,tech_data_trans_all(sys,v,"Econ_lifetime"))
*        *sum((comm,t)$surve_trans(sys,comm,v,t), (1+interest_rate)**(-t.val + v.val) *
*            report_costs("Network",sys,"--",r,t,'VariableNonFuelCosts'));

**-------------------------------------------------------------------------------------------------

* Report to check that supply and demand are matching __________________________
report2('Final Demand',sys,dist,r,h_all,'GWh',t)$sysnode(sys,dist)=demtot(sys,dist,r,h_all,t);
report2('T&D Losses',sys,dist,r,h_all,'GWh',t)$sysnode(sys,dist)=lostot(sys,dist,r,h_all,t);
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
report2('H2-Ind',sys,dist,r,h_all,'GWh',t)$(sysnode(sys,dist) AND sameAs(sys,"H2") AND sum(demnode(dist,comm), input_dem(comm,r,t)) gt 0)=
         demtot(sys,dist,r,h_all,t) * input_dem("IndH2",r,t)
            / sum(demnode(dist,comm), input_dem(comm,r,t));
report2('H2-Trans',sys,dist,r,h_all,'GWh',t)$(sysnode(sys,dist) AND sameAs(sys,"H2") AND sum(demnode(dist,comm), input_dem(comm,r,t)) gt 0)=
         demtot(sys,dist,r,h_all,t) * input_dem("TransH2",r,t)
            / sum(demnode(dist,comm), input_dem(comm,r,t));
report2('PowSec-cons',sys,dist,r,h_all,'GWh',t)$(sysnode(sys,dist) AND sameAs(sys,"H2"))=
         sum(input_units(units,v,comm) $((dist_comm(dist,comm)=1) AND not(stor(units))
                                        and avail_plant(units,v,r,t)),
                                                 VINFLOW.L(units,v,comm,r,h_all,t));
report2('Total Demand',sys,dist,r,h_all,'GWh',t)$sysnode(sys,dist)=
         report2('Final Demand',sys,dist,r,h_all,'GWh',t)+
         report2('T&D Losses',sys,dist,r,h_all,'GWh',t)+
         report2('Inflows',sys,dist,r,h_all,'GWh',t);
report2('Total Supply',sys,dist,r,h_all,'GWh',t)$sysnode(sys,dist)= eps;
report2('NetImports',sys,dist,r,h_all,'GWh',t)$sysnode(sys,dist)=
         sum(comm $sysdist(sys,comm), VNETIMPORTS.L(sys,comm,r,h_all,t))
         + sum(nr1,netimports_exog(nr1,r,dist,h_all,t));
report2('NetImports abroad',sys,dist,r,h_all,'GWh',t)$sysnode(sys,dist)=         
         + sum(nr1,netimports_exog(nr1,r,dist,h_all,t));
report2('NetImports model regions',sys,dist,r,h_all,'GWh',t)$sysnode(sys,dist)=
         sum(comm $sysdist(sys,comm), VNETIMPORTS.L(sys,comm,r,h_all,t));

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
report2("RES share",sys,dist,r,h_all,'--',t)$(sysnode(sys,dist) AND (sameAs(sys,"ELEC") OR sameAs(sys,"Heat"))
                                                AND report2('Total Demand',sys,dist,r,h_all,'GWh',t) gt 0)
            =
            Sum((units,v,comm) $(avail_plant(units,v,r,t) and (dist_comm(dist,comm)=-1)
                 and output_units(units,v,comm) and unit_type(units,"Renewables")),
                                                 VOUTFLOW.L(units,v,comm,r,h_all,t)
             ) /
             report2('Total Demand',sys,dist,r,h_all,'GWh',t)
;
report2("Price",sys,dist,r,h_all,'EUR/MWh',t)$(sysnode(sys,dist))
            = 1000* price(sys,dist,r,h_all,t);            


*Report2 per country
report2_nuts0(type,sys,dist,n0r,h_all,'GWh',t)$sysnode(sys,dist)
    =sum(r$rtocall(r,n0r), report2(type,sys,dist,r,h_all,'GWh',t));
report2_nuts0('Final Demand',sys,dist,n0r,h_all,'GWh',t)$sysnode(sys,dist)
    =sum(r$rtocall(r,n0r), report2('Final Demand',sys,dist,r,h_all,'GWh',t));
report2_nuts0('T&D Losses',sys,dist,n0r,h_all,'GWh',t)$sysnode(sys,dist)
    =sum(r$rtocall(r,n0r), report2('T&D Losses',sys,dist,r,h_all,'GWh',t));
report2_nuts0('Inflows',sys,dist,n0r,h_all,'GWh',t)$sysnode(sys,dist)
    =sum(r$rtocall(r,n0r), report2('Inflows',sys,dist,r,h_all,'GWh',t));
report2_nuts0('Inflows-PtoX',sys,dist,n0r,h_all,'GWh',t)$sysnode(sys,dist)
    =sum(r$rtocall(r,n0r), report2('Inflows-PtoX',sys,dist,r,h_all,'GWh',t));
report2_nuts0('Inflows-Storage',sys,dist,n0r,h_all,'GWh',t)$sysnode(sys,dist)
    =sum(r$rtocall(r,n0r), report2('Inflows-Storage',sys,dist,r,h_all,'GWh',t));
report2_nuts0('H2-Trans',sys,dist,n0r,h_all,'GWh',t)$(sysnode(sys,dist) AND sameAs(sys,"H2"))
    =sum(r$rtocall(r,n0r), report2('H2-Trans',sys,dist,r,h_all,'GWh',t));
report2_nuts0('H2-Ind',sys,dist,n0r,h_all,'GWh',t)$(sysnode(sys,dist) AND sameAs(sys,"H2"))
    =sum(r$rtocall(r,n0r), report2('H2-Ind',sys,dist,r,h_all,'GWh',t));
report2_nuts0('PowSec-cons',sys,dist,n0r,h_all,'GWh',t)$(sysnode(sys,dist) AND sameAs(sys,"H2"))
    =sum(r$rtocall(r,n0r), report2('PowSec-cons',sys,dist,r,h_all,'GWh',t));
report2_nuts0('Total Demand',sys,dist,n0r,h_all,'GWh',t)$sysnode(sys,dist)
    =sum(r$rtocall(r,n0r), report2('Total Demand',sys,dist,r,h_all,'GWh',t));
report2_nuts0('NetImports',sys,dist,n0r,h_all,'GWh',t)$sysnode(sys,dist)
    =sum(r$rtocall(r,n0r), report2('NetImports',sys,dist,r,h_all,'GWh',t));
report2_nuts0('NetImports model regions',sys,dist,n0r,h_all,'GWh',t)$sysnode(sys,dist)
    =sum(r$rtocall(r,n0r), report2('NetImports model regions',sys,dist,r,h_all,'GWh',t));
report2_nuts0('NetImports abroad',sys,dist,n0r,h_all,'GWh',t)$sysnode(sys,dist)
    =sum(r$rtocall(r,n0r), report2('NetImports abroad',sys,dist,r,h_all,'GWh',t));
report2_nuts0('Outflows',sys,dist,n0r,h_all,'GWh',t)$sysnode(sys,dist)
    =sum(r$rtocall(r,n0r), report2('Outflows',sys,dist,r,h_all,'GWh',t));
report2_nuts0('Outflows-Storage',sys,dist,n0r,h_all,'GWh',t)$sysnode(sys,dist)
    =sum(r$rtocall(r,n0r), report2('Outflows-Storage',sys,dist,r,h_all,'GWh',t));
report2_nuts0('FlowCut-D',sys,dist,n0r,h_all,'GWh',t)$sysnode(sys,dist)
    =sum(r$rtocall(r,n0r), report2('FlowCut-D',sys,dist,r,h_all,'GWh',t));
report2_nuts0('FlowCut-S',sys,dist,n0r,h_all,'GWh',t)$sysnode(sys,dist)
    =sum(r$rtocall(r,n0r), report2('FlowCut-S',sys,dist,r,h_all,'GWh',t));
report2_nuts0('Total Supply',sys,dist,n0r,h_all,'GWh',t)$sysnode(sys,dist)
    =sum(r$rtocall(r,n0r), report2('Total Supply',sys,dist,r,h_all,'GWh',t));
report2_nuts0("RES share",sys,dist,n0r,h_all,'--',t)$(sysnode(sys,dist) AND (sameAs(sys,"ELEC") OR sameAs(sys,"Heat"))
                                                AND report2_nuts0('Total Demand',sys,dist,n0r,h_all,'GWh',t) gt 0)
            =
            sum(r$rtocall(r,n0r), Sum((units,v,comm) $(avail_plant(units,v,r,t) and (dist_comm(dist,comm)=-1)
                 and output_units(units,v,comm) and unit_type(units,"Renewables")),
                                                 VOUTFLOW.L(units,v,comm,r,h_all,t)
             )) /
             report2_nuts0('Total Demand',sys,dist,n0r,h_all,'GWh',t);
report2_nuts0("Price",sys,dist,n0r,h_all,'EUR/MWh',t)$(sysnode(sys,dist) AND sum(r$rtocall(r,n0r), report2('Total Demand',sys,dist,r,h_all,'GWh',t)))
            = 1000*sum(r$rtocall(r,n0r), price(sys,dist,r,h_all,t) * report2('Total Demand',sys,dist,r,h_all,'GWh',t))
                / sum(r$rtocall(r,n0r), report2('Total Demand',sys,dist,r,h_all,'GWh',t));
    
report2_nuts0('Imp dependency',sys,dist,n0r,h_all,'--',t)$(sysnode(sys,dist) AND report2_nuts0('Total Demand',sys,dist,n0r,h_all,'GWh',t))            
    = report2_nuts0('NetImports',sys,dist,n0r,h_all,'GWh',t) / report2_nuts0('Total Demand',sys,dist,n0r,h_all,'GWh',t);


* Annual input  ______________________________________________________________________
report_input('All',units,comm,r,h_all,'GWh',t)$(not(sameAs(units,"Und_st"))) 
         = Sum(v $(avail_plant(units,v,r,t) and input_units(units,v,comm) ),
                                                 VINFLOW.L(units,v,comm,r,h_all,t)
             )
;
report_input('Type',type,comm,r,h_all,'GWh',t)$(not(sameAs(type,"CO2_underground")))
         = Sum((units,v) $(avail_plant(units,v,r,t) and input_units(units,v,comm) and unit_type(units,type)),
                 VINFLOW.L(units,v,comm,r,h_all,t)
             )
;
report_input('All',units,comm,n0r,h_all,'GWh',t)$(not(sameAs(units,"Und_st"))) 
         = sum(r$rtocall(r,n0r),
                report_input('All',units,comm,r,h_all,'GWh',t)
             )
;
report_input('Type',type,comm,n0r,h_all,'GWh',t)$(not(sameAs(type,"CO2_underground"))) 
         = sum(r$rtocall(r,n0r),
                report_input('Type',type,comm,r,h_all,'GWh',t)
             )
;

* Annual generation mix  ______________________________________________________________________
report_generation_mix(dist,type,r,t) =
         Sum((units,v,comm) $(avail_plant(units,v,r,t) and (dist_comm(dist,comm)=-1)
                 and output_units(units,v,comm) and unit_type(units,type)),
                                                 VOUTFLOW.L(units,v,comm,r,h_tot,t)
             )
;
report_generation_mix(dist,units,r,t) =
         Sum((v,comm) $(avail_plant(units,v,r,t) and (dist_comm(dist,comm)=-1)
                 and output_units(units,v,comm)),
                            VOUTFLOW.L(units,v,comm,r,h_tot,t)
             )
;
report_generation_mix(dist,type,n0r,t) =
 sum(r$rtocall(r,n0r), report_generation_mix(dist,type,r,t));
report_generation_mix(dist,units,n0r,t) =
 sum(r$rtocall(r,n0r), report_generation_mix(dist,units,r,t));
*Need to recalculate because there are already some categories (e.g., Reneewables) aggregating some technolgoies, so there might be double counting
*report_generation_mix(dist,"Total",nr,t) = sum(type,report_generation_mix(dist,type,nr,t));


* Installed capacity report ______________________________________________________________________________________
report_capacity_inst('All','GW',units,r,t) =
         sum(v $avail_plant(units,v,r,t),
                  VINST_UNITS.L(units,v,r,t)$no_uc_units(units)
                 +VINST_UNITS_UC.L(units,v,r,t) * techdata_units(units,v,r,"Size")$uc_units(units)) ;
report_capacity_inst(dist,'GW',type,r,t) =
         sum((units,v) $(avail_plant(units,v,r,t) and unit_type(units,type) and sum(comm$(dist_comm(dist,comm)=-1), output_units(units,v,comm))),
                 VINST_UNITS.L(units,v,r,t)$no_uc_units(units)
                 +
                 (VINST_UNITS_UC.L(units,v,r,t) * techdata_units(units,v,r,"Size")
                    * (1$(not(CHP(units) AND sameAS(dist,"Heat_node"))) + techdata_units(units,v,r,"Sec2Prim")$(CHP(units) AND sameAS(dist,"Heat_node"))) )$uc_units(units)
                    ) ;
report_capacity_inst('All','GW',units,n0r,t)=
         sum(r$rtocall(r,n0r),report_capacity_inst('All','GW',units,r,t));
report_capacity_inst(dist,'GW',type,n0r,t)$(not(sameAs(dist,"CO2_node")))=
         sum(r$rtocall(r,n0r),report_capacity_inst(dist,'GW',type,r,t));
         
* EFLH report ______________________________________________________________________________________
report_capacity_inst(dist,'Hours',type,nr,t)$(report_capacity_inst(dist,'GW',type,nr,t) AND not(sameAs(dist,"CO2_node")))=
     (report_generation_mix(dist,type,nr,t)/
    report_capacity_inst(dist,'GW',type,nr,t));
report_capacity_inst('All','Hours',units,nr,t)$(report_capacity_inst('All','GW',units,nr,t) AND not(sameAs(units,"Und_st")))=
    Sum((v,comm) $(avail_plant(units,v,nr,t)
                 and output_units(units,v,comm) AND o_pri(units,comm)),
                        VOUTFLOW.L(units,v,comm,nr,h_tot,t)
             ) /
    report_capacity_inst('All','GW',units,nr,t);
    
*Emissions report
report_emi('All','MtCO2','All',r,t) = VCO2_EMISSION.l(r,t);
report_emi('All','MtCO2','All',n0r,t) = sum(r$rtocall(r,n0r),VCO2_EMISSION.l(r,t));
report_emi('All','MtCO2',units,r,t) =
    sum((v,comm,h) $(avail_plant(units,v,r,t) and input_units(units,v,comm)),
         fh(h)*   (
                           VINFLOW.l(units,v,comm,r,h,t) * emission_factor(units,v,r,comm,t)$(emission_factor(units,v,r,comm,t) gt 0)
                     ))
    -
    sum((v,comm,h) $(avail_plant(units,v,r,t) and output_units(units,v,comm) AND ((o_sec(units,comm) and ccs(units)) OR sameAs(units,"DAC"))),
         fh(h)*  (
                          VOUTFLOW.l(units,v,comm,r,h,t)

                     ));
report_emi('All','MtCO2',units,n0r,t) = sum(r$rtocall(r,n0r),report_emi('All','MtCO2',units,r,t));


***--------------------------------

report_generation_mix(dist,type,n0r,t) =
 sum(r$rtocall(r,n0r), report_generation_mix(dist,type,r,t));
*Need to recalculate because there are already some categories (e.g., Reneewables) aggregating some technolgoies, so there might be double counting
*report_generation_mix(dist,"Total",nr,t) = sum(type,report_generation_mix(dist,type,nr,t));


* Report the annual fuel consumption  _______________________________________________________________________________
report_fuel_cons(r,fuel(comm),t) = sum((units,v) $(avail_plant(units,v,r,t)
                                    and input_units(units,v,comm)),
                                         VINFLOW.L(units,v,comm,r,h_tot,t));
report_fuel_cons(n0r,fuel(comm),t) =
 sum(r$rtocall(r,n0r), report_fuel_cons(r,comm,t));
* Trade flows report _________________________________________________________________________________________________
*$ontext
*Region to region
report_trade(sys,comm,r,r1,t) = sum(maplines(sys,comm,idlines,r,r1), VFLOW.L(sys,comm,idlines,r,r1,"all",t));
*Country to country
report_trade(sys,comm,n0r,n0r1,t) = sum(maplines(sys,comm,idlines,r,r1)$(rtocall(r,n0r) AND rtocall(r1,n0r1)),
                                        VFLOW.L(sys,comm,idlines,r,r1,"all",t));




*$offtext

* Ancillary report ________________ _______________________________________________________________________
report_ancil(ancillary,units,r,t)$unit2ancillary(units,ancillary)     =
    Sum(v $avail_plant(units,v,r,t), sum(h, fh(h) * VANCIL.l(ancillary,units,v,r,h,t) )) ;
    
report_ancil(ancillary_all,"Demand",r,t)$(ancillary(ancillary_all))     =
    sum(h, fh(h)*anc_coeff(ancillary_all,t)*
    [demtot("Elec","Elec_node",r,h,t)
    +
    sum(output_units(units,v,comm) $((dist_comm("Elec_node",comm)=1)
                                        and avail_plant(units,v,r,t)),
                                                 VINFLOW.l(units,v,comm,r,h,t))
   +
   Sum(output_units(units,v,comm)$(sameas(units,'Wind_On') or sameas(units,'Wind_Off') OR sameas(units,'Sol_PV')),
        VOUTFLOW.l(units,v,comm,r,h,t)*anc_coeff_RES(units,t) )$(sameas(ancillary_all,"aFRRup") or sameas(ancillary_all,"aFRRdn"))

    ]);
    
***-------------------------------------------------------------------------
Parameters
o_maxlevelRES

;


**Checks
*o_maxlevelRES(units,lvl,v,r,t)$ =smax(lvl, ord(lvl)$(VLEVUNITS.l(units,lvl,v,r,t) gt 0));



***-------------------------------------------------------------------------
* Saves the results________________________________________________________
execute 'if not exist "%outputgdx%" mkdir "%outputgdx%"';
execute_unload 'out_gdx\GeoMEC_NS_%SCENARIO%_%NDAY%.gdx';





