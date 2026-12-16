"""D4: multi-objective tuning of the ROSCO controller of the IEA 15 MW twin with Optuna.

Parameters (dtwin/controller.py): factors on the pitch PI gains (kp, ki), factor on the corner frequency of the
generator-speed low-pass filter (lpf), constant-power or constant-torque control above rated (const_power).
Each trial runs three simulations with the same wind for every trial (common random numbers): turbulent wind at
13 and 19 m/s (class B, 260 s, statistics after 60 s) and a wind step 8 -> 12 -> 16 m/s.
Objectives (minimised): rotor overspeed above rated and the tower-base fore-aft DEL relative to the baseline.
Constraints: mean power >= 99.5 % of the baseline, pitch travel <= 1.5 x baseline, blade flap DEL <= 1.05 x
baseline. The study is stored in runs/d4_optuna.db, so an interrupted run continues where it stopped.

Usage: python scripts/d4_controller_tuning.py [--trials 48] [--jobs 2]"""
import argparse
import csv
import json
import os
import shutil
import sys

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
from dtwin import cases as C                                # noqa: E402
from dtwin.controller import BASELINE                       # noqa: E402
from dtwin.loads import damage_equivalent_load as DEL       # noqa: E402

RATED_RPM = 7.56
WIND = os.path.join(C.RUNS, "d4_wind")
DATA = os.path.join(ROOT, "results", "data")
T_TRANS = 60.0
TURB = {"T13": dict(U=13.0, seed=4013), "T19": dict(U=19.0, seed=4019)}
T_TURB = 260.0
STEP = [(0, 8), (40, 8), (45, 12), (100, 12), (105, 16), (150, 16)]
SPACE = {"kp": (0.4, 3.0), "ki": (0.4, 3.0), "lpf": (0.5, 2.0)}


def ti_b(U):
    return 0.14 * (0.75 * U + 5.6) / U


def make_wind():
    os.makedirs(WIND, exist_ok=True)
    for name, w in TURB.items():
        dst = os.path.join(WIND, f"{name}.bts")
        if not os.path.isfile(dst):
            c = C.Case(f"d4_windgen_{name}", U=w["U"], TI=ti_b(w["U"]), seed=w["seed"], tmax=T_TURB)
            C.prepare(c)
            shutil.move(os.path.join(C.RUNS, c.name, "wind.bts"), dst)
            shutil.rmtree(os.path.join(C.RUNS, c.name), ignore_errors=True)
    with open(os.path.join(WIND, "STEP.wnd"), "w") as f:
        f.write("! Time Wind Wind Vert. Horiz. Pwr.Law Lin.Vert. Gust\n! (s) Speed Dir Speed Shear Vert.Shr Shear Speed\n")
        for t, u in STEP:
            f.write(f"{t:8.2f} {u:8.3f} 0.0 0.0 0.0 0.12 0.0 0.0\n")


def simulate(tag, params):
    """Run the three tuning simulations for one controller; return their key signals."""
    out = {}
    for name in list(TURB) + ["STEP"]:
        turb = name in TURB
        case = C.Case(f"d4_{tag}_{name}", U=TURB[name]["U"] if turb else 8.0, tmax=T_TURB if turb else STEP[-1][0],
                      dt=0.01, node_outputs=False, discon=params,
                      wind_file=os.path.join(WIND, f"{name}.bts" if turb else "STEP.wnd"))
        o = C.run(case)
        out[name] = {k: o[k] for k in ("Time", "GenPwr", "RotSpeed", "BldPitch1", "TwrBsMyt", "RootMyc1",
                                       "RootMyc2", "RootMyc3", "YawBrTDxp")}
        shutil.rmtree(os.path.join(C.RUNS, case.name), ignore_errors=True)
    return out


