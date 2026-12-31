# Tiny TDR firmware (XIAO ESP32-C3, SY58600U pulse driver)

Simplified, power-optimised firmware for the Tiny TDR of branch `feature/sy58600u-xiao-usb-tdr`.
Hardware: `..\REQUIREMENTS.md`, `..\kicad_sy58600u\README.md`. Structure and C3 build approach
derived from `...\GitHub\wireless-esp8266-dap`, **without** CMSIS-DAP, WiFi, TCP, OpenOCD or gdb:
this build contains no WiFi and no Bluetooth.

Evidence labels: **[V]** verified (test / build result shown below), **[?]** unverified
(written but not executed on hardware, or an estimate). Nothing here was flashed or run on the target.

## Files

| File | Role |
|---|---|
| `main\board_pins.h` | final pin map (single place) |
| `main\tdr_limits.h` | all numeric limits/defaults, each documented |
| `main\cmd_parser.[ch]` | ASCII command parser + line assembler (pure C, host-tested) |
| `main\awake_logic.[ch]` | awake window, NVS abstraction, sleep decision, LED patterns (pure C, host-tested) |
| `main\pulse_calc.[ch]` | LEDC timing maths (pure C, host-tested) |
| `main\genmode.[ch]` | generator steps 1-2-5 (1 kHz .. 20 MHz), button short/long logic, LED blink codes, persistent configuration (pure C, host-tested) |
| `main\pulse.[ch]` | RMT single pulse, LEDC pulse train on GPIO6 (ESP-IDF) |
| `main\power.[ch]` | driver switch, VBUS/VBAT, light/deep sleep (ESP-IDF) |
| `main\app_main.c` | glue: USB CDC, window, sleep strategy (ESP-IDF) |
| `sdkconfig.defaults` | minimal config: no radio, 80 MHz, no console, size optimisation |
| `tests\test_host.c`, `tests\run_host_tests.ps1` | host unit tests |

## Pin map (final)

| XIAO | GPIO | Signal | Direction / notes |
|---|---|---|---|
| D0 | 2 | BTN_WAKE | input, external 100 k pull-up, button to GND, active LOW, deep-sleep wake on LOW; strapping pin, no internal pull-down |
| D1 | 3 | VBAT_SENSE | ADC1_CH3, VBAT/2 (470 k / 470 k, 100 nF), read on demand only |
| D2 | 4 | VBUS_SENSE | input, HIGH = USB present; deep-sleep wake on HIGH only if VBUS is LOW at sleep entry |
| D3 | 5 | DRV_EN_N | output, active LOW enable of the SY58600U supply switch; external 100 k pull-up = OFF; driven HIGH at boot and held HIGH in deep sleep |
| D4 | 6 | PULSE | output to the driver input (150 ohm + 100 nF); idle LOW |
| D5 | 7 | LED_STATUS | output, active HIGH |
| - | 18/19 | USB D-/D+ | USB-Serial-JTAG CDC = command interface (no UART) |

## Commands

ASCII, one command per line, `\n` terminated (`\r\n` accepted), case-insensitive. Reply: `OK`, a value, or `ERR <reason>`
(`syntax`, `unknown command`, `range`, `driver off`, `busy`, `window expired`, `hardware`). Numbers are plain unsigned integers.

| Command | Reply | Meaning |
|---|---|---|
| `*IDN?` | `tiny-tdr,TinyTDR,fw 0.1.0,built <date time>` | identification |
| `PULSE:SINGLE` | `OK` | one pulse of the set width (RMT, 25 ns resolution); needs `OUT:ENABLE 1` |
| `PULSE:FREQ <Hz>` / `PULSE:FREQ?` | `OK` / value | train repetition frequency, 10 .. 1 000 000 Hz [?] (default 1000) |
| `PULSE:WIDTH <ns>` / `PULSE:WIDTH?` | `OK` / value | pulse width, 25 .. 100 000 ns [?], must be shorter than the period (default 100) |
| `PULSE:START` / `PULSE:STOP` | `OK` | continuous train (LEDC) with the set freq/width; start needs the driver on; changes apply live |
| `OUT:ENABLE <0\|1>` / `OUT:ENABLE?` | `OK` / `0`,`1` | driver supply via DRV_EN_N; 1 waits 20 ms start-up delay before replying; 0 stops pulses first |
| `AWAKE:TIME <min>` / `AWAKE:TIME?` | `OK` / minutes | awake-window length, 1..240 (default 30), stored in NVS, applies to the next window |
| `AWAKE:LEFT?` | seconds | remaining time of the window (0 when over) |
| `AWAKE:EXTEND` | `OK` | restart the window from now (length = `AWAKE:TIME`, never more than 240 min from now); also reopens a closed window while USB is present |
| `SLEEP` | `OK` | close the window, driver off, then deep sleep (or idle while USB is present) |
| `BAT?` | mV | battery voltage (ADC, on demand) |
| `STATUS?` | `awake_left=1790 out_enable=1 pulse_state=running vbus=0 vbat_mV=3987 reset_reason=wake_button` | one-line state (`vbat_mV=NA` if the ADC failed) |
| `SYSTEM:ERROR?` | `0,No error` or `<code>,<text>` | last error, cleared by reading |

