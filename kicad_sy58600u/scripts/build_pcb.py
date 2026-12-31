#!/usr/bin/env python3
"""build_pcb.py - builds the preliminary Tiny TDR PCB (Hammond 1590A, AD8317 stackup) with KiCad pcbnew.

PURPOSE
    Creates ``tiny_tdr_sy58600u.kicad_pcb`` from the schematic netlist: AD8317 stackup/design settings,
    Hammond 1590A board outline (88 x 34 mm), the HFSS-optimised Wurth 60312202114307 footprint (307_b0),
    hand-routed RF chain (0.15 mm line, as the 307_b0 neck), GND planes, then (optional) Freerouting.

USAGE   (KiCad python, run from kicad_sy58600u)
    "C:\\Program Files\\KiCad\\10.0\\bin\\python.exe" scripts\\build_pcb.py [--route]
      (no flag)  placement + RF routing + zones, writes the .kicad_pcb and exports <name>.dsn
      --route    additionally runs Freerouting (java -jar, FREEROUTING_JAR) on the DSN and imports the SES
    Needs: KiCad 10.0.8 (pcbnew python), Java 21 + freerouting-2.1.0.jar for --route, python.exe of KiCad.
    Inputs : tiny_tdr_sy58600u.kicad_sch (netlist via kicad-cli), AD8317 board (stackup template), lib\\*.pretty
    Outputs: tiny_tdr_sy58600u.kicad_pcb, .kicad_dru, .kicad_pro (settings merged), .dsn/.ses (temp, scratch dir)
    Overwrites the generated PCB; never touches the original TDR1 files.

ALGORITHM
    1. kicad-cli exports the schematic netlist (XML); parts, footprints and pin->net maps are read.
    2. A new board takes the design settings (incl. stackup JLC04161H-3313: F.Cu 35 um / prepreg 3313
       0.0994 mm er 4.5 / In1 / core 1.265 mm er 4.6 / In2 / prepreg / B.Cu, ENIG) from the AD8317 board.
    3. Footprints are placed from PLACE (board-centre relative, mm, y down); pads receive nets.
    4. The RF chain Q -> R7 -> star node -> R8/R10 -> R9/R11 -> SMA pad 1 is drawn explicitly (0.15 mm).
    5. GND zones on F.Cu, In1, In2, B.Cu; the rule-area keepouts inside the SMA footprint stay in force.
    6. Specctra DSN export -> Freerouting (fixed RF tracks stay) -> SES import -> zone refill.

STATUS: preliminary placement, not DRC-clean by construction (see the DRC report next to the PCB).
    Not simulated in HFSS.  Changes state: writes the PCB files in the project folder only.
"""
import json
import os
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tdr_meta  # title block, revision, date shared with the schematic and the sticker

# ----------------------------------------------------------------------------- constants
HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
NAME = "tiny_tdr_sy58600u"                      # project file stem
KICAD_SHARE = r"C:\Program Files\KiCad\10.0\share\kicad"
KICAD_CLI = r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe"
GITHUB = r"C:\Users\RWache\OneDrive - Rockwell Automation, Inc\Simulation tools\GitHub"
AD8317_DIR = GITHUB + r"\ad8317_powermeter\kicad"  # source of stackup, design rules (JLCPCB), settings
FREEROUTING_JAR = (r"C:\Users\RWache\OneDrive - Rockwell Automation, Inc\Simulation tools\KiCad\10.0\3rdparty"
                   r"\plugins\app_freerouting_kicad-plugin\jar\freerouting-2.1.0.jar")
JAVA = r"C:\Program Files\Microsoft\jdk-21.0.11.10-hotspot\bin\java.exe"
SCRATCH = os.environ.get("TINYTDR_SCRATCH", os.path.join(PROJ, "build_tmp"))  # DSN/SES/netlist scratch dir

