# Tiny TDR: supply currents (ngspice) and target impedance vs SIwave Z(f)

Date 2026-12-31. Board: `<repo>\kicad_sy58600u\tiny_tdr_sy58600u.kicad_sch/.kicad_pcb` (nothing modified).
Labels: [V] verified from a file/solver run, [O] observed in a model run or file, [?] assumed/provisional. Everything below is **synthetic (no measurement)**.
Work folder `D:\Ansys_proj\Tiny_TDR_RF\spice_pdn\` (scripts, models, netlists, results). SIwave input: `D:\Ansys_proj\Tiny_TDR_RF\siwave\REPORT_PDN_RESONANCE.md`.

## 0. Result in six lines

1. **Simulator: ngspice-46 from KiCad** (`C:\Program Files\KiCad\10.0\bin\ngspice.dll`) through the ctypes runner `scripts\ngspice_dll.py` [V]. No Python fallback solver was used for any SPICE run.
2. **XIAO ESP32-C3 design case (user decision): Wi-Fi TX running = 335 mA peak** (802.11b 1 Mbps @21 dBm, ESP32-C3 datasheet v2.5 Table 5-7 p.57 [V]); dI vs modem-sleep CPU 80 MHz (17 mA, Table 5-8 p.58 [V]) = **318 mA** -> Z_target = 0.52 ohm (5 % of 3.3 V) up to 3.5 MHz [edge 100 ns ?].
3. **VCC_DRV (U2 SY58600U + U3 SN74LVC2G14 + enable step):** U2 ICC 45 typ / 65 max mA (datasheet p.3 [V]); U2 edge dI 16 mA (I_TAIL, worst-case full imbalance [?]); U3 with the **TI SPICE model** shows a 110 mA / 0.15 ns supply spike on the falling output edge (14 mA plateau during the pulse) [O, model]. dI_total (sum, worst-case alignment) = 126 mA -> **Z_target = 1.31 ohm** (5 %) / 0.79 ohm (3 %) for 1 MHz .. f_knee; U2 alone above that: 10.3 ohm up to 8.75 GHz.
4. **Flat-target verdict (SIwave base): PASS** for the enable step (VCC_DRV <= 1 MHz, 0.82 vs 2.54 ohm), for the XIAO Wi-Fi burst on +3V3 (0.080 vs 0.519 ohm), for XIAO digital band (7.49 vs 8.25 ohm, only 9 % margin); **FAIL** for VCC_DRV 1 MHz..0.8 GHz (2.2 / 3.0 ohm at U2 / U3 vs 1.31), above that (15.6 / 19.6 ohm at 1.07 GHz) and for U2 edge band (306 ohm at 8.7 GHz vs 10.3), and VBAT battery path at 1 MHz (0.687 vs 0.582 ohm).
5. **Ripple-voltage verdict (SIwave complex Z x simulated current spectrum, section 6): peak ripple at the U2 pin 97 mV own current (budget 165 mV: PASS)**, with U3 spike band-limited to the IBIS edge (0.81 GHz) total 100 mV PASS; with the raw model spike (2.3 GHz) 235 mV (FAIL 5 %); at the **U3 pin 180-430 mV: FAIL**. The flat Z_target is the harder test; the ripple test shows the failure is the U3 spike seen at U3_VCC. Decoupling set `drv_combo` brings every case to 46-137 mV (PASS 5 %, borderline vs 3 % = 99 mV only with the IBIS-limited spike).
6. Recommendation (section 8): give U3 its own R-C filter / 100 pF at the pin and the SIwave "recommended set" (1 uF + 100 pF at U2 and U3), keep FB1; XIAO rail needs nothing extra at board level for Wi-Fi bursts, but VBAT must be checked (battery mode).

## 1. Sources and models used (what, where, label)

| Item | Value | Source | Label |
|---|---|---|---|
| SY58600U VCC | 3.3 V +-10 % (3.0..3.6 V) | `kicad_sy58600u\ibis\datasheet\SY58600U_Downloads_copy.pdf` p.3 (also `C:\Users\RWache\Downloads\sy58600u.pdf`) | [V] |
| SY58600U ICC | 45 typ / 65 max mA | same, p.3 (as quoted in `ibis\README_IBIS.md`) | [V] |
| SY58600U edge 20-80 % | 20 / 40 / 60 ps | same, p.4 | [V] |
| SY58600U tail current | 16 mA per output (0.4 V / 25 ohm), 50 ohm pull-up | IBIS-derived `ibis\sy58600u.ibs`, `README_IBIS.md` | [?] |
| SN74LVC2G14: ICC | 10 uA max (1.65..5.5 V) | TI SCES200P p.5 (PDF fetched from ti.com 2026-12-31) | [V] |
| SN74LVC2G14: Cpd | 18 pF @3.3 V, 10 MHz | TI SCES200P p.7 | [V] |
| SN74LVC2G14: tpd | 1.9..6 ns @3.3 V | TI SCES200P p.7 | [V] |
| SN74LVC2G14: VOH/VOL | 2.4 V @-16 mA, 0.4 V @16 mA (3 V) -> Ron 37 / 25 ohm | TI SCES200P p.5 | [V] |
| U3 SPICE model | `SN74LVC2G14` (TI "generated from datasheet values", 2019, dynamic ICC, MAXICC 32 mA) | user download, `...\tiny-tdr\kicad_sy58600u\ibis\vendor_models\TI_SN74LVC2G14\SN74LVC2G14.cir` (unmodified); ngspice copy `spice_pdn\models\SN74LVC2G14_ngspice.cir` made by `scripts\convert_ti_model.py` | [O] |
| U3 IBIS | `LVC2G14_OUT_33`: 20-80 % rise 2.04 V/0.43 ns, fall 1.99 V/0.362 ns (500 ohm fixture), C_comp 9.43 pF, package R 14 mohm, L 0.95 nH, C 0.19 pF | `...\vendor_models\TI_SN74LVC2G14\SN74LVC2G14.ibs` ([Ramp], [Package]) | [O] |
| ESP32-C3 currents | Wi-Fi TX 335/285/276 mA, RX 84 mA; modem-sleep 17 (80 MHz) / 23-28 (160 MHz) mA; light-sleep 130 uA; deep-sleep 5 uA | ESP32-C3 datasheet v2.5, Tables 5-7, 5-8, 5-9 (PDF pp.57-58), `documentation.espressif.com/esp32-c3_datasheet_en.pdf` (not in Downloads / Mrf data / KB: searched first) | [V] |
| ESP32-C3 supply | VDD3P3 3.0 / 3.3 / 3.6 V | same, Table 5-2 (p.55) | [V] |
| XIAO module | LDO XC6210B332MR (U2) + charger XC6802 (U1); VBAT -> Q1 -> LDO input (battery power path); module capacitors 2.2 uF x4, 1 uF x2, 100 nF x4 on 3V3; 2.2 uF on VBAT | `C:\Users\RWache\Downloads\XIAO-ESP32C3-v1.2_SCH-PCB.zip` (`XIAO ESP32C3.sch`, nets VCC_3V3/VBAT/USB_FUSED_5V) | [O] |
| Firmware load profile | default 1 kHz, 100 ns pulse; 10 Hz..1 MHz train; generator up to 20 MHz; **no Wi-Fi/BT built** (`sdkconfig.defaults`), CPU 80 MHz, deep sleep default | `firmware\sdkconfig.defaults`, `firmware\main\tdr_limits.h`, `REQUIREMENTS.md` R-ELE-8 | [V] |
| Topology | GPIO6 -> U3 gate1 -> gate2 -> R5 150 -> C3 100 nF -> SY58600U IN (50 ohm to VT); U2/U3 on VCC_DRV = +3V3 via Q1 and FB1 | `kicad-cli sch export netlist` of the schematic | [V] |

Wi-Fi is **not** in the firmware; it is used because the user asked for the worst case (it is a design margin, not a product mode).

## 2. How the models work (ngspice, `scripts\pdn_supply_current.py`)

* **U2:** current-steering behavioural source: supply current toggles between ICC_typ - I_TAIL (29 mA) and ICC_typ (45 mA) with a 66.7 ps edge (40 ps 20-80 %). That is the **worst case of full imbalance** between the two outputs; the real balanced differential stage draws nearly constant current [?]. The DC budget uses the datasheet 45 / 65 mA, not the 29..45 swing.
* **U3:** TI PSPICE model, two gates in series, driven by an ideal 1 ns GPIO edge [?], loaded by R5 + C3 + 50 ohm to VT (V = VCC - 1.2 V). The TI file needs a copy conversion for ngspice: PSPICE `E.. TABLE {x}=(..)` sources become `B.. V=pwl(x,..)` (the KiCad DLL has no `xfer` code model; `set ngbehavior=ps` fails on the VSWITCH models, so the default mode with VSWITCH -> SW is used); the vendor file was not edited [V, runs].
* The model has a **dynamic ICC (quasi-static function of input voltage)** and output-stage currents: yes, it gives dynamic ICC: 14 mA plateau while the output is high into R5+C3+50 ohm (3.3 V/237 ohm), a 23 mA edge on the rising output and a **0.15 ns, 110 mA spike on the falling edge** (asymmetry comes from the model's switch/ICC formula; the real device will not have a zero-width step). Treat the spike amplitude as an upper bound [?]; IBIS gives 0.36-0.43 ns edges and package L 0.95 nH / C_comp 9.4 pF, which limit the spike bandwidth to about 0.8 GHz. The IBIS file was used for these numbers (no native IBIS reader in ngspice; its I-V tables were not converted to a source).
* **Lumped AC sweep** (`netlists\tiny_tdr_acVCC.cir`, `..._ac3V3.cir`): VRM/ferrite/decaps with ESR/ESL [?] only for a sanity comparison with SIwave: VCC_DRV pin 0.25 / 7.6 ohm at 100 MHz / 1 GHz vs SIwave 0.17 / 5.1; +3V3 pin including the XIAO module capacitors 1.5 ohm at 100 MHz vs SIwave 1.02 (the module caps are not in the SIwave model).

## 3. Current budget per device

| Device / net | Static (datasheet) | Dynamic / peak (this study) | Source | Label |
|---|---|---|---|---|
| U2 SY58600U (VCC_DRV) | 45 typ, **65 max mA** | edge dI 16 mA (worst-case imbalance), 66.7 ps | DS p.3-4; model | [V]/[?] |
| U3 SN74LVC2G14 (VCC_DRV) | 10 uA max | 1 kHz/100 ns: mean 0.015 mA; **20 MHz: mean 7.8 mA**; plateau 14 mA; peak 110 mA spike (0.15 ns, ~18 pC per edge pair in tranA) | TI p.5/p.7; TI SPICE | [V]/[O] |
| VCC_DRV total (tranA, 1 kHz) | 65 + 0.01 mA | peak 139 mA (45 + 110 - overlap not assumed), dI sum 126 mA; mean 29..45 + 0.015 mA | `results\summary.json` | [O] |
| VCC_DRV total (tranB, 20 MHz, 50 %) | | mean 44.8 mA, RMS 47.3 mA (model baseline 29 mA is the steered low state), peak 139 mA; harmonics: 100 MHz 14.0 mA, 500 MHz 2.2 mA, 1 GHz 1.6 mA, 5 GHz 0.63 mA, 10 GHz 0.32 mA, 20 GHz 0.13 mA | `results\summary.json` | [O] |
| LEDs D1/D2 | about 2-3 mA each at 2.5 % duty | negligible | schematic R4/R16 1k, firmware LED slot 50 ms / 2 s | [?] |
| XIAO ESP32-C3, **Wi-Fi TX worst case** | | **335 mA peak**; RX 84 mA | ESP32-C3 DS Table 5-7 p.57 | [V] |
| XIAO, firmware as built (no radio) | CPU 80 MHz 17 mA (peripherals off) .. 22 mA (on); deep sleep 5 uA (+ module regulator/charger quiescent, not in the DS) | | Table 5-8/5-9 p.58 | [V] |
| **Board worst case** (3V3 LDO output) | | 335 mA + 65 mA + 10 mA (LEDs etc.) + 8 mA (U3 at 20 MHz) = **about 420 mA**; XC6210 is a 700 mA part [?] | sum | [?] |

Wi-Fi burst pattern used for dI: step 17 mA -> 335 mA in 100 ns [?] (OFDM symbol 4 us / 11 Mchip/s DSSS; PA ramp time is not in the datasheet). f_knee = 0.35/100 ns = 3.5 MHz. Beacon/TX repetition (about 100 ms, 1-2 ms bursts) only matters at < 1 kHz where the LDO/battery handle it.

## 4. Ripple budgets

Design choice [?]: AC ripple = 5 % of 3.3 V = 165 mV (half of the +-10 % window of SY58600U p.3 and ESP32-C3 Table 5-2 3.0..3.6 V; the other half is VRM tolerance and DC drop); tight case 3 % = 99 mV for the jitter-sensitive CML driver. VBAT: 5 % of 3.7 V = 185 mV [?]. The datasheets give no PSRR/jitter figure for the SY58600U supply, so the budget is a stated assumption.

## 5. Target impedance vs SIwave (flat Z = V x ripple / dI; SIwave base, `results\ztarget_vs_siwave.csv`, plot `results\ztarget_vs_siwave.png`)

| Pin (net) | Band | dI | Z_target 5 % / 3 % | SIwave max |Z| in band (at) | 5 % | 3 % |
|---|---|---|---|---|---|---|
| U2_VCC, U3_VCC (VCC_DRV) | 10 kHz-1 MHz, Q1 enable step | 65 mA (ICC max) | 2.54 / 1.52 ohm | 0.82 (50 kHz) | PASS | PASS |
| U2_VCC | 1 MHz-0.81 GHz, U2+U3 switching (IBIS edge band) | 126 mA | 1.31 / 0.79 ohm | 2.16 (0.81 GHz) | FAIL (5 % of samples above) | FAIL |
| U3_VCC | same | 126 mA | 1.31 / 0.79 ohm | 3.02 (0.81 GHz) | FAIL (10 %) | FAIL |
| U2_VCC / U3_VCC | 1 MHz-2.33 GHz (raw model spike) | 126 mA | 1.31 / 0.79 ohm | 15.6 / 19.6 (1.07 GHz) | FAIL | FAIL |
| U2_VCC | 2.33-8.75 GHz, U2 edges only | 16 mA (nominal imbalance 25 %: 41 ohm) | 10.3 / 6.2 ohm | 306 (8.71 GHz) | FAIL (41 % above) | FAIL |
| U1_3V3 (+3V3) | 10 kHz-3.5 MHz, Wi-Fi TX burst | 318 mA | 0.519 / 0.311 ohm | 0.080 (0.45 MHz) | PASS | PASS |
| U1_3V3 | 3.5-350 MHz, digital | 20 mA [?] | 8.25 / 4.95 ohm | 7.49 (132 MHz) | PASS (9 % margin) | FAIL |
| U1_VBAT | 10 kHz-1 MHz, Wi-Fi burst through battery path | 318 mA | 0.582 / 0.349 ohm | 0.687 (1 MHz); 0.22-0.23 at 10-100 kHz | FAIL at 1 MHz only | FAIL |
| U1_VBUS (VBUS_5V) | | | not evaluated: probed open in SIwave (no USB source/cable), XC6210 LDO input | | n/a | n/a |

Notes: (a) the VBAT row assumes the XIAO takes the radio current through BAT -> Q1 -> LDO when no USB is present [O, module schematic]; above about 1 MHz the 2.2 uF C40 on the module and the LDO shield the pin [?]; the 36 MHz 880 ohm SIwave peak is an artefact of the assumed battery lead, outside the band. (b) Above f_knee no device injects current, so no target is defined; the 3.2 GHz island mode (54 ohm at U2) and 8.7 GHz are EMC/coupling concerns, not supply-droop concerns, unless the U2 edge content is assumed (the U2-edge row).

## 6. Ripple voltage = SIwave complex Z x simulated current spectrum (`scripts\vripple_from_siwave.py`, `results\vripple.csv`)

Peak |v(t)| of IFFT(I(f)Z(f)), tranB (20 MHz train; tranA single 100 ns pulse is within 1 mV of it). "LPF" = first-order low-pass on the U3 current (none = raw TI model; 2.33 GHz = spike width; 0.81 GHz = IBIS 20-80 % edge). Budget 165 mV (5 %) / 99 mV (3 %). U2 pin value uses U2 current only for "own", sum of U2+U3 current for "total".

| Variant (SIwave v9b post-processing) | U2 pin own | U2 pin total, LPF 0.81 / 2.33 GHz | U3 pin own, LPF 0.81 / 2.33 GHz / none |
|---|---|---|---|
| base | 98 mV | 102 / 248 mV | 183 / 432 / 1740 mV |
| drv_add_100pF | 50 | 54 / 135 | 94 / 227 / 1711 |
| drv_add_1uF | 59 | 62 / 155 | 176 / 423 / 1727 |
| drv_damp_RC | 59 | 62 / 158 | 176 / 425 / 1728 |
| drv_combo (1 uF + 100 pF + RC at U3) | 39 | 45 / 108 | 53 / 138 / 1489 |

Reading: the U2 pin meets the 5 % budget in every variant for U2's own 16 mA edge (98 mV base, which also just meets the 3 % budget of 99 mV; 39-59 mV with the added capacitors). The **U3 pin fails the 5 % budget with the model's raw spike in all variants** (1.5-1.7 V because the unfiltered 0.15 ns spike has content to 20 GHz where the board impedance is 10-20 ohm): this number is dominated by the vendor model's ideal step and is not a prediction. With the IBIS-limited spike (0.81 GHz) only `drv_combo` (53 mV) and `drv_add_100pF` (94 mV, 3 % PASS) pass 5 %; the base board gives 183 mV (FAIL 5 %).

## 7. What the damping options achieve vs target (SIwave variants, flat targets; `results\summary.json` "variants")

* Flat 1.31 ohm target, band 1 MHz-0.81 GHz (IBIS edge): base U2 2.16 / U3 3.02; `drv_add_1uF` U2 **1.17 PASS** / U3 2.87; `drv_damp_RC` U2 **1.19 PASS** / U3 2.87; `drv_combo` 5.06 / 3.27 (its 100 pF anti-resonance at 0.5-0.6 GHz); `drv_add_100pF` 9.4 / 18.0 (anti-resonance); `fb_damped` U3 1.77 (best at U3, U2 2.06). **No option meets the flat 1.31 ohm at both pins**; the target is aggressive because it adds the worst-case 110 mA spike to the 16 mA edge at the same frequency.
* In the ripple (voltage) test the picture is different: **`drv_combo` is best (U2 45, U3 53 mV total, 0.81 GHz LPF) and passes 5 % at both pins**, `drv_add_100pF` second, 1 uF/RC alone leave U3 at 175 mV. That is because the 100 pF captures the spike charge (about 18 pC per edge, 18 pC / 165 mV = 107 pF) that 1 uF cannot (ESL).
* Resonance damping options of the SIwave report (edge via fence, island trimming, VBAT island removal) were not re-simulated and are not rated here [?].

## 8. Damping / design recommendations (updated)

1. **Isolate U3 from U2:** U3 is a 2-6 ns buffer, it does not need the 40 ps supply integrity of U2. Add 10 ohm in series with U3's VCC (0603) plus 100 nF/1 uF at U3 and 100 pF at pin 5 (budget for U3 can be 10 % because its timing sensitivity is small; propagation 2-6 ns [V]), keeping 4.7 uF+1 ohm damper on U3 as in SIwave rank 3. This removes the 110 mA spike from the U2 rail; U2 then needs only the 16 mA edge target (10.3 ohm, which the board meets up to ~0.8 GHz and fails only at the 1.07 GHz anti-resonance 15.6 ohm and 8.7 GHz 306 ohm).
2. **100 pF C0G at U2 pin 8 and U3 pin 5** (SIwave rank 1, the only measure that moves the 1-9 GHz peaks: U2 max 306 -> 98.6 ohm) and **1 uF at U2** (rank 2) together = `drv_combo`.
3. **XIAO 3V3 rail needs nothing added** for the 335 mA Wi-Fi burst (0.08 vs 0.52 ohm); the module's own 2.2 uF capacitors (not in SIwave) add margin. The digital band (7.5 vs 8.25 ohm at 132 MHz) is marginal: keep C9 10 uF + add 100 nF at the XIAO 3V3 pin if EMC testing shows 100-200 MHz noise [?].
4. **VBAT:** if the battery path carries the Wi-Fi burst, add 10 uF (0603/0805, 6.3 V X5R) from VBAT to GND at J1/U1.15: now there is no capacitor on VBAT (SIwave report section 2) and 0.69 ohm at 1 MHz exceeds the 0.58 ohm target. Not needed if the radio is never used in the product (firmware has no Wi-Fi).
5. Keep FB1 (BLM18 600R): removal makes U3 worse (SIwave rank 9; `fb_to_0R` 16.8 ohm).

## 9. What was not done / open points

* No measurement; U2 current behaviour is a worst-case imbalance assumption (no SY58600U SPICE model exists; the IBIS is derived [?]); the SY58600U supply sensitivity (PSRR/jitter) is not in its datasheet, so the 5 %/3 % budgets are assumptions.
* The TI model is a datasheet-generated behavioural model with an ideal step output; the 110 mA / 0.15 ns spike is model-dependent. Its charge (about 18 pC) is the more reliable quantity. A measured I_CC(t) of the real U3 (current probe or 1 ohm shunt on the board) would settle it.
* ESP32-C3 PA ramp time (100 ns), digital dI 20 mA / 1 ns edges and LDO bandwidth 1 MHz are assumptions [?]. XIAO internal supply architecture is from the Seeed v1.2 schematic file (battery power path), not from a datasheet.
* SIwave Z is board-level (lumped caps [?], no die/package decoupling of U2/U3); transfer impedance between U2 and U3 is not available (single-pin probes); VBUS not evaluated.
* IBIS I-V tables of U3 and SY58600U were not converted to ngspice sources (no native reader); only [Ramp], C_comp and [Package] were used as numbers.
* Not run: SIwave (existing Z used), HPC, instruments, git. No existing project files were modified.

## 10. Files

* Report: `D:\Ansys_proj\Tiny_TDR_RF\spice_pdn\REPORT_SUPPLY_CURRENT_ZTARGET.md`
* Scripts: `D:\Ansys_proj\Tiny_TDR_RF\spice_pdn\scripts\` (`ngspice_dll.py` reusable ctypes runner, `pdn_supply_current.py`, `vripple_from_siwave.py`, `convert_ti_model.py`, `test_ti_model.py`)
* Models/netlists: `...\spice_pdn\models\SN74LVC2G14_copy.cir` (vendor copy), `SN74LVC2G14_ngspice.cir` (converted), `...\spice_pdn\netlists\*.cir`
* Results: `...\spice_pdn\results\` (`summary.json`, `ztarget_vs_siwave.csv/.png`, `i_supply_*.csv/.npz`, `i_supply_waveforms.png`, `z_pdn_lumped_*.csv`, `vripple.csv/.json`)
* Library copy: `D:\Ansys_proj\KnowledgeBase_sim_tools\scripts\library\spice\tiny_tdr_supply_current\`
* Rerun: `cd D:\Ansys_proj\Tiny_TDR_RF\spice_pdn ; python -B scripts\pdn_supply_current.py --all ; cd .. ; python -B spice_pdn\scripts\vripple_from_siwave.py`
