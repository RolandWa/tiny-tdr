"""pdn_cap_design.py - v2: Z_target at 2 % ripple, capacitor design with 1.2x margin, time-domain ripple check (Tiny TDR).

Purpose : (1) Z_target(f) per rail/band for a 2 % ripple budget with the U3 110 mA / 0.15 ns spike taken as REAL, a Wi-Fi TX design
          case (802.11b worst, 802.11n/g typical) on +3V3 and on the VBAT/BAT path (battery-only operation in the EMC chamber);
          (2) greedy selection of capacitors to ADD (value, package, pin) so that |Z(f)| <= Z_target/MARGIN in every band, using the
          SIwave bare-board Z-matrix (v8 10 kHz..1 MHz + v9 1 MHz..20 GHz, 17 ports) with lumped parts attached in Python (no new solve);
          (3) time-domain ripple = IFFT(I(f) * Z(f)) with the ngspice supply-current waveforms of pdn_supply_current.py, plus an ngspice
          lumped Wi-Fi burst check (netlists\\tiny_tdr_v2_wifi_*.cir, run by --case).
Usage   : cd D:\\Ansys_proj\\Tiny_TDR_RF\\spice_pdn
          python -B scripts\\pdn_cap_design.py [--noiso]   (v3 = --noiso, writes results_v3; default v2 with R20 isolation; needs results\\i_supply_tranA/B.npz from pdn_supply_current.py --all)
          python -B scripts\\pdn_cap_design.py --case wifiVBAT|wifi3V3  (one ngspice case; internal, run by the default mode)
Env     : Python 3.12, numpy, scipy-free; scikit-rf 2.3 (Touchstone S2P capacitor models of Murata/KEMET from C:\\Users\\RWache\\Downloads);
          ngspice via scripts\\ngspice_dll.py (KiCad ngspice.dll). Imports D:\\Ansys_proj\\Tiny_TDR_RF\\siwave\\scripts\\pdn_postprocess.py (read only).
Outputs : results_v2\\ (design_summary.json, bom_v2.csv, band_check_v2.csv, vripple_v2.csv, z_v2_<probe>.csv, plots), netlists\\*_v2_*.cir.
Params  : constants below (budget 2 %, margin 1.2, bands, capacitor library, battery model, module-capacitor option).
Example : python -B scripts\\pdn_cap_design.py   (about 1-3 min; exit 0)
Status  : synthetic only. Capacitor ESR/ESL are typical [?] except the two fitted to vendor S2P files; battery model [?]. 2026-12-31.
State   : writes only below spice_pdn\\; reads siwave\\ results; no deletion; no SIwave solve, no HPC.
Algorithms: nodal termination Y_tot = inv(Z_board) + sum(Y_elem) (SIwave 17-port Z from S, z0 = 1 ohm), Z_k = inv(Y_tot)_kk; isolation resistor
          by adding one extra node; greedy coordinate search minimising max_band max_f |Z|/(Z_target/margin); Murata/KEMET S2P -> series impedance
          (Murata 'series mode': Z = 2 z0 (1-S21)/S21; KEMET 'shunt': Z = z0 S21/(2(1-S21))) with DC-bias derating of the capacitive part.
"""
import argparse, csv, importlib.util, json, os, subprocess, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
RES1 = os.path.join(ROOT, "results"); NOISO = "--noiso" in sys.argv   # v3: no R20 isolation; U2 and U3 share VCC_DRV (user decision)
RES = os.path.join(ROOT, "results_v3" if NOISO else "results_v2"); NET = os.path.join(ROOT, "netlists")
SIWAVE = r"D:\Ansys_proj\Tiny_TDR_RF\siwave"
DL = r"C:\Users\RWache\Downloads"

