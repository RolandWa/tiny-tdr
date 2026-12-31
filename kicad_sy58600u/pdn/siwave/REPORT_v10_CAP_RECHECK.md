# v10: SIwave re-check of the SPICE capacitor set C11..C20 (no R20) with real pad placement

Date 2026-12-31. Board copy `D:\Ansys_proj\Tiny_TDR_RF\siwave\inputs\tiny_tdr_sy58600u.kicad_pcb` (state 7b66a33; the real board/schematic were not touched). Targets: `D:\Ansys_proj\Tiny_TDR_RF\spice_pdn\REPORT_SUPPLY_CURRENT_ZTARGET.md` (v3: 2 % ripple, Z_target/1.2 per band; the 1.3 % margin of the thin band is accepted by the user). Labels [V] verified in this run, [?] assumed.

## Verdict: NOT CONFIRMED

With the capacitors placed where 4+4 0201 pads physically fit (pad 1.3-2.1 mm from the IC pin pad), the combined U2+U3 spike band fails by a large factor (U2 4.7x, U3 10x the Z_target/1.2 limit), the U2 edge band and the +3V3 digital band also fail. The SPICE pass only holds if the capacitors act exactly at the pin (loop L ~ 0); the real placement behaves like about 0.5-1 nH of extra inductance per capacitor [V from the sweep below].

## Method [V]
* `scripts\place_caps.py` on the real copper (`results\window_geometry.json`): greedy search, rules in the script header (clearance 0.1 mm, pad gap 0.2 mm, same-net copper under pad 1, GND via 0.45 mm in the ground pad, U1 module body keep-out).
* New EDB `edb\tiny_tdr_pdn_ports_v10.aedb` (HF 1 MHz-20 GHz, 100 pts/decade discrete, 432 pts) and `edb\tiny_tdr_pdn_ports_v10lf.aedb` (10 kHz-20 GHz, interpolating) built from `tiny_tdr_full.aedb` by `scripts\build_siwave_pdn.py --caps-json results\placement_v10.json`: the 17 earlier ports plus 9 new ports (pad 1 of C11, C13..C20 as F.Cu SMD pads, each with its GND via(s) in the ground pad as port reference). 26 ports solved: logs `logs\siwave_run10.log`, `logs\siwave_run10lf.log` (completed, licence 3 free, no other session) [V]. v9 and earlier untouched.
* `scripts\check_v10.py`: Murata GRM033R61A225ME47 S2P (x0.5 derating [?]) at each 0201 port, 22 uF 0805 R-L-C [?], existing parts and VRM/battery as before, bands/targets imported from the SPICE script. Control case `spice_ideal_at_pin` (parts at the old pin ports) **reproduces the SPICE numbers (U2 0.413, U3 0.431 ohm; ripple 11.4 / 339.8 mV)** [V].

## Placement (board-centre-relative mm, centre = KiCad (150,100); `results\placement_v10.json`, plots `results\placement_v10_U2.png`, `_U3.png`, `_U1_3V3.png`)
4+4 0201 **do physically fit** around U2 and U3 on F.Cu (rule-based search, not a DRC [?]), but not on the pin pad: each cap pad 1 touches existing VCC_DRV copper 1.3-2.1 mm (pad edge) from the pin pad. Return via is in the ground pad (0.32 mm from pad 1 centre).

