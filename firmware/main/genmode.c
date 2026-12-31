/* genmode.c - see genmode.h (purpose, usage, blink code, status documented there). Pure C99. */
#include "genmode.h"
#include "pulse_calc.h"
#include "tdr_limits.h"

/* Frequencies of the 1-2-5 series [Hz] and labels. */
static const uint32_t k_freq[GEN_STEPS] = {
    1000u, 2000u, 5000u, 10000u, 20000u, 50000u, 100000u, 200000u, 500000u,
    1000000u, 2000000u, 5000000u, 10000000u, 20000000u, 50000000u, 100000000u };
static const char *const k_label[GEN_STEPS] = {
    "1k", "2k", "5k", "10k", "20k", "50k", "100k", "200k", "500k", "1M", "2M", "5M", "10M", "20M", "50M", "100M" };

/* Blink-code timing [slots of TDR_LED_SLOT_MS = 50 ms]. */
#define LONG_ON   6u   /* decade flash on  (300 ms) */
#define LONG_OFF  4u   /* decade flash off (200 ms) */
#define SHORT_ON  2u   /* mantissa flash on  (100 ms) */
#define SHORT_OFF 4u   /* mantissa flash off (200 ms) */
#define GROUP_GAP 10u  /* extra pause between decade and mantissa group (500 ms) */
#define TAIL_GAP  30u  /* pause before the code repeats (1.5 s) */
#define ALARM_ON  2u   /* low-battery alarm: 100 ms on */
#define ALARM_OFF 2u   /* 100 ms off */

uint32_t gen_freq_hz(uint32_t s) { return (s >= 1 && s <= GEN_STEPS) ? k_freq[s - 1] : 0u; }
const char *gen_label(uint32_t s) { return (s >= 1 && s <= GEN_STEPS) ? k_label[s - 1] : "?"; }
int gen_reachable(uint32_t s) { return s >= 1 && s <= GEN_MAX_REACHABLE && k_freq[s - 1] <= GEN_MAX_HZ; }
uint32_t gen_next_step(uint32_t s) { return (s >= GEN_MAX_REACHABLE || s < 1) ? 1u : s + 1u; }

/* LEDC 50 % duty: bits = largest b <= 14 with f * 2^b <= 80 MHz (divider >= 1); duty = 2^(b-1). */
int gen_ledc_square(uint32_t f, uint32_t *bits, uint32_t *duty)
{
    if (f == 0 || f > GEN_MAX_HZ) return -1;
    uint32_t b = TDR_LEDC_MAX_BITS;
    while (b > 1 && ((uint64_t)f << b) > TDR_LEDC_CLK_HZ) b--;
    if (bits) *bits = b;
    if (duty) *duty = 1u << (b - 1u);
    return 0;
}

static uint32_t decade(uint32_t s) { return (s - 1u) / 3u + 1u; }
static uint32_t mant(uint32_t s) { return (s - 1u) % 3u + 1u; }

uint32_t gen_led_cycle(uint32_t s)
{
    if (s < 1 || s > GEN_STEPS) return 1u;
    return decade(s) * (LONG_ON + LONG_OFF) + GROUP_GAP + mant(s) * (SHORT_ON + SHORT_OFF) + TAIL_GAP;
}

int gen_led_level(uint32_t s, uint32_t slot)
{
    if (s < 1 || s > GEN_STEPS) return 0;
    slot %= gen_led_cycle(s);
    uint32_t dlen = decade(s) * (LONG_ON + LONG_OFF);
    if (slot < dlen) return (slot % (LONG_ON + LONG_OFF)) < LONG_ON;
    slot -= dlen;
    if (slot < GROUP_GAP) return 0;
    slot -= GROUP_GAP;
    if (slot < mant(s) * (SHORT_ON + SHORT_OFF)) return (slot % (SHORT_ON + SHORT_OFF)) < SHORT_ON;
    return 0;
}

int gen_alarm_level(uint32_t slot) { return (slot % (ALARM_ON + ALARM_OFF)) < ALARM_ON; }

void btn_init(btn_t *b, int pressed_at_boot)
{
    b->down = pressed_at_boot ? 1 : 0;
    b->held_ms = 0;
    b->consumed = pressed_at_boot ? 1 : 0;   /* wake-up press is swallowed until release */
}

btn_event_t btn_update(btn_t *b, int pressed, uint32_t dt_ms)
{
    if (pressed) {
        b->down = 1;
        b->held_ms += dt_ms;
        if (!b->consumed && b->held_ms >= BTN_LONG_MS) { b->consumed = 1; return BTN_LONG; }
        return BTN_NONE;
    }
    btn_event_t ev = (b->down && !b->consumed) ? BTN_SHORT : BTN_NONE;   /* released: short click */
    b->down = 0; b->held_ms = 0; b->consumed = 0;
    return ev;
}

void cfg_default(tdr_cfg_t *c)
{
    c->version = CFG_VERSION; c->gen_step = 10u /* 1 MHz */; c->gen_on = 0;
    c->freq_hz = TDR_FREQ_DEFAULT_HZ; c->width_ns = TDR_WIDTH_DEFAULT_NS;
}

int cfg_sanitize(tdr_cfg_t *c)
{
    tdr_cfg_t d; cfg_default(&d);
    int bad = 0;
    if (c->version != CFG_VERSION) { *c = d; return 1; }
    if (!gen_reachable(c->gen_step)) { c->gen_step = d.gen_step; bad = 1; }
    if (c->gen_on > 1u) { c->gen_on = 0; bad = 1; }
    if (pulse_calc_check(c->freq_hz, c->width_ns) != 0) { c->freq_hz = d.freq_hz; c->width_ns = d.width_ns; bad = 1; }
    return bad;
}
