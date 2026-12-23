

*$onText
*Accelerated coal phase out in DE (0 in 2035, value in 2030 from https://beyondfossilfuels.org/data/coal-power-tracker/#coal-capacity)
base_cap_t(units,r,v,t)$(avail_plant(units,v,r,t) and v.val eq 2023 AND t.val eq 2035 AND input_units(units,t,"Solids") AND rtoc(r,"DE"))
    = 0;
base_cap_t(units,r,v,t)$(avail_plant(units,v,r,t) and v.val eq 2023 AND t.val eq 2030 AND input_units(units,t,"Solids") AND rtoc(r,"DE"))
    = base_cap_t(units,r,v,"2025") * 23.3/32.3;

*$offText

*lvl_struct(r,type,lvl,"Price",v)$(lvl_type(type) AND v.val eq 2030) = 0.9 * lvl_struct(r,type,lvl,"Price",v);
*lvl_struct(r,type,lvl,"Price",v)$(lvl_type(type) AND v.val ge 2035) = 0.8 * lvl_struct(r,type,lvl,"Price",v);
**Ensure it decreases
*loop(v,
*lvl_struct(r,type,lvl,"Price",v)$(v.val ge 2030) = min(lvl_struct(r,type,lvl,"Price",v-1), lvl_struct(r,type,lvl,"Price",v));
*
*);

*pCO2Pol("MaxCO2","BE","2045") = 3;
*pCO2Pol("MaxCO2","DE","2045") = 0;
*pCO2Pol("MaxCO2","DK","2045") = 0;
*pCO2Pol("MaxCO2","FR","2045") = 6;
*pCO2Pol("MaxCO2","NL","2045") = 3;
*pCO2Pol("MaxCO2","NO","2045") = 0;
*pCO2Pol("MaxCO2","UK","2045") = 5;
*pCO2Pol("MaxCO2",n0r,"2050") = 0;

pCO2Pol("MaxCO2","DK",t)$(t.val ge 2030) = 2;
pCO2Pol("MaxCO2","NO",t)$(t.val ge 2030) = 1;

pCO2Pol("MaxCO2","BE","2030") = 6;
pCO2Pol("MaxCO2","DE","2030") = 110;
pCO2Pol("MaxCO2","FR","2030") = 17;
pCO2Pol("MaxCO2","NL","2030") = 17;
pCO2Pol("MaxCO2","UK","2030") = 25;

pCO2Pol("MaxCO2","BE","2035") = 2;
pCO2Pol("MaxCO2","DE","2035") = 45;
pCO2Pol("MaxCO2","FR","2035") = 6;
pCO2Pol("MaxCO2","NL","2035") = 10;
pCO2Pol("MaxCO2","UK","2035") = 15;

pCO2Pol("MaxCO2",n0r,t)$(t.val ge 2040) = 0;
*$stop