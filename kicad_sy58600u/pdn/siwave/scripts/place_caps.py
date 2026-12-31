"""place_caps.py - search free F.Cu space around U1/U2/U3 for the proposed capacitors C11..C20 (4 x 0201 at U2.8, 4 x 0201 at U3.5, 0805 at U1.12 and U1.15) and list the placements.

PURPOSE  Answers "do 4+4 0201 pads physically fit?" with a rule-based greedy search on the real copper of the board copy (dump_window_geometry.py) and gives the coordinates of
         every capacitor pad, its GND via in the ground pad and the distance to the target IC pin pad. Output feeds build_siwave_pdn_v10.py (ports in the EDB copy).
USAGE    python -B place_caps.py [--geom ..\\results\\window_geometry.json] [--out ..\\results\\placement_v10.json] [--png-dir ..\\results] [--relax-pad-gap]
         (Python 3.12, shapely 2, matplotlib)
PARAMETERS  see CONSTANTS. Coordinates: KiCad absolute mm (y down) and board-centre-relative mm (board centre = (150, 100) KiCad absolute, J3 at (150,100) = (0,0) [O]).
            --relax-pad-gap  PAD_GAP_MM 0.2 -> 0.1 (denser, still above the JLC 0.09 mm min spacing).
OUTPUT   placement_v10.json (ref, net, target pin, pad centres, orientation, GND via(s), distance pad1-to-pin pad, status PLACED/FAIL), PNG per window.
EXAMPLE  python -B place_caps.py   -> prints one dict per capacitor; exit 0; 'FAIL' = no site under the rules
STATE    read-only on inputs; writes results only. Status: verified 2026-12-31 (geometry rules, not a DRC: a KiCad DRC on the edited board is still required).
ALGORITHM Greedy search on a 0.05 mm grid x 4 orientations. Candidate valid when (a) P1 (net pad) clears copper of every other net (incl. GND pour) by CLEAR_MM and P2 (GND pad) clears
         every non-GND copper, (b) both pads clear every footprint pad and already placed cap pads by PAD_GAP_MM, (c) P1 overlaps existing copper of its own net by >= MIN_OVERLAP_MM2
         (no new track needed), (d) the GND via circle(s) in P2 clear non-GND copper by CLEAR_MM and P1. Cost = distance from P1 centre to the target pin pad. Minimum wins. Shapely.
NOTE     F.Cu GND pour is cleared around other nets by KiCad; P1 conflicts with GND are tested against the CURRENT fill, which is conservative (a refill would clear the pour).
"""
import argparse
import json
import math
import os
import sys

import numpy as np
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

HERE = os.path.dirname(os.path.abspath(__file__))
# ---------------------------------------------------------------- CONSTANTS (value | unit | origin)
CLEAR_MM = 0.10        # mm | min copper clearance between different nets on F.Cu | JLCPCB 4-layer min 0.09 mm; project rules min gap 0.1 mm (README R-PCB-3)
PAD_GAP_MM = 0.20      # mm | min gap new cap pad to any footprint pad / other new pad (assembly, stencil) | engineering choice [?]
MIN_OVERLAP_MM2 = 0.03  # mm2 | P1 overlap with same-net copper (pad is 0.46 x 0.40 = 0.18 mm2) | choice
VIA_PAD_MM = 0.45      # mm | GND via pad diameter in the cap ground pad | project via 0.45/0.2 mm (README R-PCB-3); via-in-pad needs plugged/filled via at JLCPCB [?]
STEP_MM = 0.05         # mm | grid step | choice
MAX_DIST_MM = 8.0      # mm | search radius around the target pad centre | choice
CENTRE = (150.0, 100.0)  # mm | KiCad absolute coordinates of the board centre
FOOT = {"0201": {"pad": (0.46, 0.40), "off": 0.32, "nvia": 1}, "0805": {"pad": (1.00, 1.45), "off": 0.95, "nvia": 2}}   # KiCad Capacitor_SMD.pretty C_0201_0603Metric / C_0805_2012Metric
CAPS = [
    ("C13", "U2", "/VCC_DRV", ("U2", "8"), "0201"), ("C14", "U2", "/VCC_DRV", ("U2", "8"), "0201"), ("C15", "U2", "/VCC_DRV", ("U2", "8"), "0201"), ("C16", "U2", "/VCC_DRV", ("U2", "8"), "0201"),
    ("C17", "U3", "/VCC_DRV", ("U3", "5"), "0201"), ("C18", "U3", "/VCC_DRV", ("U3", "5"), "0201"), ("C19", "U3", "/VCC_DRV", ("U3", "5"), "0201"), ("C20", "U3", "/VCC_DRV", ("U3", "5"), "0201"),
    ("C11", "U1_3V3", "/+3V3", ("U1", "12"), "0805"), ("C12", "U1_VBAT", "/VBAT", ("U1", "15"), "0805"),
]
BODY_MARGIN_MM = 0.3   # mm | extra keep-out around the U1 (XIAO module) footprint box | engineering choice [?]
STUB_OK = {"C11": 1.0, "C12": 4.0}   # ref -> max stub length [mm]: no same-net F.Cu copper reaches the free area at U1.12, so P1 may sit up to this far from own-net copper (a short track is then needed) | choice
NETOF = {"U2": "/VCC_DRV", "U3": "/VCC_DRV", "U1_3V3": "/+3V3", "U1_VBAT": "/VBAT"}


