"""D1 animations, rendered from the OpenFAST output of the turbulent runs (results/data/turbulent_runs.npz):
1. 12 m/s turbulent wind, 30 s in real time, with the signals beside the turbine
2. the three operating points (8, 12 and 18 m/s) side by side, 15 s each
Every frame is a simulated state; the data behind each animation is written as CSV next to it."""
import os
import sys

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
from dtwin.render import TurbineRenderer, write_video      # noqa: E402
import matplotlib                                          # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt                            # noqa: E402

DATA = os.path.join(ROOT, "results", "data")
MEDIA = os.path.join(ROOT, "media")
FPS = 20


def load():
    """Full OpenFAST output of the three turbulent runs of d1_physics_twin.py (runs/, not in the repository)."""
    from dtwin.cases import RUNS, read_output
    runs = {}
    for U, seed in ((8, 11), (12, 12), (18, 13)):
        path = os.path.join(RUNS, f"turb_U{U:04.1f}_s{seed}", "IEA-15-240-RWT-Monopile", "IEA-15-240-RWT-Monopile.outb")
        runs[f"U{U}"] = read_output(path)
    return runs


def state(o, i):
    pitch = [o[f"BldPitch{b}"][i] for b in (1, 2, 3)]
    oop = [o[f"TipDxc{b}"][i] for b in (1, 2, 3)]       # out-of-plane tip deflection
    ip = [o[f"TipDyc{b}"][i] for b in (1, 2, 3)]        # in-plane tip deflection
    flap = [o[f"RootMyc{b}"][i] / 1000 for b in (1, 2, 3)]
    top = (o["YawBrTDxp"][i], o["YawBrTDyp"][i]) if "YawBrTDxp" in o else (0.0, 0.0)
    return o["Azimuth"][i], pitch, oop, ip, top, flap


def panel(o, i0, i1, i, size):
    W, H = size
    fig = plt.figure(figsize=(W / 100, H / 100), dpi=100)
    t = o["Time"][i0:i1] - o["Time"][i0]
    ax = [fig.add_axes([0.16, 0.80 - k * 0.19, 0.78, 0.15]) for k in range(5)]
    sl = slice(i0, i + 1)
    tt = o["Time"][sl] - o["Time"][i0]
    series = [("Wind1VelX", 1, "hub wind [m/s]", "#2f7fd4"), ("GenPwr", 1e-3, "power [MW]", "#1f4e89"),
              ("RotSpeed", 1, "rotor [rpm]", "#27ae60"), ("BldPitch1", 1, "pitch [deg]", "#8e44ad")]
    for a, (ch, sc, lab, c) in zip(ax, series):
        full = o[ch][i0:i1] * sc
        a.plot(t, full, color="0.85", lw=1)
        a.plot(tt, o[ch][sl] * sc, color=c, lw=1.5)
        a.set_ylabel(lab, fontsize=8)
        a.set_xlim(0, t[-1])
        a.grid(alpha=0.3)
        a.tick_params(labelsize=7, labelbottom=False)
    for b, c in zip((1, 2, 3), ("#c0392b", "#e67e22", "#7f8c8d")):
        ax[4].plot(t, o[f"RootMyc{b}"][i0:i1] / 1000, color="0.88", lw=0.8)
        ax[4].plot(tt, o[f"RootMyc{b}"][sl] / 1000, color=c, lw=1.2, label=f"blade {b}")
    ax[4].set_ylabel("root flap [MN m]", fontsize=8)
    ax[4].set_xlim(0, t[-1])
    ax[4].grid(alpha=0.3)
    ax[4].tick_params(labelsize=7)
    ax[4].set_xlabel("time [s]", fontsize=8)
    ax[4].legend(fontsize=7, ncol=3, loc="upper right")
    fig.canvas.draw()
    img = np.asarray(fig.canvas.buffer_rgba())[:, :, :3]
    plt.close(fig)
    return img


