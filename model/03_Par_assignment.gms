$title Geolocation Multi-Energy Carrier Model at NUTS2 Regional Level
$title GeoMEC ? 2025 by E3Modelling is licensed under GNU AGPL 3.0

$title Parameter Assignment Script

$onText
This script assigns the input data to the required parameters, and creates
the dynamic sets used to control the behaviour of the equations
$offtext

* _______________________________ Dynamic Sets Definition ______________________
*Last year
tmax = smax(t, t.val);

*Hours per day
hoursperday = card(h)/card(day);

*Running regions
r(nr)=no;
r(nr)$sum(n0r,rtoc(nr,n0r))=yes;
rtot(nr)$(r(nr) or n0r(nr))=yes;

*Techno-economic parameters
techdata_units(units,v,r,tplabels)=techdata_units(units,v,"EL",tplabels);
techdata_units(units,v,"EL",tplabels)=0;
techdata_units(units,v,r,tplabels)$techdata_exog(units,v,r,tplabels)=techdata_exog(units,v,r,tplabels);

*Replace some information for vintage capacities.
*The main capacity data is base_cap, but there might be some discrepancies with the capacity data in techdata_exog
*There might be also some missing regions in techdata_exog
techdata_units(units,"2023",r,tplabels)$(base_cap(units,r,"2023") gt 0 AND not sameAs(tplabels,"Decommissioning"))
    = techdata_units(units,"2025",r,tplabels);
techdata_units(units,"2023",r,"Decommissioning")$(base_cap(units,r,"2023") gt 0 AND techdata_units(units,"2023",r,"Decommissioning") eq 0)
    = 2023 + techdata_units(units,"2023",r,"Tech_lifetime");
techdata_units(units,"2023",r,tplabels)$((sameAs(tplabels,"n") OR sameAs(tplabels,"heatrate")))
    = techdata_units(units,"2025",r,tplabels);    

*Add transport cost for offshore CO2 storage
techdata_units(units,v,r,"VariableNonFuelCost")$(sameas(units,"Und_st"))
    = techdata_units(units,v,r,"VariableNonFuelCost") + CO2store_param(r,"VariableNonFuelCost");

*Mapping to add connections in both directions
rtoc(nr,nr1)$(not r(nr))=no;
utov(units,v)$((v.val ge 2023) and ((v.val =2023) or (mod(v.val,5)=0)))=yes;
ancillary(ancillary_all)=yes;


*Assignment of the different type of units______________________________________
stor(units) $(sum((r,v),techdata_units(units,v,r,'STOR'))>=1) = YES ;
elec_units(units) $(sum((r,v),techdata_units(units,v,r,'ELEC'))>=1) = YES ;
DH(units) $(sum((r,v),techdata_units(units,v,r,'DH'))>=1) = YES ;
CHP(units) $(sum((r,v),techdata_units(units,v,r,'CHP'))>=1) = YES ;
CCS(units) $(sum((r,v),techdata_units(units,v,r,'CCS'))>=1) = YES ;
PtoX(units) $(sum((r,v),techdata_units(units,v,r,'PtoX'))>=1) = YES ;
trafo(units)  $(sum((r,v),techdata_units(units,v,r,'Trafo'))>=1) = YES ;
int(units)  $(sum((r,v),techdata_units(units,v,r,'int'))>=1) = YES ;
uc_units(units) $(sum((r,v),techdata_units(units,v,r,'UC'))>=1) = YES ;
no_uc_units(units) $(not uc_units(units)) = YES;
ancil_units(units) $(sum((r,v),techdata_units(units,v,r,'ANCIL'))>=1) = YES ;
unit2ancillary(units,ancillary)$(ancil_units(units) AND sum((r,v),techdata_units(units,v,r,ancillary)) gt 0) = Yes;

input_units(units,v,comm) $(utov(units,v) and RES(units,comm)=-1) = YES;
output_units(units,v,comm) $(utov(units,v) and RES(units,comm)=1) = YES;
dem_map(sys,dist,comm,dem_sec) $(dtocom(sys,comm) and demnode(dist,comm)
                               and sectodem(comm,dem_sec)) = YES;

*Assume historic ratios for plants (in all years)
loop(fuel(comm),
    techdata_units(units,v,r,"Sec2Prim")$(input_units(units,v,comm) AND CHP(units)) = sum(rtoc(r,n0r), sec2prim_hist(n0r,comm));
);
*Adjust efficiencies in CHP to historic data
*Since sec2prim is taken from historic data, without adjustment some efficiencies might be >1
loop(fuel(comm),
    techdata_units(units,v,r,"n")$(input_units(units,v,comm) AND CHP(units)) =
        sum(rtoc(r,n0r), grosseffCHP_hist(n0r,comm)/(sec2prim_hist(n0r,comm)+1));
    techdata_units(units,v,r,"heatrate")$(input_units(units,v,comm) AND CHP(units)) = 1/techdata_units(units,v,r,"n");
);

**Network data
*Electricity
Loop(nr1,
    Net(idlines,nr,t_all)$sum(link,lines_links(nr,nr1,link,idlines,"capacity_MVA"))=1;
);
lines_param(sys,comm,idlines,nr,nr1,"Capacity")$(sysdist(sys,comm) and sameas(sys,"Elec"))=
    0.7 * sum(link,lines_links(nr,nr1,link,idlines,"capacity_MVA"))/1000;
maplines(sys,comm,idlines,nr,nr1)$(sysdist(sys,comm) and sameas(sys,"Elec") and lines_param(sys,comm,idlines,nr,nr1,"Capacity"))=yes;
idlines_e(idlines)$(sum(maplines(sys,comm,idlines,nr,nr1),1) gt 0) = yes;
alias (idlines_e,idlines_e2);

**Assign H2 and co2 lines to Parameter
*Keep only the connections from gas network
gas_network(nr,nr1) = onshorepipes(nr,nr1) + offshorepipes(nr,nr1);

 
$onMulti
$onEmbeddedCode Python:
 
