"""D4: analysis of the controller tuning and its verification.

  python scripts/d4_analysis.py --select   choose the controller from the Pareto front -> results/data/d4_selected.json
  python scripts/d4_analysis.py            figures, lifetime comparison, requirements REQ-13 to REQ-16, summary
Selection rule: among feasible trials on the Pareto front, the lowest overspeed with a tower fore-aft DEL not
above the baseline (relative value <= 1.0)."""
import csv
import json
import os
import sys

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
from dtwin.requirements import write_section     # noqa: E402
import matplotlib                                # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt                  # noqa: E402

DATA = os.path.join(ROOT, "results", "data")
FIG = os.path.join(ROOT, "results", "figures")
RATED_RPM = 7.56
BLUE, ORANGE, GREY, RED = "#1f4e89", "#e67e22", "#7f8c8d", "#c0392b"
SITE = dict(A=11.3, k=2.2)      # North Sea site of D3


def trials():
    rows = list(csv.DictReader(open(os.path.join(DATA, "d4_trials.csv"))))
    out = []
    for r in rows:
        d = {}
        for k, v in r.items():
            try:
                d[k] = float(v)
            except (TypeError, ValueError):
                d[k] = v
        d["feasible"] = r["feasible"] == "True" and r.get("failed", "False") != "True"
        out.append(d)
    return out


def pareto(T):
    F = [t for t in T if t["feasible"]]
    front = []
    for t in F:
        a = (t["obj_overspeed_pct"], t["obj_DEL_twr_fa_rel"])
        if not any((u["obj_overspeed_pct"] <= a[0] and u["obj_DEL_twr_fa_rel"] <= a[1]) and
                   (u["obj_overspeed_pct"] < a[0] or u["obj_DEL_twr_fa_rel"] < a[1]) for u in F):
            front.append(t)
    return sorted(front, key=lambda t: t["obj_overspeed_pct"])


def select():
    T = trials()
    front = pareto(T)
    ok = [t for t in front if t["obj_DEL_twr_fa_rel"] <= 1.0]
    best = min(ok, key=lambda t: t["obj_overspeed_pct"])
    params = {"kp": best["kp"], "ki": best["ki"], "lpf": best["lpf"], "const_power": int(best["const_power"])}
    json.dump({"trial": int(best["trial"]), "params": params, "rule": __doc__.split("Selection rule: ")[1].strip(),
               "tuning_metrics": {k: best[k] for k in ("obj_overspeed_pct", "obj_DEL_twr_fa_rel", "n_DEL_flap",
                                                       "n_pitch_travel", "n_power")}},
              open(os.path.join(DATA, "d4_selected.json"), "w"), indent=1)
    print(json.dumps(params), best["obj_overspeed_pct"], best["obj_DEL_twr_fa_rel"])


def fig_pareto(T, sel, base):
    fig, ax = plt.subplots(1, 2, figsize=(13, 4.8), gridspec_kw={"width_ratios": [1.3, 1], "wspace": 0.28})
    inf = [t for t in T if not t["feasible"] and t.get("failed") != "True" and t.get("failed") is not True]
    ax[0].scatter([t["obj_overspeed_pct"] for t in inf], [t["obj_DEL_twr_fa_rel"] for t in inf], marker="x",
                  color=GREY, label="violates a constraint")
    for cp, mk, lab in ((0, "o", "constant torque above rated"), (1, "s", "constant power above rated")):
        F = [t for t in T if t["feasible"] and int(t["const_power"]) == cp]
        ax[0].scatter([t["obj_overspeed_pct"] for t in F], [t["obj_DEL_twr_fa_rel"] for t in F], marker=mk,
                      c=[t["trial"] for t in F], cmap="viridis", vmin=0, vmax=len(T), edgecolor="k", lw=0.3,
                      label=lab)
    front = pareto(T)
    ax[0].plot([t["obj_overspeed_pct"] for t in front], [t["obj_DEL_twr_fa_rel"] for t in front], "-", color=BLUE,
               lw=1, label="Pareto front")
    ax[0].plot(base["overspeed_pct"], 1.0, "*", ms=16, color=RED, mec="k", label="baseline ROSCO")
    s = [t for t in T if int(t["trial"]) == sel["trial"]][0]
    ax[0].plot(s["obj_overspeed_pct"], s["obj_DEL_twr_fa_rel"], "D", ms=11, mfc="none", mec=ORANGE, mew=2.5,
               label=f"selected (trial {sel['trial']})")
    ax[0].set_xlabel("rotor overspeed over the tuning cases [% above rated]")
    ax[0].set_ylabel("tower-base fore-aft DEL / baseline [-]")
    ax[0].set_title("Trade-off found by the optimiser (colour: trial number)", fontsize=10)
    ax[0].legend(fontsize=7.5, loc="upper right")
    ax[0].grid(alpha=0.3)
    F = [t for t in T if t["feasible"]]
    sc = ax[1].scatter([t["kp"] for t in F], [t["ki"] for t in F], c=[t["obj_overspeed_pct"] for t in F],
                       cmap="plasma", s=40, edgecolor="k", lw=0.3)
    ax[1].plot(1, 1, "*", ms=16, color=RED, mec="k")
    ax[1].plot(s["kp"], s["ki"], "D", ms=11, mfc="none", mec=ORANGE, mew=2.5)
    ax[1].set_xscale("log")
    ax[1].set_yscale("log")
    ax[1].set_xlabel("factor on proportional pitch gain kp [-]")
    ax[1].set_ylabel("factor on integral pitch gain ki [-]")
    ax[1].set_title("Feasible trials in the gain plane", fontsize=10)
    plt.colorbar(sc, ax=ax[1], label="overspeed [%]")
    ax[1].grid(alpha=0.3, which="both")
    fig.savefig(os.path.join(FIG, "d4_pareto.png"), dpi=160, bbox_inches="tight")
    plt.close(fig)


