"""Load statistics and damage-equivalent loads (DEL) from simulation time series."""
import numpy as np

# Wöhler exponents: composite blades m = 10, steel tower, nacelle and shaft m = 4
WOHLER = {"blade": 10.0, "steel": 4.0}


def rainflow_ranges(y, k=256):
    import fatpack
    y = np.asarray(y, dtype=float)
    if np.ptp(y) <= 0:
        return np.zeros(0)
    return fatpack.find_rainflow_ranges(y, k=k)


def damage_equivalent_load(y, m, duration, f_eq=1.0, k=256):
    """Short-term DEL: the constant-range load with f_eq cycles per second over `duration` seconds that gives
    the same Miner damage as the rainflow cycles of y (residue counted as full cycles, as in fatpack)."""
    S = rainflow_ranges(y, k)
    if S.size == 0:
        return 0.0
    n_eq = f_eq * duration
    return float((np.sum(S ** m) / n_eq) ** (1.0 / m))


def stats(y):
    y = np.asarray(y, dtype=float)
    return {"mean": float(y.mean()), "std": float(y.std()), "min": float(y.min()), "max": float(y.max())}
