"""tdr_mech_params.py - shared mechanical parameters of the Tiny TDR in the Hammond 1590A (single source of truth).

PURPOSE
    One place for every dimension used by gen_cnc_dxf.py and gen_printed_parts.py, so the DXF files and the printed
    parts can never disagree.  Evidence labels: [V] verified from a source file, [?] assumption to be measured.

FRAME (CAD frame, mm)
    Origin = board centre (KiCad sheet position 150,100), x right (towards the USB-C end), y UP (= -KiCad y),
    z = 0 on the TOP copper surface (F.Cu), +z towards the casting FLOOR (closed face, = top of the device).
    The PCB hangs under the floor; the lid closes the OPEN face from below (B.Cu side) with 4 screws.

USAGE
    imported by the other scripts; ``python -B tdr_mech_params.py`` prints the derived values and the checks.
    Status: untested against the real casting (all [?] values are to be measured); changes no state.
"""

# ---------------------------------------------------------------- Hammond 1590A (source: AD8317 mech\gen_cnc_dxf.py, gen_levers.py)
BASE_H = 27.0            # casting height, floor outer face to rim [mm] [V AD8317 gen_cnc_dxf.py BASE_H]
FLOOR_T = 1.6            # floor thickness [mm] [V measured on ad8317_powermeter\mech\hammond_1590A_machined.step at (0,0): material z -18.02..-16.42 = 1.6 mm; 1.8 mm at x=-30]
WALL_T = 2.2             # end-wall thickness [mm] [V AD8317 gen_cnc_dxf.py]
BASE_HW = 19.25          # base outer half width (y) [mm] [V]
BASE_HL = 46.3           # base outer half length (x) [mm] [V: 'outer 46.3' in AD8317 gen_cnc_dxf.py]
LID_HX, LID_HY = 46.15, 19.05   # lid bounding box half sizes (flange) [mm] [V]
LID_T = 2.0              # lid plate thickness [mm] [V AD8317 gen_cnc_dxf.py 'lid plate is 2.0 mm thick']

# ---------------------------------------------------------------- PCB stack-up (JLC04161H-3313, source: REQUIREMENTS.md R-PCB)
PCB_T = 1.5842           # board thickness [mm] [V stackup]
GAP_FLOOR = 4.7          # F.Cu surface to the INNER floor face [mm]; must clear the XIAO USB-C (XIAO_TOP) + 0.5 mm [?]
XIAO_TOP = 4.2           # XIAO top above F.Cu: carrier pad 0.1 + module PCB 1.0 + USB-C 3.2 [?] (Seeed drawing not checked)

# ---------------------------------------------------------------- connectors on the F.Cu side
JACK_LEN = 8.84          # Wurth 60312102114405 length above the PCB [mm] [V ESD_current_target hfss verification.json connector_length_mm]
JACK_THREAD_D = 6.35     # SMA 1/4-36 UNS barrel [mm] [V verification.json shell_outer_radius_mm 3.175 * 2]
SMA_HOLE_D = 6.8         # clearance hole in floor and end wall [mm] = barrel + 0.45 [V as AD8317 SMA hole]
SMA_END = dict(y=-0.16, z=0.5, d=SMA_HOLE_D)   # J2 edge SMA axis: y offset from board axis, height above F.Cu [mm] [V AD8317 SMA dict]
USB_END = dict(y=-0.1, z=2.6, w=12.6, h=6.6)   # XIAO USB-C plug overmould stadium; z = centre above F.Cu (1.0 + 3.26/2 = 2.63) [?]; w/h [V AD8317 USB]
ANT_THREAD_MIN = 3.5     # minimum exposed thread for a secure antenna coupling nut [mm] [?]

# ---------------------------------------------------------------- B.Cu side items (positions = board frame, y up) [V build_pcb.py PLACE]
SW1 = (26.0, -12.0)      # wake button B3FS-1000P
LED_D1 = (9.5, -13.5)    # driver-on LED (0603)
LED_D2 = (16.0, -13.5)   # status LED (0603)
SW_ACT_BELOW_BCU = 3.1   # B3FS actuator top below the B.Cu surface [mm] [V AD8317 SW_TOP 3.1]
LED_BELOW_BCU = 0.6      # 0603 LED height [mm] [?]

# ---------------------------------------------------------------- derived
Z_FLOOR_IN = GAP_FLOOR                    # inner floor face
Z_FLOOR_OUT = GAP_FLOOR + FLOOR_T         # outer floor face
Z_RIM = GAP_FLOOR - (BASE_H - FLOOR_T)    # rim plane = lid inner face
Z_LID_OUT = Z_RIM - LID_T                 # outer lid face
Z_BCU = -PCB_T                            # B.Cu surface
JACK_PROTRUSION = JACK_LEN - Z_FLOOR_OUT  # thread above the outer floor face (negative = jack does not reach)
BATT_SPACE = Z_BCU - Z_RIM                # free height under the PCB down to the lid [mm]


def report():
    print("floor inner z = %.2f, floor outer z = %.2f, rim/lid inner z = %.2f, lid outer z = %.2f" %
          (Z_FLOOR_IN, Z_FLOOR_OUT, Z_RIM, Z_LID_OUT))
    print("free height B.Cu -> lid inner = %.2f mm (battery + B.Cu parts)" % BATT_SPACE)
    print("XIAO clearance to floor = %.2f mm (need >= 0.5)" % (GAP_FLOOR - XIAO_TOP))
    print("SMA jack protrusion above floor outer = %.2f mm (antenna needs >= %.1f)" % (JACK_PROTRUSION, ANT_THREAD_MIN))
    if JACK_PROTRUSION < ANT_THREAD_MIN:
        print("  -> SHORT by %.2f mm: use the optional inner relief pocket (gen_cnc_dxf.py) or a taller jack [?]" %
              (ANT_THREAD_MIN - JACK_PROTRUSION))


if __name__ == "__main__":
    report()
