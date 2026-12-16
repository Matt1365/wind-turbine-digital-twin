"""Build report D4 (controller tuning) as a Word document (needs node with the docx package).
Usage: python report/build_report_d4.py"""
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
    "d3": "Asqarian, M. (2026). Surrogate models of power and loads for the IEA 15 MW twin. Report D3 of the series "
          "Digital twin of the IEA 15 MW wind turbine.",
    "rosco": "Abbas, N. J., Zalkind, D. S., Pao, L., & Wright, A. (2022). A reference open-source controller for "
             "fixed and floating offshore wind turbines. Wind Energy Science, 7(1), 53–73.",
    "optuna": "Akiba, T., Sano, S., Yanase, T., Ohta, T., & Koyama, M. (2019). Optuna: a next-generation "
              "hyperparameter optimization framework. Proceedings of the 25th ACM SIGKDD Conference, 2623–2631.",
    "tpe": "Bergstra, J., Bardenet, R., Bengio, Y., & Kégl, B. (2011). Algorithms for hyper-parameter optimization. "
           "Advances in Neural Information Processing Systems 24.",
    "iec": "IEC 61400-1:2019. Wind energy generation systems: Part 1: Design requirements. International "
           "Electrotechnical Commission, Geneva.",
    "bossanyi": "Bossanyi, E. A. (2000). The design of closed loop controllers for wind turbines. Wind Energy, 3(3), "
                "149–163.",
    "fanova": "Hutter, F., Hoos, H., & Leyton-Brown, K. (2014). An efficient approach for assessing hyperparameter "
              "importance. Proceedings of the 31st International Conference on Machine Learning, 754–762.",
    "gaertner": "Gaertner, E. et al. (2020). Definition of the IEA 15-Megawatt Offshore Reference Wind Turbine. "
                "NREL/TP-5000-75698, National Renewable Energy Laboratory, Golden, CO.",
}


def pct(x, sign=True, nd=1):
    return f"{100 * x:+.{nd}f} %" if sign else f"{100 * x:.{nd}f} %"


