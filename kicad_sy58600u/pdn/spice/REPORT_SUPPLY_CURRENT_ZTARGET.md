# Tiny TDR supply currents, Z_target and capacitor design: v3 (no R20), with v2 and v1 summaries

Date 2026-12-31. **Current version: v3 (user decision: capacitors yes, R20 10 ohm isolation NO; U2 and U3 share VCC_DRV, FB1 unchanged).** Board `<repo>\kicad_sy58600u\tiny_tdr_sy58600u.kicad_sch/.kicad_pcb` not modified. No SIwave solve: existing Z-matrix reused (`D:\Ansys_proj\Tiny_TDR_RF\siwave\edb\tiny_tdr_pdn_ports_v8.s17p` + `..._v9.s17p`, report `D:\Ansys_proj\Tiny_TDR_RF\siwave\REPORT_PDN_RESONANCE.md`). Labels [V]/[O]/[?]; everything synthetic. SPICE = ngspice-46 from KiCad (`C:\Program Files\KiCad\10.0\bin\ngspice.dll`, `scripts\ngspice_dll.py`); the supply-current cases (U2 steering + TI SN74LVC2G14 model, spike 110 mA / 0.15 ns, 18 pC) were re-run first (`pdn_supply_current.py --all`, identical to v1/v2), then the Wi-Fi ngspice checks and the design search.
Assumptions as v2: ripple 2 % (VCC_DRV 66 mV, +3V3 66 mV, VBAT 74 mV [?]), 1.2x margin (|Z| <= Z_t/1.2, ripple <= 55 / 61.7 mV), real 110 mA spike, Wi-Fi 802.11b 335 mA / g 285 mA / n 276 mA (ESP32-C3 DS Table 5-7 p.57 [V], baseline 17 mA Table 5-8 p.58 [V]), VBAT-only operation, cell ESR 0.15 ohm + 100 nH [?] (0.2 ohm sensitivity).

## v3 result in six lines

1. **Without R20 the flat Z_target is met with 8 + 2 capacitors:** 4 x 2.2 uF 0201 at U2.8, 4 x 2.2 uF 0201 at U3.5 (Murata GRM033R61A225ME47, measured S2P [O]), plus the 22 uF 0805 at U1.12 (+3V3) and at U1.15 (VBAT) from v2. All 8 bands pass |Z| <= Z_t/1.2; the tightest is the combined U2+U3 spike band: U3 pin **0.431 vs 0.437 ohm (ratio 0.987, margin only 1.3 %)**, U2 pin 0.413 vs 0.437 (0.946).
2. **Minimum count (greedy search, `results_v3\design_summary.json`, `sensitivity_v3.json`):** 6 parts (3 + 3) leave the combined band at 1.215 x the limit (21 % above Z_t/1.2, 1.01 x Z_t itself); **8 parts (4 + 4) pass 1.2x; 10 parts (5 + 5) hold 1.5x only at ratio 1.003 (no better than 1.0)**. Higher margins need more than 10 parts at the pins: the pad space is the limit, not the model. Other values/dielectrics tried by the search (1 uF/0603 KEMET S2P, 100 nF/10 nF/1 nF/100 pF/10 pF in 0201/0402 incl. C0G, 4.7/10/22 uF): none beat the measured 0201 2.2 uF part (ESL about 0.23 nH); C0G values were never chosen.
3. **Time-domain ripple (transfer impedance, SIwave complex Z x ngspice currents):** U2 pin 119/123 mV as built -> **11.6 / 15.5 mV** (1 kHz-100 ns / 20 MHz train) PASS (limit 55); **U3 pin 1716/1745 mV -> 336 / 393 mV FAIL** for the raw 110 mA / 0.15 ns spike (needs <= 37 pH loop, physically unreachable: 0201 0.23 nH + SOT-23-6 about 0.95 nH [O]); with the spike limited by the IBIS edge (0.81 GHz) 16.7 / 20.5 mV PASS.
4. **Wi-Fi (unchanged by R20):** +3V3 pin 802.11b/g/n 16.6 / 14.0 / 13.6 mV (limit 55) PASS; VBAT pin 802.11b 55.2, n 45.0 mV (limit 61.7) PASS at ESR 0.15 ohm; **at ESR 0.2 ohm the VBAT band ratio is 1.11 (FAIL)**, ngspice lumped check 50.2 mV (VBAT) / 17.1 mV (+3V3).
5. **Robustness of the 8-part VCC_DRV set is poor against mounting inductance:** +0.1 nH extra loop inductance per capacitor -> worst ratio 1.65, +0.2 nH -> 2.24 (FAIL); stronger DC-bias derating (x0.35 instead of x0.5) changes nothing (0.987), the high-frequency band is inductance, not capacitance, limited. So the pass depends on the pad/GND-via layout reaching the SIwave-port loop (return vias 1.2-2.5 mm away are already in the model).
6. Compared to v2: no R20, the transfer impedance U3 -> U2 stays <= 15 mohm up to 2 GHz after the caps (as built 0.26 ohm at 0.5 GHz, 3.8 ohm at 1 GHz), so U2 pin ripple remains 12-16 mV even though both devices share the node; the price is 8 capacitors at the two pins instead of 5 + R20 and the U3 pin ripple is the same class as in v2 (not removable).

