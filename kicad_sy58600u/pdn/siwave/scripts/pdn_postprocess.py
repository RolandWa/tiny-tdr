"""pdn_postprocess.py - turn the SIwave N-port (bare board) Touchstone into PDN impedance Z(f) of every supply rail with lumped decaps, ferrite, FET, VRM and battery attached.

PURPOSE  The SIwave run (build_siwave_pdn.py + siwave_ng, SYZ sweep) delivers the S-matrix of the bare board at 17 supply ports (all referenced to GND, Z0 = 1 ohm). This script
         connects the discrete parts as lumped admittances (nodal termination: Y_tot = inv(Z_board) + Y_elem, Z_k = inv(Y_tot)_kk) and returns the driving-point impedance seen
         from each IC supply pin, for the baseline and for damping variants, without a new field solve. Also finds the |Z| maxima (anti-resonances) and writes CSV/JSON/PNG.
USAGE    python -B pdn_postprocess.py --s17p <touchstone> [--variants all] [--tag base] [--out-dir ..\\results]      (Python 3.12, numpy, scikit-rf 2.3, matplotlib)
PARAMETERS  --s17p  SIwave Touchstone (17 ports, port names in the '! Port[n] = NAME' header lines; reference impedance taken from the '# HZ S RI R x' option line);
            --variants  comma list of variant names or 'all' (see VARIANTS); --tag  suffix of output files; --out-dir  results folder.
OUTPUT   <out-dir>\\Z_<tag>_<variant>.csv (f, |Z| and phase per probe), z_summary_<tag>.json (key frequencies, peaks), plots Z_<tag>_<rail>.png. No state change elsewhere.
EXAMPLE  python -B pdn_postprocess.py --s17p D:\\Ansys_proj\\Tiny_TDR_RF\\siwave\\edb\\tiny_tdr_pdn_ports_v7.s17p --tag v7   -> z_summary_v7.json, Z_v7_*.png
STATUS   2026-12-31: verified on the real SIwave v7 output (see REPORT). Component values are provisional [?] except where noted.
"""
import argparse
import json
import os
import re

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
# ------------------------------------------------------------------ CONSTANTS (all lumped values PROVISIONAL [?] unless stated)
# Capacitor models (C [F], ESR [ohm], ESL [H]) of the part body only; mounting loop is in the field solution (port at the pad, GND via 1.3-2.5 mm away).
CAP_MODELS = {
    "10uF": (5.0e-6, 0.010, 0.8e-9),    # 10 uF 0603 X5R/X7R: 5 uF after DC-bias derating at 3.3 V [?], ESR 10 mohm [?], ESL 0.8 nH [?] (KB 01-SIW-D3: 1210 10 uF measured ESL 2.29 nH, 0603 100 nF 0.7 nH)
    "100nF": (100e-9, 0.020, 0.5e-9),   # 100 nF 0402: ESR 20 mohm [?], ESL 0.5 nH [?]
    "10nF": (10e-9, 0.050, 0.5e-9),     # 10 nF 0402: ESR 50 mohm [?], ESL 0.5 nH [?]
}
PORT_CAP = {"C2_VCC": "10uF", "C9_3V3": "10uF", "C6_VCC": "100nF", "C10_VCC": "100nF", "C7_VCC": "10nF"}   # shunt capacitors (supply pad -> GND), values from the schematic/PCB [V]
C5_PORTS = ("C5_VT", "C5_VCC")                         # C5 10 nF connects /VT_REF to /VCC_DRV (series element between two nodes), schematic [V]
FB = {"rdc": 0.3, "rp": 800.0, "lp": 1.5e-6, "cp": 0.3e-12}   # BLM18 600R@100MHz: Rdc 0.3 ohm [?], parallel Rp 800 ohm || Lp 1.5 uH || Cp 0.3 pF -> |Z(100 MHz)| = 610 ohm (check printed) [?]
Q1_RON = 0.1               # [ohm] DMG2305UX on-resistance incl. wiring, order of magnitude [?]
VRM = {"r": 0.05, "l": 20e-9}    # XIAO 3V3 regulator seen from the pin: 50 mohm + 20 nH [?]; the module's own on-board capacitors are NOT modelled (unknown)
BAT = {"r": 0.2, "l": 100e-9}    # LiPo + JST PH leads: 0.2 ohm + 100 nH [?]
PROBES = {"+3V3": ["U1_3V3"], "VCC_DRV": ["U2_VCC", "U3_VCC"], "VBAT": ["U1_VBAT"], "VBUS_5V": ["U1_VBUS"]}   # IC supply pins at which Z is reported
KEY_F = [1e6, 10e6, 100e6, 1e9, 5e9, 10e9, 20e9]   # [Hz] key frequencies of the report table (1/10/100 MHz, 1/5/10/20 GHz)
SPEC_MAX_OHM = None        # no target impedance is defined by the datasheets in the repo; report |Z| only

