"""check_v10.py - v10 check of the SPICE-proposed supply capacitor set (C11..C20, no R20) with the REAL placement ports of the SIwave v10 EDB.

PURPOSE  Attach the cap models (Murata GRM033R61A225ME47 measured S2P, 22 uF 0805 R-L-C, all [?] derated) at the NEW cap-pad ports N_C11, N_C13..N_C20 (pad 1 of each capacitor, GND via in its
         ground pad, see placement_v10.json) of the 26-port bare-board Z-matrix, add the existing parts (C2, C5, C6, C7, C9, C10, FB1, Q1, VRM, battery) as in pdn_postprocess.terminate, and compare
         |Z| at U2_VCC, U3_VCC, U1_3V3, U1_VBAT with Z_target/1.2 per band (bands, currents, Z_target from spice_pdn\\scripts\\pdn_cap_design.py, v3 report). Time-domain ripple with the
         transfer-impedance method (V_U2 = Z22 I2 + Z23 I3, V_U3 = Z32 I2 + Z33 I3) with the ngspice currents i_supply_tranA/B.npz.
USAGE    python -B check_v10.py [--lf <v10lf s26p>] [--hf <v10 s26p>] [--out-dir ..\\results]   (Python 3.12, numpy, scikit-rf 2.3, matplotlib; reads spice_pdn\\ read-only)
PARAMETERS  --lf  10 kHz..20 GHz interpolating sweep (used below 1 MHz); --hf  1 MHz..20 GHz discrete sweep; --out-dir results folder.  Constants: CASES below.
OUTPUT   v10_band_check.csv, v10_summary.json, v10_Z_<case>.csv, Z_v10_pins.png.  No other state change.
EXAMPLE  python -B check_v10.py   -> prints PASS/FAIL per band for the cases 'v10_real', 'spice_ideal_at_pin' ; exit 0
STATUS   2026-12-31: verified on the v10 SIwave solve (26 ports). Cap models provisional [?]; C12 sits at the J1 port (pin U1.15 is under the module, see report).
"""
import argparse
import importlib.util
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SPICE = r"D:\Ansys_proj\Tiny_TDR_RF\spice_pdn"
sys.argv_backup = sys.argv
sys.argv = [sys.argv[0], "--noiso"]   # pdn_cap_design reads --noiso at import (v3 constants: no R20)
spec = importlib.util.spec_from_file_location("pdn_cap_design", os.path.join(SPICE, "scripts", "pdn_cap_design.py"))
cd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cd)
sys.argv = sys.argv_backup
pp = cd.load_pp()
# case name -> list of (port, model, count). Murata 0201 at each new pad port; C11 0805 at N_C11; C12 0805 either at the J1 port (real) or at the XIAO pin (SPICE assumption).
REAL = [("N_C%d" % k, "2u2_0201_MUR", 1) for k in (13, 14, 15, 16, 17, 18, 19, 20)] + [("N_C11", "22u_0805_X5R", 1), ("J1_VBAT", "22u_0805_X5R", 1)]
IDEAL = [("U2_VCC", "2u2_0201_MUR", 4), ("U3_VCC", "2u2_0201_MUR", 4), ("U1_3V3", "22u_0805_X5R", 1), ("U1_VBAT", "22u_0805_X5R", 1)]   # SPICE v3 assumption: parts exactly at the pin ports
CASES = {"v10_real": REAL, "spice_ideal_at_pin": IDEAL, "no_new_caps": []}
EXTRA_L = [0.0, 0.1e-9, 0.2e-9]
EXTRA_L_IDEAL = [0.0, 0.1e-9, 0.2e-9, 0.3e-9, 0.5e-9, 0.8e-9, 1.0e-9, 1.5e-9]   # [H] series L per cap added to the at-pin SPICE case: finds the mounting L that the real placement is equivalent to   # [H] additional series inductance per capacitor for the sensitivity run (SPICE: +0.1 nH per cap failed) | sensitivity choice


