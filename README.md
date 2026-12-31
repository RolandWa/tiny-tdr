# tiny-tdr
Time-domain reflectometery add-on for your oscilloscope

---

## Branch `feature/sy58600u-xiao-usb-tdr` – Tiny TDR with SY58600U driver and XIAO ESP32-C3 control

Status: **concept / planning** (no schematic, PCB or HFSS model of this variant exists yet).
Evidence labels: [V] verified from data, [O] observed, [?] unverified / to be checked against datasheets.

### Requirements

The binding list of project requirements (IDs R-PRD / R-ELE / R-MEC / R-PCB / R-SIM, known gaps) is in [REQUIREMENTS.md](REQUIREMENTS.md).

### Goal

A battery-powered, USB-controlled pulse source for time-domain reflectometry (TDR) with an
analysis bandwidth of **at least 20 GHz** and edge **rise times of about 20–50 ps** [?],
used together with an external sampling oscilloscope (the scope is the receiver).

Rule of thumb: BW ≈ 0.35 / t_r (10–90 %). t_r = 17.5 ps ↔ 20 GHz, t_r = 50 ps ↔ 7 GHz.
So the 20 GHz figure requires the **fast end** of the range (≈ 17–20 ps) from the whole chain
(driver + splitter + SMA + cable + scope), not only from the driver. The SY58600U edge rate
(datasheet t_r/t_f) must be checked first [?]; if the driver is slower than ~20 ps, the 20 GHz
target is not reachable and the requirement must be restated as "20–50 ps edge".

### Architecture

```
USB-C ──► XIAO ESP32-C3 ──► SY58600U (pulse/edge driver)
 │  (5 V, commands)  │  (GPIO trigger/enable)          │
 │                   │                                 ▼
 └─► LiPo charger    │                     passive resistive splitter
     (on XIAO BAT)   │                        (broadband, matched)
                     │                         │               │
                     │                      SMA out 1       SMA out 2
                     │                      (Würth)         (Würth)
                     │                      50 Ω load       monopole
                     │                      termination     antenna
```

* **Controller:** Seeed Studio XIAO **ESP32-C3** module, as in the sibling project
  `wireless-esp8266-dap` (`circuit_ESP32C3_Xiao\ESP32C3_Xiao_wireless_DAP.kicad_sch`, symbol
  `Seeed_Studio_XIAO_Series:XIAO-ESP32-C3-SMD`). The XIAO generates the control/trigger signals for
  the driver and **charges the Li-ion/LiPo cell** through its on-board charger (BAT pads).
* **Driver:** Microchip **SY58600U** (edge/pulse driver). Supply levels, input logic standard,
  output swing and edge rate to be confirmed from the datasheet [?]. The XIAO GPIO is 3.3 V CMOS and
  far too slow to be the edge source: it only sets the state/trigger; the fast edge comes from the
  SY58600U. Any level translation required between the GPIO and the SY58600U input is an open item.
* **Splitter:** passive resistive power splitter behind the driver (topology – 3×R "star"
  vs. 6 dB resistive – and values to be optimised in HFSS; ~6 dB loss per arm is expected for the
  matched 50 Ω resistive splitter) [?].
* **Outputs:** two **Würth Elektronik** SMA connectors: OUT1 edge-launch `60312202114307` (HFSS-optimised
  footprint `307_b0` from the AD8317 project) and OUT2 vertical `60312102114405` for the monopole, placed at
  the exact centre of the enclosure. Requirements, stackup (JLC04161H-3313 as AD8317), enclosure (Hammond 1590A)
  and the preliminary PCB: see `kicad_sy58600u\README.md`. Bandwidth rating of the connectors vs 20 GHz [?].
* **Power / control:** USB only – USB supplies the board and charges the battery; **commands are
  sent over USB** (USB-CDC serial of the ESP32-C3, simple ASCII command set, see below).

### Output configuration (mechanics)

| Port | Termination | Purpose |
|---|---|---|
| SMA 1 | **50 Ω resistor** fitted (terminator on the connector) | reference / matched output, TDR of a known load |
| SMA 2 | **monopole antenna** connected | radiated test in the anechoic chamber |

