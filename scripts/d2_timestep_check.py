"""D2: check that the solver step of the database (0.01 s) gives the same response as the model's 0.005 s.

Two 120 s simulations at 12 m/s, 17 % turbulence intensity, same turbulence seed; statistics after 30 s.
Usage: python scripts/d2_timestep_check.py"""
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
from dtwin import cases as C            # noqa: E402

CHANNELS = ["GenPwr", "RotSpeed", "BldPitch1", "RootMyc1", "RootMxc1", "TwrBsMyt", "TwrBsMxt", "YawBrMzp"]

def main():
    out = {}
    for dt in (0.005, 0.01):
        case = C.Case(f"dtcheck_{dt}", U=12.0, TI=0.17, seed=77, tmax=120.0, dt=dt, node_outputs=False)
        o = C.run(case)
        m = o["Time"] >= 30.0
        out[dt] = {ch: (float(o[ch][m].mean()), float(o[ch][m].std())) for ch in CHANNELS}
    a, b = out[0.005], out[0.01]
    std_diff = {ch: 100 * abs(b[ch][1] - a[ch][1]) / a[ch][1] for ch in CHANNELS}
    worst = max(std_diff, key=std_diff.get)
    res = {"case": "12 m/s, TI 0.17, 120 s, statistics after 30 s",
           "max_mean_power_diff_pct": 100 * abs(b["GenPwr"][0] - a["GenPwr"][0]) / a["GenPwr"][0],
           "std_diff_pct": std_diff, "max_std_diff_pct": std_diff[worst], "worst_channel": worst,
           "dt_0.005": a, "dt_0.01": b}
    json.dump(res, open(os.path.join(ROOT, "results", "data", "d2_timestep_check.json"), "w"), indent=1)
    print(json.dumps(res, indent=1))

if __name__ == "__main__":
    main()
