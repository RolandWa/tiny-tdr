# NOTE: v10 capacitor-placement re-check was NOT run (stopped by user decision, 2026-12-31)

Decision: capacitors C11..C20 are added to the schematic; the user places them on the PCB; the SIwave re-check follows on the user's board. No v10 EDB was built and no new SIwave solve was started. v9 and earlier files are untouched.

## Prepared
* `D:\Ansys_proj\Tiny_TDR_RF\siwave\scripts\dump_window_geometry.py` (verified): dumps F.Cu/B.Cu pads, tracks, vias, filled zones and footprint boxes around U2, U3 and U1 pins 12/15 from the board copy to `D:\Ansys_proj\Tiny_TDR_RF\siwave\results\window_geometry.json`. Run: `"C:\Program Files\KiCad\10.0\bin\python.exe" dump_window_geometry.py`.
* The free-space search script (`place_caps.py`) was designed but NOT written or run, so there are **no derived free-pad positions** and no answer yet on whether 4+4 0201 pads fit around U2 (MLF-8 2x2) and U3 (SOT-23-6).

## Placement hints (engineering, not verified [?])
* KiCad 0201 (`C_0201_0603Metric`): pads 0.46 x 0.40 mm at +-0.32 mm (body 1.1 x 0.4 mm). 0805: pads 1.0 x 1.45 mm at +-0.95 mm.
* Put the VCC pad of each 0201 on existing VCC_DRV copper (pin-8/pin-5 escape, island pour) as close to the IC pin as possible; the ground pad gets one GND via (0.45/0.2 mm) in the pad (return <= 0.3 mm; via-in-pad needs plugged/filled via at JLCPCB [?]). Keep >= 0.2 mm to other pads and >= 0.1 mm to foreign-net copper.
* In1.Cu (GND) is only 0.0994 mm below F.Cu, so the GND via itself adds little inductance; the loop inductance is set by pad-to-pin distance and pad length. The SPICE study (`D:\Ansys_proj\Tiny_TDR_RF\spice_pdn\REPORT_SUPPLY_CURRENT_ZTARGET.md`) is fragile to it: +0.1 nH per capacitor fails. Keep each cap's loop short and alike.
* Free copper seen in the earlier analysis: VCC_DRV F.Cu pours at x 136.6-141.1, y 91.5-93.5 (near U2) and x 145.8-149.2, y 89.5-91.5; none checked against clearances.
* For the re-check on the user's board: ports at each new cap pad with its own GND via as reference (see `scripts\build_siwave_pdn.py`; unique `REF_<name>` via, `ExecSyzSim`), then `scripts\pdn_postprocess.py` with the Murata S2P models as in `spice_pdn\scripts\pdn_cap_design.py`.
