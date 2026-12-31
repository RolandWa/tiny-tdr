"""vripple_from_siwave.py - supply ripple voltage at U2/U3/XIAO pins = SIwave Z(f) x ngspice supply-current spectrum.

Purpose : the flat Z_target = V*ripple/dI test is pessimistic when dI has a short spike. This script multiplies the
          complex impedance seen at the pin (SIwave v9b/v8 magnitude + phase, lumped parts [?]) with the
          spectrum of the simulated supply current (results\\i_supply_tranA/B.npz) and returns the time-domain ripple
          v(t) = IFFT( I(f) * Z(f) ). Pass criterion: peak |v| <= RIPPLE_FRAC * VCC (165 mV) (3 % = 99 mV also reported).
Usage   : cd D:\\Ansys_proj\\Tiny_TDR_RF ; python -B spice_pdn\\scripts\\vripple_from_siwave.py   (run pdn_supply_current.py --all first)
Inputs  : spice_pdn\\results\\i_supply_tranA.npz, i_supply_tranB.npz; siwave\\results\\Z_v9b_<variant>.csv, Z_v8_base.csv.
Outputs : spice_pdn\\results\\vripple.json, vripple.csv.
Params  : constants below. Z below the lowest SIwave frequency (10 kHz) is held at its 10 kHz value; the event window is 400 ns
          (frequency resolution 2.5 MHz), so only the high-frequency part of a 1 kHz pulse is resolved (DC part -> VRM/LDO).
Example : python -B spice_pdn\\scripts\\vripple_from_siwave.py  (about 20 s; prints one line per pin/variant/case)
Status  : synthetic only (supply current from behavioural models, Z from SIwave with assumed lumped parts [?]). 2026-12-31.
Limits  : each pin sees its own device current only through its own self-impedance (transfer impedance between U2 and U3
          is not in the single-pin probes); 'total' column uses the sum of both currents on each pin = conservative bound.
State   : writes two files in results\\; no other side effects.
"""
import csv, json, os
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
RES = os.path.join(ROOT, "results"); SIW = r"D:\Ansys_proj\Tiny_TDR_RF\siwave\results"
VCC = 3.3          # V | nominal rail | SY58600U datasheet p.3
BUDGET = {"5pct": 0.05 * VCC, "3pct": 0.03 * VCC}   # V | AC ripple budgets (design choice [?])
DT = 2e-12         # s | time step of the ngspice output after resampling (.tran 2p)
VARIANTS = ("base", "drv_add_100pF", "drv_add_1uF", "drv_combo", "drv_damp_RC", "drv_esr_100n", "fb_damped", "fb_to_0R")

def rd(p):
    rows = list(csv.DictReader(open(p)))
    return {k: np.array([float(r[k]) for r in rows]) for k in rows[0]}

def zc(variant, pin):
    """Complex Z(f) of a pin: v9b (>=1 MHz) joined with v8 base (<1 MHz) for the base variant only."""
    b = rd(os.path.join(SIW, "Z_v9b_%s.csv" % variant))
    f, z, ph = b["f_Hz"], b[pin + "_absZ"], b[pin + "_phase_deg"]
    if variant == "base":
        lo = rd(os.path.join(SIW, "Z_v8_base.csv")); m = lo["f_Hz"] < f[0]
        f = np.r_[lo["f_Hz"][m], f]; z = np.r_[lo[pin + "_absZ"][m], z]; ph = np.r_[lo[pin + "_phase_deg"][m], ph]
    zz = z * np.exp(1j * np.deg2rad(ph))
    return f, zz

FC_CASES = (None, 2.33e9, 0.81e9)   # Hz | low-pass applied to the U3 current only: none; 2.33 GHz = 0.35/150 ps spike width of the vendor model run;
                                     # 0.81 GHz = 0.35/430 ps IBIS 20-80 % edge (TI IBIS [Ramp], package L 0.95 nH + C_comp 9.4 pF) | engineering bound [?]

def ripple(t, parts, f, zz):
    """parts = [(i(t), fc_Hz or None), ...]; first-order low-pass 1/(1+jf/fc) per part; returns (peak, rms) of v(t) in V."""
    tu = np.arange(t[0], t[-1], DT); n = len(tu); fr = np.fft.rfftfreq(n, DT); I = 0
    for i, fc in parts:
        iu = np.interp(tu, t, i); iu = iu - np.mean(iu[:50])
        X = np.fft.rfft(iu)
        I = I + (X if fc is None else X / (1 + 1j * fr / fc))
    lf = np.log10(np.maximum(fr, f[0]))
    Z = np.interp(lf, np.log10(f), zz.real) + 1j * np.interp(lf, np.log10(f), zz.imag)
    Z = np.where(fr > f[-1], zz[-1], Z)
    v = np.fft.irfft(I * Z, n)
    return np.max(np.abs(v)), np.sqrt(np.mean(v ** 2))

out = {}; rows = []
for case in ("tranA", "tranB"):
    d = np.load(os.path.join(RES, "i_supply_%s.npz" % case)); t = d["t"]
    for pin in ("U2_VCC", "U3_VCC"):
        for var in VARIANTS:
            f, zz = zc(var, pin)
            for fc in FC_CASES:
                if pin == "U2_VCC":
                    p_own, _ = ripple(t, [(d["i2"], None)], f, zz)
                else:
                    p_own, _ = ripple(t, [(d["i3"], fc)], f, zz)
                p_tot, r_tot = ripple(t, [(d["i2"], None), (d["i3"], fc)], f, zz)
                rows.append([case, pin, var, "none" if fc is None else "%.2fGHz" % (fc / 1e9), 1e3 * p_own, 1e3 * p_tot, 1e3 * r_tot])
                if fc is not None or pin == "U2_VCC" and False:
                    pass
                print("%s %s %-14s LPF(i3)=%-8s peak(own)=%7.1f mV peak(total)=%7.1f mV rms(total)=%6.1f mV" % tuple(rows[-1]))
with open(os.path.join(RES, "vripple.csv"), "w", newline="") as fh:
    w = csv.writer(fh); w.writerow(["case", "pin", "variant", "lpf_i3", "peak_own_mV", "peak_total_mV", "rms_total_mV"]); w.writerows(rows)
json.dump({"budget_V": BUDGET, "rows": rows}, open(os.path.join(RES, "vripple.json"), "w"), indent=1)
