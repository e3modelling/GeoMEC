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

*Adjust onshore storage costs - techdata describes offshore data
techdata_units(units,v,r,"Capital")$(sameAs(units,"Und_st") AND (sameAs(r,"DK02") OR sameAs(r,"DK04"))) = (45/70) * techdata_units(units,v,r,"Capital");
techdata_units(units,v,r,"FixedOMCost")$(sameAs(units,"Und_st") AND (sameAs(r,"DK02") OR sameAs(r,"DK04"))) = (45/70) * techdata_units(units,v,r,"FixedOMCost");
techdata_units(units,v,r,"VariableNonFuelCost")$(sameAs(units,"Und_st") AND (sameAs(r,"DK02") OR sameAs(r,"DK04"))) = (45/70) * techdata_units(units,v,r,"VariableNonFuelCost");

*Add transport cost for offshore CO2 storage
techdata_units(units,v,r,"VariableNonFuelCost")$(sameas(units,"Und_st"))
    = techdata_units(units,v,r,"VariableNonFuelCost") + CO2store_param(r,"VariableNonFuelCost");

*Mapping to add connections in both directions
rtoc(nr,nr1)$(not r(nr))=no;
utov(units,v)$((v.val ge 2023) and ((v.val =2023) or (mod(v.val,5)=0)))=yes;
ancillary(ancillary_all)=yes;

**Create idlines for H2 and CO2 so we can merge this with the electricity data
*$onMulti
*$onEmbeddedCode Python:
*import re
*pattern = re.compile(r'^e(\d+)(.+)$')
*recs = list(gams.get('lines_links'))
*existing_idlines = list(gams.get('idlines'))
*def make_prefixed(recs, prefix):
*    out = set()
*    for keys, val in recs:
*        nr1, nr2, lnk, idl, tpl = keys
*        m = pattern.match(idl)
*        if m:
*            out.add((nr1, nr2, f"{prefix}{m.group(1)}{m.group(2)}"))
*    return list(out)
*res_h2  = make_prefixed(recs, 'h')
*res_co2 = make_prefixed(recs, 'c')
*new_idlines = sorted(set(r[2] for r in res_h2)) + sorted(set(r[2] for r in res_co2))
*gams.set('idlines', existing_idlines + new_idlines)
*gams.set('lines_links_h2',  res_h2)
*gams.set('lines_links_co2', res_co2)
*$offEmbeddedCode idlines, lines_links_h2, lines_links_co2
*$offMulti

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

*$stop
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

*

*$onMulti
*$onEmbeddedCode Python:
* 
*pipe_recs = list(gams.get('onshorepipes')) + list(gams.get('offshorepipes'))
*existing_idlines = list(gams.get('idlines'))
* 
*directed_pairs = sorted(set((r[0][0], r[0][1]) if isinstance(r[0], tuple) else (r[0], r[1]) for r in pipe_recs))
*gams.printLog(f"gas connections found: {len(directed_pairs)}, first: {directed_pairs[:3]}")
* 
*# create (nr, nr1, idline)---->one idline per directed pair
*def make_lines(prefix):
*    records = []
*    for i, (nr1, nr2) in enumerate(directed_pairs, start=1):
*        idline = f"{prefix}{i:04d}{nr1}-{nr2}"   # example h0001AT11-HU22
*        records.append((nr1, nr2, idline))
*    return records
* 
*lines_h2  = make_lines('h')   # hydrogen
*lines_co2 = make_lines('c')   # CO2
* 
*# add the new idlines 
*new_idlines = [r[2] for r in lines_h2 + lines_co2]
*all_idlines = existing_idlines + [x for x in new_idlines if x not in existing_idlines]
* 
*# send results back to GAMS
*gams.set('idlines', all_idlines)
*gams.set('lines_links_h2', lines_h2)
*gams.set('lines_links_co2', lines_co2)
* 
*$offEmbeddedCode idlines, lines_links_h2, lines_links_co2
*$offMulti

 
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

*omega(k,kk,tr)$(kact(k,tr) and (k.pos eq kk.pos)) = LinkData(k,"React" ,tr)/[SQR[LinkData(k,"Resist",tr)]+SQR[LinkData(k,"React",tr)]];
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
                                       
