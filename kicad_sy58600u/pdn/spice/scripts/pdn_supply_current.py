"""pdn_supply_current.py - supply-current estimate and PDN target impedance of the Tiny TDR board (ngspice).

Purpose : (1) transient ngspice models of the supply currents of SY58600U (U2) and the 74LVC2G14 buffer (U3)
          on VCC_DRV for the TDR pulse (1 kHz / 100 ns, firmware default) and the generator mode (20 MHz);
          (2) worst-case XIAO ESP32-C3 load with Wi-Fi TX running (user decision 2026-12-31);
          (3) lumped-parasitic AC sweep of each rail (sanity only; the board comes from SIwave);
          (4) Z_target(f) = V*ripple/dI per rail and band and the pass/fail comparison against the SIwave
          results of D:\\Ansys_proj\\Tiny_TDR_RF\\siwave\\results (Z_v9b_*.csv, Z_v8_base.csv).
Usage   : cd D:\\Ansys_proj\\Tiny_TDR_RF\\spice_pdn
          python -B scripts\\pdn_supply_current.py --all          (runs everything, writes results\\)
          python -B scripts\\pdn_supply_current.py --case tranA   (one ngspice case; cases: tranA tranB acVCC ac3V3)
Env     : Python 3.12 + numpy + matplotlib; KiCad 10 ngspice.dll via scripts\\ngspice_dll.py (one netlist per
          process, therefore each case runs in its own subprocess).
Inputs  : siwave\\results\\Z_v9b_*.csv (1 MHz..20 GHz), Z_v8_base.csv (10 kHz..20 GHz, base only).
Outputs : results\\i_supply_tranA.csv/B.csv (time, currents), z_pdn_lumped_*.csv, ztarget_table.csv,
          comparison_siwave.csv, summary.json, PNG plots, netlists\\*.cir (the exact netlists run).
Params  : none on the command line except --all / --case; all numbers are constants below.
Example : python -B scripts\\pdn_supply_current.py --all   (about 1-3 min; exit code 0 = all cases ran)
Status  : synthetic only (no measurement; behavioural models, [?] values assumed). 2026-12-31.
State   : writes only below spice_pdn\\; reads siwave results; no deletion, no HPC, no instruments.
Algorithms: SPICE transient (ngspice, trapezoidal) of switch-based gate + current-steering sources; DFT of the
          supply-current event (single-pulse spectrum X(f)=int i(t)e^{-j2pi f t}dt; line amplitude of a train
          at repetition F is 2*F*|X(f)|); Z_target = V_nom*ripple_fraction/dI (Smith, target-impedance
          method), valid up to f_knee = 0.35/t_rise; AC analysis with ESR/ESL capacitor models.
"""
import argparse, csv, json, os, subprocess, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RES = os.path.join(ROOT, "results")
NET = os.path.join(ROOT, "netlists")
SIW = r"D:\Ansys_proj\Tiny_TDR_RF\siwave\results"

