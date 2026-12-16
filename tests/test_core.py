import os
import shutil
import sys
import tempfile

import numpy as np
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from dtwin import cases, reference               # noqa: E402
from dtwin.geometry import Rotor, rotor_world, TIP_RAD, blade_table   # noqa: E402


def test_reference_table_is_consistent():
    r = reference.rotor_performance()
    assert np.all(np.diff(r["U"]) > 0)
    assert abs(r["power_MW"].max() - 15.0) < 0.01
    i = np.argmin(abs(r["U"] - 8))
    # P = 0.5 rho A U^3 Cp (electrical, with drivetrain efficiency)
    p_aero = 0.5 * 1.225 * np.pi * TIP_RAD ** 2 * r["U"][i] ** 3 * r["cp_aero"][i] / 1e6
    assert 0.9 < r["power_MW"][i] / p_aero < 1.0


def test_set_and_get_param_roundtrip():
    src = os.path.join(cases.MODEL, cases.TURBINE, f"{cases.TURBINE}_ElastoDyn.dat")
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "ed.dat")
        shutil.copy(src, p)
        cases.set_param(p, "RotSpeed", 6.5)
        cases.set_param(p, "PtfmSgDOF", "False")
        assert float(cases.get_param(p, "RotSpeed")) == 6.5
        assert cases.get_param(p, "PtfmSgDOF") == "False"
        with pytest.raises(KeyError):
            cases.set_param(p, "NoSuchKey", 1)


def test_initial_state_interpolates_reference():
    pitch, rpm = cases.initial_state(10.59)
    assert pitch == pytest.approx(0.0) and rpm == pytest.approx(7.56)
    pitch, rpm = cases.initial_state(25.0)
    assert pitch > 20 and rpm == pytest.approx(7.56)


def test_blade_geometry_matches_rotor_radius():
    t = blade_table()
    rot = Rotor(npts=20, every=5)
    blades, apex = rotor_world(rot, 0.0, 0.0)
    tip = blades[0][-1].mean(axis=0)
    assert abs(t[-1, 0] + 3.97 - 117.0 - 3.97) < 0.1
    # tip of blade 1 points up at azimuth 0, about one rotor radius above the apex
    assert 110 < tip[2] - apex[2] < 122
    assert abs(np.linalg.norm(blades[1][-1].mean(axis=0) - apex) - np.linalg.norm(tip - apex)) < 0.5


@pytest.mark.skipif(not shutil.which(cases.OPENFAST), reason="OpenFAST not installed")
def test_short_simulation_runs():
    o = cases.run(cases.Case("pytest_U9", 9.0, tmax=10.0, extra={("AeroDyn15.dat", "BldNd_BladesOut"): 0}))
    assert np.isfinite(o["GenPwr"]).all() and o["GenPwr"][-1] > 5000


def test_del_of_sine():
    """A sine of amplitude A at f Hz over T s has f*T cycles of range 2A, so DEL = 2A (f T / T)^(1/m)."""
    import numpy as np
    from dtwin.loads import damage_equivalent_load
    T, f, A, m = 100.0, 0.5, 3.0, 4.0
    t = np.arange(0, T, 0.01)
    y = A * np.sin(2 * np.pi * f * t)
    expected = 2 * A * (f * T / T) ** (1 / m)
    assert abs(damage_equivalent_load(y, m, T) - expected) / expected < 0.02


def test_gp_surrogate_recovers_smooth_function():
    """The GP surrogate reproduces a smooth positive function of the four inputs and its intervals cover it."""
    import numpy as np
    from dtwin.surrogate import GP
    rng = np.random.default_rng(0)
    X = np.column_stack([rng.uniform(4, 24, 60), rng.uniform(0.04, 0.2, 60), rng.uniform(0, 0.3, 60),
                         rng.uniform(-20, 20, 60)])
    f = lambda X: 2 + 0.1 * X[:, 0] ** 1.5 * (1 + 3 * X[:, 1])        # noqa: E731
    gp = GP(restarts=1).fit(X, f(X))
    Xt = X[:10] * 0.98 + 0.02 * X[10:20]
    m, lo, hi = gp.interval(Xt)
    assert np.max(np.abs(m / f(Xt) - 1)) < 0.03
    assert np.mean((f(Xt) >= lo) & (f(Xt) <= hi)) >= 0.9


def test_controller_variant_written_to_discon(tmp_path):
    """A controller variant scales the pitch gains and sets the flags in a copy of DISCON.IN."""
    import shutil
    from dtwin import controller as K
    p = tmp_path / "DISCON.IN"
    shutil.copy(K.DISCON, p)
    K.apply(str(p), kp=2.0, ki=0.5, lpf=1.5, const_power=1)
    assert (abs(K.read_array("PC_GS_KP", str(p)) - 2.0 * K.read_array("PC_GS_KP")) < 1e-9).all()
    assert (abs(K.read_array("PC_GS_KI", str(p)) - 0.5 * K.read_array("PC_GS_KI")) < 1e-9).all()
    assert K.read_array("VS_ConstPower", str(p))[0] == 1
    assert abs(K.read_array("F_LPFCornerFreq", str(p))[0] - 1.5 * K.read_array("F_LPFCornerFreq")[0]) < 1e-6