# ---------------------------------------------------------------- budgets and design cases (value | unit | origin)
RIPPLE = 0.02        # - | AC ripple budget = 2 % of the rail voltage | user decision 2026-12-31
PRICE = 5e-4 if NOISO else 2e-3   # cost per added part in the greedy objective | engineering choice
MARGIN = 1.2         # - | design margin: |Z| <= Z_target/1.2 and ripple <= budget/1.2 | user decision 2026-12-31
V_RAIL = {"VCC_DRV": 3.3, "+3V3": 3.3, "VBAT": 3.7}   # V | nominal rail voltages (SY58600U DS p.3; ESP32-C3 Table 5-2; LiPo nominal [?])
I_WIFI_B = 335e-3    # A | 802.11b 1 Mbps @21 dBm TX peak | ESP32-C3 DS v2.5 Table 5-7 p.57 [V]
I_WIFI_N = 276e-3    # A | 802.11n HT20 MCS7 @18.5 dBm TX peak (typical case) | same table [V]
I_WIFI_G = 285e-3    # A | 802.11g 54 Mbps @19 dBm | same table [V]
I_BASE = 17e-3       # A | modem-sleep CPU 80 MHz before the burst | Table 5-8 p.58 [V]
T_RISE_WIFI = 100e-9  # s | burst current edge | ASSUMED [?]
F_KNEE_WIFI = 0.35 / T_RISE_WIFI   # Hz = 3.5 MHz
DI_DIG = 20e-3; F_KNEE_DIG = 350e6   # A, Hz | digital switching ΔI at the XIAO pin and its knee | ASSUMED [?]
DI_STEP = 65e-3      # A | SY58600U ICC max, Q1 enable step | DS p.3 [V]
DI_U2 = 16e-3        # A | U2 edge swing (I_TAIL, full imbalance) | IBIS-derived [?]
DI_U3_SPIKE = 110e-3 # A | U3 spike from TI model (treated as REAL by user decision)
DI_VCC = 126e-3      # A | U2 + U3 worst-case alignment (v1 summary.json dI_total_mA)
F_KNEE_U3 = 0.35 / 0.15e-9   # Hz = 2.33 GHz  (spike width 0.15 ns)
F_KNEE_U2 = 0.35 / 40e-12    # Hz = 8.75 GHz  (40 ps 20-80 %, DS p.4)
F_LDO = 1e6          # Hz | upper frequency of the VBAT band (LDO + module capacitors shield above) | ASSUMED [?]
F_LO = 1e4           # Hz | lowest frequency of the SIwave v8 sweep
BATTERY = {"r": 0.15, "l": 100e-9}   # LiPo 1S 500-1000 mAh ESR 0.1-0.2 ohm [?]; JST-PH leads 100 nH [?] (J1 = JST PH 2-pin, schematic [V]); SIwave v9 used 0.2 ohm
MODULE_CAPS = False  # True = add the XIAO module capacitors (Seeed v1.2 schematic [O]); False = conservative design (not counted)

I_U3_PLATEAU = 14e-3  # A | U3 output-high plateau current into R5+C3+50 ohm (3.3 V/237 ohm), v1 tranA [O]
def bands(iso=False):
    """(probe, label, f_lo, f_hi, dI, rail) rows. Z_target = RIPPLE*V/dI. iso=True: U3 supply is isolated by R_ISO, so the U3 spike
    is only seen at the U3 pin node and U2 sees only its own 16 mA edges."""
    u2sw = (DI_U2 if iso else DI_VCC)
    u3lo = (I_U3_PLATEAU if iso else DI_STEP)
    u3hi = (DI_U3_SPIKE if iso else DI_VCC)
    return [("U2_VCC", "enable step 65 mA", F_LO, 1e6, DI_STEP, "VCC_DRV"),
            ("U2_VCC", "U2 switching" + ("" if iso else " + U3 spike"), 1e6, F_KNEE_U3, u2sw, "VCC_DRV"),
            ("U2_VCC", "U2 edges 16 mA", F_KNEE_U3, F_KNEE_U2, DI_U2, "VCC_DRV"),
            ("U3_VCC", "low-frequency (" + ("plateau 14 mA" if iso else "enable step 65 mA") + ")", F_LO, 1e6, u3lo, "VCC_DRV"),
            ("U3_VCC", "U3 spike " + ("110 mA" if iso else "110 mA + U2 16 mA"), 1e6, F_KNEE_U3, u3hi, "VCC_DRV"),
            ("U1_3V3", "Wi-Fi 802.11b burst 318 mA", F_LO, F_KNEE_WIFI, I_WIFI_B - I_BASE, "+3V3"),
            ("U1_3V3", "digital 20 mA", F_KNEE_WIFI, F_KNEE_DIG, DI_DIG, "+3V3"),
            ("U1_VBAT", "Wi-Fi 802.11b burst via BAT 318 mA", F_LO, F_LDO, I_WIFI_B - I_BASE, "VBAT")]