Example session:

```
> *IDN?            < tiny-tdr,TinyTDR,fw 0.1.0,built Dec 31 2026 12:00:00
> OUT:ENABLE 1     < OK
> PULSE:WIDTH 250  < OK
> PULSE:FREQ 10000 < OK
> PULSE:START      < OK
> AWAKE:LEFT?      < 1783
> SLEEP            < OK
```

Limits of frequency and width come from the ESP32-C3 peripherals (LEDC 14-bit, 80 MHz clock; RMT 40 MHz tick). A slow
GPIO edge (ns) goes through 150 ohm + 100 nF into the driver; maximum useful frequency/width are **not measured [?]**.
At 1 MHz the LEDC duty resolution is 6 bit (width granularity about 15.6 ns); the width actually produced is quantised.

## Power model (design goal: minimum battery drain)

* **No radio** (no WiFi/BT in the build), **CPU 80 MHz** (lowest option without power management; pulse timing uses RMT/LEDC, not
  the CPU), no console on UART/USB (the CDC carries only the protocol), peripherals are created on demand and deleted after use
  (ADC, RMT), ADC only on `BAT?`/`STATUS?`/wake/`OUT:ENABLE 1`.
* **Idle = deep sleep**: driver supply off (DRV_EN_N held HIGH), PULSE and LED held LOW. Wake sources: BTN_WAKE LOW;
  VBUS_SENSE HIGH only if VBUS was LOW at sleep entry. Held-low button at sleep entry wakes immediately (harmless).
* **Awake window**: every wake/boot opens a window of `AWAKE:TIME` minutes (default 30, 1..240). Commands do not extend it;
  only an explicit `AWAKE:EXTEND` restarts it. At the end: pulses stopped, driver off, outputs low, deep sleep.
* **VBUS present at window end** (or `SLEEP` while on USB): deep sleep with VBUS wake armed is not possible (it would wake
  at once) and VBUS wake cannot be armed while VBUS is high. The firmware therefore stays awake in a low-power idle (driver off,
  LED off, USB CDC alive, 50 ms loop blocked in the USB driver) and enters deep sleep as soon as VBUS disappears. Commands
  other than `AWAKE:EXTEND`/queries are rejected with `ERR window expired`/`driver off` in this state.
* **Battery, no USB** (no host can talk to the device): while nothing runs and the driver is off, the CPU uses timed light
  sleep and only wakes for LED flashes (2.5 % duty, one 50 ms flash per 2 s) or when VBUS appears [?]. With the driver on or a
  pulse train running, the 50 ms loop is used instead (LEDC stops in light sleep).
* LED: see `..\HOWTO_Tiny_TDR.md` (printable, 2 pages). Awake = 1 flash/2 s; driver on = 4 flashes/2 s; generator on = blink code of the step (long flashes = decade, short flashes = 1/2/5); **low battery (< 3300 mV [?]) = continuous 5 Hz alarm**, overrides everything; window closed = off.
* Hardware note: the VBAT divider (470 k + 470 k) draws about 4.5 uA at 4.2 V continuously [calculated, not measured]; only a
  switchable divider would remove it.
* **No current figures are given: nothing was measured.** Expected deep-sleep current of the XIAO module is dominated by the
  on-board regulator/charger, not by the ESP32-C3 [?].

### Important limitation (honest statement)

A deep-sleeping ESP32-C3 **cannot receive bytes over USB**. "Wake by a USB command" is realised as **wake by USB plug-in (VBUS
HIGH) followed by commands** (or by the button). The USB-Serial-JTAG peripheral **re-enumerates after every wake** (the host sees a
new CDC device; the port may disappear and reappear, so the host software must reconnect and retry the first command). Without USB
power there is no host, so on battery the awake window is only useful for a pulse train or button-driven use started before; a
button-triggered stand-alone mode is not implemented (open question 2).

## Build, flash and debug (WSL Ubuntu + Windows scripts)