# Damping variants (applied on top of the baseline at the ports named): list of dicts {"kind": ..., ...}.
VARIANTS = {
    "base": [],
    "bare": [{"kind": "no_caps"}],                                       # board only + sources, all discrete caps removed (shows plane resonances/anti-resonances)
    "drv_add_1uF": [{"kind": "shunt_cap", "port": "U2_VCC", "c": 1e-6, "esr": 0.015, "esl": 0.5e-9}],         # 1 uF 0402 at the U2 VCC pin (fills the 100 nF / 10 uF gap)
    "drv_damp_RC": [{"kind": "shunt_rc", "port": "U2_VCC", "r": 0.5, "c": 1e-6, "esl": 0.5e-9}],              # 0.5 ohm + 1 uF R-C damper at U2 VCC
    "drv_esr_100n": [{"kind": "cap_esr", "port": "C6_VCC", "extra_r": 0.3}],                                  # 100 nF at U2 with +0.3 ohm series (0402 thin-film / series resistor)
    "fb_to_0R": [{"kind": "fb_scale", "f": 0.0}],                                                            # ferrite replaced by 0.3 ohm: shows what the ferrite does to the rail
    "drv_add_100pF": [{"kind": "shunt_cap", "port": "U2_VCC", "c": 100e-12, "esr": 0.10, "esl": 0.35e-9},
                      {"kind": "shunt_cap", "port": "U3_VCC", "c": 100e-12, "esr": 0.10, "esl": 0.35e-9}],     # 100 pF 0201 C0G at each VCC pin: HF bypass above 1 GHz
    "drv_combo": [{"kind": "shunt_cap", "port": "U2_VCC", "c": 1e-6, "esr": 0.015, "esl": 0.5e-9}, {"kind": "shunt_cap", "port": "U3_VCC", "c": 1e-6, "esr": 0.015, "esl": 0.5e-9},
                  {"kind": "shunt_rc", "port": "U3_VCC", "r": 1.0, "c": 4.7e-6, "esl": 0.8e-9},
                  {"kind": "shunt_cap", "port": "U2_VCC", "c": 100e-12, "esr": 0.10, "esl": 0.35e-9}, {"kind": "shunt_cap", "port": "U3_VCC", "c": 100e-12, "esr": 0.10, "esl": 0.35e-9}],  # recommended set: 1 uF at both pins + 100 pF both + 1 ohm/4.7 uF damper at U3
    "fb_damped": [{"kind": "shunt_rc", "port": "U3_VCC", "r": 1.0, "c": 4.7e-6, "esl": 0.8e-9}],              # 1 ohm + 4.7 uF damper at U3 (second VCC_DRV load)
}


