"""Set up and run OpenFAST cases of the IEA 15 MW reference turbine with the ROSCO controller.

The turbine files in model/ are the official IEA-15-240-RWT OpenFAST model (monopile variant). Here the
foundation is taken as rigid at the transition piece (HydroDyn, SubDyn and platform DOFs off), so the
study is about the rotor, drivetrain, tower and controller."""
import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL = os.path.join(ROOT, "model")
TURBINE = "IEA-15-240-RWT-Monopile"
RUNS = os.path.join(ROOT, "runs")
HUB_HEIGHT = 150.0
ROTOR_D = 240.0
OPENFAST = os.environ.get("OPENFAST", shutil.which("openfast") or "openfast")
TURBSIM = os.environ.get("TURBSIM", shutil.which("turbsim") or "turbsim")


def discon_library():
    """ROSCO controller library installed with the rosco Python package."""
    import rosco
    path = os.path.join(os.path.dirname(rosco.__file__), "lib", "libdiscon.so")
    if not os.path.isfile(path):
        raise FileNotFoundError("libdiscon.so not found; install rosco (pip install rosco)")
    return path


def set_param(path, key, value):
    """Replace the value of one parameter line ('value  key  - description') in an OpenFAST input file."""
    txt = open(path).read().split("\n")
    pat = re.compile(r"^\s*(\S+|\"[^\"]*\")\s+" + re.escape(key) + r"(\s|$)")
    for i, line in enumerate(txt):
        if pat.match(line):
            old = line.split()[0] if not line.strip().startswith('"') else re.match(r'\s*("[^"]*")', line).group(1)
            txt[i] = line.replace(old, str(value), 1)
            open(path, "w").write("\n".join(txt))
            return
    raise KeyError(f"{key} not found in {os.path.basename(path)}")


EXTRA_ED_OUTPUTS = ("YawBrTDxp", "YawBrTDyp")     # tower-top displacement, for rendering


def add_outputs(path, channels):
    """Add output channels to the OutList of an OpenFAST module input file."""
    lines = open(path).read().split("\n")
    for i, line in enumerate(lines):
        if "OutList" in line:
            lines.insert(i + 1, '"' + ", ".join(channels) + '"')
            break
    open(path, "w").write("\n".join(lines))


def get_param(path, key):
    for line in open(path):
        parts = line.split()
        if len(parts) > 1 and parts[1] == key:
            return parts[0].strip('"')
    raise KeyError(key)


# operating point of the reference turbine (IEA-15-240-RWT documentation, rotor performance table)
REF_U = np.array([3, 4, 5, 6, 7, 8, 9, 10, 10.59, 11, 12, 14, 16, 18, 20, 22, 25])
REF_PITCH = np.array([3.9, 3.7, 2.9, 1.6, 0.5, 0, 0, 0, 0, 2.7, 5.6, 9.0, 11.8, 14.3, 16.6, 18.8, 21.9])
REF_RPM = np.array([5.0, 5.0, 5.0, 5.0, 5.0, 5.4, 6.1, 6.8, 7.56, 7.56, 7.56, 7.56, 7.56, 7.56, 7.56, 7.56, 7.56])


def initial_state(U):
    return float(np.interp(U, REF_U, REF_PITCH)), float(np.interp(U, REF_U, REF_RPM))


@dataclass
class Case:
    name: str
    U: float                       # hub-height mean wind speed [m/s]
    TI: float = 0.0                # turbulence intensity [-]; 0 = steady wind
    shear: float = 0.12            # power-law exponent
    yaw: float = 0.0               # yaw misalignment [deg] (wind direction relative to the rotor)
    seed: int = 1
    tmax: float = 120.0
    dt_out: float = 0.05
    dt: float = 0.0                # solver time step [s]; 0 = value of the model (0.005 s)
    node_outputs: bool = True      # blade-node output channels (not needed for the database)
    wind_file: str = ""            # existing wind file to reuse: .bts (TurbSim) or .wnd (uniform wind)
    discon: dict = None            # controller variant, keyword arguments of dtwin.controller.apply
    extra: dict = field(default_factory=dict)   # {(file suffix, key): value}

    @property
    def turbulent(self):
        return self.TI > 0


