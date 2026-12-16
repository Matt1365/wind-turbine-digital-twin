"""Changes to the ROSCO controller of the IEA 15 MW turbine (DISCON.IN) for tuning studies."""
import os
import re

import numpy as np

from dtwin.cases import MODEL, TURBINE

DISCON = os.path.join(MODEL, TURBINE, f"{TURBINE}_DISCON.IN")


def read_array(key, path=DISCON):
    for line in open(path):
        if re.search(r"!\s*" + re.escape(key) + r"\b", line):
            return np.array([float(v) for v in line.split("!")[0].split()])
    raise KeyError(key)


def set_array(path, key, values):
    """Replace all values in front of '! key' on its line."""
    txt = open(path).read().split("\n")
    for i, line in enumerate(txt):
        if re.search(r"!\s*" + re.escape(key) + r"\b", line):
            vals = "   ".join(f"{v:.6e}" if v != int(v) or abs(v) > 1e6 else str(int(v)) for v in values)
            txt[i] = f"{vals:<19s} ! " + line.split("!", 1)[1].strip()
            open(path, "w").write("\n".join(txt))
            return
    raise KeyError(key)


BASELINE = dict(kp=1.0, ki=1.0, lpf=1.0, const_power=0, fa_ki=0.0)


def apply(path, kp=1.0, ki=1.0, lpf=1.0, const_power=0, fa_ki=0.0, logging=0):
    """Write a controller variant into the DISCON.IN at path:
    kp, ki       factors on the gain-scheduled pitch PI gains (PC_GS_KP, PC_GS_KI)
    fa_ki        gain of the fore-aft tower damper (TD_Mode 1, nacelle acceleration fed back to pitch) [rad s/m];
                 negative values damp with the sign convention of this ROSCO version, 0 = off
    lpf          factor on the corner frequency of the low-pass filter on the generator speed (F_LPFCornerFreq)
    const_power  1 = constant-power torque control above rated, 0 = constant torque (baseline)"""
    def set_param(p, k, v):
        set_array(p, k, [float(v)])
    set_array(path, "PC_GS_KP", kp * read_array("PC_GS_KP"))
    set_array(path, "PC_GS_KI", ki * read_array("PC_GS_KI"))
    set_param(path, "VS_ConstPower", int(const_power))
    set_param(path, "F_LPFCornerFreq", lpf * read_array("F_LPFCornerFreq")[0])
    set_param(path, "LoggingLevel", int(logging))
    if fa_ki != 0:
        set_param(path, "TD_Mode", 1)
        set_param(path, "FA_KI", fa_ki)
        set_param(path, "FA_HPFCornerFreq", 0.1)            # remove drift of the integrated acceleration
        set_param(path, "FA_IntSat", 0.08727)               # at most 5 deg of pitch from the damper
    else:
        set_param(path, "TD_Mode", 0)
