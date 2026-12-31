"""inspect_edb.py - print stackup, nets and components of an EDB (read only) to check an IPC-2581 import before SIwave setup.

USAGE    python -B inspect_edb.py <aedb folder>      (Python 3.12, pyedb 0.81, AEDT 2026.1; opens the EDB read/write in memory but never calls save)
EXAMPLE  python -B inspect_edb.py D:\\Ansys_proj\\Tiny_TDR_RF\\siwave\\edb\\tiny_tdr_full.aedb   -> layer table, component list with pin nets
STATE    none (no save). Status: verified 2026-12-31.
"""
import sys
from pyedb import Edb

AEDT_VERSION = "2026.1"  # AEDT install (ANSYSEM_ROOT261)

e = Edb(sys.argv[1], edbversion=AEDT_VERSION)
try:
    for n, l in e.stackup.layers.items():
        print("LAYER", n, l.type, round(l.thickness * 1e3, 4), "mm", l.material, getattr(l, "dielectric_fill", ""))
    for m, mat in e.materials.materials.items():
        try:
            print("MAT", m, getattr(mat, "permittivity", None), getattr(mat, "dielectric_loss_tangent", None), getattr(mat, "conductivity", None))
        except Exception as ex:
            print("MAT", m, "err", ex)
    print("NETS", sorted(e.nets.netlist))
    for r, c in sorted(e.components.instances.items()):
        pins = {p: (pin.net_name if hasattr(pin, "net_name") else "?") for p, pin in c.pins.items()}
        print("COMP", r, c.part_name, c.type, c.placement_layer, pins if len(pins) <= 8 else str(len(pins)) + " pins")
    print("primitives", len(e.modeler.primitives), "vias", len(e.padstacks.instances))
finally:
    e.close()