# ---------------------------------------------------------------- capacitor library: name -> (kind, params, description)
LIB = {
    "22u_0805_X5R": ("rlc", (9e-6, 0.005, 1.0e-9), "22 uF 0805 X5R 6.3 V, 9 uF after DC-bias [?]"),
    "10u_0603_X5R": ("rlc", (5e-6, 0.010, 0.8e-9), "10 uF 0603 X5R 6.3 V, 5 uF after DC-bias (same as SIwave C2/C9 model) [?]"),
    "4u7_0603_X5R": ("rlc", (2.4e-6, 0.010, 0.7e-9), "4.7 uF 0603 X5R, 2.4 uF after DC-bias [?]"),
    "2u2_0201_MUR": ("s2p", ("GRM033R61A225ME47_DC0V_25degC_series.s2p", "series", 0.5), "Murata GRM033R61A225ME47 2.2 uF 0201 X5R 10 V, S2P measured (DC 0 V), C derated x0.5 at 3.3 V [?]"),
    "1u_0603_KEM": ("s2p", ("C0603C105K8RACAUTO.s2p", "shunt", 0.8), "KEMET C0603C105K8RACAUTO 1 uF 0603 X7R 10 V, S2P (DC 0 V), C derated x0.8 [?]"),
    "1u_0402_X5R": ("rlc", (0.6e-6, 0.015, 0.5e-9), "1 uF 0402 X5R, 0.6 uF after DC-bias [?]"),
    "100n_0402_X7R": ("rlc", (100e-9, 0.020, 0.5e-9), "100 nF 0402 X7R (SIwave C6/C10 model) [?]"),
    "10n_0402_X7R": ("rlc", (10e-9, 0.050, 0.5e-9), "10 nF 0402 X7R (SIwave C7 model) [?]"),
    "1n_0402_C0G": ("rlc", (1e-9, 0.040, 0.45e-9), "1 nF 0402 C0G [?]"),
    "100p_0201_C0G": ("rlc", (100e-12, 0.10, 0.35e-9), "100 pF 0201 C0G (SIwave drv_add_100pF model) [?]"),
    "100n_0201_X5R": ("rlc", (70e-9, 0.030, 0.25e-9), "100 nF 0201 X5R, 70 nF after DC-bias, ESL like the measured Murata 0201 [?]"),
    "10n_0201_C0G": ("rlc", (10e-9, 0.08, 0.25e-9), "10 nF 0201 C0G/X7R [?]"),
    "1n_0201_C0G": ("rlc", (1e-9, 0.15, 0.25e-9), "1 nF 0201 C0G [?]"),
    "10p_0201_C0G": ("rlc", (10e-12, 0.20, 0.30e-9), "10 pF 0201 C0G [?]"),
}
SITES = {"VBAT": ("U1_VBAT", "J1_VBAT"), "+3V3": ("U1_3V3", "C9_3V3"), "VCC_DRV": ("U2_VCC", "U3_VCC")}
MAX_PER_SITE_MODEL = 8 if NOISO else 3   # parts of one value at one pin | pad/space limit, engineering choice [?]
MAX_PARTS_PER_RAIL = 24 if NOISO else 10  # greedy stop | engineering choice
R_ISO = 10.0             # ohm | U3 supply isolation resistor (0402) | user suggestion ~10 ohm; DC drop 10 ohm x 7.8 mA (20 MHz) = 78 mV [O from v1 mean U3 current]

def load_pp():
    sp = importlib.util.spec_from_file_location("pdn_postprocess", os.path.join(SIWAVE, "scripts", "pdn_postprocess.py"))
    m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m); return m

def board(pp):
    """Merged Z-matrix: v8 for f < 1 MHz, v9 for f >= 1 MHz (same 17 ports)."""
    f8, S8, z0, n8 = pp.read_ts(os.path.join(SIWAVE, "edb", "tiny_tdr_pdn_ports_v8.s17p"))
    f9, S9, z09, n9 = pp.read_ts(os.path.join(SIWAVE, "edb", "tiny_tdr_pdn_ports_v9.s17p"))
    assert n8 == n9 and z0 == z09
    Z8, Z9 = pp.s2z(S8, z0), pp.s2z(S9, z0)
    m = f8 < f9[0]
    return np.r_[f8[m], f9], np.concatenate([Z8[m], Z9]), n9