CX, CY = 150.0, 100.0   # board centre in KiCad sheet coordinates [mm]; arbitrary page position
# Hammond 1590A outline footprint: edge lines x = +-44, y = +-17, corner arcs radius 3 (straight edge only |y| <= 10 / |x| <= 37)
HALF_W, HALF_H = 44.0, 17.0   # half size of the board outline [mm] (88 x 34, source: Hammond_1590A_Board_Outline)
SMA_EDGE_OFFSET = 7.045       # SMA origin (pad 1) to board edge [mm]; footprint cut-out depth, source: 307_b0 Edge.Cuts
W_RF = 0.15                   # RF line width [mm]: neck of the 307_b0 pad; CPWG conformal t=0, gap 0.25 -> 58.5 ohm (about 51 ohm with 35 um Cu) [?]
W_SIG = 0.25                  # general signal width [mm]: "thicker tracks" for fab safety (user 2026-12-31; JLCPCB standard >= 0.127, 0.25 = easy yield)
W_PWR = 0.4                   # supply nets /+3V3 /VCC_DRV /VBUS_5V /VBAT width [mm] (~1 A at 35 um Cu, margin)
VIA_DIA, VIA_DRILL = 0.6, 0.3   # via [mm]: JLCPCB "standard" via 0.6/0.3 (was 0.45/0.2 minimum; user 2026-12-31: standard vias for fab safety)
GND_ZONE_CLEARANCE = 0.25     # clearance of the F.Cu GND pour to the RF line [mm] = CPWG gap used for the 50 ohm estimate
OTHER_CLEARANCE = 0.2         # clearance of inner/back pours [mm]

# ref -> (x, y, rotation deg CCW visual, side) relative to the board centre; y down
PLACE = {
    # --- F.Cu (top side = towards the casting floor): RF chain, driver, XIAO, power switch ---
    "J2": (-HALF_W + SMA_EDGE_OFFSET, 0.0, 270),      # OUT1 (50 ohm terminated), left short wall (user: keep)
    "J3": (0.0, 0.0, 0),         # OUT2 (monopole): VERTICAL SMA 60312102114405 at the EXACT board/enclosure centre (user, 2026-12-31)
    "R12": (-31.0, 0.51, 270),   # 49.9 ohm termination tee on the OUT1 line
    "R9": (-27.0, 0.0, 180), "R8": (-15.0 - 1.1 - 0.825, 0.0, 180),    # OUT1 arm: node (-15, 0) -> R8 16.9 -> R9 0R -> J2
    # Compact star splitter (R-ELE-10): node N = (SPL_NODE_X, 0); the three node pads sit SPL_PAD_D (vertical arms) / SPL_PAD_DH (R8)
    # from N, pad edges >= 0.2 mm apart (JLCPCB min 0.1 mm).  Centre = N -/+ (SPL_PAD_D + R0603 pad offset 0.825 mm).
    "R7": (-15.0, -(0.8 + 0.825), 270),    # Q_OUT -> node (above the node), pin 2 at N - 0.8 mm
    "R10": (-15.0, 0.8 + 0.825, 270),      # node -> OUT2 arm (below the node), pin 1 at N + 0.8 mm
    "R11": (-12.5, 5.5, 0),      # 0R DC-block option, OUT2 arm; the line then runs along y = 5.5 to x = 0 and up into J3 pad 1
    "U2": (-8.0, -6.0, 180), "R6": (-11.5, -8.0, 180),
    "C3": (-5.0, -4.0, 180), "C4": (-5.0, -8.0, 180), "C5": (-2.5, -6.0, 0),
    "C6": (-11.5, -3.5, 0), "C7": (-13.0, -1.0, 0),
    "FB1": (-1.0, -12.5, 0), "C2": (3.0, -12.5, 0),     # driver supply filter next to U2 (was far below)
    "Q1": (10.0, -12.5, 0), "R3": (15.0, -12.5, 0),     # P-MOS driver supply switch + gate pull-up
    "U3": (14.0, -6.0, 0),       # SN74LVC2G14DBV Schmitt buffer XIAO -> driver, Vcc = VCC_DRV like U2 (user 2026-12-31)
    "C10": (18.0, -3.0, 0),      # 100 nF at U3 pin 5
    "R5": (8.0, -6.0, 0),        # 150 ohm series resistor at the U3 output (damps the line to the SY58600U input)
    "U1": (33.0, 0.0, 270),      # XIAO ESP32-C3, USB-C end towards the right wall (user: keep)
    "C9": (33.0, 12.5, 0),       # 10 uF on +3V3 at XIAO pin 12
    "R14": (19.5, -12.5, 0), "R15": (23.5, -12.5, 0),     # VBUS divider above the XIAO top row (D2 = VBUS_SENSE is on this row)
    # --- B.Cu (towards the 4-screw lid): battery socket, wake button, LEDs (side 'B'); user row along y = +10..14 right of centre ---
    "J1": (-10.0, 10.5, 0, "B"),      # THT JST S2B-PH-K-S (TME) since 2026-12-31,                             # LiPo JST PH SMD side-entry; battery free volume x -30..6, y -14..8
    "R1": (-3.0, 14.0, 0, "B"), "R2": (0.5, 14.0, 0, "B"), "C1": (4.0, 14.0, 0, "B"),   # VBAT sense divider
    # --- user 2026-12-31 (rev C): button and LEDs on the TOP side (F.Cu, towards the casting floor, operated/seen through the floor
    #     from the outside of the device), clear of the XIAO module (courtyard x >= 22.5 at y -8.9..8.9) and of U3/C10/R5 ---
    "SW1": (17.0, 8.0, 0),                                   # wake button B3FS (6 x 6 mm), plunger through the floor hole
    "D1": (5.0, 13.5, 0), "R4": (5.0, 10.2, 0),               # driver-on LED + 1k (window in the floor / sticker)
    "D2": (11.0, 13.5, 0), "R16": (11.0, 10.2, 0),            # status LED + 1k
    "R13": (32.5, 14.0, 0, "B"), "C8": (32.5, 11.0, 0, "B"),   # button pull-up / debounce
}
GND_NET = "GND"
# experiment hook: TINYTDR_PLACE_OVERRIDE='{"SW1": [27.5, 13.0, 0]}' overrides PLACE entries without editing the file (placement trials)
if os.environ.get("TINYTDR_PLACE_OVERRIDE"):
    for _r, _v in json.loads(os.environ["TINYTDR_PLACE_OVERRIDE"]).items():
        PLACE[_r] = tuple(_v)


