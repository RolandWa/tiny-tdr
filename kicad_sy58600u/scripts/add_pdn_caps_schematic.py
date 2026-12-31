#!/usr/bin/env python3
"""add_pdn_caps_schematic.py - add the PDN decoupling capacitors C11..C20 to the schematic (in place).

PURPOSE
    Adds ten capacitors that come out of the SPICE supply-current study and the target-impedance
    analysis (pdn/spice/REPORT_SUPPLY_CURRENT_ZTARGET.md, v3: 2 % ripple budget, 1.2x margin, real
    110 mA U3 spike, Wi-Fi budget, battery-only operation) to tiny_tdr_sy58600u.kicad_sch, as a
    labelled block in a free area of the sheet. Each capacitor gets MPN / LCSC / TME fields and a
    description saying it follows from the simulation and the supply target impedance. Also fixes the
    stale J1 MPN (S2B-PH-SM4-TB is the SMD variant; the board uses the THT S2B-PH-K-S) and adds the
    LCSC / TME fields to J1. The PCB is NOT touched (placement is done by the user).
USAGE
    cd <repo>/kicad_sy58600u ; KiCad GUI closed (the script rewrites the schematic file);
    commit or back up the schematic first.
    python -B scripts/add_pdn_caps_schematic.py [--dry-run]
    Plain Python >= 3.8, standard library only. Exit code 0 = written (or dry-run OK), 1 = error
    (already applied, anchor missing). Idempotent: refuses to run twice (looks for reference C11).
PARAMETERS (constants below)
    see CAPS (ref, net, value, footprint, MPN, LCSC, TME, pin note), X0/Y0/DX/BLOCK layout in mm.
EXAMPLE
    python -B scripts/add_pdn_caps_schematic.py --dry-run   -> "dry-run: 10 capacitors, J1 fixed, nothing written"
    python -B scripts/add_pdn_caps_schematic.py             -> "written ..."
ALGORITHM / METHOD
    Text insertion into the KiCad 10 s-expression file (version 20260306): symbol instances are copied
    in the same format as the existing Device:C parts (lib symbol Device:C already present), each with a
    short wire stub (2 grid cells = 5.08 mm) to a local label (net name on top) and a power:GND symbol (bottom),
    as required by the readability rule (labels never directly on pins). New uuids via uuid4.
    The root sheet path uuid is read from an existing instance.
STATUS
    untested until ERC / render check (2026-12-31); changes state: rewrites the .kicad_sch.
    Source numbers: D:\\Ansys_proj\\Tiny_TDR_RF\\spice_pdn\\BOM_NEW_CAPS_SOURCING.md (jlcsearch API, 2026-12-31).
"""
import re
import sys
import uuid
from pathlib import Path

SCH = Path(__file__).resolve().parent.parent / "tiny_tdr_sy58600u.kicad_sch"  # schematic edited in place

GRID = 2.54       # mm; KiCad schematic grid (100 mil), all coordinates are multiples of it
STUB = 5.08       # mm; wire stub from pin end to label (2 cells; labels never sit on the pin end)
PIN_HALF = 3.81   # mm; Device:C pin end distance from the symbol centre (library geometry)
X0 = 111.76       # mm; x of the first capacitor (45 cells), free area x 100..260 mm, y 85..125 mm (grid scan of the sheet)
Y0 = 92.71        # mm; y of the capacitor centres (40 cells)
DX = 15.24        # mm; pitch between capacitors (6 cells), room for the reference/value text
NOTE_Y = 106.68   # mm; top of the explanation note under the block
TITLE_Y = 78.74   # mm; block title y
PWR0 = 101        # first free #PWR number for the new GND symbols (existing ones end at #PWR026)
FONT = 1.27       # mm; text height used everywhere in this sheet

SIM_NOTE = ("PDN decoupling added from the SPICE supply-current study and the supply target "
            "impedance (2 % ripple budget, 1.2x margin); see pdn/spice/REPORT_SUPPLY_CURRENT_ZTARGET.md")