def metrics(sim):
    r = {"rpm_max": max(float(s["RotSpeed"].max()) for s in sim.values())}
    r["overspeed_pct"] = 100 * (r["rpm_max"] / RATED_RPM - 1)
    for name in TURB:
        s = sim[name]
        m = s["Time"] >= T_TRANS
        dur = float(s["Time"][m][-1] - s["Time"][m][0])
        r[f"{name}_power"] = float(s["GenPwr"][m].mean() / 1e3)
        r[f"{name}_DEL_twr_fa"] = DEL(s["TwrBsMyt"][m] / 1e3, 4, dur)
        r[f"{name}_DEL_flap"] = float(np.mean([DEL(s[f"RootMyc{b}"][m] / 1e3, 10, dur) for b in (1, 2, 3)]))
        r[f"{name}_pitch_travel"] = float(np.sum(np.abs(np.diff(s["BldPitch1"][m]))) / dur)      # deg/s
        r[f"{name}_rpm_max"] = float(s["RotSpeed"][m].max())
        r[f"{name}_power_std"] = float(s["GenPwr"][m].std() / 1e3)
    st = sim["STEP"]
    r["STEP_rpm_max"] = float(st["RotSpeed"].max())
    r["STEP_power_max"] = float(st["GenPwr"].max() / 1e3)
    late = st["Time"] >= 125.0
    r["STEP_rpm_settle_std"] = float(st["RotSpeed"][late].std())
    return r


def normalise(r, b):
    n = {"overspeed_pct": r["overspeed_pct"]}
    for k in ("DEL_twr_fa", "DEL_flap", "pitch_travel", "power"):
        n[k] = float(np.mean([r[f"{t}_{k}"] / b[f"{t}_{k}"] for t in TURB]))
    return n


def main():
    import optuna
    ap = argparse.ArgumentParser()
    ap.add_argument("--trials", type=int, default=48)
    ap.add_argument("--jobs", type=int, default=2)
    a = ap.parse_args()
    make_wind()
    bfile = os.path.join(C.RUNS, "d4_baseline.json")
    if not os.path.isfile(bfile):
        json.dump(metrics(simulate("baseline", dict(BASELINE))), open(bfile, "w"))
    base = json.load(open(bfile))

    def objective(trial):
        p = {k: trial.suggest_float(k, *v, log=True) for k, v in SPACE.items()}
        p["const_power"] = trial.suggest_categorical("const_power", [0, 1])
        try:
            r = metrics(simulate(f"t{trial.number:03d}", dict(p)))
        except RuntimeError:
            trial.set_user_attr("failed", True)
            trial.set_user_attr("constraints", [1.0, 1.0, 1.0])
            return 50.0, 3.0
        n = normalise(r, base)
        for k, v in {**r, **{f"n_{k}": v for k, v in n.items()}}.items():
            trial.set_user_attr(k, v)
        trial.set_user_attr("failed", False)
        trial.set_user_attr("constraints", [0.995 - n["power"], n["pitch_travel"] - 1.5, n["DEL_flap"] - 1.05])
        return n["overspeed_pct"], n["DEL_twr_fa"]

    sampler = optuna.samplers.TPESampler(multivariate=True, seed=2026, n_startup_trials=12,
                                         constraints_func=lambda t: t.user_attrs["constraints"])
    study = optuna.create_study(study_name="d4", storage=f"sqlite:///{os.path.join(C.RUNS, 'd4_optuna.db')}",
                                directions=["minimize", "minimize"], sampler=sampler, load_if_exists=True)
    if len(study.trials) == 0:
        study.enqueue_trial({"kp": 1.0, "ki": 1.0, "lpf": 1.0, "const_power": 0})     # baseline as trial 0
        study.enqueue_trial({"kp": 1.0, "ki": 1.0, "lpf": 1.0, "const_power": 1})
    done = len([t for t in study.trials if t.state.name == "COMPLETE"])
    if done < a.trials:
        study.optimize(objective, n_trials=a.trials - done, n_jobs=a.jobs)
    rows = []
    for t in study.trials:
        if t.state.name != "COMPLETE":
            continue
        row = {"trial": t.number, **t.params, "obj_overspeed_pct": t.values[0], "obj_DEL_twr_fa_rel": t.values[1],
               "feasible": all(c <= 0 for c in t.user_attrs["constraints"])}
        row.update({k: v for k, v in t.user_attrs.items() if k != "constraints"})
        rows.append(row)
    keys = []
    for r in rows:
        keys += [k for k in r if k not in keys]
    with open(os.path.join(DATA, "d4_trials.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        for r in rows:
            w.writerow({k: (round(v, 6) if isinstance(v, float) else v) for k, v in r.items()})
    json.dump(base, open(os.path.join(DATA, "d4_baseline_tuning_set.json"), "w"), indent=1)
    print(f"{len(rows)} trials written")


if __name__ == "__main__":
    main()
