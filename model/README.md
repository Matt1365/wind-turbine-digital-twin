# Turbine model

`IEA-15-240-RWT/` and `IEA-15-240-RWT-Monopile/` are the OpenFAST input files of the IEA Wind 15 MW offshore
reference turbine (IEA Wind TCP Task 37, https://github.com/IEAWindTask37/IEA-15-240-RWT, Apache License 2.0,
see `LICENSE-IEA-15-240-RWT.txt`). Only the files needed here are kept: the monopile configuration without
HydroDyn, SubDyn and SeaState (the foundation is taken as rigid at the transition piece), and the shared
blade, airfoil, inflow and controller-performance files. The files are unchanged; each case changes its own
copy in `runs/` (see `dtwin/cases.py`).

`reference/IEA-15-240-RWT_rotor_performance.csv` is the rotor performance table of the turbine documentation
(`IEA-15-240-RWT_tabular.xlsx`, sheet *Rotor Performance*, steady-state values from WISDEM).

Reference: Gaertner, E. et al. (2020). Definition of the IEA 15-Megawatt Offshore Reference Wind Turbine.
NREL/TP-5000-75698, National Renewable Energy Laboratory, Golden, CO.
