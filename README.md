# Digital twin of the IEA 15 MW wind turbine

**Physics-based twin with OpenFAST and ROSCO, extended step by step with surrogate models, controller optimisation, state estimation and real operating data**

[![tests](https://github.com/Matt1365/wind-turbine-digital-twin/actions/workflows/tests.yml/badge.svg)](https://github.com/Matt1365/wind-turbine-digital-twin/actions/workflows/tests.yml)
![OpenFAST](https://img.shields.io/badge/OpenFAST-v4.2.1-blue)
![ROSCO](https://img.shields.io/badge/ROSCO-2.10.6-orange)
![License](https://img.shields.io/badge/license-MIT-green)

*Personal research project. Type: aero-servo-elastic simulation and data-driven modelling of a wind turbine.*

<p align="center">
  <img src="media/d1_turbulent_12ms.gif" width="860" alt="IEA 15 MW turbine in turbulent wind at 12 m/s, posed from the OpenFAST simulation, blades coloured by root flap moment">
</p>

## Problem

A digital twin of a wind turbine takes the wind and the controller commands and returns what the machine does:
power, rotor speed, blade pitch, deflections and loads. A physics model can do this accurately but slowly; the
uses of a twin (controller tuning, load monitoring, fault detection, comparison with measured data) need many
evaluations. This project builds such a twin of the **IEA 15 MW offshore reference turbine** (rotor 240 m,
hub height 150 m) in six phases, starting from the aero-servo-elastic physics model.

| Phase | Content | Status |
|---|---|---|
| **D1** | Physics twin: OpenFAST + ROSCO, verified against the reference performance; wind steps; turbulence and loads | done |
| **D2** | Simulation database over wind speed, turbulence, shear and yaw with several seeds; damage-equivalent loads | done |
| **D3** | Surrogate models of power and loads with uncertainty | done |
| **D4** | Controller tuning by optimisation: power against loads and overspeed | done |
| D5 | State and wind estimation from turbine signals; pitch-fault detection | planned |
| D6 | Real operating data (SCADA), comparison and synthesis | planned |

## D1: Physics twin

The official OpenFAST model of the turbine is run with the ROSCO controller; the monopile is taken as rigid at the
transition piece so the study concerns rotor, drivetrain, tower and controller. Three studies: steady wind from
3 to 25 m/s, wind steps 8 to 12 to 16 to 10 m/s, and 600 s of IEC turbulence (class B) at 8, 12 and 18 m/s.

| | Twin | Reference | |
|---|---|---|---|
| Power above rated (12–25 m/s) | 15.00 MW | 15.00 MW | pass |
| Rated rotor speed | 7.56 rpm | 7.52 rpm | pass |
| Power below rated (5–9.5 m/s) | +2.3 to +3.9 % | | check |
| Max power coefficient (hub-height wind) | 0.474 | 0.462 | |
| Peak thrust | 2.44 MN | 2.46 MN | pass |
| Rotor overspeed, wind step 8 to 12 m/s | +20 % | | check |
| Max rotor speed in turbulence at 18 m/s | 8.62 rpm (+14 %) | | check |
| Max blade-root flap moment in turbulence (12 m/s) | 78 MN m | | |
| Max blade tip deflection in turbulence (12 m/s) | 18.4 m | | |

- The twin holds rated power exactly and follows the reference operating strategy: minimum rotor speed, optimal
  tip-speed ratio, then pitch control.
- Below rated the power is 2–4 % above the steady reference table. A diagnostic at 8 m/s shows that neither the
  tower influence nor the wind shear causes this; the difference lies in the rotor aerodynamics of the two BEM codes
  (AeroDyn vs. the code used for the reference table). It is kept as a known property of the twin.
- The baseline controller lets the rotor overspeed by 14 % in turbulence and 20 % in a fast wind step, with lightly
  damped pitch oscillations. This is the target of the controller optimisation in D4.

<p align="center">
  <img src="results/figures/d1_power_curve.png" width="860" alt="Steady operating curves against the reference">
</p>

| | |
|---|---|
| <img src="results/figures/d1_step_response.png" width="430"><br>**Wind steps:** torque control below rated, overspeed and pitch oscillation at the transition to pitch control | <img src="results/figures/d1_turbulent_timeseries.png" width="430"><br>**Turbulent wind at 8, 12 and 18 m/s:** power, rotor speed, pitch and loads |
| <img src="results/figures/d1_load_spectra.png" width="430"><br>**Load spectra:** rotor harmonics 1P and 3P and the first tower mode | <img src="media/d1_operating_regions.gif" width="430"><br>**Operating regions:** the three wind speeds rendered side by side from the simulation |

Full write-up: [report/D1_physics_twin.pdf](report/D1_physics_twin.pdf).

The animations are rendered from the OpenFAST output: azimuth, pitch and the tip deflection of each blade are taken
from the simulation, the blades are coloured by their root flap moment; a CSV of the plotted signals is stored next
to each animation in `media/`.

## D2: Simulation database

79 turbulent simulations of the twin: 64 cases on a scrambled Sobol design over wind speed (4–24 m/s), turbulence
intensity (4 % to IEC class A), shear exponent (0–0.30) and yaw misalignment (±20°), plus five turbulence seeds at
8, 12 and 18 m/s, and a steady yaw sweep. Each case: 360 s with ROSCO, statistics over the last 300 s, rainflow
damage-equivalent loads (DEL) of blades (m = 10), tower, nacelle and shaft (m = 4), and a 10 Hz time series.

| | Result |
|---|---|
| Simulations completed | 79 / 79 |
| Solver step 0.01 s vs 0.005 s | mean power 0.01 %, load std ≤ 0.8 %, run time halved |
| Cases with rotor speed above 110 % of rated | 20 % (max 9.38 rpm) |
| Main driver of fatigue loads above rated | turbulence intensity (rank correlation up to +0.87); blades also shear |
| Power of the misaligned rotor (8 m/s) | cos^2.87 γ: −24 % at 25° (FLORIS default cos^1.88: −17 %) |
| Cyclic flap load at +25° / −25° yaw | ×2.3 / ×1.2 of the aligned value |
| Seed-to-seed scatter of DELs (300 s) | 1–23 %, the noise floor for the surrogates of D3 |

- Mean power and thrust stay on the steady curves of D1; extremes and DELs scatter by a factor of 2–4 at the same
  wind speed, driven mainly by turbulence.
- The twin predicts a larger power loss in yaw than the engineering wake model and the CFD of
  [wake-steering-cfd](https://github.com/Matt1365/wake-steering-cfd) assume, close to the cos³ of momentum theory.
- REQ-08 (DEL scatter below 10 %) is not met with 300 s records; the scatter is measured and carried into D3 as noise.

| | |
|---|---|
| <img src="results/figures/d2_vs_wind_speed.png" width="430"><br>**Database against wind speed:** power, rotor speed, thrust and DELs; colour turbulence, size yaw | <img src="results/figures/d2_sensitivity.png" width="430"><br>**Which input drives which output:** rank correlations below and above rated |
| <img src="results/figures/d2_yaw.png" width="430"><br>**Yaw misalignment:** power loss and the asymmetric cyclic blade load | <img src="results/figures/d2_seed_variability.png" width="430"><br>**Seed study:** statistical uncertainty of single 300 s simulations |

<p align="center">
  <img src="media/d2_database_cases.gif" width="860" alt="Four contrasting database cases rendered from the simulation: yaw misalignment, high turbulence, strong shear, highest rotor speed">
</p>

Data: [`results/data/d2_database.csv`](results/data/d2_database.csv) (one row per case: inputs, statistics, DELs),
`results/data/d2_timeseries.npz` (10 Hz signals), `results/data/d2_yaw_sweep.csv`.
Full write-up: [report/D2_simulation_database.pdf](report/D2_simulation_database.pdf).

## D3: Surrogate models

Four surrogates trained on the 64 database cases of D2, Gaussian process (GP), neural-network ensemble, quadratic
response surface and a wind-speed look-up table, validated by 8-fold cross-validation, on **16 new simulations**
(Latin hypercube, new seeds) and against the **noise floor**: the seed-to-seed scatter of the simulations themselves.
For mean power and thrust the models learn the ratio to the steady curves of D1 at an effective wind speed
U cos^(p/3)γ (p = 2.87 from the D2 yaw sweep), capped at rated power.

| Output | Noise floor | GP, cross-validation | GP, new test cases | Wind-speed table |
|---|---|---|---|---|
| Mean power | 5.5 % | 2.3 % | 2.5 % | 3.8 % |
| Max rotor speed | 3.3 % | 2.4 % | 2.2 % | 4.1 % |
| DEL blade flap | 8.8 % | 15.7 % | 9.0 % | 36.1 % |
| DEL tower fore-aft | 5.3 % | 10.6 % | 11.5 % | 43.3 % |
| DEL tower side-side | 17.5 % | 34.5 % | 28.1 % | 51.7 % |

- The GP is the best model for 11 of 12 outputs; its DEL errors are 1–2 times the noise floor, and its 95 %
  intervals contain 92 % of the new simulations.
- **Physics first:** the steady-curve prior with the yaw law halves the error for power and thrust compared with a
  GP learning from scratch (all variants in the report; the yaw term was added after a first test-set evaluation).
- Hub-point turbulence of a 300 s record is a poor load descriptor: trained on it, the GP loses accuracy on all DELs.
- One evaluation takes ~2 µs instead of 244 s. Example: a turbulent coastal site yields
  19 % less energy than a North Sea site but has a 39 % higher lifetime blade-flap DEL and a 20 % higher tower DEL.
- REQ-10 (every DEL below 15 % on the test set) fails on the tower side-side DEL, whose noise floor alone is 17.5 %.

| | |
|---|---|
| <img src="results/figures/d3_accuracy.png" width="430"><br>**Accuracy:** four surrogates against the noise floor | <img src="results/figures/d3_parity.png" width="430"><br>**GP against OpenFAST** with 95 % intervals, incl. new test cases |
| <img src="results/figures/d3_response.png" width="430"><br>**What the GP learned:** power and DELs over wind speed and turbulence | <img src="results/figures/d3_sites.png" width="430"><br>**Application:** lifetime DELs and energy at two sites |

<p align="center">
  <img src="media/d3_surrogate_surface.gif" width="700" alt="GP surface of the blade-root flap DEL over wind speed and turbulence while the shear changes, with 95 % bounds and simulation points">
</p>

Data: `results/data/d3_test_set.csv`, `results/data/d3_accuracy.csv`, `results/data/d3_summary.json`.
Full write-up: [report/D3_surrogate_models.pdf](report/D3_surrogate_models.pdf).

## D4: Controller tuning

Multi-objective tuning of the ROSCO controller with **Optuna** (36 trials × 3 OpenFAST runs with identical wind):
factors on the pitch PI gains, the corner frequency of the generator-speed filter and the torque mode above rated.
Objectives: rotor overspeed and tower-base fore-aft DEL; constraints on power, pitch travel and blade flap DEL.
The selected controller (kp × 0.89, ki × 0.67, speed filter × 1.78) was then
**verified on conditions the optimiser never saw**: 8 wind speeds × 2 new turbulence seeds, the IEC extreme operating
gust at 12/16/20 m/s and the wind steps of D1.

| | Tuning cases | Verification (new seeds, North Sea weighting) |
|---|---|---|
| Max rotor speed | 19.6 % to 17.0 % above rated | 9.18 to 9.10 rpm |
| Tower fore-aft DEL | −9 % | -2.6 % (≈ −10 % fatigue damage) |
| Blade flap DEL | −3 % | -1.8 % |
| Pitch travel (actuator duty) | −19 % | -20 % |
| Energy | unchanged | -0.03 % |
| Wind steps of D1, peak rotor speed | | 9.04 to 8.85 rpm |
| Extreme operating gust, peak rotor speed | | unchanged (8.49 vs 8.47 rpm at 16 m/s), faster recovery |

- **Less lag beats more gain:** the speed-filter frequency explains 55 % of the overspeed variation (fANOVA), the
  proportional gain 74 % of the tower-load variation; larger gains and constant-power control made things worse.
  ROSCO's tower damper was tested and dropped (raised the tower DEL or became unstable).
- **Over-fitting is real:** on new seeds the improvement is about a third of that on the two tuning wind fields.
- **Feedback has a limit:** in the extreme gust the pitch moves only 1–4°; the gust is faster than a loop that must
  first see the rotor speed rise. REQ-13 (rotor speed < 110 % of rated in turbulence) fails for both controllers , 
  feed-forward from a rotor-effective wind-speed estimate (D5) is the next step.

| | |
|---|---|
| <img src="results/figures/d4_pareto.png" width="430"><br>**Optimisation:** objectives of all trials, Pareto front, baseline and selection | <img src="results/figures/d4_verification.png" width="430"><br>**Verification** on new turbulence seeds, 8–22 m/s |

<p align="center">
  <img src="results/figures/d4_gust.png" width="760" alt="Extreme operating gust: wind, rotor speed and pitch of baseline and tuned controller">
</p>
<p align="center">
  <img src="media/d4_gust_comparison.gif" width="760" alt="Baseline and tuned controller side by side in the extreme operating gust at 16 m/s">
</p>

Data: `results/data/d4_trials.csv` (all trials), `d4_selected.json`, `d4_verification.json`, `d4_summary.json`.
Full write-up: [report/D4_controller_tuning.pdf](report/D4_controller_tuning.pdf).

Requirements and their verification for all phases: [REQUIREMENTS.md](REQUIREMENTS.md) (written by the scripts).

## Repository

```
dtwin/        case set-up and running (cases.py), loads and DELs (loads.py), surrogate models (surrogate.py),
              controller variants (controller.py),
              reference data, rotor geometry and 3D rendering
scripts/      d1_physics_twin.py (all D1 simulations and figures), d1_diagnostic.py, make_media_d1.py
              d2_database.py, d2_timestep_check.py, d2_yaw_sweep.py, d2_analysis.py, make_media_d2.py
              d3_test_set.py, d3_surrogates.py, make_media_d3.py
              d4_controller_tuning.py, d4_analysis.py, d4_verify.py, make_media_d4.py
model/        IEA-15-240-RWT OpenFAST files (Apache 2.0, see model/README.md)
results/      figures and data (CSV, NPZ, JSON summary)
media/        animations (GIF, MP4) with their data
report/       reports D1–D4 and the scripts that build them
tests/        unit tests and a short simulation test
```

## Reproduce

```bash
pip install -r requirements.txt

# OpenFAST v4.2.1 with TurbSim (the turbine files are written for v4.2)
git clone --branch v4.2.1 --depth 1 https://github.com/OpenFAST/openfast.git
cmake -S openfast -B openfast/build -DCMAKE_BUILD_TYPE=Release && cmake --build openfast/build -j 4 --target openfast turbsim
export OPENFAST=$PWD/openfast/build/glue-codes/openfast/openfast
export TURBSIM=$PWD/openfast/build/modules/turbsim/turbsim

python scripts/d1_physics_twin.py      # OpenFAST runs are cached in runs/
python scripts/d1_diagnostic.py
python scripts/make_media_d1.py
python scripts/d2_database.py --workers 2   # 79 cases, about 2.7 h on 2 cores
python scripts/d2_timestep_check.py
python scripts/d2_yaw_sweep.py
python scripts/d2_analysis.py
python scripts/make_media_d2.py
python scripts/d3_test_set.py --workers 2   # 16 new cases
python scripts/d3_surrogates.py
python scripts/make_media_d3.py
python scripts/d4_controller_tuning.py --trials 36 --jobs 2   # about 2 h
python scripts/d4_analysis.py --select
python scripts/d4_verify.py                                  # about 1 h
python scripts/d4_analysis.py
python scripts/make_media_d4.py
pytest
```

## References

- Gaertner, E. et al. (2020). *Definition of the IEA 15-Megawatt Offshore Reference Wind Turbine.* NREL/TP-5000-75698.
- Jonkman, J. M. & Jonkman, B. J. (2016). FAST modularization framework for wind turbine simulation. *J. Phys.: Conf. Ser.* 753, 082010.
- Abbas, N. J. et al. (2022). A reference open-source controller for fixed and floating offshore wind turbines. *Wind Energy Science* 7, 53–73.
- IEC 61400-1:2019. *Wind energy generation systems: Part 1: Design requirements.*

Related: [wake-steering-cfd](https://github.com/Matt1365/wake-steering-cfd) uses the same turbine at farm scale.

## License

Code: MIT, © 2026 Mahdi Asqarian. Turbine model files in `model/`: Apache 2.0, IEA Wind Task 37 / NREL / DTU / UMaine.
