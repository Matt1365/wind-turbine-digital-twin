"""D2 animation: four contrasting cases of the simulation database side by side, rendered from the OpenFAST output
(runs/, kept locally after d2_database.py). The cases are picked from results/data/d2_database.csv:
the strongest yaw misalignment below rated, the highest turbulence near rated, the strongest shear above rated and
the case with the highest rotor speed. Each panel shows 15 s around the largest blade-root flap moment of its case.
The data behind the animation is written as CSV next to it."""
import csv
import os
import sys

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
from dtwin.cases import RUNS, TURBINE, read_output        # noqa: E402
from dtwin.render import TurbineRenderer, write_video     # noqa: E402
from make_media_d1 import colour_bar, state               # noqa: E402

DATA = os.path.join(ROOT, "results", "data")
MEDIA = os.path.join(ROOT, "media")
FPS = 20
DUR = 15.0


def pick():
    rows = [r for r in csv.DictReader(open(os.path.join(DATA, "d2_database.csv")))
            if r["group"] == "sobol" and r["failed"] == "False"]
    f = {k: np.array([float(r[k]) for r in rows]) for k in ("U", "TI", "shear", "yaw", "rpm_max")}
    chosen, used = [], set()

    def add(idx, title):
        for i in idx:
            if rows[i]["name"] not in used:
                used.add(rows[i]["name"])
                chosen.append((rows[i], title))
                return

    add(np.argsort(-np.abs(f["yaw"]) + 100 * (f["U"] > 10)), "strong yaw misalignment")
    add(np.argsort(-f["TI"] + 100 * (np.abs(f["U"] - 11.5) > 2.5)), "high turbulence near rated")
    add(np.argsort(-f["shear"] + 100 * (f["U"] < 12)), "strong wind shear")
    add(np.argsort(-f["rpm_max"]), "highest rotor speed")
    return chosen


def main():
    chosen = pick()
    r = TurbineRenderer(size=(520, 660), camera=[(-520, -470, 270), (-20, 0, 140), (0, 0, 1)], wind_arrows=True,
                        scalar_bar=False)
    outs = []
    for row, _ in chosen:
        o = read_output(os.path.join(RUNS, row["name"], TURBINE, f"{TURBINE}.outb"))
        dt = o["Time"][1] - o["Time"][0]
        flap = np.max([o[f"RootMyc{b}"] for b in (1, 2, 3)], axis=0)
        m = o["Time"] >= 60.0 + DUR / 2
        m &= o["Time"] <= o["Time"][-1] - DUR / 2
        ic = int(np.argmax(np.where(m, flap, -np.inf)))
        i0 = ic - int(round(DUR / 2 / dt))
        outs.append((o, i0, int(round(DUR / dt)), int(round(1 / (FPS * dt)))))
    frames = []
    n = outs[0][2] // outs[0][3]
    for k in range(n):
        tiles = []
        for (row, title), (o, i0, _, step) in zip(chosen, outs):
            i = i0 + k * step
            az, pitch, oop, ip, top, flap = state(o, i)
            lab = (f"{title}\nU {float(row['U']):.1f} m/s, TI {100 * float(row['TI']):.0f} %, "
                   f"shear {float(row['shear']):.2f}, yaw {float(row['yaw']):+.0f} deg\n"
                   f"power {o['GenPwr'][i] / 1000:5.2f} MW, rotor {o['RotSpeed'][i]:4.2f} rpm\n"
                   f"pitch {pitch[0]:4.1f} deg, tip deflection {oop[0]:4.1f} m")
            tiles.append(r.frame(az, pitch, oop, ip, top, flap, wind=float(np.hypot(o["Wind1VelX"][i],
                                                                                       o["Wind1VelY"][i])),
                                 label=lab, wind_dir=float(row["yaw"])))
        frames.append(np.concatenate(tiles, axis=1))
    bar = colour_bar(frames[0].shape[0])
    frames = [np.concatenate([f, bar], axis=1) for f in frames]
    frames += [frames[-1]] * FPS
    write_video(frames, os.path.join(MEDIA, "d2_database_cases"), FPS, gif_width=1200)
    cols = ["Time", "Wind1VelX", "Wind1VelY", "GenPwr", "RotSpeed", "BldPitch1", "RootMyc1", "RootMyc2",
            "RootMyc3", "TipDxc1"]
    with open(os.path.join(MEDIA, "d2_database_cases_data.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["case", "title"] + cols)
        for (row, title), (o, i0, ln, step) in zip(chosen, outs):
            for i in range(i0, i0 + ln, step):
                w.writerow([row["name"], title] + [f"{o[c][i]:.5g}" for c in cols])
    print([row["name"] for row, _ in chosen])


if __name__ == "__main__":
    main()
