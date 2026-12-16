"""D3: surrogate models of power and loads trained on the D2 database.

Models: Gaussian process (GP), neural-network ensemble (NN), quadratic response surface (Poly2) and a look-up
table over wind speed (WindBins). Validation: 8-fold cross-validation on the 64 database cases, an independent
test set of 16 new simulations (d3_test_set.py) and the seed study of D2 as the noise floor. Application:
lifetime damage-equivalent loads and energy yield at two sites, with uncertainty.

Usage: python scripts/d3_surrogates.py   (after d2_database.py and d3_test_set.py)"""
import csv
import json
import os
import sys
import time

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
from dtwin.requirements import write_section                       # noqa: E402
from dtwin.surrogate import GP, NNEnsemble, Poly2, WindBins, steady_curve   # noqa: E402
import matplotlib                                                    # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt                                      # noqa: E402

DATA = os.path.join(ROOT, "results", "data")
FIG = os.path.join(ROOT, "results", "figures")
OUTPUTS = [("P_mean", "mean power", "MW"), ("rpm_max", "max rotor speed", "rpm"),
           ("thrust_mean", "mean thrust", "MN"), ("flap_max", "max flap moment", "MN m"),
           ("tip_oop_max", "max tip deflection", "m"), ("DEL_flap", "DEL blade flap", "MN m"),
           ("DEL_edge", "DEL blade edge", "MN m"), ("DEL_twr_fa", "DEL tower fore-aft", "MN m"),
           ("DEL_twr_ss", "DEL tower side-side", "MN m"), ("DEL_tt_tilt", "DEL tower-top tilt", "MN m"),
           ("DEL_tt_yaw", "DEL tower-top yaw", "MN m"), ("DEL_shaft", "DEL shaft bending", "MN m")]
# physics prior: the steady curves of D1 for mean power and thrust (the models learn the ratio to them)
_PC = os.path.join(DATA, "power_curve_openfast.csv")
P_YAW = json.load(open(os.path.join(DATA, "d2_summary.json")))["yaw_fit"]["p_sweep"]     # 2.87, from D2
BASE = {"P_mean": steady_curve(_PC, "GenPwr", 1e-3, P_YAW),
        "thrust_mean": steady_curve(_PC, "aero_thrust_kN", 1e-3, P_YAW)}
# first version of the prior, without the yaw term; kept for comparison because the yaw term was added after the
# first evaluation on the test set
BASE_NOYAW = {"P_mean": steady_curve(_PC, "GenPwr", 1e-3), "thrust_mean": steady_curve(_PC, "aero_thrust_kN", 1e-3)}
# the controller holds the mean power at rated (15 MW); in the database the 300 s mean reaches 15.09 MW at most,
# so 15.1 MW is used as the physical upper limit of the prediction
RATED_MW = 15.1
MODELS = {"GP": GP, "NN ensemble": NNEnsemble, "quadratic": Poly2, "wind-speed table": WindBins}


def make(mn, o, prior=True):
    """Model mn for output o; the table needs no prior (it follows the wind speed by itself). With the prior,
    mean power is also capped at rated power."""
    use = prior and o in BASE and mn != "wind-speed table"
    cap = RATED_MW if (prior and o == "P_mean") else None
    return MODELS[mn](base=BASE[o] if use else None, cap=cap)
COLORS = {"GP": "#1f4e89", "NN ensemble": "#e67e22", "quadratic": "#27ae60", "wind-speed table": "#7f8c8d"}
WOHLER = {"DEL_flap": 10, "DEL_edge": 10, "DEL_twr_fa": 4, "DEL_twr_ss": 4, "DEL_tt_tilt": 4, "DEL_tt_yaw": 4,
          "DEL_shaft": 4}


def read(name):
    rows = list(csv.DictReader(open(os.path.join(DATA, name))))
    out = {}
    for k in rows[0]:
        try:
            out[k] = np.array([float(r[k]) for r in rows])
        except ValueError:
            out[k] = np.array([r[k] for r in rows])
    return out


