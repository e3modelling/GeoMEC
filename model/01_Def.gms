$title Geolocation Multi-Energy Carrier Model at NUTS2 Regional Level
$title GeoMEC � 2025 by E3Modelling is licensed under GNU AGPL 3.0

$title  Definitions and input data
$onText
Script to define sets, maps and parameters
$offText

Sets
  nr                                    NUTS regions
  n0(nr)                                NUTS0 regions - countries
  n0r(nr)                               Running countries
  n2r(nr)                               NUTS2 regions
  r(nr)                                 running regions
  rtot(nr)                              running regions NUTS0 and NUTS2
  rcoastal(nr)                          NUTS2 regions having a border with a coastline
  rports(nr)                            NUTS2 regions having a port
  rtocall(nr,nr)                        Mapping of all NUTS regions
  rtoc(nr,nr)                           Mapping of NUTS2 regions to countries
  bz                                    ENTSO-E bidding zones
  bzconn(bz,bz)                         All connections between bidding zones
  cbconn(bz,bz)                         International cross border bidding zone connection
  nrtobz(nr,bz)                         Mapping of nuts2 regions in each bidding zone
  comm                                  commodity
  prim(comm)                            Primary resource                                        
  sec(comm)                             Secondary-transformed commodities
  dem(comm)                             Final demand commodities
  los(comm)                             T&D losses in energy commodities
  fuel(comm)                            Fuels commodities
  limit_fuel(comm)                      Type of fuel with restricted availability
  sys                                   Overal system
  dtocom(sys,comm)                      Mapping of demand commodity and the system they belong to
  transport                             way of transporting commodity
  ctotrans(sys,transport)               Mapping of commodity and transportation
  dem_sec                               Demand sectors
  sectocom(dem_sec,sys)                 Mapping of demand sectors to systems
  units                                 All units
  t_all                                 all years
  t(t_all)                              years
*  t5nd(t_all)                          Running years in 5 years step
  dist                                  Distribution nodes
  gridcomm(dist,comm)                   Commodities transported through the crossborder grid
  demnode(dist,comm)                    Demand connected to distribution node
  sysdist(sys,comm)                     cross border tradable commodities of sys
  stordist(dist,units,comm)             Mapping of commodities with distribution nodes
  sysnode(sys,dist)                     Mapping of systen abd distribution nodes
  sectodem(comm,dem_sec)                Mapping of demand arcs and sectors
  h_all                                 Representative intra-year segments (6 segments per typical day) plus annual
  h(h_all)                              Representative intra-year segments (6 segments per typical day)
  hour24                                   Hours per day
  day                                   Representative days
  maphday(h_all,day)                    Mapping of representative segments to days
  type                                  Unit type
  limit_type(type)                      Type of unit which have restricted potential
  unit_type(units,type)                 Mapping of the different units and their types
  i_pri(units,comm)                     primary input commmodity
  i_sec(units,comm)                     secondary input commodity
  i_thi(units,comm)                     third input commodity
  o_pri(units,comm)                     primary ouput commmodity
  o_sec(units,comm)                     secondary output commodity
  o_thi(units,comm)                     third output commodity
  lvl                                   Supply levels in non-linear cost-supply curves
  tplabels                              Auxiliary labels to read tech_plant input data
  ancillary_all(tplabels)               Categories of ancillary services
  ancillary_up(ancillary_all)           Upward ancillary services
  ancillary_down(ancillary_all)         Downward ancillary services
  ancillary(ancillary_all)              Subset of ancillary services actually used in the model
  unit2ancillary(units,ancillary_all)       Mapping of units and their corresponding ancillary services

  topo(nr,nr)                           Mapping of regions which are interconnected (Crossborder connections)
  link                                  set with the names of the cross border connections
  linkcy(link,nr,nr)                    Mapping of each link with the regions it connects oriented from first to second

  comm_link(sys,comm,link)              commodity carried by a cross-border network
  syslink(link,sys)                     linkages used for cross border exchanges within a system
  grid(sys,comm,link,nr,nr)             Network of each commodity traded for each of the systems
  onshorepipes(nr,nr)                   Gas network onshore connections
  offshorepipes(nr,nr)                  Gas network offshore connections  
  gas_network(nr,nr)                    Gas network topology - used to constraint links in CO2 network
  H2_refgrid(nr,nr)                     H2 reference grid 
  dem_map(sys,dist,comm,dem_sec)        Demand mapping for each of the sectors and systems
  lvl_type(type)                        Unit types with cost-supply curves  
  idlines                               Interconnector id
  idlines_e(idlines)                               Interconnector id for electricity
  idlines_h(idlines)                               Interconnector id for h2
  idlines_co2(idlines)                               Interconnector id for h2
  maplines(sys,comm,idlines,nr,nr)      Mapping for interconnectors
  comm_lines(sys,comm,idlines)          Commissioned interconnectors
  comm_lines_crossborder(sys,comm,idlines)          Commissioned interconnectors cross-border
  lines_links_h2(nr,nr,idlines)        
  lines_links_co2(nr,nr,idlines)

  kactAC(idlines)                       AC interconnector id
  kactDC(idlines)                       DC interconnector id
  offshore_elec_lines(idlines)    Offshore electricity power lines
  energy_commodities(comm)              Commodities excluding CO2 which can be treated separately
  
    subsec                              Industry subsectors