def build(d, S):
    sel, base, rel, life = S["selected"], S["baseline_tuning_set"], S["lifetime_rel"], S["lifetime"]
    p, tm = sel["params"], sel["tuning_metrics"]
    d.note("This report continues D1 {R:d1}, D2 {R:d2} and D3 {R:d3}. D1 found that the baseline ROSCO controller "
           "lets the rotor of the IEA 15 MW turbine overspeed by 20 % in a fast wind step, and D2 found more than "
           "110 % of rated speed in a fifth of the turbulent cases. Here the controller is retuned with the twin.")
    d.chapter("1 Introduction")
    d.p("The controller decides how a wind turbine turns wind into power and loads. Above rated wind speed the "
        "pitch controller holds the rotor speed by turning the blades; how fast it reacts sets the overspeed in "
        "gusts, the fatigue of tower and blades, and the wear of the pitch bearings {R:bossanyi}. The reference "
        "controller of the IEA 15 MW turbine {R:gaertner} is ROSCO {R:rosco}, tuned by its authors with a generic "
        "procedure. This report asks whether the digital twin can find a better compromise, and checks the answer "
        "on conditions the optimiser has not seen.")
    d.table([["Report", "Topic"]] + [[c + (" (this report)" if c == "D4" else ""), t] for c, t in SERIES],
            "The report series.", "series", widths=[2000, 7070])

    d.chapter("2 Method")
    d.h2("2.1 What is tuned")
    d.table([["Parameter", "Meaning", "Range"],
             ["kp", "factor on the gain-scheduled proportional pitch gain (PC_GS_KP)", "0.4–3.0"],
             ["ki", "factor on the gain-scheduled integral pitch gain (PC_GS_KI)", "0.4–3.0"],
             ["lpf", "factor on the corner frequency of the low-pass filter on the measured generator speed "
                     "(baseline 1.01 rad/s)", "0.5–2.0"],
             ["const_power", "torque above rated: constant torque (baseline) or constant power", "0 or 1"]],
            "Controller parameters of the search.", "params", widths=[1500, 5900, 1670])
    d.p("A fifth option, ROSCO's tower fore-aft damper (nacelle acceleration fed back to the pitch), was tested "
        "first in a turbulent case at 14 m/s and dropped: with a positive gain the tower DEL rose by about 5 %, "
        "with a negative gain the response became unstable. Making it work would need its own filter design "
        "around the first tower mode, which was left outside this study.")
    d.h2("2.2 Optimisation")
    d.p(f"Each candidate controller runs three simulations with exactly the same wind (common random numbers, so "
        f"differences come from the controller only): turbulent wind at 13 and 19 m/s (IEC class B, 260 s, "
        f"statistics over the last 200 s) and a wind step 8 to 12 to 16 m/s. Two objectives are minimised: the "
        f"largest rotor speed in the three cases, as overspeed above rated, and the tower-base fore-aft DEL "
        f"relative to the baseline. Three constraints protect the rest: mean power at least 99.5 % of the "
        f"baseline, pitch travel at most 1.5 times the baseline (actuator duty) and blade flap DEL at most 5 % "
        f"above the baseline. The multi-objective TPE sampler {{R:tpe}} of Optuna {{R:optuna}} ran {S['n_trials']} "
        f"trials, the first being the baseline itself and the first 12 sampled at random. The selected "
        f"controller is, among the feasible trials on the Pareto front, the one with the lowest overspeed that "
        f"does not increase the tower DEL.")
    d.h2("2.3 Verification")
    d.p(f"The selected controller and the baseline are then compared on conditions not used in the tuning: "
        f"turbulent wind at 8, 10, …, 22 m/s with two new seeds each (360 s, statistics after 60 s), the IEC "
        f"extreme operating gust {{R:iec}} at 12, 16 and 20 m/s (amplitudes "
        f"{', '.join(f'{v:.1f}' for v in S['gust_amplitude'].values())} m/s), and the wind-step sequence of D1. "
        f"Lifetime DELs and energy are weighted with the Weibull distribution of the North Sea site of D3 "
        f"(A = 11.3 m/s, k = 2.2) over 8–22 m/s.")

    d.chapter("3 Results")
    d.h2("3.1 What the optimiser found")
    imp = S["importance"]
    d.p(f"Of the {S['n_trials']} trials, {S['n_feasible']} satisfied all constraints ({{F:pareto}}). Larger pitch "
        f"gains, especially a larger integral gain, made the response worse and often violated the pitch-travel "
        f"constraint; constant-power control above rated raised both overspeed and tower load. The clearest gain "
        f"came from the speed filter: with a higher corner frequency the controller sees speed changes earlier. "
        f"{importance_text(imp)} The selected trial {sel['trial']} uses kp × {p['kp']:.2f}, ki × {p['ki']:.2f}, "
        f"a filter corner frequency × {p['lpf']:.2f} ({1.0081 * p['lpf']:.2f} rad/s) and constant torque. On the "
        f"tuning cases it reduces the overspeed from {base['overspeed_pct']:.1f} % to "
        f"{tm['obj_overspeed_pct']:.1f} % and the tower DEL by {100 * (1 - tm['obj_DEL_twr_fa_rel']):.0f} %, with "
        f"{100 * (1 - tm['n_DEL_flap']):.0f} % lower flap DEL, {100 * (1 - tm['n_pitch_travel']):.0f} % less pitch "
        f"travel and unchanged power.")
    d.fig("results/figures/d4_pareto.png", "Left: the two objectives of all trials, Pareto front, baseline and "
          "selected controller. Right: feasible trials in the plane of the two gain factors, coloured by "
          "overspeed.", "pareto")
    d.h2("3.2 Verification in turbulent wind")
    d.p(verify_text(S))
    d.fig("results/figures/d4_verification.png", "Baseline and tuned controller on new turbulence seeds: bars are "
          "the mean of two seeds, dots the single simulations.", "verify")
    d.h2("3.3 Extreme gust and wind steps")
    d.p(gust_text(S))
    d.fig("results/figures/d4_gust.png", "IEC extreme operating gust at 12, 16 and 20 m/s: wind, rotor speed and "
          "pitch of both controllers.", "gust")
    d.fig("media/d4_gust_comparison.gif", "Both controllers in the extreme operating gust at 16 m/s, rendered from "
          "the simulation, with rotor speed and pitch below.", "anim", width=560)
    d.h2("3.4 Lifetime at the North Sea site")
    rows = [["Quantity (8–22 m/s, Weibull-weighted)", "Baseline", "Tuned", "Change"]]
    for k, lab, f in (("energy_GWh_8_22", "Energy [GWh/year]", "{:.2f}"), ("DEL_twr_fa", "DEL tower fore-aft [MN m]",
                                                                            "{:.1f}"),
                      ("DEL_flap", "DEL blade flap [MN m]", "{:.1f}"), ("DEL_shaft_tq", "DEL generator torque [kN m]",
                                                                         "{:.0f}"),
                      ("pitch_travel", "Pitch travel [deg/s]", "{:.3f}")):
        rows.append([lab, f.format(life["baseline"][k]), f.format(life["tuned"][k]),
                     pct(rel[k] - 1, nd=2 if k.startswith("energy") else 1)])
    d.table(rows, "Lifetime comparison over the verification cases.", "life", widths=[3900, 1700, 1700, 1770])
    d.p(lifetime_text(S))
    d.h2("3.5 Why the gain shrank")
    tm = S["selected"]["tuning_metrics"]
    d.p(f"On the tuning cases the selected controller reduced the tower DEL by "
        f"{100 * (1 - tm['obj_DEL_twr_fa_rel']):.0f} %, on the verification cases by "
        f"{100 * (1 - S['lifetime_rel']['DEL_twr_fa']):.1f} %. With only two turbulent fields in the tuning set "
        f"and 36 trials choosing the best of many, part of the apparent improvement is fitted to those two "
        f"particular wind fields, the optimiser's version of over-fitting. A larger tuning set (more seeds and "
        f"wind speeds per trial) or the surrogate approach of D3 applied to controller parameters would reduce "
        f"this, at higher cost. The verification on separate seeds is what makes the remaining improvement "
        f"credible: smaller, but consistent across wind speeds.")

    d.chapter("4 Verification against requirements")
    rows = [["ID", "Requirement", "Result", "Status"]]
    for q in S["requirements"]:
        rows.append([q["id"], q["requirement"], q["result"], "pass" if q["ok"] else "fail"])
    d.table(rows, "Requirements of the controller tuning (REQUIREMENTS.md, written by the code).", "req",
            widths=[900, 4300, 2800, 1070])
    d.p(req_text(S))
    d.chapter("5 Conclusions")
    d.bullets(conclusions(S))