ESP-IDF lives in **WSL Ubuntu** (`~/esp/esp-idf` = v6.1-dev, esp32c3 tools installed). The firmware needs IDF 5.x or newer
(`esp_adc`, `rmt_tx`); IDF v4.4.2 (used by the wireless project) cannot build it.
Scripts (run on Windows from `firmware\`; pattern taken from `wireless-esp8266-dap\build_WSL.py`):

| Script | Purpose |
|---|---|
| `python build_wsl.py [--clean] [--release] [--idf v4.4.2]` | rsync to `~/tiny_tdr`, `idf.py set-target esp32c3 build` (Debug by default), merged image `build_out\tiny_tdr_full.bin` |
| `flash_tiny_tdr.bat [COMx]` | esptool `write_flash 0x0` of the merged image (changes the board; hold BOOT if no port appears) |
| `monitor_tiny_tdr.bat [COMx] [--send "STATUS?"] [--seconds N]` | serial log / command console over USB-CDC |
| `detect_port.py` | prints the COM port of an Espressif device (VID 0x303A) |

Build verified 2026-12-31: Debug, IDF v6.1-dev, 236.8 kB image [V]. Flash and on-target behaviour not yet tested [?].
IDF 6.x needed three source changes (explicit `esp_driver_*` components in `main\CMakeLists.txt`, `rmt_copy_encoder_config_t ec = {}`,
field-wise `rmt_symbol_word_t`, deep-sleep GPIO wake renamed to `esp_sleep_enable_gpio_wakeup_on_hp_periph_powerdown`).

## Tests

```
powershell -NoProfile -File "<repo>\firmware\tests\run_host_tests.ps1"
```

Compiles `cmd_parser.c`, `awake_logic.c`, `pulse_calc.c` with MSYS2 gcc 16.2.0 (`C:\msys64\ucrt64\bin\gcc.exe`,
`-std=c99 -Wall -Wextra -Werror`) and runs `tests\test_host.c` against fake hardware operations.
Covered: every command, case-insensitivity, range/syntax/unknown/busy/driver-off/window errors, `SYSTEM:ERROR?`,
line assembler (CRLF, overflow), awake limits 1..240, default 30, NVS persistence (missing, corrupt, save failure), window
arithmetic and `AWAKE:EXTEND`, VBUS sleep decision, LED patterns, LEDC maths.

## Status

| Item | Status |
|---|---|
| Command parser, line assembler | [V] host test: 204 checks, 0 failed, exit code 0 (2026-12-31) |
| Awake-window logic (1..240, default 30, persistence, extend, sleep decision, LED) | [V] same test run |
| LEDC maths (`pulse_calc`) | [V] same test run (arithmetic only) |
| ESP-IDF build (`idf.py build`) | [?] not possible: ESP-IDF not installed |
| `sdkconfig.defaults` option names | [?] written from memory of ESP-IDF 5.x, not validated by a build |
| RMT single pulse, LEDC train on GPIO6 | [?] untested; achievable width/frequency limits are estimates |
| Deep sleep, GPIO hold, per-pin wake levels, wake on BTN/VBUS | [?] untested |
| GPIO2 (strapping pin) pulled LOW by the button during the wake reset | [?] may interfere with boot-mode strapping; check on the bench |
| VBAT ADC accuracy (235 k source, 100 nF, curve-fitting calibration) | [?] unverified |
| Light sleep on battery, `esp_timer` continuity across light sleep | [?] untested |
| Driver start-up delay 20 ms | [?] estimate |
| Any current consumption figure | none: not measured |

## Open questions

1. Is a command source needed on battery without USB? (Currently the window then only keeps a running train alive.)
2. Should a short button press during the window start/stop a stored pulse train (stand-alone mode)?
3. Maximum useful frequency/width of the XIAO GPIO edge into the SY58600U input network: needs a bench measurement.
4. Low-battery threshold (3300 mV) and whether `OUT:ENABLE 1` should be refused below it.

## Generator mode, button and persistent configuration (added 2026-12-31, fw 0.2.0)
* Model: TBCG3-RN6 (`..\TBCG3-RN6_Manual.pdf`: fixed comb frequencies chosen by a switch, power-on and low-battery LED). Here: 14-step 1-2-5 series 1 kHz .. **20 MHz (maximum, user decision 2026-12-31)**; 50/100 MHz would need an external clock source (LEDC limit about 40 MHz [?]); 50 % square wave from LEDC (`pulse_start_square`).
* Button (D0, awake window only): short click = generator on at the stored step, then next step (wraps 20 MHz -> 1 kHz); long press (1 s) = generator off; the press that woke the device is ignored.
* Commands: `GEN:STEP <1..14>`, `GEN:STEP?` (`10,1000000`), `GEN:ON`, `GEN:OFF`, `GEN:TABLE?`; `STATUS?` now ends with `gen=<0|1> step=<n>`. While the generator is on, `PULSE:SINGLE` / `PULSE:START` return `ERR busy`; `OUT:ENABLE 0` also stops the generator.
* **Last known configuration** (user requirement): NVS blob `tdr/cfg` = {generator step, generator on/off, `PULSE:FREQ`, `PULSE:WIDTH`}, written on every change (rare, human-driven, so flash wear is negligible), validated on load (wrong version/size/values -> defaults, default step 10 = 1 MHz, generator off). After wake-up (button or VBUS) it is restored and **a generator that was on resumes automatically**; the awake window length is stored separately (`tdr/awake_min`). The end of the window / `SLEEP` does not clear the on-flag.
* Battery re-checked every 10 s; light sleep is not used while the button is held or the battery is low.
* Tests: `tests\run_host_tests.ps1` -> 443 checks, 0 failed (steps, LEDC 50 % duty maths, unique blink codes with correct flash counts, button FSM, config sanitising, GEN commands). **ESP-IDF code (`app_main.c`, `pulse.c`, `power.c` changes) is not compiled** [?]; LEDC above 10 MHz, LEDC frequency accuracy at 1 kHz (fractional divider) and AC-coupled low-frequency behaviour are unmeasured [?].
