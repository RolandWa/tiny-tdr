"""Run the user's EMC Auditor plugin (GitHub\\KiCAD_Custom_DRC) headless on the board and save the report.

Purpose: the plugin is an ActionPlugin that needs the pcbnew GUI; this runner loads the .kicad_pcb with KiCad's Python,
makes pcbnew.GetBoard() return it, replaces the wx report dialogs by no-ops and writes plugin.report_lines to a file.
The board is NEVER saved (the plugin draws markers on Cmts.User in memory only).
Usage (KiCad's Python, any directory):
    "C:\\Program Files\\KiCad\\10.0\\bin\\python.exe" -B scripts\\run_emc_auditor.py [board.kicad_pcb] [report.txt]
Defaults: board = ..\\tiny_tdr_sy58600u.kicad_pcb, report = ..\\emc\\emc_audit_report.txt.  Per-project rules are read from
emc_rules.project.toml next to the board (plugin _apply_project_overrides); the shared emc_rules.toml comes from PLUGIN_SRC.
Exit code: 0 = report written, 1 = plugin error.  Status: untested in the GUI, headless run verified 2026-12-31.
Constants: PLUGIN_SRC = plugin repo src directory (local clone, remote RolandWa/KiCAD_Custom_DRC).
"""
import os
import sys

PLUGIN_SRC = r"C:\Users\RWache\OneDrive - Rockwell Automation, Inc\Simulation tools\KiCad\10.0\3rdparty\plugins\com_github_RolandWa_emc_auditor"   # installed copy (has emc_rules.toml next to the code; synced by sync_to_kicad10.ps1)
HERE = os.path.dirname(os.path.abspath(__file__))
board_path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(HERE), "tiny_tdr_sy58600u.kicad_pcb")
report_path = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(HERE), "emc", "emc_audit_report.txt")

import pcbnew  # noqa: E402
board = pcbnew.LoadBoard(board_path)
pcbnew.GetBoard = lambda: board                     # the plugin asks pcbnew for the "open" board
sys.path.insert(0, PLUGIN_SRC)
# The plugin module ends with EMCAuditorPlugin().register(), which asserts without the KiCad GUI (Pgm()): neutralise both
# the base constructor and register() BEFORE importing it.
pcbnew.ActionPlugin.__init__ = lambda self, *a, **k: None
pcbnew.ActionPlugin.register = lambda self: None
import emc_auditor_plugin as m  # noqa: E402


class _NoDialog:                                    # replaces EMCReportDialog / EMCSimpleDialog (no GUI)
    def __init__(self, *a, **k):
        pass

    def Destroy(self):
        pass

    def ShowModal(self):
        return 0


m.EMCReportDialog = _NoDialog
m.EMCSimpleDialog = _NoDialog
plugin = m.EMCAuditorPlugin()
plugin.defaults()
plugin.Run()
os.makedirs(os.path.dirname(report_path), exist_ok=True)
with open(report_path, "w", encoding="utf-8") as f:
    f.write("\n".join(plugin.report_lines))
print("report:", report_path, "lines:", len(plugin.report_lines))
