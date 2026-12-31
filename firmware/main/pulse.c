/*
 * pulse.c - see pulse.h (purpose, usage, state, status documented there).
 *
 * Method:
 *  - single pulse: one RMT symbol {level 1 for N ticks, level 0 for 1 tick}, 40 MHz tick
 *    (25 ns). The RMT channel is created on demand and deleted afterwards so that no
 *    peripheral clock stays requested while idle (power).
 *  - train: LEDC low-speed timer/channel; resolution and duty from pulse_calc_ledc().
 *  GPIO6 is owned by either RMT or LEDC at a time; between uses it is a plain output at 0.
 */
#include "pulse.h"
#include "board_pins.h"
#include "cmd_parser.h"   /* TDR_E_* codes */
#include "pulse_calc.h"
#include "genmode.h"
#include "tdr_limits.h"

#include "driver/gpio.h"
#include "driver/ledc.h"
#include "driver/rmt_tx.h"
#include "driver/rmt_encoder.h"

#define LEDC_MODE    LEDC_LOW_SPEED_MODE /* only mode on ESP32-C3 */
#define LEDC_TIMER   LEDC_TIMER_0        /* arbitrary free timer */
#define LEDC_CHANNEL LEDC_CHANNEL_0      /* arbitrary free channel */

static int s_running = 0;

/* Pin back to a plain push-pull output at LOW (idle state of the pulse line). */
static void pin_idle_low(void)
{
    gpio_reset_pin(PIN_PULSE);                 /* detach from RMT/LEDC (also enables pull-up!) */
    gpio_set_pull_mode(PIN_PULSE, GPIO_FLOATING);
    gpio_set_direction(PIN_PULSE, GPIO_MODE_OUTPUT);
    gpio_set_level(PIN_PULSE, 0);
}

void pulse_init(void)
{
    s_running = 0;
    pin_idle_low();
}

int pulse_is_running(void) { return s_running; }

int pulse_single(uint32_t width_ns)
{
    if (s_running) return TDR_E_BUSY;
    if (width_ns < TDR_WIDTH_MIN_NS || width_ns > TDR_WIDTH_MAX_NS) return TDR_E_RANGE;

    /* ticks = round(width / tick); tick = 1e9 / TDR_RMT_RES_HZ ns = 25 ns */
    uint32_t tick_ns = 1000000000u / TDR_RMT_RES_HZ;
    uint32_t ticks = (width_ns + tick_ns / 2) / tick_ns;
    if (ticks < 1) ticks = 1;
    if (ticks > 32767) return TDR_E_RANGE; /* RMT duration field is 15 bit */

    rmt_channel_handle_t ch = NULL;
    rmt_encoder_handle_t enc = NULL;
    int rc = TDR_E_HW;
    rmt_tx_channel_config_t cc = {
        .gpio_num = PIN_PULSE,
        .clk_src = RMT_CLK_SRC_DEFAULT,
        .resolution_hz = TDR_RMT_RES_HZ,
        .mem_block_symbols = 48,      /* ESP32-C3 minimum block size; one symbol is used */
        .trans_queue_depth = 1,
    };
    if (rmt_new_tx_channel(&cc, &ch) != ESP_OK) goto out;
    rmt_copy_encoder_config_t ec = {};   /* empty struct on IDF 6.x: {0} gives "excess elements" */
    if (rmt_new_copy_encoder(&ec, &enc) != ESP_OK) goto out;
    if (rmt_enable(ch) != ESP_OK) goto out;

    /* field-wise init: the symbol is a union with an anonymous bit-field struct; designated init of
     * its members fails on IDF 6.x (gnu23) with 'excess elements in struct initializer' [V build 2026-12-31] */
    rmt_symbol_word_t sym;
    sym.val = 0;
    sym.level0 = 1; sym.duration0 = ticks; sym.level1 = 0; sym.duration1 = 1;
    rmt_transmit_config_t tc = { .loop_count = 0, .flags.eot_level = 0 }; /* end of transmission: low */
    if (rmt_transmit(ch, enc, &sym, sizeof sym, &tc) == ESP_OK &&
        rmt_tx_wait_all_done(ch, 100 /* ms */) == ESP_OK)
        rc = TDR_OK;
    rmt_disable(ch);
out:
    if (enc) rmt_del_encoder(enc);
    if (ch) rmt_del_channel(ch);
    pin_idle_low();
    return rc;
}

/* Starts the LEDC timer/channel on GPIO6 with the given resolution and duty count. */
static int ledc_run(uint32_t freq_hz, uint32_t bits, uint32_t duty)
{
    ledc_timer_config_t tcfg = {
        .speed_mode = LEDC_MODE, .timer_num = LEDC_TIMER,
        .duty_resolution = (ledc_timer_bit_t)bits, .freq_hz = freq_hz,
        .clk_cfg = LEDC_AUTO_CLK,
    };
    if (ledc_timer_config(&tcfg) != ESP_OK) return TDR_E_HW;
    ledc_channel_config_t ccfg = {
        .gpio_num = PIN_PULSE, .speed_mode = LEDC_MODE, .channel = LEDC_CHANNEL,
        .timer_sel = LEDC_TIMER, .intr_type = LEDC_INTR_DISABLE,
        .duty = duty, .hpoint = 0,
    };
    if (ledc_channel_config(&ccfg) != ESP_OK) return TDR_E_HW;
    s_running = 1;
    return TDR_OK;
}

int pulse_start(uint32_t freq_hz, uint32_t width_ns)
{
    uint32_t bits, duty, actual;
    if (s_running) pulse_stop();
    if (pulse_calc_ledc(freq_hz, width_ns, &bits, &duty, &actual) != 0) return TDR_E_RANGE;
    return ledc_run(freq_hz, bits, duty);
}

int pulse_start_square(uint32_t freq_hz)
{
    uint32_t bits, duty;
    if (s_running) pulse_stop();
    if (gen_ledc_square(freq_hz, &bits, &duty) != 0) return TDR_E_RANGE;
    return ledc_run(freq_hz, bits, duty);
}

void pulse_stop(void)
{
    if (s_running) {
        ledc_stop(LEDC_MODE, LEDC_CHANNEL, 0);                 /* idle level 0 */
        ledc_timer_pause(LEDC_MODE, LEDC_TIMER);
        s_running = 0;
    }
    pin_idle_low();
}
