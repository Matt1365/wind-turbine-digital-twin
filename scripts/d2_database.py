"""D2: simulation database of the IEA 15 MW twin over wind speed, turbulence intensity, shear and yaw misalignment.

64 cases on a scrambled Sobol design plus a seed study (5 seeds at 3 operating points). Each case: TurbSim
turbulence, 360 s of OpenFAST with ROSCO, the first 60 s discarded. For each case the script stores load
statistics and short-term damage-equivalent loads (DEL) and a 10 Hz time series of the main signals.

Usage: python scripts/d2_database.py [--workers 2] [--only-assemble | --reevaluate]"""
import argparse
import json
import os
import sys
import time
from multiprocessing import Pool

import numpy as np

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
from dtwin import cases as C            # noqa: E402
from dtwin.loads import WOHLER, damage_equivalent_load, stats   # noqa: E402

DATA = os.path.join(ROOT, "results", "data")
T_TRANSIENT, T_SIM, DT = 60.0, 360.0, 0.01
N_SOBOL = 64
RANGES = {"U": (4.0, 24.0), "shear": (0.0, 0.30), "yaw": (-20.0, 20.0)}
TI_MIN, TI_CAP = 0.04, 0.25
TS_CHANNELS = ["Wind1VelX", "Wind1VelY", "GenPwr", "GenTq", "RotSpeed", "BldPitch1", "BldPitch2", "BldPitch3",
               "RootMyc1", "RootMyc2", "RootMyc3", "TwrBsMyt", "TwrBsMxt", "NcIMUTAxs", "NcIMUTAys", "YawBrTDxp"]
TS_DT = 0.1


def ti_ntm(U, iref):
    """IEC 61400-1 normal turbulence model: sigma = Iref (0.75 U + 5.6)."""
    return iref * (0.75 * U + 5.6) / U


def design():
    """List of case dictionaries."""
    from scipy.stats import qmc
    s = qmc.Sobol(d=4, scramble=True, seed=2026).random(N_SOBOL)
    out = []
    for i, (a, b, c, d) in enumerate(s):
        U = RANGES["U"][0] + a * np.diff(RANGES["U"])[0]
        ti_hi = min(ti_ntm(U, 0.16), TI_CAP)                # class A as upper bound
        out.append(dict(name=f"db_{i:03d}", group="sobol", U=round(float(U), 3),
                        TI=round(float(TI_MIN + b * (ti_hi - TI_MIN)), 4),
                        shear=round(float(RANGES["shear"][0] + c * np.diff(RANGES["shear"])[0]), 4),
                        yaw=round(float(RANGES["yaw"][0] + d * np.diff(RANGES["yaw"])[0]), 2), seed=1000 + i))
    for U in (8.0, 12.0, 18.0):
        for k in range(5):
            out.append(dict(name=f"seed_U{U:04.1f}_{k}", group="seeds", U=U, TI=round(ti_ntm(U, 0.14), 4),
                            shear=0.12, yaw=0.0, seed=2000 + 10 * int(U) + k))
    return out


def evaluate(o, d):
    """Statistics and DELs of one simulation output o (dict of arrays) for design point d."""
    m = o["Time"] >= T_TRANSIENT
    dur = float(o["Time"][m][-1] - o["Time"][m][0])
    w = o["Wind1VelX"][m]
    h = np.hypot(o["Wind1VelX"][m], o["Wind1VelY"][m])           # horizontal speed, independent of the yaw angle
    r = dict(d)
    r["U_meas"] = float(h.mean())
    r["TI_meas"] = float(h.std() / h.mean())
    r["U_axial"] = float(w.mean())
    for key, ch, scale in [("P", "GenPwr", 1e-3), ("rpm", "RotSpeed", 1.0), ("pitch", "BldPitch1", 1.0),
                           ("thrust", "RtFldFxh", 1e-6), ("twr_fa", "TwrBsMyt", 1e-3), ("twr_ss", "TwrBsMxt", 1e-3)]:
        for s, v in stats(o[ch][m] * scale).items():
            r[f"{key}_{s}"] = v
    flap = [o[f"RootMyc{b}"][m] * 1e-3 for b in (1, 2, 3)]            # MN m
    edge = [o[f"RootMxc{b}"][m] * 1e-3 for b in (1, 2, 3)]
    r["flap_mean"] = float(np.mean([f.mean() for f in flap]))
    r["flap_max"] = float(np.max([f.max() for f in flap]))
    r["tip_oop_max"] = float(np.max([o[f"TipDxc{b}"][m].max() for b in (1, 2, 3)]))
    mb, ms = WOHLER["blade"], WOHLER["steel"]
    r["DEL_flap"] = float(np.mean([damage_equivalent_load(f, mb, dur) for f in flap]))
    r["DEL_edge"] = float(np.mean([damage_equivalent_load(e, mb, dur) for e in edge]))
    r["DEL_twr_fa"] = damage_equivalent_load(o["TwrBsMyt"][m] * 1e-3, ms, dur)
    r["DEL_twr_ss"] = damage_equivalent_load(o["TwrBsMxt"][m] * 1e-3, ms, dur)
    r["DEL_tt_tilt"] = damage_equivalent_load(o["YawBrMyp"][m] * 1e-3, ms, dur)
    r["DEL_tt_yaw"] = damage_equivalent_load(o["YawBrMzp"][m] * 1e-3, ms, dur)
    r["DEL_shaft"] = damage_equivalent_load(o["LSSTipMys"][m] * 1e-3, ms, dur)
    r["duration_s"] = dur
    return r