def mm(v):
    return pcbnew.FromMM(v)


def pt(x, y):
    return pcbnew.VECTOR2I(mm(CX + x), mm(CY + y))


def lib_dir(nick):
    """Footprint library directory for a nickname (project libs first, then KiCad stock)."""
    for base in (os.path.join(PROJ, "lib"), KICAD_SHARE + r"\footprints"):
        d = os.path.join(base, nick + ".pretty")
        if os.path.isdir(d):
            return d
    raise SystemExit("footprint library not found: " + nick)


def read_netlist():
    os.makedirs(SCRATCH, exist_ok=True)
    xml = os.path.join(SCRATCH, NAME + ".xml")
    subprocess.run([KICAD_CLI, "sch", "export", "netlist", "--format", "kicadxml", "-o", xml,
                    os.path.join(PROJ, NAME + ".kicad_sch")], check=True, capture_output=True)
    root = ET.parse(xml).getroot()
    comps = {}
    for c in root.find("components"):
        comps[c.get("ref")] = (c.findtext("value"), c.findtext("footprint"))
    nets = {}
    for n in root.find("nets"):
        nets[n.get("name")] = [(nd.get("ref"), nd.get("pin")) for nd in n.findall("node")]
    return comps, nets


def new_board():
    """New board with the AD8317 stackup/design settings (4 layers, 1.5842 mm, ENIG)."""
    src = pcbnew.LoadBoard(os.path.join(AD8317_DIR, "ad8317_powermeter.kicad_pcb"))
    path = os.path.join(PROJ, NAME + ".kicad_pcb")
    b = pcbnew.CreateEmptyBoard()
    b.SetCopperLayerCount(4)
    b.SetDesignSettings(src.GetDesignSettings())
    b.SetEnabledLayers(src.GetEnabledLayers())
    b.SetVisibleLayers(src.GetVisibleLayers())
    b.SetFileName(path)
    return b, path