## v3 capacitor BOM (proposal, no R20)

| Ref | Value / package / type | Net | Placement | Count |
|---|---|---|---|---|
| C11 | 22 uF 0805 X5R 6.3 V (9 uF effective [?]) | +3V3 | U1.12 (XIAO 3V3), next to C9 | 1 |
| C12 | 22 uF 0805 X5R (10 V if cell charged to 4.2 V) | VBAT | U1.15 (XIAO BAT) / near J1 | 1 |
| C13-C16 | 2.2 uF 0201 X5R 10 V, Murata GRM033R61A225ME47 (S2P [O], derated x0.5 [?]) | VCC_DRV | on the U2.8 VCC pad, GND via in the cap ground pad | 4 |
| C17-C20 | 2.2 uF 0201 X5R 10 V, same part | VCC_DRV | on the U3.5 VCC pad, GND via in the cap ground pad | 4 |

Existing C2, C6, C7, C9, C10, FB1, Q1 unchanged. Files `results_v3\bom_v2.csv` (file name kept from the script), `design_summary.json`.

## v3 pass/fail (|Z| max in band as built -> with caps, limit Z_t/1.2; `results_v3\band_check_v2.csv`)

| Pin | Band | dI | Z_t/1.2 | as built | v3 final | ratio | 1.2x |
|---|---|---|---|---|---|---|---|
| U2_VCC | 10 kHz-1 MHz enable step | 65 mA | 0.846 | 0.821 | 0.504 | 0.60 | PASS |
| U2_VCC | 1 MHz-2.33 GHz U2 + U3 spike (0.524 ohm Z_t) | 126 mA | 0.437 | 15.64 | 0.413 | 0.95 | PASS (thin) |
| U2_VCC | 2.33-8.75 GHz U2 edges | 16 mA | 3.438 | 306 | 1.679 | 0.49 | PASS |
| U3_VCC | 10 kHz-1 MHz enable step | 65 mA | 0.846 | 0.820 | 0.503 | 0.60 | PASS |
| U3_VCC | 1 MHz-2.33 GHz U3 spike + U2 | 126 mA | 0.437 | 19.57 | 0.431 | 0.99 | PASS (thin, 1.3 %) |
| U1_3V3 | 10 kHz-3.5 MHz Wi-Fi 802.11b | 318 mA | 0.173 | 0.080 | 0.052 | 0.30 | PASS |
| U1_3V3 | 3.5-350 MHz digital | 20 mA | 2.75 | 7.49 | 2.23 | 0.81 | PASS |
| U1_VBAT | 10 kHz-1 MHz Wi-Fi via battery | 318 mA | 0.194 | 0.673 | 0.166 | 0.86 | PASS at ESR 0.15 ohm; FAIL (1.11) at 0.2 ohm |