*netimports_bz(bz,bz1,dist,h,t)$(t.val gt 2023 AND cbconn(bz,bz1) AND sum(h1, netimports_bz(bz,bz1,dist,h1,"2023")) gt 0)
*    = netimports_bz(bz,bz1,dist,h,"2023") * proj_netimports_bz(bz,bz1,t) / sum(h1, fh(h1) * netimports_bz(bz,bz1,dist,h1,"2023"));
*
*flow_bz_lines(idlines,dist,h,t) = sum((bz,bz1), (w_cap_idlines(bz,bz1,idlines) *
*                                                            netimports_bz(bz,bz1,dist,h,t)))
*                                                            ; 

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
capfac_ann("CHP_Bio","2023","DE") = 0.51;
capfac_ann("Bio_Plant","2023","DK") = 0.37;
capfac_ann("CHP_Bio","2023","DK") = 0.37;
capfac_ann("Bio_Plant","2023","FR") = 0.57;
capfac_ann("CHP_Bio","2023","FR") = 0.57;
capfac_ann("CHP_Bio","2023","NL") = 0.75;
capfac_ann("CHP_Bio","2023","NO") = 0.7;
capfac_ann("Bio_Plant","2023","NO") = 0.5;
capfac_ann("Bio_Plant","2023","NO") = 0.5;
*capfac_ann("CHP_Bio","2023","UK") = 1;
capfac_ann("Bio_Plant","2023","UK") = 0.8;
*Hydro 
capfac_ann("ROR","2023","NO") = 1.02 * capfac_ann("ROR","2023","NO");
capfac_ann("Lakes","2023","NO") = 1.02 * capfac_ann("Lakes","2023","NO");
capfac_ann("ROR","2023","UK") = 0.3;
capfac_ann("Lakes","2023","UK") = 0.3;

*Avoid values higher than 1
capfac_ann(units,v,nr) = min(1, capfac_ann(units,v,nr));
*Avoid very small values
capfac_ann(units,v,nr)$(capfac_ann(units,v,nr) lt 0.001) = 0;

*Hourly capacity factor
capacity_factor(units,v,r,h)$(int(units) AND capfac_ann(units,"2023",r) gt 0) = capfac_ann(units,"2023",r);
capacity_factor(units,v,r,h)$(int(units) AND capfac_ann(units,"2023",r) eq 0)=sum(n0$rtoc(r,n0),capfac_ann(units,"2023",n0));
capacity_factor(units,v,r,h)$(not int(units) and no_uc_units(units))=1;

**Base capacity
*Manual fixes of DH capacity to avoid 
*base_cap(units,r,"2023")$(DH(units)) = ;
*Manual assingment wind offshroe in NO (0 in 2023 from Eurostat, but 0.0023 in IRENA). Assume the latter to avoid problems in the calibration of RES patterns
base_cap("Wind_Off","NO0A","2023") = 0.0023;

*Asign also values for 2025
CapacityHist_RES(r,units,"2025")$((sameas(units,"Sol_PV") OR sameas(units,"Wind_On") OR sameas(units,"Wind_Off"))) = 0;
loop(n0r,
    CapacityHist_RES(r,units,"2025")$((sameas(units,"Sol_PV") OR sameas(units,"Wind_On") OR sameas(units,"Wind_Off"))
                                        AND rtocall(r,n0r) AND sum(rtocall(r1,n0r), base_cap(units,r1,"2023")))
        = CapacityHist_RES(n0r,units,"2025") * base_cap(units,r,"2023") / sum(rtocall(r1,n0r), base_cap(units,r1,"2023")) ;
);
*CapacityHist_RES("NO0A","Wind_Off","2025") = CapacityHist_RES("NO","Wind_Off","2025");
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
*MaxEFLH("MaxEFLH",units,r,t)$(sameAs(units,"DH_Elec")) = 500;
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

*Assume a 20% more than current installed capacity to have some margin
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
*Loop(t,
*    max_potential(type,r,t)$(t.val gt yearbasis AND limit_type(type))=
*     (max_potential(type,r,"2050")-max_potential(type,r,"2023"))/5+max_potential(type,r,t-1));
Loop(t, max_potential(type,r,t)=max(max_potential(type,r,t),max_potential(type,r,t-1)));
*Assume infinite potential for CO2 storage unless fully modelled
max_potential("CO2_underground",r,t) = +inf;
CO2_Tran_costs(r,t) = 0;
$IFTHEN.CO2_included uelExist CO2
*Assume 3% of storage and scale for the size of power sector CCS in NS in all storage (~60% of powsec CCS and powsec CCS about 1/3 of all storage)
    max_potential("CO2_underground",r,t) = CO2store_param(r,"MaxCO2");
    max_CO2injection("CO2_underground",r,t) = 0.03 * CO2store_param(r,"MaxCO2") *0.2;