* The enclosure is **metal** and serves as the **counterpoise (ground plane)** of the monopole for
  anechoic-chamber tests. Therefore the enclosure must be bonded to the PCB GND with a defined,
  low-inductance connection (continuity audit required, see workspace rule §6), and the monopole
  length / counterpoise size must be part of the HFSS model.
* Mechanics (enclosure, SMA cut-outs, USB-C opening, battery bay, antenna mount) are designed
  after the electrical layout; fasteners per workspace standard (M3x10 DIN 912, recessed heads).

### Planned USB command interface (draft, to be refined)

ASCII over USB-CDC, one command per line, `\n` terminated, reply `OK` / `ERR <reason>`:

| Command | Function |
|---|---|
| `*IDN?` | identification string, firmware version |
| `PULSE:SINGLE` | one edge/pulse |
| `PULSE:FREQ <Hz>` | repetition rate of the pulse train (limits from driver/XIAO to be set) |
| `PULSE:WIDTH <ps\|ns>` | pulse width, if the driver circuit allows it |
| `OUT:ENABLE <0\|1>` | enable/disable driver output |
| `BAT?` | battery voltage and charge state |
| `STATUS?` | driver enable, temperature/fault flags |

### Simulation and optimisation (HFSS)

Design and optimisation are done with **Ansys HFSS** (and optionally Circuit/Q3D for the driver
interface); scripts and results live in the existing folders `hfss\`, `hfss_tdr\`, `circuit_hfss_fd\`,
`scripts\`, `hpc\`. Planned steps:

1. **Driver pulse source model** – SY58600U edge from datasheet / IBIS / S-parameters
   (if available) as the excitation (time-domain, 10–90 % rise 20–50 ps) [?].
2. **Layout of the fast path** – driver output → resistive splitter → two SMA launches:
   controlled-impedance (50 Ω) lines, via fences, ground stitching, connector launch footprint
   optimisation (pad/antipad, ground cut-outs) for flat response to ≥ 20 GHz.
3. **Splitter optimisation** – R values, footprint (0603 vs. smaller), parasitics; target
   S11/S22 < −15 dB (goal −20 dB) and S21 flat to 20 GHz [?]; TDR of the model (S-parameters → TDR
   by windowed FFT) to verify the 20–50 ps edge at the SMA.
4. **Port 1 with 50 Ω termination, port 2 with monopole** – model of the monopole over the metal
   enclosure counterpoise: input impedance, radiation pattern, effect of enclosure size/cavity
   resonances on the TDR trace.
5. **Enclosure effects** – housing resonances and coupling to the XIAO antenna / USB lines.
6. **Mandatory gates** (workspace rules): electrical continuity audit of the *built* model
   (`continuity_audit.json`), low-frequency check (|S21| > −0.5 dB for DC-continuous paths), path
   length gate for HPC; only then use results.

### Open items / decisions needed

* Confirm SY58600U datasheet figures: supply, input standard, output amplitude, t_r/t_f, max rate [?].
* Choose the Würth SMA part (≥ 20 GHz) and its recommended PCB footprint [?].
* Choose battery (LiPo capacity, protection) and charge current (XIAO ESP32-C3 default) [?].
* Level shifting / bias between XIAO GPIO and SY58600U input.
* Monopole length (tuning frequency band for the chamber tests) and counterpoise size.
* Firmware structure (Arduino-ESP32 vs. ESP-IDF, as in `wireless-esp8266-dap`).

### Repository layout (existing)

`kicad\` original TDR1 board, `eagle\`, `freecad\`, `hfss\`, `hfss_tdr\`, `circuit\`, `spice\`,
`scripts\`, `tests\`, `reports\` – the new variant will be added as separate folders/files on this
branch without overwriting the original TDR1 files.


## User how-to
`HOWTO_Tiny_TDR.md` / `HOWTO_Tiny_TDR.pdf` - two-page printable guide: button, LED blink-code table, low-battery alarm, USB commands. Firmware details: `firmware\README.md`.
