"""extract_board_pdn.py - read supply nets, plane zones, decap/IC pad positions and the outline from the Tiny TDR KiCad PCB into JSON.

PURPOSE  Input data for the analytical PDN / cavity-resonance model (pdn_analytic.py) and for the SIwave port list (run_siwave_pdn.py).
USAGE    "C:\\Program Files\\KiCad\\10.0\\bin\\python.exe" extract_board_pdn.py [--pcb <file>] [--out <json>]   (KiCad's bundled python: needs pcbnew)
PARAMETERS  --pcb  copy of the board (default: ..\\inputs\\tiny_tdr_sy58600u.kicad_pcb; the original is never opened for writing);
            --out  JSON (default: ..\\results\\board_pdn.json).
OUTPUT   JSON with outline bbox [mm], per-layer filled zone area/bbox per supply net, pads of supply nets (ref, pad, net, x, y [mm, KiCad frame, y down]),
         decap list with value and both pad nets, via counts per net. Read-only on the board. Status: verified 2026-12-31 on tiny_tdr_sy58600u.kicad_pcb (7b66a33).
EXAMPLE  "C:\\Program Files\\KiCad\\10.0\\bin\\python.exe" extract_board_pdn.py   -> results\\board_pdn.json
"""
import argparse
import json
import os
import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
SUPPLY_NETS = ["/+3V3", "/VCC_DRV", "/VBAT", "/VBUS_5V", "/VT_REF", "GND"]  # nets of interest (names as in the PCB); VT_REF is checked as a possible reference supply
NM = 1e6  # [nm per mm] KiCad internal unit is 1 nm


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pcb", default=os.path.join(HERE, "..", "inputs", "tiny_tdr_sy58600u.kicad_pcb"))
    ap.add_argument("--out", default=os.path.join(HERE, "..", "results", "board_pdn.json"))
    a = ap.parse_args()
    b = pcbnew.LoadBoard(os.path.abspath(a.pcb))
    bb = b.GetBoardEdgesBoundingBox()
    d = {"outline_bbox_mm": [bb.GetX() / NM, bb.GetY() / NM, bb.GetWidth() / NM, bb.GetHeight() / NM]}
    z = []
    for zn in b.Zones():
        if zn.GetNetname() == "":
            continue
        zb = zn.GetBoundingBox()
        for l in zn.GetLayerSet().Seq():
            z.append({"net": zn.GetNetname(), "layer": b.GetLayerName(l), "bbox_mm": [zb.GetX() / NM, zb.GetY() / NM, zb.GetWidth() / NM, zb.GetHeight() / NM],
                      "filled_mm2": zn.GetFilledArea() / 1e12, "priority": zn.GetAssignedPriority()})
    d["zones"] = z
    pads = []
    for p in b.GetPads():
        if p.GetNetname() in SUPPLY_NETS:
            fpp = p.GetParentFootprint()
            pads.append({"ref": fpp.GetReference(), "pad": p.GetNumber(), "net": p.GetNetname(), "x": p.GetPosition().x / NM, "y": p.GetPosition().y / NM,
                         "layer": b.GetLayerName(fpp.GetLayer())})
    d["pads"] = pads
    d["decaps"] = {}
    for r in ["C1", "C2", "C3", "C4", "C5", "C6", "C7", "C8", "C9", "C10", "FB1"]:
        fp = b.FindFootprintByReference(r)
        if fp:
            d["decaps"][r] = {"value": str(fp.GetValue()), "fpid": str(fp.GetFPID().GetLibItemName()), "x": fp.GetPosition().x / NM, "y": fp.GetPosition().y / NM,
                              "layer": b.GetLayerName(fp.GetLayer()), "pads": [(q.GetNumber(), q.GetNetname()) for q in fp.Pads()]}
    vias = {}
    trk = {}
    for t in b.GetTracks():
        n = t.GetNetname()
        if t.Type() == pcbnew.PCB_VIA_T:
            vias[n] = vias.get(n, 0) + 1
        elif n in SUPPLY_NETS:
            k = n + "@" + b.GetLayerName(t.GetLayer())
            trk[k] = trk.get(k, 0.0) + t.GetLength() / NM
    d["gnd_vias_mm"] = [[t.GetPosition().x / NM, t.GetPosition().y / NM] for t in b.GetTracks() if t.Type() == pcbnew.PCB_VIA_T and t.GetNetname() == "GND"]
    edges = []   # Edge.Cuts segments/arcs/lines (start, end in mm) for the outline length / via-fence spacing analysis
    for dr in b.GetDrawings():
        if dr.GetLayerName() == "Edge.Cuts":
            edges.append([dr.GetShapeStr(), dr.GetStart().x / NM, dr.GetStart().y / NM, dr.GetEnd().x / NM, dr.GetEnd().y / NM])
    d["edge_cuts"] = edges
    d["vias_per_net"] = vias
    d["track_len_mm"] = trk
    pos = {}
    for fp in b.GetFootprints():
        pos[fp.GetReference()] = [fp.GetPosition().x / NM, fp.GetPosition().y / NM, b.GetLayerName(fp.GetLayer())]
    d["footprints"] = pos
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w") as f:
        json.dump(d, f, indent=1)
    print("wrote", a.out, "zones", len(z), "supply pads", len(pads))


if __name__ == "__main__":
    main()
