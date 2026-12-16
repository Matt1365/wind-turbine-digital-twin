"""D3 animation: the GP surrogate of the blade-root flap DEL as a surface over wind speed and turbulence intensity,
while the shear exponent sweeps from 0 to 0.30 and back and the view turns. Translucent surfaces: 95 % bounds.
Points: database cases with a shear exponent within 0.04 of the current value. The surface values of every
frame are written as CSV next to the animation."""
import csv
import os
import sys

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dtwin.render import write_video          # noqa: E402
from d3_surrogates import make, read, X_of    # noqa: E402
import matplotlib                             # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt               # noqa: E402

MEDIA = os.path.join(ROOT, "media")
OUT = "DEL_flap"
FPS = 15
N = 150


def main():
    D2 = read("d2_database.csv")
    D = {k: v[D2["group"] == "sobol"] for k, v in D2.items()}
    gp = make("GP", OUT).fit(X_of(D), D[OUT])
    U = np.linspace(4, 24, 41)
    TI = np.linspace(0.04, 0.25, 29)
    UU, TT = np.meshgrid(U, TI)
    valid = TT <= np.minimum(0.16 * (0.75 * UU + 5.6) / UU, 0.25) + 1e-9
    shear = 0.15 - 0.15 * np.cos(np.linspace(0, 2 * np.pi, N))
    azim = np.linspace(-60, 300, N)
    frames, rows = [], []
    fig = plt.figure(figsize=(9.6, 6.4), dpi=100)
    for k in range(N):
        X = np.column_stack([UU.ravel(), TT.ravel(), np.full(UU.size, shear[k]), np.zeros(UU.size)])
        m, lo, hi = (a.reshape(UU.shape) for a in gp.interval(X))
        for a in (m, lo, hi):
            a[~valid] = np.nan
        fig.clf()
        ax = fig.add_axes([-0.04, 0.0, 1.08, 0.95], projection="3d")
        ax.set_box_aspect((1.25, 1, 0.8), zoom=0.98)
        ax.plot_surface(UU, TT * 100, m, cmap="viridis", vmin=0, vmax=55, linewidth=0, antialiased=True,
                        alpha=0.95)
        ax.plot_surface(UU, TT * 100, hi, color="#c0392b", alpha=0.12, linewidth=0)
        ax.plot_surface(UU, TT * 100, lo, color="#1f4e89", alpha=0.12, linewidth=0)
        sel = np.abs(D["shear"] - shear[k]) < 0.04
        ax.scatter(D["U"][sel], D["TI"][sel] * 100, D[OUT][sel], color="k", s=18, depthshade=False)
        ax.set_xlim(4, 24)
        ax.set_ylim(4, 25)
        ax.set_zlim(0, 60)
        ax.set_xlabel("wind speed [m/s]")
        ax.set_ylabel("turbulence intensity [%]")
        ax.set_zlabel("DEL blade-root flap [MN m]")
        ax.view_init(elev=24, azim=azim[k])
        fig.suptitle(f"Gaussian-process surrogate of the blade-root flap DEL (no yaw)\n"
                     f"shear exponent {shear[k]:.2f};   surfaces: median and 95 % bounds; "
                     f"points: simulations with shear {shear[k] - 0.04:.2f}–{shear[k] + 0.04:.2f}", fontsize=10, y=0.97)
        fig.canvas.draw()
        frames.append(np.asarray(fig.canvas.buffer_rgba())[:, :, :3].copy())
        if k % 5 == 0:
            for i in range(UU.shape[0]):
                for j in range(UU.shape[1]):
                    if valid[i, j]:
                        rows.append([k, round(shear[k], 4), U[j], round(TI[i], 4), round(m[i, j], 4),
                                     round(lo[i, j], 4), round(hi[i, j], 4)])
    plt.close(fig)
    write_video(frames, os.path.join(MEDIA, "d3_surrogate_surface"), FPS, gif_width=760)
    with open(os.path.join(MEDIA, "d3_surrogate_surface_data.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["frame", "shear", "U_ms", "TI", "DEL_flap_median_MNm", "DEL_flap_lo95_MNm", "DEL_flap_hi95_MNm"])
        w.writerows(rows)


if __name__ == "__main__":
    main()