# ------------------------------------------------------------------ constants (value | unit | origin | effect)
VCC = 3.3            # V | nominal VCC_DRV / +3V3 | SY58600U datasheet p.3 (3.3 V +-10 %) [V] | scales all currents/targets
VCC_TOL = 0.10       # - | supply tolerance 3.0..3.6 V | SY58600U datasheet p.3 [V]; ESP32-C3 DS p.55 Table 5-2 3.0..3.6 V [V]
RIPPLE_FRAC = 0.05   # - | AC ripple budget = 5 % of VCC (half of the 10 % window; rest left for DC drop/VRM tolerance) | design choice [?]
RIPPLE_TIGHT = 0.03  # - | tight alternative budget (3 %, jitter-sensitive CML driver) | design choice [?]
ICC_U2_TYP = 45e-3   # A | SY58600U supply current typ | datasheet p.3 (via README_IBIS) [V]
ICC_U2_MAX = 65e-3   # A | SY58600U supply current max | datasheet p.3 [V]
I_TAIL = 16e-3       # A | SY58600U output tail current per output (0.4 V / 25 ohm) | IBIS-derived [?]
T_EDGE_U2 = 66.7e-12  # s | U2 0-100 % edge = 40 ps (20-80 %, datasheet p.4 [V]) / 0.6 | derived
TR_U2_2080 = 40e-12  # s | U2 20-80 % rise typ | datasheet p.4 [V]
TR_U3_IBIS = 0.43e-9  # s | 20-80 % rise of LVC2G14_OUT_33 typ into 500 ohm, [Ramp] dV/dt_r = 2.04 V/0.43 ns | TI IBIS SN74LVC2G14.ibs [O]; fall 0.362 ns
T_GPIO = 1e-9       # s | XIAO GPIO6 edge into U3 (10-90 %) | ASSUMED [?]; slower input = lower crowbar
TR_U3 = 0.15e-9      # s | width (FWHM) of the U3 supply-current spike on the falling edge in the TI PSPICE model run (tranA) | OBSERVED in simulation [O]; sets f_knee of the U2+U3 band (TI datasheet gives only tpd 1.9-6 ns @3.3 V, p.7)
RON_U3_HI = 37.0     # ohm | (VCC-VOH)/IOH = 0.6 V/16 mA at 3.0 V | TI SN74LVC2G14 p.5 VOH table [V], derived
RON_U3_LO = 25.0     # ohm | VOL/IOL = 0.4 V/16 mA at 3.0 V | TI SN74LVC2G14 p.5 [V], derived
CPD_U3 = 18e-12      # F | power dissipation capacitance per gate @ 3.3 V, 10 MHz | TI SN74LVC2G14 p.7 [V]
I_CROWBAR = 10e-3    # A | assumed shoot-through peak during the Schmitt transition, 0.4 ns | ASSUMED [?]
R5, C3, R_IN, V_VT = 150.0, 100e-9, 50.0, VCC - 1.2   # ohm,F,ohm,V | schematic R5/C3, SY58600U input termination (p.3), VREF-AC = VCC-1.2 V
PW_TDR = 100e-9      # s | default pulse width | firmware tdr_limits.h TDR_WIDTH_DEFAULT_NS [V]
F_TDR = 1e3          # Hz | default repetition | firmware TDR_FREQ_DEFAULT_HZ [V]
F_TDR_MAX = 1e6      # Hz | maximum repetition | firmware TDR_FREQ_MAX_HZ [V]
F_GEN = 20e6         # Hz | generator mode maximum | REQUIREMENTS.md R-ELE-8 [V]
# XIAO ESP32-C3 (user decision: worst case with Wi-Fi running)
I_WIFI_PEAK = 335e-3  # A | 802.11b 1 Mbps @21 dBm TX peak, 3.3 V | ESP32-C3 datasheet v2.5 Table 5-7 p.57 [V]
I_MODEM_80 = 17e-3    # A | modem-sleep, CPU running 80 MHz, peripherals off | Table 5-8 p.58 [V]
I_MODEM_160_ON = 28e-3  # A | CPU running 160 MHz, all peripheral clocks on | Table 5-8 p.58 [V]
I_RX = 84e-3          # A | Wi-Fi RX 802.11b/g/n HT20 | Table 5-7 p.57 [V]
I_DEEP = 5e-6         # A | deep sleep | Table 5-9 p.58 [V]
T_RISE_WIFI = 100e-9  # s | TX burst current edge (PA ramp) | ASSUMED [?]; sets f_knee 3.5 MHz
DI_DIG = 20e-3        # A | digital switching transient at the pin above the Wi-Fi band (CPU 160 MHz run-idle 7 mA + flash SPI 10 mA) | Table 5-8 + footnote [?]
T_RISE_DIG = 1e-9     # s | on-chip digital edge at the supply pin | ASSUMED [?]; f_knee 350 MHz
VBAT_NOM = 3.7        # V | LiPo nominal | cell datasheet n/a [?]
VBUS_NOM = 5.0        # V | USB | USB spec [?]
F_LDO_BW = 1e6        # Hz | frequency above which the XIAO LDO/module capacitors (2.2 uF C40 on VBAT) shield VBAT | ASSUMED [?]

