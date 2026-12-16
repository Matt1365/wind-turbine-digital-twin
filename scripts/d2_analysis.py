"""D2: analysis of the simulation database (figures, summary and requirements REQ-05 to REQ-08).

Usage: python scripts/d2_analysis.py   (after d2_database.py and d2_timestep_check.py)"""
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
from scipy.stats import spearmanr               # noqa: E402

FIG = os.path.join(ROOT, "results", "figures")
DATA = os.path.join(ROOT, "results", "data")
RATED_U = 10.59
BLUE, ORANGE, GREY = "#1f4e89", "#e67e22", "#7f8c8d"
INPUTS = [("U", "wind speed"), ("TI", "turbulence intensity"), ("shear", "shear exponent"),
          ("abs_yaw", "|yaw misalignment|")]
OUTPUTS = [("P_mean", "mean power"), ("P_std", "power std"), ("rpm_max", "max rotor speed"),
           ("pitch_std", "pitch activity (std)"), ("thrust_mean", "mean thrust"), ("flap_max", "max flap moment"),
           ("tip_oop_max", "max tip deflection"), ("DEL_flap", "DEL blade flap"), ("DEL_edge", "DEL blade edge"),
           ("DEL_twr_fa", "DEL tower fore-aft"), ("DEL_twr_ss", "DEL tower side-side"),
           ("DEL_tt_tilt", "DEL tower-top tilt"), ("DEL_tt_yaw", "DEL tower-top yaw"), ("DEL_shaft", "DEL shaft bending")]
UNITS = {"P_mean": "MW", "P_std": "MW", "rpm_max": "rpm", "pitch_std": "deg", "thrust_mean": "MN",
         "flap_max": "MN m", "tip_oop_max": "m"}


def savefig(fig, name):
    fig.savefig(os.path.join(FIG, name), dpi=160, bbox_inches="tight")
    plt.close(fig)


def load():
    import csv
    rows = list(csv.DictReader(open(os.path.join(DATA, "d2_database.csv"))))
    out = {}
    for k in rows[0]:
        vals = [r[k] for r in rows]
        try:
            out[k] = np.array([float(v) if v not in ("", "None") else np.nan for v in vals])
        except ValueError:
            out[k] = np.array(vals)
    out["abs_yaw"] = np.abs(out["yaw"])
    out["failed"] = np.array([str(v).lower() == "true" for v in out["failed"]])
    return out


def sub(d, mask):
    return {k: v[mask] for k, v in d.items()}


def fig_design(s, z):
    fig, ax = plt.subplots(1, 2, figsize=(11, 4.4))
    Ug = np.linspace(4, 24, 100)
    ax[0].fill_between(Ug, 0.04, np.minimum(0.16 * (0.75 * Ug + 5.6) / Ug, 0.25), color=BLUE, alpha=0.08,
                       label="sampled range")
    ax[0].plot(Ug, 0.14 * (0.75 * Ug + 5.6) / Ug, "--", color=GREY, lw=1, label="IEC NTM class B")
    ax[0].scatter(s["U"], s["TI"], c=BLUE, s=22, label="Sobol design (64)")
    ax[0].scatter(z["U"], z["TI"], marker="s", facecolor="none", edgecolor=ORANGE, s=60, label="seed study (3 x 5)")
    ax[0].set_xlabel("hub-height wind speed [m/s]")
    ax[0].set_ylabel("turbulence intensity [-]")
    ax[0].legend(fontsize=8)
    sc = ax[1].scatter(s["shear"], s["yaw"], c=s["U"], cmap="viridis", s=24)
    plt.colorbar(sc, ax=ax[1], label="wind speed [m/s]")
    ax[1].set_xlabel("shear exponent [-]")
    ax[1].set_ylabel("yaw misalignment [deg]")
    for a in ax:
        a.grid(alpha=0.3)
    fig.suptitle("Simulation database: scrambled Sobol design over four inputs", fontsize=11)
    savefig(fig, "d2_design.png")


