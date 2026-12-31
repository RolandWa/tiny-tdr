#!/usr/bin/env python3
"""gen_schematic.py - generates the KiCad schematic of the SY58600U / XIAO ESP32-C3 Tiny TDR.

PURPOSE
    Writes ``tiny_tdr_sy58600u.kicad_sch`` (KiCad 10 format) with every pin of every part
    ending in a short wire "tail" (200 mil) carrying a net label or power symbol, so labels
    never sit directly on a pin (workspace rule 9a) and the drawing stays readable.
    The design is derived from (a) the original TDR1 (SMA output, 50-ohm style output network,
    0603 parts, power LED) and (b) the XIAO ESP32-C3 sheet of wireless-esp8266-dap.

USAGE
    cd <repo>\\kicad_sy58600u
    python -B scripts\\gen_schematic.py            # writes tiny_tdr_sy58600u.kicad_sch + libs
    kicad-cli sch erc --severity-all -o erc.rpt tiny_tdr_sy58600u.kicad_sch
    Requires: Python 3.9+, KiCad 10 (stock symbol/footprint libraries under KICAD_SHARE),
    the wireless-esp8266-dap checkout (XIAO symbol/footprint source, see XIAO_LIB_DIR).
    Outputs: tiny_tdr_sy58600u.kicad_sch, tiny_tdr_sy58600u.kicad_pro, lib\\*.kicad_sym,
    lib\\*.pretty, sym-lib-table, fp-lib-table.  Overwrites those generated files only.

ALGORITHM
    1. Stock symbols are copied verbatim from the KiCad libraries (balanced-parenthesis
       extraction) and embedded in ``lib_symbols`` under their ``Library:Name`` id.
    2. Pin positions are taken from the embedded symbol text and transformed to sheet
       coordinates: rotate by theta (CCW in library space, y up) then flip y (sheet y down).
    3. For each pin a tail of TAIL_MM leaves the pin in the outward direction; the tail end
       gets a label, a power symbol (GND pointing down, +3V3 pointing up; horizontal tails get
       an L-turn for GND) or a no-connect flag.
    4. Connectivity is by net name (labels) or by direct wires for series chains.

STATUS: untested until ERC passes (see MANIFEST / README of this folder).  Changes state:
    writes files in the project folder only (no network, no instruments, no HPC).
"""
import math
import os
import re
import shutil
import sys
import uuid

# ----------------------------------------------------------------------------- constants
HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)  # ...\tiny-tdr\kicad_sy58600u
PROJECT_NAME = "tiny_tdr_sy58600u"  # file stem of the generated project
KICAD_SHARE = r"C:\Program Files\KiCad\10.0\share\kicad"  # KiCad 10.0.8 stock libraries
XIAO_LIB_DIR = (r"C:\Users\RWache\OneDrive - Rockwell Automation, Inc\Simulation tools\GitHub"
                r"\wireless-esp8266-dap\circuit_ESP32C3_Xiao\Seeed Studio XIAO Series Library")
TAIL_MM = 5.08      # pin tail length [mm] = 200 mil = 4 grid squares of 50 mil (rule 9a: 100-200 mil)
GND_TURN_MM = 2.54  # length of each segment of the L-turn used for GND on horizontal tails [mm]
FONT_MM = 1.27      # text height for labels/fields [mm] (KiCad default 50 mil)
ROOT_UUID = str(uuid.uuid4())  # root sheet uuid used in the instance paths

SYMBOL_SRC = {  # lib_id -> (kicad_sym file, symbol name inside the file)
    "Device:R": (KICAD_SHARE + r"\symbols\Device.kicad_sym", "R"),
    "Device:C": (KICAD_SHARE + r"\symbols\Device.kicad_sym", "C"),
    "Device:FerriteBead": (KICAD_SHARE + r"\symbols\Device.kicad_sym", "FerriteBead"),
    "Device:LED": (KICAD_SHARE + r"\symbols\Device.kicad_sym", "LED"),
    "Switch:SW_Push": (KICAD_SHARE + r"\symbols\Switch.kicad_sym", "SW_Push"),
    "Device:Q_PMOS": (KICAD_SHARE + r"\symbols\Device.kicad_sym", "Q_PMOS"),
    "Connector:Conn_Coaxial": (KICAD_SHARE + r"\symbols\Connector.kicad_sym", "Conn_Coaxial"),
    "Connector_Generic:Conn_01x02": (KICAD_SHARE + r"\symbols\Connector_Generic.kicad_sym", "Conn_01x02"),
    "Mechanical:MountingHole_Pad": (KICAD_SHARE + r"\symbols\Mechanical.kicad_sym", "MountingHole_Pad"),
    "power:GND": (KICAD_SHARE + r"\symbols\power.kicad_sym", "GND"),
    "power:+3V3": (KICAD_SHARE + r"\symbols\power.kicad_sym", "+3V3"),
    "power:PWR_FLAG": (KICAD_SHARE + r"\symbols\power.kicad_sym", "PWR_FLAG"),
    "Seeed_Studio_XIAO_Series:XIAO-ESP32-C3-SMD": (
        XIAO_LIB_DIR + r"\Seeed_Studio_XIAO_Series.kicad_sym", "XIAO-ESP32-C3-SMD"),
}