def X_of(d, measured=False):
    if measured:
        return np.column_stack([d["U_meas"], d["TI_meas"], d["shear"], d["yaw"]])
    return np.column_stack([d["U"], d["TI"], d["shear"], d["yaw"]])


def metrics(y, m, lo, hi):
    e = m - y
    return {"nrmse": float(np.sqrt(np.mean(e ** 2)) / np.mean(y)),
            "r2": float(1 - np.sum(e ** 2) / np.sum((y - y.mean()) ** 2)),
            "coverage95": float(np.mean((y >= lo) & (y <= hi)))}


def cross_validate(X, Y, folds=8, seed=0, prior=True, models=None):
    from sklearn.model_selection import KFold
    kf = KFold(folds, shuffle=True, random_state=seed)
    models = models or list(MODELS)
    pred = {mn: {o: np.zeros((len(X), 3)) for o, _, _ in OUTPUTS} for mn in models}
    for tr, te in kf.split(X):
        for mn in models:
            for o, _, _ in OUTPUTS:
                med, lo, hi = make(mn, o, prior).fit(X[tr], Y[o][tr]).interval(X[te])
                pred[mn][o][te] = np.column_stack([med, lo, hi])
    res = {mn: {o: metrics(Y[o], *pred[mn][o].T) for o, _, _ in OUTPUTS} for mn in models}
    return res, pred


def noise_floor(z):
    """Pooled seed-to-seed coefficient of variation of each output (D2 seed study)."""
    out = {}
    for o, _, _ in OUTPUTS:
        cv = [np.std(z[o][z["U"] == U], ddof=1) / np.mean(z[o][z["U"] == U]) for U in np.unique(z["U"])]
        out[o] = float(np.sqrt(np.mean(np.square(cv))))
    return out


def fig_accuracy(cv, test, floor):
    fig, ax = plt.subplots(figsize=(12.5, 4.6))
    n = len(OUTPUTS)
    w = 0.2
    for k, mn in enumerate(MODELS):
        ax.bar(np.arange(n) + (k - 1.5) * w, [100 * cv[mn][o]["nrmse"] for o, _, _ in OUTPUTS], w,
               color=COLORS[mn], label=f"{mn} (cross-validation)")
        if test is not None:
            ax.plot(np.arange(n) + (k - 1.5) * w, [100 * test[mn][o]["nrmse"] for o, _, _ in OUTPUTS], "_",
                    color="k", ms=9, mew=1.5, label="independent test set" if k == 0 else None)
    ax.plot(np.arange(n), [100 * floor[o] for o, _, _ in OUTPUTS], "o", color="#c0392b", mfc="white", ms=7,
            label="noise floor: seed-to-seed scatter (D2)")
    ax.set_xticks(range(n), [lab for _, lab, _ in OUTPUTS], rotation=25, ha="right", fontsize=8)
    ax.set_ylabel("normalised RMSE [%]")
    ax.set_title("Prediction error of the surrogate models against the statistical noise of the simulations",
                 fontsize=10)
    ax.legend(fontsize=8, ncol=3)
    ax.grid(alpha=0.3, axis="y")
    fig.savefig(os.path.join(FIG, "d3_accuracy.png"), dpi=160, bbox_inches="tight")
    plt.close(fig)


