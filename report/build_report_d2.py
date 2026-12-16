"""Build report D2 (simulation database) as a Word document (needs node with the docx package).
Usage: python report/build_report_d2.py"""
import csv
import json
import os
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, HERE)
from doc import Doc                      # noqa: E402
from build_report_d1 import SERIES       # noqa: E402

REFS = {
    "d1": "Asqarian, M. (2026). Physics twin of the IEA 15 MW turbine with OpenFAST and ROSCO. Report D1 of the "
          "series Digital twin of the IEA 15 MW wind turbine. github.com/Matt1365/wind-turbine-digital-twin.",
    "gaertner": "Gaertner, E. et al. (2020). Definition of the IEA 15-Megawatt Offshore Reference Wind Turbine. "
                "NREL/TP-5000-75698, National Renewable Energy Laboratory, Golden, CO.",
    "iec": "IEC 61400-1:2019. Wind energy generation systems: Part 1: Design requirements. International "
           "Electrotechnical Commission, Geneva.",
    "sobol": "Sobol', I. M. (1967). On the distribution of points in a cube and the approximate evaluation of "
             "integrals. USSR Computational Mathematics and Mathematical Physics, 7(4), 86–112.",
    "owen": "Owen, A. B. (1998). Scrambling Sobol' and Niederreiter–Xing points. Journal of Complexity, 14(4), 466–489.",
    "matsuishi": "Matsuishi, M., & Endo, T. (1968). Fatigue of metals subjected to varying stress. Japan Society of "
                 "Mechanical Engineers, Fukuoka.",
    "astm": "ASTM E1049-85 (2017). Standard Practices for Cycle Counting in Fatigue Analysis. ASTM International.",
    "dnv": "DNV-ST-0376 (2021). Rotor blades for wind turbines. DNV AS, Høvik.",
    "turbsim": "Jonkman, B. J. (2009). TurbSim User's Guide: Version 1.50. NREL/TP-500-46198, National Renewable "
               "Energy Laboratory, Golden, CO.",
    "dimitrov": "Dimitrov, N., Kelly, M. C., Vignaroli, A., & Berg, J. (2018). From wind to loads: wind turbine "
                "site-specific load estimation with surrogate models trained on high-fidelity load databases. "
                "Wind Energy Science, 3(2), 767–790.",
    "floris": "NREL (2024). FLORIS: FLOw Redirection and Induction in Steady State, version 4. "
              "github.com/NREL/floris.",
    "wake": "Asqarian, M. (2026). Wake steering of two IEA 15 MW turbines: OpenFOAM actuator-disk RANS vs FLORIS. "
            "github.com/Matt1365/wake-steering-cfd.",
}


def load_csv(name):
    return list(csv.DictReader(open(os.path.join(ROOT, "results", "data", name))))


