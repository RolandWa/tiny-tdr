#!/usr/bin/env python3
"""gen_printed_parts.py - 3D-printable lid-side parts of the Tiny TDR: wake-button plunger lever and LED light pipes.

PURPOSE
    The PCB hangs under the casting floor, so the wake button SW1 and the LEDs D1/D2 on B.Cu are %.1f mm away from
    the lid (tdr_mech_params.BATT_SPACE).  A conventional pivoting lever cannot bridge that gap more simply than a
    straight rod, so the button is operated by a printed plunger ('push-rod lever', one part, no pivot) and each LED
    is brought to the lid by a printed light pipe.  Writes STL (mm) + parts_report.json (dimensions, checks).

USAGE
    cd <repo>\\kicad_sy58600u\\mech ;  python -B gen_printed_parts.py
    Needs Python 3.9+, numpy, trimesh and manifold3d (boolean union).  Outputs plunger_SW1.stl, lightpipe_x2.stl,
    parts_report.json.  Part axes lie along z of the STL; PRINT THEM LYING ON THE SIDE (rod axis along the bed,
    layer lines along the optical path / no weak layer plane across the rod); no supports for the plunger when the
    cap is oriented vertical-side-up is not guaranteed [?] -> slice with tree supports off and check in Bambu Studio.
    Example: python -B gen_printed_parts.py -> prints the report, exit code 0 when all geometry checks pass.

ALGORITHM
    Parts are unions of cylinders along z (trimesh + manifold3d).  Checks: watertight, single body, minimum feature
    (thinnest rod diameter >= 2 nozzle widths), tip-to-actuator travel (0.2 mm gap + 0.25 mm switch travel <= cap gap
    0.5 mm), and Euler buckling of the plunger rod (pinned-pinned, F_press from the switch spec).

PARAMETERS (all constants below carry unit, origin, and range)
STATUS: build verified only (geometry + checks); not printed, not fitted.  Material: PETG (project rule, AGENTS 8);
    light pipes natural/clear PETG, plunger white or black PETG; PETG fit offsets still to be printed as a test coupon [?].
    Changes state: writes files in this folder only.
"""
import json
from pathlib import Path

import numpy as np
import trimesh

import tdr_mech_params as P

OUT = Path(__file__).resolve().parent
ROD_D = 3.6              # plunger stem diameter [mm]: same as AD8317 lever post STEM_D [V]; fits the Ø4.2 lid hole with 0.3 mm/side
CAP_D, CAP_T = 8.0, 1.5  # finger cap outside the lid [mm]: Ø8 gives a comfortable press surface [?]
CAP_GAP = 0.5            # gap cap top <-> lid outer face at rest [mm]: must exceed TIP_GAP + switch travel (0.2 + 0.25) [?]
TIP_GAP = 0.2            # gap plunger tip <-> actuator at rest [mm]: avoids pre-load (tolerance stack ~0.2) [?]
SW_TRAVEL = 0.25         # B3FS operating travel [mm] [?] datasheet value from memory, check Omron B3FS
SHOULDER_D, SHOULDER_T = 6.4, 1.0   # retention shoulder inside the lid [mm] [V AD8317 lever post: SHOULDER_D 6.4, SHOULDER_T 1.0]
PIPE_D = 3.0             # light pipe diameter [mm]: fits the Ø3.2 lid hole [?]
PIPE_FLANGE_D, PIPE_FLANGE_T = 4.6, 1.0   # light pipe retention flange on the lid inner face [mm] [?]
PIPE_LED_GAP = 0.3       # gap LED top <-> pipe end [mm] [?]
NOZZLE = 0.4             # printer nozzle [mm] [V AGENTS 8: two 0.4 mm nozzles]
E_PETG = 1200.0          # PETG Young's modulus [N/mm^2] [?] typical 1.1-1.3 GPa, not from a datasheet
F_PRESS = 2.0            # button press force used for buckling [N]: B3FS operating force order 1.6 N + margin [?]
SEG = 64                 # cylinder facets (smooth round rods)


