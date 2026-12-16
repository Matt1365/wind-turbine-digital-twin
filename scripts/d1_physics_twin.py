"""D1 - physics twin of the IEA 15 MW turbine: OpenFAST + ROSCO.

1. steady power curve 3-25 m/s compared with the reference rotor performance table of the turbine
2. step changes of the wind speed (controller response across the operating regions)
3. turbulent wind (IEC class B normal turbulence) below, near and above rated: statistics and spectra
4. requirements written to REQUIREMENTS.md
Usage: python scripts/d1_physics_twin.py [--quick]"""
import json
import os
import sys
import time
from multiprocessing import Pool

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
from dtwin.cases import Case, run, RUNS, read_output   # noqa: E402
from dtwin import reference                      # noqa: E402
import matplotlib                                # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt                  # noqa: E402

FIG = os.path.join(ROOT, "results", "figures")
DATA = os.path.join(ROOT, "results", "data")
NO_NODES = {("AeroDyn15.dat", "BldNd_BladesOut"): 0}
RATED_P = 15.0          # MW
RATED_RPM = 7.56
C = {"OpenFAST": "#1f4e89", "ref": "#e67e22"}


def savefig(fig, name):
    fig.savefig(os.path.join(FIG, name), dpi=160, bbox_inches="tight")
    plt.close(fig)


def iec_ti(U, iref=0.14):
    """IEC 61400-1 normal turbulence model, class B: sigma = Iref (0.75 U + 5.6)."""
    return iref * (0.75 * U + 5.6) / U


RHO = 1.225
AREA = np.pi * (120.97 * np.cos(np.radians(4.0))) ** 2      # rotor area projected with the 4 deg precone


def cached(case):
    """Run a case, or read its output if this case has already been run with the same inputs."""
    outb = os.path.join(RUNS, case.name, "IEA-15-240-RWT-Monopile", "IEA-15-240-RWT-Monopile.outb")
    if os.path.isfile(outb) and "--rerun" not in sys.argv:
        return read_output(outb)
    return run(case)


def _steady(U):
    o = cached(Case(f"steady_U{U:05.2f}", U, tmax=150.0, extra=NO_NODES))
    k = o["Time"] >= 110.0
    keys = ["GenPwr", "RotSpeed", "BldPitch1", "RotThrust", "RtFldFxh", "RtFldMxh", "GenTq", "RtFldCp",
            "RtFldCt", "RtTSR", "RtVAvgxh", "RootMyc1", "TwrBsMyt", "OoPDefl1"]
    r = {"U": U, **{k_: float(np.mean(o[k_][k])) for k_ in keys if k_ in o}}
    # coefficients referred to the hub-height wind speed, as in the reference table
    omega = np.mean(o["RotSpeed"][k]) * np.pi / 30
    r["Cp_hub"] = r["RtFldMxh"] * omega / (0.5 * RHO * AREA * U ** 3)
    r["Ct_hub"] = r["RtFldFxh"] / (0.5 * RHO * AREA * U ** 2)
    r["aero_thrust_kN"] = r["RtFldFxh"] / 1000.0
    return r


def _turbulent(args):
    U, seed, tmax = args
    TI = iec_ti(U)
    o = cached(Case(f"turb_U{U:04.1f}_s{seed}", U, TI=TI, seed=seed, tmax=tmax, extra=NO_NODES))
    keep = ["Time", "Wind1VelX", "GenPwr", "RotSpeed", "BldPitch1", "BldPitch2", "BldPitch3", "RtFldFxh",
            "GenTq", "RootMyc1", "RootMyc2", "RootMyc3", "RootMxc1", "TwrBsMyt", "TwrBsMxt", "OoPDefl1",
            "OoPDefl2", "OoPDefl3", "IPDefl1", "IPDefl2", "IPDefl3", "Azimuth", "YawBrTDxp", "YawBrTDyp"]
    return U, TI, {k: o[k] for k in keep if k in o}


def _uniform_wind_file(path, points):
    """InflowWind uniform wind file: time, speed, direction, vertical speed, horizontal shear,
    power-law shear, linear vertical shear, gust speed."""
    with open(path, "w") as f:
        f.write("! Time Wind Wind Vert. Horiz. Pwr.Law Lin.Vert. Gust\n! (s) Speed Dir Speed Shear Vert.Shr Shear Speed\n")
        for t, u in points:
            f.write(f"{t:8.2f} {u:8.3f} 0.0 0.0 0.0 0.12 0.0 0.0\n")