def load_case(ctrl, kind, U, s=None):
    name = f"d4v_{ctrl}_{kind}_U{U:04.1f}" + (f"_s{s}" if s else "")
    return np.load(os.path.join(ROOT, "runs", "d4_verify", name + ".npz"))


def per_speed(V, ctrl, key):
    t = V["results"][ctrl]["turb"]
    U = sorted(t, key=float)
    return np.array([float(u) for u in U]), np.array([np.mean([r[key] for r in t[u]]) for u in U]), \
        np.array([[r[key] for r in t[u]] for u in U])


def fig_verify(V):
    keys = [("rpm_max", "max rotor speed [rpm]"), ("DEL_twr_fa", "DEL tower fore-aft [MN m]"),
            ("DEL_flap", "DEL blade flap [MN m]"), ("pitch_travel", "pitch travel [deg/s]"),
            ("power", "mean power [MW]"), ("power_std", "power standard deviation [MW]")]
    fig, axs = plt.subplots(2, 3, figsize=(13.5, 7.2), gridspec_kw={"wspace": 0.3, "hspace": 0.32})
    for a, (k, lab) in zip(axs.flat, keys):
        for c, col, off in (("baseline", GREY, -0.3), ("tuned", ORANGE, 0.3)):
            U, m, allv = per_speed(V, c, k)
            a.bar(U + off, m, 0.6, color=col, label=c)
            for j in range(allv.shape[1]):
                a.plot(U + off, allv[:, j], "k.", ms=3)
        if k == "rpm_max":
            a.axhline(1.1 * RATED_RPM, color=RED, ls=":", lw=1)
            a.set_ylim(7, None)
        if k == "power":
            a.set_ylim(5, 16)
        a.set_xlabel("mean wind speed [m/s]")
        a.set_ylabel(lab)
        a.grid(alpha=0.3, axis="y")
    axs.flat[0].legend(fontsize=8)
    fig.suptitle("Verification on new turbulence seeds (two per wind speed, dots), IEC class B", fontsize=11)
    fig.savefig(os.path.join(FIG, "d4_verification.png"), dpi=160, bbox_inches="tight")
    plt.close(fig)


def fig_gust(V):
    fig, axs = plt.subplots(3, 3, figsize=(13.5, 8), sharex="col", gridspec_kw={"hspace": 0.12, "wspace": 0.28})
    for j, U in enumerate((12.0, 16.0, 20.0)):
        for c, col in (("baseline", GREY), ("tuned", ORANGE)):
            o = load_case(c, "eog", U)
            m = (o["Time"] >= 20) & (o["Time"] <= 70)
            axs[0, j].plot(o["Time"][m], o["Wind1VelX"][m], color="k", lw=1) if c == "baseline" else None
            axs[1, j].plot(o["Time"][m], o["RotSpeed"][m], color=col, lw=1.5, label=c)
            axs[2, j].plot(o["Time"][m], o["BldPitch1"][m], color=col, lw=1.5)
        axs[1, j].axhline(1.1 * RATED_RPM, color=RED, ls=":", lw=1)
        axs[0, j].set_title(f"extreme operating gust at {U:.0f} m/s "
                            f"(amplitude {V['gust_amplitude_ms'][f'{U:.0f}']:.1f} m/s)", fontsize=10)
        axs[2, j].set_xlabel("time [s]")
    axs[0, 0].set_ylabel("hub wind [m/s]")
    axs[1, 0].set_ylabel("rotor speed [rpm]")
    axs[2, 0].set_ylabel("blade pitch [deg]")
    axs[1, 0].legend(fontsize=8)
    for a in axs.flat:
        a.grid(alpha=0.3)
    fig.savefig(os.path.join(FIG, "d4_gust.png"), dpi=160, bbox_inches="tight")
    plt.close(fig)