pipe_recs = list(gams.get('onshorepipes')) + list(gams.get('offshorepipes'))
existing_idlines = list(gams.get('idlines'))
 
directed_pairs = sorted(set((r[0][0], r[0][1]) if isinstance(r[0], tuple) else (r[0], r[1]) for r in pipe_recs))
gams.printLog(f"gas connections found: {len(directed_pairs)}, first: {directed_pairs[:3]}")
 
# create (nr, nr1, idline)---->one idline per directed pair
def make_lines(prefix):
    records = []
    for i, (nr1, nr2) in enumerate(directed_pairs, start=1):
        idline = f"{prefix}{i:04d}{nr1}-{nr2}"   # example c0001AT11-HU22
        records.append((nr1, nr2, idline))
    return records
 
lines_co2 = make_lines('c')   # CO2

pipe_recs = list(gams.get('H2_refgrid'))
 
directed_pairs = sorted(set((r[0][0], r[0][1]) if isinstance(r[0], tuple) else (r[0], r[1]) for r in pipe_recs))
gams.printLog(f"gas connections found: {len(directed_pairs)}, first: {directed_pairs[:3]}")
 
# create (nr, nr1, idline)---->one idline per directed pair
def make_lines(prefix):
    records = []
    for i, (nr1, nr2) in enumerate(directed_pairs, start=1):
        idline = f"{prefix}{i:04d}{nr1}-{nr2}"   # example h0001AT11-HU22
        records.append((nr1, nr2, idline))
    return records
 
lines_h2  = make_lines('h')   # hydrogen
 
# add the new idlines 
new_idlines = [r[2] for r in lines_h2 + lines_co2]
all_idlines = existing_idlines + [x for x in new_idlines if x not in existing_idlines]
 
# send results back to GAMS
gams.set('idlines', all_idlines)
gams.set('lines_links_h2', lines_h2)
gams.set('lines_links_co2', lines_co2)
 
$offEmbeddedCode idlines, lines_links_h2, lines_links_co2
$offMulti


*Add the other direction to the line
lines_links_h2(nr1,nr,idlines)$(sum(lines_links_h2(nr,nr1,idlines), 1) gt 0) = yes;
lines_links_co2(nr1,nr,idlines)$(sum(lines_links_co2(nr,nr1,idlines), 1) gt 0) = yes;

*Merge with electricity lines mapping
$if uelExist H2
    maplines(sys,comm,idlines,r,r1)$(sysdist(sys,comm) and sameas(sys,"H2") AND lines_links_h2(r,r1,idlines))=yes;;
$if uelExist CO2
    maplines(sys,comm,idlines,r,r1)$(sysdist(sys,comm) and sameas(sys,"CO2") AND lines_links_co2(r,r1,idlines))=yes;

**Add length and reactance
lines_param(sys,comm,idlines,nr,nr1,"length")$maplines(sys,comm,idlines,nr,nr1) 
    =nuts2_distance(nr,nr1);
lines_param(sys,comm,idlines,nr,nr1,"reactance")$(sysdist(sys,comm) and sameas(sys,"Elec"))
    =sum(link,lines_links(nr,nr1,link,idlines,"reactance"));
    
**Add expected commissioning date for H2 pipes (check both directions as they might not match the original data)
$IFTHEN.H2_included uelExist H2
    lines_param(sys,comm,idlines,nr,nr1,"Commissioning")$(sysdist(sys,comm) and sameas(sys,"H2") AND maplines(sys,comm,idlines,nr,nr1)
                                                            AND H2_refgrid_param(nr,nr1,"Commissioning") gt 0)
        =H2_refgrid_param(nr,nr1,"Commissioning");
    lines_param(sys,comm,idlines,nr,nr1,"Commissioning")$(sysdist(sys,comm) and sameas(sys,"H2") AND maplines(sys,comm,idlines,nr,nr1)
                                                            AND H2_refgrid_param(nr1,nr,"Commissioning") gt 0)
        =H2_refgrid_param(nr1,nr,"Commissioning");
$ENDIF.H2_included

    
*Electricity transmission parameters
kactDC(idlines_e)$ (sum((nr,nr1,link) $
                                lines_links(nr,nr1,link,idlines_e,"reactance"),
                                1
                                )=0) = yes;
kactAC(idlines_e) $ (not kactDC(idlines_e)) =yes;

*For omega, we assume resistance is aroudn 1, therefore sqr(1)= 1
omega(idlines_e,idlines_e2,t)=0;
omega(idlines_e,idlines_e2,t)$(kactAC(idlines_e) AND idlines_e.pos eq idlines_e2.pos)
    = sum(maplines(sys,comm,idlines_e,nr,nr1)$(sameas(sys,"Elec")), lines_param(sys,comm,idlines_e,nr,nr1,"reactance"))
        / (1 + sqr(sum(maplines(sys,comm,idlines_e,nr,nr1)$(sameas(sys,"Elec")), lines_param(sys,comm,idlines_e,nr,nr1,"reactance"))));

comm_lines(sys,comm,idlines)$(sysdist(sys,comm) and sum(maplines(sys,comm,idlines,r,r1),1) gt 0)=yes;
loop(n0r,
loop(n0r1$(ord(n0r) ne ord (n0r1)),
    comm_lines_crossborder(sys,comm,idlines)$(sysdist(sys,comm) and sum(maplines(sys,comm,idlines,r,r1)$(rtoc(r,n0r) AND rtoc(r1,n0r1)),1) gt 0)=yes;
));

syslink(link,sys)= yes;
linkcy(link,r,r1)$sum((idlines,tplabels),lines_links(r,r1,link,idlines,tplabels))=yes;
comm_link(sys,comm,link) $(sysdist(sys,comm) and syslink(link,sys)) = YES;
grid(sys,comm,link,r,r1) $(comm_link(sys,comm,link) and linkcy(link,r,r1)
                               and not sameas(r,r1)) = YES;
                               
