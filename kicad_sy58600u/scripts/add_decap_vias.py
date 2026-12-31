"""Add 2-3 vias per supply decoupling capacitor pad (GND to the ground planes, supply pad to the supply plane/pour).

Purpose: requirement R-ROUT-7 (REQUIREMENTS.md).  Loop inductance of a decoupling capacitor is dominated by the via/track
between its pads and the planes; N parallel vias divide it by ~N.  Every pad of every supply decoupling capacitor gets up to
VIAS_PER_PAD vias placed beside the pad (not in the pad: JLCPCB via-in-pad needs filled vias = extra cost), as close as the
collision filter allows.  GND vias join F.Cu pour + L2 + L3 + B.Cu.  A supply-net via is only added where a copper plane/pour of
that net exists on an inner layer (otherwise it would be a dead stub): checked from the zones on the board
(VCC_DRV: island made by add_vccdrv_island.py; +3V3: In2 pour).

Usage (KiCad's Python, KiCad GUI closed, working dir kicad_sy58600u; commit first):
    "C:\\Program Files\\KiCad\\10.0\\bin\\python.exe" -B scripts\\add_decap_vias.py [--dry-run]
Input/output: tiny_tdr_sy58600u.kicad_pcb (rewritten unless --dry-run).  Reuses Obstacles of add_rf_stitching.py.
Status: build verified with kicad-cli DRC 2026-12-31; not simulated.  Changes board state: yes (vias).  Idempotent: existing
vias within VIA_REACH of a pad count towards the per-pad total.
Constants (mm):
  CAPS         the supply decoupling capacitors: C2 (VCC_DRV bulk after FB1), C5 (10 nF VT_REF/VCC_DRV), C6 (100 nF) and
               C7 (10 nF) at U2, C9 (10 uF +3V3 at the XIAO), C10 (100 nF at U3).  C3/C4 (RF/AC coupling) are NOT decoupling.
  VIAS_PER_PAD 3      target via count per pad (user 2026-12-31: 2-3 vias per capacitor); less than 2 is reported.
  OUT_DIST     0.9    smallest pad-centre-to-via distance (0402 pad 0.51 mm long: via edge 0.3 + 0.2 clearance + 0.255 = 0.755 min; 0.9 with margin).
  MAX_REACH    1.8    farthest accepted via distance from the pad centre; candidates on a 0.15 mm grid, nearest/outward first
                      (loop inductance grows ~0.5 nH per mm; farther vias no longer help).
  VIA_REACH    1.0    an existing via closer than this to a pad centre counts as that pad's via.
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pcbnew  # noqa: E402
import add_rf_stitching as st  # noqa: E402
import build_pcb as bp  # noqa: E402

CAPS = ["C2", "C5", "C6", "C7", "C9", "C10"]
VIAS_PER_PAD = 3
OUT_DIST = 0.9
MAX_REACH = 1.8
VIA_REACH = 1.0
INNER = (pcbnew.In1_Cu, pcbnew.In2_Cu)


def net_has_inner_plane(b, netname):
    for z in b.Zones():
        if z.GetNetname() == netname and any(z.IsOnLayer(l) for l in INNER) and not z.GetIsRuleArea():
            return True
    return False


def link_clear(b, pad, x, y):
    """True if a straight 0.2 mm F.Cu track from the pad centre to (x, y) keeps 0.1 mm (+ half width) from every foreign-net pad.

    Why: a supply via beside the pad is joined by a short track; without this test the track crossed a neighbouring pad of
    another net (DRC: shorting_items / clearance, seen 2026-12-31 on C6, C9, C10).
    """
    px, py = st.mmv(pad.GetPosition().x), st.mmv(pad.GetPosition().y)
    margin = bp.W_SIG / 2 + 0.1 + 0.05        # half track width + design clearance 0.1 mm + 0.05 mm margin
    for fp in b.GetFootprints():
        for q in fp.Pads():
            if q.GetNetname() == pad.GetNetname():
                continue
            bb = q.GetBoundingBox()
            x0, y0, x1, y1 = st.mmv(bb.GetLeft()) - margin, st.mmv(bb.GetTop()) - margin, st.mmv(bb.GetRight()) + margin, st.mmv(bb.GetBottom()) + margin
            for k in range(0, 11):
                tx, ty = px + (x - px) * k / 10, py + (y - py) * k / 10
                if x0 <= tx <= x1 and y0 <= ty <= y1:
                    return False
    return True


def main():
    dry = "--dry-run" in sys.argv
    path = os.path.join(os.path.dirname(HERE), bp.NAME + ".kicad_pcb")
    b = pcbnew.LoadBoard(path)
    obs = st.Obstacles(b)
    report = []
    for ref in CAPS:
        fp = b.FindFootprintByReference(ref)
        cx, cy = st.mmv(fp.GetPosition().x), st.mmv(fp.GetPosition().y)
        for pad in fp.Pads():
            net = pad.GetNetname()
            if net != bp.GND_NET and not net_has_inner_plane(b, net):
                report.append("%s pad %s [%s]: no inner plane of this net -> no via" % (ref, pad.GetNumber(), net))
                continue
            px, py = st.mmv(pad.GetPosition().x), st.mmv(pad.GetPosition().y)
            have = sum(1 for (vx, vy) in obs.vias if math.hypot(vx - px, vy - py) < VIA_REACH)
            # outward axis = from the capacitor centre through the pad centre, snapped to x or y
            ax, ay = px - cx, py - cy
            if abs(ax) >= abs(ay):
                ux, uy = (1, 0) if ax > 0 else (-1, 0)
            else:
                ux, uy = (0, 1) if ay > 0 else (0, -1)
            cands = []
            for i in range(-12, 13):
                for j in range(-12, 13):
                    dx, dy = i * 0.15, j * 0.15
                    d = math.hypot(dx, dy)
                    if d < OUT_DIST - 0.05 or d > MAX_REACH:
                        continue
                    cands.append((d - 0.3 * (dx * ux + dy * uy), px + dx, py + dy))   # prefer the outward side
            cands.sort()
            placed = 0
            for _, x, y in cands:
                if have + placed >= VIAS_PER_PAD:
                    break
                if obs.ok(x, y) and (net == bp.GND_NET or link_clear(b, pad, x, y)):
                    obs.add(x, y)
                    placed += 1
                    if not dry:
                        v = pcbnew.PCB_VIA(b)
                        v.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)))
                        v.SetViaType(pcbnew.VIATYPE_THROUGH)
                        v.SetWidth(pcbnew.FromMM(st.VIA_DIA))
                        v.SetDrill(pcbnew.FromMM(st.VIA_DRILL))
                        v.SetNet(pad.GetNet())
                        b.Add(v)
                        if net != bp.GND_NET:
                            # supply via sits beside the pad: join it to the pad with a short F.Cu track (GND vias join the F.Cu pour)
                            tr = pcbnew.PCB_TRACK(b)
                            tr.SetStart(pad.GetPosition())
                            tr.SetEnd(v.GetPosition())
                            tr.SetWidth(pcbnew.FromMM(bp.W_SIG))
                            tr.SetLayer(pcbnew.F_Cu)
                            tr.SetNet(pad.GetNet())
                            b.Add(tr)
            report.append("%s pad %s [%s]: existing %d, added %d%s" % (ref, pad.GetNumber(), net, have, placed,
                                                                      "" if have + placed >= 2 else "   <-- BELOW 2 VIAS"))
    print("\n".join(report))
    if dry:
        return
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(path, b)
    print("saved", path)


if __name__ == "__main__":
    main()
