# Requirements and verification

Written by the scripts from `results/data/`. All results are OpenFAST simulations of the IEA 15 MW reference turbine with the ROSCO controller.

## D1 - physics twin

| ID | Requirement | Result | Status |
|---|---|---|---|
| REQ-01 | Region 2 (5-9.5 m/s): steady power within 3 % of the reference table | max deviation 3.90 % | fail |
| REQ-02 | Region 3 (12-25 m/s): steady power held at 15 MW within 1 % | 15.00 - 15.00 MW | pass |
| REQ-03 | Rotor speed in turbulence below 110 % of rated (8.3 rpm) | max 8.62 rpm | fail |
| REQ-04 | Steady aerodynamic thrust within 3 % of the reference table from 5 to 25 m/s | max deviation 3.97 %; peak 2.44 MN (reference 2.46 MN) | fail |

## D2 - simulation database

| ID | Requirement | Result | Status |
|---|---|---|---|
| REQ-05 | All simulations of the database complete without numerical failure | 79 of 79 completed | pass |
| REQ-06 | Solver step 0.01 s instead of 0.005 s changes mean power by < 0.5 % and load standard deviations by < 1 % | power 0.011 %, load std max 0.78 % (pitch std 1.11 %) | pass |
| REQ-07 | Hub-height turbulence intensity over 300 s within ± 20 % of the target on average | mean ratio 0.86 (range 0.49-1.21) | pass |
| REQ-08 | Seed-to-seed coefficient of variation of every DEL below 10 % at 8, 12 and 18 m/s | max 23.3 % (DEL_twr_ss) | fail |

## D3 - surrogate models

| ID | Requirement | Result | Status |
|---|---|---|---|
| REQ-09 | GP predicts mean power with a normalised RMSE below 3 % (cross-validation and test set) | CV 2.3 %, test 2.5 % | pass |
| REQ-10 | GP predicts every DEL on the independent test set with a normalised RMSE below 15 % | max 28.1 % (DEL_twr_ss) | fail |
| REQ-11 | 95 % prediction intervals of the GP contain 85-100 % of the simulated values, averaged over all outputs (cross-validation and test set) | CV 89 %, test 92 % | pass |
| REQ-12 | One surrogate evaluation is at least 10,000 times faster than one simulation | 2 µs vs 244 s: 1.5e+08 times | pass |

## D4 - controller tuning

| ID | Requirement | Result | Status |
|---|---|---|---|
| REQ-13 | Rotor speed stays below 110 % of rated (8.32 rpm) in turbulent wind (verification, 8-22 m/s) | tuned max 9.10 rpm (baseline 9.18 rpm) | fail |
| REQ-14 | Lifetime tower fore-aft and blade flap DELs at the North Sea site not more than 2 % above the baseline | tower -2.6 %, flap -1.8 % | pass |
| REQ-15 | Energy between 8 and 22 m/s within 0.5 % of the baseline | -0.03 % | pass |
| REQ-16 | Pitch travel at most 1.5 times the baseline (actuator duty) | 0.80 x baseline | pass |
