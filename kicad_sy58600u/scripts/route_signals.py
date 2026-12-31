"""Autoroute the remaining (non-RF) signals of the existing board with Freerouting (Specctra DSN -> SES -> import).

Purpose: R-ROUT-2/R-ROUT-10.  RF tracks/arcs are locked => exported as fixed wires; net classes give the widths/vias
(Default 0.25 mm, Power 0.4 mm, HighSpeed 0.25 mm, via 0.6/0.3).  Calls build_pcb.route() (Freerouting 2.1.0, -mt 1).
Usage (KiCad's Python, KiCad GUI closed, working dir kicad_sy58600u, commit first):
    set TINYTDR_SCRATCH=<writable dir>   (DSN/SES/DRC files)
    "C:\\Program Files\\KiCad\\10.0\\bin\\python.exe" -B scripts\\route_signals.py
Env: TINYTDR_FR_MP (max passes, default 100), TINYTDR_FR_TIMEOUT (s, default 900).  Exit 1 if Freerouting wrote no SES (board unchanged).
Changes board state: yes only when a SES was produced.  Status: see REQUIREMENTS R-ROUT-10.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_pcb as bp  # noqa: E402

if __name__ == "__main__":
    path = os.path.join(os.path.dirname(HERE), bp.NAME + ".kicad_pcb")
    bp.route(path)
    print("routed:", path)
