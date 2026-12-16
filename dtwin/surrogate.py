"""Surrogate models of the twin: map (wind speed, turbulence intensity, shear, yaw) to a power or load quantity.

All models share fit(X, y) / predict(X) -> (mean, std) where std is the predictive standard deviation in the
model's working space; interval(X, z) gives (median, lower, upper) in physical units. Positive outputs (loads,
rotor speed, thrust) are modelled in log space, so their intervals are multiplicative.
"""
import numpy as np

# input ranges of the D2 design, used to scale the inputs to [0, 1]
BOUNDS = np.array([[4.0, 24.0], [0.0, 0.30], [0.0, 0.30], [-20.0, 20.0]])
INPUTS = ["U", "TI", "shear", "yaw"]


def scale(X):
    X = np.atleast_2d(np.asarray(X, dtype=float))
    return (X - BOUNDS[:, 0]) / (BOUNDS[:, 1] - BOUNDS[:, 0])


class _Base:
    """base: optional physics prior, a function of the raw inputs (e.g. the steady power curve of D1 at an
    effective wind speed); the model then learns log(y / base(X)) instead of log(y)."""

    def __init__(self, log=True, base=None, cap=None):
        self.log = log
        self.base = base
        self.cap = cap          # physical upper limit of the output (e.g. rated power), applied to predictions

    def _offset(self, X):
        X = np.atleast_2d(X)
        if self.base is None:
            return np.zeros(len(X))
        return np.log(self.base(X))

    def _fwd(self, y):
        y = np.asarray(y, dtype=float)
        if self.log:
            return np.log(y)
        return y

    def _inv(self, z):
        return np.exp(z) if self.log else z

    def fit(self, X, y):
        z = self._fwd(y) - self._offset(X)
        self.mu_, self.sd_ = z.mean(), z.std() if z.std() > 0 else 1.0
        self._fit(scale(X), (z - self.mu_) / self.sd_)
        return self

    def predict(self, X):
        m, s = self._predict(scale(X))
        return m * self.sd_ + self.mu_ + self._offset(X), s * self.sd_

    def _limit(self, y):
        return y if self.cap is None else np.minimum(y, self.cap)

    def interval(self, X, zq=1.96):
        m, s = self.predict(X)
        return tuple(self._limit(self._inv(a)) for a in (m, m - zq * s, m + zq * s))


class GP(_Base):
    """Gaussian process, anisotropic Matern 5/2 kernel plus a white-noise term for the seed-to-seed scatter."""

    def __init__(self, log=True, base=None, cap=None, restarts=6, seed=0):
        super().__init__(log, base, cap)
        self.restarts, self.seed = restarts, seed

    def _fit(self, X, z):
        from sklearn.gaussian_process import GaussianProcessRegressor
        from sklearn.gaussian_process.kernels import ConstantKernel, Matern, WhiteKernel
        k = (ConstantKernel(1.0, (1e-2, 1e2)) * Matern(length_scale=[0.5] * X.shape[1],
                                                         length_scale_bounds=(1e-2, 1e2), nu=2.5)
             + WhiteKernel(1e-2, (1e-6, 1.0)))
        self.gp_ = GaussianProcessRegressor(k, normalize_y=False, n_restarts_optimizer=self.restarts,
                                            random_state=self.seed).fit(X, z)

    def _predict(self, X):
        m, s = self.gp_.predict(X, return_std=True)
        return m, s

    @property
    def noise_std(self):
        """Learned observation-noise standard deviation in working units (log units for log outputs)."""
        return float(np.sqrt(self.gp_.kernel_.k2.noise_level)) * self.sd_

    @property
    def length_scales(self):
        return np.asarray(self.gp_.kernel_.k1.k2.length_scale, dtype=float)

    def latent(self, X):
        """Mean and covariance of the noise-free latent function (working units)."""
        from scipy.linalg import solve_triangular
        Xs = scale(X)
        k1 = self.gp_.kernel_.k1
        Ks = k1(Xs, self.gp_.X_train_)
        m = Ks @ self.gp_.alpha_
        v = solve_triangular(self.gp_.L_, Ks.T, lower=True)
        C = k1(Xs) - v.T @ v
        return m * self.sd_ + self.mu_ + self._offset(X), C * self.sd_ ** 2

    def sample(self, X, n, seed=0):
        """Joint posterior samples of the noise-free function, physical units, shape (len(X), n)."""
        m, C = self.latent(X)
        rng = np.random.default_rng(seed)
        L = np.linalg.cholesky(C + 1e-10 * np.eye(len(m)) * max(np.trace(C) / len(m), 1e-12))
        Z = m[:, None] + L @ rng.standard_normal((len(m), n))
        return self._limit(self._inv(Z))