# Custom symbol of the driver, pin data from the Micrel SY58600U datasheet (Rev. C, Aug 2007),
# "PIN DESCRIPTION" (page 2).  (number, name, type, x, y, angle) in library coordinates (y up).
SY_PINS = [
    ("1", "IN", "input", -12.7, 7.62, 0),
    ("2", "VT", "passive", -12.7, 2.54, 0),
    ("3", "VREF-AC", "output", -12.7, -2.54, 0),
    ("4", "/IN", "input", -12.7, -7.62, 0),
    ("7", "Q", "output", 12.7, 5.08, 180),
    ("6", "/Q", "output", 12.7, -5.08, 180),
    ("8", "VCC", "power_in", 0, 12.7, 270),
    ("5", "GND", "power_in", -2.54, -12.7, 90),
    ("9", "GND", "power_in", 2.54, -12.7, 90),  # exposed pad, must be soldered to GND (datasheet p.2, p.10)
]
# Custom single-unit symbol of the SN74LVC2G14DBV (TI dual Schmitt-trigger inverter, SOT-23-6); both gates drawn in one body.
# Pin numbers/names from the TI datasheet (DBV package): 1=1A 2=GND 3=2A 4=2Y 5=VCC 6=1Y [?: verify against datasheet PDF].
G14_PINS = [
    ("1", "1A", "input", -10.16, 2.54, 0),
    ("3", "2A", "input", -10.16, -2.54, 0),
    ("6", "1Y", "output", 10.16, 2.54, 180),
    ("4", "2Y", "output", 10.16, -2.54, 180),
    ("5", "VCC", "power_in", 0, 10.16, 270),
    ("2", "GND", "power_in", 0, -10.16, 90),
]
G14_ID = "Tiny_TDR:SN74LVC2G14"
G14_FOOTPRINT = "Package_TO_SOT_SMD:SOT-23-6"  # KiCad stock SOT-23-6 (TI DBV = SOT-23-6, 0.95 mm pitch)
SY_ID = "Tiny_TDR:SY58600U"
SY_FOOTPRINT = "Package_DFN_QFN:Micrel_MLF-8-1EP_2x2mm_P0.5mm_EP0.6x1.2mm"  # KiCad stock Micrel MLF-8

FP_R_RF = "Resistor_SMD:R_0402_1005Metric"      # RF-path resistors (smaller parasitics than 0603)
FP_R = "Resistor_SMD:R_0603_1608Metric"         # slow resistors (original design used 0603)
FP_C_RF = "Capacitor_SMD:C_0402_1005Metric"     # RF-path / bypass capacitors
FP_C = "Capacitor_SMD:C_0603_1608Metric"        # bulk capacitor
FP_JST_BAT = "Connector_JST:JST_PH_S2B-PH-SM4-TB_1x02-1MP_P2.00mm_Horizontal"  # SMD side-entry LiPo socket, mounted on B.Cu (battery under the PCB)
FP_SW = "Button_Switch_SMD:SW_SPST_Omron_B3FS-100xP"  # tact switch (actuator top 3.1 mm, as AD8317 lever design), mounted on B.Cu
FP_SMA_VERT = "Connector_SMD_Wurth:J_Wurth_WR-SMA_60312102114405"  # vertical SMD jack for the monopole (stock Wurth footprint, not HFSS-optimised)
FP_SMA = "ad8317_custom:J_Wurth_60312202114307_OPT"  # HFSS-optimised 307_b0 transition (SMA_transitions\\kicad\\final), AD8317 stackup

# ----------------------------------------------------------------------------- helpers
def uid():
    return str(uuid.uuid4())


def f(v):
    """Format a coordinate: 4 decimals, no trailing zeros."""
    s = ("%.4f" % v).rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def extract_symbol(path, name):
    """Return the text of top-level symbol `name` from a .kicad_sym (balanced parentheses)."""
    s = open(path, encoding="utf-8").read()
    m = re.search(r'\n\t\(symbol "%s"\s' % re.escape(name), s)
    if not m:
        raise SystemExit("symbol %s not found in %s" % (name, path))
    i = m.start() + 1
    depth, j, instr = 0, i, False
    while True:
        c = s[j]
        if c == '"' and s[j - 1] != "\\":
            instr = not instr
        elif not instr:
            if c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
                if depth == 0:
                    return s[i:j + 1]
        j += 1


def parse_pins(sym_text):
    """Return {number: dict(name, x, y, angle)} from symbol text (library coordinates)."""
    pins = {}
    pat = re.compile(r'\(pin\s+\w+\s+\w+\s*\(at\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\)'
                     r'.*?\(name\s+"([^"]*)".*?\(number\s+"([^"]*)"', re.S)
    for m in pat.finditer(sym_text):
        x, y, a, name, num = m.groups()
        pins[num] = dict(name=name, x=float(x), y=float(y), angle=float(a))
    return pins