def fig_vs_wind(s):
    keys = [("P_mean", "mean power [MW]"), ("rpm_max", "max rotor speed [rpm]"), ("thrust_mean", "mean thrust [MN]"),
            ("DEL_flap", "DEL blade-root flap [MN m]"), ("DEL_twr_fa", "DEL tower-base fore-aft [MN m]"),
            ("DEL_tt_yaw", "DEL tower-top yaw [MN m]")]
    pc = np.genfromtxt(os.path.join(DATA, "power_curve_openfast.csv"), delimiter=",", names=True)
    fig, axs = plt.subplots(2, 3, figsize=(13.5, 7), gridspec_kw={"wspace": 0.32, "hspace": 0.3})
    for a, (k, lab) in zip(axs.flat, keys):
        sc = a.scatter(s["U"], s[k], c=s["TI"], cmap="plasma", s=12 + 2.2 * s["abs_yaw"], edgecolor="k", lw=0.3)
        if k == "P_mean":
            a.plot(pc["U"], pc["GenPwr"] / 1e3, color=GREY, lw=1, label="steady, no yaw (D1)")
            a.legend(fontsize=8, loc="lower right")
        if k == "rpm_max":
            a.axhline(7.56, color=GREY, lw=1, ls="--")
            a.axhline(1.1 * 7.56, color="#c0392b", lw=1, ls=":")
            a.text(4.2, 1.1 * 7.56 + 0.03, "110 % of rated", fontsize=7, color="#c0392b")
        if k == "thrust_mean":
            a.plot(pc["U"], pc["aero_thrust_kN"] / 1e3, color=GREY, lw=1)
        a.axvline(RATED_U, color=GREY, lw=0.6, ls=":")
        a.set_xlabel("wind speed [m/s]")
        a.set_ylabel(lab)
        a.grid(alpha=0.3)
    cb = fig.colorbar(sc, ax=axs, shrink=0.6, pad=0.01)
    cb.set_label("turbulence intensity [-]  (marker size: |yaw|)")
    fig.suptitle("Database: operating values and damage-equivalent loads against wind speed", fontsize=11)
    savefig(fig, "d2_vs_wind_speed.png")


def yaw_fit(s):
    """Power loss of the misaligned rotor below rated.
    Steady sweep: P(yaw)/P(0) fitted to cos^p. Database: log(P / P_steady(U)) = a + b TI + p log cos(yaw)."""
    sw = np.genfromtxt(os.path.join(DATA, "d2_yaw_sweep.csv"), delimiter=",", names=True)
    r_sw = sw["power_MW"] / sw["power_MW"][sw["yaw_deg"] == 0][0]
    nz = sw["yaw_deg"] != 0
    lc = np.log(np.cos(np.radians(sw["yaw_deg"][nz])))
    p_sw = float(np.sum(lc * np.log(r_sw[nz])) / np.sum(lc * lc))
    pos, neg = nz & (sw["yaw_deg"] > 0), nz & (sw["yaw_deg"] < 0)
    fit_side = {}
    for name, mm in (("positive", pos), ("negative", neg)):
        l2 = np.log(np.cos(np.radians(sw["yaw_deg"][mm])))
        fit_side[name] = float(np.sum(l2 * np.log(r_sw[mm])) / np.sum(l2 * l2))
    pc = np.genfromtxt(os.path.join(DATA, "power_curve_openfast.csv"), delimiter=",", names=True)
    m = (s["U"] < 9.5) & (s["U"] > 5.0)
    p0 = np.interp(s["U_meas"][m], pc["U"], pc["GenPwr"] / 1e3)
    ratio = s["P_mean"][m] / p0
    g = np.radians(s["yaw"][m])
    A = np.column_stack([np.ones(m.sum()), s["TI"][m], np.log(np.cos(g))])
    coef, *_ = np.linalg.lstsq(A, np.log(ratio), rcond=None)
    return dict(sweep_yaw=sw["yaw_deg"], sweep_ratio=r_sw, p_sweep=p_sw, p_sweep_pos=fit_side["positive"],
                p_sweep_neg=fit_side["negative"], loss_25=float(1 - r_sw[sw["yaw_deg"] == 25][0]),
                loss_m25=float(1 - r_sw[sw["yaw_deg"] == -25][0]),
                yaw=s["yaw"][m], ratio=ratio, TI=s["TI"][m], a=float(coef[0]), b_TI=float(coef[1]),
                p_db=float(coef[2]), n=int(m.sum()))


