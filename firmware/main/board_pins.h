/*
 * board_pins.h - pin map of the Tiny TDR (Seeed XIAO ESP32-C3 + SY58600U driver)
 *
 * PURPOSE   Single place for every GPIO assignment. The map is FINAL (user decision,
 *           2026-12-31); do not change it without changing the PCB/schematic
 *           (D:\...\tiny-tdr\kicad_sy58600u) and REQUIREMENTS.md first.
 * USAGE     #include "board_pins.h" in any firmware file. Plain integers only, so the
 *           header is also usable by host-side tests (no ESP-IDF include).
 * UNITS     GPIO numbers are ESP32-C3 GPIO indices. Levels are logic levels (0/1).
 * STATUS    Pin numbers: [V] against the Seeed XIAO ESP32-C3 pinout (D0=GPIO2 ... D5=GPIO7).
 *           Electrical behaviour of the external parts: [?] taken from the task brief,
 *           not measured.
 * STATE     No code, no side effects.
 */
#ifndef BOARD_PINS_H
#define BOARD_PINS_H

/* D0 = GPIO2: BTN_WAKE. Input. External 100 k pull-up to 3V3 on the PCB, button to GND,
 * so the pin is active LOW. Deep-sleep wake on LOW. GPIO2 is a strapping pin of the
 * ESP32-C3: do NOT enable the internal pull-down on it, and note that a pressed button
 * during the wake-up reset is seen by the boot-mode strapping logic [?] (see README). */
#define PIN_BTN_WAKE        2
#define BTN_WAKE_ACTIVE_LEVEL 0   /* logic level while the button is pressed */

/* D1 = GPIO3: VBAT_SENSE = ADC1_CH3. Battery divider 470 k / 470 k (VBAT/2) with a
 * 100 nF capacitor. Source impedance about 235 k (470k || 470k): the capacitor holds the
 * node, so we average many samples after a short settle. Read ONLY on demand. */
#define PIN_VBAT_SENSE      3
#define VBAT_ADC_CHANNEL    3     /* ADC1 channel index; GPIO3 = ADC1_CH3 on ESP32-C3 */
#define VBAT_DIVIDER_RATIO  2     /* VBAT = 2 * V(pin); from 470k/470k (1 % parts assumed) */

/* D2 = GPIO4: VBUS_SENSE. Input, HIGH when USB 5 V is present (resistor divider on the
 * PCB). Deep-sleep wake on HIGH, armed only when VBUS is LOW at sleep entry (otherwise
 * the device would wake immediately). */
#define PIN_VBUS_SENSE      4
#define VBUS_ACTIVE_LEVEL   1     /* logic level when USB is present */

/* D3 = GPIO5: DRV_EN_N. Output, ACTIVE LOW enable of the P-MOSFET that switches the
 * SY58600U supply. An external 100 k pull-up to 3V3 keeps the driver OFF when the pin
 * floats (reset, deep sleep). Firmware drives it HIGH at boot and holds it HIGH in deep
 * sleep (gpio hold). */
#define PIN_DRV_EN_N        5
#define DRV_EN_ACTIVE_LEVEL 0     /* LOW = driver supply ON */

/* D4 = GPIO6: PULSE. Output to the SY58600U input through 150 ohm series + 100 nF AC
 * coupling. Idle level LOW. The driver makes the fast edge, the GPIO only provides the
 * pulse timing (limits in tdr_limits.h). */
#define PIN_PULSE           6

/* D5 = GPIO7: LED_STATUS. Output, active HIGH, status LED visible through the lid. */
#define PIN_LED_STATUS      7
#define LED_ACTIVE_LEVEL    1

/* USB: the ESP32-C3 native USB-Serial-JTAG (GPIO18/19) is the command interface (CDC).
 * No UART. All other pins are left unconfigured. */

#endif /* BOARD_PINS_H */