def build(d, S):
    yf, ts, sc = S["yaw_fit"], S["timestep"], S["seed_cov"]
    d.note("This report continues D1 {R:d1}, which set up and verified the OpenFAST and ROSCO model of the IEA 15 MW "
           "turbine {R:gaertner}. The database built here is the training and test data of the surrogate models "
           "in D3.")
    d.chapter("1 Introduction")
    d.p("A physics model answers one question per run. A digital twin that is used for monitoring, controller tuning "
        "or site assessment needs the response over the whole range of conditions the turbine meets: wind speed, "
        "turbulence, wind shear and the misalignment between wind and rotor. This report builds that response as a "
        "database of turbulent simulations with the twin of D1, in the way load databases for surrogate models are "
        "built {R:dimitrov}, and asks three questions: which input drives which load, how large the statistical "
        "uncertainty of a single simulation is, and what the misalignment costs in power.")
    d.table([["Report", "Topic"]] + [[c + (" (this report)" if c == "D2" else ""), t] for c, t in SERIES],
            "The report series.", "series", widths=[2000, 7070])

    d.chapter("2 Method")
    d.h2("2.1 Design of the database")
    d.p(f"Four inputs span the operating range ({{T:inputs}}). They are sampled with {S['n_sobol']} points of a "
        f"scrambled Sobol sequence {{R:sobol, owen}}, which fills the four-dimensional space more evenly than random "
        f"sampling and keeps the space filled when the set is later extended. Turbulence intensity is sampled between "
        f"4 % and the IEC class A normal turbulence model {{R:iec}}, so that low-wind cases can be very turbulent "
        f"and high-wind cases cannot ({{F:design}}). Each case has its own turbulence seed.")
    d.table([["Input", "Range", "Comment"],
             ["Hub-height wind speed U", "4–24 m/s", "cut-in 3 m/s, rated 10.59 m/s, cut-out 25 m/s"],
             ["Turbulence intensity TI", "4 % to min(NTM class A, 25 %)", "Kaimal spectrum, IEC NTM, TurbSim "
                                                                          "{R:turbsim}"],
             ["Shear exponent α", "0–0.30", "power law; offshore typical 0.06–0.14, stable conditions higher"],
             ["Yaw misalignment γ", "−20° to +20°", "wind direction relative to the rotor axis"]],
            "Inputs of the database.", "inputs", widths=[2500, 2700, 3870])
    d.p(f"In addition, a seed study repeats three operating points (8, 12 and 18 m/s, class B turbulence, "
        f"α = 0.12, no yaw) with five turbulence seeds each, to measure how much a result changes only because the "
        f"turbulence is a different random realisation. A steady-wind sweep of the yaw angle from −25° to +25° at "
        f"8 m/s isolates the power loss of the misaligned rotor. In total {S['n_cases']} turbulent simulations and "
        f"11 steady ones were run.")
    d.fig("results/figures/d2_design.png", "The design of the database: wind speed and turbulence intensity (left), "
          "shear and yaw misalignment (right).", "design")
    d.h2("2.2 Simulations")
    d.p(f"Every case is 360 s of OpenFAST with ROSCO, set up as in D1 with the blade-node outputs switched off; the "
        f"first 60 s are discarded, so statistics are taken over 300 s. The solver step was raised from the model's "
        f"0.005 s to 0.01 s after a check on a turbulent case at 12 m/s ({{T:dt}}): the mean power changed by "
        f"{ts['max_mean_power_diff_pct']:.3f} %, the standard deviations of the load channels by at most "
        f"{max(v for k, v in ts['std_diff_pct'].items() if k.startswith(('Root', 'Twr', 'YawBr'))):.2f} % and "
        f"that of the pitch angle by {ts['std_diff_pct']['BldPitch1']:.2f} %, while the run time halved. One case took about "
        f"{S['runtime_mean_s'] / 60:.1f} min on one processor core, the database about "
        f"{S['n_cases'] * S['runtime_mean_s'] / 3600 / 2:.1f} h on two cores.")
    rows = [["Channel", "std, 0.005 s", "std, 0.01 s", "difference"]]
    names = {"GenPwr": "generator power [kW]", "RotSpeed": "rotor speed [rpm]", "BldPitch1": "pitch [deg]",
             "RootMyc1": "flap moment [kN m]", "RootMxc1": "edge moment [kN m]", "TwrBsMyt": "tower fore-aft [kN m]",
             "TwrBsMxt": "tower side-side [kN m]", "YawBrMzp": "tower-top yaw [kN m]"}
    for ch, lab in names.items():
        rows.append([lab, f"{ts['dt_0.005'][ch][1]:.4g}", f"{ts['dt_0.01'][ch][1]:.4g}",
                     f"{ts['std_diff_pct'][ch]:.2f} %"])
    d.table(rows, "Effect of the solver time step (120 s at 12 m/s, statistics after 30 s).", "dt",
            widths=[3000, 2000, 2000, 2070])
    d.h2("2.3 Loads and damage-equivalent loads")
    d.p("For each case the database stores the mean, standard deviation and extremes of power, rotor speed, pitch, "
        "thrust and tower-base moments, the largest blade-root flap moment and tip deflection, and the short-term "
        "damage-equivalent load (DEL) of seven load channels. The DEL is the constant-range load which, with one "
        "cycle per second, does the same fatigue damage as the actual load history:")
    d.eq("DEL = ( Σ n_i S_i^m / (f_eq T) )^(1/m),   f_eq = 1 Hz,  T = 300 s", "del")
    d.p("where S_i are the load ranges found by rainflow counting {R:matsuishi, astm} with n_i cycles each, and m "
        "is the slope of the S–N curve: m = 10 for the composite blades {R:dnv} and m = 4 for the steel tower, "
        "nacelle and shaft. The blade values are averaged over the three blades. A 10 Hz time series of 16 signals "
        "is kept for every case for the state estimation of D5.")

    d.chapter("3 Results")
    d.h2("3.1 The inflow the rotor saw")
    d.p(f"All {S['n_ok']} of {S['n_cases']} simulations ran to the end. The mean hub-height wind follows the target, "
        f"but the turbulence intensity measured at the hub over 300 s is on average {S['ti_ratio_mean']:.2f} of the "
        f"target ({S['ti_ratio_min']:.2f}–{S['ti_ratio_max']:.2f}; {{F:inflow}}). The target is the standard "
        f"deviation of a 10-minute record; a 300 s window does not contain the slowest Kaimal fluctuations, whose "
        f"length scale of 340 m corresponds to about a minute at 6 m/s. The database therefore stores the measured "
        f"value next to the target, and D3 can use either.")
    d.fig("results/figures/d2_inflow_check.png", "Measured against target turbulence intensity and wind speed at "
          "the hub (horizontal wind speed, so independent of the yaw angle).", "inflow")
    d.h2("3.2 Operating values and loads over the wind speed")
    d.p(f"{{F:vsU}} shows the database against wind speed. Mean power and thrust collapse on the steady curves of D1: "
        f"turbulence and misalignment move them by a few per cent, except the power of strongly misaligned cases "
        f"below rated (Section 3.5). The extremes and fatigue loads do not "
        f"collapse: at the same wind speed the blade-root flap DEL varies by a factor of two to four, mainly with "
        f"turbulence. The maximum rotor speed exceeds 110 % of rated in "
        f"{100 * S['share_over_110pct']:.0f} % of the cases, up to {S['max_rpm']:.2f} rpm, which confirms on "
        f"a wide set of conditions the overspeed found in D1. The largest flap moment in the database is "
        f"{S['max_flap']:.0f} MN m and the largest out-of-plane tip deflection {S['max_tip']:.1f} m.")
    d.fig("results/figures/d2_vs_wind_speed.png", "Operating values and damage-equivalent loads of the 64 database "
          "cases against wind speed; colour: turbulence intensity, marker size: yaw misalignment; grey: steady "
          "curves of D1.", "vsU")
    d.h2("3.3 Which input drives which output")
    d.p("Because the four inputs are sampled independently, rank correlations between inputs and outputs show "
        "which input matters for which quantity ({F:sens}); the two operating regions are treated separately, since "
        "the controller changes the physics at rated wind speed.")
    d.p(sensitivity_text(S))
    d.fig("results/figures/d2_sensitivity.png", "Spearman rank correlation between the four inputs and fourteen "
          "outputs, below and above rated wind speed.", "sens")
    d.h2("3.4 Statistical uncertainty of a single simulation")
    d.p(seed_text(sc))
    d.fig("results/figures/d2_seed_variability.png", "Seed-to-seed coefficient of variation of 300 s statistics "
          "and DELs; five turbulence seeds at each of three wind speeds.", "seeds")
    d.h2("3.5 Power of the misaligned rotor")
    d.p(f"In steady wind at 8 m/s the power falls with the yaw angle as cos^p γ with p = {yf['p_sweep']:.2f} "
        f"({{F:yaw}}): {100 * yf['loss_25']:.0f} % less power at 25°. This is close to p = 3, the value of simple "
        f"momentum theory in which only the wind component normal to the rotor does work, and clearly above the "
        f"exponent 1.88 used by the engineering wake model FLORIS {{R:floris}} and the 1.8–2.0 found with CFD in "
        f"the author's wake-steering study {{R:wake}}. The turbulent database cases below rated confirm it "
        f"(p = {yf['p_db']:.2f} from {yf['n']} cases, once the effect of turbulence on the mean power is removed by "
        f"regression). The difference matters: at 25° the twin loses "
        f"{100 * yf['loss_25']:.0f} % instead of the {100 * (1 - np.cos(np.radians(25)) ** 1.88):.0f} % of "
        f"cos^1.88, so a wake-steering strategy optimised with FLORIS would be judged less favourably "
        f"by this twin. Which exponent is right for the real rotor is a question for measured data (D6).")
    d.p(f"The power loss is nearly symmetric ({100 * yf['loss_25']:.1f} % at +25°, {100 * yf['loss_m25']:.1f} % "
        f"at −25°), but the loads are not. With positive yaw the once-per-revolution range of the blade-root flap "
        f"moment grows steadily, to more than twice its aligned value at +25°; with negative yaw it first falls and "
        f"rises only beyond −10°. Wind shear and the 6° shaft tilt already make the inflow vary around the "
        f"revolution, and yaw adds to or cancels this depending on its direction. The mean tower-top yaw moment "
        f"changes sign with the misalignment. In the turbulent database, however, yaw within ±20° has only a weak "
        f"effect on the fatigue loads compared with turbulence ({{F:sens}}).")
    d.fig("results/figures/d2_yaw.png", "Left: power of the misaligned rotor, steady sweep and turbulent database "
          "cases. Right: steady sweep at 8 m/s, range of the blade-root flap moment over one revolution and mean "
          "tower-top yaw moment.", "yaw")
    d.fig("media/d2_database_cases.gif", "Four contrasting cases of the database rendered from the simulation, each "
          "around its largest blade-root flap moment; the arrows show the direction of the inflow.", "anim",
          width=600)

    d.chapter("4 Verification against requirements")
    rows = [["ID", "Requirement", "Result", "Status"]]
    for r in S["requirements"]:
        rows.append([r["id"], r["requirement"], r["result"], "pass" if r["ok"] else "fail"])
    d.table(rows, "Requirements of the database (REQUIREMENTS.md, written by the code).", "req",
            widths=[900, 4200, 2900, 1070])
    d.p(requirements_text(S))

    d.chapter("5 Conclusions")
    d.bullets(conclusions(S))