def _turbsim_input(case, path):
    """TurbSim input for a 25 x 25 grid (10.4 m spacing, 0.2 s) covering the rotor, with tower points, Kaimal spectrum, IEC normal turbulence model with
    the given turbulence intensity."""
    T = case.tmax + 30.0
    txt = f"""---------TurbSim v2 (OpenFAST) Input File------------------
Turbulent inflow for the IEA 15 MW turbine (IEC normal turbulence model, Kaimal spectrum).
---------Runtime Options-----------------------------------
False         Echo            - Echo input data to <RootName>.ech (flag)
{case.seed:<13d} RandSeed1       - First random seed  (-2147483648 to 2147483647)
"RanLux"      RandSeed2       - Second random seed (-2147483648 to 2147483647) for intrinsic pRNG, or an alternative pRNG: "RanLux" or "RNSNLW"
False         WrBHHTP         - Output hub-height turbulence parameters in binary form?  (Generates RootName.bin)
False         WrFHHTP         - Output hub-height turbulence parameters in formatted form?  (Generates RootName.dat)
False         WrADHH          - Output hub-height time-series data in AeroDyn form?  (Generates RootName.hh)
True          WrADFF          - Output full-field time-series data in TurbSim/AeroDyn form? (Generates RootName.bts)
False         WrBLFF          - Output full-field time-series data in BLADED/AeroDyn form?  (Generates RootName.wnd)
True          WrADTWR         - Output tower time-series data? (Generates RootName.twr)
False         WrHAWCFF        - Output full-field time-series data in HAWC form?  (Generates RootName-u.bin, RootName-v.bin, RootName-w.bin, RootName.hawc)
False         WrFMTFF         - Output full-field time-series data in formatted (readable) form?  (Generates RootName.u, RootName.v, RootName.w)
False         WrACT           - Output coherent turbulence time steps in AeroDyn form? (Generates RootName.cts)
0             ScaleIEC        - Scale IEC turbulence models to exact target standard deviation? [0=no additional scaling; 1=use hub scale uniformly; 2=use individual scales]

--------Turbine/Model Specifications-----------------------
25            NumGrid_Z       - Vertical grid-point matrix dimension
25            NumGrid_Y       - Horizontal grid-point matrix dimension
0.2           TimeStep        - Time step [seconds]
{T:<13.1f} AnalysisTime    - Length of analysis time series [seconds] (program will add time if necessary)
"ALL"         UsableTime      - Usable length of output time series [seconds] (program will add GridWidth/MeanHHWS seconds unless UsableTime is "ALL")
{HUB_HEIGHT:<13.1f} HubHt           - Hub height [m] (should be > 0.5*GridHeight)
250.0         GridHeight      - Grid height [m]
250.0         GridWidth       - Grid width [m] (should be >= 2*(RotorRadius+ShaftLength))
0             VFlowAng        - Vertical mean flow (uptilt) angle [degrees]
0             HFlowAng        - Horizontal mean flow (skew) angle [degrees]

--------Meteorological Boundary Conditions-------------------
"IECKAI"      TurbModel       - Turbulence model ("IECKAI","IECVKM","GP_LLJ","NWTCUP","SMOOTH","WF_UPW","WF_07D","WF_14D","TIDAL","API","USRINP","TIMESR", or "NONE")
"unused"      UserFile        - Name of the file that contains inputs for user-defined spectra or time series inputs (used only for "USRINP" and "TIMESR" models)
"1-ED3"       IECstandard     - Number of IEC 61400-x standard (x=1,2, or 3 with optional 61400-1 edition number (i.e. "1-Ed2") )
{100 * case.TI:<13.3f} IECturbc        - IEC turbulence characteristic ("A", "B", "C" or the turbulence intensity in percent) ("KHTEST" option with NWTCUP model, not used for other models)
"NTM"         IEC_WindType    - IEC turbulence type ("NTM"=normal, "xETM"=extreme turbulence, "xEWM1"=extreme 1-year wind, "xEWM50"=extreme 50-year wind, where x=wind turbine class 1, 2, or 3)
"default"     ETMc            - IEC Extreme Turbulence Model "c" parameter [m/s]
"PL"          WindProfileType - Velocity profile type ("LOG";"PL"=power law;"JET";"H2L"=Log law for TIDAL model;"API";"USR";"TS";"IEC"=PL on rotor disk, LOG elsewhere; or "default")
"unused"      ProfileFile     - Name of the file that contains input profiles for WindProfileType="USR" and/or TurbModel="USRVKM" [-]
{HUB_HEIGHT:<13.1f} RefHt           - Height of the reference velocity (URef) [m]
{case.U:<13.3f} URef            - Mean (total) velocity at the reference height [m/s] (or "default" for JET velocity profile) [must be 1-hr mean for API model; otherwise is the mean over AnalysisTime seconds]
"default"     ZJetMax         - Jet height [m] (used only for JET velocity profile, valid 70-490 m)
{case.shear:<13.3f} PLExp           - Power law exponent [-] (or "default")
"default"     Z0              - Surface roughness length [m] (or "default")

--------Non-IEC Meteorological Boundary Conditions------------
"default"     Latitude        - Site latitude [degrees] (or "default")
0.05          RICH_NO         - Gradient Richardson number [-]
"default"     UStar           - Friction or shear velocity [m/s] (or "default")
"default"     ZI              - Mixing layer depth [m] (or "default")
"default"     PC_UW           - Hub mean u'w' Reynolds stress [m^2/s^2] (or "default" or "none")
"default"     PC_UV           - Hub mean u'v' Reynolds stress [m^2/s^2] (or "default" or "none")
"default"     PC_VW           - Hub mean v'w' Reynolds stress [m^2/s^2] (or "default" or "none")

--------Spatial Coherence Parameters----------------------------
"default"     SCMod1          - u-component coherence model ("GENERAL", "IEC", "API", "NONE", or "default")
"default"     SCMod2          - v-component coherence model ("GENERAL", "IEC", "NONE", or "default")
"default"     SCMod3          - w-component coherence model ("GENERAL", "IEC", "NONE", or "default")
"default"     InCDec1         - u-component coherence parameters for general or IEC models [-, m^-1] (e.g. "10.0  0.3e-3" in quotes) (or "default")
"default"     InCDec2         - v-component coherence parameters for general or IEC models [-, m^-1] (e.g. "10.0  0.3e-3" in quotes) (or "default")
"default"     InCDec3         - w-component coherence parameters for general or IEC models [-, m^-1] (e.g. "10.0  0.3e-3" in quotes) (or "default")
"default"     CohExp          - Coherence exponent for general model [-] (or "default")

--------Coherent Turbulence Scaling Parameters-------------------
"unused"      CTEventPath     - Name of the path where event data files are located
"random"      CTEventFile     - Type of event files ("LES", "DNS", or "RANDOM")
true          Randomize       - Randomize the disturbance scale and locations? (true/false)
1.0           DistScl         - Disturbance scale [-] (ratio of event dataset height to rotor disk). (Ignored when Randomize = true.)
0.5           CTLy            - Fractional location of tower centerline from right [-] (looking downwind) to left side of the dataset. (Ignored when Randomize = true.)
0.5           CTLz            - Fractional location of hub height from the bottom of the dataset. [-] (Ignored when Randomize = true.)
30.0          CTStartTime     - Minimum start time for coherent structures in RootName.cts [seconds]
"""
    open(path, "w").write(txt)


