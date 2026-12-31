"""Move the 10 uF +3V3 capacitor C9 right below XIAO pin 12 (+3V3) so that the EMC Auditor decoupling rule (<= 2 mm) is met.

Purpose: C9 was 3.3 mm from the +3V3 pad.  New position: horizontal 0603, centre 2.01 mm below the pad centre (pad edges 0.115 mm
apart, DRC clearance 0.1 mm), pad 1 (+3V3) joined to XIAO pad 12 by a short F.Cu track.  The old vias of C9 (within 2.2 mm of
the old pads) are deleted; run scripts\\add_decap_vias.py afterwards to put 2-3 new vias on each C9 pad.
Usage (KiCad's Python, KiCad GUI closed, working dir kicad_sy58600u, commit first):
    "C:\\Program Files\\KiCad\\10.0\\bin\\python.exe" -B scripts\\place_c9_near_xiao.py
Input/output: tiny_tdr_sy58600u.kicad_pcb (rewritten).  Changes board state: yes.  Status: DRC verified 2026-12-31.
Constants (mm, board-centre relative): C9_POS = (34.45, 10.2) centre of C9 (x = XIAO pad 12 centre 34.45; y = pad bottom edge 9.56
+ 0.165 gap (Power class clearance 0.15) + 0.475 half pad height of the 0603 pad); ROT = 0 (pad 1 left).
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pcbnew  # noqa: E402
import build_pcb as bp  # noqa: E402

C9_POS = (34.45, 10.2)
ROT = 0


def main():
    path = os.path.join(os.path.dirname(HERE), bp.NAME + ".kicad_pcb")
    b = pcbnew.LoadBoard(path)
    c9 = b.FindFootprintByReference("C9")
    old = [p.GetPosition() for p in c9.Pads()]
    for t in list(b.GetTracks()):
        if t.GetClass() != "PCB_TRACK" and t.GetNetname() in ("GND", "/+3V3"):
            if any(math.hypot(pcbnew.ToMM(t.GetPosition().x - q.x), pcbnew.ToMM(t.GetPosition().y - q.y)) < 2.2 for q in old):
                b.Delete(t)
    c9.SetPosition(bp.pt(*C9_POS))
    c9.SetOrientationDegrees(ROT)
    p1 = [p for p in c9.Pads() if p.GetNumber() == "1"][0]
    u12 = [p for p in b.FindFootprintByReference("U1").Pads() if p.GetNumber() == "12"][0]
    tr = pcbnew.PCB_TRACK(b)
    tr.SetStart(p1.GetPosition())
    tr.SetEnd(pcbnew.VECTOR2I(p1.GetPosition().x, u12.GetPosition().y))
    tr.SetWidth(bp.mm(bp.W_SIG))
    tr.SetLayer(pcbnew.F_Cu)
    tr.SetNet(b.FindNet("/+3V3"))
    b.Add(tr)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(path, b)
    print("saved", path, [(p.GetNumber(), round(pcbnew.ToMM(p.GetPosition().x) - bp.CX, 2), round(pcbnew.ToMM(p.GetPosition().y) - bp.CY, 2)) for p in c9.Pads()])


if __name__ == "__main__":
    main()