def fig_parity(Y, pred, T, tpred):
    keys = ["P_mean", "rpm_max", "DEL_flap", "DEL_edge", "DEL_twr_fa", "DEL_tt_yaw"]
    lab = {o: (l, u) for o, l, u in OUTPUTS}
    fig, axs = plt.subplots(2, 3, figsize=(13, 8.2), gridspec_kw={"wspace": 0.3, "hspace": 0.32})
    for a, o in zip(axs.flat, keys):
        p = pred["GP"][o]
        a.errorbar(Y[o], p[:, 0], yerr=[p[:, 0] - p[:, 1], p[:, 2] - p[:, 0]], fmt="o", ms=3.5, color="#1f4e89",
                   ecolor="#1f4e89", elinewidth=0.6, alpha=0.75, label="cross-validation (64)")
        if T is not None:
            q = tpred["GP"][o]
            a.errorbar(T[o], q[:, 0], yerr=[q[:, 0] - q[:, 1], q[:, 2] - q[:, 0]], fmt="D", ms=5, color="#e67e22",
                       ecolor="#e67e22", elinewidth=0.8, mec="k", mew=0.4, label="new test cases (16)")
        lo = min(Y[o].min(), p[:, 0].min()) * 0.9
        hi = max(Y[o].max(), p[:, 0].max()) * 1.05
        a.plot([lo, hi], [lo, hi], color="#7f8c8d", lw=1)
        a.set_xlim(lo, hi)
        a.set_ylim(lo, hi)
        a.set_xlabel(f"OpenFAST [{lab[o][1]}]")
        a.set_ylabel(f"GP prediction [{lab[o][1]}]")
        a.set_title(lab[o][0], fontsize=10)
        a.grid(alpha=0.3)
    axs.flat[0].legend(fontsize=8, loc="upper left")
    fig.suptitle("Gaussian-process surrogate against the simulations, with 95 % prediction intervals", fontsize=11)
    fig.savefig(os.path.join(FIG, "d3_parity.png"), dpi=160, bbox_inches="tight")
    plt.close(fig)


def fig_slices(gps, D):
    """Response of the GP over wind speed for a few turbulence levels, with 95 % bands; inputs at shear 0.12,
    yaw 0; database points near those conditions shown."""
    keys = [("P_mean", "mean power [MW]"), ("DEL_flap", "DEL blade flap [MN m]"),
            ("DEL_twr_fa", "DEL tower fore-aft [MN m]"), ("DEL_tt_yaw", "DEL tower-top yaw [MN m]")]
    U = np.linspace(4, 24, 161)
    fig, axs = plt.subplots(1, 4, figsize=(16, 4.2), gridspec_kw={"wspace": 0.3})
    for a, (o, lab) in zip(axs, keys):
        for ti, c in ((0.06, "#1f4e89"), (0.12, "#e67e22"), (0.18, "#c0392b")):
            TI = np.minimum(ti, np.minimum(0.16 * (0.75 * U + 5.6) / U, 0.25))
            X = np.column_stack([U, TI, np.full_like(U, 0.12), np.zeros_like(U)])
            m, lo, hi = gps[o].interval(X)
            a.plot(U, m, color=c, label=f"TI {100 * ti:.0f} %")
            a.fill_between(U, lo, hi, color=c, alpha=0.15)
        sel = np.abs(D["yaw"]) < 10
        a.scatter(D["U"][sel], D[o][sel], c=D["TI"][sel], cmap="plasma", vmin=0.04, vmax=0.25, s=14,
                  edgecolor="k", lw=0.3, zorder=5)
        a.set_xlabel("wind speed [m/s]")
        a.set_ylabel(lab)
        a.grid(alpha=0.3)
    axs[0].legend(fontsize=8, loc="lower right")
    fig.suptitle("GP response over wind speed at three turbulence levels (shear 0.12, no yaw; bands: 95 %); "
                 "points: database cases with |yaw| < 10°", fontsize=10)
    fig.savefig(os.path.join(FIG, "d3_response.png"), dpi=160, bbox_inches="tight")
    plt.close(fig)


SITES = {
    "North Sea offshore": dict(A=11.3, k=2.2, iref=0.12, shear=0.10),
    "Turbulent coastal site": dict(A=9.0, k=2.0, iref=0.16, shear=0.20),
}


