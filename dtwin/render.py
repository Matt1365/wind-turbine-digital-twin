"""PyVista rendering of the turbine from simulated OpenFAST states. Every frame is posed from output channels:
rotor azimuth, blade pitch, out-of-plane and in-plane tip deflections, tower-top displacement; blades are
coloured by their blade-root flapwise bending moment."""
import subprocess

import numpy as np

from .geometry import Rotor, rotor_world, tower_mesh_points, TOWER_HT, TWR2SHFT, OVERHANG, TILT

FLAP_RANGE = (-20.0, 90.0)     # MN m, colour scale of the blade-root flapwise moment


class TurbineRenderer:
    def __init__(self, size=(960, 720), camera=None, every=2, npts=36, wind_arrows=True, scalar_bar=True):
        import pyvista as pv
        self.pv = pv
        self.size = size
        self.rotor = Rotor(npts=npts, every=every)
        self.camera = camera or [(-470, -430, 250), (-20, 0, 135), (0, 0, 1)]
        self.wind_arrows = wind_arrows
        self.scalar_bar = scalar_bar
        zz, dd, _, _ = tower_mesh_points(30)
        self.tower = (zz, dd)

    def _tower(self, pl, top):
        pv = self.pv
        zz, dd = self.tower
        frac = (zz - zz[0]) / (zz[-1] - zz[0])
        pts = []
        for z, d, f in zip(zz, dd, frac):
            a = np.linspace(0, 2 * np.pi, 33)
            pts.append(np.column_stack([top[0] * f ** 2 + d / 2 * np.cos(a), top[1] * f ** 2 + d / 2 * np.sin(a),
                                        np.full_like(a, z)]))
        P = np.array(pts)
        pl.add_mesh(pv.StructuredGrid(P[..., 0], P[..., 1], P[..., 2]), color="#dfe4ea", smooth_shading=True)
        # monopile/transition piece and sea level disc for context
        pl.add_mesh(pv.Cylinder(center=(0, 0, 5), direction=(0, 0, 1), radius=5.0, height=20), color="#f1c40f")
        pl.add_mesh(pv.Disc(center=(0, 0, 0), inner=0, outer=260, normal=(0, 0, 1), c_res=80), color="#6f9cc4",
                    opacity=0.35)

    def _nacelle(self, pl, top):
        pv = self.pv
        ztop = TOWER_HT + TWR2SHFT
        nac = pv.Box(bounds=(-6, 14, -5.5, 5.5, ztop - 5.5, ztop + 5.5))
        nac.translate((top[0], top[1], 0), inplace=True)
        pl.add_mesh(nac, color="#ecf0f1", smooth_shading=False)
        apex = np.array([OVERHANG * np.cos(TILT) + top[0], top[1], ztop - OVERHANG * np.sin(TILT)])
        sp = pv.Sphere(radius=4.2, center=apex)
        pl.add_mesh(sp, color="#ecf0f1", smooth_shading=True)

    def frame(self, azimuth, pitch, oop, ip, top, flap, wind=None, label=None, wind_dir=0.0):
        """azimuth [deg]; pitch, oop, ip, flap: per blade (deg, m, m, MN m); top: tower-top (x, y) [m];
        wind: hub-height wind speed [m/s] for the inflow arrows; wind_dir: direction of the inflow relative to the
        rotor axis [deg] (yaw misalignment)."""
        pv = self.pv
        pl = pv.Plotter(off_screen=True, window_size=self.size)
        pl.set_background("#eef2f7", top="#c3d3e6")
        self._tower(pl, top)
        self._nacelle(pl, top)
        blades, _ = rotor_world(self.rotor, azimuth, pitch, oop, ip, top)
        for b, P in enumerate(blades):
            g = pv.StructuredGrid(P[..., 0], P[..., 1], P[..., 2])
            g["flap"] = np.full(g.n_points, flap[b])
            pl.add_mesh(g, scalars="flap", cmap="coolwarm", clim=FLAP_RANGE, smooth_shading=True,
                        show_scalar_bar=(b == 0 and self.scalar_bar),
                        scalar_bar_args={"title": "blade-root flap moment [MN m]", "vertical": True,
                                         "position_x": 0.86, "position_y": 0.25, "height": 0.5, "width": 0.05,
                                         "title_font_size": 12, "label_font_size": 11, "color": "#1b2a41"})
        if self.wind_arrows and wind is not None:
            for y in (-100, 0, 100):
                for z in (70, 150, 230):
                    d = np.radians(wind_dir)
                    L = 3.0 * wind
                    start = (-190 - 0.5 * L * (np.cos(d) - 1), y - 0.5 * L * np.sin(d), z)
                    pl.add_mesh(pv.Arrow(start=start, direction=(np.cos(d), np.sin(d), 0), scale=L,
                                         tip_radius=0.08, shaft_radius=0.025), color="#2f7fd4", opacity=0.55)
        if label:
            pl.add_text(label, position="upper_left", font_size=11, color="#1b2a41")
        pl.camera_position = self.camera
        pl.enable_anti_aliasing("ssaa")
        img = pl.screenshot(return_img=True)[:, :, :3]
        pl.close()
        return img


def write_video(frames, out_base, fps, gif_fps=12, gif_width=900):
    import imageio.v2 as imageio
    imageio.mimsave(out_base + ".mp4", frames, fps=fps, codec="libx264", quality=8, macro_block_size=1)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", out_base + ".mp4", "-vf",
                    f"fps={gif_fps},scale={gif_width}:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=160[p];"
                    "[b][p]paletteuse=dither=bayer:bayer_scale=4", out_base + ".gif"], check=True)