| Ref | Net | Target pin | Size | Pad 1 (x, y) | Pad 2 / GND via (x, y) | GND via(s) | Gap pad 1 to pin pad [mm] |
|---|---|---|---|---|---|---|---|
| C13 | VCC_DRV | U2.8 | 0201 | (-9.231, -7.700) | (-8.591, -7.700) | (-8.591, -7.700) | 1.31 |
| C14 | VCC_DRV | U2.8 | 0201 | (-10.061, -6.820) | (-10.061, -6.180) | (-10.061, -6.180) | 1.50 |
| C15 | VCC_DRV | U2.8 | 0201 | (-9.231, -7.100) | (-8.591, -7.100) | (-8.591, -7.100) | 1.67 |
| C16 | VCC_DRV | U2.8 | 0201 | (-12.761, -7.020) | (-12.761, -6.380) | (-12.761, -6.380) | 2.08 |
| C17 | VCC_DRV | U3.5 | 0201 | (4.738, -8.168) | (4.738, -8.808) | (4.738, -8.808) | 1.51 |
| C18 | VCC_DRV | U3.5 | 0201 | (5.308, -7.488) | (4.668, -7.488) | (4.668, -7.488) | 1.52 |
| C19 | VCC_DRV | U3.5 | 0201 | (5.308, -6.888) | (4.668, -6.888) | (4.668, -6.888) | 2.04 |
| C20 | VCC_DRV | U3.5 | 0201 | (7.238, -6.768) | (7.238, -7.408) | (7.238, -7.408) | 2.07 |
| C11 | +3V3 | U1.12 | 0805 | (32.600, 10.390) | (32.600, 12.290) | (33.050, 12.290); (32.150, 12.290) | 1.39 (short stub to +3V3 copper needed) |
| C12 | VBAT | U1.15 | 0805 | **no site** | - | - | - |

* U2.8 is at (-10.761, -8.400), U3.5 at (6.387, -9.388) relative mm. The 0201 pads need a plugged/filled via-in-pad at JLCPCB (0.45/0.2 mm via in a 0.46 x 0.40 pad) [?].
* **C12 cannot go at U1.15**: pin 15 and the F.Cu VBAT copper lie under the XIAO module body (box x 171.4-194.0, y 90.5-109.6 KiCad). For the check C12 was modelled at the existing J1 (battery connector) port instead (22 uF next to J1.1, outside the module); this keeps the VBAT band at 0.86.
* C11 (0805) sits just below the module edge next to C9; the +3V3 copper does not reach it, so a short stub track is required.

## Pass/fail per band (|Z| max in band vs Z_target/1.2; `results\v10_band_check.csv`, `v10_summary.json`)

| Pin | Band | dI | limit [ohm] | SPICE (at pin) | **v10 real placement** | Result |
|---|---|---|---|---|---|---|
| U2_VCC | 10 kHz-1 MHz | 65 mA | 0.846 | 0.504 | 0.504 (0.60x) | PASS |
| U2_VCC | 1 MHz-2.33 GHz spike | 126 mA | 0.437 | 0.413 | **2.052 (4.70x) @2.29 GHz** | **FAIL** |
| U2_VCC | 2.33-8.75 GHz edges | 16 mA | 3.438 | 1.684 | **9.076 (2.64x) @8.7 GHz** | **FAIL** |
| U3_VCC | 10 kHz-1 MHz | 65 mA | 0.846 | 0.503 | 0.503 (0.59x) | PASS |
| U3_VCC | 1 MHz-2.33 GHz spike | 126 mA | 0.437 | 0.431 | **4.348 (9.96x) @2.29 GHz** | **FAIL** |
| U1_3V3 | 10 kHz-3.5 MHz Wi-Fi | 318 mA | 0.173 | 0.052 | 0.050 (0.29x) | PASS |
| U1_3V3 | 3.5-350 MHz digital | 20 mA | 2.75 | 2.177 | **3.473 (1.26x) @148 MHz** | **FAIL** |
| U1_VBAT | 10 kHz-1 MHz Wi-Fi via BAT | 318 mA | 0.194 | 0.166 | 0.167 (0.86x, C12 at J1) | PASS (at ESR 0.15 ohm) |

Without the new caps (existing parts only): spike bands 30x / 37x, +3V3 digital 2.6x, VBAT 3.5x (FAIL) [V]. So the new set still helps by 6x-8x in the spike band, but not enough.

