*Assume progressive coal phase-out
*value in 2030 from https://beyondfossilfuels.org/data/coal-power-tracker/#coal-capacity, value in 2035 estimated as half of 2030's
base_cap_t(units,r,v,t)$(avail_plant(units,v,r,t) and v.val eq 2023 AND t.val eq 2030 AND input_units(units,t,"Solids") AND rtoc(r,"DE"))
    = base_cap_t(units,r,v,"2025") * 23.3/32.3;
base_cap_t(units,r,v,t)$(avail_plant(units,v,r,t) and v.val eq 2023 AND t.val eq 2035 AND input_units(units,t,"Solids") AND rtoc(r,"DE"))
    = base_cap_t(units,r,v,"2030") * 1/2;

lvl_struct(r,type,lvl,"Price",v)$(lvl_type(type) AND v.val eq 2030) = 1.2 * lvl_struct(r,type,lvl,"Price",v);
lvl_struct(r,type,lvl,"Price",v)$(lvl_type(type) AND v.val ge 2035) = 1.1 * lvl_struct(r,type,lvl,"Price",v);
*Ensure it decreases
loop(v,
*lvl_struct(r,type,lvl,"Price",v)$(v.val ge 2030) = min(lvl_struct(r,type,lvl,"Price",v-1), lvl_struct(r,type,lvl,"Price",v));

);



*Define REN value as zero
renValue_e(n0r,t)$(not(sameAs(n0r,"DK"))) = 0.5 * renValue_e(n0r,t);
renValue_e(n0r,t)$(sameAs(n0r,"DK")) = 0.5 * renValue_e(n0r,t);
renValue_ebio(n0r,t) = 0.5 * renValue_ebio(n0r,t);
renValue_h(n0r,t) = 0.5 * renValue_h(n0r,t);

*pCO2Pol("MaxCO2","BE",t)$(t.val ge 2030) = 8;
*pCO2Pol("MaxCO2","DE",t)$(t.val ge 2030) = 150;
*pCO2Pol("MaxCO2","DK",t)$(t.val ge 2030) = 2;
*pCO2Pol("MaxCO2","FR",t)$(t.val ge 2030) = 23;
*pCO2Pol("MaxCO2","NL",t)$(t.val ge 2030) = 25;
*pCO2Pol("MaxCO2","NO",t)$(t.val ge 2030) = 1;
*pCO2Pol("MaxCO2","UK",t)$(t.val ge 2030) = 60;

pCO2Pol("MaxCO2","BE","2045") = 3;
pCO2Pol("MaxCO2","DE","2045") = 20;
pCO2Pol("MaxCO2","FR","2045") = 6;
pCO2Pol("MaxCO2","NL","2045") = 3;
pCO2Pol("MaxCO2","UK","2045") = 5;

*Climate neutrality by 2050
pCO2Pol("MaxCO2",n0r,t)$(t.val ge 2050) = 0;


*$stop