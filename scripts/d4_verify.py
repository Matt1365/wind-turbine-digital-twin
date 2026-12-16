"""D4: verification of the tuned controller against the baseline on conditions not used in the tuning.

- Turbulent wind at 8, 10, ..., 22 m/s, IEC class B, shear 0.12, two new seeds each, 360 s (statistics after
  60 s); the same wind field for both controllers.
- IEC 61400-1 extreme operating gust (EOG, class B turbulence, recurrence 1 year) at 12, 16 and 20 m/s.
- The wind-step sequence of D1 (8 -> 12 -> 16 -> 10 m/s).
Controllers: baseline and the selection in results/data/d4_selected.json (written by d4_analysis.py --select).

Usage: python scripts/d4_verify.py [--workers 2]"""
import json
import os
import shutil
import sys
from multiprocessing import Pool

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
from dtwin import cases as C                                # noqa: E402
from dtwin.controller import BASELINE                       # noqa: E402
from dtwin.loads import damage_equivalent_load as DEL       # noqa: E402

DATA = os.path.join(ROOT, "results", "data")
WIND = os.path.join(C.RUNS, "d4_verify_wind")
SPEEDS = [8.0, 10.0, 12.0, 14.0, 16.0, 18.0, 20.0, 22.0]
SEEDS = [7101, 7202]
T_SIM, T_TRANS = 360.0, 60.0
EOG_SPEEDS = [12.0, 16.0, 20.0]
D1_STEP = [(0, 8), (80, 8), (85, 12), (160, 12), (165, 16), (240, 16), (245, 10), (320, 10)]
KEEP = ["Time", "Wind1VelX", "GenPwr", "RotSpeed", "BldPitch1", "TwrBsMyt", "RootMyc1", "RootMyc2", "RootMyc3",
        "YawBrTDxp", "GenTq", "Azimuth", "BldPitch2", "BldPitch3", "TipDxc1", "TipDxc2", "TipDxc3", "TipDyc1",
        "TipDyc2", "TipDyc3", "YawBrTDyp", "NcIMUTAxs"]


def ti_b(U):
    return 0.14 * (0.75 * U + 5.6) / U


def eog(U, T=10.5, t0=30.0, tend=80.0, D=240.0):
    """IEC 61400-1 (ed. 4) extreme operating gust for a class I turbine (Vref 50 m/s), turbulence class B."""
    sigma1 = 0.14 * (0.75 * U + 5.6)
    ve1 = 0.8 * 1.4 * 50.0
    vgust = min(1.35 * (ve1 - U), 3.3 * sigma1 / (1 + 0.1 * D / 42.0))
    t = np.arange(0.0, tend + 1e-9, 0.1)
    tau = t - t0
    v = np.full_like(t, U)
    m = (tau >= 0) & (tau <= T)
    v[m] = U - 0.37 * vgust * np.sin(3 * np.pi * tau[m] / T) * (1 - np.cos(2 * np.pi * tau[m] / T))
    return list(zip(t, v)), vgust


def write_wnd(path, pts):
    with open(path, "w") as f:
        f.write("! Time Wind Wind Vert. Horiz. Pwr.Law Lin.Vert. Gust\n! (s) Speed Dir Speed Shear Vert.Shr Shear Speed\n")
        for t, u in pts:
            f.write(f"{t:8.2f} {u:8.3f} 0.0 0.0 0.0 0.12 0.0 0.0\n")


def make_wind():
    os.makedirs(WIND, exist_ok=True)
    jobs = []
    for U in SPEEDS:
        for s in SEEDS:
            dst = os.path.join(WIND, f"U{U:04.1f}_s{s}.bts")
            if not os.path.isfile(dst):
                jobs.append((U, s, dst))
    with Pool(2) as p:
        p.map(_gen, jobs)
    gusts = {}
    for U in EOG_SPEEDS:
        pts, vg = eog(U)
        write_wnd(os.path.join(WIND, f"EOG_U{U:04.1f}.wnd"), pts)
        gusts[U] = vg
    write_wnd(os.path.join(WIND, "D1_STEP.wnd"), D1_STEP)
    return gusts


def _gen(job):
    U, s, dst = job
    c = C.Case(f"d4v_windgen_{U}_{s}", U=U, TI=ti_b(U), seed=s, tmax=T_SIM)
    C.prepare(c)
    shutil.move(os.path.join(C.RUNS, c.name, "wind.bts"), dst)
    shutil.rmtree(os.path.join(C.RUNS, c.name), ignore_errors=True)


