"""Route the complementary driver output /Q (U2 pin 6, net Net-(U2-/Q)) to its 49.9 ohm termination R6 as a 50 ohm CPWG RF track.

Purpose: user 2026-12-31: the /Q line is a 20 GHz RF signal like Q_OUT and must be analysed in HFSS.  The autorouted track on this
net is replaced by a 0.15 mm F.Cu track: from U2 pin 6 straight west, then north into R6 pad 1 (one right angle; run
round_rf_corners.py afterwards to turn it into an arc), locked like the other RF tracks.
Usage (KiCad's Python, KiCad GUI closed, working dir kicad_sy58600u, commit first):
    "C:\\Program Files\\KiCad\\10.0\\bin\\python.exe" -B scripts\\route_qbar_rf.py
Then: scripts\\round_rf_corners.py, scripts\\add_rf_stitching.py, scripts\\add_rf_mask_opening.py (net lists include Net-(U2-/Q)).
Input/output: tiny_tdr_sy58600u.kicad_pcb (rewritten).  Changes board state: yes.  Status: DRC verified 2026-12-31.
Note: U2 pins 6 (/Q) and 7 (Q) are 0.5 mm apart, so the two outputs run as a tightly coupled pair for the first mm (no GND fence
between them); the HFSS model must include both lines (R-SIM-4).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pcbnew  # noqa: E402
import build_pcb as bp  # noqa: E402

NET = "Net-(U2-/Q)"


def main():
    bp.settings_files()                      # net class 50R now includes NET
    path = os.path.join(os.path.dirname(HERE), bp.NAME + ".kicad_pcb")
    b = pcbnew.LoadBoard(path)
    for t in list(b.GetTracks()):
        if t.GetClass() == "PCB_TRACK" and t.GetNetname() == NET:
            b.Delete(t)
    pad = lambda ref, n: [p for p in b.FindFootprintByReference(ref).Pads() if p.GetNumber() == n][0]
    a, c = pad("U2", "6").GetPosition(), pad("R6", "1").GetPosition()
    corner = pcbnew.VECTOR2I(c.x, a.y)          # west along U2 pin 6 row, then north into R6 pad 1
    for p, q in ((a, corner), (corner, c)):
        t = pcbnew.PCB_TRACK(b)
        t.SetStart(p)
        t.SetEnd(q)
        t.SetWidth(bp.mm(bp.W_RF))
        t.SetLayer(pcbnew.F_Cu)
        t.SetNet(b.FindNet(NET))
        t.SetLocked(True)
        b.Add(t)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(path, b)
    print("routed", NET, "pin6 ->", [round(pcbnew.ToMM(v) - o, 2) for v, o in ((c.x, 150), (c.y, 100))])


if __name__ == "__main__":
    main()