Ripple (transfer impedance, ngspice currents, limit 55 mV): U2 pin 51.0 / 54.8 mV (tranA/B) PASS marginally (SPICE-at-pin 11.4 / 15.4); U3 pin raw 110 mA spike 1431 / 1445 mV and with the IBIS-limited edge 183 / 188 mV **FAIL** (SPICE-at-pin 16.4 / 20.2 mV). The raw-spike U3 fail was already known (loop ~37 pH).

## Mounting-inductance equivalence (SPICE sensitivity re-done on this Z-matrix, worst band ratio vs Z_t/1.2)
Parts at the pin plus extra series L per capacitor: 0 nH 0.99 (U3 spike) | 0.1 nH 1.65 | 0.2 nH 2.24 | 0.5 nH 4.02 | 0.8 nH 5.93 | 1.0 nH 7.95. The real placement (U3 9.96, U2 4.70) corresponds to about 0.5-1.5 nH per capacitor, i.e. the 1.3-2.1 mm of copper between pin and cap pad, not the cap itself. Even with exact at-pin placement the margin is 1.3 % (0.99), so **no extra loop inductance is allowed** (about 0.05 nH would already lose the 1.2x margin; vs the 1.0x Z_target about 0.1 nH).

## What would have to change to confirm
* Cap pad 1 must touch (<= 0.3 mm from) the U2.8 / U3.5 pin pad; pads that fit are 1.3 mm or more away because the MLF-8 and SOT-23-6 surroundings are crowded. Options to test next in SIwave: shrink the count at each pin and place under the IC on B.Cu with a via from the pin (a through via is ~1.6 mm long: likely worse), or relax the target (e.g. accept the 1.0x Z_target and the IBIS-limited U3 spike), or add the capacitors at U2 only and isolate U3 (R20 was rejected by the user).
* The U3 raw 110 mA / 0.15 ns spike remains unreachable (loop ~37 pH).
* 8.7 GHz mode of the VCC_DRV island (9 ohm at U2 with caps in the real placement) vs 3.44 ohm limit.

## Not done / limits [?]
* No KiCad DRC of the proposed pads (rule search only); no stackup/pad-shape check of the via-in-pad; pad-to-stub track of C11 not modelled; the new pads were modelled as plain F.Cu rectangles, ports at pad 1 / ground via (0.32 mm apart), so the cap body is attached lumped via the Murata S2P (derating x0.5 at 3.3 V [?]).
* C12 position differs from SPICE (J1 instead of U1.15). Battery model 0.15 ohm + 100 nH [?]; module capacitors not counted.
* Low-frequency band edge (10 kHz-1 MHz) from the interpolating sweep.

## Files
* Report: `D:\Ansys_proj\Tiny_TDR_RF\siwave\REPORT_v10_CAP_RECHECK.md`. Results `D:\Ansys_proj\Tiny_TDR_RF\siwave\results\` (`placement_v10.json`, `placement_v10_*.png`, `v10_band_check.csv`, `v10_summary.json`, `v10_Z_*.csv`, `Z_v10_pins.png`, `window_geometry.json`). EDB/Touchstone `D:\Ansys_proj\Tiny_TDR_RF\siwave\edb\tiny_tdr_pdn_ports_v10.aedb`, `...v10.s26p`, `...v10lf.s26p`; logs `D:\Ansys_proj\Tiny_TDR_RF\siwave\logs\`.
* Scripts `D:\Ansys_proj\Tiny_TDR_RF\siwave\scripts\`: `dump_window_geometry.py`, `place_caps.py`, `build_siwave_pdn.py` (`--caps-json`), `check_v10.py`. Library copy `D:\Ansys_proj\KnowledgeBase_sim_tools\scripts\library\siwave\tiny_tdr_pdn\`.
* Rerun: `python -B scripts\place_caps.py ; python -B scripts\build_siwave_pdn.py --dst edb\<new>.aedb --start 1e6 --per-decade 100 --discrete --caps-json results\placement_v10.json` (then edit the `.exec` Touchstone name to `.s26p`, run `siwave_ng`), `python -B scripts\check_v10.py`.
