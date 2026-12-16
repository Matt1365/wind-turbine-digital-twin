"""Reference steady rotor performance of the IEA 15 MW turbine (IEA Wind Task 37 documentation,
'Rotor Performance' table, computed with WISDEM/CCBlade steady BEM)."""
import os

import numpy as np

from .cases import MODEL

CSV = os.path.join(MODEL, "reference", "IEA-15-240-RWT_rotor_performance.csv")


def rotor_performance():
    d = np.genfromtxt(CSV, delimiter=",", names=True)
    return {"U": d["wind_ms"], "pitch_deg": d["pitch_deg"], "power_MW": d["power_MW"], "cp": d["cp"],
            "cp_aero": d["cp_aero"], "rpm": d["rotor_speed_rpm"], "thrust_MN": d["thrust_MN"], "ct": d["ct"],
            "torque_MNm": d["torque_MNm"]}
