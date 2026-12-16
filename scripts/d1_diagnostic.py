"""D1 diagnostic: which modelling choices explain the region-2 power difference to the reference table?
Steady 8 m/s cases with tower influence and wind shear switched off one by one."""
import json
import os
import sys
from multiprocessing import Pool

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
from dtwin.cases import Case, run   # noqa: E402
from dtwin import reference         # noqa: E402

NO = ("AeroDyn15.dat", "BldNd_BladesOut")
VARIANTS = {
    "baseline": {},
    "no tower influence": {("AeroDyn15.dat", "TwrPotent"): 0, ("AeroDyn15.dat", "TwrShadow"): 0},
    "no wind shear": {"shear": 0.0},
    "no tower, no shear": {("AeroDyn15.dat", "TwrPotent"): 0, ("AeroDyn15.dat", "TwrShadow"): 0, "shear": 0.0},
}


def one(item):
    name, var = item
    extra = {NO: 0, **{k: v for k, v in var.items() if k != "shear"}}
    o = run(Case("diag_" + name.replace(" ", "_").replace(",", ""), 8.0, shear=var.get("shear", 0.12), tmax=150.0,
                 extra=extra))
    k = o["Time"] >= 110
    return name, float(o["GenPwr"][k].mean() / 1000), float(o["RtFldFxh"][k].mean() / 1e6)


def main():
    ref = reference.rotor_performance()
    Pref = float(np.interp(8.0, ref["U"], ref["power_MW"]))
    Tref = float(np.interp(8.0, ref["U"], ref["thrust_MN"]))
    with Pool(2) as p:
        res = p.map(one, VARIANTS.items())
    out = {n: {"power_MW": P, "power_diff_pct": 100 * (P / Pref - 1), "thrust_MN": T,
               "thrust_diff_pct": 100 * (T / Tref - 1)} for n, P, T in res}
    json.dump(out, open(os.path.join(ROOT, "results", "data", "d1_diagnostic.json"), "w"), indent=1)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