def sensitivity_text(S):
    c = S["correlations"]
    ins, outs = c["below rated"]["inputs"], c["below rated"]["outputs"]

    def r(region, o, i):
        return c[region]["matrix"][outs.index(o)][ins.index(i)]

    return (f"Below rated, wind speed dominates the mean values, the extremes and the blade loads (rank correlation "
            f"{r('below rated', 'P_mean', 'U'):+.2f} for power, {r('below rated', 'DEL_flap', 'U'):+.2f} for the flap "
            f"DEL), while the tower DELs follow turbulence (fore-aft {r('below rated', 'DEL_twr_fa', 'TI'):+.2f}, "
            f"side-side {r('below rated', 'DEL_twr_ss', 'TI'):+.2f}). Above rated the power is held constant and the "
            f"mean thrust and the largest flap moment fall with wind speed "
            f"({r('above rated', 'thrust_mean', 'U'):+.2f}, {r('above rated', 'flap_max', 'U'):+.2f}) as the blades "
            f"pitch out. Turbulence becomes the main driver of nearly every fatigue load (tower fore-aft "
            f"{r('above rated', 'DEL_twr_fa', 'TI'):+.2f}, tower-top yaw {r('above rated', 'DEL_tt_yaw', 'TI'):+.2f}) "
            f"and of the pitch activity ({r('above rated', 'pitch_std', 'TI'):+.2f}). Shear matters for the blades "
            f"only: the flap and edge DELs above rated correlate with it ({r('above rated', 'DEL_flap', 'shear'):+.2f}"
            f", {r('above rated', 'DEL_edge', 'shear'):+.2f}) because a sheared inflow varies once per revolution. "
            f"Yaw misalignment within ±20° shows no strong monotonic effect on any output except the power below "
            f"rated, discussed in Section 3.5. Correlations capture monotonic trends only; interactions between the "
            f"inputs are left to the surrogate models of D3.")