*    max_CO2injection("CO2_underground",r,lvl,t) = 0.03 * CO2store_potential(r,lvl) *0.2;
*    lvl_struct(r,"CO2_underground",lvl,t) = CO2store_potential(r,lvl);
*    lvl_struct(r,"CO2_underground",lvl,"Price",t) = 1;
    
$ENDIF.CO2_included

$IFTHEN.CO2_NOTincluded not uelExist CO2
    CO2_Tran_costs(r,t)$(rtocall(r,"NL") OR rtocall(r,"UK") OR rtocall(r,"DK") OR rtocall(r,"NO")) = 10;
    CO2_Tran_costs(r,t)$(rtocall(r,"BE") OR rtocall(r,"DE")) = 15;
    CO2_Tran_costs(r,t)$(rtocall(r,"FR")) = 20;
    CO2_Tran_costs(r,t)$(rtocall(r,"IT")) = 7;

$ENDIF.CO2_NOTincluded

*Potential for RES depending on price
lvl_struct(r,type,lvl,"Quantity",v)$lvl_type(type) = max_potential(type,r,v)/card(lvl);
*lvl_struct(r,type,lvl,"Price",t)=1+0.01*lvl.pos; //old
lvl_struct(r,type,lvl,"Price",v)$lvl_type(type) = sum(rtocall(r,n0r), invfac_sup(n0r,type,lvl,v));
*calculate the difference and avoid very small values
lvl_difPriceCurve(r,type,lvl,"Price",v) = lvl_struct(r,type,lvl,"Price",v)-1;
lvl_difPriceCurve(r,type,lvl,"Price",v)$(abs(lvl_difPriceCurve(r,type,lvl,"Price",v)) lt 0.01) = 0;

*Percentage of the potential of a resource reserved for non energy uses_________
resource_non_energy('Biomass') = 0.001;

*Penalty for slack______________________________________________________________
*Value of Lost Load
voll(sys,dist,r,t)$sysnode(sys,dist) = 3-0.1*sys.pos;
$if uelExist CO2
    voll(sys,dist,r,t)$(sysnode(sys,dist) AND SameAs(sys,"CO2")) = 500;

*Exogenous demand for carriers__________________________________________________
*Demand for energy sector is assumed to vary at the same rate as the industry consumption if data has not been provided
*Check if there are values in 2040 to see if data was provided at NUTS2 level
*input_dem(comm,r,t)$(sectodem(comm,'EnergySector') and dtocom(sys,comm) AND t.val eq 2023) = 0  AND sum((comm1)$(sectodem(comm1,'Industry') and dtocom(sys,comm1)),input_dem(comm1,n0r,t)) gt 0
*Add missing data for UK, based on https://view.officeapps.live.com/op/view.aspx?src=https%3A%2F%2Fassets.publishing.service.gov.uk%2Fmedia%2F6a69e449229c578debc1a84d%2FElectricity_since_1920.xlsx&wdOrigin=BROWSELINK
input_dem_original(comm,nr,t) = input_dem(comm,nr,t);

input_dem("DistLossElec","UK","2023") = 28680; //Estimated from Eurostat
input_dem("EnSecElec","UK","2023") = 5067; //Estimated from Eurostat
input_dem("EnSecHeat","UK","2023") = 3896; //from DUKES

*Adjest elec demands to match totals reported
input_dem(comm,nr,"2023")$(demnode("Elec_node",comm) AND rtocall(nr,"BE")) = 1.016 * input_dem(comm,nr,"2023");
input_dem(comm,nr,"2023")$(demnode("Elec_node",comm) AND rtocall(nr,"DK")) = 1.015 * input_dem(comm,nr,"2023");
input_dem(comm,nr,"2023")$(demnode("Elec_node",comm) AND rtocall(nr,"FR")) = 1.004 * input_dem(comm,nr,"2023");
input_dem(comm,nr,"2023")$(demnode("Elec_node",comm) AND rtocall(nr,"NL")) = 1.008 * input_dem(comm,nr,"2023");
input_dem(comm,nr,"2023")$(demnode("Elec_node",comm) AND rtocall(nr,"NO")) = 1.002 * input_dem(comm,nr,"2023");
input_dem(comm,nr,"2023")$(demnode("Elec_node",comm) AND rtocall(nr,"UK")) = 1.029 * input_dem(comm,nr,"2023");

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


*$ontext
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

*$offtext

$ontext
*One pattern
demtot(sys,dist,r,h,t) $sysnode(sys,dist)=sum(demnode(dist,comm),input_dem(comm,r,t))
   * sum((n0r)$rtocall(r,n0r),dem_patt(h,n0r))/sum((n0r,h1)$rtocall(r,n0r),fh(h1)*dem_patt(h1,n0r));
