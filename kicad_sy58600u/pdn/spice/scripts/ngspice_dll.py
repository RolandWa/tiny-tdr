"""ngspice_dll.py - reusable ctypes runner for KiCad's bundled ngspice shared library.

Purpose : run a SPICE netlist with real ngspice (KiCad ships ngspice.dll only; no ngspice.exe, no PySpice)
          and return result vectors as numpy arrays. STANDING RULE: use this for all SPICE runs.
Usage   : python -B ngspice_dll.py                      (self-test: RC step, expect v(out)=0.632 at 1 tau)
          from ngspice_dll import run_netlist
          vecs = run_netlist(lines, ['time','v(out)'])   # lines: list of netlist strings, '.end' added
          AC analysis: put '.ac ...' in lines, pass post=['let zm=mag(v(n1))'] and names=['frequency','zm'].
Params  : lines (list[str]); names (list[str], vector names after the run); post (list[str], optional ngspice
          commands run after 'run'); pre (list[str], commands before load, e.g. 'set ngbehavior=ps'); return_log (bool, also return ngspice message log); DLL (str, path of ngspice.dll, constant below).
Env     : Windows, KiCad 10 ngspice.dll, Python 3.12 64-bit, numpy. Netlist from schematic:
          kicad-cli sch export netlist --format spice -o x.cir <sch>
Status  : verified 2026-12-31 (self-test, and used by pdn_supply_current.py). Side effects: none (in-process, no files);
          one circuit per process (the ngspice library is not re-entrant: one netlist per python process).
"""
import ctypes
import os
import numpy as np

# Origin: KiCad 10.0 install. Unit: path. Change if KiCad is installed elsewhere.
DLL = r"C:\Program Files\KiCad\10.0\bin\ngspice.dll"
_log = []


class VecInfo(ctypes.Structure):
    """Mirror of ngspice struct vector_info (sharedspice.h)."""
    _fields_ = [("v_name", ctypes.c_char_p), ("v_type", ctypes.c_int), ("v_flags", ctypes.c_short),
                ("v_realdata", ctypes.POINTER(ctypes.c_double)), ("v_compdata", ctypes.c_void_p),
                ("v_length", ctypes.c_int)]


def run_netlist(lines, names, post=(), pre=(), return_log=False):
    """Load netlist, run the analysis in it, return {name: numpy array}. Raises if a vector is missing."""
    os.add_dll_directory(os.path.dirname(DLL))
    dll = ctypes.CDLL(DLL)
    SC = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_void_p)
    EX = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_int, ctypes.c_bool, ctypes.c_bool, ctypes.c_int, ctypes.c_void_p)
    SD = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_void_p)
    SI = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p)
    BG = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_bool, ctypes.c_int, ctypes.c_void_p)
    cbs = (SC(lambda s, i, p: (_log.append(s.decode(errors='replace')), 0)[1]), SC(lambda s, i, p: 0),
           EX(lambda a, b, c, d, e: 0), SD(lambda a, b, c, d: 0), SI(lambda a, b, c: 0), BG(lambda a, b, c: 0))
    dll.ngSpice_Init(*cbs, None)
    for c in pre:   # e.g. 'set ngbehavior=ps' for PSPICE-style vendor models (must precede the circuit load)
        dll.ngSpice_Command(c.encode())
    arr = (ctypes.c_char_p * (len(lines) + 2))(*[l.encode() for l in lines], b".end", None)
    dll.ngSpice_Circ(arr)
    dll.ngSpice_Command(b"run")
    for c in post:
        dll.ngSpice_Command(c.encode())
    dll.ngGet_Vec_Info.restype = ctypes.POINTER(VecInfo)
    out = {}
    for n in names:
        p = dll.ngGet_Vec_Info(n.encode())
        if not p:
            raise RuntimeError("vector %s missing; log tail: %s" % (n, "".join(_log[-8:])))
        out[n] = np.ctypeslib.as_array(p.contents.v_realdata, shape=(p.contents.v_length,)).copy()
    return (out, list(_log)) if return_log else out


if __name__ == "__main__":
    v = run_netlist(["rc", "V1 in 0 PULSE(0 1 0 1n 1n 1 2)", "R1 in out 1k", "C1 out 0 1u", ".tran 1u 3m"],
                    ["time", "v(out)"])
    i = int(np.searchsorted(v["time"], 1e-3))
    print("v(out)@1tau =", round(float(v["v(out)"][i]), 4), "(expect 0.632)")
