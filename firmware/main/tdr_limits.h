/*
 * tdr_limits.h - numeric limits and defaults of the Tiny TDR firmware (pure C, no ESP-IDF)
 *
 * PURPOSE   All tunable constants in one place, each with meaning, unit, origin and
 *           effect of a change (workspace rule: every constant documented).
 * USAGE     #include "tdr_limits.h". Used by the command parser, the pulse maths, the
 *           awake-window logic and (via those) the ESP-IDF glue code and the host tests.
 * STATUS    Limits marked [?] are engineering estimates from the ESP32-C3 peripherals,
 *           NOT measured on the board. Awake-window limits are a user requirement [U].
 */
#ifndef TDR_LIMITS_H
#define TDR_LIMITS_H

/* ---- Pulse repetition frequency (PULSE:FREQ) --------------------------------------- */
/* Minimum repetition frequency [Hz]. LEDC with 14-bit duty and an 80 MHz clock cannot go
 * below about 4.8 Hz (clock divider limit); 10 Hz leaves margin. [?] Raise to forbid
 * very slow trains; lowering below 5 Hz makes ledc_timer_config() fail. */
#define TDR_FREQ_MIN_HZ        10u
/* Maximum repetition frequency [Hz]. At 1 MHz LEDC has only 6 bits of duty resolution
 * (80 MHz / 1 MHz = 80 counts), i.e. about 15.6 ns width granularity. Higher values are
 * limited by the GPIO slew through 150 ohm + AC coupling, not by the peripheral. [?] */
#define TDR_FREQ_MAX_HZ        1000000u
/* Default repetition frequency [Hz] after boot (arbitrary, TDR-typical 1 kHz). */
#define TDR_FREQ_DEFAULT_HZ    1000u

/* ---- Pulse width (PULSE:WIDTH) ------------------------------------------------------ */
/* Minimum pulse width [ns]. One RMT tick at 40 MHz (25 ns) is the single-shot resolution;
 * LEDC gives 12.5-25 ns. Below ~25 ns the XIAO GPIO output (rise/fall of several ns plus
 * the 150 ohm / 100 nF input network) will not reach full swing. [?] */
#define TDR_WIDTH_MIN_NS       25u
/* Maximum pulse width [ns] = 100 us. RMT symbol limit is 32767 ticks (about 819 us at
 * 25 ns); longer pulses also droop through the 100 nF AC coupling. [?] */
#define TDR_WIDTH_MAX_NS       100000u
/* Default pulse width [ns] after boot (arbitrary starting point, 4 ticks). */
#define TDR_WIDTH_DEFAULT_NS   100u

/* ---- LEDC / RMT hardware numbers ---------------------------------------------------- */
/* LEDC source clock [Hz]: APB clock of the ESP32-C3 (80 MHz at 80 or 160 MHz CPU). */
#define TDR_LEDC_CLK_HZ        80000000ull
/* Largest LEDC duty resolution [bit] supported by the ESP32-C3 timer (14). */
#define TDR_LEDC_MAX_BITS      14u
/* RMT tick rate [Hz] for single pulses: 40 MHz = 25 ns tick; reachable from XTAL (40 MHz)
 * and from PLL_F80M (divider 2). */
#define TDR_RMT_RES_HZ         40000000u

/* ---- Driver supply ------------------------------------------------------------------ */
/* Delay between switching the driver supply on and the first allowed pulse [ms].
 * Covers the P-MOSFET turn-on and the supply decoupling of the SY58600U. Estimate, not
 * measured [?]. Too short: first pulses distorted; too long: only wastes time. */
#define TDR_DRV_STARTUP_MS     20u

/* ---- Awake window (AWAKE:TIME) ------------------------------------------------------ */
/* Awake-window length limits and default [minutes] - user requirement [U]. */
#define TDR_AWAKE_MIN_MIN      1u
#define TDR_AWAKE_MAX_MIN      240u   /* 4 h */
#define TDR_AWAKE_DEFAULT_MIN  30u

/* ---- Status LED --------------------------------------------------------------------- */
/* LED pattern slot length [ms] and cycle length [slots]: 40 slots x 50 ms = 2 s cycle.
 * One lit slot per cycle = 2.5 % duty (low LED current, intentional). */
#define TDR_LED_SLOT_MS        50u
#define TDR_LED_CYCLE_SLOTS    40u

/* Battery voltage below which the LED shows the low-battery pattern [mV]. A single
 * LiPo cell is nearly empty at 3.3 V under light load; value is a design choice [?]. */
#define TDR_VBAT_LOW_MV        3300u

/* ---- Line protocol ------------------------------------------------------------------ */
/* Maximum command line length [bytes] including the terminator. Longer lines are
 * discarded and answered with "ERR syntax". */
#define TDR_LINE_MAX           64u
/* Maximum reply length [bytes] including the terminator (STATUS? is the longest). */
#define TDR_REPLY_MAX          160u

#endif /* TDR_LIMITS_H */
