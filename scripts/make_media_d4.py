"""D4 animation: baseline and tuned controller side by side in the IEC extreme operating gust at 16 m/s, rendered
from the OpenFAST output of d4_verify.py (runs/d4_verify, kept locally), with rotor speed and pitch of both
controllers below. The plotted signals are written as CSV next to the animation."""
import csv
import os
import sys

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dtwin.render import TurbineRenderer, write_video     # noqa: E402
from make_media_d1 import colour_bar, state               # noqa: E402
import matplotlib                                         # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt                           # noqa: E402

MEDIA = os.path.join(ROOT, "media")
U = 16.0
T0, T1, FPS = 26.0, 52.0, 20
RATED = 7.56


def load(ctrl):
    o = np.load(os.path.join(ROOT, "runs", "d4_verify", f"d4v_{ctrl}_eog_U{U:04.1f}.npz"))
    return {k: o[k].astype(float) for k in o.files}


def strip(ob, ot, t, width, height):
    fig, ax = plt.subplots(1, 2, figsize=(width / 100, height / 100), dpi=100,
                           gridspec_kw={"wspace": 0.22, "left": 0.06, "right": 0.98, "bottom": 0.22, "top": 0.86})
    m = (ob["Time"] >= T0) & (ob["Time"] <= T1)
    for o, col, lab in ((ob, "#7f8c8d", "baseline ROSCO"), (ot, "#e67e22", "tuned")):
        ax[0].plot(o["Time"][m], o["RotSpeed"][m], color=col, lw=2, label=lab)
        ax[1].plot(o["Time"][m], o["BldPitch1"][m], color=col, lw=2)
    ax[0].axhline(1.1 * RATED, color="#c0392b", ls=":", lw=1.2)
    ax[0].text(T0 + 0.3, 1.1 * RATED + 0.03, "110 % of rated", color="#c0392b", fontsize=8)
    ax[0].set_ylabel("rotor speed [rpm]")
    ax[1].set_ylabel("blade pitch [deg]")
    for a in ax:
        a.axvline(t, color="k", lw=1)
        a.set_xlim(T0, T1)
        a.set_xlabel("time [s]")
        a.grid(alpha=0.3)
    ax[0].legend(fontsize=8, loc="lower left")
    fig.patch.set_facecolor("#e3eaf3")
    fig.canvas.draw()
    img = np.asarray(fig.canvas.buffer_rgba())[:, :, :3].copy()
    plt.close(fig)
    return img


def main():
    ob, ot = load("baseline"), load("tuned")
    dt = ob["Time"][1] - ob["Time"][0]
    step = int(round(1 / (FPS * dt)))
    idx = np.arange(int(round(T0 / dt)), int(round(T1 / dt)), step)
    r = TurbineRenderer(size=(560, 600), camera=[(-520, -470, 270), (-20, 0, 140), (0, 0, 1)], wind_arrows=True,
                        scalar_bar=False)
    frames = []
    for i in idx:
        tiles = []
        for o, title in ((ob, "baseline ROSCO"), (ot, "tuned controller")):
            az, pitch, oop, ip, top, flap = state(o, i)
            lab = (f"{title}\nextreme operating gust, 16 m/s, t = {o['Time'][i]:5.1f} s\n"
                   f"wind {o['Wind1VelX'][i]:5.1f} m/s, rotor {o['RotSpeed'][i]:4.2f} rpm "
                   f"({100 * (o['RotSpeed'][i] / RATED - 1):+.0f} %)\npower {o['GenPwr'][i] / 1000:5.2f} MW, "
                   f"pitch {pitch[0]:4.1f} deg")
            tiles.append(r.frame(az, pitch, oop, ip, top, flap, wind=float(o["Wind1VelX"][i]), label=lab))
        row = np.concatenate(tiles, axis=1)
        bar = colour_bar(row.shape[0])
        row = np.concatenate([row, bar], axis=1)
        frames.append(np.concatenate([row, strip(ob, ot, ob["Time"][i], row.shape[1], 260)], axis=0))
    frames += [frames[-1]] * FPS
    write_video(frames, os.path.join(MEDIA, "d4_gust_comparison"), FPS, gif_width=900)
    cols = ["Time", "Wind1VelX", "RotSpeed", "BldPitch1", "GenPwr", "TwrBsMyt"]
    with open(os.path.join(MEDIA, "d4_gust_comparison_data.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["controller"] + cols)
        for name, o in (("baseline", ob), ("tuned", ot)):
            for i in idx:
                w.writerow([name] + [f"{o[c][i]:.5g}" for c in cols])


if __name__ == "__main__":
    main()