def fig_yaw(s, yf):
    fig, ax = plt.subplots(1, 2, figsize=(12, 4.4), gridspec_kw={"wspace": 0.35})
    g = np.linspace(-25, 25, 101)
    ax[0].plot(g, np.cos(np.radians(g)) ** 1.88, "--", color=GREY, lw=1, label="cos$^{1.88}$ (FLORIS default)")
    ax[0].plot(g, np.cos(np.radians(g)) ** yf["p_sweep"], color=BLUE, lw=1,
               label=f"fit to the sweep: cos$^{{{yf['p_sweep']:.2f}}}$")
    ax[0].plot(yf["sweep_yaw"], yf["sweep_ratio"], "o", color=BLUE, label="steady sweep, 8 m/s")
    corr = yf["ratio"] / np.exp(yf["a"] + yf["b_TI"] * yf["TI"])
    sc = ax[0].scatter(yf["yaw"], corr, c=yf["TI"], cmap="plasma", s=26, marker="D", edgecolor="k", lw=0.3,
                       label=f"database 5-9.5 m/s, turbulence effect removed (p = {yf['p_db']:.2f})")
    cb = plt.colorbar(sc, ax=ax[0], pad=0.02)
    cb.set_label("TI of database case [-]")
    ax[0].set_xlabel("yaw misalignment [deg]")
    ax[0].set_ylabel("power / power at zero yaw [-]")
    ax[0].set_title("Power of the misaligned rotor below rated", fontsize=10)
    ax[0].legend(fontsize=7, loc="lower center")
    sw = np.genfromtxt(os.path.join(DATA, "d2_yaw_sweep.csv"), delimiter=",", names=True)
    ax[1].plot(sw["yaw_deg"], sw["flap_moment_range_MNm"], "o-", color=BLUE, label="blade-root flap moment, range "
                                                                                  "over one revolution")
    ax[1].plot(sw["yaw_deg"], sw["tower_top_yaw_moment_MNm"], "s-", color=ORANGE, label="tower-top yaw moment, mean")
    ax[1].axhline(0, color=GREY, lw=0.8)
    ax[1].set_xlabel("yaw misalignment [deg]")
    ax[1].set_ylabel("moment [MN m]")
    ax[1].set_title("Steady sweep, 8 m/s: cyclic blade load and yaw-bearing moment", fontsize=10)
    ax[1].legend(fontsize=8)
    for a in ax:
        a.grid(alpha=0.3)
    savefig(fig, "d2_yaw.png")


def correlations(s):
    regions = {"below rated": s["U"] < RATED_U, "above rated": s["U"] >= RATED_U}
    out = {}
    for name, m in regions.items():
        M = np.zeros((len(OUTPUTS), len(INPUTS)))
        for i, (o, _) in enumerate(OUTPUTS):
            for j, (inp, _) in enumerate(INPUTS):
                M[i, j] = spearmanr(s[inp][m], s[o][m]).statistic
        out[name] = (M, int(m.sum()))
    return out


def fig_corr(corr):
    fig, axs = plt.subplots(1, 2, figsize=(11, 6.4), sharey=True)
    for a, (name, (M, n)) in zip(axs, corr.items()):
        im = a.imshow(M, cmap="RdBu_r", vmin=-1, vmax=1, aspect="auto")
        for i in range(M.shape[0]):
            for j in range(M.shape[1]):
                a.text(j, i, f"{M[i, j]:+.2f}", ha="center", va="center", fontsize=7,
                       color="w" if abs(M[i, j]) > 0.6 else "k")
        a.set_xticks(range(len(INPUTS)), [lab for _, lab in INPUTS], rotation=25, ha="right", fontsize=8)
        a.set_yticks(range(len(OUTPUTS)), [lab for _, lab in OUTPUTS], fontsize=8)
        a.set_title(f"{name} ({n} cases)", fontsize=10)
    fig.colorbar(im, ax=axs, shrink=0.7, label="Spearman rank correlation")
    fig.suptitle("Which input drives which output", fontsize=11)
    savefig(fig, "d2_sensitivity.png")


def seed_study(z):
    keys = [("P_mean", "mean power"), ("P_std", "power std"), ("rpm_max", "max rotor speed"),
            ("flap_max", "max flap moment"), ("DEL_flap", "DEL flap"), ("DEL_edge", "DEL edge"),
            ("DEL_twr_fa", "DEL tower fore-aft"), ("DEL_twr_ss", "DEL tower side-side"),
            ("DEL_tt_yaw", "DEL tower-top yaw"), ("DEL_shaft", "DEL shaft")]
    res = {}
    for U in (8.0, 12.0, 18.0):
        m = z["U"] == U
        res[U] = {k: float(np.std(z[k][m], ddof=1) / np.mean(z[k][m])) for k, _ in keys}
    fig, ax = plt.subplots(figsize=(11, 4.2))
    w = 0.26
    for i, (U, col) in enumerate(zip(res, [ORANGE, BLUE, "#27ae60"])):
        ax.bar(np.arange(len(keys)) + (i - 1) * w, [100 * res[U][k] for k, _ in keys], w, color=col,
               label=f"{U:.0f} m/s")
    ax.axhline(10, color="#c0392b", ls=":", lw=1)
    ax.set_xticks(range(len(keys)), [lab for _, lab in keys], rotation=25, ha="right", fontsize=8)
    ax.set_ylabel("seed-to-seed coefficient of variation [%]")
    ax.set_title("Statistical uncertainty of 300 s simulations: 5 turbulence seeds per wind speed", fontsize=10)
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3, axis="y")
    savefig(fig, "d2_seed_variability.png")
    return res, keys