$offtext

**H2 demand adjustments
$IFTHEN.H2_included uelExist H2
*Adjust 2050 demand if this is lower than the one in 2045 as it does not make sense assume same increase as 2040-2045
    input_dem(comm,r,"2050")$(demnode("H2_node",comm) AND input_dem(comm,r,"2045") gt input_dem(comm,r,"2050"))
        = max(0, 2*input_dem(comm,r,"2045") - input_dem(comm,r,"2040"));

*Hourly Hydrogen demand assumed to be flat
    demtot(sys,dist,r,h,t) $(sysnode(sys,dist) AND t.val gt 2025 AND sameAs(sys,"H2")) = sum(demnode(dist,comm),input_dem(comm,r,t)) /8760;
$ENDIF.H2_included

**H2 demand adjustments
$IFTHEN.H2_included uelExist H2
**Adjust 2050 demand if this is lower than the one in 2045 as it does not make sense assume same increase as 2040-2045
*    demtot(sys,dist,r,h,"2050") $(sysnode(sys,dist) AND sameAs(sys,"H2")
*        AND (sum(demnode(dist,comm),input_dem(comm,r,"2045")) gt sum(demnode(dist,comm),input_dem(comm,r,"2050")))
*        ) =
*            max(0, 2*demtot(sys,dist,r,h,"2045") - demtot(sys,dist,r,h,"2040"));
$ENDIF.H2_included

**Calibrate demand in 2025
*For UK, based on data from https://assets.publishing.service.gov.uk/media/6a6a35c50ddb7e4831c629ed/DUKES_2026_Chapter_5.pdfC
*https://view.officeapps.live.com/op/view.aspx?src=https%3A%2F%2Fassets.publishing.service.gov.uk%2Fmedia%2F6a69e449229c578debc1a84d%2FElectricity_since_1920.xlsx&wdOrigin=BROWSELINK
demtot(sys,dist,r,h,"2025")$(sysnode(sys,dist) AND sameAs(sys,"ELEC") And not rtocall(r,"UK")) =
    demtot(sys,dist,r,h,"2023")
        * sum(rtocall(r,n0r), elec_FinalEnergy_annualHist(n0r,"2025"))/sum(rtocall(r,n0r), elec_FinalEnergy_annualHist(n0r,"2023"));
demtot(sys,dist,r,h,"2025")$(sysnode(sys,dist) AND sameAs(sys,"ELEC") And rtocall(r,"UK")) =
    demtot(sys,dist,r,h,"2023") * 280/274;
  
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

*Cross-border exchanges with other non-running regions
*** to fix exogenous imports
*netimports_exog(nr1,r,dist,t)=0;
*netimports_pat(nr1,r,dist,h)=1/8760;
*netimports_x(nr1,r,dist,h,t)$netimports_exog(nr1,r,dist,t)=
* netimports_pat(nr1,r,dist,h)*netimports_exog(nr1,r,dist,t);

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
*Do not allow for nuclear in Italy
utor(units,r)$(sameAs(units,"Nucl") AND rtoc(r,"IT")) = no;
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

**Clean parameters to reduce combinations
*loop(unit_type(units,type)$limit_type(type),
*    avail_plant(units,v,r,t)$(max_potential(type,r,t) eq 0) = no;
*);
*loop(input_units(units,v,comm)$limit_fuel(comm),
*    avail_plant(units,v,r,t)$(max_resource(comm,r,t) eq 0) = no;
*);