*** Weights to allocate the lines to the bidding zones
Parameters              bz_lines(bz,bz,link,idlines,tplabels)
                        bz_total_conn_capacity(bz,bz)       Total line capacity of each cross border BZ to BZ connection
                        cap_idlines(sys,comm,idlines,nr,nr)
                        w_cap_idlines(bz,bz,idlines)
                        flow_bz_lines(idlines,dist,h_all,t_all)
;

set                     rtoidlines(nr,nr,idlines)            Mapping of the idlines with the regions they connect
                        outside_conn(nr,nr,idlines)           Connections of regions outside the study areas
;

**Estimating exogenous trade (i.e., with non-modelled regions)
rtoidlines(nr,nr1,idlines) = yes $ sum((link,tplabels)
                                        $lines_links(nr,nr1,link,idlines,tplabels), 1);

outside_conn(nr,nr1,idlines) = rtoidlines(nr,nr1,idlines)
                                and (not r(nr))
                                and r(nr1)
;


bz_lines(bz,bz1,link,idlines,'capacity') = sum((nr,nr1) $(nrtobz(nr,bz) and nrtobz(nr1,bz1)),
                                                        0.7*lines_links(nr,nr1,link,idlines,'capacity_MVA')
                                                        )/1000;
bz_total_conn_capacity(bz,bz1)$(ord(bz) ne ord(bz1)) = sum((link,idlines),
                                      bz_lines(bz,bz1,link,idlines,'capacity'));

cbconn(bz,bz1)$(sum((link,idlines,tplabels) $
                            bz_lines(bz,bz1,link,idlines,tplabels),
                            1) and (not sameas(bz,bz1)) and (ord(bz)<ord(bz1))) = yes ;



w_cap_idlines(cbconn,idlines) = sum(link, bz_lines(cbconn,link,idlines,'capacity')) /
                                                    bz_total_conn_capacity(cbconn);

*multiply b the weigth in both directions as the set direction in weights might not match the one in netimports
flow_bz_lines(idlines,dist,h,t) = sum((bz,bz1), ((w_cap_idlines(bz,bz1,idlines) + w_cap_idlines(bz1,bz,idlines)) *
                                                            netimports_bz(bz,bz1,dist,h,"2023")))
                                                            ;
                                       
netimports_exog(nr,nr1,dist,h,t) = sum(idlines $ outside_conn(nr,nr1,idlines),
                                        flow_bz_lines(idlines,dist,h,t));
                                        

*$stop
*Plants parameters__________________________________________________________________
generation(sys,dist,units,v,comm) $(output_units(units,v,comm)
                                    and not stor(units)
                                    and dist_comm(dist,comm)=-1
                                    and sysnode(sys,dist)) = YES;
elec_output(units,v,comm) $(output_units(units,v,comm)
         and dist_comm("Elec_node",comm)=-1)=YES;
heat_output(units,v,comm) $(output_units(units,v,comm)
         and dist_comm("Heat_node",comm)=-1)=YES;
emission_factor(units,v,r,prim,t) $input_units(units,v,prim) =
         techdata_units(units,v,r,'Emission_Factor');

*Technical constraints
ramp_down(units,r,v) = min(1, 60*techdata_units(units,v,r,'RampDo'));
ramp_up(units,r,v) = min(1, 60*techdata_units(units,v,r,'RampUp'));
min_uptime(units,r,v) = techdata_units(units,v,r,'MinUp');
min_downtime(units,r,v) = techdata_units(units,v,r,'MinDn');

*Capacity factor
*Some manual fixes to get closer to historic values
capfac_ann("Sol_PV","2023","UK") = 0.09;
capfac_ann("Sol_PV","2023","IT") = 0.1156;
capfac_ann("Wind_On","2023","FR") = 0.245;
capfac_ann("Wind_On","2023","BE") = 0.264;
capfac_ann("Wind_On","2023","NL") = 0.303;
capfac_ann("Wind_On","2023","DE") = 0.218;
capfac_ann("Wind_On","2023","IT") = 0.219;
capfac_ann("Wind_Off","2023","BE") = 0.406;
capfac_ann("Wind_Off","2023","DE") = 0.32;
capfac_ann("Wind_Off","2023","NL") = 0.325; 
capfac_ann("Wind_Off","2023","NO") = 0.25;
capfac_ann("Wind_Off","2023","UK") = 0.38;
*Biomass
capfac_ann("Bio_Plant","2023","BE") = 0.55;
capfac_ann("Bio_Plant","2023","DK") = 0.37;
capfac_ann("Bio_Plant","2023","FR") = 0.57;
capfac_ann("Bio_Plant","2023","NO") = 0.5;
capfac_ann("Bio_Plant","2023","UK") = 0.8;
*Hydro 
capfac_ann("ROR","2023","NO") = 1.02 * capfac_ann("ROR","2023","NO");
capfac_ann("Lakes","2023","NO") = 1.02 * capfac_ann("Lakes","2023","NO");
capfac_ann("ROR","2023","UK") = 0.3;
capfac_ann("Lakes","2023","UK") = 0.3;
         
*Capacity factor
*Avoid values higher than 1
capfac_ann(units,v,nr) = min(1, capfac_ann(units,v,nr));
*Avoid very small values
capfac_ann(units,v,nr)$(capfac_ann(units,v,nr) lt 0.001) = 0;

*Hourly capacity factor
capacity_factor(units,v,r,h)$(int(units) AND capfac_ann(units,"2023",r) gt 0) = capfac_ann(units,"2023",r);
capacity_factor(units,v,r,h)$(int(units) AND capfac_ann(units,"2023",r) eq 0) = sum(n0$rtoc(r,n0),capfac_ann(units,"2023",n0));
capacity_factor(units,v,r,h)$(not int(units) and no_uc_units(units))=1;