class NNEnsemble(_Base):
    """Ensemble of small neural networks on bootstrap resamples; spread of the members plus the out-of-bag
    residual variance gives the predictive standard deviation."""

    def __init__(self, log=True, base=None, cap=None, members=8, hidden=(32, 32), alpha=1e-2, seed=0):
        super().__init__(log, base, cap)
        self.members, self.hidden, self.alpha, self.seed = members, hidden, alpha, seed

    def _fit(self, X, z):
        from sklearn.neural_network import MLPRegressor
        rng = np.random.default_rng(self.seed)
        n = len(z)
        self.nets_, oob = [], [[] for _ in range(n)]
        for k in range(self.members):
            idx = rng.integers(0, n, n)
            net = MLPRegressor(hidden_layer_sizes=self.hidden, activation="tanh", solver="lbfgs", alpha=self.alpha, max_iter=3000,
                               random_state=int(rng.integers(1e9))).fit(X[idx], z[idx])
            self.nets_.append(net)
            out = np.setdiff1d(np.arange(n), idx)
            for i, p in zip(out, net.predict(X[out])):
                oob[i].append(p)
        res = [z[i] - np.mean(p) for i, p in enumerate(oob) if p]
        self.noise_ = float(np.sqrt(np.mean(np.square(res)))) if res else 0.0

    def _predict(self, X):
        P = np.array([net.predict(X) for net in self.nets_])
        return P.mean(0), np.sqrt(P.var(0) + self.noise_ ** 2)


class Poly2(_Base):
    """Quadratic response surface in all four inputs, ridge regularised; residual std as uncertainty."""

    def __init__(self, log=True, base=None, cap=None, alpha=1e-3):
        super().__init__(log, base, cap)
        self.alpha = alpha

    def _fit(self, X, z):
        from sklearn.linear_model import Ridge
        from sklearn.preprocessing import PolynomialFeatures
        self.pf_ = PolynomialFeatures(2)
        F = self.pf_.fit_transform(X)
        self.m_ = Ridge(self.alpha).fit(F, z)
        r = z - self.m_.predict(F)
        self.s_ = float(np.sqrt(np.sum(r ** 2) / max(len(z) - F.shape[1], 1)))

    def _predict(self, X):
        return self.m_.predict(self.pf_.transform(X)), np.full(len(X), self.s_)


class WindBins(_Base):
    """Look-up table over wind speed only (2 m/s bins, linear interpolation), the usual first approximation;
    residual std within the bins as uncertainty."""

    def __init__(self, log=True, base=None, cap=None, width=2.0):
        super().__init__(log, base, cap)
        self.width = width

    def _fit(self, X, z):
        u = X[:, 0] * (BOUNDS[0, 1] - BOUNDS[0, 0]) + BOUNDS[0, 0]
        edges = np.arange(BOUNDS[0, 0], BOUNDS[0, 1] + self.width, self.width)
        c, m = [], []
        for a, b in zip(edges[:-1], edges[1:]):
            sel = (u >= a) & (u < b)
            if sel.any():
                c.append(u[sel].mean())
                m.append(z[sel].mean())
        self.c_, self.m_ = np.array(c), np.array(m)
        r = z - np.interp(u, self.c_, self.m_)
        self.s_ = float(r.std())

    def _predict(self, X):
        u = X[:, 0] * (BOUNDS[0, 1] - BOUNDS[0, 0]) + BOUNDS[0, 0]
        return np.interp(u, self.c_, self.m_), np.full(len(X), self.s_)


def steady_curve(csv_path, column, scale_factor=1.0, yaw_exponent=None):
    """Steady curve of D1 (power or thrust against wind speed) as a prior-mean function of the inputs X.
    With yaw_exponent p the curve is evaluated at the effective wind speed U cos^(p/3)(yaw), so that below rated
    the power falls as cos^p(yaw) (the steady yaw sweep of D2) and above rated the controller makes up for it."""
    d = np.genfromtxt(csv_path, delimiter=",", names=True)
    u, v = d["U"], d[column] * scale_factor

    def f(X):
        X = np.atleast_2d(X)
        U = X[:, 0]
        if yaw_exponent is not None:
            U = U * np.cos(np.radians(X[:, 3])) ** (yaw_exponent / 3.0)
        return np.interp(U, u, v)
    return f