def pad_shapes(centre, axis_deg, size):
    """Pads P1/P2 of a cap centred at `centre`, pad-1 direction axis_deg. Returns P1, P2, c1, c2."""
    w, h = FOOT[size]["pad"]
    o = FOOT[size]["off"]
    ang = math.radians(axis_deg)
    out = []
    for s in (1, -1):
        cx, cy = centre[0] + s * o * math.cos(ang), centre[1] + s * o * math.sin(ang)
        out.append((affinity.rotate(box(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2), axis_deg, origin=(cx, cy)), (cx, cy)))
    return out[0][0], out[1][0], out[0][1], out[1][1]


def conflict(g, other):
    return other is not None and g.intersects(other) and g.intersection(other).area > 1e-6


def main():
    global PAD_GAP_MM
    ap = argparse.ArgumentParser()
    ap.add_argument("--geom", default=os.path.join(HERE, "..", "results", "window_geometry.json"))
    ap.add_argument("--out", default=os.path.join(HERE, "..", "results", "placement_v10.json"))
    ap.add_argument("--png-dir", default=os.path.join(HERE, "..", "results"))
    ap.add_argument("--relax-pad-gap", action="store_true")
    a = ap.parse_args()
    if a.relax_pad_gap:
        PAD_GAP_MM = 0.10
    G = json.load(open(a.geom))
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    res = []
    for wn in ("U2", "U3", "U1_3V3", "U1_VBAT"):
        g = G[wn]
        net = NETOF[wn]
        cu = {}
        pads = []
        for t in g["tracks"]:
            if t["layer"] == "F.Cu":
                cu.setdefault(t["net"], []).append(LineString([(t["x0"], t["y0"]), (t["x1"], t["y1"])]).buffer(t["w"] / 2))
        for v in g["vias"]:
            cu.setdefault(v["net"], []).append(Point(v["x"], v["y"]).buffer(v["d"] / 2))
        for p in g["pads"]:
            if "F.Cu" in p["layers"]:
                pg = Polygon(p["poly"]).buffer(0)
                cu.setdefault(p["net"], []).append(pg)
                pads.append((p["ref"], p["pad"], p["net"], pg))
        for z in g["zones"]:
            if z["layer"] == "F.Cu":
                for pl in z["polys"]:
                    cu.setdefault(z["net"], []).append(Polygon(pl["outer"], pl["holes"]).buffer(0))
        allcu = {n: unary_union(v) for n, v in cu.items()}
        placed = []
        for (ref, w2, cnet, (tref, tpin), size) in [c for c in CAPS if c[1] == wn]:
            tgt = [pg for (r, p, n, pg) in pads if r == tref and p == tpin]
            if not tgt:
                res.append({"ref": ref, "status": "FAIL", "why": "target pad not found in window"})
                continue
            tgt = tgt[0]
            tc = tgt.centroid
            non_net = unary_union([v for n, v in allcu.items() if n != cnet])
            non_gnd = unary_union([v for n, v in allcu.items() if n != "GND"])
            if ref in STUB_OK:   # free area is GND pour only: the pour is re-cleared by KiCad around the new pad, so GND is not a conflict for P1 here
                non_net = non_gnd if cnet != "GND" else non_net
                non_net = unary_union([v for n, v in allcu.items() if n not in (cnet, "GND")])
            padsall = unary_union([pg for (_, _, _, pg) in pads] + [x["p1"] for x in placed] + [x["p2"] for x in placed])
            own = allcu.get(cnet)
            # keep-out: body of the XIAO module U1 (module PCB lies on the pads, a cap under it collides) with BODY_MARGIN_MM; courtyards of other parts are covered by the pad gap rule
            keep = unary_union([box(f["bbox"][0] - BODY_MARGIN_MM, f["bbox"][1] - BODY_MARGIN_MM, f["bbox"][2] + BODY_MARGIN_MM, f["bbox"][3] + BODY_MARGIN_MM) for f in g["fps"] if f["ref"] == "U1"] or [Point(0, 0).buffer(0)])
            best = None
            for x in np.arange(tc.x - MAX_DIST_MM, tc.x + MAX_DIST_MM + 1e-9, STEP_MM):
                for y in np.arange(tc.y - MAX_DIST_MM, tc.y + MAX_DIST_MM + 1e-9, STEP_MM):
                    for ax in (0, 90, 180, 270):
                        p1, p2, c1, c2 = pad_shapes((x, y), ax, size)
                        d1 = tgt.distance(Point(c1))
                        if (best is not None and d1 >= best[0]) or d1 > MAX_DIST_MM:
                            continue
                        if ref in STUB_OK:
                            if own is None or p1.distance(own) > STUB_OK[ref]:
                                continue
                        elif own is None or p1.intersection(own).area < MIN_OVERLAP_MM2:
                            continue
                        if p1.intersects(keep) or p2.intersects(keep):
                            continue
                        if conflict(p1.buffer(CLEAR_MM), non_net) or conflict(p2.buffer(CLEAR_MM), non_gnd):
                            continue
                        if p1.buffer(PAD_GAP_MM).intersects(padsall) and p1.buffer(PAD_GAP_MM).intersection(padsall).area > 1e-6:
                            continue
                        if p2.buffer(PAD_GAP_MM).intersects(padsall) and p2.buffer(PAD_GAP_MM).intersection(padsall).area > 1e-6:
                            continue
                        if FOOT[size]["nvia"] == 1:
                            vias = [c2]
                        else:
                            ang = math.radians(ax + 90)
                            vias = [(c2[0] + s * 0.45 * math.cos(ang), c2[1] + s * 0.45 * math.sin(ang)) for s in (1, -1)]
                        ok = True
                        for vv in vias:
                            vc = Point(vv).buffer(VIA_PAD_MM / 2 + CLEAR_MM)
                            if conflict(vc, non_gnd) or vc.intersects(p1):
                                ok = False
                        if ok:
                            best = (d1, (x, y), ax, p1, p2, c1, c2, vias)
            if best is None:
                res.append({"ref": ref, "net": cnet, "target": "%s.%s" % (tref, tpin), "size": size, "status": "FAIL", "why": "no valid site within %.1f mm" % MAX_DIST_MM})
                continue
            d1, c, ax, p1, p2, c1, c2, vias = best
            placed.append({"p1": p1, "p2": p2})
            r2 = lambda v: [round(v[0], 3), round(v[1], 3)]
            res.append({"ref": ref, "net": cnet, "target": "%s.%s" % (tref, tpin), "size": size, "status": "PLACED", "window": wn, "axis_deg": ax,
                        "pad1_abs_mm": r2(c1), "pad2_abs_mm": r2(c2), "gnd_vias_abs_mm": [r2(v) for v in vias],
                        "pad1_rel_mm": r2((c1[0] - CENTRE[0], c1[1] - CENTRE[1])), "pad2_rel_mm": r2((c2[0] - CENTRE[0], c2[1] - CENTRE[1])),
                        "gnd_vias_rel_mm": [r2((v[0] - CENTRE[0], v[1] - CENTRE[1])) for v in vias],
                        "dist_pad1_to_pin_pad_mm": round(d1, 3), "pad1_centre_to_pin_centre_mm": round(math.hypot(c1[0] - tc.x, c1[1] - tc.y), 3),
                        "target_pin_abs_mm": r2((tc.x, tc.y)), "pad1_to_via_mm": round(math.hypot(c1[0] - vias[0][0], c1[1] - vias[0][1]), 3)})
        fig, ax_ = plt.subplots(figsize=(9, 7))
        for n, gm in allcu.items():
            for pg in (gm.geoms if hasattr(gm, "geoms") else [gm]):
                if pg.geom_type == "Polygon":
                    xs, ys = pg.exterior.xy
                    ax_.fill(xs, ys, alpha=0.3, color="tab:red" if n == "GND" else ("tab:blue" if n == net else "tab:green"))
        for r in res:
            if r.get("window") == wn:
                for k in ("pad1_abs_mm", "pad2_abs_mm"):
                    ax_.plot(*r[k], "ks", ms=3)
                for v in r["gnd_vias_abs_mm"]:
                    ax_.plot(*v, "yo", ms=4, mec="k")
                ax_.text(r["pad1_abs_mm"][0], r["pad1_abs_mm"][1] - 0.2, r["ref"], fontsize=7)
        for (r_, p_, n_, pg) in pads:
            xs, ys = pg.exterior.xy
            ax_.plot(xs, ys, "k-", lw=0.4)
            ax_.text(pg.centroid.x, pg.centroid.y, "%s.%s" % (r_, p_), fontsize=5)
        ax_.set_xlim(tc.x - 5, tc.x + 5)
        ax_.set_ylim(tc.y + 5, tc.y - 5)
        ax_.set_aspect("equal")
        ax_.set_title("Window %s F.Cu: red GND, blue %s, green other; squares = new pads, yellow = GND vias" % (wn, net))
        fig.savefig(os.path.join(a.png_dir, "placement_v10_%s.png" % wn), dpi=140)
        plt.close(fig)
    json.dump(res, open(a.out, "w"), indent=1)
    for r in res:
        print(r)
    return 0


if __name__ == "__main__":
    sys.exit(main())
