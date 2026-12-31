# SY58600U IBIS model (derived, approximate)

IBIS 4.2 model `sy58600u.ibs` of the Micrel/Microchip SY58600U (2.5/3.3 V CML line driver/receiver, MLF-8 2x2 mm) used as pulse driver on the Tiny TDR board. **Not a vendor model.** No official IBIS/SPICE model was found (Microchip product page, web search, `C:\Users\RWache\Downloads`, `...\Mrf data`; searched 2026-12-31) [O]. Siblings SY58601U/SY58602U were not checked for models beyond the same search.

## Sources
- Datasheet Rev C, Aug 2007 (M9999-082707): `datasheet\SY58600U_Downloads_copy.pdf` (copy of `C:\Users\RWache\Downloads\sy58600u.pdf`, identical Rev/date to the first download `datasheet\SY58600U_datasheet.pdf`).
- IBIS checker: `tools\ibischk7\win_64\ibischk7_64.exe` (v7.1.0, from `Downloads\ibischk710_win_64.zip`).

## Datasheet values used (page numbers are the printed pages 1-9)
| Item | Value | Page |
|---|---|---|
| Pinout | 1 IN, 2 VT, 3 VREF-AC, 4 /IN, 5 GND, 6 /Q, 7 Q, 8 VCC, EP GND | p.2 |
| Supply | 2.5 V +-5 % or 3.3 V +-10 %; Icc 45 typ / 65 max mA; abs max VCC -0.5..4.0 V | p.1, p.3 |
| Temperature | -40..85 C; thetaJA 93 C/W | p.3 |
| Input | 50 ohm to VT each (100 ohm diff), VIH VCC-1.6..VCC, min swing 0.1 V single/0.2 V diff, VREF-AC = VCC-1.2 V (0.5 mA max) | p.3 |
| Output | CML, VOH = VCC-10 mV typ, swing 325/400 mV (SE), 650/800 mV diff, ROUT 40/50/60 ohm | p.4 |
| Edges | tr/tf 20-80 % = 20/40/60 ps min/typ/max | p.4 |
| Delay | tpd IN-Q 70/125/220 ps; fmax 7 GHz clock / 10.7 Gbps | p.1, p.4 |
| Output stage | 50 ohm pull-up to VCC per pin, switched tail | p.5 Fig.2b |
| Terminations | 50 ohm to VCC per pin / AC-coupled 4c | p.9 Fig.4a-c |

Board use (schematic `..\tiny_tdr_sy58600u.kicad_sch`): AC-coupled single-ended input, /IN AC-grounded, VT tied to VREF-AC (datasheet Fig.3b), 3.3 V.

## Derivation of each section [?] = derived/approximate
- `[Pulldown]` low state: tail current I_TAIL = 0.400 V / (50 || 50 ohm) = 16 mA (13 mA for the 325 mV min column) with tanh(V/0.25 V) knee, plus the always-on 50 ohm pull-up. Topology from p.5, tail current and knee are [?].
- `[Pullup]` high state: only the 50 ohm pull-up to VCC (ROUT 40/50/60). The same resistor is included in both tables so IBIS superposition is exact. `[POWER Clamp]` is not used (checker warning W1500 otherwise).
- `[Ramp]`, `[Rising/Falling Waveform]`: dV = 0.6 x swing, 20-80 % = 40 ps typ (60 ps in the `min` column = slowest, 20 ps `max`); waveform is a linear edge, 66.7 ps 0-100 % into 50 ohm to VCC [?] (real edge shape unknown).
- `C_comp` 0.25 pF out / 0.15 pF in [?], `[Package]` R 0.14 ohm, L 0.6 nH, C 0.20 pF (min/max in file) [?]: R and C updated 2026-12-31 from Amkor DS572 p.1 (12Ld 3x3, nearest listed body; see section below), L estimate consistent with it; no SY58600U datasheet value.
- Input model: `Input` with Vinh/Vinl = VT +-50 mV (VT = VCC-1.2) [?]. `[Diff Pin]`: vdiff 0.1 V, skew 0 [?].
- `[Model Selector]`: `_3V3` and `_2V5` variants (voltage ranges from p.3).
- Not represented: IN-to-Q propagation delay (add 125 ps typ in the channel), jitter, 50 ohm input termination to VT (IBIS cannot reference VT).

## Validation
- `ibischk7_64 -numbered sy58600u.ibs`: 0 errors, 0 warnings, "File Passed" [V].
- `scripts\check_sim_sy58600u_ibis.py`: monotonic tables, DC swing into 50 ohm to VCC = 400 mV, waveform tr 20-80 = 40 ps, both supplies: PASS. **These checks are self-consistent only** (model built from the same numbers); they are not an independent validation. Compare with TDR measurements of the board before trusting amplitude/edge details [?].
- `sy58600u_tb.cir`: ngspice netlist of the same stage (not run; ngspice not installed).