***Policy parameters
**Phase outs
*Add coal phase out (missing plants in tech_exo) -always year t+1-
avail_plant(units,v,r,t)$(avail_plant(units,v,r,t) AND rtocall(r,"BE") AND unit_type(units,"Solids") AND not(CCS(units)) AND t.val ge 2017) = 0;
avail_plant(units,v,r,t)$(avail_plant(units,v,r,t) AND rtocall(r,"DE") AND unit_type(units,"Solids") AND not(CCS(units)) AND t.val ge 2039) = 0;
avail_plant(units,v,r,t)$(avail_plant(units,v,r,t) AND rtocall(r,"DK") AND unit_type(units,"Solids") AND not(CCS(units)) AND t.val ge 2029) = 0;
avail_plant(units,v,r,t)$(avail_plant(units,v,r,t) AND rtocall(r,"FR") AND unit_type(units,"Solids") AND not(CCS(units)) AND t.val ge 2028) = 0;
avail_plant(units,v,r,t)$(avail_plant(units,v,r,t) AND rtocall(r,"IT") AND unit_type(units,"Solids") AND not(CCS(units)) AND t.val ge 2039) = 0;
avail_plant(units,v,r,t)$(avail_plant(units,v,r,t) AND rtocall(r,"NL") AND unit_type(units,"Solids") AND not(CCS(units)) AND t.val ge 2030) = 0;
avail_plant(units,v,r,t)$(avail_plant(units,v,r,t) AND rtocall(r,"NO") AND unit_type(units,"Solids") AND not(CCS(units)) AND t.val ge 2024) = 0;
avail_plant(units,v,r,t)$(avail_plant(units,v,r,t) AND rtocall(r,"UK") AND unit_type(units,"Solids") AND not(CCS(units)) AND t.val ge 2025) = 0;
*Nuclear
avail_plant(units,v,r,t)$(avail_plant(units,v,r,t) AND rtocall(r,"DE") AND unit_type(units,"Nuclear") AND not(CCS(units)) AND t.val ge 2024) = 0;
**Tech moratoriums
*Nuclear
avail_plant(units,v,r,t)$(avail_plant(units,v,r,t) AND (rtocall(r,"DE") OR rtocall(r,"DK") OR rtocall(r,"NO"))
                            AND sameAs(units,"Nucl") AND v.val ge 2025) = 0;
*Coal (solids); do not allow CCS in NS
avail_plant(units,v,r,t)$(avail_plant(units,v,r,t) AND unit_type(units,"Solids") AND not(CCS(units)) AND v.val ge 2025) = 0;
avail_plant(units,v,r,t)$(avail_plant(units,v,r,t) AND unit_type(units,"Solids") AND CCS(units) AND v.val ge 2025) = 0;
*Oil
avail_plant(units,v,r,t)$(avail_plant(units,v,r,t) AND unit_type(units,"Oil") AND elec_units(units) AND v.val ge 2025) = 0;
avail_plant(units,v,r,t)$(avail_plant(units,v,r,t) AND unit_type(units,"Oil") AND DH(units) AND v.val ge 2030) = 0;
**Other
*CCS only possible after 2030
avail_plant(units,v,r,t)$(avail_plant(units,v,r,t) AND CCS(units) AND v.val le 2025) = 0;

**Emission cap
$if %NUTS0BIND%=="0"  pCO2Pol("MaxCO2",nr,t)$(n0(nr) or r(nr))=99999;
*pCO2Pol("MaxCO2","IT","2030") = 33;
*pCO2Pol("MaxCO2","IT","2050") = 0;

**Import dependency
maximpdem(sys,n0r) = 0;
maximpdem("ELEC",n0r) = 0.3;

minprod(sys,r) = 0;
$IFTHEN.H2_included uelExist H2
    maximpdem("H2",n0r) = 0.5;
    maximpdem("H2",n0r)$(sameAs(n0r,"DE") OR sameAs(n0r,"FR") OR sameAs(n0r,"UK") Or sameAs(n0r,"IT")) = 0.3;
    
    minprod("H2",r) = 0.3;
$ENDIF.H2_included

$IFTHEN.CO2_included uelExist CO2
*    maximpdem("CO2",n0r) = 0.5;
*    maximpdem("CO2",n0r)$(sameAs(n0r,"DK") OR sameAs(n0r,"NL") OR sameAs(n0r,"UK") Or sameAs(n0r,"NO")) = 0.3;      
$ENDIF.CO2_included 

**Data for interconnector costs
*Assume a cost of 1 mEUR/GW-km or mEUR/MtCO2
*Now uploaded from Excel
*capex_trans(sys,comm)$(sysdist(sys,comm) AND sameAs(sys,"ELEC")) = 1;
*$if uelExist H2
*    capex_trans(sys,comm)$(sysdist(sys,comm) AND sameAs(sys,"H2")) = 0.6 ;
*$if uelExist CO2
*    capex_trans(sys,comm)$(sysdist(sys,comm) AND sameAs(sys,"CO2")) = 0.9;
*
**Assume a cost of 2 eur/MWh = 0.002 MEUR/GWh for electricity transmission    
*varcost_trans(sys,comm)$(sysdist(sys,comm) AND sameAs(sys,"ELEC")) = 2/1000;