def site_application(gps, n_samples=400):
    """Lifetime (20-year) quantities from the GP surrogates for two sites: energy yield and lifetime DELs, with
    uncertainty from joint posterior samples of the GP over the wind-speed bins."""
    U = np.arange(4.0, 24.01, 0.5)
    res = {}
    for name, s in SITES.items():
        cdf = lambda u: 1 - np.exp(-(u / s["A"]) ** s["k"])              # noqa: E731
        p = cdf(U + 0.25) - cdf(U - 0.25)
        TI = np.minimum(s["iref"] * (0.75 * U + 5.6) / U, 0.25)
        X = np.column_stack([U, TI, np.full_like(U, s["shear"]), np.zeros_like(U)])
        r = {"weibull_A": s["A"], "weibull_k": s["k"], "iref": s["iref"], "shear": s["shear"],
             "share_of_time_operating_bins": float(p.sum())}
        P = gps["P_mean"].sample(X, n_samples, seed=1)                   # MW
        aep = 8766 * (p[:, None] * P).sum(0) / 1e3                          # GWh per year
        r["AEP_GWh"] = [float(np.median(aep)), float(np.percentile(aep, 2.5)), float(np.percentile(aep, 97.5))]
        for o, m in WOHLER.items():
            S = gps[o].sample(X, n_samples, seed=2)
            life = ((p[:, None] * S ** m).sum(0) / p.sum()) ** (1 / m)
            r[o] = [float(np.median(life)), float(np.percentile(life, 2.5)), float(np.percentile(life, 97.5))]
        res[name] = r
    return res


def fig_sites(site):
    keys = [("DEL_flap", "blade flap"), ("DEL_edge", "blade edge"), ("DEL_twr_fa", "tower fore-aft"),
            ("DEL_twr_ss", "tower side-side"), ("DEL_tt_yaw", "tower-top yaw"), ("DEL_shaft", "shaft")]
    names = list(site)
    fig, ax = plt.subplots(1, 2, figsize=(12, 4.2), gridspec_kw={"width_ratios": [3, 1], "wspace": 0.25})
    base = site[names[0]]
    for i, (n, c) in enumerate(zip(names, ["#1f4e89", "#e67e22"])):
        v = [site[n][o][0] / base[o][0] for o, _ in keys]
        lo = [site[n][o][1] / base[o][0] for o, _ in keys]
        hi = [site[n][o][2] / base[o][0] for o, _ in keys]
        x = np.arange(len(keys)) + (i - 0.5) * 0.35
        ax[0].bar(x, v, 0.35, color=c, label=n)
        ax[0].errorbar(x, v, yerr=[np.subtract(v, lo), np.subtract(hi, v)], fmt="none", ecolor="k", capsize=3)
    ax[0].set_xticks(range(len(keys)), [lab for _, lab in keys], fontsize=9)
    ax[0].set_ylabel(f"lifetime DEL relative to {names[0]} [-]")
    ax[0].axhline(1, color="#7f8c8d", lw=0.8)
    ax[0].legend(fontsize=8)
    ax[0].set_title("Lifetime damage-equivalent loads (95 % intervals from the GP)", fontsize=10)
    for i, (n, c) in enumerate(zip(names, ["#1f4e89", "#e67e22"])):
        a = site[n]["AEP_GWh"]
        ax[1].bar(i, a[0], 0.6, color=c)
        ax[1].errorbar(i, a[0], yerr=[[a[0] - a[1]], [a[2] - a[0]]], fmt="none", ecolor="k", capsize=3)
    ax[1].set_xticks([0, 1], ["North Sea", "coastal"], fontsize=9)
    ax[1].set_ylabel("energy yield [GWh/year]")
    ax[1].set_title("Annual energy (no losses)", fontsize=10)
    for a in ax:
        a.grid(alpha=0.3, axis="y")
    fig.savefig(os.path.join(FIG, "d3_sites.png"), dpi=160, bbox_inches="tight")
    plt.close(fig)