;
alias   (nr,nr1), (r,r1), (bz, bz1), (n0r,n0r1),
        (units,units1), (h,h1),
        (t,t1), (t_all,t_all1,v,v1),
        (comm,comm1), (lvl,lvl1), (link,link2),
        (idlines,idlines2);

Set
*Dynamic sets___________________________________________________________________
  input_units(units,v,comm)            Mapping of units and input commodities
  output_units(units,v,comm)           Mapping of units and output commodities
  elec_output(units,v,comm)            Electricity output of units
  heat_output(units,v,comm)            Heat output of units
  utov(units,v)                        Mapping of units and vintages
  utor(units,nr)                        Mapping of units and regions
  stor(units)                          Storage Units
  elec_units(units)                    Units generating electricity
  int(units)                           Intermittent units
  DH(units)                            District heating - heat only- units
  CHP(units)                           CHP units - electricty and heat cogeneration
  CCS(units)                           CCS units - electricity with CCS units
  Trafo(units)                         Transformation units
  Bio(units)                           Biomethane production units
  PtoX(units)                          Power-to-X production units
  ancil_units(units)                   Units providing ancillary services
  uc_units(units)                      Units with constraints in unit commitment
  no_uc_units(units)                   Units withouth constraints in unit commitment

;

Scalar
  yearbasis                            Base year                       /2023/
  tper                                 Time step                       /5/
  sd_rate                              Social discount rate            /0.02/
  interest_rate                        Interest rate                   /0.08/
;

* _________________________________ Input data parameters ______________________
Parameters
*Main RES parameters_______________ ____________________________________________
  RES(units,comm)                      Reference energy system (incindence matrix) to map the inputs and outputs of each unit
  dist_comm(dist,comm)                 Mapping of distribution nodes and their inputs and outputs
  fh(h)                                Annual frequency of a representative hour
  fd(day)                              Annual frequency of a representative day
  hoursperday                           Number of hours per day
*Parameters to read data from Excel ____________________________________________
 techdata_units(units,v,nr,tplabels)   Technology data of plants 
 techdata_exog(units,v,nr,tplabels)    Technology data of plants
 tech_data_trans_all(sys,v,tplabels)         Generic Technology data of tranport tech
 renValue_e(nr,t_all)                  Renewable value for electricity generation produced by RES (except Biomass) [Euros per KWhelec]
 renValue_ebio(nr,t_all)               Renewable value for electricity generation produced by Biomass plants [Euros per KWhelec]
 renValue_h(nr,t_all)                  Reneable value for steam-heat generation produced by RES [Euros per KWhth]
 sec2prim_hist(nr,comm)                 Historic sec2prim ratio in CHP
 grosseffCHP_hist(nr,comm)                 Historic gross efficiency in CHP
 fuel_price(comm,nr,t_all)             Fuel price [EUR\kWh]