def g14_symbol_text():
    """Build the custom SN74LVC2G14 symbol (library id Tiny_TDR:SN74LVC2G14): box with two inverters in series."""
    out = ['\t(symbol "SN74LVC2G14"', '\t\t(pin_names (offset 1.016))',
           '\t\t(exclude_from_sim no) (in_bom yes) (on_board yes)']
    for k, v, hide, y in (("Reference", "U", False, 9.5), ("Value", "SN74LVC2G14DBV", False, -9.5),
                          ("Footprint", G14_FOOTPRINT, True, 0), ("Datasheet", "https://www.ti.com/product/SN74LVC2G14", True, 0),
                          ("Description", "Dual Schmitt-trigger inverter, 1.65-5.5 V, SOT-23-6", True, 0)):
        out.append('\t\t(property "%s" "%s" (at 0 %s 0) (effects (font (size 1.27 1.27))%s))' % (k, v, f(y), " (hide yes)" if hide else ""))
    out.append('\t\t(symbol "SN74LVC2G14_0_1"')
    out.append('\t\t\t(rectangle (start -7.62 7.62) (end 7.62 -7.62) (stroke (width 0.254) (type default)) (fill (type background)))')
    out.append('\t\t)')
    out.append('\t\t(symbol "SN74LVC2G14_1_1"')
    for num, name, typ, x, y, a in G14_PINS:
        out.append('\t\t\t(pin %s line (at %s %s %d) (length 2.54) (name "%s" (effects (font (size 1.27 1.27)))) '
                   '(number "%s" (effects (font (size 1.27 1.27)))))' % (typ, f(x), f(y), a, name, num))
    out.append('\t\t)')
    out.append('\t)')
    return "\n".join(out)


def sy_symbol_text():
    """Build the custom SY58600U symbol (library id Tiny_TDR:SY58600U)."""
    out = ['\t(symbol "SY58600U"',
           '\t\t(pin_names (offset 1.016))',
           '\t\t(exclude_from_sim no) (in_bom yes) (on_board yes)']
    props = [("Reference", "U", 0, 15.24, False), ("Value", "SY58600U", 0, -15.24, False),
             ("Footprint", SY_FOOTPRINT, 0, 0, True),
             ("Datasheet", "https://www.microchip.com (Micrel SY58600U, Rev. C)", 0, 0, True),
             ("Description", "Ultra-precision differential CML line driver/receiver, 3.3V, tr/tf 20-60ps (20-80%)", 0, 0, True)]
    for k, v, x, y, hide in props:
        out.append('\t\t(property "%s" "%s" (at %s %s 0) (effects (font (size 1.27 1.27))%s))'
                   % (k, v, f(x), f(y), " (hide yes)" if hide else ""))
    out.append('\t\t(symbol "SY58600U_0_1"')
    out.append('\t\t\t(rectangle (start -10.16 10.16) (end 10.16 -10.16) (stroke (width 0.254) (type default)) (fill (type background)))')
    out.append('\t\t)')
    out.append('\t\t(symbol "SY58600U_1_1"')
    for num, name, typ, x, y, a in SY_PINS:
        out.append('\t\t\t(pin %s line (at %s %s %d) (length 2.54) (name "%s" (effects (font (size 1.27 1.27)))) '
                   '(number "%s" (effects (font (size 1.27 1.27)))))' % (typ, f(x), f(y), a, name, num))
    out.append('\t\t)')
    out.append('\t)')
    return "\n".join(out)