def importance_text(imp):
    if "error" in imp:
        return ""
    o = imp["overspeed"]
    t = imp["tower_DEL"]
    top_o = max(o, key=o.get)
    top_t = max(t, key=t.get)
    return (f"An fANOVA importance analysis {{R:fanova}} of the trials attributes {100 * o[top_o]:.0f} % of the "
            f"variation in overspeed to {name(top_o)} and {100 * t[top_t]:.0f} % of the variation in tower DEL to "
            f"{name(top_t)}.")


def name(k):
    return {"kp": "the proportional gain", "ki": "the integral gain", "lpf": "the speed-filter frequency",
            "const_power": "the torque mode"}[k]


def verify_text(S):
    rb, rt = S["rpm_max_turb"]["baseline"], S["rpm_max_turb"]["tuned"]
    U = S["rpm_max_by_speed"]["U"]
    b, t = S["rpm_max_by_speed"]["baseline"], S["rpm_max_by_speed"]["tuned"]
    dmax = max(range(len(U)), key=lambda i: b[i] - t[i])
    pv = S["per_speed_rel"]
    return (f"On the new seeds ({{F:verify}}) the gain is smaller than on the tuning cases. The highest rotor speed "
            f"over all turbulent cases falls from {rb:.2f} rpm ({100 * (rb / 7.56 - 1):.0f} % above rated) to "
            f"{rt:.2f} rpm ({100 * (rt / 7.56 - 1):.0f} %), most at high wind speed ({U[dmax]:.0f} m/s: "
            f"{b[dmax]:.2f} to {t[dmax]:.2f} rpm, mean of two seeds); between 10 and 16 m/s the two controllers "
            f"differ by less than 0.02 rpm. The tower fore-aft DEL is lower at every wind speed above 8 m/s, by "
            f"{100 * (1 - max(pv['DEL_twr_fa'][1:])):.0f}–{100 * (1 - min(pv['DEL_twr_fa'][1:])):.0f} %, and the "
            f"pitch travel by {100 * (1 - max(pv['pitch_travel'][1:])):.0f}–"
            f"{100 * (1 - min(pv['pitch_travel'][1:])):.0f} %; mean power is unchanged. Because the speed filter "
            f"also feeds the torque controller, the response below rated changes slightly too: at 8 m/s the flap "
            f"DEL of one seed is higher with the tuned controller ({100 * (pv['DEL_flap'][0] - 1):+.0f} % on "
            f"average), a small effect on lifetime loads because blade loads at 8 m/s are low.")