**Base capacity
*Asign also values for 2025
CapacityHist_RES(r,units,"2025")$((sameas(units,"Sol_PV") OR sameas(units,"Wind_On") OR sameas(units,"Wind_Off"))) = 0;
loop(n0r,
    CapacityHist_RES(r,units,"2025")$((sameas(units,"Sol_PV") OR sameas(units,"Wind_On") OR sameas(units,"Wind_Off"))
                                        AND rtocall(r,n0r) AND sum(rtocall(r1,n0r), base_cap(units,r1,"2023")))
        = CapacityHist_RES(n0r,units,"2025") * base_cap(units,r,"2023") / sum(rtocall(r1,n0r), base_cap(units,r1,"2023")) ;
);
*Avoid very small values (less than 1 MW)
CapacityHist_RES(r,units,"2025")$(CapacityHist_RES(r,units,"2025") lt 0.001) = 0;

**Operating hours
*Maximum operating hours
MaxEFLH("MaxEFLH",units,r,t_all)$(not(stor(units)) AND capfac_ann(units,"2023",r) gt 0)
    = capfac_ann(units,"2023",r)*8760;
MaxEFLH("MaxEFLH",units,r,t_all)$(not(stor(units)) AND capfac_ann(units,"2023",r) eq 0)
    = sum((n0)$(rtoc(r,n0)),capfac_ann(units,"2023",n0))*8760;
*Fallback option: assume max operating hours for technologies when there are capacities (they might be missing from capfac_ann file)    
MaxEFLH("MaxEFLH",units,r,"2023")$((unit_type(units,"Gas") OR unit_type(units,"Biomass")) AND not(DH(units)) AND MaxEFLH("MaxEFLH",units,r,"2023") eq 0) = 0.8 * 8760;
MaxEFLH("MaxEFLH",units,r,"2023")$((unit_type(units,"Solids") OR unit_type(units,"Oil")) AND not(DH(units)) AND MaxEFLH("MaxEFLH",units,r,"2023") eq 0) = 0.5 * 8760;
MaxEFLH("MaxEFLH",units,r,t)$((unit_type(units,"Solids") OR unit_type(units,"Gas") OR unit_type(units,"Biomass") OR unit_type(units,"Oil"))
                                AND not(DH(units)) AND t.val ge 2025) =
    max(MaxEFLH("MaxEFLH",units,r,"2023"), MaxEFLH("MaxEFLH",units,r,t));
*Assume max 80% capacity factor (i.e., 7000h) for dispatchable technologies (e.g., gas) even if they did not exist in 2023 (from where capfac_ann is from)
*For DH it is already defined
*For gas assume a potential increase from 2023
MaxEFLH("MaxEFLH",units,r,t)$(t.val ge 2025 AND unit_type(units,"Gas") AND not(DH(units))) =
    1.1*MaxEFLH("MaxEFLH",units,r,"2023");
*For Biomass, only assign for those for which there is no historic value
MaxEFLH("MaxEFLH",units,r,t)$(t.val ge 2025 AND MaxEFLH("MaxEFLH",units,r,t) eq 0 AND unit_type(units,"Biomass") AND not(DH(units))) = 0.4 * 8760;
*Other missing technologes in histori data
MaxEFLH("MaxEFLH",units,r,t)$(t.val ge 2025 AND sameAs(units,"H2_ElecAlk")) = 5000;
MaxEFLH("MaxEFLH",units,r,t)$(t.val ge 2025 AND sameAs(units,"DAC")) = 7000;
*Fixing some DH
MaxEFLH("MaxEFLH",units,r,t)$(sameAs(units,"DH_largeHP")) = 4500;


**------------------------------
*Calibration of RES profiles

*Agregate base capacity per type
base_cap_type(type,nr,v)$(v.val=2023)= sum((units,r1)$(unit_type(units,type) and rtocall(r1,nr)),base_cap(units,r1,v));

Variable
x(type,v,nr);
Parameter
cf_ud(units,v,nr,h);
Equation vRES_calib;

vRES_calib(type,v,n0r(nr)) $((v.val=2023) and base_cap_type(type,nr,v) and
    (sameas(type,"Solar_PV") or sameas(type,"Wind_onshore")
    or sameas(type,"Wind_offshore")))..
 sum(r$rtoc(r,nr),
 sum(h,fh(h)*sum(units$unit_type(units,type),base_cap(units,r,v))*(
  pv_capfac_h(h,r)$sameas(type,"Solar_PV")+
  wo_capfac_h(h,r)$sameas(type,"Wind_onshore")+
  wf_capfac_h(h,r)$sameas(type,"Wind_offshore"))**x(type,v,nr)))
   =E=
  sum(r$rtoc(r,nr),sum((units,h)$unit_type(units,type),
   fh(h)*base_cap(units,r,v)*capacity_factor(units,v,r,h)));

Model vRESc /vRES_calib.x/;

x.l(type,v,nr)$((v.val=2023) and base_cap_type(type,nr,v) and
    (sameas(type,"Solar_PV") or sameas(type,"Wind_onshore")
    or sameas(type,"Wind_offshore")))=1;
Solve vRESc using MCP;

cf_ud(units,v,r,h)$((v.val=2023) and
    (unit_type(units,"Solar_PV") or unit_type(units,"Wind_onshore")
    or unit_type(units,"Wind_offshore")))=
 sum(type$unit_type(units,type),
  (
  pv_capfac_h(h,r)$sameas(type,"Solar_PV")+
  wo_capfac_h(h,r)$sameas(type,"Wind_onshore")+
  wf_capfac_h(h,r)$sameas(type,"Wind_offshore"))**sum(nr$rtoc(r,nr),x.L(type,v,nr))
  )-1;
capacity_factor(units,v,r,h)$(
    (unit_type(units,"Solar_PV") or unit_type(units,"Wind_onshore")
    or unit_type(units,"Wind_offshore")))= cf_ud(units,"2023",r,h);

**----------------------------------------------
*** Resource potentials
*Assume same power sector share in 2023
Biomass_PowsecShare(n0r,"2023") = Biomass_PowsecShare(n0r,"2025");

