"""v3_sensitivity.py - minimum capacitor count on VCC_DRV (no isolation) versus margin, derating and mounting inductance.

Purpose : documents how robust the v3 design (no R20) is: re-runs the greedy search of pdn_cap_design.py for margins 1.0/1.2/1.3/1.5 and
          checks the chosen set with extra mounting inductance (+0.1 / +0.2 nH per capacitor) and stronger DC-bias derating.
Usage   : cd D:\\Ansys_proj\\Tiny_TDR_RF\\spice_pdn ; python -B scripts\\v3_sensitivity.py   (needs siwave v8/v9 s17p; about 1 min)
Output  : results_v3\\sensitivity_v3.json and a printed table. Status: synthetic only [?]. State: writes that one file only.
"""
import sys, json, os
sys.argv = [sys.argv[0], "--noiso"]
sys.path.insert(0, os.path.dirname(__file__))
import numpy as np
import pdn_cap_design as P

pp = P.load_pp(); f, Zb, names = P.board(pp); net = P.Net(pp, f, Zb, names)
out = {}
for marg in (1.0, 1.2, 1.3, 1.5):
    P.MARGIN = marg
    parts, worst, hist = P.greedy(net, P.bands(False), "VCC_DRV", {})
    out["margin_%.1f" % marg] = {"parts": {"|".join(k): v for k, v in parts.items()}, "count": sum(parts.values()), "worst_ratio": worst}
    print("margin", marg, "parts", sum(parts.values()), parts, "worst ratio %.3f" % worst)
P.MARGIN = 1.2
parts, _, _ = P.greedy(net, P.bands(False), "VCC_DRV", {})
for tag, dL, k in (("ESL +0.1 nH", 0.1e-9, 0.5), ("ESL +0.2 nH", 0.2e-9, 0.5), ("derating x0.35", 0, 0.35)):
    n2 = P.Net(pp, f, Zb, names)
    kind, p, d = P.LIB["2u2_0201_MUR"]
    P.LIB["2u2_0201_MUR"] = (kind, (p[0], p[1], k), d)
    n2.cz["2u2_0201_MUR"] = P.cap_z("2u2_0201_MUR", f) + 1j * 2 * np.pi * f * dL
    z = n2.probes(parts)
    _, w = P.worst_ratio(f, z, P.bands(False), {"U2_VCC", "U3_VCC"})
    out[tag] = w; print(tag, "worst ratio to Z_t/1.2 = %.3f" % w)
    P.LIB["2u2_0201_MUR"] = (kind, p, d)
json.dump(out, open(os.path.join(P.RES, "sensitivity_v3.json"), "w"), indent=1)