*Adjust offshore and DC cables costs
*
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
*base_cap_t(units,r,v,t)$(avail_plant(units,v,r,t) and v.val eq 2023 AND t.val ge 2025 AND input_units(units,t,"Solids") AND rtoc(r,"UK"))
*    = 0;
*Scale gas and coal capacities to historic 2025 values. If value in 2025 is higher than value in 2023, keep same capacity, otherwise adjust
loop((n0r,comm)$(sameAs(comm,"Solids") OR sameAs(comm,"NatGas")),

    base_cap_t(units,r,v,t)$(avail_plant(units,v,r,t) and v.val eq 2023 AND t.val eq 2025 AND elec_units(units)
                                AND input_units(units,t,comm) AND rtoc(r,n0r))
        = base_cap_t(units,r,v,"2023") *
            min(1,
                capexo_fuel(n0r,comm,t)
                    /sum((units1,r1)$(input_units(units1,"2025",comm) AND rtoc(r1,n0r) AND elec_units(units1)), base_cap_t(units1,r1,"2023","2023"))
            
            );
);
*Make sure that coal and gas base capacities are lower after 2025 (consistency between imposed capacity and obsolescence calculated previously)
base_cap_t(units,r,v,t)$(avail_plant(units,v,r,t) and v.val eq 2023 AND t.val ge 2030 AND (input_units(units,t,"Solids") OR input_units(units,t,"NatGas")))
    = min(base_cap_t(units,r,v,t), base_cap_t(units,r,v,"2025"));

*Redefine sizes in 2023. Use the same as the ones in 2025
techdata_units(units,"2023",r,"Size")$(techdata_units(units,"2023",r,"Size") gt 0) = techdata_units(units,"2025",r,"Size");
techdata_units("Nucl",v,r,"Size")$(nuc_capadd(r,v) gt 0) = nuc_capadd(r,v);

*$stop
**

*Exogenous capacity additions based on gas database from https://beyondfossilfuels.org/gas/
loop((n0r,comm)$(sum(nr, capexo_fuel(nr,comm,"2025")) gt 0),
    exo_capadd(units,r,"2025")$(input_units(units,"2025",comm) AND rtoc(r,n0r) AND (elec_units(units) OR stor(units)) AND not(CCS(units)) AND capexo_fuel(n0r,comm,"2025") gt 0)
        = max(0, capexo_fuel(n0r,comm,"2025") - sum((units1,r1)$(input_units(units1,"2025",comm) AND rtoc(r1,n0r) AND (elec_units(units1) OR stor(units1))), base_cap_t(units1,r1,"2023","2025")))
            * base_cap_t(units,r,"2023","2025")
                / sum((units1,r1)$(input_units(units1,"2025",comm) AND rtoc(r1,n0r) AND (elec_units(units1) OR stor(units1))), base_cap_t(units1,r1,"2023","2025"));
);
*Avoid very small additions
exo_capadd(units,r,"2025")$(exo_capadd(units,r,"2025") lt 0.001) = 0;

*Define maximum capacity additions in the future (2035-2050)
Max_capadditions(sys,dist,n0r,type,v)$(sysnode(sys,dist) AND sameAs(sys,"ELEC") AND v.val ge 2035 AND (sameAs(type,"Gas") OR sameAs(type,"Biomass")))
    = 0.5 * sum(r$rtoc(r,n0r),
        sum((units) $(unit_type(units,type) and sum(comm$((dist_comm(dist,comm)=-1) AND output_units(units,v,comm)), 1) gt 0),
            base_cap_t(units,r,"2023","2023")
    ));

**Some manual corrections
*Adjust fuel prices from EUR2018 to EUR2023
fuel_price(comm,n0r,t) = 1.22*fuel_price(comm,n0r,t);

*Historic fuel prices
fuel_price("NatGas",n0r,"2023") = 0.038;
fuel_price("NatGas",n0r,"2025") = 0.036;


**---------------------------------
*Calibration North Sea (NS)
*fuel_price("Solids",n0r,"2023") = 0.015;
*fuel_price("Solids",n0r,"2025") = 0.013;
fuel_price("NatGas","BE","2030") = fuel_price("NatGas","NL","2030"); //in current prices, BE has very low, assume same as NL

*Operation
MaxEFLH("MaxEFLH","Nucl",r,t)$(rtoc(r,"BE") AND t.val eq 2025) = 0.73*8760; //based on https://world-nuclear.org/information-library/country-profiles/countries-a-f/belgium
MaxEFLH("MaxEFLH","Nucl",r,t)$(rtoc(r,"FR") AND t.val eq 2023) = 5170; //based on 2024
MaxEFLH("MaxEFLH","Nucl",r,t)$(rtoc(r,"FR") AND t.val ge 2025) = 5730; //based on 2024
MaxEFLH("MaxEFLH","Nucl",r,t)$(rtoc(r,"UK") AND t.val eq 2023) = 5740; //based on UK official data and our capacities
MaxEFLH("MaxEFLH","Nucl",r,t)$(rtoc(r,"UK") AND t.val eq 2025) = 4000; //based on UK official data and our capacities