**Max resource (in terms of energy)
*constrain on hydro not used at the moment, as it is constraint in terms of capacity (potential)
max_resource(limit_fuel,r,t)$sameas(limit_fuel,"Hydro")=
    1.01 * MaxEFLH("MaxEFLH","Lakes",r,t)*base_cap("Lakes",r,"2023")+
    1.01 * sum(h, fh(h) * capacity_factor("ROR","2023",r,h))*base_cap("ROR",r,"2023");
max_resource(limit_fuel,r,"2023")$sameas(limit_fuel,"Biomass")=max_resource(limit_fuel,r,"2025");
**Max potential (in terms of capacity)
*Check that it is not lower than current capacities
max_potential(type,r,t)$limit_type(type)=
 max(max_potential(type,r,t),
 1.01 * sum((units,v)$(unit_type(units,type) and (v.val le yearbasis)),base_cap(units,r,v)),
 1.01 * sum((units)$(unit_type(units,type)), CapacityHist_RES(r,units,"2025"))
    );
*Additional potential for offshore in DE and BE, due to problems with ENSPRESO
*DE:105.6 from high scenario in previous ENSPRESO version
*BE: 8 GW from regulator (PRIMES study)
max_potential("Wind_Offshore",r,"2050")$(rtocall(r,"DE")) =
    max_potential("Wind_Offshore",r,"2050") * 105.6 / sum(rtocall(r1,"DE"), max_potential("Wind_Offshore",r1,"2050"));
max_potential("Wind_Offshore",r,"2050")$(rtocall(r,"BE")) =
    max_potential("Wind_Offshore",r,"2050") * 8 / sum(rtocall(r1,"BE"), max_potential("Wind_Offshore",r1,"2050"));
*Interpolate potentials 
max_potential(type,r,t)$(t.val gt yearbasis AND limit_type(type))
    = max_potential(type,r,"2023")
    +
    (t.val - 2023) * (max_potential(type,r,"2050")-max_potential(type,r,"2023"))/(2050-2023);
Loop(t, max_potential(type,r,t)=max(max_potential(type,r,t),max_potential(type,r,t-1)));
*Assume infinite potential for CO2 storage unless fully modelled
max_potential("CO2_underground",r,t) = +inf;
CO2_Tran_costs(r,t) = 0;
$IFTHEN.CO2_included uelExist CO2
*Assume 3% of storage and preferably adjust further to account only power sector share in co2 storage
    max_potential("CO2_underground",r,t) = CO2store_param(r,"MaxCO2");
    max_CO2injection("CO2_underground",r,t) = 0.03 * CO2store_param(r,"MaxCO2");
    
$ENDIF.CO2_included

$IFTHEN.CO2_NOTincluded not uelExist CO2
*Assume 10 eur/t
    CO2_Tran_costs(r,t) = 10;

$ENDIF.CO2_NOTincluded

*Potential for RES depending on price
lvl_struct(r,type,lvl,"Quantity",v)$lvl_type(type) = max_potential(type,r,v)/card(lvl);
*lvl_struct(r,type,lvl,"Price",t)=1+0.01*lvl.pos; //old
lvl_struct(r,type,lvl,"Price",v)$lvl_type(type) = sum(rtocall(r,n0r), invfac_sup(n0r,type,lvl,v));

*Percentage of the potential of a resource reserved for non energy uses_________
resource_non_energy('Biomass') = 0.001;

*Penalty for slack______________________________________________________________
*Value of Lost Load
voll(sys,dist,r,t)$sysnode(sys,dist) = 3-0.1*sys.pos;
$if uelExist CO2
    voll(sys,dist,r,t)$(sysnode(sys,dist) AND SameAs(sys,"CO2")) = 500;

*Exogenous demand for carriers__________________________________________________
*Demand for energy sector is assumed to vary at the same rate as the industry consumption if data has not been provided
input_dem_original(comm,nr,t) = input_dem(comm,nr,t);

*Estimate national value and  Allocate energy sector consumption
Loop((sys,n0r),
    if(sum(comm$(sectodem(comm,'EnergySector') and dtocom(sys,comm)), input_dem(comm,n0r,"2040")) eq 0,
        input_dem(comm,n0r,t)$(sectodem(comm,'EnergySector') and dtocom(sys,comm))
            = input_dem(comm,n0r,"2023")* sum((r1,comm1)$(sectodem(comm1,'Industry') and dtocom(sys,comm1) AND rtocall(r1,n0r)), input_dem(comm1,r1,t))
                / sum((r1,comm1)$(sectodem(comm1,'Industry') and dtocom(sys,comm1) AND rtocall(r1,n0r)), input_dem(comm1,r1,"2023"));  
    );
    input_dem(comm,r,t)$(sectodem(comm,'EnergySector') and dtocom(sys,comm) AND rtocall(r,n0r) AND sum((r1,comm1)$(sectodem(comm1,'Industry') and dtocom(sys,comm1) AND rtocall(r1,n0r)), input_dem(comm1,r1,t)) gt 0)
        =input_dem(comm,n0r,t) *
            (sum(comm1$(sectodem(comm1,'Industry') and dtocom(sys,comm1)),input_dem(comm1,r,t))
             / sum((r1,comm1)$(sectodem(comm1,'Industry') and dtocom(sys,comm1) AND rtocall(r1,n0r)), input_dem(comm1,r1,t))
             );
);

**Sectoral patterns
*transport: map the hourly values to each corresponding segment
*dem_transelec_patt(h) = sum(hour24$(ord(h) eq ceil(ord(hour24)/(24/hoursperday))), dem_transelec_patt_allh(hour24));
loop(day,
    dem_transelec_patt(h)$(maphday(h,day)) = sum(hour24$((ord(h) - (ord(day) -1)*hoursperday) eq ceil(ord(hour24)/(24/hoursperday))), dem_transelec_patt_allh(hour24));
);