def read_ts(path):
    """Read Touchstone (RI format, any number of ports, SIwave layout: lower-triangle-free full rows, 4 values per line is NOT assumed: all numbers in a frequency block are collected).
    Returns f [Hz] (nf), S (nf, n, n), z0 [ohm], port names (n)."""
    names = {}
    with open(path) as fh:
        lines = fh.read().splitlines()
    z0 = 50.0
    fmt = ("RI", 1.0)
    for ln in lines:
        m = re.match(r"!\s*Port\[(\d+)\]\s*=\s*(\S+)", ln)
        if m:
            names[int(m.group(1))] = m.group(2)
        if ln.startswith("#"):
            tok = ln[1:].split()
            unit = tok[0].upper()
            z0 = float(tok[tok.index("R") + 1])
            fmt = (tok[2].upper(), {"HZ": 1.0, "KHZ": 1e3, "MHZ": 1e6, "GHZ": 1e9}[unit])
    n = len(names)
    nums = []
    for ln in lines:
        if ln.startswith("!") or ln.startswith("#") or not ln.strip():
            continue
        nums += [float(x) for x in ln.replace("!", " ").split() if re.match(r"^[-+0-9.eE]+$", x)]
    nums = np.array(nums)
    per = 1 + 2 * n * n
    nf = len(nums) // per
    nums = nums[: nf * per].reshape(nf, per)
    f = nums[:, 0] * fmt[1]
    a, b = nums[:, 1::2], nums[:, 2::2]
    s = (a + 1j * b) if fmt[0] == "RI" else a * np.exp(1j * np.deg2rad(b))
    S = s.reshape(nf, n, n)
    # Touchstone ordering of rows for n>2: row-major, S(i,j) i = row (each row printed in 4-values-per-line style in some tools) -> keep row-major
    return f, S, z0, [names[i + 1] for i in range(n)]


def s2z(S, z0):
    """Z = z0 (I + S)(I - S)^-1 for equal real port impedances z0 (vectorised over frequency)."""
    n = S.shape[1]
    I = np.eye(n)[None]
    return z0 * np.einsum("fij,fjk->fik", I + S, np.linalg.inv(I - S))


def zfb(f):
    """Ferrite bead impedance: Rdc in series with (Rp || Lp || Cp)."""
    w = 2 * np.pi * f
    y = 1 / FB["rp"] + 1 / (1j * w * FB["lp"]) + 1j * w * FB["cp"]
    return FB["rdc"] + 1 / y


def cap_y(f, c, esr, esl):
    """Admittance of a series R-L-C branch."""
    w = 2 * np.pi * f
    return 1.0 / (esr + 1j * w * esl + 1.0 / (1j * w * c))


def terminate(f, Zb, names, variant, drop_cap_of=None):
    """Return Y_tot (nf, n, n) for the board Z-matrix Zb with all lumped elements of the baseline plus the changes of `variant`; `drop_cap_of` removes the shunt cap of one port."""
    idx = {n: i for i, n in enumerate(names)}
    n = len(names)
    Y = np.linalg.inv(Zb)
    w = 2 * np.pi * f
    kinds = [v["kind"] for v in variant]
    # shunt capacitors
    if "no_caps" not in kinds:
        for p, c in PORT_CAP.items():
            if p == drop_cap_of:
                continue
            esr_extra = sum(v["extra_r"] for v in variant if v["kind"] == "cap_esr" and v["port"] == p)
            cc, esr, esl = CAP_MODELS[c]
            Y[:, idx[p], idx[p]] += cap_y(f, cc, esr + esr_extra, esl)
        a, b = idx[C5_PORTS[0]], idx[C5_PORTS[1]]
        ys = cap_y(f, *CAP_MODELS["10nF"])
        Y[:, a, a] += ys
        Y[:, b, b] += ys
        Y[:, a, b] -= ys
        Y[:, b, a] -= ys
    # ferrite between FB1_A and FB1_B (scale factor f of its impedance for the 'fb_to_0R' variant; f = 0 -> Rdc only)
    zf = zfb(f)
    for v in variant:
        if v["kind"] == "fb_scale":
            zf = np.full_like(f, FB["rdc"], dtype=complex) + v["f"] * (zf - FB["rdc"])
    a, b = idx["FB1_A"], idx["FB1_B"]
    yf = 1 / zf
    Y[:, a, a] += yf
    Y[:, b, b] += yf
    Y[:, a, b] -= yf
    Y[:, b, a] -= yf
    # Q1 on-resistance between source (+3V3) and drain
    a, b = idx["Q1_S"], idx["Q1_D"]
    Y[:, a, a] += 1 / Q1_RON
    Y[:, b, b] += 1 / Q1_RON
    Y[:, a, b] -= 1 / Q1_RON
    Y[:, b, a] -= 1 / Q1_RON
    # sources: VRM at the module 3V3 pin, battery at the JST
    Y[:, idx["U1_3V3"], idx["U1_3V3"]] += 1 / (VRM["r"] + 1j * w * VRM["l"])
    Y[:, idx["J1_VBAT"], idx["J1_VBAT"]] += 1 / (BAT["r"] + 1j * w * BAT["l"])
    # variant additions
    for v in variant:
        if v["kind"] == "shunt_cap":
            Y[:, idx[v["port"]], idx[v["port"]]] += cap_y(f, v["c"], v["esr"], v["esl"])
        if v["kind"] == "shunt_rc":
            Y[:, idx[v["port"]], idx[v["port"]]] += 1.0 / (v["r"] + 1j * w * v["esl"] + 1.0 / (1j * w * v["c"]))
    return Y