## Use
- Ansys Electronics Desktop (Circuit/Nexxim): Add Model -> IBIS (`Tools > Import IBIS` / "IBIS Buffer"), select component `SY58600U`, pins 7/6 for Q//Q with `SY58600U_OUT_3V3`; for the input add explicitly 50 ohm from IN and /IN to VT (VT biased to VCC-1.2 V = VREF-AC; AC-coupled single-ended: /IN grounded via cap), because IBIS has no termination to VT. Not tested in AEDT [?].
- HyperLynx / PSpice (see `Downloads\How_to_Use_IBIS_Models_in_PSpice_5-15-2024.pdf`): import file as is; PSpice needs the model selector choice.
- KiCad/ngspice: use `sy58600u_tb.cir` or the `ibis2spice` conversion of the file.

## Open questions
1. Real I-V and edge shape: any Microchip IBIS/SPICE (ask Microchip support; SY58601U/SY58603U models?) or board TDR measurement to fit.
2. Package parasitic values from Amkor MLF-8 data.
3. Is the SY58600U die input capacitance / 50 ohm termination return (VT) behaviour needed at higher fidelity for the 20-80 ps edges?

## Package parasitics: origin and cross-check (added 2026-12-31)

**Origin of the values in `[Package]` (R 0.05 ohm, L 0.6 nH, C 0.15 pF, with min/max):** engineering estimates for a 2x2 mm 8-pin MLF made when the model was generated; they do NOT come from the SY58600U datasheet. The Micrel datasheet Rev C (`datasheet\SY58600U_Downloads_copy.pdf`) gives only the package outline (PDF page 10, "8-PIN ULTRA-SMALL EPAD MicroLeadFrame (MLF-8)") and thermal data (page 3: theta_JA 93 C/W, psi_JB 32 C/W); it has no L/C/R data. [V: searched all 10 pages for package text]

**Second source (independent, for verification):** Amkor MicroLeadFrame datasheet DS572, page 1, table "Electrical Performance, Simulated Results @ 2 GHz" (modeled data, JEDEC test boards; file date 2021-03-29):
`https://amkormarcomexternal.blob.core.windows.net/amkordotcom/wp-content/uploads/2018/02/MicroLeadFrame_DS572.pdf`

| Package | Lead | L (nH) | C (pF) | R (mOhm) |
|---|---|---|---|---|
| 12 Ld 3x3 | longest / shortest | 0.564 / 0.531 | 0.203 / 0.220 | 141.8 / 138.9 |
| 44 Ld 7x7 | longest / shortest | 1.766 / 1.194 | 0.326 / 0.289 | 315.1 / 234.5 |
| 64 Ld 10x10 | longest / shortest | 2.179 / 1.475 | 0.518 / 0.409 | 337.5 / 250.8 |

No 2x2 8-lead row exists (the smallest listed body is 3x3; the datasheet lists "Small MLF (less than 2 x 2)" only as an offering). Values are "dependent on specific die and wire configurations". [V: read from the PDF]

**Comparison with the estimate (smallest listed package, 3x3, as the nearest bound):**
- L: estimate 0.6 nH (0.4..0.9) vs 0.53..0.56 nH: consistent (slightly conservative).
- C: estimate 0.15 pF (0.10..0.25) vs 0.20..0.22 pF: same order; typ value could be raised to ~0.2 pF.
- R: estimate 0.05 ohm vs 0.14 ohm (2 GHz, includes skin effect): **the estimate is about 3x too low**; use 0.14 ohm typ (0.10..0.20) as an upper bound for the smaller 2x2 package [?]. Effect: 0.14 ohm in series with the 50 ohm load is a 0.3 % amplitude change (about 1 mV of 400 mV), negligible for the pulse shape.
- Third data point (search result, not opened in full): NXP IBIS for a small logic package lists R_pkg 0.038 ohm, L_pkg 0.57 nH (typ) [?]; supports the L value and shows IBIS R_pkg values are often DC-like and lower than the 2 GHz AC resistance.
- Not found: a 2x2 8-lead value from Amkor; request from Amkor or Microchip support remains the way to replace the estimate.

**Update 2026-12-31:** after the cross-check above, `PKG_R` was changed from 0.05 to 0.14 ohm and `PKG_C` from 0.15 to 0.20 pF (typ; min/max 0.10..0.20 ohm, 0.15..0.25 pF); L unchanged. Model regenerated with `scripts\make_sy58600u_ibis.py`; ibischk7 and `check_sim_sy58600u_ibis.py` re-run (see commit). Local copy of the Amkor datasheet: `datasheet\MicroLeadFrame_DS572.pdf` (fetched from the URL above, 4 pages, file date 2021-03-29).
