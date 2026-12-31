"""Give the driver supply VCC_DRV a copper island on In2.Cu and put C10 right next to the buffer U3 (requirement R-ROUT-7).

Purpose: (1) the supply pads of the decoupling capacitors of U2/U3 can only get low-inductance vias if a VCC_DRV plane exists:
a local island on In2.Cu (priority 2, above the +3V3 pour) under the driver/buffer area is added; (2) the EMC Auditor found C10
(U3 decoupling) 11 mm from U3 after U3 was moved: C10 is moved to 0.6 mm below U3 pin 5 (VCC) with a straight 0.2 mm track.
Usage (KiCad's Python, KiCad GUI closed, working dir kicad_sy58600u, commit first):
    "C:\\Program Files\\KiCad\\10.0\\bin\\python.exe" -B scripts\\add_vccdrv_island.py
Input/output: tiny_tdr_sy58600u.kicad_pcb (rewritten).  Idempotent (zone named VCC_DRV_In2 replaced).  Changes board state: yes.
Status: DRC verified 2026-12-31.  Constants (mm, board-centre relative like build_pcb.PLACE):
  ISLAND = (-14.0, -13.5, 20.0, -3.5)  x0, y0, x1, y1 of the VCC_DRV island: covers U2 (-9.8,-9.2), C5-C7, U3 (6.4,-10.5), C2, FB1,
           Q1, R5 and C10; ends 1 mm short of the +3V3/other pads; arbitrary but must stay clear of the 50R line (In1 is its reference).
  C10_POS = (6.9, -8.15, 0)  C10 centre: pad 1 (VCC_DRV) lands 0.62 mm under U3 pad 5 (0.3 mm half pad + 0.32 mm half 0402 pad).
  ZONE_CLEARANCE 0.2  copper clearance of the island to other nets on In2 [mm]; MIN_THICK 0.15 [mm] JLCPCB inner minimum.
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pcbnew  # noqa: E402
import build_pcb as bp  # noqa: E402

ISLAND = (-14.0, -13.5, 20.0, -3.5)
C10_POS = (6.9, -8.15, 0)
ZONE_CLEARANCE = 0.2
MIN_THICK = 0.15


def main():
    path = os.path.join(os.path.dirname(HERE), bp.NAME + ".kicad_pcb")
    b = pcbnew.LoadBoard(path)
    for z in list(b.Zones()):
        if z.GetZoneName() == "VCC_DRV_In2":
            b.Delete(z)
    z = pcbnew.ZONE(b)
    z.SetLayer(pcbnew.In2_Cu)
    z.SetNet(b.FindNet("/VCC_DRV"))
    z.SetZoneName("VCC_DRV_In2")
    z.SetLocalClearance(bp.mm(ZONE_CLEARANCE))
    z.SetMinThickness(bp.mm(MIN_THICK))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    z.SetAssignedPriority(2)
    ol = z.Outline()
    ol.NewOutline()
    x0, y0, x1, y1 = ISLAND
    for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
        ol.Append(bp.mm(bp.CX + x), bp.mm(bp.CY + y))
    b.Add(z)
    c10 = b.FindFootprintByReference("C10")
    c10.SetPosition(bp.pt(C10_POS[0], C10_POS[1]))
    c10.SetOrientationDegrees(C10_POS[2])
    # drop GND vias that now sit on the C10 pads (the old ring/cap vias around U3), then a track pad 1 -> U3 pin 5
    for t in list(b.GetTracks()):
        if t.GetClass() != "PCB_TRACK":
            for p in c10.Pads():
                if math.hypot(pcbnew.ToMM(t.GetPosition().x - p.GetPosition().x), pcbnew.ToMM(t.GetPosition().y - p.GetPosition().y)) < 0.75:
                    b.Delete(t)
                    break
    u3p5 = [p for p in b.FindFootprintByReference("U3").Pads() if p.GetNumber() == "5"][0]
    c1 = [p for p in c10.Pads() if p.GetNumber() == "1"][0]
    tr = pcbnew.PCB_TRACK(b)
    tr.SetStart(c1.GetPosition())
    tr.SetEnd(u3p5.GetPosition())
    tr.SetWidth(bp.mm(bp.W_SIG))
    tr.SetLayer(pcbnew.F_Cu)
    tr.SetNet(b.FindNet("/VCC_DRV"))
    b.Add(tr)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(path, b)
    print("saved", path)


if __name__ == "__main__":
    main()
