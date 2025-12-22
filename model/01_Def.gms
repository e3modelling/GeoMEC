$title Geolocation Multi-Energy Carrier Model at NUTS2 Regional Level
$title GeoMEC © 2025 by E3Modelling is licensed under GNU AGPL 3.0

$title  Definitions and input data
$onText
Script to define sets, maps and parameters
$offText

Sets
  t_all                                all years
  t(t_all)                             years
  t5nd(t_all)                          Running years in 5 years step
  yearlag(t_all,t_all)                 Mapping of horizon step and previous horizon step
  nr                                   NUTS regions
  n0(nr)                               NUTS0 regions - countries
  n0r(n0)                              Running countries
  r(nr)                                NUTS2 regions
  coastal(r)                           NUTS2 regions having a border with a coastline
  topo(r,r)                            Mapping of regions which are interconnected (Crossborder connections)
  h_all                                Representative intra-year segments (6 segments per typical day) plus annual
  h(h_all)                             Representative intra-year segments (6 segments per typical day)
  day                                  All days
  rtocall(nr,nr)                       Mapping of all NUTS regions
  rtoc(nr,nr)                           Mapping of NUTS regions to countries
  comm                                 commodity
  prim(comm)                           Primary resource
  sec(comm)                            Secondary-transformed commodities
  dem(comm)                            Final demand commodities
  fuel(comm)                           Fuels commodities
  sys                                  Overal system
  sysdist(sys,comm)                    cross border tradable commodities of sys
  dtocom(sys,comm)                     Mapping of demand commodity and the system they belong to
  transport                            way of transporting commodity
  ctotrans(sys,transport)              Mapping of commodity and transportation
  dem_sec                              Demand sectors
  sectocom(dem_sec,sys)                Mapping of demand sectors to systems
  units                                All units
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
  dist                                 Distribution nodes
  type                                 Unit type
  limit_type(type)                     Type of unit which have restricted potential
  limit_fuel(comm)                     Type of fuel with restricted availability
  unit_type(units,type)                Mapping of the different units and their types
  energy_commodities(comm)             Commodities excluding CO2 which can be treated separately
  link                                 set with the names of the cross border connections
  gridcomm(dist,comm)                  Commoditiees transported through the crossborder grid
  stordist(dist,units,comm)            Mapping of commodities with distribution nodes
  demnode(dist,comm)                   Demand connected to distribution node
  linkcy(link,r,r)                     Mapping of each link with the regions it connects oriented from first to second
  comm_link(sys,comm,link)             commodity carried by a cross-border network
  syslink(link,sys)                    linkages used for cross border exchanges within a system
  grid(sys,comm,link,r,r)              Network of each commodity traded for each of the systems
  sysnode(sys,dist)                    Mapping of systen abd distribution nodes
  sectodem(comm,dem_sec)               Mapping of demand arcs and sectors
  dem_map(sys,dist,comm,dem_sec)       Demand mapping for each of the sectors and systems
  lvl                                  Supply levels in non-linear cost-supply curves
  lvl_type(type)                       Unit types with cost-supply curves
  idlines                              Interconnector id
  kactAC(idlines)                      AC interconnector id
  maplines(sys,comm,idlines,r,r)       Mapping for interconnectors
  comm_lines(sys,comm,idlines)         Commissioned interconnectors
  tplabels                             Auxiliary labels to read tech_plant input data
  labels                               labels
  pname                                Name of existing power plants
  ancillary_all(tplabels)              Categories of ancillary services
  ancillary_up(ancillary_all)          Upward ancillary services
  ancillary_down(ancillary_all)        Downward ancillary services
  ancillary(ancillary_all)             Subset of ancillary services actually used in the model
  i_pri(units,comm)                    primary input commmodity
  i_sec(units,comm)                    secondary input commodity
  i_thi(units,comm)                    third input commodity
  o_pri(units,comm)                    primary ouput commmodity
  o_sec(units,comm)                    secondary output commodity
  o_thi(units,comm)                    third output commodity
;
alias (nr,nr1), (r,r1), (units,units1), (h,h1), (t,t1), (t_all,v,v1), (comm,comm1), (lvl,lvl1), (link,link2), (idlines,idlines2);

Set
*Dynamic sets___________________________________________________________________
  input_units(units,v,comm)            Mapping of units and input commodities
  output_units(units,v,comm)           Mapping of units and output commodities
  elec_output(units,v,comm)            Electricity output of units
  heat_output(units,v,comm)            Heat output of units
  utov(units,v)                        Mapping of units and vintages
  utor(units,r)                        Mapping of units and regions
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
  fh(h)                                Annual frequency of an hour