MaxEFLH("MaxEFLH",units,r,t)$(rtoc(r,"DE") AND t.val le 2025 AND input_units(units,t,"Solids") AND elec_units(units)) = 3000; //
*MaxEFLH("MaxEFLH",units,r,t)$(rtoc(r,"DE") AND t.val le 2025 AND input_units(units,t,"Solids") AND elec_units(units)) = 1.5*MaxEFLH("MaxEFLH",units,r,t); //
MaxEFLH("MaxEFLH",units,r,t)$(rtoc(r,"NL") AND t.val le 2025 AND input_units(units,t,"Solids") AND elec_units(units)) = 1.1*MaxEFLH("MaxEFLH",units,r,t);  //
MaxEFLH("MaxEFLH",units,r,t)$(rtoc(r,"UK") AND t.val le 2025 AND input_units(units,t,"Solids") AND elec_units(units)) = 0.6*MaxEFLH("MaxEFLH",units,r,t); //
*MaxEFLH("MaxEFLH",units,r,t)$(rtoc(r,"DE") AND t.val eq 2025 AND input_units(units,t,"Solids") AND elec_units(units)) = 1.2*MaxEFLH("MaxEFLH",units,r,t); //

MaxEFLH("MaxEFLH",units,r,t)$(rtoc(r,"BE") AND t.val eq 2023 AND input_units(units,t,"NatGas") AND elec_units(units)) = 0.65*MaxEFLH("MaxEFLH",units,r,t); //
MaxEFLH("MaxEFLH",units,r,t)$(rtoc(r,"BE") AND t.val eq 2025 AND input_units(units,t,"NatGas") AND elec_units(units)) = 0.40*MaxEFLH("MaxEFLH",units,r,t); //based on 2024
MaxEFLH("MaxEFLH",units,r,t)$(rtoc(r,"DE") AND t.val eq 2023 AND input_units(units,t,"NatGas") AND elec_units(units)) = 0.6*MaxEFLH("MaxEFLH",units,r,t); //
MaxEFLH("MaxEFLH",units,r,t)$(rtoc(r,"DE") AND t.val eq 2025 AND input_units(units,t,"NatGas") AND elec_units(units)) = 0.5*MaxEFLH("MaxEFLH",units,r,t); //
*MaxEFLH("MaxEFLH",units,r,t)$(rtoc(r,"DK") AND t.val eq 2025 AND input_units(units,t,"NatGas") AND elec_units(units)) = 1.2*MaxEFLH("MaxEFLH",units,r,t); //
MaxEFLH("MaxEFLH",units,r,t)$(rtoc(r,"FR") AND t.val eq 2023 AND input_units(units,t,"NatGas") AND elec_units(units)) = 0.8*MaxEFLH("MaxEFLH",units,r,t); //
MaxEFLH("MaxEFLH",units,r,t)$(rtoc(r,"FR") AND t.val eq 2025 AND input_units(units,t,"NatGas") AND elec_units(units)) = 0.6*MaxEFLH("MaxEFLH",units,r,t); //
MaxEFLH("MaxEFLH",units,r,t)$(rtoc(r,"NL") AND t.val eq 2023 AND input_units(units,t,"NatGas") AND elec_units(units)) = 0.95*MaxEFLH("MaxEFLH",units,r,t); //
MaxEFLH("MaxEFLH",units,r,t)$(rtoc(r,"NL") AND t.val eq 2025 AND input_units(units,t,"NatGas") AND elec_units(units)) = 0.9*MaxEFLH("MaxEFLH",units,r,t); //
MaxEFLH("MaxEFLH",units,r,t)$(rtoc(r,"NO") AND t.val eq 2025 AND input_units(units,t,"NatGas") AND elec_units(units)) = 1.2*MaxEFLH("MaxEFLH",units,r,t); //
MaxEFLH("MaxEFLH",units,r,t)$(rtoc(r,"UK") AND t.val eq 2023 AND input_units(units,t,"NatGas") AND elec_units(units)) = 0.62*MaxEFLH("MaxEFLH",units,r,t); //
MaxEFLH("MaxEFLH",units,r,t)$(rtoc(r,"UK") AND t.val eq 2025 AND input_units(units,t,"NatGas") AND elec_units(units)) = 0.51*MaxEFLH("MaxEFLH",units,r,t); //
*MaxEFLH("MaxEFLH",units,r,t)$(rtoc(r,"UK") AND t.val ge 2030 AND input_units(units,t,"NatGas") AND elec_units(units)) = 1.0*MaxEFLH("MaxEFLH",units,r,t); //