def cap_z(name, f):
    """Complex series impedance of library part over f (array)."""
    kind, p, _ = LIB[name]
    w = 2 * np.pi * f
    if kind == "rlc":
        c, esr, esl = p; return esr + 1j * w * esl + 1 / (1j * w * c)
    import skrf as rf
    fn, mode, k = p
    n = rf.Network(os.path.join(DL, fn)); s21 = n.s[:, 1, 0]
    z = 50 * s21 / (2 * (1 - s21)) if mode == "shunt" else 100 * (1 - s21) / s21
    # DC-bias derating: replace the capacitive reactance of the low-frequency capacitance C0 by that of k*C0
    c0 = 1 / (-np.imag(z[np.argmin(abs(n.f - 1e3))]) * 2 * np.pi * 1e3)
    zi = lambda ff: np.interp(ff, n.f, z.real) + 1j * np.interp(ff, n.f, z.imag)
    ff = np.clip(f, n.f[0], n.f[-1]); zz = zi(ff)
    zz = zz - 1 / (1j * w * c0) + 1 / (1j * w * k * c0)
    # above the file range (6 / 9.5 GHz) extrapolate the series inductive part
    hi = f > n.f[-1]
    if hi.any():
        zz[hi] = zz[~hi][-1].real + 1j * w[hi] * (zz[~hi][-1].imag / w[~hi][-1])
    return zz

class Net:
    def __init__(self, pp, f, Zb, names, bat=None):
        self.pp, self.f, self.names = pp, f, names; self.idx = {n: i for i, n in enumerate(names)}
        pp.BAT = dict(bat or BATTERY)   # battery source model used by pp.terminate
        self.Y0 = pp.terminate(f, Zb, names, [])            # SIwave baseline: C2,C9,C6,C7,C10,C5,FB1,Q1,VRM,battery
        self.w = 2 * np.pi * f
        self.cz = {n: cap_z(n, f) for n in LIB}
        if MODULE_CAPS:
            for pn, c in (("U1_3V3", [1.0e-6] * 3 + [1e-6 * 0.7] * 2 + [100e-9] * 4), ("U1_VBAT", [1.0e-6])):
                for cc in c:
                    self.Y0[:, self.idx[pn], self.idx[pn]] += 1 / (0.02 + 1j * self.w * 0.6e-9 + 1 / (1j * self.w * cc))
    def probes(self, parts, iso=False, probes=("U2_VCC", "U3_VCC", "U1_3V3", "U1_VBAT")):
        """parts = {(port, model): count}; iso=True puts R_ISO between plane node U3_VCC and the chip pin node; parts at 'U3_ISO' are at the chip pin."""
        n = len(self.names); Y = self.Y0.copy()
        if iso:
            Y = np.pad(Y, ((0, 0), (0, 1), (0, 1)))
            a, k = self.idx["U3_VCC"], n; g = 1 / R_ISO
            Y[:, a, a] += g; Y[:, k, k] += g; Y[:, a, k] -= g; Y[:, k, a] -= g
        for (port, m), c in parts.items():
            i = n if port == "U3_ISO" else self.idx[port]
            Y[:, i, i] += c / self.cz[m]
        Zi = np.linalg.inv(Y); out = {}
        for p in probes:
            out[p] = Zi[:, n if (iso and p == "U3_VCC") else self.idx[p], n if (iso and p == "U3_VCC") else self.idx[p]]
        # transfer impedance between the U2 pin and the U3 pin node (voltage at U2 per ampere drawn at U3); reciprocal network
        out["X_U2_U3"] = Zi[:, self.idx["U2_VCC"], n if iso else self.idx["U3_VCC"]]
        return out

def ztarget(row, rail=None):
    p, lab, lo, hi, dI, r = row
    return RIPPLE * V_RAIL[r] / dI

def worst_ratio(f, z, rows, probe_set):
    """Cost = sum over bands of mean over frequency points of max(0, log10(|Z| / (Z_target/MARGIN))): 0 means every band passes with margin;
    log scale so that the unreachable GHz points do not hide the improvement of the mid-frequency bands. Returns (cost, worst ratio)."""
    cost = 0.0; worst = 0.0
    for r in rows:
        if r[0] not in probe_set: continue
        m = (f >= r[2]) & (f <= r[3]); ratio = np.abs(z[r[0]][m]) / (ztarget(r) / MARGIN)
        cost += float(np.mean(np.maximum(0, np.log10(ratio)))); worst = max(worst, float(ratio.max()))
    return cost + 1e-4 * 0, worst