*    demsector(sys,dem_sec,r,h,t)        Total demand per sector of commodity
  base_dem(comm,nr,t_all)              Demand for energy carriers for the base year [GWh\GtCO2]
  input_dem(comm,nr,t_all)             Demand for energy carriers for all horizon years [GWh\GtCO2]
  input_dem_original(comm,nr,t_all)             Demand for energy carriers for all horizon years [GWh\GtCO2]
  elec_FinalEnergy_annualHist(nr,t_all) Historic electricity demand [GWh]
  demsector(sys,dem_sec)               Total demand per sector of commodity dummy values
  capfac_ann(units,v,nr)               Annual capacity factor for the base year [%]
  capacity_factor(units,v,nr,h)        Capacity factor of the different technologies for each time segment
  dem_patt(h_all,nr)                   Hourly demand pattern at NUTS [%]
  dem_transelec_patt_allh(hour24<)              Hourly transport electricity demand pattern for 24h [%]
  dem_transelec_patt(h)              Hourly transport electricity demand pattern [%]
  dem_build_patt(sys,h,nr)                 Hourly building elec-heat demand pattern [%]
  pv_capfac_h(h_all,nr)                Hourly capacity factor for PV at NUTS2 [%]
  wo_capfac_h(h_all,nr)                Hourly capacity factor for onshore wind at NUTS2 [%]
  wf_capfac_h(h_all,nr)                Hourly capacity factor for offshore wind at NUTS2 [%]
  CO2store_param(nr,tplabels)          CO2 storage parameters
  CO2store_potential(nr,lvl)       Variable costs for different traps
  CO2store_varnonfuelcost(nr,lvl)       Variable costs for different traps
  H2_refgrid_param(nr,nr,tplabels)               H2 reference grid parameters
  ind_demand_totals(sys,subsec<,nr,t_all)   Industry subsectors elec demand [GWh]
  otherind_demand(sys,nr,t_all)        Other (remaining) industry elec demand [GWh]
  elec_ind_demand_patt_allh(nr,hour24,subsec)    Industry subsec elec profiles
  elec_ind_demand_patt(nr,h,subsec)    Industry subsec elec profiles 
*Plants parameters______________________________________________________________
  base_cap(units,nr,v)                 Base capacity of unit in each region [GW\GtCO2]
  base_cap_type(type,nr,v)                 Base capacity by unit type in each region [GW\GtCO2]
  base_cap_t(units,nr,v,t_all)            Base capacity still available in the future [GW\GtCO2]
  exo_capadd(units,nr,v)                Exogenous capacity additions [GW]
  ramp_up(units,nr,v)                     ramp up time [GW\h]
  ramp_down(units,nr,v)                   ramp down time [GW\h]
  min_uptime(units,nr,v)                  minimum uptime [hours]
  min_downtime(units,nr,v)                minimum dowtime [hours]
*Policy Parameters______________________________________________________________
  avail_plant(units,v,nr,t_all)         Parameter which evaluates if a plant with vintage c exists in year y and region r
  surv_plant(units,v,nr,t_all)            Technical survival of an unit in a year  [0\1]
  surve_plant(units,v,nr,t_all)           Economical survival of an unit in a year [0\1]
  avail_trans(sys,comm,v,t_all)              Parameter which evaluates if transmission built in v exists in year t
  surve_trans(sys,comm,v,t_all)           Economical survival of transmission [0\1]
  emission_factor(units,v,nr,comm,t_all)  Emissions factor  [tCO2\kWh fuel]
  annuity_factor(units,v,nr,t_all)        Annual equivalent of a unit of investment
  annuity_factor_trans(sys,comm,v,t_all)        Annual equivalent of transmission investment investment
  pCO2Pol(tplabels,nr,t_all)             Parameter with CO2 emissions data
  import_price(sys)                    Import price for the imports [EUR\kWh]
  voll(sys,dist,nr,t_all)               Value of Lost Load - used for load cuts  [EUR\kWh]
  resource_non_energy(comm)
  cap_nuts0(type,nr,t_all)             Installed capacity by plant type from the NUTS0 models [GW\GtCO2]
  maximpdem(sys,n0r)                    Maximum import dependency [--]
  minprod(sys,nr)                       Maximum production [--] - only used for H2
*Load parameters________________________________________________________________
  load(sys,dist,h_all,t_all)            Total demand for energy carriers  [GWh\GtCO2]
  reg_ratio(sys,dist,nr,t_all)        ratio of total demand for each region [%]