def gust_text(S):
    e = S["eog_rpm_max"]
    st = S["step"]
    parts = [f"{U} m/s: {e['baseline'][U]:.2f} to {e['tuned'][U]:.2f} rpm" for U in e["baseline"]]
    return (f"In the extreme operating gust ({{F:gust}}) the wind first drops and then rises by 4–6 m/s within about "
            f"three seconds. The peak rotor speed is practically the same for both controllers ({'; '.join(parts)}). "
            f"The blades pitch by only 1–4° during the gust, well within the pitch-rate limit: the gust is simply "
            f"faster than a feedback loop that must first see the rotor speed rise. What the tuned controller "
            f"changes is the recovery, after the gust it settles without the deep undershoot and the slow "
            f"oscillation of the baseline (at 12 m/s the rotor speed dips to 7.2 instead of 7.0 rpm). In the "
            f"slower wind steps of D1 the earlier reaction does lower the peak: rotor speed "
            f"{st['baseline']['rpm_max']:.2f} to {st['tuned']['rpm_max']:.2f} rpm, power "
            f"{st['baseline']['power_max']:.1f} to {st['tuned']['power_max']:.1f} MW, tower-base moment "
            f"{st['baseline']['twr_max']:.0f} to {st['tuned']['twr_max']:.0f} MN m ({{F:anim}}).")


def lifetime_text(S):
    rel = S["lifetime_rel"]
    return (f"Weighted with the wind distribution of the North Sea site, the tuned controller changes the energy "
            f"between 8 and 22 m/s by {pct(rel['energy_GWh_8_22'] - 1, nd=2)}, the lifetime tower fore-aft DEL by "
            f"{pct(rel['DEL_twr_fa'] - 1)}, the blade flap DEL by {pct(rel['DEL_flap'] - 1)} and the pitch travel by "
            f"{pct(rel['pitch_travel'] - 1)} ({{T:life}}). With an S–N slope of 4, a change of the tower DEL by "
            f"{pct(rel['DEL_twr_fa'] - 1, False).lstrip('-')} corresponds to a change of the fatigue damage by "
            f"{100 * abs(rel['DEL_twr_fa'] ** 4 - 1):.0f} %.")


def req_text(S):
    q = {r["id"]: r for r in S["requirements"]}
    t = []
    t.append("REQ-13 is met: the rotor stays below 110 % of rated speed in all turbulent verification cases."
             if q["REQ-13"]["ok"] else
             "REQ-13 is not met: even the tuned controller lets the rotor exceed 110 % of rated speed in the most "
             "turbulent cases at high wind speed. Gain tuning lowers the peaks only marginally, because they come "
             "from gusts that a feedback loop sees too late (Section 3.3). Further reduction needs other means: a "
             "feed-forward from an estimate of the rotor-effective wind speed (D5), or a slightly lower speed "
             "set-point in high turbulence, at a small cost in energy.")
    t.append("Loads, energy and actuator duty meet REQ-14 to REQ-16." if all(q[k]["ok"] for k in ("REQ-14", "REQ-15",
                                                                                                   "REQ-16"))
             else "Not all of REQ-14 to REQ-16 are met; see the table.")
    return " ".join(t)