def cyl(z0, z1, d):
    """Cylinder along z from z0 to z1 (any order), diameter d [mm]."""
    lo, hi = min(z0, z1), max(z0, z1)
    c = trimesh.creation.cylinder(radius=d / 2, height=hi - lo, sections=SEG)
    c.apply_translation([0, 0, (lo + hi) / 2])
    return c


def union(parts):
    return trimesh.boolean.union(parts, engine="manifold")


def plunger():
    z_tip = P.Z_BCU - P.SW_ACT_BELOW_BCU - TIP_GAP       # tip, just below the actuator top
    z_shoulder0 = P.Z_RIM                                 # shoulder rests on the lid inner face (above it)
    z_cap1 = P.Z_LID_OUT - CAP_GAP                        # cap top face
    z_cap0 = z_cap1 - CAP_T
    parts = [cyl(z_cap0, z_tip, ROD_D),
             cyl(z_cap0, z_cap1, CAP_D),
             cyl(z_shoulder0, z_shoulder0 + SHOULDER_T, SHOULDER_D)]
    return union(parts), dict(z_tip=z_tip, z_cap0=z_cap0, z_cap1=z_cap1, rod_len=z_tip - z_cap0)


def lightpipe():
    z_top = P.Z_BCU - P.LED_BELOW_BCU - PIPE_LED_GAP      # pipe end under the LED
    z_bot = P.Z_LID_OUT                                    # flush with the outer lid face
    parts = [cyl(z_bot, z_top, PIPE_D), cyl(P.Z_RIM, P.Z_RIM + PIPE_FLANGE_T, PIPE_FLANGE_D)]
    return union(parts), dict(z_top=z_top, z_bot=z_bot, length=z_top - z_bot)


def main():
    rep, ok = {}, True
    pl, pg = plunger()
    lp, lg = lightpipe()
    # Euler buckling, pinned-pinned: Pcr = pi^2 E I / L^2, I = pi d^4 / 64  [N, mm]
    inertia = np.pi * ROD_D ** 4 / 64
    pcr = np.pi ** 2 * E_PETG * inertia / pg["rod_len"] ** 2
    checks = {
        "plunger_watertight": bool(pl.is_watertight), "pipe_watertight": bool(lp.is_watertight),
        "plunger_one_body": len(pl.split(only_watertight=False)) == 1, "pipe_one_body": len(lp.split(only_watertight=False)) == 1,
        "min_rod_d_ge_2_nozzles": min(ROD_D, PIPE_D) >= 2 * NOZZLE,
        "travel_ok(cap_gap >= tip_gap+sw_travel)": CAP_GAP >= TIP_GAP + SW_TRAVEL,
        "buckling_safety_factor_ge_10": pcr / F_PRESS >= 10,
        "plunger_hole_clear(4.2 > rod)": 4.2 > ROD_D + 0.4, "pipe_hole_clear(3.2 > pipe)": 3.2 >= PIPE_D + 0.2,
    }
    ok = all(checks.values())
    pl.export(OUT / "plunger_SW1.stl")
    lp.export(OUT / "lightpipe_x2.stl")
    rep = dict(plunger=dict(pg, volume_mm3=round(float(pl.volume), 1), mass_g_petg=round(float(pl.volume) * 1.27e-3, 2),
                            bbox_mm=[round(float(v), 2) for v in pl.extents], euler_Pcr_N=round(float(pcr), 1)),
               lightpipe=dict(lg, qty=2, volume_mm3=round(float(lp.volume), 1), bbox_mm=[round(float(v), 2) for v in lp.extents]),
               frame="z=0 on F.Cu, +z to the floor; STL z coordinates are the assembled positions",
               checks=checks, all_pass=ok)
    (OUT / "parts_report.json").write_text(json.dumps(rep, indent=2), encoding="utf-8")
    print(json.dumps(rep, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