class Builder:
    def __init__(self):
        self.b, self.path = new_board()
        self.netinfo = {}
        self.comps, self.nets = read_netlist()

    def net(self, name):
        if name not in self.netinfo:
            ni = pcbnew.NETINFO_ITEM(self.b, name)
            self.b.Add(ni)
            self.netinfo[name] = ni
        return self.netinfo[name]

    # -- footprints
    def place_all(self):
        pinnet = {}
        for name, nodes in self.nets.items():
            for ref, pin in nodes:
                pinnet[(ref, pin)] = name
        for ref, (val, fpid) in sorted(self.comps.items()):
            nick, fname = fpid.split(":")
            fp = pcbnew.FootprintLoad(lib_dir(nick), fname)
            if fp is None:
                raise SystemExit("cannot load footprint " + fpid)
            if fname == "J_Wurth_WR-SMA_60312102114405":
                # The stock footprint draws its GND copper shape as net-less F.Cu polygons on top of the GND pads
                # (DRC: shorting_items).  They are removed on the board; pads "2" (1.5 x 7 mm) stay.
                for g in list(fp.GraphicalItems()):
                    if g.GetLayer() == pcbnew.F_Cu:
                        fp.Remove(g)
            fp.SetReference(ref)
            fp.SetValue(val)
            x, y, rot, *side = PLACE[ref]
            self.b.Add(fp)
            if side and side[0] == "B":
                fp.Flip(pt(x, y), True)     # mirror to B.Cu (left-right flip about the footprint origin)
            fp.SetPosition(pt(x, y))
            fp.SetOrientationDegrees(rot)
            for pad in fp.Pads():
                n = pinnet.get((ref, pad.GetNumber()))
                if n:
                    pad.SetNet(self.net(n))
        # mechanical outline (same footprint as the AD8317 board, not in the schematic)
        o = pcbnew.FootprintLoad(lib_dir("ad8317_custom"), "Hammond_1590A_Board_Outline")
        o.SetReference("MECH1")
        o.SetPosition(pt(0, 0))
        o.SetOrientationDegrees(180)
        self.b.Add(o)

    def pad_xy(self, ref, pin):
        fp = self.b.FindFootprintByReference(ref)
        for p in fp.Pads():
            if p.GetNumber() == str(pin):
                v = p.GetPosition()
                return pcbnew.ToMM(v.x) - CX, pcbnew.ToMM(v.y) - CY
        raise SystemExit("pad not found %s.%s" % (ref, pin))

    # -- copper
    def track(self, net, pts, width=W_RF, layer=pcbnew.F_Cu):
        for a, c in zip(pts, pts[1:]):
            t = pcbnew.PCB_TRACK(self.b)
            t.SetStart(pt(*a))
            t.SetEnd(pt(*c))
            t.SetWidth(mm(width))
            t.SetLayer(layer)
            t.SetNet(self.net(net))
            self.b.Add(t)

    def via(self, net, x, y):
        v = pcbnew.PCB_VIA(self.b)
        v.SetPosition(pt(x, y))
        v.SetViaType(pcbnew.VIATYPE_THROUGH)
        v.SetWidth(mm(VIA_DIA))
        v.SetDrill(mm(VIA_DRILL))
        v.SetNet(self.net(net))
        self.b.Add(v)

    def pour(self, layer, name, clearance):
        z = pcbnew.ZONE(self.b)
        z.SetLayer(layer)
        z.SetNet(self.net(GND_NET))
        z.SetZoneName(name)
        z.SetLocalClearance(mm(clearance))
        z.SetMinThickness(mm(0.15))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)  # no floating copper islands (corner notches)
        z.SetAssignedPriority(1)
        ol = z.Outline()
        ol.NewOutline()
        for x, y in ((-HALF_W, -HALF_H), (HALF_W, -HALF_H), (HALF_W, HALF_H), (-HALF_W, HALF_H)):
            ol.Append(mm(CX + x), mm(CY + y))
        self.b.Add(z)

    def rf_chain(self):
        """Explicit 0.15 mm RF chain (net, points); pads give the end points."""
        P = self.pad_xy
        j2 = P("J2", 1)
        self.track("Net-(J2-In)", [(j2[0], j2[1]), P("R12", 1), P("R9", 2)])
        self.track("Net-(R8-Pad2)", [P("R9", 1), P("R8", 2)])
        # star node (default (-15, 0), board-centre relative): R8 (to J2), R7 above (from Q), R10 below (to J3)
        nx, ny = getattr(self, "node", (-15.0, 0.0))
        self.track("/SPL_N", [P("R8", 1), (nx, ny), P("R7", 2)])
        self.track("/SPL_N", [(nx, ny), P("R10", 1)])
        # OUT2 arm: R10.2 down to y = 5.5, R11, then along y = 5.5 to x = 0 and up into the centre SMA pad 1
        r11a, r11b = P("R11", 1), P("R11", 2)
        self.track("Net-(R10-Pad2)", [P("R10", 2), (P("R10", 2)[0], r11a[1]), r11a])
        j3 = P("J3", 1)
        self.track("Net-(J3-In)", [r11b, (j3[0], r11b[1]), (j3[0], j3[1])])
        # Q_OUT: U2.7 west along its pad row, then down to R7.1
        q = P("U2", 7)
        self.track("/Q_OUT", [q, (P("R7", 1)[0], q[1]), P("R7", 1)])

    def annotate(self):
        """Title block (same as the schematic) and the descriptive layer: ONLY F.SilkS is used (user rule 2026-12-31).

        1. Title block <- tdr_meta (title, date, rev, company, comments identical to the schematic title block).
        2. Two silkscreen lines on F.SilkS in the free F.Cu area bottom-left: project name + revision, description + date.
        3. Nothing on B.SilkS: footprint graphics on B.SilkS are removed and the reference/value texts of B.Cu parts
           are hidden (the B side has no descriptive layer, the BOM/assembly drawing identifies the parts).
        """
        tb = self.b.GetTitleBlock()
        tb.SetTitle(tdr_meta.TITLE)
        tb.SetDate(tdr_meta.DATE)
        tb.SetRevision(tdr_meta.REV)
        tb.SetCompany(tdr_meta.COMPANY)
        tb.SetComment(0, tdr_meta.COMMENT1)
        tb.SetComment(1, tdr_meta.COMMENT2)
        SILK_H = 1.2        # text height [mm] (readable, >= JLCPCB 0.8 mm minimum), stroke 0.15 mm = 1/8 of height [?]
        for i, (txt, y) in enumerate(((tdr_meta.SILK_LINE1, 11.5), (tdr_meta.SILK_LINE2, 13.7))):
            t = pcbnew.PCB_TEXT(self.b)
            t.SetText(txt)
            t.SetLayer(pcbnew.F_SilkS)
            t.SetPosition(pt(-34.0, y))
            t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_LEFT)
            t.SetTextSize(pcbnew.VECTOR2I(mm(SILK_H), mm(SILK_H)))
            t.SetTextThickness(mm(0.15))
            self.b.Add(t)
        for fp in self.b.GetFootprints():
            if fp.GetLayer() == pcbnew.B_Cu:
                fp.Reference().SetVisible(False)
                fp.Value().SetVisible(False)
                for g in list(fp.GraphicalItems()):
                    if g.GetLayer() == pcbnew.B_SilkS:
                        fp.Remove(g)

    def antipads(self):
        """Antipads (copper-pour keepouts) in L2 (In1_Cu, GND) under the splitter resistors R7/R8/R10 (requirement R-ELE-10).

        Why: a 0603 pad (0.8 x 0.95 mm) over L2 at ~0.1 mm (prepreg 3313, Dk ~4.1 [?]) is ~0.25-0.35 pF; the node with three
        pads ~0.6-1 pF = 26 ohm / 13 ohm at 20 GHz, which destroys S11.  Removing L2 under the pads moves the reference to L3
        (~1.2 mm away, ~0.03 pF/pad).  One rectangle per resistor = its two pads + ANTIPAD_MARGIN; the 50 ohm lines
        keep their L2 reference outside the rectangles.  Rule areas forbid only zone fill (no tracks/vias/pads rules).
        Size/shape to be tuned in HFSS (R-SIM-4): [?].
        """
        ANTIPAD_MARGIN = 0.15   # mm, copper-free border around the pads on L2 (arbitrary start value; tune in HFSS)
        for ref in ("R7", "R8", "R10"):
            fp = self.b.FindFootprintByReference(ref)
            xs, ys = [], []
            for pad in fp.Pads():
                bb = pad.GetBoundingBox()
                xs += [bb.GetLeft(), bb.GetRight()]
                ys += [bb.GetTop(), bb.GetBottom()]
            m = mm(ANTIPAD_MARGIN)
            z = pcbnew.ZONE(self.b)
            z.SetIsRuleArea(True)
            z.SetLayer(pcbnew.In1_Cu)
            z.SetZoneName("ANTIPAD_" + ref)
            for name in ("SetDoNotAllowZoneFills", "SetDoNotAllowCopperPour"):
                if hasattr(z, name):
                    getattr(z, name)(True)
                    break
            z.SetDoNotAllowTracks(False)
            z.SetDoNotAllowVias(False)
            z.SetDoNotAllowPads(False)
            ol = z.Outline()
            ol.NewOutline()
            for x, y in ((min(xs) - m, min(ys) - m), (max(xs) + m, min(ys) - m), (max(xs) + m, max(ys) + m), (min(xs) - m, max(ys) + m)):
                ol.Append(x, y)
            self.b.Add(z)

    def zones(self):
        self.antipads()
        self.pour(pcbnew.F_Cu, "GND_F", GND_ZONE_CLEARANCE)
        self.pour(pcbnew.In1_Cu, "GND_In1", OTHER_CLEARANCE)
        self.pour(pcbnew.In2_Cu, "GND_In2", OTHER_CLEARANCE)
        self.pour(pcbnew.B_Cu, "GND_B", OTHER_CLEARANCE)

    def save(self):
        pcbnew.ZONE_FILLER(self.b).Fill(self.b.Zones())  # fill pours so DRC/plots show the planes
        pcbnew.SaveBoard(self.path, self.b)