def prepare(case: Case):
    """Write the input files of one case into runs/<name>/ and return the path of its .fst file."""
    run = os.path.join(RUNS, case.name)
    shutil.rmtree(run, ignore_errors=True)
    tdir = os.path.join(run, TURBINE)
    shutil.copytree(os.path.join(MODEL, TURBINE), tdir)
    if not os.path.exists(os.path.join(run, "IEA-15-240-RWT")):
        os.symlink(os.path.join(MODEL, "IEA-15-240-RWT"), os.path.join(run, "IEA-15-240-RWT"))
    fst = os.path.join(tdir, f"{TURBINE}.fst")
    ed = os.path.join(tdir, f"{TURBINE}_ElastoDyn.dat")
    sd = os.path.join(tdir, f"{TURBINE}_ServoDyn.dat")
    ifw = os.path.join(tdir, "InflowWind.dat")
    shutil.copy(os.path.join(MODEL, "IEA-15-240-RWT", "IEA-15-240-RWT_InflowFile.dat"), ifw)
    # main file: rigid foundation, binary output
    set_param(fst, "TMax", case.tmax)
    set_param(fst, "CompSeaSt", 0)
    set_param(fst, "CompHydro", 0)
    set_param(fst, "CompSub", 0)
    set_param(fst, "InflowFile", '"InflowWind.dat"')
    set_param(fst, "DT_Out", case.dt_out)
    set_param(fst, "OutFileFmt", 2)
    if case.dt:
        set_param(fst, "DT", case.dt)
    # structure: foundation fixed, start near the operating point
    for k in ("PtfmSgDOF", "PtfmSwDOF", "PtfmHvDOF", "PtfmRDOF", "PtfmPDOF", "PtfmYDOF"):
        set_param(ed, k, "False")
    pitch, rpm = initial_state(case.U)
    for b in (1, 2, 3):
        set_param(ed, f"BlPitch({b})", f"{pitch:.3f}")
    set_param(ed, "RotSpeed", f"{rpm:.3f}")
    set_param(ed, "NacYaw", 0.0)
    add_outputs(ed, EXTRA_ED_OUTPUTS)
    if not case.node_outputs:
        set_param(ed, "BldNd_BladesOut", 0)
        set_param(os.path.join(tdir, f"{TURBINE}_AeroDyn15.dat"), "BldNd_BladesOut", 0)
    # controller
    set_param(sd, "DLL_FileName", f'"{discon_library()}"')
    # wind
    set_param(ifw, "PropagationDir", f"{-case.yaw:.3f}")
    if case.wind_file.endswith(".bts"):
        try:                                    # hard link: no copy of the large file
            os.link(case.wind_file, os.path.join(run, "wind.bts"))
        except OSError:
            shutil.copy(case.wind_file, os.path.join(run, "wind.bts"))
        set_param(ifw, "WindType", 3)
        set_param(ifw, "FileName_BTS", '"../wind.bts"')
    elif case.wind_file.endswith(".wnd"):
        shutil.copy(case.wind_file, os.path.join(tdir, "wind.wnd"))
        set_param(ifw, "WindType", 2)
        set_param(ifw, "Filename_Uni", '"wind.wnd"')
        set_param(ifw, "RefHt_Uni", 150.0)
    elif case.turbulent:
        inp = os.path.join(run, "wind.inp")
        _turbsim_input(case, inp)
        r = subprocess.run([TURBSIM, inp], cwd=run, capture_output=True, text=True)
        if r.returncode != 0 or not os.path.isfile(os.path.join(run, "wind.bts")):
            raise RuntimeError("TurbSim failed: " + r.stdout[-800:])
        set_param(ifw, "WindType", 3)
        set_param(ifw, "FileName_BTS", '"../wind.bts"')
    else:
        set_param(ifw, "WindType", 1)
        set_param(ifw, "HWindSpeed", case.U)
        set_param(ifw, "PLexp", case.shear)
    if case.discon is not None:
        from dtwin.controller import apply
        apply(os.path.join(tdir, f"{TURBINE}_DISCON.IN"), **case.discon)
    for (suffix, key), val in case.extra.items():
        set_param(os.path.join(tdir, f"{TURBINE}_{suffix}"), key, val)
    return fst


def run(case: Case, keep_files=False):
    """Prepare and run one case; returns a dict of output channels (numpy arrays)."""
    fst = prepare(case)
    r = subprocess.run([OPENFAST, os.path.basename(fst)], cwd=os.path.dirname(fst), capture_output=True, text=True)
    outb = fst.replace(".fst", ".outb")
    if r.returncode != 0 or not os.path.isfile(outb):
        raise RuntimeError(f"OpenFAST failed for {case.name}:\n" + (r.stdout + r.stderr)[-1500:])
    out = read_output(outb)
    if not keep_files:
        for f in os.listdir(os.path.dirname(fst)):
            if f.endswith((".outb",)):
                continue
        bts = os.path.join(os.path.dirname(os.path.dirname(fst)), "wind.bts")
        if os.path.isfile(bts) or os.path.islink(bts):
            os.remove(bts)
    return out


def read_output(path):
    from openfast_io.FAST_output_reader import FASTOutputFile
    df = FASTOutputFile(path).toDataFrame()
    cols = {}
    for c in df.columns:
        name = c.split("_[")[0].strip()
        cols[name] = df[c].to_numpy()
    return cols
