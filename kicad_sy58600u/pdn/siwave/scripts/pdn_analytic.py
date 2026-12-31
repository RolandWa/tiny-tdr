"""pdn_analytic.py - analytical cavity resonances of the Tiny TDR plane pairs/islands and a lumped-element PDN cross-check (no field solver).

PURPOSE  (1) Rectangular-cavity modes f_mn = c / (2 sqrt(er)) * sqrt((m/a)^2 + (n/b)^2) for the board outline and for every power island of In2.Cu, with the modes that fall
             inside the band of interest (10 MHz..20 GHz) counted/listed; (2) plane capacitance C = e0 er A / d for every plane pair; (3) lumped-RLC impedance of each rail
             (plane C + decoupling capacitors with ESR/ESL + mounting L) as a cross-check of the SIwave result (pdn_postprocess.py).
USAGE    python -B pdn_analytic.py [--out ..\\results\\analytic.json]     (Python 3.12, numpy; reads ..\\results\\board_pdn.json written by extract_board_pdn.py)
PARAMETERS  --out  JSON file with cavity modes, plane capacitances and lumped Z(f) tables (default ..\\results\\analytic.json).  Constants: see CONSTANTS below.
OUTPUT   JSON + printed tables. Read-only otherwise. Status: verified 2026-12-31 (numbers re-derived by hand for f10 of the board and of the islands).
EXAMPLE  python -B pdn_analytic.py   -> prints "board 88.1x34.1 mm, er 4.5: f10 = 0.80 GHz ..." and writes analytic.json
NOTES    Rectangle approximation uses the bounding box of each copper region; real filled areas are smaller/notched, so true modes are somewhat higher (island) or shifted
         (notched outline). Open-edge fringing is ignored (it lowers f by about d/a, here < 0.2 % for d = 0.0994 mm and < 1.5 % for the 1.265 mm core).
"""
import argparse
import json
import math
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
# ---------------------------------------------------------------- CONSTANTS
C0 = 299792458.0          # [m/s] speed of light in vacuum (exact)
EPS0 = 8.8541878128e-12   # [F/m] vacuum permittivity (CODATA)
ER_PREPREG = 4.5          # [-] 3313 prepreg Dk at 1 GHz, KB-6064 card p.2 [V] (MATERIAL_PARAMETERS_LAMINATES.md, L1 p.2); Df 0.017
ER_CORE = 4.6             # [-] KB-6164 core Dk at 1 GHz, card p.1 [V]; Df 0.016
D_PREPREG = 0.0994e-3     # [m] prepreg thickness F.Cu-In1 and In2-B.Cu (JLC04161H-3313 stackup, HARDWARE_CATALOG / KiCad stackup) [V]
D_CORE = 1.265e-3         # [m] core thickness In1-In2 [V]
F_MIN, F_MAX = 10e6, 20e9  # [Hz] RF band of interest of the task (10 MHz..20 GHz, design goal 20 GHz TDR edge)
# Lumped capacitor models: (C [F], ESR [ohm], ESL [H]) - PROVISIONAL [?]. ESL/ESR typical of MLCC from memory/KB 01-SIW-D3 (0603 100 nF: 0.7 nH/8 mohm [V/O]);
# 0402 values are scaled down [?]; 10 uF 0603 X5R/X7R at 3.3 V DC bias loses a large part of its capacitance (about -50 % at 3.3 V for 0603 10 uF 6.3 V [?]) -> derated here.
CAPS = {
    "10uF_0603": (5.0e-6, 0.010, 0.8e-9),    # 10 uF nominal, 5 uF with DC-bias derating [?], ESR 10 mohm [?], ESL 0.8 nH [?]
    "100nF_0402": (100e-9, 0.020, 0.5e-9),   # 100 nF, ESR 20 mohm [?], ESL 0.5 nH [?]
    "10nF_0402": (10e-9, 0.050, 0.5e-9),     # 10 nF, ESR 50 mohm [?], ESL 0.5 nH [?]
}
MOUNT_L = 0.6e-9          # [H] extra mounting inductance per capacitor: pad + via loop to the plane pair; order of magnitude [?] (the SIwave run replaces this by the real loop)
# Rails: net -> (plane island bbox [mm] w x h on In2.Cu, thickness to GND plane list, [decap list]); decap placement from the PCB (extract_board_pdn.py)
RAILS = {
    "VCC_DRV": {"w": 21.55, "h": 7.17, "caps": ["10uF_0603", "100nF_0402", "100nF_0402", "10nF_0402"]},   # C2, C6, C10, C7 (C5 10 nF joins VT_REF to VCC, not to GND)
    "+3V3": {"w": 88.0, "h": 34.0, "caps": ["10uF_0603"]},                                                   # C9
    "VBAT": {"w": 53.4, "h": 14.1, "caps": []},                                                              # no capacitor to GND on the VBAT rail in the schematic
}


