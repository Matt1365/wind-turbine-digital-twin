"""D2: steady-wind yaw sweep at 8 m/s (below rated) to isolate the power loss of a misaligned rotor.

Yaw misalignment -25 to +25 deg in 5 deg steps, steady wind with shear 0.12, 150 s each, average over the last
40 s. Result: results/data/d2_yaw_sweep.csv.
Usage: python scripts/d2_yaw_sweep.py [--workers 2]"""
import csv
import os
import sys
from multiprocessing import Pool

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
from dtwin import cases as C            # noqa: E402

U = 8.0
YAWS = list(range(-25, 26, 5))


def one(yaw):
    case = C.Case(f"yawsweep_U08_y{yaw:+03d}", U=U, yaw=float(yaw), tmax=150.0, dt=0.01, node_outputs=False)
    o = C.run(case)
    m = o["Time"] >= 110.0
    return {"yaw_deg": yaw, "power_MW": float(o["GenPwr"][m].mean() / 1e3),
            "rotor_speed_rpm": float(o["RotSpeed"][m].mean()), "thrust_MN": float(o["RtFldFxh"][m].mean() / 1e6),
            "tower_top_yaw_moment_MNm": float(o["YawBrMzp"][m].mean() / 1e3),
            "flap_moment_range_MNm": float(np.ptp(o["RootMyc1"][m]) / 1e3)}


def main():
    workers = int(sys.argv[sys.argv.index("--workers") + 1]) if "--workers" in sys.argv else 2
    with Pool(workers) as pool:
        rows = pool.map(one, YAWS)
    with open(os.path.join(ROOT, "results", "data", "d2_yaw_sweep.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        for r in rows:
            w.writerow({k: round(v, 5) if isinstance(v, float) else v for k, v in r.items()})
    for r in rows:
        print(r)


if __name__ == "__main__":
    main()
