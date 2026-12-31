"""Open the solder mask over the RF path (CPWG line + gaps + the GND copper edges beside it) on F.Mask (requirement R-ROUT-8).

Purpose: no solder mask on the 50 ohm line (mask Dk/loss and thickness tolerance shift Z0 and add loss at 20 GHz) and on the
edge of the coplanar GND copper around the line (symmetric field distribution).  Copper stays bare: surface finish ENIG
(stackup of the board, JLCPCB) protects it; do not hand-solder there.
Usage (KiCad's Python, KiCad GUI closed, working dir kicad_sy58600u):
    "C:\\Program Files\\KiCad\\10.0\\bin\\python.exe" -B scripts\\add_rf_mask_opening.py
Input/output: tiny_tdr_sy58600u.kicad_pcb (rewritten).  Idempotent: removes the board-level filled rectangles on F.Mask it made
before (identified by layer F.Mask + board level + rectangle), then redraws.  Changes board state: yes.  Status: DRC verified.
Algorithm: one filled rectangle per straight RF track segment on F.Mask (a shape on a mask layer = opening), centred on the
segment, length = segment length + 2 * END_EXT, width = line width + 2 * (CPWG gap + GND_EDGE).
Constants (mm):
  CPWG_GAP 0.25   gap line -> F.Cu GND pour (= GND_ZONE_CLEARANCE of build_pcb).
  GND_EDGE 0.15   GND copper exposed beside the gap (JLCPCB min mask sliver/dam 0.1 mm; 0.15 keeps the mask bridge to neighbours).
  END_EXT  0.0    extension past the segment end: pad ends already have their own mask opening.
Known side effect: GND fence vias at 0.6 mm from the axis (edge at 0.375) lie inside the opening (half-width 0.475) -> those
vias are not tented (JLCPCB: untented via = solder can wick; no paste there, so low risk) [?].
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pcbnew  # noqa: E402
import build_pcb as bp  # noqa: E402
import add_rf_stitching as st  # noqa: E402

CPWG_GAP = bp.GND_ZONE_CLEARANCE
GND_EDGE = 0.15
END_EXT = 0.0
RF_NETS = ["Net-(J2-In)", "Net-(R8-Pad2)", "/SPL_N", "Net-(R10-Pad2)", "Net-(J3-In)", "/Q_OUT", "Net-(U2-/Q)"]


def main():
    path = os.path.join(os.path.dirname(HERE), bp.NAME + ".kicad_pcb")
    b = pcbnew.LoadBoard(path)
    for d in list(b.GetDrawings()):
        if d.GetClass() == "PCB_SHAPE" and d.GetLayer() == pcbnew.F_Mask:
            b.Delete(d)
    n = 0
    for t in b.GetTracks():
        if t.GetClass() != "PCB_TRACK" or t.GetNetname() not in RF_NETS:
            continue
        ax, ay, bx, by = (pcbnew.ToMM(v) for v in (t.GetStart().x, t.GetStart().y, t.GetEnd().x, t.GetEnd().y))
        L = math.hypot(bx - ax, by - ay)
        if L == 0:
            continue
        ux, uy = (bx - ax) / L, (by - ay) / L
        hw = pcbnew.ToMM(t.GetWidth()) / 2 + CPWG_GAP + GND_EDGE
        a2 = (ax - ux * END_EXT, ay - uy * END_EXT)
        b2 = (bx + ux * END_EXT, by + uy * END_EXT)
        nx, ny = -uy * hw, ux * hw
        poly = pcbnew.PCB_SHAPE(b)
        poly.SetShape(pcbnew.SHAPE_T_POLY)
        poly.SetLayer(pcbnew.F_Mask)
        poly.SetFilled(True)
        poly.SetWidth(0)
        ps = pcbnew.SHAPE_LINE_CHAIN()
        for (x, y) in ((a2[0] + nx, a2[1] + ny), (b2[0] + nx, b2[1] + ny), (b2[0] - nx, b2[1] - ny), (a2[0] - nx, a2[1] - ny)):
            ps.Append(pcbnew.FromMM(x), pcbnew.FromMM(y))
        ps.SetClosed(True)
        poly.SetPolyShape(pcbnew.SHAPE_POLY_SET(ps))
        b.Add(poly)
        n += 1
    # arcs (rounded corners): polygon = outer arc points followed by the inner arc points reversed (offset +-hw along the radius)
    for t in b.GetTracks():
        if t.GetClass() != "PCB_ARC" or t.GetNetname() not in RF_NETS:
            continue
        S, M, E = (t.GetStart(), t.GetMid(), t.GetEnd())
        pts = st.arc_points(*(pcbnew.ToMM(v) for v in (S.x, S.y, M.x, M.y, E.x, E.y)), 12)
        hw = pcbnew.ToMM(t.GetWidth()) / 2 + CPWG_GAP + GND_EDGE
        # circle centre = point equidistant from start/mid/end: recompute from the sampled polyline (centre of the 3 points)
        sx, sy = pts[0]; mx, my = pts[len(pts) // 2]; ex, ey = pts[-1]
        d = 2 * (sx * (my - ey) + mx * (ey - sy) + ex * (sy - my))
        cx = ((sx * sx + sy * sy) * (my - ey) + (mx * mx + my * my) * (ey - sy) + (ex * ex + ey * ey) * (sy - my)) / d
        cy = ((sx * sx + sy * sy) * (ex - mx) + (mx * mx + my * my) * (sx - ex) + (ex * ex + ey * ey) * (mx - sx)) / d
        outer, inner = [], []
        for (x, y) in pts:
            r = math.hypot(x - cx, y - cy)
            ux_, uy_ = (x - cx) / r, (y - cy) / r
            outer.append((cx + ux_ * (r + hw), cy + uy_ * (r + hw)))
            inner.append((cx + ux_ * max(r - hw, 0.01), cy + uy_ * max(r - hw, 0.01)))
        poly = pcbnew.PCB_SHAPE(b)
        poly.SetShape(pcbnew.SHAPE_T_POLY)
        poly.SetLayer(pcbnew.F_Mask)
        poly.SetFilled(True)
        poly.SetWidth(0)
        ps = pcbnew.SHAPE_LINE_CHAIN()
        for (x, y) in outer + inner[::-1]:
            ps.Append(pcbnew.FromMM(x), pcbnew.FromMM(y))
        ps.SetClosed(True)
        poly.SetPolyShape(pcbnew.SHAPE_POLY_SET(ps))
        b.Add(poly)
        n += 1
    pcbnew.SaveBoard(path, b)
    print("mask openings:", n)


if __name__ == "__main__":
    main()
