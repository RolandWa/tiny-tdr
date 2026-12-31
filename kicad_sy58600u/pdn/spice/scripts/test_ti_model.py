"""test_ti_model.py - try the TI SN74LVC2G14 PSPICE model (copy) in ngspice; prints log + supply current."""
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
from ngspice_dll import run_netlist
import numpy as np
mode = sys.argv[1] if len(sys.argv) > 1 else "ps"
inc = os.path.join(os.path.dirname(__file__), "..", "models", sys.argv[2] if len(sys.argv) > 2 else "SN74LVC2G14_copy.cir")
L = ["t", ".include " + os.path.abspath(inc).replace("\\", "/"), "Vdd vcc 0 3.3", "Vin a 0 PULSE(0 3.3 50n 1n 1n 100n 1)",
     "X1 y a vcc 0 SN74LVC2G14", "R5 y n1 150", "C3 n1 n2 100n", "R2 n2 vt 50", "Vvt vt 0 2.1", ".tran 20p 300n"]
v, log = run_netlist(L, ["time", "i(vdd)", "v(y)"], pre=["set ngbehavior=" + mode], return_log=True)
print("\n".join(l for l in log if "rror" in l or "arning" in l)[:1500])
i = -v["i(vdd)"]; print("n", len(i), "Imax mA", i.max() * 1e3, "Imin", i.min() * 1e3, "vy max", v["v(y)"].max())
