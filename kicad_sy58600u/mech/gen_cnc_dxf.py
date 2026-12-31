#!/usr/bin/env python3
"""gen_cnc_dxf.py - CNC drilling/milling DXF files (mm) for the Tiny TDR in the Hammond 1590A.

PURPOSE
    Writes four set-up drawings for the machined casting and lid, in the conventions of the AD8317 project
    (ad8317_powermeter\\mech\\gen_cnc_dxf.py): machine frame X right, Y away from the operator, Z up (spindle);
    the face to be machined is UP, work zero X0 Y0 = lower-left corner of the part bounding box, Z0 = the machined
    (outer) surface, cuts go to negative Z.  Dimensions come from tdr_mech_params.py (single source of truth).
      cnc_floor_top.dxf       casting FLOOR (device top), outside face up: Ø6.8 hole for the vertical SMA at the exact centre
      cnc_wall_left_SMA.dxf   left end wall, outside face up: Ø6.8 hole for the edge SMA J2
      cnc_wall_right_USB.dxf  right end wall, outside face up: USB-C plug opening (stadium)
      cnc_lid_outside.dxf     lid, OUTSIDE face up: 2 x Ø3.2 light-pipe holes + 1 x Ø4.2 plunger hole (view from below the device)

USAGE
    cd <repo>\\kicad_sy58600u\\mech ;  python -B gen_cnc_dxf.py
    Needs Python 3.9+ and ezdxf (pip install ezdxf; tested 1.4.5).  Outputs the four .dxf next to this script.
    Example: python -B gen_cnc_dxf.py   -> prints 'written ...' and exit code 0.

ALGORITHM
    Board frame -> CNC frame.  Floor (viewed from outside, viewer at +z): x_cnc = BASE_HL + x, y_cnc = BASE_HW + y.
    Lid (viewed from outside, viewer at -z, so x is MIRRORED): x_cnc = LID_HX - x, y_cnc = LID_HY + y.
    End walls: y_cnc = height measured from the floor outer face = Z_FLOOR_OUT - z_axis (as AD8317: from the closed end).

STATUS: untested on the real casting (build verified: files are written and re-read in the self-check).  All [?]
    parameters in tdr_mech_params.py (floor thickness, USB-C height, XIAO height) must be measured before cutting.
    Changes state: writes the .dxf files in this folder only.
"""
from pathlib import Path

import ezdxf
from ezdxf.enums import TextEntityAlignment as TA

import tdr_mech_params as P

OUT = Path(__file__).resolve().parent
PIPE_HOLE_D = 3.2        # lid hole for the Ø3.0 light pipe [mm]: pipe + 0.2 mm sliding clearance (FDM, PETG) [?] verify with a print
PLUNGER_HOLE_D = 4.2     # lid hole for the Ø3.6 plunger stem [mm]: stem + 0.6 mm (same value as the AD8317 lever post hole) [V]


def new_doc():
    doc = ezdxf.new("R2010", setup=True)
    doc.units = ezdxf.units.MM
    for n, c in (("STOCK", 8), ("CUT_THROUGH", 1), ("CENTER", 3), ("AXES", 2), ("TEXT", 7)):
        doc.layers.add(n, color=c)
    return doc, doc.modelspace()


def text(m, x, y, s, h=1.8, al=TA.MIDDLE_LEFT):
    m.add_text(s, height=h, dxfattribs={"layer": "TEXT"}).set_placement((x, y), align=al)


def cross(m, x, y, s=2.5):
    m.add_line((x - s, y), (x + s, y), dxfattribs={"layer": "CENTER"})
    m.add_line((x, y - s), (x, y + s), dxfattribs={"layer": "CENTER"})


def rect(m, x0, y0, x1, y1, layer="STOCK"):
    m.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], close=True, dxfattribs={"layer": layer})


def slot(m, cx, cy, w, h, r):
    """Rounded rectangle (r = h/2 gives a stadium); bulge 0.41421356 = tan(22.5 deg) = 90 degree arc."""
    x1, x2, y1, y2 = cx - w / 2, cx + w / 2, cy - h / 2, cy + h / 2
    b = 0.41421356
    m.add_lwpolyline([(x1 + r, y1, 0), (x2 - r, y1, b), (x2, y1 + r, 0), (x2, y2 - r, b),
                      (x2 - r, y2, 0), (x1 + r, y2, b), (x1, y2 - r, 0), (x1, y1 + r, b)],
                     format="xyb", close=True, dxfattribs={"layer": "CUT_THROUGH"})


def notes(m, W, H, lines):
    for i, t in enumerate(lines):
        text(m, W + 6, H - 3 - i * 3.2, t, 1.6)


def axes(m, what):
    m.add_line((0, 0), (12, 0), dxfattribs={"layer": "AXES"})
    m.add_line((0, 0), (0, 12), dxfattribs={"layer": "AXES"})
    text(m, 13, 0, "X+", 2.0)
    text(m, 0, 14, "Y+", 2.0, TA.BOTTOM_CENTER)
    text(m, -2, -4, "X0 Y0 (work zero, lower-left corner of the bounding box)  Z0 = " + what, 1.6)