*Sectoral patterns: flat for industry and agriculture
demtot(sys,dist,r,h,t) $(sysnode(sys,dist) AND (sameAs(sys,"Elec") OR sameAs(sys,"heat")) AND sum(dtocom(sys,comm1),input_dem(comm1,r,t)) gt 0)
    = sum(comm1$((sectodem(comm1,'industry') OR sectodem(comm1,'Agriculture') OR sectodem(comm1,'EnergySector')) and dtocom(sys,comm1)),input_dem(comm1,r,t))
        * 1/8760
        +
        sum(comm1$(sectodem(comm1,'Transport') and dtocom(sys,comm1)),input_dem(comm1,r,t))
        * dem_transelec_patt(h)/sum(h1,fh(h1)*dem_transelec_patt(h1))
        +
        sum(comm1$(sectodem(comm1,'Buildings') and dtocom(sys,comm1)),input_dem(comm1,r,t))
            *dem_build_patt(sys,h,r)/sum(h1,fh(h1)*dem_build_patt(sys,h1,r));


**H2 demand adjustments
$IFTHEN.H2_included uelExist H2
*Adjust 2050 demand if this is lower than the one in 2045 as it does not make sense assume same increase as 2040-2045
    input_dem(comm,r,"2050")$(demnode("H2_node",comm) AND input_dem(comm,r,"2045") gt input_dem(comm,r,"2050"))
        = max(0, 2*input_dem(comm,r,"2045") - input_dem(comm,r,"2040"));

*Hourly Hydrogen demand assumed to be flat
    demtot(sys,dist,r,h,t) $(sysnode(sys,dist) AND t.val gt 2025 AND sameAs(sys,"H2")) = sum(demnode(dist,comm),input_dem(comm,r,t)) /8760;
$ENDIF.H2_included

**Calibrate demand in 2025
*For UK, based on data from https://assets.publishing.service.gov.uk/media/6a6a35c50ddb7e4831c629ed/DUKES_2026_Chapter_5.pdfC
*https://view.officeapps.live.com/op/view.aspx?src=https%3A%2F%2Fassets.publishing.service.gov.uk%2Fmedia%2F6a69e449229c578debc1a84d%2FElectricity_since_1920.xlsx&wdOrigin=BROWSELINK
demtot(sys,dist,r,h,"2025")$(sysnode(sys,dist) AND sameAs(sys,"ELEC") And not rtocall(r,"UK")) =
    demtot(sys,dist,r,h,"2023")
        * sum(rtocall(r,n0r), elec_FinalEnergy_annualHist(n0r,"2025"))/sum(rtocall(r,n0r), elec_FinalEnergy_annualHist(n0r,"2023"));
  
*Calculate losses
lostot(sys,dist,r,h,t)$sysnode(sys,dist) = 0;
Loop((sys,n0r),
lostot(sys,dist,r,h,t)$(sysnode(sys,dist) AND rtocall(r,n0r) AND sum((r1,comm1)$(demnode(dist,comm1) AND rtocall(r1,n0r)), input_dem(comm1,r1,"2023")) gt 0)=
    sum((los(comm))$(dist_comm(dist,comm) and rtocall(r,n0r)),input_dem(comm,n0r,"2023"))
         / sum((r1,comm1)$(demnode(dist,comm1) AND rtocall(r1,n0r)), input_dem(comm1,r1,"2023"))
;
   );
lostot(sys,dist,r,h,t) $(sysnode(sys,dist))
    = lostot(sys,dist,r,h,t)*demtot(sys,dist,r,h,t);

**Plants mapping
utor(units,r)=yes;
**Reduce size of utor
*Only allow some technologies in places they already exist
utor(units,r)$(unit_type(units,"Solids") AND base_cap(units,r,"2023") eq 0) = no;
utor(units,r)$(unit_type(units,"Solids") AND CCS(units) AND (base_cap("Solids_Plant",r,"2023")+base_cap("CHP_Solids",r,"2023")) gt 0) = yes;
utor(units,r)$(unit_type(units,"Oil") AND base_cap(units,r,"2023") eq 0) = no;
utor(units,r)$(unit_type(units,"Geoth") AND base_cap(units,r,"2023") eq 0) = no;                        
utor(units,r)$(sameAs(units,"Sol_CSP") AND base_cap(units,r,"2023") eq 0) = no;
*For Tidal use the offshore capacity factor to identify the coastal regions
utor(units,r)$(sameAs(units,"Tidal") AND sum((v,h), capacity_factor("Wind_Off",v,r,h)) eq 0) = no;
*Allow only Nuclear in places where it already exists or will be installed
utor(units,r)$(sameAs(units,"Nucl") AND sum(v, base_cap(units,r,"2023") + nuc_capadd(r,v)) eq 0) = no;
*Delete when there is no potential
loop(unit_type(units,type)$limit_type(type),
    utor(units,r)$(sum(t, max_potential(type,r,t)) eq 0) = no;
);
loop(input_units(units,v,comm)$limit_fuel(comm),
    utor(units,r)$(sum(t,max_resource(comm,r,t)) eq 0) = no;
);
  

*Existence of an unit of vintage v in the year t
avail_plant(units,v,r,t) $((t.val>=v.val)
                        and  (t.val<(techdata_units(units,v,r,"Decommissioning")))
                        and (t.val ge yearbasis)
                        and utor(units,r))=YES;
*technical survival of a plant in a year [0 or 1]
surv_plant(units,v,r,t) $(t.val>=v.val
                        and (t.val<techdata_units(units,v,r,"Decommissioning"))
                        and (t.val ge yearbasis)) = 1
;

*Economical survival of a plant in a year [0 or 1]
surve_plant(units,v,r,t) $((t.val>= v.val)
                        and (t.val<(v.val+techdata_units(units,v,r,'Econ_lifetime')))
*                        and techdata_units(plant,"dummy",r,"commissioning")??
                        and (t.val ge yearbasis))= 1
;

*technical and Economic survival of transmission
avail_trans(sysdist(sys,comm),v,t)$((t.val>=v.val)
                        and  (t.val le tech_data_trans_all(sys,v,"Decommissioning")))=1;