class Sheet:
    def __init__(self):
        self.libs = {}        # lib_id -> embedded text
        self.pins = {}        # lib_id -> parsed pins
        self.body = []        # schematic items
        self.pwr_n = 0
        self.refs = {}
        self.notes = []

    # -- symbol library
    def need(self, lib_id):
        if lib_id in self.libs:
            return
        if lib_id == SY_ID:
            txt = sy_symbol_text()
        elif lib_id == G14_ID:
            txt = g14_symbol_text()
        else:
            path, name = SYMBOL_SRC[lib_id]
            txt = extract_symbol(path, name)
        txt = re.sub(r'^\(symbol "[^"]+"', '(symbol "%s"' % lib_id, txt.strip(), count=1)
        if lib_id == "Device:Q_PMOS":  # stock pin numbers are letters; SOT-23 DMG2305UX pads are 1=G 2=S 3=D
            for letter, num in (("G", "1"), ("S", "2"), ("D", "3")):
                txt = txt.replace('(number "%s"' % letter, '(number "%s"' % num)
        self.pins[lib_id] = parse_pins(txt)
        self.libs[lib_id] = "\t" + txt.replace("\n", "\n\t")

    # -- geometry
    def pin_xy(self, lib_id, num, x, y, rot):
        p = self.pins[lib_id][num]
        t = math.radians(rot)
        rx = p["x"] * math.cos(t) - p["y"] * math.sin(t)
        ry = p["x"] * math.sin(t) + p["y"] * math.cos(t)
        a = p["angle"] + rot
        ox, oy = -math.cos(math.radians(a)), -math.sin(math.radians(a))  # outward (library, y up)
        return (round(x + rx, 4), round(y - ry, 4)), (round(ox), -round(oy))  # sheet y down

    # -- primitives
    def wire(self, a, b):
        self.body.append('\t(wire (pts (xy %s %s) (xy %s %s)) (stroke (width 0) (type default)) (uuid "%s"))'
                         % (f(a[0]), f(a[1]), f(b[0]), f(b[1]), uid()))

    def junction(self, p):
        self.body.append('\t(junction (at %s %s) (diameter 0) (color 0 0 0 0) (uuid "%s"))' % (f(p[0]), f(p[1]), uid()))

    def nc(self, p):
        self.body.append('\t(no_connect (at %s %s) (uuid "%s"))' % (f(p[0]), f(p[1]), uid()))

    def label(self, name, p, direction):
        ang = {(1, 0): 0, (0, -1): 90, (-1, 0): 180, (0, 1): 270}[direction]
        just = "left bottom" if ang in (0, 90) else "right bottom"
        self.body.append('\t(label "%s" (at %s %s %d) (effects (font (size %s %s)) (justify %s)) (uuid "%s"))'
                         % (name, f(p[0]), f(p[1]), ang, f(FONT_MM), f(FONT_MM), just, uid()))

    def text(self, s, x, y, size=1.27, bold=False):
        self.body.append('\t(text "%s" (exclude_from_sim no) (at %s %s 0) (effects (font (size %s %s)%s) (justify left top)) (uuid "%s"))'
                         % (s.replace('"', "'").replace("\n", "\\n"), f(x), f(y), f(size), f(size),
                            " bold" if bold else "", uid()))

    def power(self, lib_id, value, p, rot=0):
        """Place a power symbol whose pin is at p; rot=180 draws GND bars above the pin."""
        self.need(lib_id)
        self.pwr_n += 1
        ref = "#PWR%03d" % self.pwr_n
        dy = 3.0 if rot == 0 else -3.0
        self._instance(lib_id, ref, value, p[0], p[1], rot, None, [], hide_ref=True, hide_val=False,
                       val_at=(p[0] + 1.27, p[1] + dy))
        return ref

    def _instance(self, lib_id, ref, value, x, y, rot, fp, extra, hide_ref=False, hide_val=False,
                  ref_at=None, val_at=None, justify="left"):
        npins = self.pins[lib_id]
        ra = ref_at or (x + 2.54, y - 1.27)
        va = val_at or (x + 2.54, y + 1.27)
        fa = 0 if rot in (0, 180) else (360 - rot) % 360  # keeps field text horizontal/upright (empirical, KiCad 10.0.8)
        eff = lambda h, j: '(effects (font (size %s %s))%s%s)' % (
            f(FONT_MM), f(FONT_MM), (" (justify %s)" % j) if j else "", " (hide yes)" if h else "")
        lines = ['\t(symbol (lib_id "%s") (at %s %s %d) (unit 1)' % (lib_id, f(x), f(y), rot),
                 '\t\t(exclude_from_sim no) (in_bom yes) (on_board yes) (dnp no) (uuid "%s")' % uid(),
                 '\t\t(property "Reference" "%s" (at %s %s %d) %s)' % (ref, f(ra[0]), f(ra[1]), fa, eff(hide_ref, justify)),
                 '\t\t(property "Value" "%s" (at %s %s %d) %s)' % (value, f(va[0]), f(va[1]), fa, eff(hide_val, justify)),
                 '\t\t(property "Footprint" "%s" (at %s %s 0) %s)' % (fp or "", f(x), f(y), eff(True, None)),
                 '\t\t(property "Datasheet" "" (at %s %s 0) %s)' % (f(x), f(y), eff(True, None))]
        for k, v in extra:
            lines.append('\t\t(property "%s" "%s" (at %s %s 0) %s)' % (k, v, f(x), f(y), eff(True, None)))
        for num in sorted(npins, key=lambda s: (len(s), s)):
            lines.append('\t\t(pin "%s" (uuid "%s"))' % (num, uid()))
        lines.append('\t\t(instances (project "%s" (path "/%s" (reference "%s") (unit 1))))' % (PROJECT_NAME, ROOT_UUID, ref))
        lines.append('\t)')
        self.body.append("\n".join(lines))

    # -- component with automatic tails
    def comp(self, lib_id, ref, value, fp, x, y, rot=0, nets=None, extra=None, ref_at=None, val_at=None,
             justify="left", hide_val=False):
        """nets: {pin number or name: net | None (no-connect) | '-' (no tail) | '(tail)' (stub only)}"""
        self.need(lib_id)
        if ref in self.refs:
            raise SystemExit("duplicate reference " + ref)
        self.refs[ref] = (value, fp)
        self._instance(lib_id, ref, value, x, y, rot, fp, extra or [], ref_at=ref_at, val_at=val_at,
                       justify=justify, hide_val=hide_val)
        by_name = {}
        for n, p in self.pins[lib_id].items():
            by_name.setdefault(p["name"], []).append(n)
        pos = {}
        seen = set()
        for key, net in (nets or {}).items():
            nums = [key] if key in self.pins[lib_id] else by_name[key]
            for num in nums:
                seen.add(num)
                p0, out = self.pin_xy(lib_id, num, x, y, rot)
                pos[num] = p0
                self.tail(p0, out, net)
        missing = set(self.pins[lib_id]) - seen
        if missing:
            raise SystemExit("%s: pins without net assignment: %s" % (ref, sorted(missing)))
        return pos

    def tail(self, p0, out, net):
        """Draw the tail wire and its end item.  net: str | None | '-' | '(tail)' | ('GND', 'up')."""
        turn = None
        if isinstance(net, tuple):
            net, turn = net
        if net == "-":
            return
        if net is None:
            self.nc(p0)
            return
        p1 = (round(p0[0] + out[0] * TAIL_MM, 4), round(p0[1] + out[1] * TAIL_MM, 4))
        self.wire(p0, p1)
        if net == "(tail)":
            return
        if net == "GND":
            if out == (0, 1):                      # pin points down: symbol directly below the tail
                self.power("power:GND", "GND", p1)
            elif out == (0, -1):                   # pin points up: inverted symbol (bars above)
                self.power("power:GND", "GND", p1, rot=180)
            else:                                  # horizontal tail: L-turn, symbol down (or up if turn == 'up')
                p2 = (round(p1[0] + out[0] * GND_TURN_MM, 4), p1[1])
                self.wire(p1, p2)
                if turn == "up":
                    p3 = (p2[0], round(p2[1] - GND_TURN_MM, 4))
                    self.wire(p2, p3)
                    self.power("power:GND", "GND", p3, rot=180)
                else:
                    p3 = (p2[0], round(p2[1] + 2 * GND_TURN_MM, 4))
                    self.wire(p2, p3)
                    self.power("power:GND", "GND", p3)
        else:
            self.label(net, p1, out)

    def render(self, title):
        libs = "\n".join(self.libs[k] for k in sorted(self.libs))
        return ('(kicad_sch\n\t(version 20250114)\n\t(generator "gen_schematic.py")\n\t(generator_version "1.0")\n'
                '\t(uuid "%s")\n\t(paper "A3")\n'
                '\t(title_block (title "%s") (date "2026-12-31") (rev "A") (company "tiny-tdr, branch feature/sy58600u-xiao-usb-tdr")\n'
                '\t\t(comment 1 "Derived from TDR1 (tiny-tdr) and the XIAO ESP32-C3 sheet of wireless-esp8266-dap")\n'
                '\t\t(comment 2 "SY58600U data: Micrel datasheet Rev.C 08/2007 (C:\\\\Users\\\\RWache\\\\Downloads\\\\sy58600u.pdf)"))\n'
                '\t(lib_symbols\n%s\n\t)\n%s\n\t(sheet_instances (path "/" (page "1")))\n\t(embedded_fonts no)\n)\n'
                % (ROOT_UUID, title, libs, "\n".join(self.body)))


