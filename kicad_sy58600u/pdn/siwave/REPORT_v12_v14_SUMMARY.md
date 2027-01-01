# PDN study: SIwave checks v12 - v14 (real decoupling placement), summary and lesson

Date 2027-01-01. Language: English. Tools: SIwave 2026 R1.4 (27-port SYZ, 10 kHz-20 GHz, 200 points/decade, about 75-90 s per solve), capacitor models and Z_target from the SPICE study (`../spice/REPORT_SUPPLY_CURRENT_ZTARGET.md`, ngspice from KiCad). Evidence labels: [V] verified from solver or board data, [?] model assumption. The full per-run reports, scripts and large Touchstone/EDB files stay in the local working folder (not in git); this file keeps the conclusions.

## Key lesson: inductance matters, not capacitance

For the U3 (SN74LVC2G14) current spike, limited by the IBIS edge to the band 1 MHz - 810 MHz, the board impedance at the top of the band (804 MHz) is a **pure inductive rise**: there is no plane resonance there to move, and the loop inductance seen by the pin sets |Z| = omega x L_eff.
- Effective loop inductance at 804 MHz, v14: U3 0.276 nH (nearest-GND-via port reference) to 0.352 nH (pin-port reference); needed 0.259 nH for the 5 % ripple tier and 0.104 nH for the 2 % tier [V, model caps]. The 2 % tier is not reachable with discrete 0201 capacitors on this stack.
- **Adding capacitance does not help:** doubling the U3 capacitor sites gave 3.53x -> 3.38x of Z_target(2 %), tripling 3.33x; adding 100 pF or 10 nF C0G 0201 changed it by only -0.06 to -0.14 (units of the 2 % target) [?, lumped what-if on the solved matrix].
- **Shortening the loop helps:** taking 0.1 nH out of each U3 capacitor loop gives 2.46x (PASS at 5 % in the nearest-GND-via convention); in the pin-port convention about 0.4 nH is needed [?].
- What actually improved the result between v13 and v14 was the IC pin vias (GND via in the U3 pin 2 pad and VCC_DRV via in the U3 pin 5 pad), not the capacitors: with no new capacitors the U3 spike also fell from 8.45x to 7.49x.
- Per-capacitor loop inductance is set by the GND-via distance and the layer change, not by pad-to-pin distance: B.Cu capacitors with the GND via 1.4-1.9 mm away are the worst (0.55-0.67 nH), F.Cu capacitors with the via 0.9-1.1 mm away the best (0.38-0.48 nH).
- Design rule: for fast-edge spike bands, optimise the loop (pin -> capacitor pad -> GND via -> plane), i.e. via-in-pad or a GND via within 0.5 mm of each capacitor GND pad, capacitors on the same layer as the IC; do not add more capacitance.

## Criteria used (project decision)

Ripple 2 % of the rail, and if not met 5 %; margin 1.0x on both tiers; only the pulse/spike bands and the low-frequency bands count; the assumed 0.81-8.75 GHz edge band and the Wi-Fi bands are informational (no radio is ever enabled). Budgets: 66 mV / 165 mV on 3.3 V.

## Results (ratio of max |Z| to the 2 % target; "x of 5 %" = ratio to the 5 % limit)

Two port-reference conventions were compared in the same run because the builder's choice of the nearest free GND via alone moved results by up to 19 % without any real change: (a) capacitors first (nearest free GND via), (b) IC pin ports first.

| Band | v12 (a) / (b) | v13 (a) / (b) | v14 (a) / (b) |
|---|---|---|---|
| U2 and U3 enable step | 0.50 / 0.49 PASS at 2 % | same | same |
| U2 spike 1-810 MHz | 2.00 PASS at 5 % / 2.78 (1.11 of 5 %) | 2.39 PASS at 5 % / 2.70 | 2.34 PASS at 5 % / 2.63 (1.05 of 5 %) |
| **U3 spike 1-810 MHz** | **2.98 (1.19 of 5 %)** / 2.98 | **3.53 (1.41 of 5 %)** / 3.03 (1.21) | **2.66 (1.07 of 5 %)** / 3.39 (1.36) |
| +3V3 digital 3.5-350 MHz | 1.18 PASS at 5 % | 1.18 / 1.16 | 1.18 / 1.15 |
| +3V3 and VBAT Wi-Fi bursts (informational) | 0.24 / 0.71 PASS at 2 % | same | same |

U3 pin ripple vs 165 mV (5 %): v12 223-228 mV, v13 224-230 mV (pin-first 197-203 mV), v14 174-180 mV (a) and 218-223 mV (b): FAIL in every variant (1.06-1.39x). U2 ripple 76-94 mV: PASS at 5 %. Control with capacitors exactly at the pins: U3 16-20 mV, PASS at 2 %. Verdict: **the U3 spike band misses the 5 % tier by 1.07x-1.36x depending on the convention** (truth lies between (a) and (b) [?]); the remaining gap is 0.017 nH (a) to 0.093 nH (b).

## Board facts behind the runs (board SHA-256 in each case)

- v12 = v11 board EE71B0EA...ABCA; v13 = 03A551AB...0357 (C13-C15 and C17-C20 moved); v14 = 3703807F...D675 (commit 5575195: GND via in the U3 pin 2 pad and VCC_DRV via in the U3 pin 5 pad, C10 moved between U3 pins 5 and 2, C18 0.57 mm from U3.5). No GND via-in-pad under C13-C20 in v14 (nearest GND via 0.54-1.90 mm).
- Continuity [V]: KiCad DRC 0 unconnected items; all 27 ports on their intended nets; 0 floating islands; all 146 GND vias span F.Cu to B.Cu (the 67 "not full-span" instances in v13 were component GND pads, not vias).
- Resonances unchanged by the placement: +3V3 pour first mode 0.646 GHz, VBAT island 0.944 GHz, VCC_DRV island 2.95 / 5.19 / 5.37 / 9.66 GHz. These are cavity modes that capacitors do not move; the U3 pin-with-capacitors peaks shifted to 7.59 and 9.44 GHz (informational).

## Next levers if the 5 % tier must be met (not done, board unchanged) [?]

1. GND via within 0.5 mm of the C17/C18 GND pads, or move C17/C18 to F.Cu like C19/C20; GND via-in-pad under each U3 capacitor (0201 pad needs a micro via, check the fab's via-in-pad/filled-via capability).
2. Structural: VCC_DRV is on In2, 1.265 mm of core below the F.Cu pins; a local VCC_DRV patch on In1 under U3 or a thinner board shortens the vertical path (the JLC04161H-3313 stack has no prepreg thinner than 0.0994 mm; a thickness change needs an RF line re-check).
3. Not useful: more or larger capacitance (see the key lesson).
