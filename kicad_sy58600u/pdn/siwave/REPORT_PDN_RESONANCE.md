# Tiny TDR (SY58600U + XIAO ESP32-C3): PDN impedance and plane resonances (SIwave)

Date: 2026-12-31. Board: `tiny_tdr_sy58600u.kicad_pcb` (committed state 7b66a33, copy SHA-256 `EF916538034F0BC0D0981BD8F21A9A545A46887BC583A1DBDB62AE55B1CE0FF6`, original not modified). Tool: SIwave 2026 R1.4 (`siwave_ng`, SYZ sweep), AEDT 2026.1, pyedb 0.81.
Labels: [V] verified from solver output/log in this run, [O] observed, [?] provisional/assumed (not verified).
Work folder: `D:\Ansys_proj\Tiny_TDR_RF\siwave\` (inputs, edb, logs, results, scripts).

## 1. Method (what was actually run)

1. KiCad copy -> IPC-2581 (`kicad-cli`) -> sanitised (`fix_kicad_xml_for_aedt.py`, 11 property lines) -> native AEDT import to EDB `edb\tiny_tdr_full.aedb` [V]. Stackup read back from the EDB [V]: Cu 35 um / prepreg 0.0994 mm (er 4.5, tan d 0.017) / In1 15.2 um / core 1.265 mm (er 4.6, tan d 0.016) / In2 15.2 um / prepreg 0.0994 mm / Cu 35 um; mask 10 um er 3.3. Dk/Df are the card values of KB-6064 3313 (L1 p.2) and KB-6164 (L1 p.1) from `D:\Ansys_proj\Mechanical_Hardware_Database\MATERIAL_PARAMETERS_LAMINATES.md` [V]; they are 1 GHz values used over the whole sweep (no dispersion model) [?].
2. Bare-board 17-port SYZ extraction (`scripts\build_siwave_pdn.py`): one circuit port (Z0 = 1 ohm) at each place where a decoupling capacitor, ferrite, FET, regulator/battery or IC supply pin sits (list in `results\port_map_v8.json`; same list for v9). Discrete passives at the ports are removed from the field solve and re-attached as lumped admittances in Python (`scripts\pdn_postprocess.py`: Y_tot = inv(Z_board) + Y_elements, Z_k = inv(Y_tot)_kk). This gives every variant without a new solve.
3. Sweeps: v8 = 10 kHz..20 GHz, 20 points/decade, SIwave interpolating sweep (128 points, 14 s); v9 = 1 MHz..20 GHz, 100 points/decade, discrete (432 points, 25 s). Logs: `logs\siwave_run8.log`, `logs\siwave_run9.log` ("SYZ simulation completed", all 17 ports present in the Touchstone header, 14184 triangles) [V]. Touchstone: `edb\tiny_tdr_pdn_ports_v9.s17p` (SHA-256 `D6337965A62EFC8361D251DCCAA55CD0DDC7CFA77E96E4C2A4241FAE2ECE92AC`). SI/PI accuracy "Balanced" (SIwave plane-based solver, not full-wave 3D) [V from file header].
4. Analytical cross-check (`scripts\pdn_analytic.py`, `scripts\modes_compare.py`): f_mn = c/(2 sqrt(er)) sqrt((m/a)^2 + (n/b)^2) of the bounding-box cavity of the board and of each In2 island, plane capacitance e0 er A / d.
5. Licence/process check before the solve: `check_licenses.ps1 -Features elec_solve_siwave` -> 3 free / 3 in use 0 (exit 1 only because `siwave_gui` has no record); no ansysedt/siwave process running; one local session at a time, GUI sessions untouched [V].

Superseded runs: v1-v6 failed (port reference problems, see section 8); **v7 results (`results\*_v7*`) are INVALID** (ports referenced to U1 own GND pins came out open, |S11| = 1). Valid: v8, v9 and v9b (= v9 Touchstone + more variants).

## 2. Plane structure that matters (from the PCB, `results\board_pdn.json`)

* In1.Cu is a solid GND plane; B.Cu and F.Cu carry GND pours (110 GND vias). In2.Cu holds the +3V3 pour (1780 mm2 filled) with the islands VCC_DRV (21.6 x 7.2 mm, 137 mm2) and VBAT (53.4 x 14.1 mm, 366 mm2) [V].
* Spacings: In2 to B.Cu GND = 0.0994 mm, In2 to In1 GND = 1.265 mm. So the dominant plane capacitance of each supply copper is to the **B.Cu GND pour**, not to In1. Bare-board capacitance (analytic / SIwave at 1 MHz): VCC_DRV 55+4 pF / 80 pF, +3V3 713+57 pF / 860 pF, VBAT 147+12 pF / ~200 pF [V]. The planes therefore give almost no high-frequency decoupling: the PDN above ~1 MHz is made by the capacitors and their loops.
* **VBUS_5V and VT_REF have no plane or island**: F.Cu traces only (19.8 mm and 4.5 mm). **C5 (10 nF) is not a VCC_DRV-to-GND decoupling capacitor**: it joins /VT_REF to /VCC_DRV (U2 pins 2/3 to the VCC net) [V, netlist]. The capacitors that decouple VCC_DRV to GND are C2 10 uF, C6 100 nF, C7 10 nF (at U2) and C10 100 nF (at U3). C9 10 uF decouples +3V3 at the XIAO.
* VBAT has no capacitor to GND anywhere (C1 100 nF is on VBAT_SENSE through R1 470k) [V].

## 3. Z(f) at the IC supply pins (ohm, |Z|, v9; lumped parts [?])

Probe = driving-point impedance with all other ports loaded by the lumped parts (decaps, ferrite FB1, Q1 Ron, VRM, battery). Component values: 10 uF = 5 uF derated, ESR 10 mohm, ESL 0.8 nH; 100 nF ESR 20 mohm ESL 0.5 nH; 10 nF ESR 50 mohm ESL 0.5 nH; FB1 Rdc 0.3 ohm + (800 ohm || 1.5 uH || 0.3 pF) (|Z| = 656 ohm at 100 MHz vs 600 ohm nominal); Q1 Ron 0.1 ohm; VRM 50 mohm + 20 nH at the XIAO 3V3 pin; battery 0.2 ohm + 100 nH [all ?]. File: `results\z_summary_v9b.json`, `results\Z_v9b_base.csv`; low frequency from `results\Z_v8_base.csv`.

| Probe (net) | 10 kHz | 100 kHz | 1 MHz | 10 MHz | 100 MHz | 1 GHz | 5 GHz | 10 GHz | 20 GHz |
|---|---|---|---|---|---|---|---|---|---|
| U1_3V3 (+3V3, XIAO pin 12) | 0.050 | 0.050 | 0.032 | 0.072 | 1.02 | 4.99 | 30.2 | 6.95 | 19.5 |
| U2_VCC (VCC_DRV, SY58600U pin 8) | 0.49 | 0.40 | 0.025 | 0.215 | 0.17 | 5.13 | 8.81 | 19.3 | 7.22 |
| U3_VCC (VCC_DRV, 74LVC2G14 pin 5) | 0.49 | 0.40 | 0.027 | 0.086 | 0.295 | 6.81 | 12.4 | 20.2 | 17.4 |
| U1_VBAT (VBAT, XIAO pin 15) | 0.22 | 0.23 | 0.69 | 7.0 | 8.9 | 30.7 | 12.3 | 19.1 | 45.3 |
| U1_VBUS (VBUS_5V, XIAO pin 14, open) | 2.5e5 | 1.5e5 | 2.0e4 | 2.1e3 | 217 | 17.3 | 3.84 | 26.5 | 15.8 |

Impedance seen at the capacitor locations with that capacitor removed (what the rest of the PDN presents to it), same file:

| Cap location | 1 MHz | 10 MHz | 100 MHz | 1 GHz | 5 GHz | 10 GHz | 20 GHz |
|---|---|---|---|---|---|---|---|
| C2 (10 uF, VCC_DRV near FB1) | 0.82 | 0.035 | 0.32 | 19.9 | 6.3 | 2.0 | 15.2 |
| C6 (100 nF at U2) | 0.025 | 0.164 | 0.25 | 13.5 | 11.5 | 7.0 | 17.2 |
| C7 (10 nF at U2) | 0.025 | 0.228 | 0.31 | 12.2 | 11.6 | 10.3 | 4.3 |
| C10 (100 nF at U3) | 0.027 | 0.104 | 0.42 | 8.8 | 11.5 | 11.9 | 9.0 |
| C9 (10 uF, +3V3 at XIAO) | 0.14 | 1.36 | 1.48 | 6.9 | 7.7 | 15.1 | 15.6 |

Maxima/anti-resonances in 10 MHz..20 GHz (base, from `peaks` in `z_summary_v9b.json`):
* U2_VCC: 50 MHz 0.29 ohm (decap bank), **1.07 GHz 15.6 ohm**, 3.7 GHz 17 ohm, 6.5 GHz 20 ohm, **8.7 GHz 306 ohm (sharp)**, 11.7 GHz 11.8 ohm.
* U3_VCC: 15.5 MHz 0.07 ohm, **1.07 GHz 19.6 ohm**, 3.6 GHz 23 ohm, 6.5 GHz 55 ohm, 8.9 GHz 76 ohm, 11.2 GHz 88 ohm, **13.8 GHz 124 ohm**, 19.1 GHz 71 ohm.
* U1_3V3: 132 MHz 7.5 ohm, 0.68 GHz 6.6 ohm, 1.17 GHz 10.9 ohm, **3.63 GHz 122 ohm and 3.89 GHz 149 ohm**, 4.8 GHz 69 ohm, 14.5 GHz 31 ohm.
* U1_VBAT: **36 MHz 880 ohm (battery-lead 100 nH [?] against plane C: model artefact of the assumed battery, not a plane mode)**, 0.93 GHz 132 ohm, 6.3 GHz 64 ohm, 13.8 GHz 77 ohm.
* U1_VBUS: 2.75 GHz 264 ohm (trace stub), 6.2 GHz 57 ohm.

Reading: up to ~100 MHz the rails are low (VCC_DRV <= 0.3 ohm, +3V3 ~1 ohm); from ~300 MHz the impedance climbs to 5-7 ohm at 1 GHz because the capacitor ESL resonates against the tiny plane capacitance (anti-resonance 1.07 GHz); above 1 GHz the pin sees the plane cavity modes and the via/pad inductance (about 0.5-1 nH, 30-60 ohm at 10 GHz), which board-level capacitors cannot remove. No target impedance is defined in the repository for the SY58600U supply, so no pass/fail is claimed [?].

## 4. Plane / island resonances and the RF band

Method: SIwave |Z11| maxima of the bare board (all ports open) from `results\Zraw_v9b.csv` (432 points) against the analytic cavity modes. Full tables: `results\modes_compare.json`; plot `results\Zraw_v9b_cavity.png`; analytic file `results\analytic.json`. Band of interest 10 MHz..20 GHz.

| Cavity (copper, probe) | Analytic lowest modes (bbox, er 4.5) | SIwave peaks (|Z11|) | In band 10 MHz..20 GHz? |
|---|---|---|---|
| Board/+3V3 pour 88 x 34 mm (probe C9_3V3) | f10 0.803, f01 2.078, f30 2.41 GHz, **(3,1) 3.18 GHz** | 0.646 (23 ohm), 1.15, 1.35-1.41, 1.70, 1.86, 2.40 (15), **3.16 GHz (258 ohm, matches (3,1) -0.6 %)**, 4.07, 4.79 ... 18.2 GHz (17 peaks) | **yes**: first mode 0.65 GHz (SIwave) / 0.80 GHz (analytic, 20 % lower: notches and the two islands lengthen the current path) |
| VBAT island 53.4 x 14.1 mm (probe J1_VBAT) | f10 1.323, f20 2.647, f30 3.97, f40 5.29 GHz, f01 5.0 GHz | 0.93, 1.12, **1.35-1.41 (f10)**, 2.63 (f20, -0.6 %), 3.89, 5.25 (f40, -0.8 %), 5.75, 7.24 ... 17.8 GHz (18 peaks) | **yes**, 18 modes up to 20 GHz |
| VCC_DRV island 21.6 x 7.2 mm (probe U2_VCC) | f10 3.279, f20 6.558, f01 9.86, f21 11.84, f40 13.1 GHz | 1.48 (cap bank), **3.16 (f10, -3.6 %)**, 4.37, **6.0-7.2 (f20 split)**, 11.48 (f21, -3.0 %), 12.9, 13.8, 16.6 (f41, +1.2 %), 17.8 GHz | **yes**: first island mode 3.2 GHz, 14 modes to 20 GHz |
| In1 GND - In2 core pair (1.265 mm, er 4.6) | same as above within 1 % (er 4.6 vs 4.5) | not separable from the In2/B.Cu pair in the solve | yes |

* Agreement: 11 of 15 VCC_DRV and 15 of 18 VBAT peaks lie within 12 % of an analytic mode, most within 1-3 % (VBAT f20 -0.6 %, f40 -0.8 %, (1,2) +1.2 %, (1,3) +0.3 %) [V]. For the +3V3 pour the match above ~5 GHz is not meaningful (mode density > 1 per 100 MHz makes any peak "match").
* **No plane or island resonance exists below ~0.6 GHz; every cavity resonance of the board lies inside the 10 MHz..20 GHz band** (lowest 0.65 GHz +3V3 pour, 0.93-1.4 GHz VBAT, 3.2 GHz VCC_DRV), and there are >200 board-cavity modes below 20 GHz (analytic count: 205 for the board outline). All are therefore inside the stated RF range; what matters is the coupling: a mode is excited only through a port/via at an antinode. Strongest at pins: 3.16 GHz (258 ohm at the +3V3 pour, 54 ohm at U2), 8.7 GHz (306 ohm, U2).
* Lower-frequency "resonances" of the PDN are LC anti-resonances of the capacitor bank (9 MHz and 50 MHz at U2, 0.07-0.3 ohm: harmless) and the 1.07 GHz ESL-against-plane-C anti-resonance (15-20 ohm).
* Dielectric loss alone gives Q ~ 1/tan d = 59-63 (tan d 0.016-0.017) [V from card]; the sharp peaks above are consistent with that, i.e. the cavities are only lightly damped.

## 5. Via stitching of the board edge (`results\modes_compare.json`, `board_pdn_vias.json`)

110 GND vias, median nearest-neighbour spacing 1.0 mm (max 4.7 mm) but **the perimeter is not stitched**: median distance from the board edge to the nearest GND via 11.2 mm, maximum 21.9 mm; 104 mm of the 244 mm perimeter have no GND via within 10 mm, 180 mm none within 5 mm [V, from PCB geometry; perimeter = bounding box]. lambda_g/10 in FR-4 (er 4.5): 2.8 mm at 5 GHz, 1.4 mm at 10 GHz, 0.7 mm at 20 GHz; lambda_g/20: 1.4 / 0.7 / 0.35 mm.

## 6. Damping proposals (ranked; numbers from the solved board + lumped models [?], `results\z_summary_v9b.json`)

Baseline for comparison: U2_VCC 0.215 ohm at 10 MHz, 5.13 ohm at 1 GHz, max 306 ohm (8.7 GHz); U3_VCC 6.81 ohm at 1 GHz, max 124 ohm (13.8 GHz).

| Rank | Measure | Effect on the board (model) | Side effect / caveat |
|---|---|---|---|
| 1 | **100 pF C0G 0201/0402 at the VCC pin of U2 and of U3** (as close as possible, via at the pad) | 1 GHz: U2 5.13 -> 0.52 ohm, U3 6.81 -> 0.54 ohm; 10 GHz U3 20.2 -> 10.6 ohm; max 10M-20G: U2 306 -> 98.6, U3 124 -> 64.8 ohm | new anti-resonance 0.5-0.6 GHz (about 9 ohm at U2) between 100 pF and the 100 nF/10 uF bank (ESL 0.35 nH [?]); pad+via loop is not removed by it |
| 2 | **1 uF X7R 0402 at U2 and U3** (fills the gap between 100 nF and 10 uF) | 10 MHz: U2 0.215 -> 0.021 ohm; 1 GHz: 5.13 -> 1.95 ohm; max 306 -> 146 ohm | none significant |
| 3 | **Recommended set** (1 uF + 100 pF at both pins, 1 ohm + 4.7 uF R-C damper at U3) | U2: 10 MHz 0.019, 1 GHz 0.44, 5 GHz 3.7, max 48.7 ohm; U3: 1 GHz 0.42, max 26.2 ohm (vs 124) | 6 extra capacitors + 1 resistor; check placement room next to U2 (MLF-8 2 x 2 mm) |
| 4 | R-C damper (0.5 ohm + 1 uF) at U2 only | 1 GHz 5.13 -> 1.96, max 306 -> 139 ohm | damping by ESR is weak above ~3 GHz; 1 ohm + 4.7 uF at U3 alone: 1 GHz 6.8 -> 2.9, max 124 -> 89.5 |
| 5 | **Remove the VBAT island from In2** (a 53 x 14 mm cavity with 18 modes between 0.93 and 17.8 GHz and no GND capacitor): route VBAT as a 0.3 mm trace/short F.Cu pour; the net feeds only U1.15, R1 470k and J1.1 | removes the VBAT cavity entirely (modes list in section 4); frees In2 for continuous +3V3 | not re-simulated [?]; keep >= 0.5 mm clearance to the remaining +3V3 pour |
| 6 | **GND via fence around the board edge** at <= 2.8 mm spacing (lambda_g/10 at 5 GHz; 1.4 mm for 10 GHz) tying F.Cu, In1 and B.Cu GND; today no edge stitching (section 5) | suppresses the open-edge fringing of the cavities and edge radiation; does not by itself change the power-island mode frequencies (they are bounded by the island copper, not the GND edge) | expected effect on Z not simulated [?]; board has corner notches for the Hammond 1590A bosses: place vias around them; SMA footprints already carry 30 vias each |
| 7 | **Island shaping/regularisation of VCC_DRV**: the first island mode (3.2 GHz, 54 ohm at U2) is set by the 21.6 mm length; shorten or taper the island to the part of the board where U2/U3/C2/FB1 sit (about 15 x 7 mm) and keep decaps at the antinode ends | moves f10 to > 4.5 GHz (analytic 3.28 GHz x 21.6/15 = 4.7 GHz) | analytic estimate only [?]; stub-like extension to C10/U3 keeps its own resonance |
| 8 | Add lossy damping inside the cavity (ESR-rich 4.7-10 uF at the island antinodes, or a 1-2 ohm resistor in series with the 100 nF at U2) | series ESR +0.3 ohm on the 100 nF: 10 MHz 0.215 -> 0.146 ohm, max only 306 -> 288 ohm: **small gain, not recommended as a first measure** | |
| 9 | FB1 (BLM18 600R) | keep: replacing it by 0.3 ohm changes U2 1 GHz 5.13 -> 3.91 ohm and U3 max 124 -> 173 ohm (worse); isolates VCC_DRV from the +3V3 pour modes | ferrite model [?] |

Not a board fix: above ~1 GHz the PDN impedance seen from a pin is dominated by via/pad inductance and cavity modes. The SY58600U driver's own die decoupling and package are not in the model [?], so these Z values are the board contribution only.

## 7. What was NOT done / limits

* No full-wave 3D (HFSS-in-SIwave/HFSS 3D Layout) run; SIwave "Balanced" plane solver only. No convergence study of mesh/accuracy [?].
* Capacitor, ferrite, FET, VRM and battery models are **typical/assumed [?]**, not manufacturer S-parameters (the KB library has only the 10 uF 1210 Yageo measurement, 01-SIW-D2, not the 0603/0402 parts used here). 10 uF DC-bias derating to 5 uF is an assumption. The XIAO module's own capacitors and regulator are unmodelled.
* Port returns: EDB refused GND-pad terminals of 0402/0603 parts, so each port returns to the nearest free GND **via** (1.2-2.5 mm for the capacitors and ICs, 3.9-6.8 mm for FB1/Q1, 6.6 mm for U1_VBAT; `results\port_map_v8.json` dist_mm). This adds spreading inductance in the decoupling loop (conservative) and the Q1/FB1 series elements are only roughly placed.
* No stitching-via, island-shaping or edge-via modification was re-solved: items 5-7 of section 6 are analytic/engineering estimates [?]. The decap variants (1-4, 8, 9) are post-processed from the same field solution and need no re-solve (only valid for the same pin ports).
* No radiated-emission, CPA or time-domain simulation; no measurement; no target impedance (no I_CC transient spec in the repo).
* VBUS_5V was probed open (no USB source model); +3V3 low-frequency values are dominated by the assumed VRM.
* Low-frequency (<1 MHz) values come from the interpolating v8 sweep (20 points/decade) [?]; 1 MHz..20 GHz from the discrete v9 sweep (100 points/decade).
* No GUI session, no HPC, no K: access, no commit, nothing deleted.

## 8. Run history and lessons (also appended to the KB)

v1-v6: pin-to-pin ports with GND pads/vias as references failed in EDB ("Illegal operation on a null Term object": GND pads of passives, duplicate terminal names, one terminal per via); pin-to-layer ports (`create_port_between_pin_and_layer`) are **not recognised by SIwave SYZ ("No ports are detected")**; `ExecAcSim` needs sources ("no sources defined"), the port-based sweep needs `ExecSyzSim`; ports referenced to U1 own GND pins (v7) came out open (|S11| = 1) and ports referenced to disabled C9 and the U2 exposed pad were dropped. Working recipe (v8/v9): free unique GND via as the negative pin, renamed `REF_<port>`, `ExecSyzSim` + `ExportTouchstone`.

## 9. Files

* Report and data: `D:\Ansys_proj\Tiny_TDR_RF\siwave\REPORT_PDN_RESONANCE.md`; results `D:\Ansys_proj\Tiny_TDR_RF\siwave\results\` (`z_summary_v9b.json`, `Z_v9b_*.csv`, `Zraw_v9b.csv`, `modes_compare.json`, `analytic.json`, `port_map_v8.json`, `board_pdn.json`, `board_pdn_vias.json`).
* Plots: `D:\Ansys_proj\Tiny_TDR_RF\siwave\results\Z_v9b_base_all_rails.png`, `Z_v9b_variants_U2_VCC.png`, `Z_v9b_variants_U3_VCC.png`, `Zraw_v9b_cavity.png`.
* Scripts: `D:\Ansys_proj\Tiny_TDR_RF\siwave\scripts\` (`extract_board_pdn.py`, `import_kicad_to_edb.py`, `build_siwave_pdn.py`, `pdn_postprocess.py`, `pdn_analytic.py`, `modes_compare.py`, `inspect_edb.py`, `fix_kicad_xml_for_aedt.py`).
* Models/logs: `D:\Ansys_proj\Tiny_TDR_RF\siwave\edb\tiny_tdr_pdn_ports_v9.aedb` (+ `.exec`, `.s17p`), `...\logs\`.
* Ready-to-rerun commands: `python -B scripts\build_siwave_pdn.py --dst edb\tiny_tdr_pdn_ports_vN.aedb --start 1e6 --per-decade 100 --discrete`; `siwave_ng.exe <aedb> <exec> -formatOutput -useSubdir`; `python -B scripts\pdn_postprocess.py --s17p <s17p> --tag vN`.