def modes(a, b, er, fmax, nmax=60):
    """Return sorted list of (f [Hz], m, n) of the TM_mn modes of an a x b [m] rectangular cavity (magnetic walls) with relative permittivity er, f <= fmax."""
    out = []
    for m in range(0, nmax):
        for n in range(0, nmax):
            if m == 0 and n == 0:
                continue
            f = C0 / (2 * math.sqrt(er)) * math.hypot(m / a, n / b)
            if f <= fmax:
                out.append((f, m, n))
    return sorted(out)


def zcap(f, c, esr, esl):
    """Impedance of series RLC (C, ESR, ESL) at frequencies f [Hz] (array)."""
    w = 2 * np.pi * f
    return esr + 1j * w * esl + 1.0 / (1j * w * c)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(HERE, "..", "results", "analytic.json"))
    a = ap.parse_args()
    bd = json.load(open(os.path.join(HERE, "..", "results", "board_pdn.json")))
    W, H = bd["outline_bbox_mm"][2], bd["outline_bbox_mm"][3]
    res = {"cavities": {}, "plane_C": {}, "lumped": {}}
    regions = {"board outline (In1/In2/B.Cu stack)": (W, H)}
    for r, v in RAILS.items():
        regions[r + " island"] = (v["w"], v["h"])
    for nm, (w, h) in regions.items():
        for lab, er, d in (("In2-B.Cu GND (prepreg)", ER_PREPREG, D_PREPREG), ("In1 GND-In2 (core)", ER_CORE, D_CORE)):
            ms = modes(w * 1e-3, h * 1e-3, er, F_MAX)
            inband = [x for x in ms if x[0] >= F_MIN]
            res["cavities"][nm + " | " + lab] = {"w_mm": w, "h_mm": h, "er": er, "d_mm": d * 1e3, "n_modes_to_20GHz": len(ms),
                                               "first10_GHz": [(round(x[0] / 1e9, 3), x[1], x[2]) for x in ms[:10]], "in_band": len(inband) == len(ms)}
            print("%-40s %-24s er %.1f f10/f01 = %.3f/%.3f GHz, %d modes <= 20 GHz" % (nm, lab, er, C0 / (2 * math.sqrt(er) * w * 1e-3) / 1e9, C0 / (2 * math.sqrt(er) * h * 1e-3) / 1e9, len(ms)))
    zones = {z["net"]: z for z in bd["zones"] if z["layer"] == "In2.Cu"}
    f = np.logspace(4, math.log10(2e10), 600)
    for r, v in RAILS.items():
        net = "/" + r if not r.startswith("+") and r != "GND" else "/" + r
        fa = zones.get(net, {}).get("filled_mm2", v["w"] * v["h"])
        cpre = EPS0 * ER_PREPREG * fa * 1e-6 / D_PREPREG
        ccore = EPS0 * ER_CORE * fa * 1e-6 / D_CORE
        res["plane_C"][r] = {"filled_mm2": fa, "C_to_Bcu_GND_pF": cpre * 1e12, "C_to_In1_GND_pF": ccore * 1e12}
        print("%-8s filled In2 area %.1f mm2: C(In2-B.Cu) %.1f pF, C(In2-In1) %.1f pF" % (r, fa, cpre * 1e12, ccore * 1e12))
        y = 1j * 2 * np.pi * f * (cpre + ccore) + 0j       # plane capacitance (both neighbours) as the first admittance
        for c in v["caps"]:
            cc, esr, esl = CAPS[c]
            y = y + 1.0 / zcap(f, cc, esr, esl + MOUNT_L)
        z = 1.0 / y
        res["lumped"][r] = {"f_Hz": f[::12].tolist(), "absZ_ohm": np.abs(z)[::12].tolist()}
        # anti-resonances: local maxima of |Z|
        az = np.abs(z)
        pk = [(float(f[i]), float(az[i])) for i in range(1, len(f) - 1) if az[i] > az[i - 1] and az[i] > az[i + 1]]
        res["lumped"][r]["peaks"] = pk
        print("  lumped |Z| peaks (f MHz, ohm):", [(round(p[0] / 1e6, 2), round(p[1], 2)) for p in pk])
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    json.dump(res, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