def seed_text(sc):
    def g(U, k):
        return 100 * sc[U][k]

    return (f"With five seeds per operating point ({{F:seeds}}), mean power above rated varies by less than "
            f"{max(g('12.0', 'P_mean'), g('18.0', 'P_mean')):.1f} %, because the controller holds it. At 8 m/s it "
            f"varies by {g('8.0', 'P_mean'):.1f} %: the mean wind of a 300 s turbulent field differs by a few per "
            f"cent between seeds, and power below rated grows with its cube. The fatigue loads vary more. The flap "
            f"DEL changes by {g('8.0', 'DEL_flap'):.0f} %, {g('12.0', 'DEL_flap'):.0f} % and "
            f"{g('18.0', 'DEL_flap'):.0f} % at 8, 12 and 18 m/s, and the tower side-side DEL, which is excited "
            f"weakly and irregularly, by {g('12.0', 'DEL_twr_ss'):.0f}–{g('8.0', 'DEL_twr_ss'):.0f} %; the edge DEL, "
            f"dominated by the regular gravity load, by less than {max(g(U, 'DEL_edge') for U in sc):.0f} %. This is "
            f"the noise floor of the database: a surrogate model trained on single 300 s simulations cannot be more "
            f"accurate than this, and D3 treats it as observation noise rather than trying to fit it.")


