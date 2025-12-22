$title Geolocation Multi-Energy Carrier Model at NUTS2 Regional Level
$title GeoMEC © 2025 by E3Modelling is licensed under GNU AGPL 3.0

$title Parameter Assignment Script

$onText
This script assigns the input data to the required parameters, and creates
the dynamic sets used to control the behaviour of the equations
$offtext

* _______________________________ Dynamic Sets Definition ______________________
*Running regions
Loop(nr1$n0(nr1), rtocall(nr,nr1)$(sameas(nr,nr1) or sum(r$sameas(r,nr),rtoc(r,nr))
         or rtoc(nr,nr1))=yes;);
*Existence of an unit of vintage v in the year t
avail_plant(units,v,r,t) $((t.val>=v.val)
                        and  (t.val<=(techdata_units(units,v,"Decommissioning")))
                        and (t.val ge yearbasis)
                        and utor(units,r))=YES;
*technical survival of a plant in a year [0 or 1]
surv_plant(units,v,t) $(t.val>=v.val
                        and (t.val<=techdata_units(units,v,"Decommissioning"))
                        and (t.val ge yearbasis)) = 1
;

*Economical survival of a plant in a year [0 or 1]
surve_plant(units,v,t) $((t.val>= v.val)
                        and (t.val<(v.val+techdata_units(units,v,'Econ_lifetime')))
*                        and techdata_units(plant,"dummy","commissioning")??
                        and (t.val ge yearbasis))= 1
;

*Annual equivalent of a unit of investment using a WACC rate [%]
annuity_factor(units,v,t) $((t.val>=v.val) and surve_plant(units,v,t)) =
    (interest_rate*(1+interest_rate)**techdata_units(units,v,'Econ_lifetime'))/
    ((1+interest_rate)**techdata_units(units,v,'Econ_lifetime')-1)
;

*Mapping to add connections in both directions
topo(r,r1) = YES $(topo(r,r1) or topo(r1,r));
rtoc(nr,nr1)$(not r(nr))=no;
*Assignment of the different type of units______________________________________
stor(units) $(sum((r,v),techdata_units(units,v,'STOR'))>=1) = YES ;
elec_units(units) $(sum((r,v),techdata_units(units,v,'ELEC'))>=1) = YES ;
DH(units) $(sum((r,v),techdata_units(units,v,'DH'))>=1) = YES ;
CHP(units) $(sum((r,v),techdata_units(units,v,'CHP'))>=1) = YES ;
CCS(units) $(sum((r,v),techdata_units(units,v,'CCS'))>=1) = YES ;
PtoX(units) $(sum((r,v),techdata_units(units,v,'PtoX'))>=1) = YES ;
trafo(units)  $(sum((r,v),techdata_units(units,v,'Trafo'))>=1) = YES ;
int(units)  $(sum((r,v),techdata_units(units,v,'int'))>=1) = YES ;
uc_units(units) $(sum((r,v),techdata_units(units,v,'UC'))>=1) = YES ;
no_uc_units(units) $(not uc_units(units)) = YES;
ancil_units(units) $(sum((r,v),techdata_units(units,v,'ANCIL'))>=1) = YES ;
input_units(units,v,comm) $(utov(units,v) and RES(units,comm)=-1) = YES;
output_units(units,v,comm) $(utov(units,v) and RES(units,comm)=1) = YES;
dem_map(sys,dist,comm,dem_sec) $(dtocom(sys,comm) and demnode(dist,comm)
                               and sectodem(comm,dem_sec)) = YES;
comm_link(sys,comm,link) $(sysdist(sys,comm) and syslink(link,sys)) = YES;
grid(sys,comm,link,r,r1) $(comm_link(sys,comm,link) and linkcy(link,r,r1)
                               and not sameas(r,r1)) = YES;
generation(sys,dist,units,v,comm) $(output_units(units,v,comm)
                                    and not stor(units)
                                    and dist_comm(dist,comm)=-1
                                    and sysnode(sys,dist)) = YES;
elec_output(units,v,comm) $(output_units(units,v,comm)
         and dist_comm("Elec_node",comm)=-1)=YES;
heat_output(units,v,comm) $(output_units(units,v,comm)
         and dist_comm("Heat_node",comm)=-1)=YES;
*Plants parameters__________________________________________________________________
emission_factor(units,v,prim,t) $input_units(units,v,prim) =
         techdata_units(units,v,'Emission_Factor')
;
*Percentage of the potential of a resource reserved for non energy uses_________
resource_non_energy('Biomass') = 0.2;

*Base capacity______________________________________________________________________
base_capacity(uc_units,v) $((v.val <= yearbasis)
                            and techdata_units(uc_units,v,'Size')) = 1
;
base_cap_res(no_uc_units,v,r) $(v.val <= yearbasis
                                and (res_base_nat(no_uc_units,v)>0)) = res_base_raw(no_uc_units,v,r)
                                                                            / sum((v1,r1), res_base_raw(no_uc_units,v1,r1))
                                                                                * res_base_nat(no_uc_units,v)
;
base_cap_res(no_uc_units,v,r) $(v.val <= yearbasis
                                and (res_base_nat(no_uc_units,v)=0)) = res_base_raw(no_uc_units,v,r)
;

split_potential(no_uc_units,r) $ sum(v $base_cap_res(no_uc_units,v,r), 1)
                                        = sum(v, base_cap_res(no_uc_units,v,r))/(sum((v,r1), base_cap_res(no_uc_units,v,r1)));
;


*Price for the different imports________________________________________________
import_price(sys)= 0.001;
import_price('Elec')= 0.002;
*Penalty for slack______________________________________________________________
*Value of Lost Load
voll(sys,dist,r,t) = 3-0.1*sys.pos;
*Exogenous demand for carriers__________________________________________________
demtot(sys,dist,r,h,t) $sysnode(sys,dist)=load(sys,dist,h,t) * reg_ratio(sys,dist,r,t) / fh(h);

*Assume a value for ancillary coefficient depending on RES output
anc_coeff_RES(units,t)$(sameAs(units,"Sol_PV") OR sameAs(units,"Wind_Off") OR sameAs(units,"Wind_On")) = 0.02;
*Cross-border exchanges with other non-running regions
netimports_pat(nr1,r,dist,h)=1/8760;
netimports_x(nr1,r,dist,h,t)$netimports_exog(nr1,r,dist,t)=
 netimports_pat(nr1,r,dist,h)*netimports_exog(nr1,r,dist,t);


$if %NUTS0BIND%=="0"  cap_nuts0(type,nr,t_all)=0;
$if %NUTS0BIND%=="0"  pCO2Pol("MaxCO2",n0,t)=99999;