# ------------------------------------------------------------------ netlist builders
def cap_rlc(name, node, c, esr, esl, mount_l=0.0):
    """Capacitor to ground with ESR/ESL and extra mounting loop inductance (returns netlist lines)."""
    return ["L%s_m %s %s_a %.4g" % (name, node, name, mount_l + esl), "R%s %s_a %s_b %.4g" % (name, name, name, esr),
            "C%s %s_b 0 %.4g" % (name, name, c)]

def netlist_tran(case):
    """Device-level transient of U2 + U3 supply currents. case: 'A' (1 kHz, 100 ns) or 'B' (20 MHz, 50 %).
    U2 = current-steering source (supply current toggles ICC_typ-I_TAIL <-> ICC_typ: worst-case full imbalance).
    U3 = TI PSPICE model SN74LVC2G14 (copy converted for ngspice, models\\SN74LVC2G14_ngspice.cir), two gates in series,
    output loaded by R5 + C3 + 50 ohm to VT (schematic)."""
    if case == "A":
        per, pw, tstop, td = 1.0, PW_TDR, 400e-9, 50e-9   # period 1 s only means 'single event' inside the 400 ns window
    else:
        per, pw, tstop, td = 1 / F_GEN, 0.5 / F_GEN, 200e-9, 20e-9
    e = T_GPIO
    inc = os.path.join(ROOT, "models", "SN74LVC2G14_ngspice.cir").replace("\\", "/")
    return ["* Tiny TDR supply current, case " + case, ".include " + inc, "Vdd vcc 0 DC %g" % VCC,
            "Vs2 vcc u2v 0", "Vs3 vcc u3v 0", "Vvt vt 0 DC %g" % V_VT,
            "Iu2 u2v 0 PULSE(%.6g %.6g %.6g %.4g %.4g %.6g %.6g)" % (ICC_U2_TYP - I_TAIL, ICC_U2_TYP, td + 3.6e-9, T_EDGE_U2, T_EDGE_U2, pw, per),
            # XIAO GPIO6 (PULSE net) drives gate 1 of U3; gate 2 output = PULSE_BUF -> R5 -> C3 -> SY58600U input (50 ohm to VT)
            "Vgpio a1 0 PULSE(0 %g %.6g %.4g %.4g %.6g %.6g)" % (VCC, td, e, e, pw, per),
            "XG1 b1 a1 u3v 0 SN74LVC2G14", "XG2 o2 b1 u3v 0 SN74LVC2G14",
            "R5 o2 in1 %g" % R5, "C3 in1 in2 %g" % C3, "Rin in2 vt %g" % R_IN, "Cvt vt 0 10n",
            ".options reltol=1e-4", ".tran 2p %.6g" % tstop]

def lumped_vcc_drv():
    """AC netlist of VCC_DRV with lumped parasitics only (sanity; board planes/vias come from SIwave)."""
    L = ["* VCC_DRV lumped PDN", "I1 0 u2 DC 0 AC 1",
         "Rvrm n3 vin 0.05", "Lvrm vin 0 20n"]  # VRM: 50 mohm + 20 nH to ideal ground (SIwave model [?])
    L += cap_rlc("C9", "n3", 5e-6, 0.010, 0.8e-9, 1.0e-9)
    L += ["Rq1 n3 fb_in 0.1", "Rfb fb_in fb_mid 0.3", "Rfb2 fb_mid fb_out 800", "Lfb2 fb_mid fb_out 1.5u", "Cfb2 fb_mid fb_out 0.3p",
          "Lt1 fb_out vd 2.0n"]
    L += cap_rlc("C2", "vd", 5e-6, 0.010, 0.8e-9, 1.0e-9)
    L += ["Lt2 vd u2 1.0n", "Cpl u2 0 80p", "Lt3 u2 u3 2.0n"]
    L += cap_rlc("C6", "u2", 100e-9, 0.020, 0.5e-9, 0.7e-9)
    L += cap_rlc("C7", "u2", 10e-9, 0.050, 0.5e-9, 0.7e-9)
    L += cap_rlc("C10", "u3", 100e-9, 0.020, 0.5e-9, 0.7e-9)
    L += [".ac dec 100 1k 20G"]
    return L

