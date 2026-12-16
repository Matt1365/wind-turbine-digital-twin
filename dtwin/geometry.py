"""3D geometry of the IEA 15 MW rotor, nacelle and tower from the OpenFAST input files, posed from simulated
states (azimuth, blade pitch, tip deflections, tower-top displacement) for rendering."""
import os

import numpy as np

from .cases import MODEL, TURBINE

BLADE_AD = os.path.join(MODEL, "IEA-15-240-RWT", "IEA-15-240-RWT_AeroDyn15_blade.dat")
AIRFOILS = os.path.join(MODEL, "IEA-15-240-RWT", "Airfoils")
ED = os.path.join(MODEL, TURBINE, f"{TURBINE}_ElastoDyn.dat")
AD = os.path.join(MODEL, TURBINE, f"{TURBINE}_AeroDyn15.dat")


def _ed(key):
    for line in open(ED):
        p = line.split()
        if len(p) > 1 and p[1] == key:
            return float(p[0])
    raise KeyError(key)


HUB_RAD = _ed("HubRad")
TIP_RAD = _ed("TipRad")
PRECONE = np.radians(_ed("PreCone(1)"))
TILT = np.radians(_ed("ShftTilt"))
OVERHANG = _ed("OverHang")
TWR2SHFT = _ed("Twr2Shft")
TOWER_HT = _ed("TowerHt")
TOWER_BASE = _ed("TowerBsHt")


def blade_table():
    rows = []
    with open(BLADE_AD) as f:
        lines = f.readlines()
    n = int(lines[3].split()[0])
    for l in lines[6:6 + n]:
        p = l.split()
        rows.append([float(p[0]), float(p[1]), float(p[2]), float(p[4]), float(p[5]), int(p[6])])
    return np.array(rows)          # span, prebend (crv), sweep, twist, chord, airfoil id


def airfoil_coords(af_id, npts=60):
    path = os.path.join(AIRFOILS, f"IEA-15-240-RWT_AF{af_id - 1:02d}_Coords.txt")
    vals = []
    for l in open(path):
        l = l.strip()
        if not l or l.startswith("!"):
            continue
        try:
            vals.append([float(v) for v in l.split()[:2]])
        except ValueError:
            continue
    ref = np.array(vals[1])            # first line is the count, second the reference point
    xy = np.array(vals[2:])
    idx = np.linspace(0, len(xy) - 1, npts).astype(int)
    return xy[idx] - ref


def tower_table():
    out, on = [], False
    for l in open(AD):
        if "TwrElev" in l:
            on = True
            continue
        if on:
            p = l.split()
            try:
                out.append([float(p[0]), float(p[1])])
            except (ValueError, IndexError):
                if out:
                    break
    return np.array(out)


class Rotor:
    """Blade surface in the blade frame: x along span, y towards the trailing edge (chordwise),
    z out of plane (downwind positive)."""

    def __init__(self, npts=60, every=1):
        t = blade_table()[::every]
        self.span, self.crv, self.swp, self.twist, self.chord, self.af = t.T
        self.npts = npts
        secs = []
        for i in range(len(t)):
            xy = airfoil_coords(int(self.af[i]), npts) * self.chord[i]
            secs.append(xy)
        self.sections = np.array(secs)              # (nsec, npts, 2): chordwise, thickness

    def blade_points(self, pitch_deg, oop_tip=0.0, ip_tip=0.0):
        """Points of one blade in the blade-root frame (x span, y in-plane, z out-of-plane downwind).
        Tip deflections (OpenFAST OoPDefl/IPDefl) are spread with a quadratic shape along the span."""
        th = np.radians(self.twist + pitch_deg)
        L = self.span[-1]
        P = []
        for i, s in enumerate(self.span):
            c, t = self.sections[i, :, 0], self.sections[i, :, 1]
            y = c * np.cos(th[i]) - t * np.sin(th[i])
            z = c * np.sin(th[i]) + t * np.cos(th[i])
            shape = (s / L) ** 2
            P.append(np.column_stack([np.full_like(c, s), y + self.swp[i] + ip_tip * shape,
                                      z - self.crv[i] + oop_tip * shape]))
        return np.array(P)                         # (nsec, npts, 3)


def _rot(axis, a):
    c, s = np.cos(a), np.sin(a)
    if axis == "x":
        return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
    if axis == "y":
        return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def rotor_world(rotor, azimuth_deg, pitch_deg, oop=(0, 0, 0), ip=(0, 0, 0), tower_top=(0.0, 0.0)):
    """World coordinates (x downwind, y lateral, z up) of the three blades.
    azimuth 0 = blade 1 up; rotation clockwise seen from upwind."""
    apex = np.array([OVERHANG * np.cos(TILT) + tower_top[0], tower_top[1],
                     TOWER_HT + TWR2SHFT - OVERHANG * np.sin(TILT)])
    blades = []
    for b in range(3):
        P = rotor.blade_points(pitch_deg[b] if np.ndim(pitch_deg) else pitch_deg, oop[b], ip[b])
        x = P[..., 0] + HUB_RAD
        # blade frame -> hub frame: span along z (up at azimuth 0), out of plane along x (downwind), in-plane along -y
        Ph = np.stack([P[..., 2], -P[..., 1], x], axis=-1)
        Ph = Ph @ _rot("y", PRECONE).T                      # cone: tips move upwind for negative precone
        psi = np.radians(azimuth_deg + 120 * b)
        Ph = Ph @ _rot("x", psi).T                           # rotation about the shaft
        Ph = Ph @ _rot("y", TILT).T                          # shaft tilt (nose up for negative ShftTilt)
        blades.append(Ph + apex)
    return blades, apex


def tower_mesh_points(n=40, tower_top=(0.0, 0.0)):
    t = tower_table()
    z = t[:, 0]
    d = t[:, 1]
    zz = np.linspace(z[0], TOWER_HT, n)
    dd = np.interp(zz, z, d)
    frac = (zz - zz[0]) / (zz[-1] - zz[0])
    dx = tower_top[0] * frac ** 2
    dy = tower_top[1] * frac ** 2
    return zz, dd, dx, dy