def conclusions(S):
    rel, sel = S["lifetime_rel"], S["selected"]
    rb, rt = S["rpm_max_turb"]["baseline"], S["rpm_max_turb"]["tuned"]
    return [
        f"A multi-objective search with the twin ({S['n_trials']} trials, three simulations each) found a ROSCO "
        f"setting that reduces rotor overspeed and fatigue loads at the same time: kp × {sel['params']['kp']:.2f}, "
        f"ki × {sel['params']['ki']:.2f} and a {sel['params']['lpf']:.1f} times higher corner frequency of the "
        f"speed filter.",
        f"On new turbulence seeds the highest rotor speed falls from {rb:.2f} to {rt:.2f} rpm; the lifetime tower "
        f"DEL changes by {pct(rel['DEL_twr_fa'] - 1)}, the flap DEL by {pct(rel['DEL_flap'] - 1)} and pitch "
        f"travel by {pct(rel['pitch_travel'] - 1)}, with energy unchanged ({pct(rel['energy_GWh_8_22'] - 1, nd=2)}).",
        "Less is more here: the lag of the speed filter mattered most for overspeed and the proportional gain "
        "for the tower load, while larger gains made the response worse. Constant-power control and ROSCO's "
        "tower damper did not help on this model.",
        "The improvement on new seeds is a third of that on the tuning cases: a tuning set of two wind fields "
        "invites over-fitting, which only an independent verification reveals.",
        "Fast extreme gusts are not limited by the pitch rate but by the feedback principle itself, the "
        "controller reacts only after the rotor has sped up. An estimate of the incoming rotor-effective wind "
        "speed for feed-forward control is the logical next step; D5 builds that estimator.",
    ]


def main():
    S = json.load(open(os.path.join(ROOT, "results", "data", "d4_summary.json")))
    V = json.load(open(os.path.join(ROOT, "results", "data", "d4_verification.json")))
    S["gust_amplitude"] = V["gust_amplitude_ms"]
    import numpy as np
    S["per_speed_rel"] = {}
    for k in ("DEL_twr_fa", "DEL_flap", "pitch_travel", "power"):
        tb, tt = V["results"]["baseline"]["turb"], V["results"]["tuned"]["turb"]
        U = sorted(tb, key=float)
        S["per_speed_rel"][k] = [float(np.mean([x[k] for x in tt[u]]) / np.mean([x[k] for x in tb[u]])) for u in U]
    d = Doc(REFS)
    build(d, S)
    refs = d.resolve()
    d.chapter("References")
    d.blocks.append({"type": "refs", "items": refs})
    rel = S["lifetime_rel"]
    content = {
        "series_label": "Report D4 of 6", "series_name": "Digital twin of the IEA 15 MW wind turbine",
        "title": "Controller tuning with the digital twin: overspeed and loads of the IEA 15 MW",
        "subtitle": "Multi-objective optimisation of the ROSCO pitch controller with Optuna and OpenFAST, verified "
                    "on new turbulence, extreme gusts and wind steps",
        "author": "Mahdi Asqarian", "location": "Bremen, Germany", "date": "December 2026",
        "repo": "github.com/Matt1365/wind-turbine-digital-twin", "running_head": "D4 · Controller tuning",
        "abstract": [
            f"The ROSCO controller of the IEA 15 MW reference turbine is retuned with its OpenFAST twin. A "
            f"multi-objective search with Optuna ({S['n_trials']} trials) varies the pitch-controller gains, the "
            f"low-pass filter on the generator speed and the torque mode above rated, minimising rotor overspeed and "
            f"tower fatigue under constraints on power, pitch travel and blade loads.",
            f"The best compromise lowers both gains slightly and raises the speed-filter frequency. On new "
            f"turbulence seeds the highest rotor speed falls from {S['rpm_max_turb']['baseline']:.2f} to "
            f"{S['rpm_max_turb']['tuned']:.2f} rpm; weighted over a North Sea wind distribution the tower DEL "
            f"changes by {pct(rel['DEL_twr_fa'] - 1)}, the blade flap DEL by {pct(rel['DEL_flap'] - 1)} and the "
            f"pitch travel by {pct(rel['pitch_travel'] - 1)}, at unchanged energy. The gain is a third of that seen on the tuning cases, and the "
            f"peak in an extreme gust is unchanged because the gust is faster than the feedback loop.",
        ],
        "keywords": "wind turbine control; ROSCO; IEA 15 MW; OpenFAST; Optuna; multi-objective optimisation; "
                    "overspeed; fatigue loads; extreme operating gust; digital twin",
        "blocks": d.blocks,
    }
    js = os.path.join(HERE, "report_d4.json")
    json.dump(content, open(js, "w"), ensure_ascii=False)
    subprocess.run(["node", os.path.join(HERE, "render.js"), js, os.path.join(HERE, "D4_controller_tuning.docx")],
                   check=True)
    os.remove(js)


if __name__ == "__main__":
    main()
