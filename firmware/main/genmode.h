/*
 * genmode.h - square-wave generator mode ("comb generator" like the TBCG3-RN6), button logic,
 *             LED blink codes and the persistent configuration (pure C99, no ESP-IDF)
 *
 * PURPOSE   The Tiny TDR can also be used as a fixed-frequency square-wave source: 16 steps in a
 *           1-2-5 series from 1 kHz to 100 MHz. The step is chosen with the wake button and shown
 *           by a blink code on the status LED. The last configuration (step, on/off, pulse
 *           frequency and width) is kept in non-volatile memory and restored after every wake-up.
 * USAGE     gen_freq_hz(step)            1..16 -> Hz, 0 if invalid
 *           gen_reachable(step)          1 if the ESP32-C3 can produce it (<= 40 MHz, LEDC limit)
 *           gen_next_step(step)          next reachable step, wraps 14 -> 1
 *           gen_ledc_square(f,&b,&d)     LEDC bits / duty for a 50 % square wave
 *           gen_led_cycle(step), gen_led_level(step, slot)   blink code of a step
 *           gen_alarm_level(slot)        low-battery alarm (continuous 5 Hz)
 *           btn_init/btn_update          short / long press detector (called every 50 ms)
 *           cfg_default/cfg_sanitize/cfg_to_blob/cfg_from_blob   persistent configuration
 * BLINK CODE (slot = 50 ms): step s -> decade d = (s-1)/3+1 (1 kHz=1, 10 kHz=2, 100 kHz=3, 1 MHz=4,
 *           10 MHz=5, 100 MHz=6) shown as d LONG flashes (300 ms on, 200 ms off), pause 500 ms,
 *           mantissa m = (s-1)%3+1 (1, 2, 5) shown as m SHORT flashes (100 ms on, 200 ms off),
 *           pause 1.5 s, repeat.  Low battery: continuous 5 Hz blinking (100 ms on / 100 ms off).
 * STATUS    [V] host tests (tests/test_host.c). LEDC behaviour above ~10 MHz and the 40 MHz limit [?].
 */
#ifndef GENMODE_H
#define GENMODE_H

#include <stdint.h>

#define GEN_STEPS          16u   /* number of steps in the 1-2-5 series 1 kHz .. 100 MHz */
#define GEN_MAX_REACHABLE  14u   /* highest step the hardware can produce: 20 MHz (50/100 MHz are not reachable) */
#define GEN_MAX_HZ         40000000u /* LEDC limit: 80 MHz clock / 2 (1-bit duty) [?] */

uint32_t    gen_freq_hz(uint32_t step);
const char *gen_label(uint32_t step);           /* "1k", "2k", ... "100M" */
int         gen_reachable(uint32_t step);
uint32_t    gen_next_step(uint32_t step);
int         gen_ledc_square(uint32_t freq_hz, uint32_t *bits, uint32_t *duty);

/* LED blink code */
uint32_t    gen_led_cycle(uint32_t step);       /* cycle length [slots of 50 ms] */
int         gen_led_level(uint32_t step, uint32_t slot);
int         gen_alarm_level(uint32_t slot);

/* Button: short press = next step (or start), long press (>= BTN_LONG_MS) = stop. */
#define BTN_LONG_MS   1000u   /* long-press time [ms]: well above a normal click (< 300 ms), below "held too long" [?] */
typedef enum { BTN_NONE = 0, BTN_SHORT, BTN_LONG } btn_event_t;
typedef struct { int down; uint32_t held_ms; int consumed; } btn_t;
/* pressed_at_boot: the press that woke the device from deep sleep must not count as a command. */
void        btn_init(btn_t *b, int pressed_at_boot);
btn_event_t btn_update(btn_t *b, int pressed, uint32_t dt_ms);

/* Persistent configuration, restored after wake-up. */
#define CFG_VERSION 1u
typedef struct {
    uint32_t version;     /* CFG_VERSION; other values -> defaults */
    uint32_t gen_step;    /* 1..GEN_MAX_REACHABLE */
    uint32_t gen_on;      /* 1 = generator was running when the device went to sleep -> resumes after wake */
    uint32_t freq_hz;     /* PULSE:FREQ */
    uint32_t width_ns;    /* PULSE:WIDTH */
} tdr_cfg_t;
void cfg_default(tdr_cfg_t *c);
int  cfg_sanitize(tdr_cfg_t *c);                /* returns 1 if anything had to be corrected */
#endif /* GENMODE_H */