surve_trans(sysdist(sys,comm),v,t)$((t.val>=v.val)
                        and  (t.val lt (v.val+tech_data_trans_all(sys,v,"Econ_lifetime"))))=1;                        


*Annual equivalent of a unit of investment using a WACC rate [%]
annuity_factor(units,v,r,t) $((t.val>=v.val) and surve_plant(units,v,r,t)) =
    (interest_rate*(1+interest_rate)**techdata_units(units,v,r,'Econ_lifetime'))/
    ((1+interest_rate)**techdata_units(units,v,r,'Econ_lifetime')-1)
;

annuity_factor_trans(sys,comm,v,t)$((t.val>=v.val) and surve_trans(sys,comm,v,t)) =
    (interest_rate*(1+interest_rate)**tech_data_trans_all(sys,v,"Econ_lifetime"))/
    ((1+interest_rate)**tech_data_trans_all(sys,v,"Econ_lifetime")-1)
;


***Policy parameters
*Oil
avail_plant(units,v,r,t)$(avail_plant(units,v,r,t) AND unit_type(units,"Oil") AND elec_units(units) AND v.val ge 2025) = 0;
avail_plant(units,v,r,t)$(avail_plant(units,v,r,t) AND unit_type(units,"Oil") AND DH(units) AND v.val ge 2030) = 0;
**Other
*CCS only possible after 2030
avail_plant(units,v,r,t)$(avail_plant(units,v,r,t) AND CCS(units) AND v.val le 2025) = 0;

**Emission cap
$if %NUTS0BIND%=="0"  pCO2Pol("MaxCO2",nr,t)$(n0(nr) or r(nr))=99999;

**Import dependency
maximpdem(sys,n0r) = 0;
maximpdem("ELEC",n0r) = 0.3;

minprod(sys,r) = 0;
$IFTHEN.H2_included uelExist H2
    maximpdem("H2",n0r) = 0.5;    
    minprod("H2",r) = 0.3;
$ENDIF.H2_included


**Data for interconnector costs
tech_data_trans(sys,comm,v,idlines,r,r1,tplabels)$(sysdist(sys,comm) AND maplines(sys,comm,idlines,r,r1))
    = tech_data_trans_all(sys,v,tplabels);
*Adjust offshore and DC cables costs
*Adjust DC lines
tech_data_trans(sys,comm,v,idlines,r,r1,tplabels)$(sameAs(sys,"ELEC") AND sysdist(sys,comm) AND maplines(sys,comm,idlines,r,r1) AND kactDC(idlines)
                                                        AND (sameAs(tplabels,"Capital") OR sameAs(tplabels,"FixedOMCost")))
        = 0.8*tech_data_trans(sys,comm,v,idlines,r,r1,tplabels);
*Adjust offshore power lines - see file for calculations
tech_data_trans(sys,comm,v,idlines,r,r1,tplabels)$(sameAs(sys,"ELEC") AND sysdist(sys,comm) AND maplines(sys,comm,idlines,r,r1) AND kactDC(idlines)
                                                        AND offshore_elec_lines(idlines) AND (sameAs(tplabels,"Capital") OR sameAs(tplabels,"FixedOMCost")))
        = 5.36*tech_data_trans(sys,comm,v,idlines,r,r1,tplabels);
tech_data_trans(sys,comm,v,idlines,r,r1,tplabels)$(sameAs(sys,"ELEC") AND sysdist(sys,comm) AND maplines(sys,comm,idlines,r,r1) AND kactAC(idlines)
                                                        AND offshore_elec_lines(idlines) AND (sameAs(tplabels,"Capital") OR sameAs(tplabels,"FixedOMCost")))
        = 6*tech_data_trans(sys,comm,v,idlines,r,r1,tplabels);
*Offshore pipelines: assume x1.75 costs, based on CO2 literature
$IFTHEN.H2_included uelExist H2
    tech_data_trans(sys,comm,v,idlines,r,r1,tplabels)$(sameAs(sys,"H2") AND sysdist(sys,comm) AND maplines(sys,comm,idlines,r,r1)
                                                        AND (offshorepipes(r,r1) OR offshorepipes(r1,r))
                                                        AND (sameAs(tplabels,"Capital") OR sameAs(tplabels,"FixedOMCost")))
        = 1.75*tech_data_trans(sys,comm,v,idlines,r,r1,tplabels);
    
$ENDIF.H2_included
$IFTHEN.CO2_included uelExist CO2
    tech_data_trans(sys,comm,v,idlines,r,r1,tplabels)$(sameAs(sys,"CO2") AND sysdist(sys,comm) AND maplines(sys,comm,idlines,r,r1)
                                                        AND (offshorepipes(r,r1) OR offshorepipes(r1,r))
                                                        AND (sameAs(tplabels,"Capital") OR sameAs(tplabels,"FixedOMCost")))
        = 1.75*tech_data_trans(sys,comm,v,idlines,r,r1,tplabels);        
$ENDIF.CO2_included


**Base capacity available in the future
*Define which capacity remains available in the future: assume a linear decomissioning rate from 2023, except for hydro and nuclear
base_cap_t(units,r,v,t)$(avail_plant(units,v,r,t) and v.val eq 2023)
    = base_cap(units,r,v) * (1 - (t.val - 2023) / techdata_units(units,v,r,"Tech_lifetime"))
    ;
base_cap_t(units,r,v,t)$(avail_plant(units,v,r,t) and v.val eq 2023
                            AND (sameAs(units,"ROR") OR sameAs(units,"Lakes") OR sameAs(units,"Pump")))
    = base_cap(units,r,v)
    ;
base_cap_t(units,r,v,t)$(avail_plant(units,v,r,t) and v.val eq 2023 AND sameAs(units,"Nucl"))
    = nuc_basecap_t(r,t);

