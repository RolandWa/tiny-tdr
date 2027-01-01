# PDN study of the Tiny TDR board (SY58600U driver, XIAO ESP32-C3)

Order: (1) `spice/` supply-current simulation (ngspice from KiCad, `ngspice.dll`) gives the transient current per rail and the target impedance Z_target; (2) `siwave/` gives the board PDN Z(f) and plane resonances (SIwave 2026 R1.4, 17-port SYZ) which are compared with Z_target in `spice/REPORT_SUPPLY_CURRENT_ZTARGET.md`.
Status: synthetic only [?] (no measurements; several inputs are assumptions, see the reports). Large files (`.s17p`, EDB, `.npz`) are kept only in `D:\Ansys_proj\Tiny_TDR_RF\` and not committed. Vendor models used: `../ibis/vendor_models/TI_SN74LVC2G14/`, `../ibis/sy58600u.ibs`.
Reports: `spice/REPORT_SUPPLY_CURRENT_ZTARGET.md`, `siwave/REPORT_PDN_RESONANCE.md` (both English). Real decoupling placement checks v12-v14 and the main lesson (loop inductance, not capacitance, limits the U3 spike band): `siwave/REPORT_v12_v14_SUMMARY.md`.
Note: raw current waveforms i_supply_tranA/B.csv (20 MB / 10 MB) and *.npz are kept only in D:\Ansys_proj\Tiny_TDR_RF\spice_pdn\results\ (git-ignored, not committed).
Note: TI vendor models (SN74LVC2G14 .ibs/.cir, third-party files) are kept locally in ibis/vendor_models/ and are not committed.
