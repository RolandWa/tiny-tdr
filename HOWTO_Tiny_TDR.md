# Tiny TDR - quick how-to (print: 2 pages A4)

Firmware 0.2 · hardware rev B · all items marked [?] are not yet measured on the real device.

## 1. What it is
A pulse / square-wave source (SY58600U driver, two SMA outputs: OUT1 = 50 ohm load, OUT2 = monopole antenna).
Like the TBCG3-RN6 comb generator you pick a **fixed frequency with one button**, and the **status LED blinks the choice**.
USB-C powers and charges the device and carries the commands. The device **sleeps** to save the battery.

## 2. Waking up and the awake window
| Action | Result |
|---|---|
| Press the button, or plug in USB | Wakes up and opens the **awake window** (default **30 min**, settable 1 ... 240 min) |
| Window ends, or command `SLEEP` | Output off, deep sleep (with USB plugged in: output off, waits until USB is removed) |
| Wake-up | **Last configuration is restored**: frequency step, generator on/off, pulse frequency and width. A generator that was running **resumes by itself** |

A sleeping device cannot read USB bytes: plug USB in (or press the button), wait about 1 s for the port, then send commands.

## 3. Button (during the awake window)
| Press | Action |
|---|---|
| **Short click** | Generator off -> starts at the stored step. Generator on -> **next step** (1 kHz ... 20 MHz, then back to 1 kHz) |
| **Long press (1 s)** | Generator **off** (driver off) |
| The press that wakes the device | Only wakes it - not counted as a click |

Steps (1-2-5 series): 1k 2k 5k 10k 20k 50k 100k 200k 500k 1M 2M 5M 10M **20M** Hz. 50 MHz and 100 MHz are **not reachable** with
the ESP32-C3 (limit 40 MHz [?]). Output is a 50 % square wave. Every change is stored at once.

## 4. LED blink code (status LED D2) - the frequency
Code = **long flashes** (decade) · pause 0.5 s · **short flashes** (1 / 2 / 5) · pause 1.5 s · repeat.

| Freq | Long | Short | | Freq | Long | Short | | Freq | Long | Short |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 kHz | 1 | 1 | | 50 kHz | 2 | 3 | | 2 MHz | 4 | 2 |
| 2 kHz | 1 | 2 | | 100 kHz | 3 | 1 | | 5 MHz | 4 | 3 |
| 5 kHz | 1 | 3 | | 200 kHz | 3 | 2 | | 10 MHz | 5 | 1 |
| 10 kHz | 2 | 1 | | 500 kHz | 3 | 3 | | **20 MHz** | 5 | 2 |
| 20 kHz | 2 | 2 | | 1 MHz | 4 | 1 | | | | |

Rule: long = decade (1 = kHz, 2 = 10 kHz, 3 = 100 kHz, 4 = MHz, 5 = 10 MHz); short 1 / 2 / 3 = x1 / x2 / x5.
Example: 200 kHz = 3 long, 2 short. Long flash 0.3 s, short flash 0.1 s.

## 5. Other LED signals
| LED pattern | Meaning |
|---|---|
| 1 short flash every 2 s | awake, output off |
| 4 short flashes every 2 s | driver on (pulse train / `OUT:ENABLE 1`), generator off |
| Frequency code (section 4) | generator running |
| **Fast continuous blinking, 5 Hz** | **LOW BATTERY** (< 3.3 V [?]) - overrides everything; charge via USB |
| Dark | window over (waiting for USB removal) or sleeping |
| Second LED D1 ("driver on") steady | driver supply is on |

## 6. USB commands
Connect to the USB serial port (any baud rate); text lines ending with Enter; not case sensitive. Reply `OK`, a value or `ERR <reason>`.

| Command | Meaning |
|---|---|
| `*IDN?` | identification and firmware version |
| `GEN:STEP <1..14>` / `GEN:STEP?` | select / read generator step (`GEN:STEP?` -> `10,1000000`) |
| `GEN:ON` / `GEN:OFF` | generator on / off (same as the button) |
| `GEN:TABLE?` | list of steps (15 = 50M, 16 = 100M marked NA) |
| `PULSE:FREQ <Hz>` `PULSE:WIDTH <ns>` (+ `?`) | pulse train settings, 10 Hz ... 1 MHz, 25 ns ... 100 us |
| `PULSE:SINGLE` | one pulse (needs `OUT:ENABLE 1`) |
| `PULSE:START` / `PULSE:STOP` | continuous pulse train |
| `OUT:ENABLE <0/1>` / `OUT:ENABLE?` | driver supply on / off (20 ms start-up delay) |
| `AWAKE:TIME <1..240>` / `?` | awake window in minutes (stored) |
| `AWAKE:LEFT?` / `AWAKE:EXTEND` | seconds left / restart the window |
| `SLEEP` | go to sleep now |
| `BAT?` / `STATUS?` / `SYSTEM:ERROR?` | battery in mV / status line / last error |

Example session: `GEN:STEP 9` (500 kHz) -> `OK`, `GEN:ON` -> `OK`, `AWAKE:TIME 120` -> `OK`, `SLEEP`.
After the next wake-up the 500 kHz generator starts again by itself.

## 7. Good to know
* Never connect OUT1/OUT2 to a source; OUT1 is terminated with 50 ohm, OUT2 radiates into the monopole.
* Below about 10 kHz the AC-coupled input may distort the square wave (droop) [?]. Edge speed of the generator output follows the XIAO GPIO, not the 20-60 ps of the driver [?].
* Charging: plug USB-C (XIAO charger, about 100 mA [?]); the battery is under the PCB (JST PH).
* First use / problems: send `STATUS?` (`reset_reason`, `vbat_mV`, `gen`, `step`).
