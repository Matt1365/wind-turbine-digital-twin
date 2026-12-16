"""Build report D3 (surrogate models) as a Word document (needs node with the docx package).
Usage: python report/build_report_d3.py"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, HERE)
from doc import Doc                      # noqa: E402
from build_report_d1 import SERIES       # noqa: E402

REFS = {
    "d1": "Asqarian, M. (2026). Physics twin of the IEA 15 MW turbine with OpenFAST and ROSCO. Report D1 of the "
          "series Digital twin of the IEA 15 MW wind turbine. github.com/Matt1365/wind-turbine-digital-twin.",
    "d2": "Asqarian, M. (2026). Simulation database of the IEA 15 MW twin: loads over wind, turbulence, shear and "
          "yaw. Report D2 of the series Digital twin of the IEA 15 MW wind turbine.",
    "rasmussen": "Rasmussen, C. E., & Williams, C. K. I. (2006). Gaussian Processes for Machine Learning. MIT "
                 "Press, Cambridge, MA.",
    "lakshmi": "Lakshminarayanan, B., Pritzel, A., & Blundell, C. (2017). Simple and scalable predictive "
               "uncertainty estimation using deep ensembles. Advances in Neural Information Processing Systems 30.",
    "dimitrov": "Dimitrov, N., Kelly, M. C., Vignaroli, A., & Berg, J. (2018). From wind to loads: wind turbine "
                "site-specific load estimation with surrogate models trained on high-fidelity load databases. "
                "Wind Energy Science, 3(2), 767–790.",
    "schroder": "Schröder, L., Dimitrov, N. K., Verelst, D. R., & Sørensen, J. A. (2018). Wind turbine "
                "site-specific load estimation using artificial neural networks calibrated by means of "
                "high-fidelity load simulations. Journal of Physics: Conference Series, 1037, 062027.",
    "iec": "IEC 61400-1:2019. Wind energy generation systems: Part 1: Design requirements. International "
           "Electrotechnical Commission, Geneva.",
    "mckay": "McKay, M. D., Beckman, R. J., & Conover, W. J. (1979). A comparison of three methods for selecting "
             "values of input variables in the analysis of output from a computer code. Technometrics, 21(2), "
             "239–245.",
    "sklearn": "Pedregosa, F. et al. (2011). Scikit-learn: machine learning in Python. Journal of Machine Learning "
               "Research, 12, 2825–2830.",
}

LABEL = {"P_mean": "mean power", "rpm_max": "max rotor speed", "thrust_mean": "mean thrust",
         "flap_max": "max flap moment", "tip_oop_max": "max tip deflection", "DEL_flap": "DEL blade flap",
         "DEL_edge": "DEL blade edge", "DEL_twr_fa": "DEL tower fore-aft", "DEL_twr_ss": "DEL tower side-side",
         "DEL_tt_tilt": "DEL tower-top tilt", "DEL_tt_yaw": "DEL tower-top yaw", "DEL_shaft": "DEL shaft bending"}


def pc(x):
    return f"{100 * x:.1f} %"


def sci(x):
    e = int(f"{x:.0e}".split("e")[1])
    return f"{x / 10 ** e:.1f}·10^{e}"


def build(d, S):
    cv, te, fl = S["cv"], S["test"], S["noise_floor"]
    pv = S["prior_variants"]
    d.note("This report continues D2 {R:d2}, which built a database of turbulent simulations of the IEA 15 MW twin "
           "of D1 {R:d1}. Here the database is turned into fast models of power and loads that carry their own "
           "uncertainty.")
    d.chapter("1 Introduction")
    d.p("One OpenFAST simulation of the twin takes about four minutes. Uses of a digital twin such as site-specific "
        "load assessment, controller tuning or comparing the turbine with its measured behaviour need the response "
        "many thousands of times. Surrogate models trained on a load database answer in microseconds "
        "{R:dimitrov, schroder}; the question is how accurate they are, and whether their stated uncertainty can be "
        "trusted. This report trains four kinds of surrogate on the D2 database, tests them on simulations they "
        "have not seen, compares their errors with the statistical noise of the simulations themselves, and uses "
        "the best one to compare the lifetime loads of a turbine at two sites.")
    d.table([["Report", "Topic"]] + [[c + (" (this report)" if c == "D3" else ""), t] for c, t in SERIES],
            "The report series.", "series", widths=[2000, 7070])

    d.chapter("2 Method")
    d.h2("2.1 Data")
    d.p(f"Training data are the {S['n_train']} Sobol cases of D2: four inputs (hub-height wind speed U, turbulence "
        f"intensity TI, shear exponent α, yaw misalignment γ) and twelve outputs, from mean power to the "
        f"damage-equivalent loads (DEL) of seven load channels. For an independent test, {S['n_test']} new "
        f"simulations were run with the same set-up on a Latin hypercube {{R:mckay}} over the same ranges, with new "
        f"turbulence seeds. The five-seed study of D2 gives the noise floor: the scatter of an output between "
        f"simulations that differ only in the random turbulence. No model can predict a single 300 s simulation "
        f"better than this.")
    d.h2("2.2 Models")
    d.table([["Model", "Form", "Uncertainty"],
             ["Gaussian process (GP)", "Matérn 5/2 kernel with one length scale per input, plus a white-noise term "
                                       "{R:rasmussen}", "posterior variance plus learned noise"],
             ["NN ensemble", "8 networks of 2 × 32 tanh units, each on a bootstrap resample {R:lakshmi}",
              "spread of the members plus out-of-bag residual"],
             ["Quadratic surface", "all linear, square and cross terms of the four inputs, ridge-regularised",
              "residual standard deviation"],
             ["Wind-speed table", "mean per 2 m/s wind-speed bin, linear interpolation (the usual first step)",
              "residual standard deviation"]],
            "The four surrogate models (scikit-learn {R:sklearn}).", "models", widths=[2100, 4600, 2370])
    d.p(f"All outputs are positive and modelled in logarithmic form, so errors and intervals are relative, and "
        f"inputs are scaled to [0, 1] over the design ranges. For mean power and thrust the models do not start "
        f"from zero: they learn the ratio to the steady curves of D1, evaluated at an effective wind speed "
        f"U·cos^(p/3)γ with p = {S['p_yaw']:.2f} from the yaw sweep of D2. Below rated this reproduces the "
        f"cos^p power loss in yaw, above rated the controller makes up for it, as in the simulations. The "
        f"predicted mean power is limited to 15.1 MW, the largest 300 s mean in the database, because the "
        f"controller holds rated power.")
    d.p("Accuracy is measured as the root-mean-square error normalised by the mean of the output (NRMSE), in 8-fold "
        "cross-validation on the 64 training cases and on the 16 test cases with models trained on all 64. "
        "Calibration is the share of simulated values inside the 95 % prediction interval.")

    d.chapter("3 Results")
    d.h2("3.1 Accuracy against the noise floor")
    rows = [["Output", "Noise floor", "GP (CV)", "GP (test)", "NN (CV)", "Table (CV)", "GP 95 % coverage (CV)"]]
    for o in S["outputs"]:
        rows.append([LABEL[o], pc(fl[o]), pc(cv["GP"][o]["nrmse"]), pc(te["GP"][o]["nrmse"]),
                     pc(cv["NN ensemble"][o]["nrmse"]), pc(cv["wind-speed table"][o]["nrmse"]),
                     f"{100 * cv['GP'][o]['coverage95']:.0f} %"])
    d.table(rows, "Normalised RMSE of the surrogates and the noise floor of the simulations.", "acc",
            widths=[2000, 1100, 1000, 1000, 1000, 1100, 1870])
    ratio = [cv["GP"][o]["nrmse"] / fl[o] for o in S["outputs"] if o.startswith("DEL")]
    best = sum(min(cv, key=lambda mn: cv[mn][o]["nrmse"]) == "GP" for o in S["outputs"])
    d.p(f"The GP is the most accurate model in cross-validation for {best} of the twelve outputs ({{T:acc}}, {{F:acc}}). Mean power and "
        f"maximum rotor speed are predicted within {pc(cv['GP']['P_mean']['nrmse'])} and "
        f"{pc(cv['GP']['rpm_max']['nrmse'])}. The DELs are harder: in cross-validation the GP error is between "
        f"{min(ratio):.1f} and {max(ratio):.1f} times the noise floor, i.e. at most about twice the scatter "
        f"that the turbulence alone produces. The tower side-side DEL is the extreme case: its noise floor is "
        f"{pc(fl['DEL_twr_ss'])} and no model predicts it better than {pc(min(cv[m]['DEL_twr_ss']['nrmse'] for m in cv))}. "
        f"The wind-speed table, which ignores turbulence, shear and yaw, is adequate for mean power but misses "
        f"the DELs by 36–52 %: the inputs that D2 identified as load drivers are needed.")
    d.fig("results/figures/d3_accuracy.png", "Prediction error of the four surrogates (bars: cross-validation; "
          "black marks: independent test set) against the noise floor (circles).", "acc")
    d.p(f"On the independent test set the GP errors are of the same size as in cross-validation, for the blade "
        f"flap DEL even lower ({pc(te['GP']['DEL_flap']['nrmse'])}); with 16 cases the test errors themselves "
        f"are uncertain by roughly a quarter of their value. The NN ensemble comes close to the GP and beats it "
        f"only for the flap DEL in cross-validation, and the quadratic surface cannot follow the change of physics at rated "
        f"wind speed.")
    d.h2("3.2 Physics in the model")
    rows = [["Output", "Prior", "CV", "Test"]]
    for o in ("P_mean", "thrust_mean"):
        for name, r in pv[o].items():
            rows.append([LABEL[o], name, pc(r["cv"]["nrmse"]), pc(r["test"]["nrmse"])])
    d.table(rows, "GP error for mean power and thrust with different physics priors.", "prior",
            widths=[2200, 3000, 1900, 1970])
    p0, p1, p2 = (pv["P_mean"][k] for k in ("no prior", "steady curve", "steady curve with yaw"))
    t1, t2 = pv["thrust_mean"]["steady curve"], pv["thrust_mean"]["steady curve with yaw"]
    d.p(f"Without a prior the GP must learn the kink of the power curve at rated wind speed from 64 points and "
        f"misses by {pc(p0['cv']['nrmse'])} in cross-validation ({{T:prior}}). Learning the ratio to the steady "
        f"curve of D1 brings this to {pc(p1['cv']['nrmse'])}. On the test set, however, this first version missed "
        f"one case near rated wind speed with 19° yaw by about 14 % in power, giving {pc(p1['test']['nrmse'])} for "
        f"power and {pc(t1['test']['nrmse'])} for thrust. The GP had learned almost no dependence on yaw: the "
        f"length scale for yaw was at its upper bound, because only a third of the cases lie below rated, where "
        f"yaw costs power. Adding the yaw dependence measured in D2 to the prior gives "
        f"{pc(p2['cv']['nrmse'])} and {pc(p2['test']['nrmse'])} for power and {pc(t2['test']['nrmse'])} for "
        f"thrust. The yaw term was added after that first test-set evaluation, so for these two outputs the test "
        f"set is no longer fully independent; both versions are reported. The lesson holds regardless: physics "
        f"that is already known, the steady power curve, the cosine law of yaw, the rated-power limit, is "
        f"cheaper to put into the model than to learn from data.")
    d.h2("3.3 Prediction intervals")
    d.p(f"The 95 % intervals of the GP contain on average {S['cov_cv'] * 100:.0f} % of the simulated values in "
        f"cross-validation and {S['cov_test'] * 100:.0f} % on the test set ({{F:parity}}): slightly narrow, but "
        f"usable. They are widest for the DELs, which reflects the noise the GP has learned. Its white-noise term "
        f"corresponds to a scatter of {100 * S['gp_noise_std_log']['DEL_flap']:.0f} % for the flap DEL and "
        f"{100 * S['gp_noise_std_log']['DEL_twr_ss']:.0f} % for the tower side-side DEL, of the same order as "
        f"the seed scatter measured in D2 ({pc(fl['DEL_flap'])} and {pc(fl['DEL_twr_ss'])}). The GP thus "
        f"separates the noise of the simulations from the trend, as intended.")
    d.fig("results/figures/d3_parity.png", "GP predictions against OpenFAST with 95 % intervals: cross-validation "
          "(blue) and the new test cases (orange).", "parity")
    d.h2("3.4 What the surrogate has learned")
    rs = S["response_15ms"]
    d.p(f"{{F:response}} shows the GP over wind speed at three turbulence levels. Mean power follows the steady "
        f"curve with a small turbulence effect near rated. The DELs rise with wind speed and, more strongly, with "
        f"turbulence: at 15 m/s, going from 6 % to 18 % turbulence multiplies the flap DEL by "
        f"{rs['DEL_flap']['ratio']:.1f}, the tower fore-aft DEL by {rs['DEL_twr_fa']['ratio']:.1f} and the "
        f"tower-top yaw DEL by {rs['DEL_tt_yaw']['ratio']:.1f}. The length scales of the GP confirm the sensitivity found in D2: for the tower DELs "
        f"turbulence has the shortest length scale, shear and yaw the longest; for the flap DEL shear matters "
        f"too. {{F:anim}} shows the flap-DEL surface as the shear changes.")
    d.fig("results/figures/d3_response.png", "GP response over wind speed at 6, 12 and 18 % turbulence intensity "
          "(limited to IEC class A at high wind speed), shear 0.12, no yaw, with 95 % bands.", "response")
    d.fig("media/d3_surrogate_surface.gif", "The GP surface of the blade-root flap DEL over wind speed and "
          "turbulence intensity as the shear exponent changes from 0 to 0.30 and back, with the 95 % bounds and "
          "the simulations near the current shear.", "anim", width=560)
    m = {o: S["cv_measured_inflow_gp"][o]["nrmse"] for o in S["outputs"]}
    d.p(f"A digital twin in operation would see the inflow through its own measurements rather than through the "
        f"design values. Trained on the turbulence intensity measured at the hub over the 300 s instead of the "
        f"target of the turbulent field, the GP predicts power slightly better ({pc(m['P_mean'])}) but the DELs "
        f"clearly worse (flap {pc(m['DEL_flap'])}, tower fore-aft {pc(m['DEL_twr_fa'])}). A single point at "
        f"the hub does not describe the turbulence over a 240 m rotor; for load estimation from measurements, "
        f"rotor-effective quantities are needed, one of the targets of the state estimation in D5.")
    d.h2("3.5 Application: lifetime loads at two sites")
    s1, s2 = (S["sites"][k] for k in ("North Sea offshore", "Turbulent coastal site"))

    def r(a, b, o):
        return b[o][0] / a[o][0]

    d.p(f"With one evaluation taking about {S['gp_eval_s'] * 1e6:.0f} µs instead of {S['sim_runtime_s']:.0f} s "
        f"(about {sci(S['speedup'])} times faster in batches), questions that would need hundreds of simulations "
        f"become instant. As an example, the turbine is placed at two sites ({{T:sites}}): a North Sea site with "
        f"Weibull A = 11.3 m/s, k = 2.2, low turbulence (Iref = 0.12) and shear 0.10, and a turbulent coastal site "
        f"with A = 9.0 m/s, k = 2.0, Iref = 0.16 and shear 0.20. Lifetime DELs are the Weibull-weighted m-th-power "
        f"means of the DELs over the wind speeds; the uncertainty comes from 400 joint samples of the GP "
        f"{{R:iec}}.")
    rows = [["Quantity", "North Sea offshore", "Turbulent coastal site", "Ratio"]]
    rows.append(["Energy yield [GWh/year]", f"{s1['AEP_GWh'][0]:.1f} ({s1['AEP_GWh'][1]:.1f}–{s1['AEP_GWh'][2]:.1f})",
                 f"{s2['AEP_GWh'][0]:.1f} ({s2['AEP_GWh'][1]:.1f}–{s2['AEP_GWh'][2]:.1f})",
                 f"{s2['AEP_GWh'][0] / s1['AEP_GWh'][0]:.2f}"])
    for o in ("DEL_flap", "DEL_edge", "DEL_twr_fa", "DEL_twr_ss", "DEL_tt_yaw", "DEL_shaft"):
        rows.append([f"Lifetime {LABEL[o]} [MN m]", f"{s1[o][0]:.1f} ({s1[o][1]:.1f}–{s1[o][2]:.1f})",
                     f"{s2[o][0]:.1f} ({s2[o][1]:.1f}–{s2[o][2]:.1f})", f"{r(s1, s2, o):.2f}"])
    d.table(rows, "Energy yield (without losses) and lifetime DELs at two sites; brackets: 95 % interval from the "
            "GP.", "sites", widths=[2900, 2300, 2300, 1570])
    d.p(f"The coastal site yields {100 * (1 - s2['AEP_GWh'][0] / s1['AEP_GWh'][0]):.0f} % less energy but loads "
        f"the turbine more: the lifetime flap DEL is {100 * (r(s1, s2, 'DEL_flap') - 1):.0f} % higher, the tower "
        f"fore-aft DEL {100 * (r(s1, s2, 'DEL_twr_fa') - 1):.0f} % higher, while the gravity-dominated edge DEL "
        f"hardly changes ({{F:sites}}). The intervals are narrow enough to separate the sites for every load "
        f"except the tower side-side DEL, whose surrogate is the least certain. Such a comparison is what a "
        f"surrogate is for; a design load assessment would add the other load cases of the standard, a fatigue "
        f"model of the materials and the uncertainty of the site data.")
    d.fig("results/figures/d3_sites.png", "Lifetime DELs at the coastal site relative to the North Sea site, and "
          "annual energy yield, with 95 % intervals from the GP.", "sites")

    d.chapter("4 Verification against requirements")
    rows = [["ID", "Requirement", "Result", "Status"]]
    for q in S["requirements"]:
        rows.append([q["id"], q["requirement"], q["result"], "pass" if q["ok"] else "fail"])
    d.table(rows, "Requirements of the surrogate models (REQUIREMENTS.md, written by the code).", "req",
            widths=[900, 4300, 2800, 1070])
    worst2 = max((o for o in S["outputs"] if o.startswith("DEL") and o != "DEL_twr_ss"),
                 key=lambda o: te["GP"][o]["nrmse"])
    d.p(f"Power, calibration and speed meet their requirements. REQ-10 fails on the tower side-side DEL "
        f"({pc(te['GP']['DEL_twr_ss']['nrmse'])}); its noise floor alone ({pc(fl['DEL_twr_ss'])}) exceeds the "
        f"15 % threshold, so with 300 s simulations this requirement cannot be met for that channel. All other "
        f"DELs are within it, the largest being the {LABEL[worst2]} at {pc(te['GP'][worst2]['nrmse'])}. Longer "
        f"simulations or repeated seeds per design point would lower the floor; the GP already accounts for it "
        f"in its intervals.")

    d.chapter("5 Conclusions")
    s1, s2 = (S["sites"][k] for k in ("North Sea offshore", "Turbulent coastal site"))
    d.bullets([
        f"A Gaussian-process surrogate of the IEA 15 MW twin predicts mean power within "
        f"{pc(te['GP']['P_mean']['nrmse'])} and the damage-equivalent loads within about one to two times the "
        f"statistical noise of the simulations, about {sci(S['speedup'])} times faster than OpenFAST.",
        "Known physics in the model, the steady curves of D1, the yaw law of D2, the rated-power limit, "
        "matters more than the choice between a GP and a neural network: it cut the error for power and thrust "
        "by half.",
        f"The 95 % intervals of the GP contain {S['cov_test'] * 100:.0f} % of new simulations, and its learned "
        f"noise matches the seed scatter of D2.",
        "Turbulence must be described over the rotor: a surrogate driven by the hub-point turbulence of a "
        "300 s record predicts loads markedly worse.",
        f"With the surrogate, a site comparison over the full wind distribution takes milliseconds: the turbulent "
        f"coastal site yields {100 * (1 - s2['AEP_GWh'][0] / s1['AEP_GWh'][0]):.0f} % less energy and raises the "
        f"lifetime flap DEL by {100 * (s2['DEL_flap'][0] / s1['DEL_flap'][0] - 1):.0f} % and the tower fore-aft "
        f"DEL by {100 * (s2['DEL_twr_fa'][0] / s1['DEL_twr_fa'][0] - 1):.0f} %.",
        "D4 uses the twin and its surrogates to retune the controller against the rotor overspeed found in D1 "
        "and D2.",
    ])


def main():
    S = json.load(open(os.path.join(ROOT, "results", "data", "d3_summary.json")))
    S["p_yaw"] = json.load(open(os.path.join(ROOT, "results", "data", "d2_summary.json")))["yaw_fit"]["p_sweep"]
    S["cov_cv"] = sum(S["cv"]["GP"][o]["coverage95"] for o in S["outputs"]) / len(S["outputs"])
    S["cov_test"] = sum(S["test"]["GP"][o]["coverage95"] for o in S["outputs"]) / len(S["outputs"])
    d = Doc(REFS)
    build(d, S)
    refs = d.resolve()
    d.chapter("References")
    d.blocks.append({"type": "refs", "items": refs})
    te = S["test"]["GP"]
    content = {
        "series_label": "Report D3 of 6", "series_name": "Digital twin of the IEA 15 MW wind turbine",
        "title": "Surrogate models of power and loads for the IEA 15 MW twin",
        "subtitle": "Gaussian process, neural-network ensemble and baselines, validated against new simulations "
                    "and the statistical noise floor, with a site-specific lifetime load comparison",
        "author": "Mahdi Asqarian", "location": "Bremen, Germany", "date": "December 2026",
        "repo": "github.com/Matt1365/wind-turbine-digital-twin", "running_head": "D3 · Surrogate models",
        "abstract": [
            f"Four surrogate models, a Gaussian process (GP), a neural-network ensemble, a quadratic response "
            f"surface and a wind-speed look-up table, are trained on the {S['n_train']}-case load database of the "
            f"IEA 15 MW OpenFAST twin and tested in cross-validation, on {S['n_test']} new simulations and against "
            f"the seed-to-seed noise of the simulations.",
            f"The GP is the most accurate: mean power within {pc(te['P_mean']['nrmse'])}, maximum rotor speed "
            f"within {pc(te['rpm_max']['nrmse'])}, and damage-equivalent loads within about one to two times the "
            f"noise floor, with 95 % intervals that contain {S['cov_test'] * 100:.0f} % of the new simulations. "
            f"Putting known physics into the model, the steady power curve, the yaw law and the rated-power "
            f"limit, halves the error for power and thrust. One evaluation takes microseconds, which makes a "
            f"lifetime load comparison of two sites instant.",
        ],
        "keywords": "digital twin; surrogate model; Gaussian process; neural network ensemble; wind turbine loads; "
                    "damage-equivalent load; uncertainty; IEA 15 MW; OpenFAST",
        "blocks": d.blocks,
    }
    js = os.path.join(HERE, "report_d3.json")
    json.dump(content, open(js, "w"), ensure_ascii=False)
    subprocess.run(["node", os.path.join(HERE, "render.js"), js, os.path.join(HERE, "D3_surrogate_models.docx")],
                   check=True)
    os.remove(js)


if __name__ == "__main__":
    main()
