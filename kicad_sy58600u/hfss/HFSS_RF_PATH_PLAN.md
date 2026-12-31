# HFSS check plan: Q_OUT -> resistive splitter -> J2 / J3 (R-SIM-4)

Status: **plan only, nothing solved** (2026-12-31). Evidence labels: [V] verified, [?] unverified.

## Question to answer
Does the path from the driver output (U2 pin 7, net `Q_OUT`) through the star splitter R7 / R8 / R10 (16.9 ohm each) and the 0R parts R9 / R11 to the SMA connectors J2 (edge-launch `307_b0`, 50 ohm terminated) and J3 (vertical 60312102114405, monopole) meet the bandwidth goal (R-PRD-2, 20 GHz), and which element limits it (splitter parasitics, 0402 pads, J3 footprint, or the known 307_b0 limit)?

## Model (reuse, do not rewrite)
- Board geometry: KiCad PCB `tiny_tdr_sy58600u.kicad_pcb` via IPC-2581 / EDB, tools in `D:\Ansys_proj\AD8317_RF_HFSS_KiCad\tools` (build, `audit_signal_continuity.py`, `stage_to_k.ps1`) and transition data in `D:\Ansys_proj\SMA_transitions`.
- Stackup JLC04161H-3313 (KB-6164 core + 3313 prepreg), materials from `Mechanical_Hardware_Database\MATERIAL_PARAMETERS_LAMINATES.md` (Dk/Df from the datasheet; label provenance in the report).
- Ports: lumped or wave port at U2 pin 7 (and pin 6 /Q with its 49.9 ohm load R6 as a separate port or fixed load), wave ports at J2 and J3 (J3 antenna end loaded with the monopole radiation boundary or a 50 ohm port for the conducted check).
- Include only the copper, 0402 pads and parts bodies of the RF path; omit XIAO, U3 and the slow circuits (document the simplification in the report, R-SIM-3).

## Order of work (laptop first, HPC only for the solve)
1. Continuity audit of the built HFSS model (rule 6, `continuity_audit.json` next to the project): Q_OUT-R7, R7-node, node-R8-R9-J2 pin, node-R10-R11-J3 pin, J2/J3 shells-to-GND, 0R and resistor bodies touching pads (gap <= 0, solder modelled).
2. Local build and validation, no Analyze on the laptop; 10 MHz gate (|S21| > -0.5 dB for the 0R path, expected splitter loss 6 dB per arm: S21 ~ -6 dB at 10 MHz is the physical value, so the gate here is "no extra loss beyond the resistive split", [?]).
3. Staging and submission to HPC only on explicit user approval (coordinator).
4. Post-processing from Touchstone: S11 at the driver node, S21 / S31 (arm balance), S23 (isolation), TDR of the node (`hfss\tdr_from_sparams.py` in the KB), -3 dB bandwidth.

## Pass criteria (proposed, to be confirmed by the user [?])
| Item | Criterion |
|---|---|
| Matching at the driver node | S11 <= -15 dB to 20 GHz (R-PRD-2 goal); if only the 307_b0 limit of 13.8 GHz is reached, report which element limits it |
| Arm balance | `|S21| - |S31|` <= 1 dB to 20 GHz (user 2026-12-31) |
| Splitter loss | 6 dB +/- 0.5 dB per arm at low frequency (3 x 16.9 ohm star) |
| Isolation | S23 reported (a resistive star gives about -6 dB, not a design target) |
| Continuity | audit passes before any solve |

## Open points
- R-ELE-9: the SN74LVC2G14 buffer adds a faster-edged but 3.3 V full-swing source; the splitter and SMA path is excited by the SY58600U (400 mV CML), so the HFSS model starts at U2 pin 7. The buffer-to-driver input path (U3 -> R5 -> C3 -> U2 IN) is a slower signal path and is checked with the EMC Auditor rules and SPICE, not HFSS [?].
- The vertical SMA footprint (J3) is the stock Wurth one, not HFSS-optimised (REQUIREMENTS section 6).

## Addendum 2026-12-31: complementary output /Q (R-ROUT-11)

- Net `Net-(U2-/Q)` (U2 pin 6 -> short CPWG, one arc -> R6 49.9 ohm -> GND) is part of the RF path to analyse. Model v2 (job 4644) lacks it: build model v3 with BOTH driver outputs (pins 7 and 6) and the same 20 GHz criteria.
- Extra checks: coupling Q <-> /Q (pins 0.5 mm apart for ~1.5 mm), differential/common-mode behaviour, S11 at the R6 termination, length/skew of the /Q path vs Q_OUT -> splitter.
- Also changed since v2: standard 0.6/0.3 mm vias (fence offset 0.7 mm), arcs on RF corners, F.Mask opening over the RF path, L2 antipads under R7/R8/R10, THT battery socket.