def load(a):
    f8, S8, z0, n8 = pp.read_ts(a.lf)
    f9, S9, z09, n9 = pp.read_ts(a.hf)
    assert n8 == n9 and z0 == z09
    Z8, Z9 = pp.s2z(S8, z0), pp.s2z(S9, z0)
    m = f8 < f9[0]
    return np.r_[f8[m], f9], np.concatenate([Z8[m], Z9]), n9


def build(f, Zb, names, parts, cz, extra_l=0.0):
    pp.BAT = dict(cd.BATTERY)
    Y = pp.terminate(f, Zb, names, [])
    idx = {n: i for i, n in enumerate(names)}
    w = 2 * np.pi * f
    for (port, model, cnt) in parts:
        i = idx[port]
        Y[:, i, i] += cnt / (cz[model] + 1j * w * extra_l)
    return np.linalg.inv(Y), idx


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lf", default=os.path.join(HERE, "..", "edb", "tiny_tdr_pdn_ports_v10lf.s26p"))
    ap.add_argument("--hf", default=os.path.join(HERE, "..", "edb", "tiny_tdr_pdn_ports_v10.s26p"))
    ap.add_argument("--out-dir", default=os.path.join(HERE, "..", "results"))
    a = ap.parse_args()
    f, Zb, names = load(a)
    print("ports", len(names), "points", len(f))
    cz = {n: cd.cap_z(n, f) for n in cd.LIB}
    rows = cd.bands(False)
    out = {"bands": [], "sens": {}, "ripple": {}}
    zs = {}
    for cn, parts in CASES.items():
        Zi, idx = build(f, Zb, names, parts, cz)
        zs[cn] = {p: Zi[:, idx[p], idx[p]] for p in ("U2_VCC", "U3_VCC", "U1_3V3", "U1_VBAT")}
        zs[cn]["X_U2_U3"] = Zi[:, idx["U2_VCC"], idx["U3_VCC"]]
        for (probe, lab, flo, fhi, dI, rail) in rows:
            m = (f >= flo) & (f <= fhi)
            z = np.abs(zs[cn][probe][m])
            lim = cd.ztarget((probe, lab, flo, fhi, dI, rail)) / cd.MARGIN
            out["bands"].append({"case": cn, "probe": probe, "band": lab, "f_lo": flo, "f_hi": fhi, "limit_Zt_over_1p2": lim, "max_absZ": float(z.max()), "f_at_max": float(f[m][z.argmax()]),
                                 "ratio": float(z.max() / lim), "PASS_1p2": bool(z.max() <= lim), "PASS_1p0": bool(z.max() <= lim * cd.MARGIN)})
        np.savetxt(os.path.join(a.out_dir, "v10_Z_%s.csv" % cn), np.array([f] + [np.abs(zs[cn][p]) for p in zs[cn]]).T, delimiter=",", header="f_Hz," + ",".join(zs[cn]), comments="")
    # sensitivity: extra inductance per capacitor in the real placement (new caps only)
    for el in EXTRA_L:
        Zi, idx = build(f, Zb, names, CASES["v10_real"], cz, el)
        worst = 0
        for (probe, lab, flo, fhi, dI, rail) in rows:
            m = (f >= flo) & (f <= fhi)
            lim = cd.ztarget((probe, lab, flo, fhi, dI, rail)) / cd.MARGIN
            worst = max(worst, float(np.abs(Zi[:, idx[probe], idx[probe]])[m].max() / lim))
        out["sens"]["extraL_%.1fnH" % (el * 1e9)] = worst
    for el in EXTRA_L_IDEAL:
        Zi, idx = build(f, Zb, names, CASES["spice_ideal_at_pin"], cz, el)
        rr = {}
        for (probe, lab, flo, fhi, dI, rail) in rows:
            m = (f >= flo) & (f <= fhi)
            lim = cd.ztarget((probe, lab, flo, fhi, dI, rail)) / cd.MARGIN
            rr[probe + "|" + lab] = round(float(np.abs(Zi[:, idx[probe], idx[probe]])[m].max() / lim), 2)
        out["sens"]["ideal_plus_%.1fnH" % (el * 1e9)] = rr
    # ripple (transfer impedance) with ngspice currents
    DT = 2e-12
    for case in ("tranA", "tranB"):
        d = np.load(os.path.join(SPICE, "results", "i_supply_%s.npz" % case))
        t = d["t"]
        tu = np.arange(t[0], t[-1], DT)
        n = len(tu)
        fr = np.fft.rfftfreq(n, DT)
        lf = np.log10(np.maximum(fr, f[0]))

        def zint(z):
            Zi_ = np.interp(lf, np.log10(f), z.real) + 1j * np.interp(lf, np.log10(f), z.imag)
            return np.where(fr > f[-1], z[-1], Zi_)
        I2 = np.fft.rfft(np.interp(tu, t, d["i2"]) - np.mean(np.interp(tu, t, d["i2"])[:50]))
        I3r = np.fft.rfft(np.interp(tu, t, d["i3"]) - np.mean(np.interp(tu, t, d["i3"])[:50]))
        for cn in ("v10_real", "no_new_caps", "spice_ideal_at_pin"):
            zz = zs[cn]
            for fc in (None, 0.81e9):
                I3 = I3r if fc is None else I3r / (1 + 1j * fr / fc)
                # transfer-impedance: voltage at U2 pin = Z22 I2 + Z23 I3; at U3 pin = Z32 I2 + Z33 I3 (Z23 = Z32, reciprocal network); Z22 etc. from the same Y inverse
                Zi, idx = build(f, Zb, names, CASES[cn], cz)
                z22, z33, z23 = zint(Zi[:, idx["U2_VCC"], idx["U2_VCC"]]), zint(Zi[:, idx["U3_VCC"], idx["U3_VCC"]]), zint(Zi[:, idx["U2_VCC"], idx["U3_VCC"]])
                v2 = np.max(np.abs(np.fft.irfft(I2 * z22 + I3 * z23, n)))
                v3 = np.max(np.abs(np.fft.irfft(I2 * z23 + I3 * z33, n)))
                out["ripple"]["%s|%s|%s" % (case, cn, "raw" if fc is None else "IBIS0.81GHz")] = {"U2_mV": 1e3 * float(v2), "U3_mV": 1e3 * float(v3)}
    json.dump(out, open(os.path.join(a.out_dir, "v10_summary.json"), "w"), indent=1)
    import csv
    with open(os.path.join(a.out_dir, "v10_band_check.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(out["bands"][0]))
        w.writeheader()
        w.writerows(out["bands"])
    for r in out["bands"]:
        print("%-18s %-7s %-38s lim %.3f max %.3f @%.3g Hz ratio %.2f %s" % (r["case"], r["probe"], r["band"], r["limit_Zt_over_1p2"], r["max_absZ"], r["f_at_max"], r["ratio"], "PASS" if r["PASS_1p2"] else "FAIL"))
    print("sensitivity (worst ratio vs Zt/1.2):", out["sens"])
    for k, v in out["ripple"].items():
        print("ripple", k, "U2 %.1f mV U3 %.1f mV" % (v["U2_mV"], v["U3_mV"]))
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axs = plt.subplots(2, 2, figsize=(12, 8))
    for ax, p in zip(axs.flat, ("U2_VCC", "U3_VCC", "U1_3V3", "U1_VBAT")):
        for cn in zs:
            ax.loglog(f, np.abs(zs[cn][p]), label=cn)
        for (probe, lab, flo, fhi, dI, rail) in rows:
            if probe == p:
                lim = cd.ztarget((probe, lab, flo, fhi, dI, rail)) / cd.MARGIN
                ax.hlines(lim, flo, fhi, colors="k", linestyles="--")
        ax.set_title(p)
        ax.grid(True, which="both", alpha=0.3)
        ax.set_xlabel("Hz")
        ax.set_ylabel("|Z| [ohm]")
    axs[0, 0].legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(os.path.join(a.out_dir, "Z_v10_pins.png"), dpi=120)
    return 0


if __name__ == "__main__":
    sys.exit(main())