MaxEFLH("MaxEFLH",units,r,t)$(rtoc(r,"DE") AND t.val eq 2025 AND input_units(units,t,"Biomass") AND elec_units(units)) = 1*MaxEFLH("MaxEFLH",units,r,t); //
*MaxEFLH("MaxEFLH",units,r,t)$(rtoc(r,"UK") AND t.val eq 2023 AND input_units(units,t,"Biomass") AND elec_units(units)) = MaxEFLH("MaxEFLH",units,r,t); //
MaxEFLH("MaxEFLH",units,r,t)$(rtoc(r,"NL") AND t.val le 2025 AND input_units(units,t,"Biomass") AND elec_units(units)) = 1.2*MaxEFLH("MaxEFLH",units,r,t); //

MaxEFLH("MaxEFLH",units,r,t)$(rtoc(r,"DK") AND t.val eq 2023 AND input_units(units,t,"Oil") AND elec_units(units)) = 1.0*MaxEFLH("MaxEFLH",units,r,t); //
MaxEFLH("MaxEFLH",units,r,t)$(rtoc(r,"FR") AND t.val eq 2023 AND input_units(units,t,"Oil") AND elec_units(units)) = 2*MaxEFLH("MaxEFLH",units,r,t); //

*region dependent
MaxEFLH("MaxEFLH",units,r,t)$(sameAs(r,"DK01") AND t.val eq 2023 AND input_units(units,t,"Oil") AND elec_units(units)) = 1.2*MaxEFLH("MaxEFLH",units,r,t); //

*Define minimum operating hours
MinEFLH(units,v,r,t)$avail_plant(units,v,r,t) = 0;

*Ensure hydro generation does not change much
MinEFLH(units,v,r,t)$(avail_plant(units,v,r,t) AND sameAs(units,"Lakes")) = 0.8*MaxEFLH("MaxEFLH","Lakes",r,t);

*Min generation to improve calib
MinEFLH(units,v,r,t)$(avail_plant(units,v,r,t) AND sameAs(units,"CHP_Oil") AND rtoc(r,"DE") AND t.val ge 2023 AND t.val le 2025) = 3000;
*MinEFLH(units,v,r,t)$(avail_plant(units,v,r,t) AND input_units(units,t,"Solids") AND rtoc(r,"DE") AND t.val ge 2023 AND t.val le 2025) = 2000;
MinEFLH(units,v,r,t)$(avail_plant(units,v,r,t) AND input_units(units,t,"Solids") AND rtoc(r,"DE") AND CHP(units) AND t.val ge 2023 AND t.val le 2030) = 2000;
MinEFLH(units,v,r,t)$(avail_plant(units,v,r,t) AND input_units(units,t,"Oil") AND rtoc(r,"UK") AND t.val ge 2023 AND t.val le 2025) = 1000;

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
Biomass_PowsecShare("DE",t)$(t.val ge 2030) = 140000 / sum(rtoc(r,"DE"), max_resource("Biomass",r,t));


**--------
*Sanity checks
*max 1 and avoid very small values
capacity_factor(units,v,r,h) = min(1, capacity_factor(units,v,r,h));
capacity_factor(units,v,r,h)$(capacity_factor(units,v,r,h) le 1e-3) = 0;
MaxEFLH("MaxEFLH",units,r,t) = min(8760, MaxEFLH("MaxEFLH",units,r,t));
MinEFLH(units,v,r,t)$avail_plant(units,v,r,t) = min(0.8*MaxEFLH("MaxEFLH",units,r,t), MinEFLH(units,v,r,t));

*$stop
***--------------------------------
**Tests
*techdata_units(units,v,r,"Capital")$(sameAs(units,"Geo_Plant")) = 2*techdata_units(units,v,r,"Capital");
*pCO2Pol('CarbonPrice',"IT",t)$(t.val ge 2030) = 2*pCO2Pol('CarbonPrice',"IT",t);
*MinEFLH(units,r,t)$(sameAs(units,"Gas_CCGT") AND t.val eq 2023) = 100;
*fuel_price("NatGas",n0r,t) = 2*fuel_price("NatGas",n0r,t);
*fuel_price("NatGas",n0r,t)$(t.val ge 2030) = fuel_price("NatGas",n0r,t)*3;
*fuel_price("Biomass","DE",t)$(t.val ge 2030) = 2*fuel_price("Biomass","DE",t);

$if %NUTS0BIND%=="0"  cap_nuts0(type,nr,t_all)=0;