def reevaluate(d):
    """Recompute the record of a finished case from its OpenFAST output (kept in runs/)."""
    folder = os.path.join(C.RUNS, d["name"])
    old = json.load(open(os.path.join(folder, "record.json")))
    if old.get("failed"):
        return old
    o = C.read_output(os.path.join(folder, C.TURBINE, f"{C.TURBINE}.outb"))
    r = evaluate(o, d)
    r["failed"] = False
    r["runtime_s"] = old.get("runtime_s")
    json.dump(r, open(os.path.join(folder, "record.json"), "w"))
    return r


def run_one(d):
    folder = os.path.join(C.RUNS, d["name"])
    rec = os.path.join(folder, "record.json")
    if os.path.isfile(rec):
        return json.load(open(rec))
    case = C.Case(d["name"], U=d["U"], TI=d["TI"], shear=d["shear"], yaw=d["yaw"], seed=d["seed"], tmax=T_SIM,
                  dt=DT, node_outputs=False)
    t0 = time.time()
    try:
        o = C.run(case)
    except Exception as e:                                       # keep going, record the failure
        r = dict(d, failed=True, error=str(e)[-300:])
        os.makedirs(folder, exist_ok=True)
        json.dump(r, open(rec, "w"))
        return r
    r = evaluate(o, d)
    r["failed"] = False
    r["runtime_s"] = round(time.time() - t0, 1)
    m = o["Time"] >= T_TRANSIENT
    step = int(round(TS_DT / np.median(np.diff(o["Time"]))))
    np.savez_compressed(os.path.join(folder, "ts.npz"),
                        **{ch: o[ch][m][::step].astype(np.float32) for ch in ["Time"] + TS_CHANNELS})
    json.dump(r, open(rec, "w"))
    return r


def assemble(points):
    import csv
    recs = [json.load(open(os.path.join(C.RUNS, d["name"], "record.json"))) for d in points]
    keys = [k for k in recs[0] if k not in ("error",)]
    for r in recs:
        for k in r:
            if k not in keys and k != "error":
                keys.append(k)
    with open(os.path.join(DATA, "d2_database.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        for r in recs:
            w.writerow({k: (round(v, 6) if isinstance(v, float) else v) for k, v in r.items()})
    ts = {}
    for d in points:
        p = os.path.join(C.RUNS, d["name"], "ts.npz")
        if os.path.isfile(p):
            z = np.load(p)
            for ch in z.files:
                ts[f"{d['name']}__{ch}"] = z[ch]
    np.savez_compressed(os.path.join(DATA, "d2_timeseries.npz"), **ts)
    return recs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--only-assemble", action="store_true")
    ap.add_argument("--reevaluate", action="store_true", help="recompute all records from the kept output files")
    a = ap.parse_args()
    points = design()
    os.makedirs(DATA, exist_ok=True)
    if a.reevaluate:
        with Pool(a.workers) as pool:
            pool.map(reevaluate, points)
    elif not a.only_assemble:
        t0 = time.time()
        with Pool(a.workers) as pool:
            for i, r in enumerate(pool.imap_unordered(run_one, points), 1):
                print(f"{i:3d}/{len(points)} {r['name']:18s} failed={r.get('failed')} "
                      f"{(time.time() - t0) / 60:6.1f} min", flush=True)
    recs = assemble(points)
    print(f"{sum(not r['failed'] for r in recs)} of {len(recs)} cases succeeded")


if __name__ == "__main__":
    main()
