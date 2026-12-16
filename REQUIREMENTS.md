# Requirements and verification

Written by the scripts from `results/data/`. All results are OpenFAST simulations of the IEA 15 MW reference turbine with the ROSCO controller.

## D1 - physics twin

| ID | Requirement | Result | Status |
|---|---|---|---|
| REQ-01 | Region 2 (5-9.5 m/s): steady power within 3 % of the reference table | max deviation 3.90 % | fail |
| REQ-02 | Region 3 (12-25 m/s): steady power held at 15 MW within 1 % | 15.00 - 15.00 MW | pass |
| REQ-03 | Rotor speed in turbulence below 110 % of rated (8.3 rpm) | max 8.62 rpm | fail |
| REQ-04 | Steady aerodynamic thrust within 3 % of the reference table from 5 to 25 m/s | max deviation 3.97 %; peak 2.44 MN (reference 2.46 MN) | fail |