def lumped_3v3():
    """AC netlist of +3V3 at the XIAO pin including the module capacitors read from the Seeed XIAO ESP32C3 v1.2 schematic."""
    L = ["* +3V3 at XIAO pin, module capacitors included", "I1 0 pin DC 0 AC 1", "Rvrm pin_v vin 0.1", "Lvrm vin 0 100n",  # LDO output model [?]
         "Lp pin pin_v 5n"]
    L += cap_rlc("C9", "pin", 5e-6, 0.010, 0.8e-9, 1.0e-9)   # board C9 10 uF (derated)
    k = 0
    for c in (2.2e-6, 2.2e-6, 2.2e-6, 1e-6, 1e-6, 100e-9, 100e-9, 100e-9, 100e-9):  # module caps C23,C43,C54,C44,C2,C45,C53,C7,C3 [Seeed sch O]
        k += 1
        L += cap_rlc("M%d" % k, "pin_v", c, 0.020, 0.5e-9, 1.0e-9)
    L += ["Cpl pin 0 860p", ".ac dec 100 1k 20G"]
    return L

# ------------------------------------------------------------------ one ngspice case (own process)
def run_case(case):
    sys.path.insert(0, HERE)
    from ngspice_dll import run_netlist
    os.makedirs(RES, exist_ok=True); os.makedirs(NET, exist_ok=True)
    if case in ("tranA", "tranB"):
        L = netlist_tran(case[-1])
        open(os.path.join(NET, "tiny_tdr_supply_%s.cir" % case), "w").write("\n".join(L) + "\n.end\n")
        v = run_netlist(L, ["time", "i(vs2)", "i(vs3)"])
        t = v["time"]; i2 = v["i(vs2)"]; i3 = v["i(vs3)"]
        i2 = i2 + 0.0
        np.savez(os.path.join(RES, "i_supply_%s.npz" % case), t=t, i2=i2, i3=i3)
    else:
        L = lumped_vcc_drv() if case == "acVCC" else lumped_3v3()
        open(os.path.join(NET, "tiny_tdr_%s.cir" % case), "w").write("\n".join(L) + "\n.end\n")
        nodes = ["u2", "u3"] if case == "acVCC" else ["pin"]
        post = ["let fr=real(frequency)"] + ["let z_%s=mag(v(%s))" % (n, n) for n in nodes]
        v = run_netlist(L, ["fr"] + ["z_" + n for n in nodes], post=post)
        np.savez(os.path.join(RES, "z_lumped_%s.npz" % case), **v)
    print("case", case, "done")

# ------------------------------------------------------------------ analysis
def line_amp(t, i, f_rep, freqs):
    """Amplitude [A] of the supply-current line spectrum at freqs for an event repeated at f_rep (single-event DFT)."""
    tu = np.arange(t[0], t[-1], 2e-12)
    iu = np.interp(tu, t, i) - i[0]            # remove DC baseline of the window
    out = []
    for f in freqs:
        x = np.trapezoid(iu * np.exp(-2j * np.pi * f * tu), tu)
        out.append(2 * f_rep * abs(x))
    return np.array(out)

def line_amp_coherent(t, i, freqs):
    """Amplitude [A] of harmonics of a periodic train: DFT over the last 100 ns (integer number of 20 MHz periods), 2/Tw*|X|."""
    m = t >= t[-1] - 100e-9
    tt, ii = t[m], i[m]; tu = np.arange(tt[0], tt[-1], 2e-12); iu = np.interp(tu, tt, ii)
    tw = tu[-1] - tu[0]
    return np.array([2 / tw * abs(np.trapezoid(iu * np.exp(-2j * np.pi * f * tu), tu)) for f in freqs])

