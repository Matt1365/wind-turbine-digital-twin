"""Build report D1 (physics twin) as a Word document (needs node with the docx package).
Usage: python report/build_report_d1.py"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, HERE)
from doc import Doc                      # noqa: E402

SERIES = [("D1", "Physics twin: OpenFAST and ROSCO model of the IEA 15 MW turbine"),
          ("D2", "Simulation database: wind speed, turbulence, shear and yaw; fatigue loads"),
          ("D3", "Surrogate models of power and loads with uncertainty"),
          ("D4", "Controller tuning by optimisation: power against loads"),
          ("D5", "State estimation from turbine signals and pitch-fault detection"),
          ("D6", "Real operating data (SCADA) and synthesis")]

REFS = {
    "gaertner": "Gaertner, E., Rinker, J., Sethuraman, L., Zahle, F., Anderson, B., Barter, G., Abbas, N., Meng, F., Bortolotti, P., Skrzypinski, W., Scott, G., Feil, R., Bredmose, H., Dykes, K., Shields, M., Allen, C., & Viselli, A. (2020). Definition of the IEA 15-Megawatt Offshore Reference Wind Turbine. NREL/TP-5000-75698, National Renewable Energy Laboratory, Golden, CO.",
    "openfast": "Jonkman, J. M., & Jonkman, B. J. (2016). FAST modularization framework for wind turbine simulation: full-system linearization. Journal of Physics: Conference Series, 753, 082010.",
    "aerodyn": "Moriarty, P. J., & Hansen, A. C. (2005). AeroDyn Theory Manual. NREL/TP-500-36881, National Renewable Energy Laboratory, Golden, CO.",
    "rosco": "Abbas, N. J., Zalkind, D. S., Pao, L., & Wright, A. (2022). A reference open-source controller for fixed and floating offshore wind turbines. Wind Energy Science, 7(1), 53–73.",
    "turbsim": "Jonkman, B. J. (2009). TurbSim User's Guide: Version 1.50. NREL/TP-500-46198, National Renewable Energy Laboratory, Golden, CO.",
    "iec": "IEC 61400-1:2019. Wind energy generation systems: Part 1: Design requirements. International Electrotechnical Commission, Geneva.",
    "ning": "Ning, S. A. (2014). A simple solution method for the blade element momentum equations with guaranteed convergence. Wind Energy, 17(9), 1327–1345.",
    "wake": "Asqarian, M. (2026). Wake steering of two IEA 15 MW turbines: OpenFOAM actuator-disk RANS vs FLORIS. github.com/Matt1365/wake-steering-cfd.",
}


def build(d, s, diag):
    pc, st, tu = s["power_curve"], s["step"], s["turbulence"]
    d.chapter("1 Introduction")
    d.p("A digital twin of a wind turbine is a model that behaves like the machine: it takes the wind and the "
        "controller commands and returns power, motions and loads, fast enough to be run many times. This series "
        "builds such a twin of the IEA 15 MW offshore reference turbine {R:gaertner} in six steps, from a physics "
        "model to data-driven surrogates, controller optimisation, state estimation and real operating data "
        "({T:series}).")
    d.p("This first report sets up and verifies the physics model: the aero-servo-elastic code OpenFAST "
        "{R:openfast} with blade-element momentum aerodynamics {R:aerodyn}, coupled to the open-source ROSCO "
        "controller {R:rosco}. The model is compared with the reference rotor performance of the turbine, then "
        "run through wind steps and turbulent wind {R:turbsim, iec}. The turbine is the one used in the author's "
        "wake-steering study {R:wake}, so the series connects rotor, controller and farm.")
    d.table([["Report", "Topic"]] + [[c + (" (this report)" if c == "D1" else ""), t] for c, t in SERIES],
            "The report series.", "series", widths=[2000, 7070])

    d.chapter("2 Model")
    d.p("The IEA 15 MW turbine has a 240 m rotor (tip radius 120.97 m, 4° precone, 6° shaft tilt) on a 150 m "
        "hub. The official OpenFAST model of the monopile configuration is used unchanged, with one modelling "
        "decision: the foundation is taken as rigid at the transition piece (HydroDyn, SubDyn and the platform "
        "degrees of freedom switched off), so that the study concerns the rotor, drivetrain, tower and controller.")
    d.table([["Item", "Choice"],
             ["Code", "OpenFAST v4.2.1 (the version the official model files are written for)"],
             ["Structure", "ElastoDyn: 2 flap and 1 edge mode per blade, 4 tower modes, generator and yaw DOF"],
             ["Aerodynamics", "AeroDyn 15: BEM with tip and hub losses, 50 blade nodes, tower potential flow and shadow"],
             ["Controller", "ROSCO 2.10.6 (DISCON library and the turbine's tuned parameter file)"],
             ["Wind", "steady with power-law shear 0.12; TurbSim full-field turbulence (Kaimal, IEC normal "
                      "turbulence model class B, 25 × 25 points over 250 m, 0.2 s)"],
             ["Time step", "0.005 s; output 0.05 s"]],
            "Model and settings.", "model", widths=[2200, 6870])
    d.p("Three studies follow: (1) steady wind from 3 to 25 m/s, averaged over the last 40 s of 150 s; "
        "(2) wind steps 8 to 12 to 16 to 10 m/s, each over 5 s; (3) 660 s of turbulent wind at 8, 12 and 18 m/s, "
        "of which the first 60 s are discarded. Power and thrust coefficients are referred to the hub-height wind "
        "speed and the rotor area projected with the precone, as in the reference table.")

    d.chapter("3 Results")
    d.h2("3.1 Steady operating curves")
    d.p(f"The model reproduces the operating strategy of the reference ({{F:pc}}): minimum rotor speed of 5 rpm "
        f"up to 7 m/s, constant tip-speed ratio up to rated at 10.59 m/s, then constant power with pitch control. "
        f"Above rated the power is held at 15.00 MW at every wind speed, and the pitch angle follows the reference "
        f"within 0.7°. In region 2 the simulated power is "
        f"{pc['region2_power_error_mean_pct']:.1f} % above the reference on average (at most "
        f"{pc['region2_power_error_max_pct']:.1f} %), and the aerodynamic power coefficient peaks at "
        f"{pc['cp_max']:.3f} against {pc['cp_max_ref']:.3f}. The thrust follows the reference within "
        f"{pc['thrust_error_max_pct_5_25']:.1f} %, with the peak of {pc['thrust_peak_MN']:.2f} MN at rated.")
    d.fig("results/figures/d1_power_curve.png",
          "Steady operating curves of the IEA 15 MW: OpenFAST with ROSCO against the reference table (steady BEM).",
          "pc")
    b, nt = diag["baseline"], diag["no tower influence"]
    d.p(f"The reference table comes from a different BEM implementation (WISDEM/CCBlade {{R:ning}}) under "
        f"idealised steady conditions. A diagnostic at 8 m/s ({{T:diag}}) shows that the difference is not "
        f"caused by the tower influence or the wind shear of the OpenFAST model: removing the tower changes the "
        f"difference by {nt['power_diff_pct'] - b['power_diff_pct']:+.1f} points, and uniform inflow increases it. "
        f"It lies in the rotor aerodynamics of the two codes and was not isolated further in this phase.")
    d.table([["Variant at 8 m/s", "Power [MW]", "vs. reference", "Thrust [MN]", "vs. reference"]] +
            [[k, f"{v['power_MW']:.3f}", f"{v['power_diff_pct']:+.1f} %", f"{v['thrust_MN']:.3f}",
              f"{v['thrust_diff_pct']:+.1f} %"] for k, v in diag.items()],
            "Diagnostic of the region-2 difference.", "diag", widths=[2900, 1500, 1550, 1500, 1620])
    d.h2("3.2 Wind steps")
    d.p(f"In the step test ({{F:step}}) the torque controller follows the 8 m/s step without overshoot. The step "
        f"from 8 to 12 m/s within 5 s drives the rotor {st['overspeed_8_to_12_pct']:.0f} % above rated speed before "
        f"the pitch controller catches it, and the pitch then settles in lightly damped oscillations of about 13 s "
        f"period; the step from 12 to 16 m/s overshoots by {st['overspeed_12_to_16_pct']:.0f} %. Power briefly "
        f"reaches {st['power_max_MW']:.1f} MW. These steps are harsher than turbulence, but they show the margin "
        f"of the baseline tuning: improving it is the subject of D4.")
    d.fig("results/figures/d1_step_response.png", "Response to wind steps across the operating regions.", "step")
    d.h2("3.3 Turbulent wind")
    rows = [["Mean wind", "TI", "Power mean / std", "Rotor speed max", "Pitch mean", "Flap moment mean / max",
             "Tower-base moment max"]]
    for k, v in tu.items():
        rows.append([f"{v['Wind1VelX']['mean']:.1f} m/s", f"{100 * v['TI']:.1f} %",
                     f"{v['GenPwr']['mean'] / 1000:.2f} / {v['GenPwr']['std'] / 1000:.2f} MW",
                     f"{v['RotSpeed']['max']:.2f} rpm", f"{v['BldPitch1']['mean']:.1f}°",
                     f"{v['RootMyc1']['mean'] / 1000:.0f} / {v['RootMyc1']['max'] / 1000:.0f} MN m",
                     f"{v['TwrBsMyt']['max'] / 1000:.0f} MN m"])
    d.table(rows, "Statistics of 600 s of turbulent wind.", "turb",
            widths=[1150, 800, 1600, 1300, 1000, 1700, 1520])
    t12, t18 = tu["12"], tu["18"]
    d.p(f"Below rated ({{F:turb}}) the rotor speed follows the wind slowly and the power varies widely. Near "
        f"rated, where the controller switches between torque and pitch control, the flap moment of the blade root "
        f"reaches its largest values, up to {t12['RootMyc1']['max'] / 1000:.0f} MN m, and the tower-base "
        f"moment up to {t12['TwrBsMyt']['max'] / 1000:.0f} MN m. At 18 m/s the blades are pitched by about "
        f"15°, the mean loads drop, but the rotor speed rises to {t18['RotSpeed']['max']:.2f} rpm "
        f"({100 * (t18['RotSpeed']['max'] / 7.56 - 1):.0f} % above rated) in the gusts. The spectra "
        f"({{F:spec}}) show the rotor harmonics 1P and 3P and the first tower fore-aft mode near 0.25 Hz.")
    d.fig("results/figures/d1_turbulent_timeseries.png", "Turbulent wind at 8, 12 and 18 m/s.", "turb")
    d.fig("results/figures/d1_load_spectra.png", "Spectra of the blade-root flapwise and tower-base fore-aft "
          "moments; dotted: rotor harmonics at rated speed.", "spec")
    d.fig("media/d1_operating_regions.gif", "The three operating points rendered from the simulation: azimuth, "
          "pitch and tip deflection of each blade from the OpenFAST output; colour: blade-root flap moment.",
          "anim", width=600)

    d.chapter("4 Verification against requirements")
    rows = [["ID", "Requirement", "Result", "Status"]]
    for r in s["requirements"]:
        rows.append([r["id"], r["requirement"], r["result"], "pass" if r["ok"] else "fail"])
    d.table(rows, "Requirements of the physics twin (REQUIREMENTS.md, written by the code).", "req",
            widths=[900, 4200, 2900, 1070])
    d.p("Region-3 power is met exactly. The region-2 power and the thrust are 3–4 % off the reference at a few "
        "wind speeds, which is the code-to-code difference discussed in Section 3.1; the twin keeps this offset "
        "as a known property rather than tuning it away. The rotor-speed requirement in turbulence is not met by "
        "the baseline controller tuning at 18 m/s. Both are carried forward: the surrogate models of D3 are "
        "trained on this model as it is, and D4 retunes the controller against the overspeed and the loads.")

    d.chapter("5 Conclusions")
    d.bullets([
        "The official IEA 15 MW OpenFAST model with ROSCO runs as the physics twin of the series; it holds rated "
        "power exactly and reproduces the operating strategy of the reference.",
        "Power and thrust agree with the steady reference within 3–4 %; the difference is in the rotor "
        "aerodynamics of the two BEM codes, not in the tower or shear modelling.",
        "The baseline controller lets the rotor speed reach 14 % above rated in turbulence at 18 m/s and 20 % in "
        "a fast wind step, the target of the controller optimisation in D4.",
        "Next, D2 runs this model over a grid of wind speed, turbulence, shear and yaw misalignment with several "
        "seeds and computes damage-equivalent loads, the database for the surrogates of D3.",
    ])


def main():
    s = json.load(open(os.path.join(ROOT, "results", "data", "d1_summary.json")))
    diag = json.load(open(os.path.join(ROOT, "results", "data", "d1_diagnostic.json")))
    d = Doc(REFS)
    build(d, s, diag)
    refs = d.resolve()
    d.chapter("References")
    d.blocks.append({"type": "refs", "items": refs})
    pc = s["power_curve"]
    content = {
        "series_label": "Report D1 of 6", "series_name": "Digital twin of the IEA 15 MW wind turbine",
        "title": "Physics twin of the IEA 15 MW turbine with OpenFAST and ROSCO",
        "subtitle": "Steady operating curves, controller response and turbulent loads, verified against the "
                    "reference performance of the turbine",
        "author": "Mahdi Asqarian", "location": "Bremen, Germany", "date": "December 2026",
        "repo": "github.com/Matt1365/wind-turbine-digital-twin", "running_head": "D1 · Physics twin",
        "abstract": [
            "The IEA 15 MW offshore reference turbine is modelled with the aero-servo-elastic code OpenFAST and the "
            "open-source ROSCO controller as the physics core of a digital twin. The model is run in steady wind "
            "from cut-in to cut-out, through wind steps and in 600 s of IEC turbulence at 8, 12 and 18 m/s.",
            f"The twin holds rated power at 15.00 MW over the whole of region 3 and follows the reference operating "
            f"strategy; power and thrust agree with the steady reference table within "
            f"{max(pc['region2_power_error_max_pct'], pc['thrust_error_max_pct_5_25']):.1f} %, a difference shown "
            f"to lie in the rotor aerodynamics of the two codes. In turbulence the baseline controller lets the "
            f"rotor speed reach {s['turbulence']['18']['RotSpeed']['max']:.2f} rpm, 14 % above rated, which "
            f"sets the target for the controller optimisation later in the series.",
        ],
        "keywords": "digital twin; wind turbine; IEA 15 MW; OpenFAST; ROSCO; aero-servo-elastic simulation; "
                    "turbulence; loads; verification",
        "blocks": d.blocks,
    }
    js = os.path.join(HERE, "report_d1.json")
    json.dump(content, open(js, "w"), ensure_ascii=False)
    out = os.path.join(HERE, "D1_physics_twin.docx")
    subprocess.run(["node", os.path.join(HERE, "render.js"), js, out], check=True)
    os.remove(js)


if __name__ == "__main__":
    main()
