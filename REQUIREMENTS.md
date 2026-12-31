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