def load_z(variant="base"):
    """Merge Z(f) per pin: v8 (10 kHz..1 MHz) + v9b (>=1 MHz). Returns dict pin -> (f, |Z|)."""
    def rd(p):
        with open(p) as fh:
            r = csv.DictReader(fh); rows = list(r)
        return {k: np.array([float(x[k]) for x in rows]) for k in rows[0]}
    b = rd(os.path.join(SIW, "Z_v9b_%s.csv" % variant))
    low = rd(os.path.join(SIW, "Z_v8_base.csv")) if variant == "base" else None
    out = {}
    for pin in ("U1_3V3", "U2_VCC", "U3_VCC", "U1_VBAT", "U1_VBUS"):
        f, z = b["f_Hz"], b[pin + "_absZ"]
        if low is not None:
            m = low["f_Hz"] < f[0]
            f = np.concatenate([low["f_Hz"][m], f]); z = np.concatenate([low[pin + "_absZ"][m], z])
        out[pin] = (f, z)
    return out

def main_all():
    for c in ("tranA", "tranB", "acVCC", "ac3V3"):
        r = subprocess.run([sys.executable, "-B", os.path.abspath(__file__), "--case", c], capture_output=True, text=True)
        print(r.stdout.strip(), r.stderr.strip()[-300:])
        if r.returncode: sys.exit(1)
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    S = {}
    # ---- currents
    for c, frep in (("tranA", F_TDR), ("tranB", F_GEN)):
        d = np.load(os.path.join(RES, "i_supply_%s.npz" % c)); t, i2, i3 = d["t"], d["i2"], d["i3"]
        it = i2 + i3
        sel = t > (t[-1] / 2 if c == "tranB" else 0)
        S[c] = dict(peak_U2_mA=1e3 * i2.max(), peak_U3_mA=1e3 * i3.max(), peak_total_mA=1e3 * it.max(), min_total_mA=1e3 * it[sel].min(),
                    dI_U2_mA=1e3 * (i2.max() - i2.min()), dI_U3_mA=1e3 * (i3.max() - i3[:5].mean()),
                    dI_total_mA=1e3 * ((i2.max() - i2.min()) + (i3.max() - i3[:5].mean())))  # sum = worst-case alignment
        # mean/RMS over the actual repetition period
        if c == "tranB":
            s2 = sel
            S[c].update(mean_total_mA=1e3 * np.mean(it[s2]), rms_total_mA=1e3 * np.sqrt(np.mean(it[s2] ** 2)),
                        mean_U3_mA=1e3 * np.mean(i3[s2]))
        else:
            tu = np.arange(t[0], t[-1], 2e-12); iu = np.interp(tu, t, it); i3u = np.interp(tu, t, i3)
            ev = np.trapezoid(iu - iu[0], tu); ev3 = np.trapezoid(i3u - i3u[0], tu)   # extra charge per event [C]
            base = iu[0]; per = 1 / frep
            S[c].update(mean_total_mA=1e3 * (base + ev / per), mean_U3_mA=1e3 * (i3u[0] + ev3 / per))
            ac2 = np.trapezoid((iu - np.mean(iu)) ** 2, tu) / per
            S[c].update(rms_total_mA=1e3 * np.sqrt(S[c]["mean_total_mA"] ** 2 * 1e-6 + ac2))
        k3 = i3 - i3[:5].mean(); pk = np.argmax(k3); w = k3 > 0.1 * k3[pk]
        S[c]['U3_peak_mA'] = 1e3 * k3[pk]; S[c]['U3_spike_charge_pC'] = 1e12 * np.trapezoid(np.where(k3 > 0.3 * k3[pk], k3, 0), t)  # charge of the spike part only
        fr = np.array([1e6 if c == 'tranA' else 1e8, 1e8, 5e8, 1e9, 2e9, 5e9, 1e10, 2e10])
        S[c]["spectrum_Hz"] = fr.tolist(); S[c]["line_amp_mA"] = (1e3 * (line_amp(t, it, frep, fr) if c == 'tranA' else line_amp_coherent(t, it, fr))).tolist()
        np.savetxt(os.path.join(RES, "i_supply_%s.csv" % c), np.c_[t, i2, i3, it], delimiter=",", header="t_s,iU2_A,iU3_A,itotal_A", comments="")
    # ---- Z target
    dI_u2 = S["tranA"]["dI_U2_mA"] * 1e-3
    dI_u3 = S["tranA"]["dI_U3_mA"] * 1e-3
    dI_drv = S["tranA"]["dI_total_mA"] * 1e-3
    rf, rt = RIPPLE_FRAC, RIPPLE_TIGHT
    dI_xiao = I_WIFI_PEAK - I_MODEM_80
    f_knee_u2 = 0.35 / TR_U2_2080; f_knee_u3 = 0.35 / TR_U3
    f_knee_w = 0.35 / T_RISE_WIFI; f_knee_d = 0.35 / T_RISE_DIG
    # rows: pin, band, f_lo, f_hi, dI, V, case label
    T = [("U2_VCC", "enable step (Q1 on)", 1e4, 1e6, ICC_U2_MAX, VCC),
         ("U2_VCC", "U2+U3 switching", 1e6, f_knee_u3, dI_drv, VCC),
         ("U2_VCC", "U2 edges only", f_knee_u3, f_knee_u2, dI_u2, VCC),
         ("U2_VCC", "U2+U3 (IBIS edge band)", 1e6, 0.35 / TR_U3_IBIS, dI_drv, VCC),
         ("U3_VCC", "U2+U3 (IBIS edge band)", 1e6, 0.35 / TR_U3_IBIS, dI_drv, VCC),
         ("U3_VCC", "enable step (Q1 on)", 1e4, 1e6, ICC_U2_MAX, VCC),
         ("U3_VCC", "U2+U3 switching", 1e6, f_knee_u3, dI_drv, VCC),
         ("U1_3V3", "Wi-Fi TX burst", 1e4, f_knee_w, dI_xiao, VCC),
         ("U1_3V3", "digital switching", f_knee_w, f_knee_d, DI_DIG, VCC),
         ("U1_VBAT", "Wi-Fi burst via battery path", 1e4, F_LDO_BW, dI_xiao, VBAT_NOM)]
    rows = []
    for pin, band, lo, hi, dI, V in T:
        rows.append(dict(pin=pin, band=band, f_lo_Hz=lo, f_hi_Hz=hi, dI_A=dI, V=V, Zt_5pct=V * rf / dI, Zt_3pct=V * rt / dI,
                         Zt_U2_nominal_imbalance=(V * rf / (0.25 * dI)) if band == "U2 edges only" else ""))
    # ---- compare with SIwave (base) per band: worst |Z| in band
    base = load_z("base")
    for r in rows:
        f, z = base[r["pin"]]; m = (f >= r["f_lo_Hz"]) & (f <= r["f_hi_Hz"])
        r["Zmax_ohm"] = float(z[m].max()); r["f_at_max_Hz"] = float(f[m][np.argmax(z[m])])
        r["margin_5pct"] = r["Zt_5pct"] / r["Zmax_ohm"]
        r["pass_5pct"] = bool(r["Zmax_ohm"] <= r["Zt_5pct"]); r["pass_3pct"] = bool(r["Zmax_ohm"] <= r["Zt_3pct"])
        # fraction of band samples above target
        r["frac_above_5pct"] = float(np.mean(z[m] > r["Zt_5pct"]))
    with open(os.path.join(RES, "ztarget_vs_siwave.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    S["ztarget_rows"] = rows
    # ---- damping variants vs target for U2/U3 (VCC_DRV bands)
    var = {}
    for v in ("base", "drv_add_100pF", "drv_add_1uF", "drv_combo", "drv_damp_RC", "drv_esr_100n", "fb_damped", "fb_to_0R"):
        zz = load_z(v); res = {}
        for r in rows:
            if r["pin"] not in ("U2_VCC", "U3_VCC"): continue
            f, z = zz[r["pin"]]; m = (f >= max(r["f_lo_Hz"], 1e6)) & (f <= r["f_hi_Hz"])
            res["%s|%s" % (r["pin"], r["band"])] = dict(Zmax=float(z[m].max()), pass_5pct=bool(z[m].max() <= r["Zt_5pct"]), frac_above=float(np.mean(z[m] > r["Zt_5pct"])))
        var[v] = res
    S["variants"] = var
    # ---- lumped sanity vs SIwave
    for c, pins in (("acVCC", ("u2", "u3")), ("ac3V3", ("pin",))):
        d = np.load(os.path.join(RES, "z_lumped_%s.npz" % c))
        np.savetxt(os.path.join(RES, "z_pdn_lumped_%s.csv" % c), np.c_[d["fr"]] if False else np.c_[d["fr"], *[d["z_" + p] for p in pins]], delimiter=",", header="f_Hz," + ",".join("absZ_" + p for p in pins), comments="")
    # ---- plots
    fig, ax = plt.subplots(1, 3, figsize=(17, 5))
    for a, pin, cs in ((ax[0], "U2_VCC", "acVCC"), (ax[1], "U3_VCC", "acVCC"), (ax[2], "U1_3V3", "ac3V3")):
        f, z = base[pin]; a.loglog(f, z, label="SIwave v9b/v8 base")
        d = np.load(os.path.join(RES, "z_lumped_%s.npz" % cs)); key = {"U2_VCC": "z_u2", "U3_VCC": "z_u3", "U1_3V3": "z_pin"}[pin]
        a.loglog(d["fr"], d[key], "--", label="lumped ngspice (sanity)")
        for r in rows:
            if r["pin"] == pin: a.hlines(r["Zt_5pct"], r["f_lo_Hz"], r["f_hi_Hz"], colors="r", lw=3)
        a.set_title(pin + " (red = Z_target 5 %)"); a.set_xlabel("Hz"); a.set_ylabel("ohm"); a.grid(True, which="both", alpha=.3); a.legend()
    fig.tight_layout(); fig.savefig(os.path.join(RES, "ztarget_vs_siwave.png"), dpi=110)
    fig, ax = plt.subplots(1, 2, figsize=(13, 4))
    for a, c in zip(ax, ("tranA", "tranB")):
        d = np.load(os.path.join(RES, "i_supply_%s.npz" % c)); a.plot(d["t"] * 1e9, 1e3 * (d["i2"] + d["i3"]), label="U2+U3"); a.plot(d["t"] * 1e9, 1e3 * d["i3"], label="U3")
        a.set_title(c); a.set_xlabel("ns"); a.set_ylabel("mA"); a.legend(); a.grid(alpha=.3)
    fig.tight_layout(); fig.savefig(os.path.join(RES, "i_supply_waveforms.png"), dpi=110)
    S["const"] = dict(f_knee_u2=f_knee_u2, f_knee_u3=f_knee_u3, f_knee_wifi=f_knee_w, f_knee_dig=f_knee_d, dI_xiao_A=dI_xiao)
    json.dump(S, open(os.path.join(RES, "summary.json"), "w"), indent=1, default=float)
    print(json.dumps({k: S[k] for k in ("tranA", "tranB")}, indent=1, default=float))
    for r in rows:
        print("%-8s %-28s %.3g-%.3g Hz dI=%.1f mA Zt=%.3f Zmax=%.3f @%.3g Hz pass=%s" % (r["pin"], r["band"], r["f_lo_Hz"], r["f_hi_Hz"], r["dI_A"] * 1e3, r["Zt_5pct"], r["Zmax_ohm"], r["f_at_max_Hz"], r["pass_5pct"]))

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true"); ap.add_argument("--case")
    a = ap.parse_args()
    if a.case: run_case(a.case)
    else: main_all()
