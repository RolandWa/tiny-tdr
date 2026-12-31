"""Compact the RF splitter (R7/R8/R10) of the EXISTING board in place and add L2 antipads (requirement R-ELE-10).

Purpose: the user hand-edits the placement in KiCad, so build_pcb.py (which regenerates the whole board) must NOT be
re-run over it.  This script only (1) moves R7/R8/R10 to a compact star around the node N, (2) deletes the F.Cu tracks of the
RF chain nets and redraws them with Builder.rf_chain(), (3) adds rule-area keepouts (no zone fill) on In1_Cu (L2) under
the three resistors (Builder.antipads()).  Nothing else on the board is touched.

Usage (KiCad's Python, working dir kicad_sy58600u, KiCad closed so the file is not locked):
    "C:\\Program Files\\KiCad\\10.0\\bin\\python.exe" -B scripts\\apply_splitter_compact.py [--dry-run]
Inputs/outputs: tiny_tdr_sy58600u.kicad_pcb (overwritten unless --dry-run; keep a git commit before running).
Idempotent: existing ANTIPAD_* rule areas are removed first.  Pours are refilled after the change.
Status: untested on real solve (build verified only, 2026-12-31).  Changes board state: yes (PCB file); --dry-run only prints.

Constants (all in mm, board-centre relative like build_pcb.PLACE):
  PAD_PITCH  = 0.825  R_0603_1608Metric pad centre offset from the footprint centre (KiCad library footprint).
  GAP_V      = 0.8    node N to the nearest pad centre of the vertical arms R7/R10 (pad 0.8 mm tall => pad edge 0.4 mm from N).
  GAP_H      = 1.1    node N to the pad centre of R8 pin 1 (horizontal arm; pad 0.95 mm tall overlaps vertical pads in x
                      unless the pad edge is >= 0.2 mm away: 1.1 - 0.4 - 0.475 = 0.225 mm; JLCPCB minimum spacing 0.1 mm).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pcbnew  # noqa: E402
import build_pcb as bp  # noqa: E402

PAD_PITCH = 0.51    # mm, R_0402_1005Metric pad centre offset from footprint centre (library footprint; pad 0.51 x 0.64 mm)
GAP_V = 0.45        # mm, node to nearest vertical-arm pad centre (pad edge 0.195 mm from N; pad-to-pad gap 0.39 mm bridged by 0.15 mm track)
GAP_H = 0.75        # mm, node to R8 pin-1 pad centre (pad edge to vertical pad edge = 0.75-0.255-0.32 = 0.175 mm >= JLCPCB 0.1 mm)
RF_NETS = ["Net-(J2-In)", "Net-(R8-Pad2)", "/SPL_N", "Net-(R10-Pad2)", "Net-(J3-In)", "/Q_OUT", "Net-(U2-/Q)"]


def main():
    dry = "--dry-run" in sys.argv
    path = os.path.join(os.path.dirname(HERE), bp.NAME + ".kicad_pcb")
    bld = bp.Builder.__new__(bp.Builder)          # skip __init__: do not build a new board, use the existing one
    bld.b = pcbnew.LoadBoard(path)
    bld.path = path
    bld.netinfo = {n: bld.b.FindNet(n) for n in RF_NETS}
    r7 = bld.b.FindFootprintByReference("R7")
    r10 = bld.b.FindFootprintByReference("R10")
    nx = pcbnew.ToMM(r7.GetPosition().x) - bp.CX
    ny = (pcbnew.ToMM(r7.GetPosition().y) + pcbnew.ToMM(r10.GetPosition().y)) / 2 - bp.CY
    bld.node = (nx, ny)
    print("node N = (%.3f, %.3f)" % (nx, ny))
    moves = {"R7": (nx, ny - GAP_V - PAD_PITCH, 270), "R10": (nx, ny + GAP_V + PAD_PITCH, 270),
             "R8": (nx - GAP_H - PAD_PITCH, ny, 180)}
    for ref, (x, y, rot) in moves.items():
        print(ref, "->", (round(x, 3), round(y, 3), rot))
        if not dry:
            fp = bld.b.FindFootprintByReference(ref)
            fp.SetPosition(bp.pt(x, y))
            fp.SetOrientationDegrees(rot)
    if dry:
        return
    # drop old RF tracks (F.Cu segments on the RF nets) and old antipads, then redraw
    for t in list(bld.b.GetTracks()):
        if t.GetClass() == "PCB_TRACK" and t.GetNetname() in RF_NETS:
            bld.b.Delete(t)
    for z in list(bld.b.Zones()):
        if z.GetZoneName().startswith("ANTIPAD_"):
            bld.b.Delete(z)
    print('removed old tracks', flush=True)
    bld.rf_chain()
    print('tracks redrawn', flush=True)
    bld.antipads()
    print('antipads added', flush=True)
    pcbnew.ZONE_FILLER(bld.b).Fill(bld.b.Zones())
    pcbnew.SaveBoard(path, bld.b)
    print("saved", path)


if __name__ == "__main__":
    main()
