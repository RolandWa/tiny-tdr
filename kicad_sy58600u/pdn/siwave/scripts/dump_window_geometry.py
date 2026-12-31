"""dump_window_geometry.py - dump all F.Cu / B.Cu copper (pads, tracks, vias, filled zones) and footprint courtyards inside rectangular windows of the Tiny TDR PCB copy to JSON.

PURPOSE  Input of place_caps.py (free-space / pad-fit search for the proposed 0201 and 0805 capacitors C11..C20 around U1, U2, U3).
USAGE    "C:\\Program Files\\KiCad\\10.0\\bin\\python.exe" dump_window_geometry.py [--pcb <copy>] [--out <json>]   (KiCad python, needs pcbnew; read-only)
PARAMETERS  --pcb  board COPY (default ..\\inputs\\tiny_tdr_sy58600u.kicad_pcb, state 7b66a33);  --out  JSON (default ..\\results\\window_geometry.json).
            WINDOWS (below): name -> [x0, y0, x1, y1] in KiCad absolute mm (y down).
OUTPUT   JSON {window: {pads:[{ref,pad,net,layer,poly:[[x,y]..]}], tracks:[{net,layer,x0,y0,x1,y1,w}], vias:[{net,x,y,d,drill}], zones:[{net,layer,polys:[[[x,y]..]]}], fps:[{ref,x,y,rot,layer,court:[x0,y0,x1,y1]}]}}.
EXAMPLE  "C:\\Program Files\\KiCad\\10.0\\bin\\python.exe" dump_window_geometry.py   -> results\\window_geometry.json
STATE    read-only on the board copy; writes the JSON. Status: verified 2026-12-31.
"""
import argparse
import json
import os
import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
NM = 1e6  # [nm/mm] KiCad internal unit is 1 nm
# Windows [mm, KiCad absolute frame, y down]: generous boxes around U2 (140.21, 90.85), U3 (156.39, 89.47), U1 pins 12/15 (184.45, 108.19)/(182.29, 95.64) and C9 (184.0, 111.35)
WINDOWS = {"U2": [133.0, 85.0, 150.0, 98.0], "U3": [150.0, 83.0, 165.0, 97.0], "U1_3V3": [176.0, 100.0, 195.0, 118.0], "U1_VBAT": [176.0, 88.0, 195.0, 103.0]}


def inside(x, y, w):
    return w[0] <= x <= w[2] and w[1] <= y <= w[3]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pcb", default=os.path.join(HERE, "..", "inputs", "tiny_tdr_sy58600u.kicad_pcb"))
    ap.add_argument("--out", default=os.path.join(HERE, "..", "results", "window_geometry.json"))
    a = ap.parse_args()
    b = pcbnew.LoadBoard(os.path.abspath(a.pcb))
    out = {}
    for wn, w in WINDOWS.items():
        d = {"pads": [], "tracks": [], "vias": [], "zones": [], "fps": []}
        for fp in b.GetFootprints():
            p = fp.GetPosition()
            bb = fp.GetBoundingBox(False)
            x0, y0, x1, y1 = bb.GetLeft() / NM, bb.GetTop() / NM, bb.GetRight() / NM, bb.GetBottom() / NM
            if x1 < w[0] or x0 > w[2] or y1 < w[1] or y0 > w[3]:
                continue
            d["fps"].append({"ref": fp.GetReference(), "x": p.x / NM, "y": p.y / NM, "rot": fp.GetOrientationDegrees(), "layer": b.GetLayerName(fp.GetLayer()), "bbox": [x0, y0, x1, y1]})
            for pd in fp.Pads():
                pp = pd.GetPosition()
                if not inside(pp.x / NM, pp.y / NM, w):
                    continue
                poly = pd.GetEffectivePolygon(pcbnew.F_Cu) if hasattr(pd, "GetEffectivePolygon") else None
                pts = []
                if poly is not None:
                    o = poly.COutline(0)
                    pts = [[o.CPoint(i).x / NM, o.CPoint(i).y / NM] for i in range(o.PointCount())]
                if not pts:
                    sb = pd.GetBoundingBox()
                    pts = [[sb.GetLeft() / NM, sb.GetTop() / NM], [sb.GetRight() / NM, sb.GetTop() / NM], [sb.GetRight() / NM, sb.GetBottom() / NM], [sb.GetLeft() / NM, sb.GetBottom() / NM]]
                d["pads"].append({"ref": fp.GetReference(), "pad": pd.GetNumber(), "net": pd.GetNetname(), "layers": [b.GetLayerName(l) for l in pd.GetLayerSet().Seq()], "poly": pts})
        for t in b.GetTracks():
            if t.Type() == pcbnew.PCB_VIA_T:
                p = t.GetPosition()
                if inside(p.x / NM, p.y / NM, w):
                    d["vias"].append({"net": t.GetNetname(), "x": p.x / NM, "y": p.y / NM, "d": t.GetWidth(pcbnew.F_Cu) / NM, "drill": t.GetDrillValue() / NM})
            else:
                s, e = t.GetStart(), t.GetEnd()
                if inside(s.x / NM, s.y / NM, w) or inside(e.x / NM, e.y / NM, w):
                    d["tracks"].append({"net": t.GetNetname(), "layer": b.GetLayerName(t.GetLayer()), "x0": s.x / NM, "y0": s.y / NM, "x1": e.x / NM, "y1": e.y / NM, "w": t.GetWidth() / NM})
        for z in b.Zones():
            for l in z.GetLayerSet().Seq():
                if b.GetLayerName(l) not in ("F.Cu", "B.Cu") or z.GetNetname() == "":
                    continue
                polys = []
                fl = z.GetFilledPolysList(l)
                for i in range(fl.OutlineCount()):
                    o = fl.COutline(i)
                    pts = [[o.CPoint(k).x / NM, o.CPoint(k).y / NM] for k in range(o.PointCount())]
                    xs = [q[0] for q in pts]
                    ys = [q[1] for q in pts]
                    if max(xs) < w[0] or min(xs) > w[2] or max(ys) < w[1] or min(ys) > w[3]:
                        continue
                    holes = []
                    for h in range(fl.HoleCount(i)):
                        ho = fl.CHole(i, h)
                        holes.append([[ho.CPoint(k).x / NM, ho.CPoint(k).y / NM] for k in range(ho.PointCount())])
                    polys.append({"outer": pts, "holes": holes})
                if polys:
                    d["zones"].append({"net": z.GetNetname(), "layer": b.GetLayerName(l), "polys": polys})
        out[wn] = d
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    json.dump(out, open(a.out, "w"))
    for k, v in out.items():
        print(k, {kk: len(vv) for kk, vv in v.items()})


if __name__ == "__main__":
    main()
