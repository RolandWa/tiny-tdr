# Requirements - Tiny TDR with SY58600U (branch `feature/sy58600u-xiao-usb-tdr`)

Single source of project requirements. Status: rev A, 2026-12-31. Evidence labels: **[V]** verified in a file / datasheet / HFSS result, **[U]** user decision, **[?]** unverified. Change a requirement here first, then in the README and design files.

## 1. Product

| ID | Requirement | Source |
|---|---|---|
| R-PRD-1 | Pulse source for time-domain reflectometry used with an external sampling oscilloscope (the scope is the receiver). | [U] |
| R-PRD-2 | Analysis bandwidth **>= 20 GHz**, edge rise time **20-50 ps** at the SMA outputs. | [U] |
| R-PRD-3 | Controlled by **commands over USB**; the same USB powers the device and **charges the battery** (Li-ion/LiPo). | [U] |
| R-PRD-4 | Tests in an anechoic chamber with a monopole antenna on one output. | [U] |

## 2. Electrical

| ID | Requirement | Source |
|---|---|---|
| R-ELE-1 | Pulse driver **Microchip/Micrel SY58600U** (3.3 V, 400 mV CML per side, 50 ohm source, tr/tf 20-80 % = 20 / 40 / 60 ps min / typ / max, MLF-8 2 x 2 mm). | [U], datasheet `C:\Users\RWache\Downloads\sy58600u.pdf` [V] |
| R-ELE-2 | Controller **Seeed XIAO ESP32-C3** (as in `wireless-esp8266-dap`, `circuit_ESP32C3_Xiao`): USB-C, command interface (USB-CDC), battery charger, GPIO drive of the driver. | [U] |
| R-ELE-3 | **Passive resistive splitter** behind the driver, then two SMA outputs (Wurth Elektronik). Star 3 x 16.9 ohm (E96 of Z0/3); about 6 dB loss per arm. | [U] |
| R-ELE-4 | Draft ASCII command set over USB-CDC (`*IDN?`, `PULSE:SINGLE`, `PULSE:FREQ`, `PULSE:WIDTH`, `OUT:ENABLE`, `BAT?`, `STATUS?`). | README |
| R-ELE-6 | **Power behaviour:** deep sleep by default; a button press (D0/GPIO2) or USB plug-in (VBUS on D2/GPIO4) wakes the device for an **awake window** settable over USB (`AWAKE:TIME` 1..240 min, default 30, max 4 h, stored in NVS), then it sleeps again; driver off by default. Limit: a deep-sleeping ESP32-C3 cannot receive USB bytes, so 'USB command wake' = plug-in wake, then commands. Firmware: `firmware\`. | [U] 2026-12-31 |
| R-ELE-7 | Pin map: D0 BTN_WAKE (GPIO2), D1 VBAT_SENSE (GPIO3, 470k/470k), D2 VBUS_SENSE (GPIO4, 100k/150k), D3 DRV_EN_N (GPIO5), D4 PULSE (GPIO6), D5 LED_STATUS (GPIO7). | `firmware\main\board_pins.h` |
| R-ELE-8 | **Generator mode** modelled on the TBCG3-RN6: button-selectable fixed frequencies 1-2-5 from 1 kHz up to **20 MHz (maximum)**, step shown as LED blink code (table in `HOWTO_Tiny_TDR.md`), continuous low-battery alarm as a distinct blink pattern, **last configuration stored in NVS and restored (generator resumes) after wake-up**, 2-page printable user how-to. | [U] 2026-12-31 |
| R-ELE-9 | **Schmitt buffer U3 SN74LVC2G14DBV** (two inverters in series, non-inverting) between XIAO `PULSE` and the SY58600U input to sharpen the GPIO edge; U3 supplied from `VCC_DRV` exactly like U2 (C10 100 nF at pin 5), so it is off when the driver is off. Pin numbers to be verified against the TI datasheet; R5 150 ohm and the 3.3 V swing vs. the SY58600U AC-coupled input limits to be checked [?]. | [U] 2026-12-31 |
| R-ELE-5 | Schematic rules of the workspace: net labels and power symbols never directly on a pin (tail 100-200 mil), no overlapping text, ERC 0 errors. | `D:\Ansys_proj\AGENTS.md` sec. 9a |

## 3. Outputs and mechanics

| ID | Requirement | Source |
|---|---|---|
| R-MEC-1 | **Same enclosure as the AD8317 project: Hammond 1590A**; board outline 88 x 34 mm with corner notches (footprint `Hammond_1590A_Board_Outline`). | [U], `ad8317_powermeter\mech\` |
| R-MEC-2 | **OUT1** = edge-launch SMA on a short wall, fitted with a **50 ohm resistor** (R12, 49.9 ohm). | [U] |
| R-MEC-3 | **OUT2** = **vertical SMA Wurth `60312102114405`**, antenna (monopole) pointing up through the lid, placed at the **exact centre of the enclosure/board** so that it is symmetric on every side. | [U] sketch + remark 2026-12-31 |
| R-MEC-4 | XIAO USB-C on the **opposite short wall** to OUT1. | [U] sketch |
| R-MEC-5 | The **metal enclosure is the counterpoise** of the monopole; it is bonded to PCB GND through the SMA bodies (no mounting holes: corners are notched for the bosses, as on AD8317). Galvanic contact SMA flange - wall must be proven (rule 6). | [U], AD8317 practice |
| R-MEC-6 | CNC DXF for floor (vertical-SMA hole at the exact centre), both end walls and the lid: `kicad_sy58600u\mech\gen_cnc_dxf.py` (rev B, build verified, dimensions [?] until the casting is measured). | [U] 2026-12-31 |
| R-MEC-8 | **Orientation (rev B):** the PCB hangs under the closed face (floor) of the large cast base, F.Cu up; the lid closes the open face from below with 4 screws. Battery connector, battery, wake button and LEDs are on the **B.Cu** side facing the lid; the battery lies under the PCB. | [U] 2026-12-31 |
| R-MEC-9 | Printed parts (PETG): wake-button plunger and 2 LED light pipes through lid holes (`mech\gen_printed_parts.py`). A pivoting lever is not used: the button is 19 mm from the lid, a straight plunger is simpler and checked (Euler buckling SF >= 10). | [U] request "dzwignie" + design decision |
| R-MEC-7 | Fasteners/printed parts, if any, follow the workspace standard (M3x10 DIN 912 recessed, M3 DIN 934 nut). | `D:\Ansys_proj\AGENTS.md` sec. 8 |

## 4. PCB and RF layout

| ID | Requirement | Source |
|---|---|---|
| R-PCB-1 | **Stackup JLC04161H-3313 as in AD8317**, 4 layers, 1.5842 mm, ENIG: F.Cu 35 um / prepreg 3313 0.0994 mm (er 4.5, tan d 0.017) / In1 15.2 um (GND reference) / core 1.265 mm (er 4.6, tan d 0.016) / In2 15.2 um / prepreg 0.0994 mm / B.Cu 35 um; mask 10 um (er 3.3). Compared with the AD8317 PCB: identical [V]. | [U] |
| R-PCB-2 | **Optimised SMA footprint** `J_Wurth_60312202114307_OPT` (= variant `307_b0` of `SMA_transitions`) for the edge-launch output on the Top layer; geometry (pad, In1 antipad, top void, 30 stitching vias pad 0.4572 / drill 0.254 mm) not to be changed without a new HFSS run. | [U], `SMA_transitions\AGENTS.md` sec. 8 [V] |
| R-PCB-3 | RF lines on F.Cu over In1, 0.15 mm wide (neck of the 307_b0 pad), F.Cu GND pour gap 0.25 mm (CPWG): conformal estimate 58.5 ohm at t = 0, about 51 ohm with 35 um copper [?]. | `z0_cpwg.py` model |
| R-PCB-4 | JLCPCB design rules (`.kicad_dru`) from the AD8317 project, vias 0.45 / 0.2 mm, min track 0.1 mm; DRC 0 violations, 0 unconnected. | AD8317, DRC rev A [V] |
| R-PCB-5 | Continuity audit of the built PCB stored in `kicad_sy58600u\continuity_audit.json` (rule 6); the HFSS model needs its own audit before any solve. | `D:\Ansys_proj\AGENTS.md` sec. 6 |

## 5. Simulation (HFSS)

| ID | Requirement | Source |
|---|---|---|
| R-SIM-1 | Design and optimisation with **Ansys HFSS**; reuse the existing scripts of `D:\Ansys_proj\SMA_transitions` (transition models, 26 GHz analysis) and `D:\Ansys_proj\AD8317_RF_HFSS_KiCad\tools` (board model from KiCad/IPC-2581, HPC staging). HPC jobs are submitted by the coordinator after user approval. | [U] |
| R-SIM-4 | **HFSS check of the RF path** Q_OUT -> R7/R8/R10 splitter -> R9/R11 -> J2 (50 ohm SMA) and J3 (vertical SMA): S-parameters of the 3-port (driver node, J2, J3) on the built stackup JLC04161H-3313, 10 MHz..26 GHz; pass criteria in `kicad_sy58600u\hfss\HFSS_RF_PATH_PLAN.md` (splitter matching, arm balance, bandwidth >= 20 GHz). Not yet run. | [U] 2026-12-31 |
| R-EMC-1 | **EMC Auditor rules** for the board in `kicad_sy58600u\emc_rules.project.toml` (decoupling of U2/U3 <= 2 mm, 50R and HighSpeed net classes: impedance, length, reference plane, via stitching, 3W isolation); must run clean or each finding be explained before fabrication. Net classes are written by `scripts\build_pcb.py`. | [U] 2026-12-31 |
| R-ELE-10 | **Wideband splitter layout (20 GHz goal)**: all RF-path resistors (R7-R12) are 0402 (R_0402_1005Metric, already in the schematic). The star splitter R7/R8/R10 is laid out as a compact T around one node N (node pads 0.175-0.39 mm apart, no stubs, no vias at the node; whole splitter ~2.9 x 2.4 mm, arms << lambda/10 only approximately [?]). **Antipads**: GND on L2 (In1_Cu) is removed under the pads of R7/R8/R10 (rule areas ANTIPAD_R7/R8/R10, pad + 0.15 mm margin; L2 stays solid under the 50 ohm lines) to cut the pad-to-plane capacitance (0402 pad ~0.15 pF over 0.1 mm prepreg [?]; reference moves to L3). Size and margin to be tuned in HFSS (R-SIM-4: with/without antipad, 0402 vs 0603). Applied in place by `kicad_sy58600u\scripts\apply_splitter_compact.py` (does not regenerate the board). | [U] 2026-12-31 |
| R-ROUT-1 | **RF path = CPWG on F.Cu** (net class `50R`: Q_OUT, SPL_N, Net-(R8-Pad2), Net-(R9-Pad2), Net-(J2-In), Net-(R10-Pad2), Net-(R11-Pad2), Net-(J3-In)): line 0.15 mm, gap 0.25 mm to the F.Cu GND pour, reference plane L2 (In1_Cu, 0.1 mm prepreg 3313), Z0 ~50 ohm [?, field solver/HFSS]. RF tracks only on F.Cu, **no vias in the RF path**, no 90 degree corners tolerated beyond the single mitred corner per arm [?], line length as short as possible (current lengths: see `continuity_audit.json`). | [U] 2026-12-31 |
| R-ROUT-2 | **Specctra (DSN/SES, Freerouting 2.1.0, `-mt 1`) routing rules**: (a) the RF nets (`50R`) and the buffer->driver path (`HighSpeed`: PULSE, PULSE_B, PULSE_BUF, Net-(C3-Pad1), IN_P) are **drawn by script/hand, never by the autorouter**; the `50R` tracks are LOCKED so the DSN exports them as `(type fix)` wires (checked in the exported DSN: 10 fixed wires) and Freerouting keeps them; (b) the DSN must contain classes `50R` (width 0.15, clearance 0.25) and `HighSpeed` (width 0.2, clearance 0.15), via `Via[0-3]_450:200_um`; (c) the autorouter routes only slow/power nets; after SES import: DRC 0 errors, 0 unconnected (`continuity_audit.json`), RF track length and the stitching fence unchanged; (d) placement hand edits in KiCad are never overwritten: use `scripts\apply_splitter_compact.py` / `scripts\add_rf_stitching.py` (in-place), not a full `build_pcb.py` regeneration, once the board has been edited by hand. Open issue 2026-12-31: Freerouting stalls with 2 clearance violations / 1 unrouted [?]. | [U] 2026-12-31 |
| R-ROUT-3 | **Stitching via fence along the RF line**: GND vias (0.45/0.2 mm) on both sides of every RF segment longer than 1 mm, centre 0.60 mm from the line axis, pitch 1.0 mm (= lambda_g/8 at 20 GHz, eps_eff ~2.9 [?]), first/last via 0.5 mm from the segment end; none inside the L2 antipad areas (+0.3 mm) or closer than 0.26 mm to an RF track; each via joins the F.Cu pour, L2, L3 and B.Cu GND planes. Done by `scripts\add_rf_stitching.py` (2026-12-31: ~70 fence vias, remaining positions skipped by the collision filter). | [U] 2026-12-31 |
| R-ROUT-4 | **Stitching / return path at the buffer U3 and the driver U2**: via ring around each part (0.9 mm outside its bounding box, pitch 2 mm), a GND via within 0.75 mm of each GND pad of the decoupling capacitors (U3: C10; U2: C6, C7), U2 exposed/GND pads to L2 by their own vias; the 0402 series resistor R5 and C3 of the buffer->driver path keep a continuous L2 below. Positions blocked by pads/tracks are skipped, not forced. | [U] 2026-12-31 |
| R-ROUT-5 | **No foreign signals in the CPWG gap or the fence**: no non-RF track or via between the RF line and its via fence (clearance 0.25 mm to foreign copper, DRC rule `RF 50R`); a signal that must cross the RF line crosses on another layer through the fence gap [?], never along it; the splitter area keeps the L2 antipads of R-ELE-10. | [U] 2026-12-31 |
| R-ROUT-6 | **KiCad custom DRC rules** (`kicad_sy58600u\rf_rules.kicad_dru.part`, appended to the project `.kicad_dru` by `build_pcb.py`): `50R` no vias, F.Cu only, width 0.14-0.16 mm, clearance >= 0.25 mm to foreign copper and to GND; `HighSpeed` width 0.19-0.21 mm, clearance >= 0.15 mm; GND vias >= 0.45/0.2 mm. Status 2026-12-31: board DRC = only 17 `isolated_copper` (3V3 In2 zone), 38 unconnected (unrouted); EMC Auditor rules in `emc_rules.project.toml` (R-EMC-1) check the same intent. | [U] 2026-12-31 |
| R-ROUT-7 | **Decoupling capacitor connection**: every supply decoupling capacitor (C2, C5, C6, C7, C9, C10) gets 2-3 vias per pad (user 2026-12-31) within 1.8 mm of the pad, beside the pad (no via-in-pad): GND pads to the GND planes, supply pads to a supply plane (VCC_DRV island on In2.Cu `VCC_DRV_In2` under U2/U3, +3V3 pour on In2.Cu), supply vias joined to the pad by a short F.Cu track. C10 sits 0.6 mm from U3 pin 5. C5 pad 1 (VT_REF) has no plane: no vias. `scripts\add_vccdrv_island.py`, `scripts\add_decap_vias.py`; vias <= 3 per pad, hole-to-hole >= 0.7 mm. | [U] 2026-12-31 |
| R-ROUT-8 | **Solder-mask opening over the RF path**: no mask on the 50 ohm line, the CPWG gaps and 0.15 mm of the GND copper edge on each side (F.Mask polygons from `scripts\add_rf_mask_opening.py`); finish ENIG; GND fence vias inside the opening stay untented [?]. | [U] 2026-12-31 |
| R-ROUT-9 | **No 90 degree corners on RF tracks**: every right-angle bend of the `50R` tracks is a circular arc (radius 0.6 mm >= 4 x line width, `scripts\round_rf_corners.py`; 3 arcs 2026-12-31), arcs locked like the other RF tracks, fence vias and the F.Mask opening follow the arcs (`add_rf_stitching.py`, `add_rf_mask_opening.py`). C9 (+3V3 10 uF) sits 1.96 mm below XIAO pad 12 (`scripts\place_c9_near_xiao.py`). | [U] 2026-12-31 |
| R-ROUT-10 | **Fab-safe routing of the non-RF signals** (user 2026-12-31): Default tracks 0.25 mm (clearance 0.15), supply nets (`Power` class: +3V3, VCC_DRV, VBUS_5V, VBAT) 0.4 mm, HighSpeed 0.25 mm, ALL vias JLCPCB standard 0.6/0.3 mm (RF fence offset 0.7 mm, via pitch >= 0.9 mm). Autoroute by `scripts\route_signals.py` (Freerouting; RF tracks fixed). Battery socket J1 = THT JST S2B-PH-K-S (side entry, TME availability to be confirmed [?]); its pads use full zone connection (a thermal-relief pad at the edge of the In2 `VBAT_area` zone had no spokes = unconnected, fixed 2026-12-31). Status: DRC 0 violations, 0 unconnected. | [U] 2026-12-31 |
| R-ROUT-11 | **The complementary driver output /Q (U2 pin 6, net `Net-(U2-/Q)`) is an RF signal of the same 20 GHz class as Q_OUT** (user 2026-12-31): net class `50R`, CPWG 0.15 mm F.Cu, arc corner, via fence, mask opening, locked (`scripts\route_qbar_rf.py`); it runs 0.5 mm from Q_OUT for the first ~1.5 mm (tightly coupled pair, no GND between) [?]. **HFSS (R-SIM-4) must include both outputs**: U2 pins 7 (Q) and 6 (/Q) as driven ports, R6 49.9 ohm termination of /Q, coupling Q <-> /Q, the same pass criteria on the /Q line (S11 of the termination <= -15 dB, loss/skew vs the Q path). The HFSS model v2 (job 4644) was built before this and does NOT contain /Q. | [U] 2026-12-31 |
| R-SIM-2 | Gate 10 MHz (|S21| > -0.5 dB for DC-continuous paths) before sweeps; solver convergence from logs, not exit code. | workspace rules |
| R-SIM-3 | Every report states the RF line description (type, widths, gap, reference plane, dielectrics, mask/finish, modelling assumptions). | `SMA_transitions\AGENTS.md` |

## 6. Known gaps against the requirements (rev A)

| Gap | Detail |
|---|---|
| **R-PRD-2 not met by the chosen parts** [V] | `307_b0`: S11 <= -15 dB only up to 13.8 GHz, about -7.5 dB at 18-26 GHz (variant `307_26g1`: -9.2 dB above 18 GHz, only -16.3 dB at 6-10 GHz). Driver edge 40 ps typ (20-80 %) is about 57 ps 10-90 %, i.e. about 6 GHz. Needs a new HFSS optimisation or a restated goal. |
| Slow GPIO edge [?] | XIAO GPIO edges are ns-slow; the limiter output edge may inherit the input slew. Bench check; option: second SY58600U as edge conditioner. |
| DC level at the SMAs | Outputs are DC coupled (about VCC/2); R9/R11 = 0R or a DC block. |
| Vertical SMA footprint | Stock Wurth footprint, not HFSS-optimised; net-less F.Cu polygons removed on the board. |
| Routing | Rev B routed by Freerouting (DRC 0 / unconnected 0); some tracks still run under the XIAO footprint area; review. |
| **SMA thread too short [?]** | With the XIAO (4.2 mm) clearance 4.7 mm to the floor and a 1.6 mm floor [V STEP], the 8.84 mm jack protrudes only 2.54 mm above the floor (antenna needs ~3.5 mm). Options: inner relief pocket in the floor over the XIAO, thinner floor spot-face, taller jack. Needs the real casting measured. |
| PCB mounting | How the PCB is held under the floor (standoffs/bosses) not designed. |
| Firmware build | ESP-IDF not installed: only host tests (204 checks) ran; RMT/LEDC/deep-sleep code unbuilt [?]. GPIO2 strapping pin pulled low by the button during wake-boot [?]. |
| Assembly | No fiducials / test points (prototype). MPNs only for 8 of 21 lines. |

## 7. Traceability

Design files: `kicad_sy58600u\` (schematic, PCB, libraries, generator scripts, `README.md`). Branch rules: no change of the original `kicad\` TDR1 files; commits only on the user's request.