def save_csv(o, i0, i1, name):
    cols = ["Time", "Wind1VelX", "GenPwr", "RotSpeed", "Azimuth", "BldPitch1", "BldPitch2", "BldPitch3",
            "TipDxc1", "TipDxc2", "TipDxc3", "TipDyc1", "TipDyc2", "TipDyc3", "RootMyc1", "RootMyc2", "RootMyc3",
            "YawBrTDxp", "YawBrTDyp"]
    cols = [c for c in cols if c in o]
    np.savetxt(os.path.join(MEDIA, name + "_data.csv"), np.column_stack([o[c][i0:i1] for c in cols]), delimiter=",",
               header=",".join(cols), comments="", fmt="%.6g")


def hero(runs, t0=100.0, dur=30.0):
    o = runs["U12"]
    dt = o["Time"][1] - o["Time"][0]
    i0 = int(round(t0 / dt))
    i1 = i0 + int(round(dur / dt))
    r = TurbineRenderer(size=(960, 720))
    step = int(round(1 / (FPS * dt)))
    frames = []
    for i in range(i0, i1, step):
        az, pitch, oop, ip, top, flap = state(o, i)
        img = r.frame(az, pitch, oop, ip, top, flap, wind=o["Wind1VelX"][i],
                      label=f"IEA 15 MW, OpenFAST + ROSCO, turbulent wind 12 m/s\n"
                            f"t = {o['Time'][i] - o['Time'][i0]:5.1f} s   power {o['GenPwr'][i] / 1000:5.2f} MW   "
                            f"pitch {pitch[0]:4.1f} deg   tip deflection {oop[0]:4.1f} m")
        frames.append(np.concatenate([img, panel(o, i0, i1, i, (620, 720))], axis=1))
    frames += [frames[-1]] * FPS
    write_video(frames, os.path.join(MEDIA, "d1_turbulent_12ms"), FPS)
    save_csv(o, i0, i1, "d1_turbulent_12ms")


def colour_bar(height, width=110):
    from dtwin.render import FLAP_RANGE
    fig = plt.figure(figsize=(width / 100, height / 100), dpi=100)
    ax = fig.add_axes([0.25, 0.25, 0.22, 0.5])
    import matplotlib as mpl
    cb = mpl.colorbar.ColorbarBase(ax, cmap=mpl.colormaps["coolwarm"],
                                   norm=mpl.colors.Normalize(*FLAP_RANGE))
    cb.ax.tick_params(labelsize=8)
    fig.text(0.5, 0.82, "blade-root\nflap moment\n[MN m]", ha="center", fontsize=8)
    fig.patch.set_facecolor("#e3eaf3")
    fig.canvas.draw()
    img = np.asarray(fig.canvas.buffer_rgba())[:, :, :3]
    plt.close(fig)
    return img


def regions(runs, t0=300.0, dur=15.0):
    r = TurbineRenderer(size=(620, 700), camera=[(-520, -470, 270), (-20, 0, 140), (0, 0, 1)], wind_arrows=True,
                        scalar_bar=False)
    keys = [("U8", "8 m/s: below rated\ntorque control"), ("U12", "12 m/s: above rated\npitch control"),
            ("U18", "18 m/s: far above rated\nblades pitched")]
    dt = runs["U8"]["Time"][1] - runs["U8"]["Time"][0]
    i0 = int(round(t0 / dt))
    i1 = i0 + int(round(dur / dt))
    step = int(round(1 / (FPS * dt)))
    frames = []
    for i in range(i0, i1, step):
        row = []
        for k, lab in keys:
            o = runs[k]
            az, pitch, oop, ip, top, flap = state(o, i)
            row.append(r.frame(az, pitch, oop, ip, top, flap, wind=o["Wind1VelX"][i],
                               label=f"{lab}\npower {o['GenPwr'][i] / 1000:5.2f} MW, pitch {pitch[0]:4.1f} deg\n"
                                     f"tip deflection {oop[0]:4.1f} m"))
        frames.append(np.concatenate(row, axis=1))
    bar = colour_bar(frames[0].shape[0])
    frames = [np.concatenate([f, bar], axis=1) for f in frames]
    frames += [frames[-1]] * FPS
    write_video(frames, os.path.join(MEDIA, "d1_operating_regions"), FPS, gif_width=1100)
    for k, _ in keys:
        save_csv(runs[k], i0, i1, f"d1_operating_regions_{k}")


def main():
    os.makedirs(MEDIA, exist_ok=True)
    runs = load()
    hero(runs)
    regions(runs)


if __name__ == "__main__":
    main()
