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
| **D1** | Physics twin: OpenFAST + ROSCO, verified against the reference performance; wind steps; turbulence and loads | pass this commit |
| D2 | Simulation database over wind speed, turbulence, shear and yaw with several seeds; damage-equivalent loads | planned |
| D3 | Surrogate models of power and loads with uncertainty | planned |
| D4 | Controller tuning by optimisation: power against loads and overspeed | planned |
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

Requirements and their verification: [REQUIREMENTS.md](REQUIREMENTS.md) (written by the scripts).
Full write-up: [report/D1_physics_twin.docx](report/D1_physics_twin.docx).

The animations are rendered from the OpenFAST output: azimuth, pitch and the tip deflection of each blade are taken
from the simulation, the blades are coloured by their root flap moment; a CSV of the plotted signals is stored next
to each animation in `media/`.

## Repository

```
dtwin/        case set-up and running (cases.py), reference data, rotor geometry and 3D rendering
scripts/      d1_physics_twin.py (all D1 simulations and figures), d1_diagnostic.py, make_media_d1.py
model/        IEA-15-240-RWT OpenFAST files (Apache 2.0, see model/README.md)
results/      figures and data (CSV, NPZ, JSON summary)
media/        animations (GIF, MP4) with their data
report/       report D1 and the script that builds it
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