# ref, net, value, footprint, MPN, LCSC, TME symbol, where
CAPS = [
    ("C11", "+3V3",    "22uF/10V",  "Capacitor_SMD:C_0805_2012Metric", "GRM21BR61A226ME51L",  "C77074",  "GRM21BR61A226ME51L",  "at U1 pin 12 (XIAO 3V3)"),
    ("C12", "VBAT",    "22uF/10V",  "Capacitor_SMD:C_0805_2012Metric", "GRM21BR61A226ME51L",  "C77074",  "GRM21BR61A226ME51L",  "at U1 pin 15 (VBAT)"),
] + [
    (f"C{n}", "VCC_DRV", "2.2uF/10V", "Capacitor_SMD:C_0201_0603Metric", "GRM033R61A225ME47D", "C319184", "GRM033R61A225ME47D",
     "on U2 pin 8 (VCC)" if n <= 16 else "on U3 pin 5 (VCC)")
    for n in range(13, 21)
]
J1_MPN_OLD = '"S2B-PH-SM4-TB"'   # stale: SMD variant, the footprint is the THT S2B-PH-K
J1_MPN_NEW = "S2B-PH-K-S(LF)(SN)"  # JST S2B-PH-K-S THT (LCSC C173752, Mouser 306-S2BPHKSLFSNPP, TME S2B-PH-K-S)


def u():
    return str(uuid.uuid4())


def prop(name, val, x, y, hide=True):
    h = "\n\t\t\t(hide yes)" if hide else ""
    return (f'\t\t(property "{name}" "{val}"\n\t\t\t(at {x:.2f} {y:.2f} 0){h}\n\t\t\t(show_name no)\n'
            f'\t\t\t(do_not_autoplace no)\n\t\t\t(effects\n\t\t\t\t(font\n\t\t\t\t\t(size {FONT} {FONT})\n'
            f'\t\t\t\t)\n\t\t\t\t(justify left)\n\t\t\t)\n\t\t)\n')


def cap(ref, val, fp, mpn, lcsc, tme, x, y, root):
    return ('\t(symbol\n\t\t(lib_id "Device:C")\n' f'\t\t(at {x:.2f} {y:.2f} 0)\n'
            '\t\t(unit 1)\n\t\t(body_style 1)\n\t\t(exclude_from_sim no)\n\t\t(in_bom yes)\n\t\t(on_board yes)\n'
            f'\t\t(in_pos_files yes)\n\t\t(dnp no)\n\t\t(uuid "{u()}")\n'
            + prop("Reference", ref, x + 2.54, y - 1.3, hide=False)
            + prop("Value", val, x + 2.54, y + 1.3, hide=False)
            + prop("Footprint", fp, x, y)
            + prop("Datasheet", "", x, y)
            + prop("Description", SIM_NOTE, x, y)
            + prop("MPN", mpn, x, y) + prop("LCSC", lcsc, x, y) + prop("TME", tme, x, y)
            + f'\t\t(pin "1"\n\t\t\t(uuid "{u()}")\n\t\t)\n\t\t(pin "2"\n\t\t\t(uuid "{u()}")\n\t\t)\n'
            f'\t\t(instances\n\t\t\t(project "tiny_tdr_sy58600u"\n\t\t\t\t(path "{root}"\n'
            f'\t\t\t\t\t(reference "{ref}")\n\t\t\t\t\t(unit 1)\n\t\t\t\t)\n\t\t\t)\n\t\t)\n\t)\n')


def wire(x1, y1, x2, y2):
    return (f'\t(wire\n\t\t(pts\n\t\t\t(xy {x1:.2f} {y1:.2f}) (xy {x2:.2f} {y2:.2f})\n\t\t)\n'
            f'\t\t(stroke\n\t\t\t(width 0)\n\t\t\t(type default)\n\t\t)\n\t\t(uuid "{u()}")\n\t)\n')


def label(name, x, y, ang, just):
    return (f'\t(label "{name}"\n\t\t(at {x:.2f} {y:.2f} {ang})\n\t\t(effects\n\t\t\t(font\n\t\t\t\t(size {FONT} {FONT})\n'
            f'\t\t\t)\n\t\t\t(justify {just})\n\t\t)\n\t\t(uuid "{u()}")\n\t)\n')