def export_dsn(path):
    dsn = os.path.join(SCRATCH, NAME + ".dsn")
    b = pcbnew.LoadBoard(path)
    pcbnew.ExportSpecctraDSN(b, dsn)
    return dsn


def route(path):
    dsn = export_dsn(path)
    ses = os.path.join(SCRATCH, NAME + ".ses")
    cmd = [JAVA, "-jar", FREEROUTING_JAR, "-de", dsn, "-do", ses, "-mp", os.environ.get("TINYTDR_FR_MP", "100"), "-mt", "1"]   # max autorouter passes [-]; lower value = shorter run (env TINYTDR_FR_MP)
    print("running", " ".join(cmd))
    # Freerouting 2.x opens a modal "User Settings" window (analytics consent + e-mail) that can stall a headless run.  These
    # FREEROUTING__* environment variables (Freerouting settings override convention [?]) disable analytics/contact and the GUI;
    # no personal data (e-mail) is ever entered for the tool.
    env = dict(os.environ, FREEROUTING__GUI__ENABLED="false", FREEROUTING__USAGE_AND_DIAGNOSTIC_DATA__DISABLE_ANALYTICS="true",
               FREEROUTING__USAGE_AND_DIAGNOSTIC_DATA__ALLOW_CONTACT="false")
    subprocess.run(cmd, check=False, env=env, timeout=int(os.environ.get("TINYTDR_FR_TIMEOUT", "900")))  # s; Freerouting sometimes never exits after optimisation (seen 2026-12-31)
    if not os.path.exists(ses):
        raise SystemExit("Freerouting produced no SES")
    b = pcbnew.LoadBoard(path)
    pcbnew.ImportSpecctraSES(b, ses)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(path, b)


