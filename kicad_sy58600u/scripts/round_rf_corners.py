"""Replace the 90 degree corners of the RF tracks by circular arcs (requirement R-ROUT-9).

Purpose: a square corner of a 50 ohm line has excess capacitance (~0.02-0.04 pF for 0.15 mm width) and radiates; an arc of radius
RADIUS_MM keeps the line width constant around the bend.  For every pair of RF-net track segments of the same net that meet at
a right angle, both segments are shortened by RADIUS_MM and a PCB_ARC (tangent to both) is inserted.
Algorithm: corner P, unit directions da, db from P along the two segments; arc start A = P + da*R, end B = P + db*R, centre
C = A + db*R; arc mid = C - (da + db)/sqrt(2) * R (the point of the circle nearest to P).
Then (a) GND vias that lie closer than the RF via clearance to the new arcs are deleted (re-run add_rf_stitching.py to refill the
fence around the arcs), (b) the arcs are locked like the other RF tracks.
Usage (KiCad's Python, KiCad GUI closed, working dir kicad_sy58600u, commit first):
    "C:\\Program Files\\KiCad\\10.0\\bin\\python.exe" -B scripts\\round_rf_corners.py
Input/output: tiny_tdr_sy58600u.kicad_pcb (rewritten).  Idempotent (no right-angle pairs left = no change).  Changes board state: yes.
Constants:
  RADIUS_MM 0.6   arc radius [mm]: >= 4 x line width 0.15 mm (rule of thumb R >= 3 W for a smooth bend [?]); the CPWG gap 0.25 mm
                  and the fence via offset 0.6 mm keep the inner copper edge >= 0.1 mm from the arc.
  VIA_CLEAR 0.26  min distance via edge -> arc edge [mm] (50R class clearance 0.25 + 0.01).
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pcbnew  # noqa: E402
import build_pcb as bp  # noqa: E402
import add_rf_stitching as st  # noqa: E402

RADIUS_MM = 0.6
VIA_CLEAR = 0.26
RF_NETS = st.RF_NETS


def main():
    path = os.path.join(os.path.dirname(HERE), bp.NAME + ".kicad_pcb")
    b = pcbnew.LoadBoard(path)
    tracks = [t for t in b.GetTracks() if t.GetClass() == "PCB_TRACK" and t.GetNetname() in RF_NETS]
    xy = lambda v: (st.mmv(v.x), st.mmv(v.y))
    arcs, done = [], set()
    for i, t1 in enumerate(tracks):
        for t2 in tracks[i + 1:]:
            if t1.GetNetname() != t2.GetNetname() or id(t1) in done or id(t2) in done:
                continue
            ends1 = {"s": xy(t1.GetStart()), "e": xy(t1.GetEnd())}
            ends2 = {"s": xy(t2.GetStart()), "e": xy(t2.GetEnd())}
            for k1, p1 in ends1.items():
                for k2, p2 in ends2.items():
                    if math.hypot(p1[0] - p2[0], p1[1] - p2[1]) > 1e-3:
                        continue
                    o1 = ends1["e" if k1 == "s" else "s"]
                    o2 = ends2["e" if k2 == "s" else "s"]
                    l1, l2 = math.hypot(o1[0] - p1[0], o1[1] - p1[1]), math.hypot(o2[0] - p1[0], o2[1] - p1[1])
                    da = ((o1[0] - p1[0]) / l1, (o1[1] - p1[1]) / l1)
                    db = ((o2[0] - p1[0]) / l2, (o2[1] - p1[1]) / l2)
                    if abs(da[0] * db[0] + da[1] * db[1]) > 1e-3 or min(l1, l2) < RADIUS_MM + 0.2:
                        continue                         # not a right angle, or a segment too short for the arc
                    P, R = p1, RADIUS_MM
                    A = (P[0] + da[0] * R, P[1] + da[1] * R)
                    B = (P[0] + db[0] * R, P[1] + db[1] * R)
                    C = (A[0] + db[0] * R, A[1] + db[1] * R)
                    M = (C[0] - (da[0] + db[0]) / math.sqrt(2) * R, C[1] - (da[1] + db[1]) / math.sqrt(2) * R)
                    for t, k, newp in ((t1, k1, A), (t2, k2, B)):
                        v = pcbnew.VECTOR2I(pcbnew.FromMM(newp[0]), pcbnew.FromMM(newp[1]))
                        t.SetStart(v) if k == "s" else t.SetEnd(v)
                    arcs.append((t1.GetNetname(), t1.GetWidth(), A, M, B))
                    done.update((id(t1), id(t2)))
    for net, w, A, M, B in arcs:
        a = pcbnew.PCB_ARC(b)
        a.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(A[0]), pcbnew.FromMM(A[1])))
        a.SetMid(pcbnew.VECTOR2I(pcbnew.FromMM(M[0]), pcbnew.FromMM(M[1])))
        a.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(B[0]), pcbnew.FromMM(B[1])))
        a.SetWidth(w)
        a.SetLayer(pcbnew.F_Cu)
        a.SetNet(b.FindNet(net))
        a.SetLocked(True)
        b.Add(a)
    # delete fence vias that now touch an arc (corner region)
    removed = 0
    for _, w, A, M, B in arcs:
        pts = st.arc_points(A[0], A[1], M[0], M[1], B[0], B[1], 12)
        for v in list(b.GetTracks()):
            if v.GetClass() == "PCB_VIA":
                vx, vy = st.mmv(v.GetPosition().x), st.mmv(v.GetPosition().y)
                d = min(st.seg_dist(vx, vy, p[0], p[1], q[0], q[1]) for p, q in zip(pts, pts[1:]))
                if d < st.VIA_DIA / 2 + pcbnew.ToMM(w) / 2 + VIA_CLEAR:
                    b.Delete(v)
                    removed += 1
    print("arcs:", len(arcs), "fence vias removed:", removed)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(path, b)


if __name__ == "__main__":
    main()
