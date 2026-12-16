"""D3: independent test set for the surrogate models: 16 new turbulent simulations on a Latin hypercube over the
same input ranges as the D2 database, with new turbulence seeds. Same set-up and evaluation as d2_database.py.

Usage: python scripts/d3_test_set.py [--workers 2]"""
import csv
import json
import os
import sys
from multiprocessing import Pool

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from d2_database import RANGES, TI_CAP, TI_MIN, run_one, ti_ntm   # noqa: E402

N = 16


def design():
    from scipy.stats import qmc
    s = qmc.LatinHypercube(d=4, seed=7).random(N)
    out = []
    for i, (a, b, c, d) in enumerate(s):
        U = RANGES["U"][0] + a * np.diff(RANGES["U"])[0]
        ti_hi = min(ti_ntm(U, 0.16), TI_CAP)
        out.append(dict(name=f"test_{i:03d}", group="test", U=round(float(U), 3),
                        TI=round(float(TI_MIN + b * (ti_hi - TI_MIN)), 4),
                        shear=round(float(RANGES["shear"][0] + c * np.diff(RANGES["shear"])[0]), 4),
                        yaw=round(float(RANGES["yaw"][0] + d * np.diff(RANGES["yaw"])[0]), 2), seed=5000 + i))
    return out


def main():
    workers = int(sys.argv[sys.argv.index("--workers") + 1]) if "--workers" in sys.argv else 2
    pts = design()
    with Pool(workers) as pool:
        for i, r in enumerate(pool.imap_unordered(run_one, pts), 1):
            print(f"{i:3d}/{len(pts)} {r['name']} failed={r.get('failed')}", flush=True)
    recs = [json.load(open(os.path.join(ROOT, "runs", p["name"], "record.json"))) for p in pts]
    keys = [k for k in recs[0] if k != "error"]
    with open(os.path.join(ROOT, "results", "data", "d3_test_set.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        for r in recs:
            w.writerow({k: (round(v, 6) if isinstance(v, float) else v) for k, v in r.items()})


if __name__ == "__main__":
    main()