def _step():
    from dtwin.cases import prepare, set_param, OPENFAST, read_output, TURBINE
    import subprocess
    pts = [(0, 8), (80, 8), (85, 12), (160, 12), (165, 16), (240, 16), (245, 10), (320, 10)]
    case = Case("step_wind", 8.0, tmax=320.0, extra=NO_NODES)
    outb = os.path.join(RUNS, case.name, TURBINE, TURBINE + ".outb")
    if os.path.isfile(outb) and "--rerun" not in sys.argv:
        return read_output(outb), pts
    fst = prepare(case)
    d = os.path.dirname(fst)
    _uniform_wind_file(os.path.join(d, "step.wnd"), pts)
    ifw = os.path.join(d, "InflowWind.dat")
    set_param(ifw, "WindType", 2)
    set_param(ifw, "Filename_Uni", '"step.wnd"')
    set_param(ifw, "RefHt_Uni", 150.0)
    r = subprocess.run([OPENFAST, os.path.basename(fst)], cwd=d, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(r.stdout[-1500:])
    return read_output(fst.replace(".fst", ".outb")), pts


def spectrum(x, dt, nseg=8):
    from scipy.signal import welch
    f, p = welch(x - x.mean(), fs=1 / dt, nperseg=len(x) // nseg)
    return f, p


def main(quick=False):
    os.makedirs(FIG, exist_ok=True)
    os.makedirs(DATA, exist_ok=True)
    t0 = time.time()
    S = {}
    ref = reference.rotor_performance()
    # ---------------------------------------------------------------- 1 steady power curve
    speeds = [4, 6, 8, 10, 10.59, 12, 16, 20, 25] if quick else \
        [3, 4, 5, 6, 7, 8, 9, 10, 10.59, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25]
    with Pool(2) as pool:
        pc = pool.map(_steady, speeds)
    keys = list(pc[0].keys())
    np.savetxt(os.path.join(DATA, "power_curve_openfast.csv"), np.array([[r[k] for k in keys] for r in pc]),
               delimiter=",", header=",".join(keys), comments="", fmt="%.6g")
    U = np.array([r["U"] for r in pc])
    P = np.array([r["GenPwr"] for r in pc]) / 1000
    rpm = np.array([r["RotSpeed"] for r in pc])
    pitch = np.array([r["BldPitch1"] for r in pc])
    T = np.array([r["aero_thrust_kN"] for r in pc]) / 1000
    print("steady done", time.time() - t0, flush=True)
    fig, axs = plt.subplots(2, 3, figsize=(15, 7.6))
    rows = [(axs[0, 0], P, ref["power_MW"], "electrical power [MW]"),
            (axs[0, 1], rpm, ref["rpm"], "rotor speed [rpm]"),
            (axs[0, 2], pitch, ref["pitch_deg"], "blade pitch [deg]"),
            (axs[1, 0], T, ref["thrust_MN"], "aerodynamic rotor thrust [MN]"),
            (axs[1, 1], np.array([r["Cp_hub"] for r in pc]), ref["cp_aero"], "aerodynamic power coefficient Cp [-]"),
            (axs[1, 2], np.array([r["Ct_hub"] for r in pc]), ref["ct"], "thrust coefficient Ct [-]")]
    for a, y, yr, lab in rows:
        a.plot(ref["U"], yr, "-", color=C["ref"], lw=2, label="reference table (steady BEM, WISDEM)")
        a.plot(U, y, "o", color=C["OpenFAST"], ms=5, label="OpenFAST + ROSCO (this work)")
        a.set(xlabel="hub-height wind speed [m/s]", ylabel=lab)
        a.grid(alpha=0.3)
        a.axvline(10.59, color="0.6", ls=":", lw=1)
    axs[0, 0].legend(fontsize=8, loc="lower right")
    fig.suptitle("IEA 15 MW: steady operating curves (dotted: rated wind speed 10.59 m/s)")
    fig.tight_layout()
    savefig(fig, "d1_power_curve.png")
    # agreement in region 2 and 3
    Pref = np.interp(U, ref["U"], ref["power_MW"])
    reg2 = (U >= 5) & (U <= 9.5)
    reg3 = U >= 12
    S["power_curve"] = {
        "region2_power_error_max_pct": float(100 * np.max(np.abs(P[reg2] / Pref[reg2] - 1))),
        "region2_power_error_mean_pct": float(100 * np.mean(P[reg2] / Pref[reg2] - 1)),
        "region3_power_MW_min": float(P[reg3].min()), "region3_power_MW_max": float(P[reg3].max()),
        "rated_rpm_max": float(rpm.max()),
        "thrust_peak_MN": float(T.max()), "thrust_peak_U": float(U[np.argmax(T)]),
        "thrust_peak_ref_MN": float(ref["thrust_MN"].max()),
        "thrust_error_max_pct_5_25": float(100 * np.max(np.abs(T[U >= 5] / np.interp(U[U >= 5], ref["U"], ref["thrust_MN"]) - 1))),
        "thrust_at_rated_ratio": float(np.interp(10.59, U, T) / np.interp(10.59, ref["U"], ref["thrust_MN"])),
        "cp_max": float(max(r["Cp_hub"] for r in pc)), "cp_max_ref": float(ref["cp_aero"].max()),
        "cp_rotor_avg_max": float(max(r["RtFldCp"] for r in pc)),
        "speeds": speeds}

    # ---------------------------------------------------------------- 2 step response
    st, pts = _step()
    keep = ["Time", "Wind1VelX", "GenPwr", "RotSpeed", "BldPitch1", "GenTq", "RtFldFxh", "TwrBsMyt"]
    np.savez(os.path.join(DATA, "step_response.npz"), **{k: st[k] for k in keep})
    fig, axs = plt.subplots(5, 1, figsize=(11, 10), sharex=True)
    tt = st["Time"]
    axs[0].plot(tt, st["Wind1VelX"], color="k", lw=1.2)
    axs[1].plot(tt, st["GenPwr"] / 1000, color=C["OpenFAST"], lw=1.4)
    axs[1].axhline(RATED_P, color="r", ls=":", lw=1)
    axs[2].plot(tt, st["RotSpeed"], color=C["OpenFAST"], lw=1.4)
    axs[2].axhline(RATED_RPM, color="r", ls=":", lw=1)
    axs[3].plot(tt, st["BldPitch1"], color=C["OpenFAST"], lw=1.4)
    axs[4].plot(tt, st["GenTq"] / 1000, color=C["OpenFAST"], lw=1.4)
    for a, lab in zip(axs, ("wind [m/s]", "power [MW]", "rotor speed [rpm]", "pitch [deg]", "gen. torque [MN m]")):
        a.set_ylabel(lab)
        a.grid(alpha=0.3)
    axs[-1].set_xlabel("time [s]")
    axs[0].set_title("Controller response to wind steps: region 2 (torque control) and region 3 (pitch control)")
    fig.tight_layout()
    savefig(fig, "d1_step_response.png")
    w1 = (tt >= 85) & (tt < 160)
    w2 = (tt >= 165) & (tt < 240)
    S["step"] = {"overspeed_max_pct": float(100 * (st["RotSpeed"].max() / RATED_RPM - 1)),
                 "overspeed_8_to_12_pct": float(100 * (st["RotSpeed"][w1].max() / RATED_RPM - 1)),
                 "overspeed_12_to_16_pct": float(100 * (st["RotSpeed"][w2].max() / RATED_RPM - 1)),
                 "power_max_MW": float(st["GenPwr"].max() / 1000)}
    print("step done", time.time() - t0, flush=True)

    # ---------------------------------------------------------------- 3 turbulence
    tmax = 300.0 if quick else 660.0
    turb_cases = [(8.0, 11, tmax), (12.0, 12, tmax), (18.0, 13, tmax)]
    with Pool(2) as pool:
        tr = pool.map(_turbulent, turb_cases)
    tstats = {}
    fig, axs = plt.subplots(6, 1, figsize=(12, 13), sharex=True)
    col = {8.0: "#27ae60", 12.0: "#1f4e89", 18.0: "#c0392b"}
    store = {}
    for U, TI, o in tr:
        k = o["Time"] >= 60.0
        t = o["Time"][k] - 60.0
        store[f"U{int(U)}"] = {kk: v[k] for kk, v in o.items()}
        lab = f"{U:.0f} m/s, TI {100 * TI:.1f} %"
        axs[0].plot(t, o["Wind1VelX"][k], color=col[U], lw=0.8, label=lab)
        axs[1].plot(t, o["GenPwr"][k] / 1000, color=col[U], lw=0.8)
        axs[2].plot(t, o["RotSpeed"][k], color=col[U], lw=0.8)
        axs[3].plot(t, o["BldPitch1"][k], color=col[U], lw=0.8)
        axs[4].plot(t, o["RootMyc1"][k] / 1000, color=col[U], lw=0.6)
        axs[5].plot(t, o["TwrBsMyt"][k] / 1000, color=col[U], lw=0.8)
        tstats[f"{U:.0f}"] = {"TI": TI, **{kk: {"mean": float(o[kk][k].mean()), "std": float(o[kk][k].std()),
                                                 "max": float(o[kk][k].max()), "min": float(o[kk][k].min())}
                                           for kk in ("Wind1VelX", "GenPwr", "RotSpeed", "BldPitch1", "RootMyc1",
                                                      "TwrBsMyt", "RtFldFxh", "OoPDefl1")}}
    for a, lab in zip(axs, ("hub wind [m/s]", "power [MW]", "rotor speed [rpm]", "pitch [deg]",
                            "blade-root flap moment [MN m]", "tower-base fore-aft moment [MN m]")):
        a.set_ylabel(lab, fontsize=9)
        a.grid(alpha=0.3)
    axs[0].legend(fontsize=8, ncol=3, loc="upper right")
    axs[2].axhline(RATED_RPM, color="r", ls=":", lw=1)
    axs[-1].set_xlabel("time [s]")
    axs[0].set_title("Turbulent wind, IEC class B normal turbulence model (TurbSim, Kaimal spectrum)")
    fig.tight_layout()
    savefig(fig, "d1_turbulent_timeseries.png")
    S["turbulence"] = tstats
    np.savez_compressed(os.path.join(DATA, "turbulent_runs.npz"),
                        **{f"{c}__{k}": v for c, d in store.items() for k, v in d.items()})
    # spectra
    fig, axs = plt.subplots(1, 2, figsize=(13, 4.2))
    dt = 0.05
    for U, TI, o in tr:
        k = o["Time"] >= 60.0
        for a, ch, sc in ((axs[0], "RootMyc1", 1e-3), (axs[1], "TwrBsMyt", 1e-3)):
            f, p = spectrum(o[ch][k] * sc, dt)
            a.loglog(f, p, color=col[U], lw=1, label=f"{U:.0f} m/s")
    rpm_r = RATED_RPM / 60
    for a, title in zip(axs, ("blade-root flapwise moment", "tower-base fore-aft moment")):
        for m, lab in ((1, "1P"), (3, "3P")):
            a.axvline(m * rpm_r, color="0.5", ls=":", lw=1)
            a.text(m * rpm_r * 1.03, a.get_ylim()[1] * 0.3, lab, fontsize=8, color="0.4")
        a.set(xlabel="frequency [Hz]", ylabel="PSD [(MN m)$^2$/Hz]", title=title, xlim=(0.005, 5))
        a.grid(alpha=0.3, which="both")
        a.legend(fontsize=8)
    fig.tight_layout()
    savefig(fig, "d1_load_spectra.png")
    print("turbulence done", time.time() - t0, flush=True)

    # ---------------------------------------------------------------- requirements
    pcS = S["power_curve"]
    tmaxrpm = max(v["RotSpeed"]["max"] for v in tstats.values())
    reqs = [
        ("REQ-01", "Region 2 (5-9.5 m/s): steady power within 3 % of the reference table",
         pcS["region2_power_error_max_pct"] <= 3.0, f"max deviation {pcS['region2_power_error_max_pct']:.2f} %"),
        ("REQ-02", "Region 3 (12-25 m/s): steady power held at 15 MW within 1 %",
         pcS["region3_power_MW_min"] >= 14.85 and pcS["region3_power_MW_max"] <= 15.15,
         f"{pcS['region3_power_MW_min']:.2f} - {pcS['region3_power_MW_max']:.2f} MW"),
        ("REQ-03", "Rotor speed in turbulence below 110 % of rated (8.3 rpm)", tmaxrpm <= 1.1 * RATED_RPM,
         f"max {tmaxrpm:.2f} rpm"),
        ("REQ-04", "Steady aerodynamic thrust within 3 % of the reference table from 5 to 25 m/s",
         pcS["thrust_error_max_pct_5_25"] <= 3.0,
         f"max deviation {pcS['thrust_error_max_pct_5_25']:.2f} %; peak {pcS['thrust_peak_MN']:.2f} MN "
         f"(reference {pcS['thrust_peak_ref_MN']:.2f} MN)"),
    ]
    S["requirements"] = [{"id": a, "requirement": b, "ok": bool(c), "result": d} for a, b, c, d in reqs]
    lines = ["# Requirements and verification", "",
             "Written by the scripts from `results/data/`. All results are OpenFAST simulations of the IEA 15 MW "
             "reference turbine with the ROSCO controller.", "", "## D1 - physics twin", "",
             "| ID | Requirement | Result | Status |", "|---|---|---|---|"]
    for a, b, c, d in reqs:
        lines.append(f"| {a} | {b} | {d} | {'pass' if c else 'fail'} |")
    open(os.path.join(ROOT, "REQUIREMENTS.md"), "w").write("\n".join(lines) + "\n")
    S["run_time_s"] = time.time() - t0
    json.dump(S, open(os.path.join(DATA, "d1_summary.json"), "w"), indent=1)
    print(json.dumps(S["power_curve"], indent=1))
    print(json.dumps(S["requirements"], indent=1))


if __name__ == "__main__":
    main(quick="--quick" in sys.argv)