# ----------------------------------------------------------------------------- design
def build():
    s = Sheet()
    s.need(SY_ID)
    s.need(G14_ID)
    NC = None

    # ---- U1: XIAO ESP32-C3 (controller, USB, LiPo charger)
    s.comp("Seeed_Studio_XIAO_Series:XIAO-ESP32-C3-SMD", "U1", "XIAO-ESP32-C3",
           "Seeed_Studio_XIAO_Series:XIAO-ESP32C3-SMD", 88.9, 127, 0,
           ref_at=(80, 96), val_at=(80, 93), nets={
               "1": "BTN_WAKE",              # D0/GPIO2 = wake button (RTC GPIO, wake on LOW); strapping pin -> external pull-up keeps it high at boot
               "2": "VBAT_SENSE",            # D1/GPIO3 = ADC1_CH3, battery divider
               "3": "VBUS_SENSE",            # D2/GPIO4 = USB present sense (RTC GPIO, wake on HIGH)
               "4": "DRV_EN_N",              # D3/GPIO5 = driver supply switch, active low
               "5": "PULSE",                 # D4/GPIO6 = pulse / trigger output (RMT/GPIO)
               "6": "LED_STATUS",            # D5/GPIO7 = status LED (active high)
               "7": NC,                      # D6 spare (UART TX)
               "8": NC, "9": NC, "10": NC, "11": NC,  # D7..D10 spare
               "12": "+3V3",                 # onboard 3.3 V regulator output
               "13": ("GND", "up"), "16": "GND", "20": "GND",
               "14": "VBUS_5V",              # 5V pin = USB VBUS (sensed through R14/R15 only)
               "15": "VBAT",                 # LiPo + (XIAO charger, 100 mA default)
               "17": NC, "18": NC, "19": NC, "21": NC, "22": NC,
           })

    # ---- battery connector and divider (D1 sense)
    s.comp("Connector_Generic:Conn_01x02", "J1", "LiPo (JST PH 2-pin)",
           FP_JST_BAT, 66.04, 215.9, 0,
           nets={"1": "VBAT", "2": "GND"}, ref_at=(60, 210), val_at=(60, 222), extra=[("MPN", "S2B-PH-SM4-TB")])
    s.comp("Device:R", "R1", "470k", FP_R, 111.76, 209.55, 0, nets={"1": "VBAT", "2": "-"},
           ref_at=(114.3, 208.3), val_at=(114.3, 210.8))
    s.comp("Device:R", "R2", "470k", FP_R, 111.76, 217.17, 0, nets={"1": "-", "2": "GND"},
           ref_at=(114.3, 215.9), val_at=(114.3, 218.4))
    s.comp("Device:C", "C1", "100nF", FP_C_RF, 124.46, 217.17, 0, nets={"1": "-", "2": "GND"},
           ref_at=(127, 215.9), val_at=(127, 218.4))
    s.wire((111.76, 213.36), (124.46, 213.36))
    s.junction((111.76, 213.36))
    s.label("VBAT_SENSE", (116.84, 213.36), (1, 0))
    s.text("Battery sense: VBAT/2 -> ADC1 (D1); about 4.5 uA drain at 4.2 V (470k/470k, 100 nF holds the ADC sample)", 40, 236, 1.27)
    # ---- USB-present sense (VBUS -> D2) : 100k/150k = 0.6 * 5 V = 3.0 V < 3.3 V, wake on HIGH
    s.comp("Device:R", "R14", "100k", FP_R, 160.02, 209.55, 0, nets={"1": "VBUS_5V", "2": "-"},
           ref_at=(162.6, 208.3), val_at=(162.6, 210.8))
    s.comp("Device:R", "R15", "150k", FP_R, 160.02, 217.17, 0, nets={"1": "-", "2": "GND"},
           ref_at=(162.6, 215.9), val_at=(162.6, 218.4))
    s.wire((160.02, 213.36), (165.1, 213.36))
    s.junction((160.02, 213.36))
    s.label("VBUS_SENSE", (165.1, 213.36), (1, 0))
    s.text("USB sense: 5 V * 150k/250k = 3.0 V -> D2 (wake on HIGH, only when VBUS is present at sleep entry)", 120, 236, 1.27)
    # ---- wake button (on B.Cu, lid side, pressed through the printed lever) and status LED
    s.comp("Switch:SW_Push", "SW1", "WAKE", FP_SW, 50.8, 60.96, 0, nets={"1": "BTN_WAKE", "2": "GND"},
           ref_at=(46, 52), val_at=(46, 55), extra=[("MPN", "B3FS-1000P")])
    s.comp("Device:R", "R13", "100k", FP_R, 76.2, 60.96, 0, nets={"1": "+3V3", "2": "BTN_WAKE"},
           ref_at=(78.7, 59.7), val_at=(78.7, 62.2))
    s.comp("Device:C", "C8", "100nF", FP_C_RF, 91.44, 60.96, 0, nets={"1": "BTN_WAKE", "2": "GND"},
           ref_at=(94, 59.7), val_at=(94, 62.2))
    s.comp("Device:R", "R16", "1k", FP_R, 243.84, 92.71, 0, nets={"1": "LED_STATUS", "2": "-"},
           ref_at=(246.4, 91.4), val_at=(246.4, 94))
    s.comp("Device:LED", "D2", "LED status (green)", "LED_SMD:LED_0603_1608Metric", 243.84, 100.33, 90,
           nets={"1": "GND", "2": "-"}, ref_at=(246.4, 99), val_at=(246.4, 101.6))
    s.comp("Device:C", "C9", "10uF", FP_C, 205.74, 60.96, 0, nets={"1": "+3V3", "2": "GND"},
           ref_at=(208.3, 59.7), val_at=(208.3, 62.2))

    # ---- driver supply switch (P-MOSFET high-side, active low) + ferrite + bulk
    s.comp("Device:Q_PMOS", "Q1", "DMG2305UX", "Package_TO_SOT_SMD:SOT-23", 175.26, 66.04, 180,
           nets={"G": "DRV_EN_N", "S": "+3V3", "D": "-"}, ref_at=(153, 64.8), val_at=(153, 67.3),
           extra=[("MPN", "DMG2305UX-7")])
    s.comp("Device:R", "R3", "100k", FP_R, 215.9, 62.23, 0, nets={"1": "+3V3", "2": "DRV_EN_N"},
           ref_at=(218.4, 61), val_at=(218.4, 63.5))
    s.wire((172.72, 71.12), (172.72, 76.2))
    s.wire((172.72, 76.2), (184.15, 76.2))
    s.comp("Device:FerriteBead", "FB1", "BLM18 (600R@100MHz)", "Inductor_SMD:L_0603_1608Metric", 187.96, 76.2, 90,
           nets={"1": "-", "2": "VCC_DRV"}, ref_at=(187.96, 72.4), val_at=(187.96, 80),
           extra=[("MPN", "BLM18AG601SN1D")])
    s.comp("Device:C", "C2", "10uF", FP_C, 205.74, 101.6, 0, nets={"1": "VCC_DRV", "2": "GND"},
           ref_at=(208.3, 100.3), val_at=(208.3, 102.9))
    # power LED (kept from TDR1): driver-on indicator
    s.comp("Device:R", "R4", "1k", FP_R, 228.6, 92.71, 0, nets={"1": "VCC_DRV", "2": "-"},
           ref_at=(231.1, 91.4), val_at=(231.1, 94))
    s.comp("Device:LED", "D1", "VLMTG1300-GS08", "LED_SMD:LED_0603_1608Metric", 228.6, 100.33, 90,
           nets={"1": "GND", "2": "-"}, ref_at=(231.1, 99), val_at=(231.1, 101.6),
           extra=[("MPN", "VLMTG1300-GS08")])
    s.text("SY58600U supply +3.3 V +-10 % (datasheet p.3): Icc 45 typ / 65 max mA; XIAO 3V3 rail via Q1", 150, 40)

    # ---- U2: SY58600U driver
    s.comp(SY_ID, "U2", "SY58600U", SY_FOOTPRINT, 256.54, 127, 0, extra=[("MPN", "SY58600UMGTR")],
           ref_at=(272, 143), val_at=(272, 146.5), nets={
               "1": "IN_P", "2": "VT_REF", "3": "VT_REF", "4": "IN_N",
               "7": "Q_OUT", "6": "(tail)", "8": "VCC_DRV", "5": "GND", "9": "GND"})
    # ---- U3: SN74LVC2G14DBV Schmitt buffer between XIAO and driver (two inverters in series = non-inverting, sharpens the edge);
    # supplied from VCC_DRV exactly like U2 (same switched/ferrite-filtered +3.3 V, so it is off when the driver is off)
    s.comp(G14_ID, "U3", "SN74LVC2G14DBV", G14_FOOTPRINT, 139.7, 134.62, 0, extra=[("MPN", "SN74LVC2G14DBVR")],
           ref_at=(130, 125), val_at=(130, 146), nets={
               "1": "PULSE", "6": "PULSE_B", "3": "PULSE_B", "4": "PULSE_BUF", "5": "VCC_DRV", "2": "GND"})
    s.comp("Device:C", "C10", "100nF", FP_C_RF, 160.02, 149.86, 0, nets={"1": "VCC_DRV", "2": "GND"},
           ref_at=(162.5, 148.7), val_at=(162.5, 151.3))  # decoupling at U3 VCC (same value as C6)
    s.text("U3 SN74LVC2G14DBV: Schmitt buffer (2 inverters in series) re-times the XIAO edge; Vcc = VCC_DRV like U2 (C10 100n at pin 5)", 120, 160, 1.27)
    # input network: PULSE_BUF -> 150R -> 100nF -> IN ; /IN AC-grounded ; VT tied to VREF-AC (AC-coupled CML, Fig.3b)
    s.comp("Device:R", "R5", "150", FP_R_RF, 205.74, 119.38, 90, nets={"1": "PULSE_BUF", "2": "-"},
           ref_at=(205.74, 115.5), val_at=(205.74, 123))
    s.comp("Device:C", "C3", "100nF", FP_C_RF, 226.06, 119.38, 90, nets={"1": "-", "2": "-"},
           ref_at=(226.06, 115.5), val_at=(226.06, 123))
    s.wire((209.55, 119.38), (222.25, 119.38))
    s.wire((229.87, 119.38), (243.84, 119.38))
    s.comp("Device:C", "C4", "100nF", FP_C_RF, 226.06, 134.62, 90, nets={"1": "GND", "2": "-"},
           ref_at=(226.06, 130.8), val_at=(226.06, 138.4))
    s.wire((229.87, 134.62), (243.84, 134.62))
    s.comp("Device:C", "C5", "10nF", FP_C_RF, 212.09, 148.59, 0, nets={"1": "VT_REF", "2": "VCC_DRV"},
           ref_at=(214.6, 147.3), val_at=(214.6, 149.9))
    # decoupling at the VCC pin: 0.1 uF || 0.01 uF (datasheet p.2, pin 8)
    s.comp("Device:C", "C6", "100nF", FP_C_RF, 266.7, 100.33, 0, nets={"1": "VCC_DRV", "2": "GND"},
           ref_at=(269.2, 99), val_at=(269.2, 101.6))
    s.comp("Device:C", "C7", "10nF", FP_C_RF, 276.86, 100.33, 0, nets={"1": "VCC_DRV", "2": "GND"},
           ref_at=(279.4, 99), val_at=(279.4, 101.6))
    # balancing load on /Q (50 ohm to GND, same as the Q load seen through the splitter)
    s.comp("Device:R", "R6", "49.9", FP_R_RF, 278.13, 132.08, 90, nets={"1": "-", "2": "GND"},
           ref_at=(278.13, 128.3), val_at=(278.13, 135.8))

    # ---- passive resistive splitter (star, 3 x Z0/3 = 16.67 ohm -> E96 16.9 ohm)
    s.comp("Device:R", "R7", "16.9", FP_R_RF, 312.42, 96.52, 90, nets={"1": "Q_OUT", "2": "SPL_N"},
           ref_at=(312.42, 92.7), val_at=(312.42, 100.3))
    for row, (y, rs, rb, jn, jref) in enumerate([(116.84, "R8", "R9", "J2", "OUT1: 50R terminated"),
                                                 (157.48, "R10", "R11", "J3", "OUT2: monopole (vertical SMA, antenna through the lid)")]):
        s.comp("Device:R", rs, "16.9", FP_R_RF, 330.2, y, 90, nets={"1": "SPL_N", "2": "-"},
               ref_at=(330.2, y - 3.8), val_at=(330.2, y + 3.8))
        s.comp("Device:R", rb, "0R", FP_R_RF, 345.44, y, 90, nets={"1": "-", "2": "-"},
               ref_at=(345.44, y - 3.8), val_at=(345.44, y + 3.8))
        s.wire((334.01, y), (341.63, y))
        s.wire((349.25, y), (365.76, y))
        pos = s.comp("Connector:Conn_Coaxial", jn, "60312202114307" if jn == "J2" else "60312102114405",
                     FP_SMA if jn == "J2" else FP_SMA_VERT, 370.84, y, 0,
                     nets={"1": "-", "2": "GND"}, ref_at=(373, y - 7.5), val_at=(373, y - 5),
                     extra=[("MPN", "60312202114307" if jn == "J2" else "60312102114405")])
        s.text(jref, 322, y + 12, 1.27, bold=True)
    s.comp("Device:R", "R12", "49.9", FP_R_RF, 355.6, 120.65, 0, nets={"1": "-", "2": "GND"},
           ref_at=(358, 121.9), val_at=(358, 124.4))
    s.junction((355.6, 116.84))  # R12 pin 1 lands on the OUT1 wire (T junction)

    # ---- power flags (nets driven only by passive pins)
    for i, net in enumerate(("GND", "+3V3", "VCC_DRV", "VBAT", "VBUS_5V")):
        x, y = round(40.64 + 22.86 * i, 2), 262.89
        s.need("power:PWR_FLAG")
        s.pwr_n += 1
        s._instance("power:PWR_FLAG", "#FLG%02d" % (i + 1), "PWR_FLAG", x, y, 0, None, [], hide_ref=True,
                    val_at=(x + 1.27, y - 3.5))
        s.wire((x, y), (x + 5.08, y))
        if net == "GND":
            s.power("power:GND", "GND", (x + 5.08, y))
        else:
            s.label(net, (x + 5.08, y), (1, 0))

    # ---- notes
    s.text("TINY TDR - SY58600U (Micrel) pulse driver, XIAO ESP32-C3 control/USB/charger, two SMA outputs", 20, 20, 2.5, bold=True)
    notes = [
        "NOTES (evidence: [V] datasheet, [?] to verify):",
        "1. SY58600U: 3.3 V, CML out 400 mV/side, 50 ohm source, tr/tf 20-80 % = 20/40/60 ps min/typ/max [V datasheet p.4].",
        "   The goal 20 GHz needs ~17 ps 10-90 %: NOT guaranteed by this driver (40 ps typ 20-80 % ~ 57 ps 10-90 % ~ 6 GHz) [?].",
        "2. XIAO GPIO edge is slow (ns): the limiting stage output edge may inherit input slew -> check on the bench; cascade option [?].",
        "3. Input is AC-coupled single-ended: R5 150R sets ~0.8 Vpp at IN (GPIO current limit); /IN AC-grounded; VT = VREF-AC (datasheet Fig.3b).",
        "4. Q is split by a 3 x 16.9 ohm star (6 dB loss/arm); /Q terminated by R6. Outputs are DC-coupled (R9/R11 = 0R); fit a DC block",
        "   in R9/R11 if the scope input must not see the Q DC level (about VCC/2).",
        "5. OUT1 (J2) has R12 49.9 ohm fitted; OUT2 (J3) feeds the monopole. Metal enclosure (Hammond 1590A) = counterpoise, bonded to GND through the SMA bodies (as on AD8317).",
        "6. USB-C (control, power, charging) is the XIAO connector; commands over USB-CDC. Pin map: D0 BTN_WAKE=GPIO2, D1 VBAT_SENSE=GPIO3, D2 VBUS_SENSE=GPIO4,",
        "   D3 DRV_EN_N=GPIO5, D4 PULSE=GPIO6, D5 LED_STATUS=GPIO7 (deep-sleep wake pins are RTC GPIO 0-5 only).",
        "7. Mechanics: PCB hangs under the casting floor (F.Cu up), battery J1 + wake button SW1 + LEDs on B.Cu facing the 4-screw lid; button pressed by a printed lever.",
    ]
    for i, n in enumerate(notes):
        s.text(n, 20, 172 + i * 4.2, 1.27)
    return s