def run_case(job):
    ctrl, params, kind, U, s = job
    name = f"d4v_{ctrl}_{kind}_U{U:04.1f}" + (f"_s{s}" if s else "")
    store = os.path.join(C.RUNS, "d4_verify", name + ".npz")
    if os.path.isfile(store):
        return store
    if kind == "turb":
        wf, tmax = os.path.join(WIND, f"U{U:04.1f}_s{s}.bts"), T_SIM
    elif kind == "eog":
        wf, tmax = os.path.join(WIND, f"EOG_U{U:04.1f}.wnd"), 80.0
    else:
        wf, tmax = os.path.join(WIND, "D1_STEP.wnd"), D1_STEP[-1][0]
    case = C.Case(name, U=U, tmax=tmax, dt=0.01, node_outputs=False, discon=params, wind_file=wf)
    o = C.run(case)
    os.makedirs(os.path.dirname(store), exist_ok=True)
    np.savez_compressed(store, **{k: o[k].astype(np.float32) for k in KEEP if k in o})
    shutil.rmtree(os.path.join(C.RUNS, case.name), ignore_errors=True)
    return store


def evaluate(path, kind):
    o = np.load(path)
    if kind != "turb":
        return {"rpm_max": float(o["RotSpeed"].max()), "power_max": float(o["GenPwr"].max() / 1e3),
                "twr_max": float(np.abs(o["TwrBsMyt"]).max() / 1e3),
                "flap_max": float(max(o[f"RootMyc{b}"].max() for b in (1, 2, 3)) / 1e3),
                "pitch_rate_max": float(np.abs(np.diff(o["BldPitch1"])).max() / np.diff(o["Time"]).mean())}
    m = o["Time"] >= T_TRANS
    dur = float(o["Time"][m][-1] - o["Time"][m][0])
    return {"power": float(o["GenPwr"][m].mean() / 1e3), "power_std": float(o["GenPwr"][m].std() / 1e3),
            "rpm_max": float(o["RotSpeed"][m].max()), "rpm_std": float(o["RotSpeed"][m].std()),
            "DEL_twr_fa": DEL(o["TwrBsMyt"][m] / 1e3, 4, dur),
            "DEL_flap": float(np.mean([DEL(o[f"RootMyc{b}"][m] / 1e3, 10, dur) for b in (1, 2, 3)])),
            "DEL_shaft_tq": DEL(o["GenTq"][m], 4, dur),
            "pitch_travel": float(np.sum(np.abs(np.diff(o["BldPitch1"][m]))) / dur),
            "twr_max": float(np.abs(o["TwrBsMyt"][m]).max() / 1e3),
            "flap_max": float(max(o[f"RootMyc{b}"][m].max() for b in (1, 2, 3)) / 1e3)}


def main():
    workers = int(sys.argv[sys.argv.index("--workers") + 1]) if "--workers" in sys.argv else 2
    sel = json.load(open(os.path.join(DATA, "d4_selected.json")))
    ctrls = {"baseline": dict(BASELINE), "tuned": sel["params"]}
    gusts = make_wind()
    jobs = []
    for c, p in ctrls.items():
        jobs += [(c, p, "turb", U, s) for U in SPEEDS for s in SEEDS]
        jobs += [(c, p, "eog", U, 0) for U in EOG_SPEEDS]
        jobs += [(c, p, "step", 8.0, 0)]
    with Pool(workers) as pool:
        for i, path in enumerate(pool.imap_unordered(run_case, jobs), 1):
            print(f"{i:3d}/{len(jobs)} {os.path.basename(path)}", flush=True)
    res = {c: {"turb": {}, "eog": {}, "step": None} for c in ctrls}
    for c, p, kind, U, s in jobs:
        name = f"d4v_{c}_{kind}_U{U:04.1f}" + (f"_s{s}" if s else "")
        r = evaluate(os.path.join(C.RUNS, "d4_verify", name + ".npz"), kind)
        if kind == "turb":
            res[c]["turb"].setdefault(f"{U:.0f}", []).append(r)
        elif kind == "eog":
            res[c]["eog"][f"{U:.0f}"] = r
        else:
            res[c]["step"] = r
    json.dump({"controllers": ctrls, "gust_amplitude_ms": {f"{k:.0f}": v for k, v in gusts.items()},
               "results": res}, open(os.path.join(DATA, "d4_verification.json"), "w"), indent=1)
    print("done")


if __name__ == "__main__":
    main()
