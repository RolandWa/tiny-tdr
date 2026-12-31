"""Add GND stitching vias (CPWG fence) along the RF path and around the buffer U3 / driver U2, lock the RF tracks.

Purpose: requirements R-ROUT-3..R-ROUT-5 (REQUIREMENTS.md).  The RF line is a coplanar waveguide with ground (CPWG):
F.Cu line W_RF 0.15 mm, gap 0.25 mm to the F.Cu GND pour, reference plane L2 (In1_Cu, 0.1 mm below).  The two F.Cu pour
strips beside the line are tied to L2 by a via fence so that they do not resonate / radiate and the return current stays
under the line.  Also a via ring around U2 and U3 and a GND via next to each decoupling capacitor pad of U2/U3.

Usage (KiCad's Python, working dir kicad_sy58600u, KiCad GUI closed so the .kicad_pcb is not locked):
    "C:\\Program Files\\KiCad\\10.0\\bin\\python.exe" -B scripts\\add_rf_stitching.py [--dry-run]
Input/output: tiny_tdr_sy58600u.kicad_pcb (rewritten unless --dry-run; commit first).  Idempotent: vias previously made
by this script are recognised by position and are not duplicated (existing GND vias count as obstacles).
Status: build verified with kicad-cli DRC, not solved in HFSS (2026-12-31).  Changes board state: yes (vias, track locks).
Algorithm: candidate points -> collision filter against pads, tracks, vias, antipad rule areas, board edge -> place.
Constants (mm):
  VIA_DIA/VIA_DRILL  from build_pcb = 0.6/0.3  JLCPCB standard via (user 2026-12-31).
  FENCE_OFFSET 0.70   RF centreline to via centre: with the standard 0.6 mm via the edge is 0.40 from the line axis = 0.325 mm from the
                      line edge, >= the 0.25 mm CPWG gap + margin (was 0.60 for the 0.45 mm via) [?].
  FENCE_PITCH 1.0     via spacing along the line; lambda_g/8 at 20 GHz = 15 mm/sqrt(2.9)/8 = 1.1 mm (eps_eff ~2.9 [?]).
  FENCE_END_MARGIN 0.5 distance of the first/last via from the segment end (pads/corners) along the line.
  RING_DIST 0.9       distance of the ring vias from the U2/U3 bounding box; RING_PITCH 2.0 spacing along the ring
                      (lambda/20 at ~1.5 GHz switching harmonics region [?], EMC rule of thumb).
  CAP_VIA_DIST 0.75   decoupling cap GND pad centre to its stitching via centre (loop inductance ~ 0.5 nH per mm of via+gap).
  OBST_CLR 0.2        copper clearance to foreign pads/tracks/vias used by the collision filter (design rule min 0.1, margin 2x).
  EDGE_MARGIN 1.3     via centre to board edge: JLCPCB copper-edge rule 1.0 mm + via radius 0.225 + margin.
  RF_CLR 0.26         via to RF track clearance (50R class 0.25 + margin).
  ANTIPAD_KEEP 0.3    extra distance from the L2 antipad rectangles (vias there would re-add L2 capacitance under the splitter).
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pcbnew  # noqa: E402
import build_pcb as bp  # noqa: E402

VIA_DIA, VIA_DRILL = bp.VIA_DIA, bp.VIA_DRILL
FENCE_OFFSET = 0.70
FENCE_PITCH = 1.0
FENCE_END_MARGIN = 0.5
RING_DIST = 0.9
RING_PITCH = 2.0
CAP_VIA_DIST = 0.75
OBST_CLR = 0.2
EDGE_MARGIN = 1.3
ANTIPAD_KEEP = 0.3
VIA_SPACING = 0.9    # mm, min via centre-to-centre distance: hole-to-hole rule of the JLCPCB .kicad_dru (0.5 mm edge to edge, 0.2 mm holes -> 0.7) + margin
RF_CLR = 0.26        # clearance via -> RF (50R class) track: class clearance 0.25 mm + 0.01 margin
RF_NETS = ["Net-(J2-In)", "Net-(R8-Pad2)", "/SPL_N", "Net-(R10-Pad2)", "Net-(J3-In)", "/Q_OUT", "Net-(U2-/Q)"]
CAP_REFS = ["C10", "C6", "C7"]      # decoupling of U3 (C10) and U2 (C6 100 nF, C7 10 nF)
RING_REFS = ["U2", "U3"]            # driver and buffer


def mmv(v):
    return pcbnew.ToMM(v)


def arc_points(sx, sy, mx, my, ex, ey, n=8):
    """Polyline points [mm] approximating the arc through start/mid/end (circumcircle, n segments)."""
    d = 2 * (sx * (my - ey) + mx * (ey - sy) + ex * (sy - my))
    if abs(d) < 1e-9:
        return [(sx, sy), (ex, ey)]
    ux = ((sx * sx + sy * sy) * (my - ey) + (mx * mx + my * my) * (ey - sy) + (ex * ex + ey * ey) * (sy - my)) / d
    uy = ((sx * sx + sy * sy) * (ex - mx) + (mx * mx + my * my) * (sx - ex) + (ex * ex + ey * ey) * (mx - sx)) / d
    r = math.hypot(sx - ux, sy - uy)
    a0, am, a1 = (math.atan2(y - uy, x - ux) for (x, y) in ((sx, sy), (mx, my), (ex, ey)))
    def norm(a):
        return (a + 2 * math.pi) % (2 * math.pi)
    ccw = norm(am - a0) < norm(a1 - a0)          # mid lies between start and end going counter-clockwise
    span = norm(a1 - a0) if ccw else -norm(a0 - a1)
    return [(ux + r * math.cos(a0 + span * k / n), uy + r * math.sin(a0 + span * k / n)) for k in range(n + 1)]


def seg_dist(px, py, ax, ay, bx, by):
    """Distance point -> segment [mm]."""
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    t = 0.0 if l2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / l2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


class Obstacles:
    def __init__(self, b):
        self.b = b
        r = VIA_DIA / 2
        self.pads = []     # (xmin, ymin, xmax, ymax) inflated by via radius + clearance
        for fp in b.GetFootprints():
            for pad in fp.Pads():
                bb = pad.GetBoundingBox()
                m = r + OBST_CLR
                self.pads.append((mmv(bb.GetLeft()) - m, mmv(bb.GetTop()) - m, mmv(bb.GetRight()) + m, mmv(bb.GetBottom()) + m))
        self.tracks = []   # (ax, ay, bx, by, halfwidth, required clearance)
        self.vias = []
        for t in b.GetTracks():
            if t.GetClass() == "PCB_ARC":
                pts = arc_points(mmv(t.GetStart().x), mmv(t.GetStart().y), mmv(t.GetMid().x), mmv(t.GetMid().y), mmv(t.GetEnd().x), mmv(t.GetEnd().y))
                for (ax_, ay_), (bx_, by_) in zip(pts, pts[1:]):
                    self.tracks.append((ax_, ay_, bx_, by_, mmv(t.GetWidth()) / 2, RF_CLR if t.GetNetname() in RF_NETS else OBST_CLR))
            elif t.GetClass() == "PCB_TRACK":
                self.tracks.append((mmv(t.GetStart().x), mmv(t.GetStart().y), mmv(t.GetEnd().x), mmv(t.GetEnd().y), mmv(t.GetWidth()) / 2, RF_CLR if t.GetNetname() in RF_NETS else OBST_CLR))
            else:
                self.vias.append((mmv(t.GetPosition().x), mmv(t.GetPosition().y)))
        self.keep = []     # L2 antipad rectangles
        for z in b.Zones():
            if z.IsOnLayer(pcbnew.In1_Cu) and z.GetZoneName().startswith("ANTIPAD_"):
                bb = z.GetBoundingBox()
                m = ANTIPAD_KEEP + r
                self.keep.append((mmv(bb.GetLeft()) - m, mmv(bb.GetTop()) - m, mmv(bb.GetRight()) + m, mmv(bb.GetBottom()) + m))
        self.xmin, self.xmax = bp.CX - bp.HALF_W + EDGE_MARGIN, bp.CX + bp.HALF_W - EDGE_MARGIN
        self.ymin, self.ymax = bp.CY - bp.HALF_H + EDGE_MARGIN, bp.CY + bp.HALF_H - EDGE_MARGIN

    def ok(self, x, y):
        if not (self.xmin <= x <= self.xmax and self.ymin <= y <= self.ymax):
            return False
        for (x0, y0, x1, y1) in self.pads + self.keep:
            if x0 <= x <= x1 and y0 <= y <= y1:
                return False
        r = VIA_DIA / 2
        for (ax, ay, bx, by, hw, clr) in self.tracks:
            if seg_dist(x, y, ax, ay, bx, by) < r + hw + clr:
                return False
        for (vx, vy) in self.vias:
            if math.hypot(x - vx, y - vy) < VIA_SPACING:
                return False
        return True

    def add(self, x, y):
        self.vias.append((x, y))


def add_via(b, x, y):
    v = pcbnew.PCB_VIA(b)
    v.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)))
    v.SetViaType(pcbnew.VIATYPE_THROUGH)
    v.SetWidth(pcbnew.FromMM(VIA_DIA))
    v.SetDrill(pcbnew.FromMM(VIA_DRILL))
    v.SetNet(b.FindNet(bp.GND_NET))
    b.Add(v)


def main():
    dry = "--dry-run" in sys.argv
    path = os.path.join(os.path.dirname(HERE), bp.NAME + ".kicad_pcb")
    b = pcbnew.LoadBoard(path)
    obs = Obstacles(b)
    cand = []   # (kind, x, y)
    # 1. CPWG fence: both sides of every RF segment, pitch FENCE_PITCH, shifted by FENCE_OFFSET along the normal.
    for t in b.GetTracks():
        if t.GetClass() != "PCB_TRACK" or t.GetNetname() not in RF_NETS:
            continue
        ax, ay, bx, by = mmv(t.GetStart().x), mmv(t.GetStart().y), mmv(t.GetEnd().x), mmv(t.GetEnd().y)
        L = math.hypot(bx - ax, by - ay)
        if L < 2 * FENCE_END_MARGIN:
            continue                                   # short stubs (splitter node): no fence, antipad region
        ux, uy = (bx - ax) / L, (by - ay) / L
        nx, ny = -uy, ux
        n = int((L - 2 * FENCE_END_MARGIN) / FENCE_PITCH) + 1
        for i in range(n):
            s = FENCE_END_MARGIN + i * FENCE_PITCH
            for side in (1, -1):
                cand.append(("fence", ax + ux * s + side * nx * FENCE_OFFSET, ay + uy * s + side * ny * FENCE_OFFSET))
    # 2. ring around U2 and U3
    for ref in RING_REFS:
        bb = b.FindFootprintByReference(ref).GetBoundingBox(False)
        x0, y0, x1, y1 = mmv(bb.GetLeft()) - RING_DIST, mmv(bb.GetTop()) - RING_DIST, mmv(bb.GetRight()) + RING_DIST, mmv(bb.GetBottom()) + RING_DIST
        for x in [x0 + i * RING_PITCH for i in range(int((x1 - x0) / RING_PITCH) + 1)]:
            cand += [("ring " + ref, x, y0), ("ring " + ref, x, y1)]
        for y in [y0 + RING_PITCH + i * RING_PITCH for i in range(int((y1 - y0) / RING_PITCH))]:
            cand += [("ring " + ref, x0, y), ("ring " + ref, x1, y)]
    # 3. via beside the GND pad of each decoupling capacitor (4 directions tried, nearest free one wins)
    for ref in CAP_REFS:
        for pad in b.FindFootprintByReference(ref).Pads():
            if pad.GetNetname() == bp.GND_NET:
                px, py = mmv(pad.GetPosition().x), mmv(pad.GetPosition().y)
                for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
                    cand.append(("cap " + ref, px + dx * CAP_VIA_DIST, py + dy * CAP_VIA_DIST))
                cand.append(("cap-end " + ref, None, None))     # marker: stop after the first free direction
    placed, skipped = {}, {}
    done_cap = False
    for kind, x, y in cand:
        if x is None:
            done_cap = False
            continue
        if kind.startswith("cap") and done_cap:
            continue
        if obs.ok(x, y):
            obs.add(x, y)
            placed[kind.split()[0] + (" " + kind.split()[1] if " " in kind else "")] = placed.get(kind.split()[0] + (" " + kind.split()[1] if " " in kind else ""), 0) + 1
            if not dry:
                add_via(b, x, y)
            if kind.startswith("cap"):
                done_cap = True
        else:
            k = kind.split()[0]
            skipped[k] = skipped.get(k, 0) + 1
    print("placed:", placed)
    print("skipped (collision):", skipped)
    if dry:
        return
    for t in b.GetTracks():                            # lock the RF tracks: the autorouter / GUI drag must not move them
        if t.GetClass() in ("PCB_TRACK", "PCB_ARC") and t.GetNetname() in RF_NETS:
            t.SetLocked(True)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(path, b)
    print("saved", path)


if __name__ == "__main__":
    main()