def audit(path):
    """Continuity audit (workspace rule 6): DRC unconnected count, RF line lengths, SMA GND pads on the GND net.

    Writes continuity_audit.json next to the PCB.  PASS only if DRC reports 0 unconnected items and
    every pad of every net belongs to one connected copper cluster (what 'unconnected = 0' means).
    """
    drc_json = os.path.join(SCRATCH, "drc.json")
    subprocess.run([KICAD_CLI, "pcb", "drc", "--severity-all", "--format", "json", "-o", drc_json, path],
                   check=False, capture_output=True)
    d = json.load(open(drc_json, encoding="utf-8"))
    by_type = {}
    # KiCad JSON keeps ratsnest gaps in a separate "unconnected_items" list: count both lists
    for v in d.get("violations", []) + d.get("unconnected_items", []):
        by_type[v["type"]] = by_type.get(v["type"], 0) + 1
    b = pcbnew.LoadBoard(path)
    rf_nets = ["/Q_OUT", "Net-(U2-/Q)", "/SPL_N", "Net-(R8-Pad2)", "Net-(J2-In)", "Net-(R10-Pad2)", "Net-(J3-In)"]
    length = {n: 0.0 for n in rf_nets}
    for t in b.GetTracks():
        if t.GetClass() == "PCB_TRACK" and t.GetNetname() in length:
            length[t.GetNetname()] += pcbnew.ToMM(t.GetLength())
    gnd_pads = {r: sum(1 for p in b.FindFootprintByReference(r).Pads() if p.GetNetname() == GND_NET)
                for r in ("J2", "J3")}
    out = {"board": os.path.basename(path), "drc_violations_by_type": by_type,
           "unconnected_items": by_type.get("unconnected_items", 0),
           "rf_track_length_mm": {k: round(v, 3) for k, v in length.items()},
           "sma_gnd_pad_count": gnd_pads,
           "pass": by_type.get("unconnected_items", 0) == 0 and by_type.get("shorting_items", 0) == 0,
           "note": "Connectivity audit of the BUILT PCB only; HFSS model continuity must be audited separately."}
    json.dump(out, open(os.path.join(PROJ, "continuity_audit.json"), "w", encoding="utf-8"), indent=2)
    print("audit:", json.dumps(out))