*Parameters to read data from Excel ____________________________________________
  techdata_units(units,v,tplabels)     Technology data of power plants
  fuel_price(comm,t_all)               Fuel price [EUR\kWh]
*    demsector(sys,dem_sec,r,h,t)        Total demand per sector of commodity
  demsector(sys,dem_sec)               Total demand per sector of commodity dummy values
  capacity_factor(units,h)             Capacity factor of the different technologies for each time segment
* Plant Technology Paramenters__________________________________________________
  res_base_raw(units,v,r)              Base capacity of RES installed in each region before check
  res_base_nat(units,v)                Base capacity at national level (to allocate differences)
  base_cap_res(units,v,r)              Re-scaled base capacity for renewable energies
  split_potential(units,r)             Ratio to split the potentials among regions
*Plants parameters______________________________________________________________
  base_capacity(units,v)
  ramp_up(units,v)                     ramp up time [GW\h]
  ramp_down(units,v)                   ramp down time [GW\h]
  min_uptime(units,v)                  minimum uptime [hours]
  min_downtime(units,v)                minimum dowtime [hours]
*Policy Parameters______________________________________________________________
  avail_plant(units,v,r,t_all)         Parameter which evaluates if a plant with vintage c exists in year y and region r
  surv_plant(units,v,t_all)            Technical survival of an unit in a year  [0\1]
  surve_plant(units,v,t_all)           Economical survival of an unit in a year [0\1]
  emission_factor(units,v,comm,t_all)  Emissions factor  [tCO2\kWh fuel]
  annuity_factor(units,v,t_all)        Annual equivalent of a unit of investment [0\1]
  pCO2Pol(labels,nr,t_all)             Parameter with CO2 emissions data
  import_price(sys)                    Import price for the imports [EUR\kWh]
  voll(sys,dist,r,t_all)               Value of Lost Load - used for load cuts  [EUR\kWh]
  resource_non_energy(comm)
  cap_nuts0(type,nr,t_all)             Installed capacity by plant type from the NUTS0 models [GW\GtCO2]
*Load parameters________________________________________________________________
  load(sys,dist,h_all,all)            Total demand for energy carriers  [GWh\GtCO2]
  reg_ratio(sys,dist,nr,t_all)        ratio of total demand for each region [%]
*Time slices____________________________________________________________________
  first(h)                             First hour of each day
  last(h)                              Last hour of each day
*Dynamic Parameters_____________________________________________________________
  demand(sys,dist,nr,h_all)            load pattern              [%]
  demtot(sys,dist,nr,h_all,t_all)      hourly demand per distribution node per year  [GW - GtCO2]
  charge_stor(sys,dist,units,comm)     Connection between the dist. nodes y the commodity arcs which charge storage systems [0\1]
  discharge_stor(sys,dist,units,comm)  Set of the commodities belonging to a system which charge a storage system [0\1]
  charge_comm(units,comm)              Mapping of storage units and their charging commodities (input) [0\1]
  discharge_comm(units,comm)           Mapping of storage units and their charging commodities (input) [0\1]
  generation(sys,dist,units,v,comm)    Set of generation commodities for each of the distribution nodes [0\1]

*Infrastrucure parameters ______________________________________________________
  lines_param(sys,comm,idlines<,r,r1,labels)   Transmisssion lines parameters
  Net(idlines,r,t_all)                         Parameter indicating direction of line
  omega(idlines,idlines2,t_all)        Omega parameter for DC linear power flow
  capex_trans(sys,comm)                CAPEX for transmission capacities of different carriers
  netimports_exog(nr,nr,dist,t_all)    Exogenous parameter for annual cross-border flows with other regions [GWh]
  netimports_pat(nr,nr,dist,h_all)     Exogenous parameter for annual cross-border flows with other regions [%]
  netimports_x(nr,nr,dist,h_all,t_all) Exogenous hourly cross-border flows with other regions from NUTS0 models [GW]
*Other parameters_______________________________________________________________
  max_hours(labels,units,t_all)        Policy and system data [hours]
  anc_coeff(ancillary_all,t_all)       Minimun level of ancillary services per ancillary type [%]
  anc_coeff_RES(units,t_all)           RES balancing Anc coefficient [%]
  max_potential(type,r,t_all)          Maximun cumulative capacity expansion of a technology type in a region [GW\GtCO2]
  max_resource(comm,r,t_all)           Maximun resource available [GWh]
  capcurve(r,type,lvl,t_all)           Capacity increment at level lev for process investment
  costcurve(r,type,lvl,t_all)          Cost increment of plants
  lvl_struct(r,type,lvl,*,t_all)       Non-linear curves
*Report Parameters______________________________________________________________
  rep_run                            Parameter to evaluate the results of the test run
;