def fig_ti_check(d):
    fig, ax = plt.subplots(1, 2, figsize=(10, 4))
    ax[0].scatter(d["TI"], d["TI_meas"], s=18, c=BLUE)
    lim = [0, 0.3]
    ax[0].plot(lim, lim, color=GREY, lw=1)
    ax[0].set_xlabel("target TI [-]")
    ax[0].set_ylabel("TI at the hub, 300 s [-]")
    ax[1].scatter(d["U"], d["U_meas"] - d["U"], s=18, c=BLUE)
    ax[1].axhline(0, color=GREY, lw=1)
    ax[1].set_xlabel("target wind speed [m/s]")
    ax[1].set_ylabel("mean hub wind - target [m/s]")
    for a in ax:
        a.grid(alpha=0.3)
    fig.suptitle("Turbulent inflow: what the rotor saw against the target", fontsize=11)
    savefig(fig, "d2_inflow_check.png")


def main():
    d = load()
    ok = ~d["failed"]
    s = sub(d, ok & (d["group"] == "sobol"))
    z = sub(d, ok & (d["group"] == "seeds"))
    fig_design(sub(d, d["group"] == "sobol"), z)
    fig_vs_wind(s)
    yf = yaw_fit(s)
    fig_yaw(s, yf)
    corr = correlations(s)
    fig_corr(corr)
    seeds, seed_keys = seed_study(z)
    good = sub(d, ok)
    fig_ti_check(good)
    ts = json.load(open(os.path.join(DATA, "d2_timestep_check.json")))

    load_std = max(v for k, v in ts["std_diff_pct"].items() if k.startswith(("Root", "Twr", "YawBr")))
    ti_ratio = good["TI_meas"] / good["TI"]
    worst_cov = {k: max(seeds[U][k] for U in seeds) for k, _ in seed_keys}
    del_keys = ["DEL_flap", "DEL_edge", "DEL_twr_fa", "DEL_twr_ss", "DEL_tt_yaw", "DEL_shaft"]
    worst_del = max(del_keys, key=lambda k: worst_cov[k])
    reqs = [
        ("REQ-05", "All simulations of the database complete without numerical failure",
         bool(ok.all()), f"{int(ok.sum())} of {len(ok)} completed"),
        ("REQ-06", "Solver step 0.01 s instead of 0.005 s changes mean power by < 0.5 % and load standard "
                   "deviations by < 1 %", ts["max_mean_power_diff_pct"] < 0.5 and load_std < 1.0,
         f"power {ts['max_mean_power_diff_pct']:.3f} %, load std max {load_std:.2f} % "
         f"(pitch std {ts['std_diff_pct']['BldPitch1']:.2f} %)"),
        ("REQ-07", "Hub-height turbulence intensity over 300 s within ± 20 % of the target on average",
         abs(np.mean(ti_ratio) - 1) <= 0.2, f"mean ratio {np.mean(ti_ratio):.2f} (range {ti_ratio.min():.2f}-"
                                              f"{ti_ratio.max():.2f})"),
        ("REQ-08", "Seed-to-seed coefficient of variation of every DEL below 10 % at 8, 12 and 18 m/s",
         worst_cov[worst_del] < 0.10, f"max {100 * worst_cov[worst_del]:.1f} % ({worst_del})"),
    ]
    write_section("D2", "simulation database", reqs)
    S = {
        "n_cases": int(len(ok)), "n_ok": int(ok.sum()), "n_sobol": int(len(s["U"])), "n_seed": int(len(z["U"])),
        "runtime_mean_s": float(np.nanmean(good["runtime_s"])),
        "yaw_fit": {k: yf[k] for k in ("p_sweep", "p_sweep_pos", "p_sweep_neg", "loss_25", "loss_m25", "a", "b_TI", "p_db", "n")},
        "seed_cov": {str(U): v for U, v in seeds.items()},
        "ti_ratio_mean": float(np.mean(ti_ratio)), "ti_ratio_min": float(ti_ratio.min()),
        "ti_ratio_max": float(ti_ratio.max()),
        "max_rpm": float(s["rpm_max"].max()), "max_rpm_case": str(s["name"][np.argmax(s["rpm_max"])]),
        "share_over_110pct": float(np.mean(s["rpm_max"] > 1.1 * 7.56)),
        "max_flap": float(s["flap_max"].max()), "max_tip": float(s["tip_oop_max"].max()),
        "correlations": {name: {"n": n, "matrix": M.round(3).tolist(), "inputs": [i for i, _ in INPUTS],
                                "outputs": [o for o, _ in OUTPUTS]} for name, (M, n) in corr.items()},
        "timestep": ts,
        "requirements": [{"id": a, "requirement": b, "ok": bool(c), "result": e} for a, b, c, e in reqs],
    }
    json.dump(S, open(os.path.join(DATA, "d2_summary.json"), "w"), indent=1)
    print(json.dumps({k: v for k, v in S.items() if k != "correlations"}, indent=1))


if __name__ == "__main__":
    main()