def hole(m, x, y, d, label, n):
    m.add_circle((x, y), d / 2, dxfattribs={"layer": "CUT_THROUGH"})
    cross(m, x, y)
    text(m, x, y + d / 2 + 2.5, str(n), 2.0, TA.MIDDLE_CENTER)
    return "%d  %s dia %.1f through, centre X%.2f Y%.2f" % (n, label, d, x, y)


def floor():
    doc, m = new_doc()
    W, H = 2 * P.BASE_HL, 2 * P.BASE_HW
    rect(m, 0, 0, W, H)
    lines = ["FLOOR (device top) - OUTSIDE FACE UP, set-up 1",
             "Bounding box %.1f x %.1f. SMA J2 end = left (X low), USB-C end = right." % (W, H),
             "Z0 = outer floor face; floor %.1f mm [?] -> cut to Z-%.1f (sacrificial backing)." % (P.FLOOR_T, P.FLOOR_T + 0.3),
             "",
             hole(m, P.BASE_HL, P.BASE_HW, P.SMA_HOLE_D, "VERTICAL SMA 60312102114405 (monopole), EXACT enclosure centre", 1),
             "   jack thread protrudes %.2f mm above Z0 (needs >= %.1f) [?]" % (P.JACK_PROTRUSION, P.ANT_THREAD_MIN)]
    notes(m, W, H, lines)
    axes(m, "outer floor face")
    doc.saveas(OUT / "cnc_floor_top.dxf")


def wall(side):
    doc, m = new_doc()
    W, H = 2 * P.BASE_HW, P.BASE_H
    rect(m, 0, 0, W, H)
    if side == "left":
        d = P.SMA_END
        x = P.BASE_HW - d["y"]                 # outside view of the left wall: viewer's left = +y (as AD8317)
        y = P.Z_FLOOR_OUT - d["z"]
        m.add_circle((x, y), d["d"] / 2, dxfattribs={"layer": "CUT_THROUGH"})
        lines = ["LEFT END WALL (SMA J2) - OUTSIDE FACE UP, set-up 2",
                 "1  SMA hole dia %.1f through the wall (%.1f mm), cut to Z-%.1f, centre X%.2f Y%.2f" % (d["d"], P.WALL_T, P.WALL_T + 0.3, x, y)]
        fname = "cnc_wall_left_SMA.dxf"
    else:
        d = P.USB_END
        x = P.BASE_HW + d["y"]
        y = P.Z_FLOOR_OUT - d["z"]
        slot(m, x, y, d["w"], d["h"], d["h"] / 2)
        lines = ["RIGHT END WALL (USB-C of the XIAO) - OUTSIDE FACE UP, set-up 3",
                 "1  USB-C opening %.1f x %.1f full radius through the wall (%.1f mm), cut to Z-%.1f," % (d["w"], d["h"], P.WALL_T, P.WALL_T + 0.3),
                 "   centre X%.2f Y%.2f; top edge %.2f mm below the floor outer face [?]" % (x, y, y - d["h"] / 2)]
        fname = "cnc_wall_right_USB.dxf"
    cross(m, x, y)
    text(m, x, y + 5.5, "1", 2.0, TA.MIDDLE_CENTER)
    lines += ["", "Bounding box %.1f (case width) x %.1f (case height). Y0 = floor outer face (closed end); rim at Y%.1f." % (W, H, H),
              "Z0 = outer surface of the end wall."]
    notes(m, W, H, lines)
    axes(m, "outer surface of the end wall")
    doc.saveas(OUT / fname)


def lid():
    doc, m = new_doc()
    W, H = 2 * P.LID_HX, 2 * P.LID_HY
    rect(m, 0, 0, W, H)
    lines = ["LID - OUTSIDE FACE UP (view from below the device, X mirrored vs the board), set-up 4",
             "Bounding box %.2f x %.2f (flange). SMA J2 end = RIGHT here (mirrored), USB-C end = left." % (W, H),
             "Z0 = outer lid face; lid plate %.1f mm -> cut to Z-%.1f (sacrificial backing)." % (P.LID_T, P.LID_T + 0.3),
             "Stock lid screw holes (4x) are not drawn: use the stock lid pattern [?]", ""]
    n = 1
    for (bx, by), dia, nm in ((P.LED_D1, PIPE_HOLE_D, "light pipe D1 (driver on)"),
                              (P.LED_D2, PIPE_HOLE_D, "light pipe D2 (status)"),
                              (P.SW1, PLUNGER_HOLE_D, "wake-button plunger SW1")):
        lines.append(hole(m, P.LID_HX - bx, P.LID_HY + by, dia, nm, n))
        n += 1
    notes(m, W, H, lines)
    axes(m, "outer lid face")
    doc.saveas(OUT / "cnc_lid_outside.dxf")


if __name__ == "__main__":
    floor()
    wall("left")
    wall("right")
    lid()
    for f in sorted(OUT.glob("cnc_*.dxf")):   # self-check: re-read every file
        d = ezdxf.readfile(f)
        print(f.name, "entities:", len(d.modelspace()))
    print("written to", OUT)