*Time slices____________________________________________________________________
  first(h)                             First hour of each day
  last(h)                              Last hour of each day
  tmax                                  Last year
*Dynamic Parameters_____________________________________________________________
  demand(sys,dist,nr,h_all)            load pattern              [%]
  demtot(sys,dist,nr,h_all,t_all)      hourly demand per distribution node per year  [GW - GtCO2]
  lostot(sys,dist,nr,h_all,t_all)      hourly T&D losses per distribution node per year  [GW - GtCO2]
  charge_stor(sys,dist,units,comm)     Connection between the dist. nodes y the commodity arcs which charge storage systems [0\1]
  discharge_stor(sys,dist,units,comm)  Set of the commodities belonging to a system which charge a storage system [0\1]
  charge_comm(units,comm)              Mapping of storage units and their charging commodities (input) [0\1]
  discharge_comm(units,comm)           Mapping of storage units and their charging commodities (input) [0\1]
  generation(sys,dist,units,v,comm)    Set of generation commodities for each of the distribution nodes [0\1]

*Infrastrucure parameters ______________________________________________________
  lines_links(nr,nr,link,idlines,tplabels)          Transmission line parameter for electricity grid
  lines_param(sys,comm,idlines,nr,nr,tplabels)      Transmisssion lines parameters
  tech_data_trans(sys,comm,v,idlines,nr,nr,tplabels)         Technology data of tranport tech
  Net(idlines,nr,t_all)                             Parameter indicating direction of line
  omega(idlines,idlines2,t_all)                     Omega parameter for DC linear power flow
  netimports_bz(bz,bz,dist,h_all,t_all)             Exogenous hourly cross-border flows between ENTSO-E bidding zones [GW]
  proj_netimports_bz(bz,bz,t_all)                   Projection of annual net-imports between ENTSO-E bidding zones [GWh]
  netimports_exog(nr,nr,dist,h_all,t_all)           Exogenous hourly cross-border flows with other regions from NUTS0 models [GW]
  nuts2_distance(nr,nr)                             Distance between (centroids of) adjacent nuts [km]
  CapacityHist_RES(nr,units,t_all)                  Historic installed capacity
  nuc_basecap_t(nr,t_all)                           Evolution of nuclear base capacity [GW]
    nuc_capadd(nr,t_all)                            Nuclear (exogenous) capacity additions [GW]
    capexo_fuel(nr,comm,t_all)                      Exogenous capacity per fuel - to help with calibration [GW]
    Max_capadditions(sys,dist,nr,type,t_all)                      Exogenous capacity additions per fuel - to help with calibration [GW]

  
    
*Other parameters_______________________________________________________________
  MaxEFLH(tplabels,units,nr,t_all)        Policy and system data [hours]
  MinEFLH(units,v,nr,t_all)        Policy and system data [hours]
  anc_coeff(ancillary_all,t_all)       Minimun level of ancillary services per ancillary type [%]
  anc_coeff_RES(units,t_all)           RES balancing Anc coefficient [%]
  max_potential(type,nr,t_all)          Maximun cumulative capacity expansion of a technology type in a region [GW\MtCO2]
  max_CO2injection(type,nr,t_all)          Maximun CO2 injection in a region [Mtpa]
  CO2_Tran_costs(nr,t_all)           'CO2 transport costs (when CO2 modelling not included) [MEUR/MtCO2]'
  max_resource(comm,nr,t_all)           Maximun resource available [GWh]
  Biomass_PowsecShare(nr,t)             Share of power sector in biomass use
  lvl_struct(nr,type,lvl,*,t_all)       Non-linear curves
  invfac_sup(nr,type,lvl,t_all)        Non-linear price curves
  lvl_difPriceCurve(nr,type,lvl,*,t_all)       Difference price curve 
  n_avehours                             Average number of hours represented by h (depends on the number of representative days)
  emissions_tech(units,v,nr,t_all)      Emissions per technology (MtCO2)
  instcap(units,v,nr,t_all)             Installed capacity per vintage for uc and no-uc (GW)
  o_LCOE(units,v,nr)                    'Levelised cost of electricity (eur/MWh)'
  price
*Report Parameters______________________________________________________________
  rep_run                            Parameter to evaluate the results of the test run
;