def settings_files():
    """Copy the JLCPCB design rules and merge the AD8317 project settings."""
    shutil.copy(os.path.join(AD8317_DIR, "ad8317_powermeter.kicad_dru"), os.path.join(PROJ, NAME + ".kicad_dru"))
    # RF routing rules of this project (CPWG, no vias in the RF path, HighSpeed): appended to the JLCPCB base rules
    with open(os.path.join(PROJ, "rf_rules.kicad_dru.part"), encoding="utf-8") as f_part, \
            open(os.path.join(PROJ, NAME + ".kicad_dru"), "a", encoding="utf-8") as f_dru:
        f_dru.write(f_part.read())
    src = json.load(open(os.path.join(AD8317_DIR, "ad8317_powermeter.kicad_pro"), encoding="utf-8"))
    dst_path = os.path.join(PROJ, NAME + ".kicad_pro")
    dst = json.load(open(dst_path, encoding="utf-8")) if os.path.exists(dst_path) else {}
    dst["board"] = src.get("board", {})
    # Net classes used by the EMC Auditor rules (emc_rules.project.toml): "50R" = 50 ohm RF path
    # Q_OUT -> splitter -> SMA (track W_RF, impedance/length/exposure/isolation checks), "HighSpeed" =
    # buffered pulse path XIAO -> U3 -> R5 -> C3 -> driver input (edge ~ 100 ps class).  Net names as written by KiCad ("/NAME", "Net-(Ref-Pad)").
    rf50 = ["/Q_OUT", "Net-(U2-/Q)", "/SPL_N",   # "Net-(U2-/Q)" = complementary output U2 pin 6 (/Q) -> R6 49.9 ohm termination: RF too (user 2026-12-31)
             "Net-(R8-Pad2)", "Net-(R9-Pad2)", "Net-(J2-In)", "Net-(R10-Pad2)",
            "Net-(R11-Pad2)", "Net-(J3-In)"]
    hs = ["/PULSE", "/PULSE_B", "/PULSE_BUF", "Net-(C3-Pad1)", "/IN_P"]
    dst["net_settings"] = {"classes": [
        {"name": "Default", "clearance": 0.15, "track_width": W_SIG, "via_diameter": VIA_DIA, "via_drill": VIA_DRILL},
        {"name": "50R", "clearance": GND_ZONE_CLEARANCE, "track_width": W_RF, "via_diameter": VIA_DIA, "via_drill": VIA_DRILL},
        {"name": "HighSpeed", "clearance": 0.2, "track_width": W_SIG, "via_diameter": VIA_DIA, "via_drill": VIA_DRILL},
        {"name": "Power", "clearance": 0.15, "track_width": W_PWR, "via_diameter": VIA_DIA, "via_drill": VIA_DRILL}],
        "meta": {"version": 3}, "net_colors": None, "netclass_assignments": None,
        "netclass_patterns": ([] if os.environ.get("TINYTDR_NO_NETCLASS") else   # env: routing trial without net classes
                              [{"netclass": "50R", "pattern": n} for n in rf50]
                              + [{"netclass": "HighSpeed", "pattern": n} for n in hs]
                              + [{"netclass": "Power", "pattern": n} for n in ("/+3V3", "/VCC_DRV", "/VBUS_5V", "/VBAT")])}
    dst["meta"] = {"filename": NAME + ".kicad_pro", "version": 3}
    json.dump(dst, open(dst_path, "w", encoding="utf-8"), indent=2)


if __name__ == "__main__":
    bld = Builder()
    bld.place_all()
    bld.rf_chain()
    bld.annotate()
    # stitching via beside R15 pad 2: the F.Cu pour around R15 is an island cut off by the routed PULSE/VBUS tracks
    gx, gy = bld.pad_xy("R15", 2)
    bld.via(GND_NET, gx, gy + 1.6)
    bld.zones()
    bld.save()
    settings_files()
    print("board written:", bld.path)
    if "--route" in sys.argv:
        route(bld.path)
        audit(bld.path)
    else:
        print("dsn:", export_dsn(bld.path))