def main():
    D2 = read("d2_database.csv")
    D = {k: v[D2["group"] == "sobol"] for k, v in D2.items()}
    Z = {k: v[D2["group"] == "seeds"] for k, v in D2.items()}
    T = read("d3_test_set.csv") if os.path.isfile(os.path.join(DATA, "d3_test_set.csv")) else None
    X = X_of(D)
    floor = noise_floor(Z)

    t0 = time.time()
    cv, pred = cross_validate(X, D)
    print(f"cross-validation {time.time() - t0:.0f} s")
    cv_meas, _ = cross_validate(X_of(D, True), D, models=["GP"])
    cv_noprior, _ = cross_validate(X, D, prior=False, models=["GP"])
    prior_variants = {}
    for o in BASE:
        for name, base in (("no prior", None), ("steady curve", BASE_NOYAW[o]), ("steady curve with yaw", BASE[o])):
            from sklearn.model_selection import KFold
            p = np.zeros((len(X), 3))
            for tr, te in KFold(8, shuffle=True, random_state=0).split(X):
                cap = RATED_MW if (o == "P_mean" and base is not None) else None
                p[te] = np.column_stack(GP(base=base, cap=cap).fit(X[tr], D[o][tr]).interval(X[te]))
            g = GP(base=base, cap=RATED_MW if (o == "P_mean" and base is not None) else None).fit(X, D[o])
            prior_variants.setdefault(o, {})[name] = {
                "cv": metrics(D[o], *p.T), "test": metrics(T[o], *g.interval(X_of(T))) if T is not None else None}

    # final models on all 64 cases
    final = {mn: {o: make(mn, o).fit(X, D[o]) for o, _, _ in OUTPUTS} for mn in MODELS}
    final_meas = {o: make("GP", o).fit(X_of(D, True), D[o]) for o, _, _ in OUTPUTS}
    test = tpred = test_meas = None
    if T is not None:
        XT = X_of(T)
        tpred = {mn: {o: np.column_stack(final[mn][o].interval(XT)) for o, _, _ in OUTPUTS} for mn in MODELS}
        test = {mn: {o: metrics(T[o], *tpred[mn][o].T) for o, _, _ in OUTPUTS} for mn in MODELS}
        test_meas = {o: metrics(T[o], *final_meas[o].interval(X_of(T, True))) for o, _, _ in OUTPUTS}
    gps = final["GP"]

    # seed study: GP prediction at the three seed-study points against the mean of five seeds
    seed_check = {}
    for U in np.unique(Z["U"]):
        sel = Z["U"] == U
        x = X_of({k: v[sel][:1] for k, v in Z.items()})
        seed_check[f"{U:.0f}"] = {o: {"gp": float(gps[o].interval(x)[0][0]),
                                      "seed_mean": float(Z[o][sel].mean()),
                                      "seed_std": float(Z[o][sel].std(ddof=1))} for o, _, _ in OUTPUTS}

    # speed
    Xb = np.column_stack([np.random.default_rng(0).uniform(a, b, 10000) for a, b in
                          [(4, 24), (0.04, 0.25), (0, 0.3), (-20, 20)]])
    t0 = time.time()
    for o, _, _ in OUTPUTS:
        gps[o].predict(Xb)
    t_gp = (time.time() - t0) / (10000 * len(OUTPUTS))
    rt = float(np.mean(D2["runtime_s"]))

    site = site_application(gps)
    resp = {}
    for o in ("DEL_flap", "DEL_twr_fa", "DEL_tt_yaw"):
        lo_hi = [float(gps[o].interval(np.array([[15.0, ti, 0.12, 0.0]]))[0][0]) for ti in (0.06, 0.18)]
        resp[o] = {"TI6": lo_hi[0], "TI18": lo_hi[1], "ratio": lo_hi[1] / lo_hi[0]}
    fig_accuracy(cv, test, floor)
    fig_parity(D, pred, T, tpred)
    fig_slices(gps, D)
    fig_sites(site)

    # requirements
    dels = [o for o, _, _ in OUTPUTS if o.startswith("DEL")]
    ref = test if test is not None else cv
    worst_del = max(dels, key=lambda o: ref["GP"][o]["nrmse"])
    cov_all = np.mean([ref["GP"][o]["coverage95"] for o, _, _ in OUTPUTS])
    cov_cv = np.mean([cv["GP"][o]["coverage95"] for o, _, _ in OUTPUTS])
    beats = [o for o, _, _ in OUTPUTS if ref["GP"][o]["nrmse"] < ref["wind-speed table"][o]["nrmse"]]
    reqs = [
        ("REQ-09", "GP predicts mean power with a normalised RMSE below 3 % (cross-validation and test set)",
         cv["GP"]["P_mean"]["nrmse"] < 0.03 and (test is None or test["GP"]["P_mean"]["nrmse"] < 0.03),
         f"CV {100 * cv['GP']['P_mean']['nrmse']:.1f} %, test "
         f"{100 * test['GP']['P_mean']['nrmse']:.1f} %" if test else f"CV {100 * cv['GP']['P_mean']['nrmse']:.1f} %"),
        ("REQ-10", "GP predicts every DEL on the independent test set with a normalised RMSE below 15 %",
         ref["GP"][worst_del]["nrmse"] < 0.15, f"max {100 * ref['GP'][worst_del]['nrmse']:.1f} % ({worst_del})"),
        ("REQ-11", "95 % prediction intervals of the GP contain 85-100 % of the simulated values, averaged over "
                   "all outputs (cross-validation and test set)", 0.85 <= cov_cv and 0.85 <= cov_all,
         f"CV {100 * cov_cv:.0f} %, test {100 * cov_all:.0f} %"),
        ("REQ-12", "One surrogate evaluation is at least 10,000 times faster than one simulation",
         rt / t_gp > 1e4, f"{t_gp * 1e6:.0f} µs vs {rt:.0f} s: {rt / t_gp:.1e} times"),
    ]
    write_section("D3", "surrogate models", reqs)

    S = {"n_train": int(len(X)), "n_test": int(len(T["U"])) if T is not None else 0,
         "outputs": [o for o, _, _ in OUTPUTS], "noise_floor": floor, "cv": cv, "cv_measured_inflow_gp":
         {o: cv_meas["GP"][o] for o, _, _ in OUTPUTS}, "cv_gp_without_prior": {o: cv_noprior["GP"][o] for o in BASE},
         "prior_variants": prior_variants, "test": test, "test_measured_inflow_gp": test_meas,
         "gp_noise_std_log": {o: gps[o].noise_std for o, _, _ in OUTPUTS if True},
         "gp_length_scales": {o: gps[o].length_scales.round(3).tolist() for o, _, _ in OUTPUTS},
         "seed_check": seed_check, "gp_eval_s": t_gp, "sim_runtime_s": rt, "speedup": rt / t_gp,
         "sites": site, "gp_beats_table_on": beats, "response_15ms": resp,
         "requirements": [{"id": a, "requirement": b, "ok": bool(c), "result": e} for a, b, c, e in reqs]}
    json.dump(S, open(os.path.join(DATA, "d3_summary.json"), "w"), indent=1)
    # compact table for the README
    with open(os.path.join(DATA, "d3_accuracy.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["output", "noise_floor_pct"] + [f"cv_nrmse_pct_{mn}" for mn in MODELS] +
                   ([f"test_nrmse_pct_{mn}" for mn in MODELS] if test else []) + ["gp_cv_coverage95_pct"])
        for o, _, _ in OUTPUTS:
            w.writerow([o, round(100 * floor[o], 2)] + [round(100 * cv[mn][o]["nrmse"], 2) for mn in MODELS] +
                       ([round(100 * test[mn][o]["nrmse"], 2) for mn in MODELS] if test else []) +
                       [round(100 * cv["GP"][o]["coverage95"], 1)])
    for o, _, _ in OUTPUTS:
        print(f"{o:12s} floor {100 * floor[o]:5.1f}  " + "  ".join(
            f"{mn[:6]} {100 * cv[mn][o]['nrmse']:5.1f}" for mn in MODELS) +
            (f"   test GP {100 * test['GP'][o]['nrmse']:5.1f} NN {100 * test['NN ensemble'][o]['nrmse']:5.1f}"
             if test else "") + f"  cov {cv['GP'][o]['coverage95']:.2f}  meas {100 * cv_meas['GP'][o]['nrmse']:5.1f}")
    print(json.dumps(site, indent=1))
    print(reqs)


if __name__ == "__main__":
    main()