def requirements_text(S):
    req = {r["id"]: r for r in S["requirements"]}
    t = ("The database is complete and the larger solver step is verified. ")
    t += ("The measured turbulence intensity lies within the band of REQ-07. " if req["REQ-07"]["ok"] else
          "The measured turbulence intensity falls outside the band of REQ-07, for the reason given in Section 3.1. ")
    t += ("The seed-to-seed variation of all DELs stays below 10 %." if req["REQ-08"]["ok"] else
          "The seed-to-seed variation of some DELs is above 10 % (REQ-08): 300 s is short for fatigue statistics. "
          "Longer simulations or more seeds per point would reduce it at proportional cost; here the variation is "
          "measured and carried into D3 as noise instead.")
    return t


def conclusions(S):
    yf = S["yaw_fit"]
    return [
        f"A database of {S['n_ok']} turbulent OpenFAST simulations of the IEA 15 MW over wind speed, turbulence, "
        f"shear and yaw misalignment is in place, with statistics, extremes and DELs of seven load channels and a "
        f"10 Hz time series per case.",
        "Mean power and thrust follow the steady curves of D1; fatigue loads depend strongly on turbulence, above "
        "rated more than on wind speed itself, and the blade loads also on shear.",
        f"Rotor overspeed above 110 % of rated occurs in {100 * S['share_over_110pct']:.0f} % of the cases, the "
        f"controller target of D4.",
        f"The power of the misaligned rotor follows cos^{yf['p_sweep']:.2f} γ in this twin, a larger loss than the "
        f"cos^1.88 of FLORIS and the CFD of the wake-steering study; positive yaw doubles the cyclic flap load at "
        f"25°, negative yaw does not.",
        "The seed study quantifies the statistical noise of single 300 s simulations; D3 fits surrogate models "
        "for power and the DELs with this noise level built in.",
    ]


def main():
    S = json.load(open(os.path.join(ROOT, "results", "data", "d2_summary.json")))
    d = Doc(REFS)
    build(d, S)
    refs = d.resolve()
    d.chapter("References")
    d.blocks.append({"type": "refs", "items": refs})
    content = {
        "series_label": "Report D2 of 6", "series_name": "Digital twin of the IEA 15 MW wind turbine",
        "title": "Simulation database of the IEA 15 MW twin: loads over wind, turbulence, shear and yaw",
        "subtitle": f"{S['n_cases']} turbulent OpenFAST simulations with ROSCO, damage-equivalent loads, sensitivity "
                    f"and statistical uncertainty",
        "author": "Mahdi Asqarian", "location": "Bremen, Germany", "date": "December 2026",
        "repo": "github.com/Matt1365/wind-turbine-digital-twin", "running_head": "D2 · Simulation database",
        "abstract": abstract(S),
        "keywords": "wind turbine; IEA 15 MW; OpenFAST; load database; damage-equivalent load; Sobol design; "
                    "turbulence; yaw misalignment; uncertainty",
        "blocks": d.blocks,
    }
    js = os.path.join(HERE, "report_d2.json")
    json.dump(content, open(js, "w"), ensure_ascii=False)
    subprocess.run(["node", os.path.join(HERE, "render.js"), js, os.path.join(HERE, "D2_simulation_database.docx")],
                   check=True)
    os.remove(js)


def abstract(S):
    yf = S["yaw_fit"]
    worst = max(v for U in S["seed_cov"] for k, v in S["seed_cov"][U].items() if k.startswith("DEL"))
    return [
        f"The physics twin of the IEA 15 MW turbine (OpenFAST with ROSCO) is run over a scrambled Sobol design of "
        f"{S['n_sobol']} turbulent cases spanning wind speed 4–24 m/s, turbulence intensity, wind shear and yaw "
        f"misalignment of ±20°, plus a five-seed study at three wind speeds and a steady yaw sweep. Each case "
        f"yields load statistics, extremes and damage-equivalent loads of blades, tower, nacelle and shaft.",
        f"Mean power and thrust stay on the steady curves, while fatigue loads are driven by turbulence, above "
        f"rated more than by wind speed, and the blade loads also by shear. The rotor exceeds 110 % of rated speed in "
        f"{100 * S['share_over_110pct']:.0f} % of the cases. The power of the misaligned rotor follows "
        f"cos^{yf['p_sweep']:.2f} of the yaw angle, a larger loss than the engineering wake model assumes. Between turbulence seeds the damage-equivalent loads of a 300 s "
        f"simulation vary by up to {100 * worst:.0f} %, which sets the noise floor for the surrogate models of the "
        f"next phase.",
    ]


if __name__ == "__main__":
    main()