def lifetime(V):
    """Weibull-weighted over 8-22 m/s (bins of 2 m/s centred on the simulated speeds): energy and lifetime DELs."""
    out = {}
    for c in ("baseline", "tuned"):
        U, P, _ = per_speed(V, c, "power")
        cdf = lambda u: 1 - np.exp(-(u / SITE["A"]) ** SITE["k"])     # noqa: E731
        w = cdf(U + 1) - cdf(U - 1)
        r = {"energy_GWh_8_22": float(8766 * np.sum(w * P) / 1e3)}
        for k, m in (("DEL_twr_fa", 4), ("DEL_flap", 10), ("DEL_shaft_tq", 4)):
            _, d, _ = per_speed(V, c, k)
            r[k] = float((np.sum(w * d ** m) / np.sum(w)) ** (1 / m))
        _, pt, _ = per_speed(V, c, "pitch_travel")
        r["pitch_travel"] = float(np.sum(w * pt) / np.sum(w))
        out[c] = r
    return out


def main():
    if "--select" in sys.argv:
        select()
        return
    T = trials()
    sel = json.load(open(os.path.join(DATA, "d4_selected.json")))
    base = json.load(open(os.path.join(DATA, "d4_baseline_tuning_set.json")))
    V = json.load(open(os.path.join(DATA, "d4_verification.json")))
    fig_pareto(T, sel, base)
    fig_verify(V)
    fig_gust(V)
    life = lifetime(V)
    b, t = life["baseline"], life["tuned"]
    rel = {k: t[k] / b[k] for k in b}
    _, rb, _ = per_speed(V, "baseline", "rpm_max")
    _, rt, _ = per_speed(V, "tuned", "rpm_max")
    rt_all = max(r["rpm_max"] for u in V["results"]["tuned"]["turb"].values() for r in u)
    rb_all = max(r["rpm_max"] for u in V["results"]["baseline"]["turb"].values() for r in u)
    eog = {c: {U: V["results"][c]["eog"][U]["rpm_max"] for U in V["results"][c]["eog"]} for c in V["results"]}
    reqs = [
        ("REQ-13", "Rotor speed stays below 110 % of rated (8.32 rpm) in turbulent wind (verification, 8-22 m/s)",
         rt_all < 1.1 * RATED_RPM, f"tuned max {rt_all:.2f} rpm (baseline {rb_all:.2f} rpm)"),
        ("REQ-14", "Lifetime tower fore-aft and blade flap DELs at the North Sea site not more than 2 % above "
                   "the baseline", rel["DEL_twr_fa"] <= 1.02 and rel["DEL_flap"] <= 1.02,
         f"tower {100 * (rel['DEL_twr_fa'] - 1):+.1f} %, flap {100 * (rel['DEL_flap'] - 1):+.1f} %"),
        ("REQ-15", "Energy between 8 and 22 m/s within 0.5 % of the baseline", abs(rel["energy_GWh_8_22"] - 1) <= 0.005,
         f"{100 * (rel['energy_GWh_8_22'] - 1):+.2f} %"),
        ("REQ-16", "Pitch travel at most 1.5 times the baseline (actuator duty)", rel["pitch_travel"] <= 1.5,
         f"{rel['pitch_travel']:.2f} x baseline"),
    ]
    write_section("D4", "controller tuning", reqs)
    try:
        import optuna
        st = optuna.load_study(study_name="d4", storage=f"sqlite:///{os.path.join(ROOT, 'runs', 'd4_optuna.db')}")
        imp = {name: optuna.importance.get_param_importances(st, target=(lambda tr, i=i: tr.values[i]))
               for i, name in enumerate(("overspeed", "tower_DEL"))}
    except Exception as e:                                   # importance is optional
        imp = {"error": str(e)}
    S = {"n_trials": len(T), "n_feasible": sum(t["feasible"] for t in T), "n_failed": sum(
        str(t.get("failed")) == "True" for t in T), "selected": sel, "baseline_tuning_set": base,
         "pareto": [{k: t[k] for k in ("trial", "kp", "ki", "lpf", "const_power", "obj_overspeed_pct",
                                       "obj_DEL_twr_fa_rel")} for t in pareto(T)],
         "importance": imp, "lifetime": life, "lifetime_rel": rel, "eog_rpm_max": eog,
         "rpm_max_by_speed": {"U": per_speed(V, "baseline", "rpm_max")[0].tolist(), "baseline": rb.tolist(),
                              "tuned": rt.tolist()},
         "rpm_max_turb": {"baseline": rb_all, "tuned": rt_all},
         "step": {c: V["results"][c]["step"] for c in V["results"]},
         "requirements": [{"id": a, "requirement": q, "ok": bool(c), "result": e} for a, q, c, e in reqs]}
    json.dump(S, open(os.path.join(DATA, "d4_summary.json"), "w"), indent=1)
    print(json.dumps({k: S[k] for k in ("n_trials", "n_feasible", "lifetime_rel", "eog_rpm_max", "rpm_max_turb",
                                         "step", "importance")}, indent=1))
    print(reqs)


if __name__ == "__main__":
    main()