def greedy(net, rows, rail, parts, iso=False):
    sites = list(SITES[rail]) + (["U3_ISO"] if iso and rail == "VCC_DRV" else [])
    pset = {"VBAT": {"U1_VBAT"}, "+3V3": {"U1_3V3"}, "VCC_DRV": {"U2_VCC", "U3_VCC"}}[rail]
    parts = dict(parts); hist = []
    cur, curw = worst_ratio(net.f, net.probes(parts, iso), rows, pset)
    for step in range(MAX_PARTS_PER_RAIL):
        best = None
        for s in sites:
            for m in LIB:
                if parts.get((s, m), 0) >= MAX_PER_SITE_MODEL: continue
                if s == "U3_ISO" and False: continue
                t = dict(parts); t[(s, m)] = t.get((s, m), 0) + 1
                r, rw = worst_ratio(net.f, net.probes(t, iso), rows, pset); r += PRICE  # small price per added part
                if best is None or r < best[0]: best = (r, s, m, t, rw)
        if best is None or best[0] >= cur - 2e-4: break
        cur, parts, curw = best[0] - PRICE, best[3], best[4]; hist.append((best[1], best[2], round(cur, 4), round(curw, 3)))
        if cur <= 1e-4: break
    return parts, curw, hist

# ---------------------------------------------------------------- time-domain ripple
DT = 2e-12
def ripple_spec(t, parts, f):
    """parts = [(i(t) [A], Z(f) complex over f, fc [Hz] or None)]; v(t) = IFFT(sum_k I_k(f) Z_k(f)); returns peak |v| [V].
    fc = first-order low-pass on that current (sensitivity: IBIS-limited U3 edge)."""
    tu = np.arange(t[0], t[-1], DT); n = len(tu); fr = np.fft.rfftfreq(n, DT); V = 0
    lf = np.log10(np.maximum(fr, f[0]))
    for i, zz, fc in parts:
        iu = np.interp(tu, t, i); I = np.fft.rfft(iu - np.mean(iu[:50]))
        if fc: I = I / (1 + 1j * fr / fc)
        Zi = np.interp(lf, np.log10(f), zz.real) + 1j * np.interp(lf, np.log10(f), zz.imag)
        V = V + I * np.where(fr > f[-1], zz[-1], Zi)
    return float(np.max(np.abs(np.fft.irfft(V, n))))

def ripple_wifi(f, zz, di, fc=None, tr=T_RISE_WIFI, width=300e-6, dt=10e-9):
    """Peak |v| for a Wi-Fi TX burst current step di (A): trapezoid rise tr, flat width, fall tr; Z held at |Z|(10 kHz) below 10 kHz."""
    n = 2 ** 16; t = np.arange(n) * dt
    i = np.interp(t, [0, 20e-6, 20e-6 + tr, 20e-6 + tr + width, 20e-6 + 2 * tr + width, t[-1]], [0, 0, di, di, 0, 0])
    I = np.fft.rfft(i); fr = np.fft.rfftfreq(n, dt)
    if fc: I = I / (1 + 1j * fr / fc)
    lf = np.log10(np.maximum(fr, f[0]))
    Zi = np.interp(lf, np.log10(f), zz.real) + 1j * np.interp(lf, np.log10(f), zz.imag)
    Zi = np.where(fr > f[-1], zz[-1], Zi)
    v = np.fft.irfft(I * Zi, n)
    # steady-state IR part (rail regulation) is part of the burst response; report the peak of the AC-coupled response (> 10 kHz content)
    return float(np.max(np.abs(v)))

