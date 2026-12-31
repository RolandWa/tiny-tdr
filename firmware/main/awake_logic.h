/*
 * awake_logic.h - awake-window, sleep-decision and LED-pattern logic (pure C, no ESP-IDF)
 *
 * PURPOSE   The device is in deep sleep except for an "awake window" that starts at wake
 *           and lasts AWAKE:TIME minutes (default 30, 1..240, stored in NVS). This module
 *           holds the window arithmetic, the persistence abstraction, the decision what to
 *           do when the window ends, and the status-LED slot patterns.
 * USAGE     awake_t a; awake_store_t st = { load_fn, save_fn, ctx };
 *           awake_init(&a, &st);            // loads minutes (default 30 if missing/invalid)
 *           awake_start(&a, now_us);        // at wake
 *           awake_left_s(&a, now_us); awake_expired(&a, now_us);
 *           awake_set_minutes(&a, 45);      // 0 = OK + saved, -1 = out of range (not saved)
 *           awake_extend(&a, now_us);       // restart the window from now (cap 240 min)
 *           awake_next_action(expired, vbus_high, sleep_requested);
 *         All times are microseconds on a monotonic clock (esp_timer_get_time()).
 * NOTES     Changing the length during a window does not shorten/lengthen the running
 *           window; it applies to the next awake_start()/awake_extend().
 * STATUS    [V] host tests (tests/test_host.c). Behaviour on hardware [?].
 */
#ifndef AWAKE_LOGIC_H
#define AWAKE_LOGIC_H

#include <stdint.h>

typedef struct {
    int (*load)(void *ctx, uint32_t *minutes); /* 0 = value returned, nonzero = none stored */
    int (*save)(void *ctx, uint32_t minutes);  /* 0 = stored */
    void *ctx;
} awake_store_t;

typedef struct {
    awake_store_t store;
    uint32_t minutes;   /* configured window length [min], always within 1..240 */
    int64_t end_us;     /* end of the running window [us, monotonic clock] */
} awake_t;

void     awake_init(awake_t *a, const awake_store_t *store);
int      awake_set_minutes(awake_t *a, uint32_t minutes);
void     awake_start(awake_t *a, int64_t now_us);
int      awake_extend(awake_t *a, int64_t now_us);
uint32_t awake_left_s(const awake_t *a, int64_t now_us);
int      awake_expired(const awake_t *a, int64_t now_us);

typedef enum {
    POWER_STAY_AWAKE = 0,   /* window still open and no SLEEP request */
    POWER_WAIT_VBUS_LOW,    /* window over / SLEEP requested but USB present: driver off,
                               idle, do NOT deep-sleep (VBUS wake would fire at once) */
    POWER_DEEP_SLEEP        /* window over / SLEEP requested and USB absent */
} power_action_t;

power_action_t awake_next_action(int expired, int vbus_high, int sleep_requested);

/* ---- Status LED --------------------------------------------------------------------- */
typedef enum {
    LED_MODE_OFF = 0,       /* window over, waiting for USB removal */
    LED_MODE_AWAKE,         /* one short flash per 2 s */
    LED_MODE_DRIVER_ON,     /* four short flashes per 2 s (every 0.5 s) */
    LED_MODE_LOW_BATTERY    /* continuous 5 Hz alarm blinking */
} led_mode_t;

/* Priority: window over -> OFF; low battery -> LOW_BATTERY; driver on -> DRIVER_ON; else AWAKE. */
led_mode_t led_select_mode(int window_active, int low_battery, int driver_on);
/* Level (0/1) for slot index (0..TDR_LED_CYCLE_SLOTS-1; larger values wrap). */
int  led_level(led_mode_t mode, uint32_t slot);
/* Number of slots (1..TDR_LED_CYCLE_SLOTS) until the level changes; used to size light sleep. */
uint32_t led_slots_until_change(led_mode_t mode, uint32_t slot);

#endif /* AWAKE_LOGIC_H */
