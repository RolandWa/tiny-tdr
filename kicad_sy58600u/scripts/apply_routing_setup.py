"""Prepare the existing board for the signal autoroute: standard vias, thicker tracks, THT battery socket (R-ROUT-10).

Purpose (user 2026-12-31): (1) all vias become JLCPCB standard 0.6/0.3 mm, signal tracks 0.25 mm, supply tracks 0.4 mm (fab safety);
(2) the LiPo socket J1 becomes the THT JST S2B-PH-K-S (TME) instead of the SMD S2B-PH-SM4-TB.
Steps: write net classes/rules (build_pcb.settings_files()), delete ALL vias and all non-RF tracks (RF tracks/arcs stay, locked),
swap J1 in place (same position/side/nets), re-create the two short supply links C10 pad 1 -> U3 pin 5 and C9 pad 1 -> XIAO pad 12.
Afterwards: autoroute (route_signals.py), then add_rf_stitching.py and add_decap_vias.py (vias are re-created with the new size).
Usage (KiCad's Python, KiCad GUI closed, working dir kicad_sy58600u, commit first):
    "C:\\Program Files\\KiCad\\10.0\\bin\\python.exe" -B scripts\\apply_routing_setup.py
Changes board state: yes (deletes vias/tracks).  Status: DRC verified 2026-12-31.
Constants: J1_POS board-centre relative position of the THT socket; J1_FP = Connector_JST:JST_PH_S2B-PH-K_1x02_P2.00mm_Horizontal (KiCad library; JST S2B-PH-K-S(LF)(SN), TME availability to be
confirmed by the buyer [?]).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pcbnew  # noqa: E402
import build_pcb as bp  # noqa: E402

J1_FP = "Connector_JST:JST_PH_S2B-PH-K_1x02_P2.00mm_Horizontal"
J1_POS = (-24.0, 8.0)   # mm, board-centre relative: free area left of the splitter (THT pads go through all layers: R1/R2/C1 sit at the old place);
                        # bbox x -26.5..-19.5, y 1.2..9.9: >= 1 mm from the RF line (y = 0) and its via fence, above the silk text


def main():
    bp.settings_files()
    path = os.path.join(os.path.dirname(HERE), bp.NAME + ".kicad_pcb")
    b = pcbnew.LoadBoard(path)
    for t in list(b.GetTracks()):
        if t.GetClass() == "PCB_VIA" or (t.GetClass() == "PCB_TRACK" and t.GetNetname() not in
                                         ("Net-(J2-In)", "Net-(R8-Pad2)", "/SPL_N", "Net-(R10-Pad2)", "Net-(J3-In)", "/Q_OUT", "Net-(U2-/Q)")):
            b.Delete(t)
    old = b.FindFootprintByReference("J1")
    pos, rot, side = old.GetPosition(), old.GetOrientationDegrees(), old.GetLayer() == pcbnew.B_Cu
    nets = {p.GetNumber(): p.GetNet() for p in old.Pads() if p.GetNumber() in ("1", "2")}
    nick, name = J1_FP.split(":")
    new = pcbnew.FootprintLoad(bp.lib_dir(nick), name)
    new.SetReference("J1")
    new.SetValue(old.GetValue())
    b.Delete(old)
    b.Add(new)
    if side:
        new.Flip(pos, True)
    new.SetPosition(bp.pt(*J1_POS))
    new.SetOrientationDegrees(rot)
    for p in new.Pads():
        if p.GetNumber() in nets:
            p.SetNet(nets[p.GetNumber()])
    # short supply links (width W_SIG)
    def link(net, pa, pb):
        tr = pcbnew.PCB_TRACK(b)
        tr.SetStart(pa.GetPosition())
        tr.SetEnd(pb.GetPosition())
        tr.SetWidth(bp.mm(bp.W_SIG))
        tr.SetLayer(pcbnew.F_Cu)
        tr.SetNet(b.FindNet(net))
        b.Add(tr)
    pad = lambda ref, n: [p for p in b.FindFootprintByReference(ref).Pads() if p.GetNumber() == n][0]
    link("/VCC_DRV", pad("C10", "1"), pad("U3", "5"))
    c9 = pad("C9", "1").GetPosition()
    tr = pcbnew.PCB_TRACK(b)
    tr.SetStart(c9)
    tr.SetEnd(pcbnew.VECTOR2I(c9.x, pad("U1", "12").GetPosition().y))
    tr.SetWidth(bp.mm(bp.W_SIG))
    tr.SetLayer(pcbnew.F_Cu)
    tr.SetNet(b.FindNet("/+3V3"))
    b.Add(tr)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(path, b)
    print("saved; J1 pads:", [(p.GetNumber(), p.GetNetname()) for p in new.Pads()])


if __name__ == "__main__":
    main()