# ---------------------------------------------------------------- ngspice lumped Wi-Fi checks
def ng_wifi(case, parts_rail):
    sys.path.insert(0, HERE); from ngspice_dll import run_netlist
    L = ["* v2 Wi-Fi burst, lumped rail " + case]
    def rlc(name, node, m):
        kind, p, _ = LIB[m]
        if kind == "rlc": c, esr, esl = p
        else: c, esr, esl = {"2u2_0201_MUR": (1.1e-6, 0.008, 0.45e-9), "1u_0603_KEM": (0.8e-6, 0.011, 0.6e-9)}[m]   # fitted from SRF/min |Z| of the S2P files
        return ["L%s %s %s_a %.4g" % (name, node, name, esl), "R%s %s_a %s_b %.4g" % (name, name, name, esr), "C%s %s_b 0 %.4g" % (name, name, c)]
    if case == "VBAT":
        L += ["Vb vbat_s 0 DC 3.7", "Rb vbat_s vb1 %g" % BATTERY["r"], "Lb vb1 vbat %g" % BATTERY["l"]]
        I0 = I_BASE
    else:
        L += ["Vb v3_s 0 DC 3.3", "Rb v3_s v31 0.05", "Lb v31 vbat 20n"]   # LDO output model 50 mohm + 20 nH [?] (as in the SIwave postprocess)
        I0 = I_BASE
    k = 0
    if case == "3V3":   # existing board capacitor C9 10 uF at the XIAO 3V3 pin (also in the SIwave baseline)
        L += rlc("C9", "vbat", "10u_0603_X5R")
    for (port, m), c in parts_rail.items():
        for _ in range(c):
            k += 1; L += rlc("X%d" % k, "vbat", m)
    L += ["Iw vbat 0 PULSE(%g %g 20u %g %g 300u 1)" % (I0, I_WIFI_B, T_RISE_WIFI, T_RISE_WIFI), ".tran 20n 400u"]
    open(os.path.join(NET, "tiny_tdr_v2_wifi_%s.cir" % case), "w").write("\n".join(L) + "\n.end\n")
    v = run_netlist(L, ["time", "v(vbat)"])
    t, vv = v["time"], v["v(vbat)"]
    return float(vv[t < 20e-6].mean() - vv.min()), float(vv[t < 20e-6].mean() - vv[(t > 20e-6) & (t < 30e-6)].min())

def run_case(case):
    parts = {tuple(k.split("|")): v for k, v in json.load(open(os.path.join(RES, "_parts_%s.json" % case))).items()}
    d_min, d_early = ng_wifi(case, parts)
    json.dump({"droop_total_V": d_min, "droop_first10us_V": d_early}, open(os.path.join(RES, "_ng_%s.json" % case), "w"))
    print("case", case, d_min, d_early)