|Z| at the pin, v3 final: U2 0.012 / 0.003 / 0.025 / 0.108 / 0.207 / 0.361 ohm and U3 0.012 / 0.003 / 0.027 / 0.111 / 0.211 / 0.379 ohm at 1 / 10 / 100 / 500 MHz / 1 / 2 GHz; U1_3V3 0.009 .. 4.9 ohm, U1_VBAT 0.013 .. 7.8 ohm (outside their bands above 350 MHz / 1 MHz).

Time domain (limit 55 mV; VBAT 61.7 mV): see item 3-4 above; `results_v3\vripple_v2.csv`.

## What remains failing / needs the layout

* **U3 pin ripple for the raw spike (336-393 mV)**: not removable at the board; U2 is protected by the capacitor set only if the mounting inductance stays at the SIwave-port level (item 5). If the real U3 spike is slower (IBIS 0.43 ns edge) the pin passes.
* **VBAT**: ESR <= 0.19 ohm cell requirement (capacitors cannot lower it).
* **Thin margins**: combined spike band 1.3 %, U2 8.7 GHz mode. Needs the SIwave re-check with the capacitors placed as proposed (via-in-pad GND, <= 0.5 mm) before the board edit: not done (user decision pending). If U3 should be isolated after all, v2 (R20) needs 5 capacitors + R20 and gives 1.14 ratio.
* Open: real cell ESR/lead, Wi-Fi burst length (300 us [?]) and edge (100 ns [?]), U3 spike realism, pad space for 4 + 4 0201 parts around U2 (MLF-8 2 x 2 mm) and U3 (SOT-23-6).

## Files (v3)

* Scripts `D:\Ansys_proj\Tiny_TDR_RF\spice_pdn\scripts\pdn_cap_design.py` (`--noiso` = v3), `v3_sensitivity.py`, `pdn_supply_current.py`, `ngspice_dll.py`; results `D:\Ansys_proj\Tiny_TDR_RF\spice_pdn\results_v3\` (`design_summary.json`, `bom_v2.csv`, `band_check_v2.csv`, `vripple_v2.csv`, `sensitivity_v3.json`, `z_v2_final.png`, `z_v2_*.csv`); netlists `...\spice_pdn\netlists\`.
* Rerun: `cd D:\Ansys_proj\Tiny_TDR_RF\spice_pdn ; python -B scripts\pdn_supply_current.py --all ; python -B scripts\pdn_cap_design.py --noiso ; python -B scripts\v3_sensitivity.py`
* Full v2 text (with R20): `D:\Ansys_proj\_ARCHIVE\2026-12-31_spice_pdn_report_v2_full_kept\Tiny_TDR_RF\spice_pdn\REPORT_SUPPLY_CURRENT_ZTARGET.md`; v1: `D:\Ansys_proj\_ARCHIVE\2026-12-31_spice_pdn_report_v1_superseded\`. Results v2: `...\spice_pdn\results_v2\`, v1: `...\spice_pdn\results\`.

## v2 summary (with R20; details in the archived full text)

Z_target tables, Wi-Fi budget, battery model and capacitor library are unchanged in v3 (2 % budget; Z_t: +3V3 Wi-Fi 0.208 ohm, digital 3.30 ohm, VBAT 0.233 ohm, VCC_DRV 0.524 ohm combined / 4.125 ohm U2 only / 0.600 ohm U3 spike). v2 design: 22 uF 0805 at U1.12 and U1.15, 2 x 2.2 uF 0201 at U2.8, **R20 10 ohm** in the U3 branch with 3 x 2.2 uF 0201 + 4.7 uF 0603 at U3.5; result: U2 pin ripple 18-20 mV, U3 pin raw spike 429-487 mV (FAIL, same cause), worst band ratio 1.14 (U3 spike band). Battery: the 36 MHz 880 ohm SIwave VBAT peak is the 100 nH lead against the island capacitance, real in battery-only use; as built the 802.11b burst gives 817 mV at VBAT.

## v1 summary (5 % budget, archived)

SIwave base Z failed the flat targets at VCC_DRV above 1 MHz; the v1 "total" ripple at the U2 pin used the self impedance with the summed currents and overestimated it (985-1064 mV; correct transfer-impedance value 119-123 mV as built).