def gnd(ref, x, y, root):
    """power:GND symbol instance (pin at the symbol origin, pointing up) - same format as the existing GND symbols."""
    return ('\t(symbol\n\t\t(lib_id "power:GND")\n' f'\t\t(at {x:.2f} {y:.2f} 0)\n'
            '\t\t(unit 1)\n\t\t(body_style 1)\n\t\t(exclude_from_sim no)\n\t\t(in_bom yes)\n\t\t(on_board yes)\n'
            f'\t\t(in_pos_files yes)\n\t\t(dnp no)\n\t\t(uuid "{u()}")\n'
            + prop("Reference", ref, x + 2.54, y - 1.27)
            + prop("Value", "GND", x + 1.27, y + 3.0, hide=False)
            + prop("Footprint", "", x, y) + prop("Datasheet", "", x, y) + prop("Description", "", x, y)
            + f'\t\t(pin "1"\n\t\t\t(uuid "{u()}")\n\t\t)\n'
            f'\t\t(instances\n\t\t\t(project "tiny_tdr_sy58600u"\n\t\t\t\t(path "{root}"\n'
            f'\t\t\t\t\t(reference "{ref}")\n\t\t\t\t\t(unit 1)\n\t\t\t\t)\n\t\t\t)\n\t\t)\n\t)\n')


def text(s, x, y):
    return (f'\t(text "{s}"\n\t\t(exclude_from_sim no)\n\t\t(at {x:.3f} {y:.3f} 0)\n\t\t(effects\n\t\t\t(font\n'
            f'\t\t\t\t(size {FONT} {FONT})\n\t\t\t)\n\t\t\t(justify left top)\n\t\t)\n\t\t(uuid "{u()}")\n\t)\n')


def main():
    dry = "--dry-run" in sys.argv
    s = SCH.read_text(encoding="utf-8")
    if '(reference "C11")' in s:
        print("error: C11 already present, refusing to run twice")
        return 1
    m = re.search(r'\(path "(/[0-9a-f-]+)"\s+\(reference "C2"\)', s)
    if not m or "(sheet_instances" not in s:
        print("error: root path / anchor not found")
        return 1
    root = m.group(1)
    out = []
    out.append(text("PDN decoupling capacitors (added 2026-12-31): result of the SPICE supply-current study and the "
                    "supply target impedance (2 % ripple, 1.2x margin) - not part of the original schematic", X0 - 2.54, TITLE_Y))
    for i, (ref, net, val, fp, mpn, lcsc, tme, where) in enumerate(CAPS):
        x = X0 + i * DX
        out.append(cap(ref, val, fp, mpn, lcsc, tme, x, Y0, root))
        out.append(wire(x, Y0 - PIN_HALF, x, Y0 - PIN_HALF - STUB))
        out.append(label(net, x, Y0 - PIN_HALF - STUB, 0, "left bottom"))
        out.append(wire(x, Y0 + PIN_HALF, x, Y0 + PIN_HALF + STUB))
        out.append(gnd(f"#PWR{PWR0 + i}", x, Y0 + PIN_HALF + STUB, root))
    notes = ["C11 +3V3 and C12 VBAT near the XIAO pins; C13-C16 on U2 pin 8, C17-C20 on U3 pin 5 (VCC_DRV).",
             "Place each on its pin pad with a GND via in the capacitor ground pad (+0.1 nH loop per capacitor fails the 1.2x margin).",
             "Basis: pdn/spice/REPORT_SUPPLY_CURRENT_ZTARGET.md (v3), pdn/siwave/REPORT_PDN_RESONANCE.md.",
             "Parts: LCSC C77074 (22 uF 0805), C319184 (2.2 uF 0201 Murata, the simulated part); check TME/Mouser stock before ordering."]
    for k, line in enumerate(notes):
        out.append(text(line, X0 - 2.54, NOTE_Y + k * 2.54))
    s = s.replace("\t(sheet_instances", "".join(out) + "\t(sheet_instances", 1)
    if J1_MPN_OLD in s:
        s = s.replace(f'(property "MPN" {J1_MPN_OLD}', f'(property "MPN" "{J1_MPN_NEW}"', 1)
        i = s.index(f'(property "MPN" "{J1_MPN_NEW}"')
        j = s.index("\n\t\t(property", i + 5) if "\n\t\t(property" in s[i + 5:] else i
        extra = prop("LCSC", "C173752", 0, 0) + prop("TME", "S2B-PH-K-S", 0, 0)
        # place extra hidden fields right after the MPN property block
        end = s.index("\n\t\t)\n", i) + 5
        s = s[:end] + extra + s[end:]
    if dry:
        print("dry-run: 10 capacitors, J1 fixed, nothing written")
        return 0
    SCH.write_text(s, encoding="utf-8", newline="\n")
    print(f"written {SCH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
