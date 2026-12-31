"""import_kicad_to_edb.py - translate the frozen KiCad IPC-2581 export of the diff-probe board into an Ansys EDB (.aedb) with the native AEDT importer.

PURPOSE  Step 1 of the EDB route for the diff-probe parasitic extraction (Q3D / HFSS windows are cut from this EDB by build_edb_windows.py). Copy of the proven
         AD8317 script D:\\Ansys_proj\\KnowledgeBase_sim_tools\\scripts\\library\\hfss\\ad8317_rf_7port_build\\scripts\\import_pcb.py with explicit paths.
USAGE    1) kicad-cli pcb export ipc2581 -o inputs\\diff-probe.xml inputs\\diff-probe.kicad_pcb        (KiCad 9.0.x, about 2 min: zone fills)
         2) python fix_kicad_xml_for_aedt.py <ABSOLUTE path of the xml>   (library copy; removes ' : ' Property texts that AEDT treats as material names; ignore its final relative_to traceback, the file is rewritten before it)
         3) python -B import_kicad_to_edb.py [--xml <xml>] [--out <aedb dir>]
PARAMETERS  --xml  sanitised IPC-2581 file (default: D:\\Ansys_proj\\diff_probe_sim\\parasitics\\inputs\\diff-probe.xml); --out target .aedb folder (default: ...\\edb\\diff-probe_full.aedb; refuses to overwrite).
OUTPUT   <out>\\edb.def; exit 0 on success, raises on failure. Takes one local AEDT 2026.1 session (non-graphical), about 1-2 min. No solve.
EXAMPLE  python -B import_kicad_to_edb.py     -> D:\\Ansys_proj\\diff_probe_sim\\parasitics\\edb\\diff-probe_full.aedb\\edb.def exists
STATUS   2026-12-23, see MANIFEST.md of the library copy for the verified status. Changes state: creates the .aedb folder only.
"""
import argparse
import os
import sys
from ansys.aedt.core import Hfss3dLayout

AEDT_VERSION = "2026.1"    # AEDT installation used (ANSYSEM_ROOT261)
ROOT = r"D:\Ansys_proj\Tiny_TDR_RF\siwave"   # Tiny TDR SIwave PDN work folder (copy of the diff-probe script, paths retargeted 2026-12-31)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--xml", default=os.path.join(ROOT, "inputs", "tiny_tdr.xml"))
    ap.add_argument("--out", default=os.path.join(ROOT, "edb", "tiny_tdr_full.aedb"))
    a = ap.parse_args()
    if os.path.exists(a.out):
        raise FileExistsError(a.out)
    app = Hfss3dLayout(version=AEDT_VERSION, non_graphical=True, new_desktop=True, close_on_exit=True)
    try:
        if not app.import_ipc2581(a.xml, output_dir=a.out):
            raise RuntimeError("Native IPC-2581 import failed")
        if not os.path.isfile(os.path.join(a.out, "edb.def")):
            raise RuntimeError("import did not persist edb.def")
        print("EDB written:", a.out)
    finally:
        app.release_desktop(close_projects=True, close_desktop=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