def main():
    global MODULE_CAPS
    os.makedirs(RES, exist_ok=True); os.makedirs(NET, exist_ok=True)
    pp = load_pp(); f, Zb, names = board(pp); net = Net(pp, f, Zb, names)
    rows = bands(False); S = {"f_points": len(f), "budget": RIPPLE, "margin": MARGIN, "V": V_RAIL, "battery": BATTERY, "module_caps": MODULE_CAPS}
    S["ztarget"] = [dict(probe=r[0], band=r[1], f_lo=r[2], f_hi=r[3], dI_A=r[4], V=V_RAIL[r[5]], ripple_mV=1e3 * RIPPLE * V_RAIL[r[5]], Zt=ztarget(r), Zt_over_margin=ztarget(r) / MARGIN) for r in rows]
    # base (existing parts only) and design per rail
    base = net.probes({})
    S["base_ratio"] = {r[0] + "|" + r[1]: float(np.abs(base[r[0]][(f >= r[2]) & (f <= r[3])]).max() / (ztarget(r) / MARGIN)) for r in rows}
    design = {}; hist = {}; final = {}
    for rail in ("VBAT", "+3V3"):
        design[rail], r, hist[rail] = greedy(net, rows, rail, {})
    # VCC_DRV: two alternatives (no isolation / U3 isolated by R_ISO with local caps at the U3 pin)
    alt = {}
    for iso in ((False,) if NOISO else (False, True)):
        alt[iso] = greedy(net, bands(iso), "VCC_DRV", {}, iso=iso)
    S["vcc_alt"] = {("iso" if k else "noiso"): {"ratio": v[1], "hist": v[2]} for k, v in alt.items()}
    iso_best = (not NOISO) and alt[True][1] < alt[False][1]
    S["ztarget_noiso"] = [dict(probe=r[0], band=r[1], f_lo=r[2], f_hi=r[3], dI_A=r[4], Zt=ztarget(r)) for r in bands(False)]
    S["ztarget_iso"] = [dict(probe=r[0], band=r[1], f_lo=r[2], f_hi=r[3], dI_A=r[4], Zt=ztarget(r)) for r in bands(True)]
    rows = bands(iso_best)   # bands of the chosen VCC_DRV topology
    design["VCC_DRV"], _, hist["VCC_DRV"] = alt[iso_best][0], alt[iso_best][1], alt[iso_best][2]
    S["vcc_isolated"] = bool(iso_best); S["hist"] = hist
    allparts = {}
    for rail in design: allparts.update(design[rail])
    zf = net.probes(allparts, iso=iso_best)
    # band check
    chk = []
    for r in rows:
        m = (f >= r[2]) & (f <= r[3]); z = np.abs(zf[r[0]][m]); lim = ztarget(r) / MARGIN; zb = np.abs(base[r[0]][m])
        chk.append(dict(probe=r[0], band=r[1], f_lo_Hz=r[2], f_hi_Hz=r[3], Zt_ohm=ztarget(r), Zt_over_1p2_ohm=lim, base_max_ohm=float(zb.max()), base_pass=bool(zb.max() <= lim),
                        final_max_ohm=float(z.max()), f_at_max_Hz=float(f[m][np.argmax(z)]), final_pass_1p2=bool(z.max() <= lim), final_pass_1p0=bool(z.max() <= lim * MARGIN),
                        f_pass_limit_Hz=float(f[m][np.argmax(z > lim)]) if (z > lim).any() else None))
    S["band_check"] = chk
    with open(os.path.join(RES, "band_check_v2.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(chk[0].keys())); w.writeheader(); w.writerows(chk)
    # BOM
    refs = iter(range(11, 60)); bom = []
    probe_of = {"U2_VCC": "U2.8", "U3_VCC": "U3.5 (plane node)", "U3_ISO": "U3.5 (chip pin after R_ISO)", "U1_3V3": "U1.12", "C9_3V3": "U1.12 / C9", "U1_VBAT": "U1.15", "J1_VBAT": "J1.1"}
    net_of = {"U2_VCC": "VCC_DRV", "U3_VCC": "VCC_DRV", "U3_ISO": "VCC_DRV (U3 branch)", "U1_3V3": "+3V3", "C9_3V3": "+3V3", "U1_VBAT": "VBAT", "J1_VBAT": "VBAT"}
    keyf = (1e6, 1e7, 1e8, 5e8, 1e9, 2e9)
    for (port, m), c in sorted(allparts.items(), key=lambda kv: (net_of[kv[0][0]], kv[0][0], kv[0][1])):
        for _ in range(c):
            bom.append(dict(ref="C%d" % next(refs), model=m, description=LIB[m][2], net=net_of[port], near_pin=probe_of[port]))
    if iso_best:
        bom.append(dict(ref="R%d" % 20, model="10 ohm 0402 1 %", description="isolation in the U3 VCC branch (after node U3_VCC, before U3 pin 5 and the U3-pin capacitors)", net="VCC_DRV", near_pin="U3.5"))
    for b in bom: b["note"] = ""
    with open(os.path.join(RES, "bom_v2.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(bom[0].keys())); w.writeheader(); w.writerows(bom)
    S["bom"] = bom
    zkey = {p: [float(np.interp(k, f, np.abs(zf[p]))) for k in keyf] for p in zf}
    S["z_key_Hz"] = keyf; S["z_key_final"] = zkey; S["z_key_base"] = {p: [float(np.interp(k, f, np.abs(base[p]))) for k in keyf] for p in base}
    for p in zf: np.savetxt(os.path.join(RES, "z_v2_%s.csv" % p), np.c_[f, np.abs(zf[p]), np.angle(zf[p], deg=True), np.abs(base[p])], delimiter=",", header="f_Hz,absZ_final,phase_deg,absZ_base", comments="")
    # sensitivity: module capacitors, battery ESR 0.2
    sens = {}
    for tag, mc, bat in (("final_battery_ESR0.2", False, {"r": 0.2, "l": 100e-9}), ("final_with_module_caps", True, None)):
        MODULE_CAPS = mc
        n2 = Net(pp, f, Zb, names, bat)
        z2 = n2.probes(allparts, iso=iso_best)
        sens[tag] = {r[0] + "|" + r[1]: float(np.abs(z2[r[0]][(f >= r[2]) & (f <= r[3])]).max() / (ztarget(r) / MARGIN)) for r in rows}
    MODULE_CAPS = False; S["sensitivity_ratio_to_limit"] = sens
    # time-domain ripple with SIwave complex Z
    td = []
    A = np.load(os.path.join(RES1, "i_supply_tranA.npz")); B = np.load(os.path.join(RES1, "i_supply_tranB.npz"))
    zb, zfn = base, zf
    for tag, d in (("tranA_1kHz_100ns", A), ("tranB_20MHz", B)):
        for ver, Z in (("base (as built)", zb), ("final (added caps)", zfn)):
            # V(U2 pin) = I2 Z22 + I3 Z23 ; V(U3 pin) = I3 Z33 + I2 Z23 (reciprocal), full coupling, no discount of the 110 mA spike
            for fc, fl in ((None, "raw 110 mA / 0.15 ns spike"), (0.81e9, "spike low-passed at 0.81 GHz (IBIS edge) [sensitivity]")):
                td.append(dict(case=tag, pin="U2 pin (U2 + U3 current)", version=ver, spike=fl, peak_mV=1e3 * ripple_spec(d["t"], [(d["i2"], Z["U2_VCC"], None), (d["i3"], Z["X_U2_U3"], fc)], f), budget_mV=66, limit_mV=55))
                td.append(dict(case=tag, pin="U3 pin (U3 + U2 current)", version=ver, spike=fl, peak_mV=1e3 * ripple_spec(d["t"], [(d["i3"], Z["U3_VCC"], fc), (d["i2"], Z["X_U2_U3"], None)], f), budget_mV=66, limit_mV=55))
    for lab, probe, rail, di in (("3V3 802.11b", "U1_3V3", "+3V3", I_WIFI_B - I_BASE), ("3V3 802.11n typ", "U1_3V3", "+3V3", I_WIFI_N - I_BASE), ("3V3 802.11g typ", "U1_3V3", "+3V3", I_WIFI_G - I_BASE),
                                 ("VBAT 802.11b", "U1_VBAT", "VBAT", I_WIFI_B - I_BASE), ("VBAT 802.11n typ", "U1_VBAT", "VBAT", I_WIFI_N - I_BASE)):
        for ver, z in (("base (as built)", base[probe]), ("final (added caps)", zf[probe])):
            bud = 1e3 * RIPPLE * V_RAIL[rail]
            td.append(dict(case="wifi burst 300 us", pin=lab, version=ver, spike="", peak_mV=1e3 * ripple_wifi(f, z, di), budget_mV=bud, limit_mV=bud / MARGIN))
    S["time_domain"] = td
    with open(os.path.join(RES, "vripple_v2.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(td[0].keys())); w.writeheader(); w.writerows(td)
    # ngspice lumped Wi-Fi check (separate processes)
    for case, rail in (("VBAT", "VBAT"), ("3V3", "+3V3")):
        json.dump({"|".join(k): v for k, v in design[rail].items()}, open(os.path.join(RES, "_parts_%s.json" % case), "w"))
        r = subprocess.run([sys.executable, "-B", os.path.abspath(__file__), "--case", case] + (["--noiso"] if NOISO else []), capture_output=True, text=True)
        S["ngspice_wifi_" + case] = json.load(open(os.path.join(RES, "_ng_%s.json" % case))) if r.returncode == 0 else {"error": r.stderr[-300:]}
    json.dump(S, open(os.path.join(RES, "design_summary.json"), "w"), indent=1, default=float)
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    fig, ax = plt.subplots(2, 2, figsize=(14, 9))
    for a, p in zip(ax.flat, ("U2_VCC", "U3_VCC", "U1_3V3", "U1_VBAT")):
        a.loglog(f, np.abs(base[p]), label="SIwave base"); a.loglog(f, np.abs(zf[p]), label="with added caps")
        for r in rows:
            if r[0] == p: a.hlines(ztarget(r) / MARGIN, r[2], r[3], colors="r", lw=3)
        a.set_title(p + " (red = Z_target/1.2, 2 %)"); a.grid(True, which="both", alpha=.3); a.legend(); a.set_xlabel("Hz"); a.set_ylabel("ohm")
    fig.tight_layout(); fig.savefig(os.path.join(RES, "z_v2_final.png"), dpi=110)
    for c in chk: print("%-8s %-36s Zt/1.2=%.3f base=%.3f final=%.3f @%.3g Hz pass=%s" % (c["probe"], c["band"], c["Zt_over_1p2_ohm"], c["base_max_ohm"], c["final_max_ohm"], c["f_at_max_Hz"], c["final_pass_1p2"]))
    for t in td: print(t["case"], t["pin"], t["version"], t["spike"][:12], "%.1f mV (limit %.1f)" % (t["peak_mV"], t["limit_mV"]))
    print(json.dumps(hist), S["vcc_alt"], S.get("ngspice_wifi_VBAT"), S.get("ngspice_wifi_3V3"))

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--case"); ap.add_argument("--noiso", action="store_true"); a = ap.parse_args()
    run_case(a.case) if a.case else main()