def peaks(f, z, lo=10e6, hi=20e9, prominence=1.2):
    """Local maxima of |Z| inside [lo, hi]: returns [(f, |Z|)] whose value exceeds both neighbouring minima by the factor `prominence` (filters numerical ripple)."""
    a = np.abs(z)
    out = []
    for i in range(1, len(f) - 1):
        if lo <= f[i] <= hi and a[i] > a[i - 1] and a[i] > a[i + 1]:
            j = i
            while j > 0 and a[j - 1] <= a[j]:
                j -= 1
            k = i
            while k < len(f) - 1 and a[k + 1] <= a[k]:
                k += 1
            if a[i] > prominence * max(a[j], a[k]):
                out.append((float(f[i]), float(a[i])))
    return out


def plot_all(out_dir, tag, f, zt, raw):
    """PNG plots: (1) |Z| of every probe pin for the baseline, (2) damping variants per VCC_DRV pin, (3) raw open-port board impedance (cavity/island resonances) with the
    10 MHz..20 GHz band shaded. Uses matplotlib (Agg backend: no display)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fg = f / 1e9
    fig, ax = plt.subplots(figsize=(10, 5.5))
    for p in zt["base"]:
        ax.loglog(fg, zt["base"][p], label=p)
    ax.axvspan(0.01, 20, color="0.93")
    ax.set_xlabel("Frequency [GHz]")
    ax.set_ylabel("|Z| [ohm]")
    ax.set_title("Tiny TDR PDN impedance at the IC supply pins (SIwave %s + lumped parts [?])" % tag)
    ax.grid(True, which="both", alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(os.path.join(out_dir, "Z_%s_base_all_rails.png" % tag), dpi=130)
    plt.close(fig)
    for p in ("U2_VCC", "U3_VCC"):
        fig, ax = plt.subplots(figsize=(10, 5.5))
        for vn in zt:
            ax.loglog(fg, zt[vn][p], label=vn)
        ax.set_xlabel("Frequency [GHz]")
        ax.set_ylabel("|Z| [ohm]")
        ax.set_title("%s: baseline and damping variants" % p)
        ax.grid(True, which="both", alpha=0.3)
        ax.legend(fontsize=8)
        fig.tight_layout()
        fig.savefig(os.path.join(out_dir, "Z_%s_variants_%s.png" % (tag, p)), dpi=130)
        plt.close(fig)
    fig, ax = plt.subplots(figsize=(10, 5.5))
    for n in ("U2_VCC", "U3_VCC", "U1_3V3", "C9_3V3", "U1_VBAT", "U1_VBUS"):
        if n in raw:
            ax.loglog(fg, raw[n], label=n)
    ax.axvspan(0.01, 20, color="0.93")
    ax.set_xlabel("Frequency [GHz]")
    ax.set_ylabel("|Z| of the bare board, other ports open [ohm]")
    ax.set_title("Bare-board plane/island impedance (cavity resonances), SIwave %s" % tag)
    ax.grid(True, which="both", alpha=0.3)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(out_dir, "Zraw_%s_cavity.png" % tag), dpi=130)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--s17p", required=True)
    ap.add_argument("--variants", default="all")
    ap.add_argument("--tag", default="v7")
    ap.add_argument("--out-dir", default=os.path.join(HERE, "..", "results"))
    a = ap.parse_args()
    f, S, z0, names = read_ts(a.s17p)
    print("ports", len(names), "points", len(f), "f %.3g..%.3g Hz" % (f[0], f[-1]), "z0", z0)
    Zb = s2z(S, z0)
    os.makedirs(a.out_dir, exist_ok=True)
    idx = {n: i for i, n in enumerate(names)}
    print("ferrite |Z| at 100 MHz = %.0f ohm" % abs(zfb(np.array([100e6]))[0]))
    summ = {"f_points": len(f), "z0": z0, "variants": {}}
    vs = VARIANTS if a.variants == "all" else {k: VARIANTS[k] for k in a.variants.split(",")}
    # bare-board self impedance (ports open) as a sanity check of the extraction
    # raw board self impedance Z_kk with ALL ports of the net open and no parts connected: shows the cavity / island resonances without any loading
    raw = {n: np.abs(Zb[:, i, i]) for n, i in idx.items()}
    summ["raw_open"] = {n: {"absZ_key": [float(np.interp(k, f, v)) for k in KEY_F], "peaks": peaks(f, Zb[:, idx[n], idx[n]], prominence=1.1)} for n, v in raw.items()}
    np.savetxt(os.path.join(a.out_dir, "Zraw_%s.csv" % a.tag), np.array([f] + [raw[n] for n in names]).T, delimiter=",", header="f_Hz," + ",".join(names), comments="")
    zt_all = {}
    summ["bare_open_ports_absZ_at_key"] = {n: [float(np.interp(k, f, np.abs(Zb[:, i, i]))) for k in KEY_F] for n, i in idx.items()}
    for vn, var in vs.items():
        Y = terminate(f, Zb, names, var)
        Zt = np.linalg.inv(Y)
        rec = {}
        cols = ["f_Hz"]
        data = [f]
        for rail, pl in PROBES.items():
            for p in pl:
                z = Zt[:, idx[p], idx[p]]
                rec[p] = {"rail": rail, "absZ_key": [float(np.interp(k, f, np.abs(z))) for k in KEY_F], "peaks": peaks(f, z), "min_absZ": float(np.abs(z).min()),
                          "absZ_max_10M_20G": float(np.abs(z)[(f >= 10e6) & (f <= 20e9)].max())}
                cols += [p + "_absZ", p + "_phase_deg"]
                data += [np.abs(z), np.angle(z, deg=True)]
        # impedance at the capacitor locations with that capacitor removed (what the rest of the PDN presents to the capacitor)
        for p in PORT_CAP:
            Yp = terminate(f, Zb, names, var, drop_cap_of=p)
            z = np.linalg.inv(Yp)[:, idx[p], idx[p]]
            rec[p + "_nocap"] = {"rail": "at cap", "absZ_key": [float(np.interp(k, f, np.abs(z))) for k in KEY_F], "peaks": peaks(f, z)}
            cols += [p + "_nocap_absZ"]
            data += [np.abs(z)]
        summ["variants"][vn] = rec
        zt_all[vn] = {p: np.abs(Zt[:, idx[p], idx[p]]) for pl in PROBES.values() for p in pl}
        np.savetxt(os.path.join(a.out_dir, "Z_%s_%s.csv" % (a.tag, vn)), np.array(data).T, delimiter=",", header=",".join(cols), comments="")
    json.dump(summ, open(os.path.join(a.out_dir, "z_summary_%s.json" % a.tag), "w"), indent=1)
    plot_all(a.out_dir, a.tag, f, zt_all, raw)
    for p, r in summ["variants"]["base"].items():
        print("%-14s |Z|@key %s peaks %s" % (p, ["%.3g" % x for x in r["absZ_key"]], [(round(x[0] / 1e6, 1), round(x[1], 2)) for x in r["peaks"]][:8]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
