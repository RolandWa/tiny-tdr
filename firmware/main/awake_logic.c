/*
 * awake_logic.c - see awake_logic.h (usage, algorithm, status documented there).
 * Pure C99, host-testable.
 */
#include "awake_logic.h"
#include "tdr_limits.h"

#define US_PER_MIN 60000000ll /* microseconds per minute (unit conversion) */
#define US_PER_S   1000000ll  /* microseconds per second (unit conversion) */

static int minutes_valid(uint32_t m)
{
    return m >= TDR_AWAKE_MIN_MIN && m <= TDR_AWAKE_MAX_MIN;
}

void awake_init(awake_t *a, const awake_store_t *store)
{
    uint32_t m = 0;
    a->store = *store;
    a->end_us = 0;
    /* Missing or corrupt (out-of-range) stored value falls back to the default. */
    if (store->load && store->load(store->ctx, &m) == 0 && minutes_valid(m))
        a->minutes = m;
    else
        a->minutes = TDR_AWAKE_DEFAULT_MIN;
}

int awake_set_minutes(awake_t *a, uint32_t minutes)
{
    if (!minutes_valid(minutes)) return -1;
    if (a->store.save && a->store.save(a->store.ctx, minutes) != 0) return -2; /* NVS error */
    a->minutes = minutes;
    return 0;
}

void awake_start(awake_t *a, int64_t now_us)
{
    a->end_us = now_us + (int64_t)a->minutes * US_PER_MIN;
}

int awake_extend(awake_t *a, int64_t now_us)
{
    /* Restart from "now". The cap (240 min from now) cannot be exceeded because
     * a->minutes <= 240; the min() makes the invariant explicit. */
    uint32_t m = a->minutes > TDR_AWAKE_MAX_MIN ? TDR_AWAKE_MAX_MIN : a->minutes;
    a->end_us = now_us + (int64_t)m * US_PER_MIN;
    return 0;
}

uint32_t awake_left_s(const awake_t *a, int64_t now_us)
{
    int64_t left = a->end_us - now_us;
    if (left <= 0) return 0;
    return (uint32_t)((left + US_PER_S - 1) / US_PER_S); /* round up: never report 0 while open */
}

int awake_expired(const awake_t *a, int64_t now_us)
{
    return a->end_us - now_us <= 0;
}

power_action_t awake_next_action(int expired, int vbus_high, int sleep_requested)
{
    if (!expired && !sleep_requested) return POWER_STAY_AWAKE;
    return vbus_high ? POWER_WAIT_VBUS_LOW : POWER_DEEP_SLEEP;
}

/* ---- LED patterns: bit i of the mask = LED on in slot i (slot = 50 ms, 40 per cycle) -- */
static uint64_t led_mask(led_mode_t mode)
{
    switch (mode) {
    case LED_MODE_AWAKE:       return 1ull << 0;                                   /* 1 flash / 2 s  */
    case LED_MODE_DRIVER_ON:   return (1ull << 0) | (1ull << 10) | (1ull << 20) | (1ull << 30); /* 4 flashes / 2 s */
    case LED_MODE_LOW_BATTERY: return 0x3333333333ull;                              /* continuous alarm: 100 ms on / 100 ms off (5 Hz) */
    default:                   return 0;
    }
}

led_mode_t led_select_mode(int window_active, int low_battery, int driver_on)
{
    if (!window_active) return LED_MODE_OFF;
    if (low_battery) return LED_MODE_LOW_BATTERY;
    if (driver_on) return LED_MODE_DRIVER_ON;
    return LED_MODE_AWAKE;
}

int led_level(led_mode_t mode, uint32_t slot)
{
    return (int)((led_mask(mode) >> (slot % TDR_LED_CYCLE_SLOTS)) & 1u);
}

uint32_t led_slots_until_change(led_mode_t mode, uint32_t slot)
{
    int now = led_level(mode, slot);
    for (uint32_t n = 1; n < TDR_LED_CYCLE_SLOTS; n++)
        if (led_level(mode, slot + n) != now) return n;
    return TDR_LED_CYCLE_SLOTS; /* constant level for a whole cycle (e.g. OFF) */
}