def write_libs():
    """Copy XIAO footprint/symbol into the project and write the lib tables."""
    pretty = os.path.join(PROJ, "lib", "Seeed_Studio_XIAO_Series.pretty")
    os.makedirs(pretty, exist_ok=True)
    shutil.copy(os.path.join(XIAO_LIB_DIR, "XIAO-ESP32C3-SMD.kicad_mod"), pretty)
    shutil.copy(os.path.join(XIAO_LIB_DIR, "Seeed_Studio_XIAO_Series.kicad_sym"),
                os.path.join(PROJ, "lib", "Seeed_Studio_XIAO_Series.kicad_sym"))
    with open(os.path.join(PROJ, "lib", "Tiny_TDR.kicad_sym"), "w", encoding="utf-8") as fh:
        fh.write('(kicad_symbol_lib (version 20241209) (generator "gen_schematic.py")\n%s\n)\n'
                 % (sy_symbol_text() + "\n" + g14_symbol_text()))
    with open(os.path.join(PROJ, "sym-lib-table"), "w", encoding="utf-8") as fh:
        fh.write('(sym_lib_table\n  (version 7)\n'
                 '  (lib (name "Seeed_Studio_XIAO_Series")(type "KiCad")(uri "${KIPRJMOD}/lib/Seeed_Studio_XIAO_Series.kicad_sym")(options "")(descr ""))\n'
                 '  (lib (name "Tiny_TDR")(type "KiCad")(uri "${KIPRJMOD}/lib/Tiny_TDR.kicad_sym")(options "")(descr ""))\n)\n')
    with open(os.path.join(PROJ, "fp-lib-table"), "w", encoding="utf-8") as fh:
        fh.write('(fp_lib_table\n  (version 7)\n'
                 '  (lib (name "Seeed_Studio_XIAO_Series")(type "KiCad")(uri "${KIPRJMOD}/lib/Seeed_Studio_XIAO_Series.pretty")(options "")(descr ""))\n'
                 '  (lib (name "Connector_SMD_Wurth")(type "KiCad")(uri "${KIPRJMOD}/lib/Connector_SMD_Wurth.pretty")(options "")(descr "Wurth WR-SMA footprints (from ad8317_powermeter)"))\n'
                 '  (lib (name "ad8317_custom")(type "KiCad")(uri "${KIPRJMOD}/lib/ad8317_custom.pretty")(options "")(descr "AD8317 project: HFSS-optimised Wurth 60312202114307 transition 307_b0 + Hammond 1590A outline"))\n)\n')
    with open(os.path.join(PROJ, PROJECT_NAME + ".kicad_pro"), "w", encoding="utf-8") as fh:
        fh.write('{\n  "meta": {"filename": "%s.kicad_pro", "version": 3}\n}\n' % PROJECT_NAME)


if __name__ == "__main__":
    sheet = build()
    write_libs()
    out = os.path.join(PROJ, PROJECT_NAME + ".kicad_sch")
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(sheet.render("Tiny TDR - SY58600U + XIAO ESP32-C3"))
    print("wrote", out, "parts:", len(sheet.refs))
