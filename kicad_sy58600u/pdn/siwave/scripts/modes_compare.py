"""modes_compare.py - compare SIwave bare-board resonances (|Z| maxima with ports open) with the analytical rectangular-cavity modes, and analyse the GND via fence.

PURPOSE  (1) For each net with a plane/island on In2.Cu, list the SIwave |Z11| peaks (z_summary_<tag>.json 'raw_open') and the nearest analytical mode f_mn of the bounding-box cavity
             (pdn_analytic.modes) with the relative difference; (2) GND stitching: nearest-neighbour via spacing and the largest gap between GND vias along the board perimeter,
             compared with lambda_g/20 and lambda_g/10 at 5, 10 and 20 GHz.
USAGE    python -B modes_compare.py --summary ..\\results\\z_summary_v9.json --board ..\\results\\board_pdn_vias.json [--out ..\\results\\modes_compare.json]
PARAMETERS  --summary  postprocess JSON; --board  extract_board_pdn.py JSON incl. gnd_vias_mm; --out  result JSON.  TOL_MATCH: relative window to call a peak 'matched' (see constant).
OUTPUT   printed tables + JSON. Read-only otherwise. Status: verified 2026-12-31 on the v9 data.
EXAMPLE  python -B modes_compare.py   -> prints the mode table and 'max perimeter gap ... mm'
"""
import argparse
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pdn_analytic as pa

TOL_MATCH = 0.12   # [-] a SIwave peak counts as matching an analytical mode when |f_sim/f_mn - 1| <= 12 %; choice: bounding-box approximation of notched/islanded copper is good to ~10 % [?]
# nets and the SIwave ports used as probes of their plane/island; geometry bbox [mm] from board_pdn.json (In2.Cu zones)
NETS = {"VCC_DRV island": ("U2_VCC", 21.55, 7.17), "VBAT island": ("J1_VBAT", 53.4, 14.1), "+3V3 pour": ("C9_3V3", 88.0, 34.0)}
PERIM_STEP_MM = 0.5   # [mm] sampling step along the board perimeter for the via-gap search


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--summary", default=os.path.join(HERE, "..", "results", "z_summary_v9.json"))
    ap.add_argument("--board", default=os.path.join(HERE, "..", "results", "board_pdn_vias.json"))
    ap.add_argument("--out", default=os.path.join(HERE, "..", "results", "modes_compare.json"))
    a = ap.parse_args()
    sm = json.load(open(a.summary))
    bd = json.load(open(a.board))
    res = {"modes": {}, "stitch": {}}
    for nm, (port, w, h) in NETS.items():
        pk = sm["raw_open"][port]["peaks"]
        ms = pa.modes(w * 1e-3, h * 1e-3, pa.ER_PREPREG, 20e9)
        rows = []
        for fpk, z in pk:
            best = min(ms, key=lambda t: abs(t[0] - fpk)) if ms else None
            rel = (fpk / best[0] - 1) if best else None
            rows.append({"f_sim_MHz": round(fpk / 1e6, 1), "absZ_ohm": round(z, 2), "f_mn_MHz": round(best[0] / 1e6, 1) if best else None, "mn": best[1:] if best else None,
                         "rel_diff": round(rel, 3) if rel is not None else None, "matched": bool(best and abs(rel) <= TOL_MATCH)})
        res["modes"][nm] = rows
        print("\n%s (probe %s, bbox %.1f x %.1f mm, er %.1f): %d peaks" % (nm, port, w, h, pa.ER_PREPREG, len(pk)))
        for r in rows:
            print("  sim %8.1f MHz |Z| %8.2f ohm  nearest f_mn %8.1f MHz (m,n)=%s  d=%+.1f %%  %s" % (r["f_sim_MHz"], r["absZ_ohm"], r["f_mn_MHz"] or 0, r["mn"], 100 * (r["rel_diff"] or 0), "match" if r["matched"] else "-"))
    v = np.array(bd["gnd_vias_mm"])
    x0, y0, W, H = bd["outline_bbox_mm"]
    nn = []
    for i in range(len(v)):
        d = np.hypot(v[:, 0] - v[i, 0], v[:, 1] - v[i, 1])
        d[i] = 1e9
        nn.append(d.min())
    per = []
    for t in np.arange(0, 2 * (W + H), PERIM_STEP_MM):
        if t < W:
            p = (x0 + t, y0)
        elif t < W + H:
            p = (x0 + W, y0 + t - W)
        elif t < 2 * W + H:
            p = (x0 + W - (t - W - H), y0 + H)
        else:
            p = (x0, y0 + H - (t - 2 * W - H))
        per.append((p, float(np.hypot(v[:, 0] - p[0], v[:, 1] - p[1]).min())))
    dm = np.array([d for _, d in per])
    # largest stretch of the perimeter without a via within `reach` mm
    res["stitch"] = {"n_gnd_vias": len(v), "median_nn_mm": float(np.median(nn)), "max_nn_mm": float(max(nn)),
                     "perimeter_mm": 2 * (W + H), "median_dist_to_edge_via_mm": float(np.median(dm)), "max_dist_to_edge_via_mm": float(dm.max())}
    for reach in (2.0, 5.0, 10.0):
        bad = dm > reach
        run = best = 0
        for b in bad:
            run = run + 1 if b else 0
            best = max(best, run)
        res["stitch"]["longest_edge_stretch_without_via_within_%gmm" % reach] = best * PERIM_STEP_MM
    for fg in (5e9, 10e9, 20e9):
        lam = pa.C0 / (fg * math.sqrt(pa.ER_PREPREG)) * 1e3
        res["stitch"]["lambda_g_%gGHz_mm" % (fg / 1e9)] = lam
        res["stitch"]["lambda_g/20_%gGHz_mm" % (fg / 1e9)] = lam / 20
        res["stitch"]["lambda_g/10_%gGHz_mm" % (fg / 1e9)] = lam / 10
    print("\nSTITCH:", json.dumps(res["stitch"], indent=1))
    json.dump(res, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