*Make sure that coal and gas base capacities are lower after 2025 (consistency between imposed capacity and obsolescence calculated previously)
base_cap_t(units,r,v,t)$(avail_plant(units,v,r,t) and v.val eq 2023 AND t.val ge 2030 AND (input_units(units,t,"Solids") OR input_units(units,t,"NatGas")))
    = min(base_cap_t(units,r,v,t), base_cap_t(units,r,v,"2025"));

*Redefine sizes in 2023. Use the same as the ones in 2025
techdata_units(units,"2023",r,"Size")$(techdata_units(units,"2023",r,"Size") gt 0) = techdata_units(units,"2025",r,"Size");
techdata_units("Nucl",v,r,"Size")$(nuc_capadd(r,v) gt 0) = nuc_capadd(r,v);


**Some manual corrections
*Adjust fuel prices from EUR2018 to EUR2023
fuel_price(comm,n0r,t) = 1.22*fuel_price(comm,n0r,t);

*Historic fuel prices
fuel_price("NatGas",n0r,"2023") = 0.038;
fuel_price("NatGas",n0r,"2025") = 0.036;


**---------------------------------
*Additional calibration
fuel_price("NatGas","BE","2030") = fuel_price("NatGas","NL","2030"); //in current prices, BE has very low, assume same as NL

*Define minimum operating hours
MinEFLH(units,v,r,t)$avail_plant(units,v,r,t) = 0;

*assume min operation in all thermal (to avoid they are built just for adequacy reasons)
MinEFLH(units,v,r,t)$(avail_plant(units,v,r,t) AND v.val ge 2030 AND elec_units(units) AND unit_type(units,"Thermal"))
    = 0.05*8760;

*Recalibrate Efficiency of solids in DE due to problems in data
techdata_units(units,t,r,tplabels)$(sameAs(units,"CHP_Solids") AND (rtoc(r,"DE")) AND sameAs(tplabels,"n"))
    = 0.7 * techdata_units(units,t,r,tplabels);
techdata_units(units,t,r,"heatrate")$(sameAs(units,"CHP_Solids"))
    = 1/techdata_units(units,t,r,"n");

*HP efficiency variations (depending on coutnry)
techdata_units(units,t,r,tplabels)$(sameAs(units,"DH_largeHP") AND (rtoc(r,"FR")) AND sameAs(tplabels,"n"))
    = 0.95 * techdata_units(units,t,r,tplabels);
techdata_units(units,t,r,tplabels)$(sameAs(units,"DH_largeHP") AND (rtoc(r,"DE") OR rtoc(r,"NL") OR rtoc(r,"BE") OR rtoc(r,"UK")) AND sameAs(tplabels,"n"))
    = 0.9 * techdata_units(units,t,r,tplabels);
techdata_units(units,t,r,tplabels)$(sameAs(units,"DH_largeHP") AND (rtoc(r,"DK") OR rtoc(r,"IT")) AND sameAs(tplabels,"n"))
    = techdata_units(units,t,r,tplabels);
techdata_units(units,t,r,tplabels)$(sameAs(units,"DH_largeHP") AND (rtoc(r,"NO")) AND sameAs(tplabels,"n"))
    = 1.3 * techdata_units(units,t,r,tplabels);   
techdata_units(units,t,r,tplabels)$(sameAs(units,"DH_largeHP") AND sameAs(tplabels,"n"))
    = min(3, techdata_units(units,t,r,tplabels));
techdata_units(units,t,r,tplabels)$(sameAs(units,"DH_largeHP") AND rtoc(r,"IT") AND sameAs(tplabels,"n"))
    = min(2.5, techdata_units(units,t,r,tplabels)); 
techdata_units(units,t,r,"heatrate")$(sameAs(units,"DH_largeHP"))
    = 1/techdata_units(units,t,r,"n");
    
*Increase emissions factor of solids in Germany to match better emissions: more lignite than hard coal
emission_factor(units,v,r,comm,t)$(rtoc(r,"DE") AND input_units(units,t,comm) AND sameAs(comm,"Solids")) = 1.07*emission_factor(units,v,r,comm,t);

*Set an overall max hours of 80% for thermal plants and 95% for nuclear, and a minimum of 50%
MaxEFLH("MaxEFLH",units,r,t)$(unit_type(units,"Thermal") AND not(unit_type(units,"Nuclear")) AND elec_units(units) AND t.val ge 2030)
    = min(0.8*8760, MaxEFLH("MaxEFLH",units,r,t));
MaxEFLH("MaxEFLH",units,r,t)$(unit_type(units,"Nuclear") AND elec_units(units) AND t.val ge 2030)
    = min(0.95*8760, MaxEFLH("MaxEFLH",units,r,t));
MaxEFLH("MaxEFLH",units,r,t)$(unit_type(units,"Thermal") AND elec_units(units) AND t.val ge 2030)
    = max(0.5*8760, MaxEFLH("MaxEFLH",units,r,t));
MaxEFLH("MaxEFLH",units,r,t)$(unit_type(units,"Thermal") AND not(unit_type(units,"Nuclear")) AND elec_units(units) AND t.val ge 2030)
    = 0.8*8760;
    
*Assume smaller share of power sector use of biomass in DE - country aims to use less biomass
*Assume a tighter portion in Germany as there is discouragement for biomass use
Biomass_PowsecShare(n0r,t)$(sameAs(n0r,"DE") AND t.val ge 2030) = 140000 / sum(rtoc(r,n0r), max_resource("Biomass",r,t));


**--------
*Sanity checks
*max 1 and avoid very small values
capacity_factor(units,v,r,h) = min(1, capacity_factor(units,v,r,h));
capacity_factor(units,v,r,h)$(capacity_factor(units,v,r,h) le 1e-3) = 0;
MaxEFLH("MaxEFLH",units,r,t) = min(8760, MaxEFLH("MaxEFLH",units,r,t));
MinEFLH(units,v,r,t)$avail_plant(units,v,r,t) = min(0.8*MaxEFLH("MaxEFLH",units,r,t), MinEFLH(units,v,r,t));


$if %NUTS0BIND%=="0"  cap_nuts0(type,nr,t_all)=0;

