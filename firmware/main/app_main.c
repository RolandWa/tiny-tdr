/*
 * app_main.c - Tiny TDR firmware entry point (ESP32-C3, ESP-IDF 5.x, no WiFi/BT)
 *
 * PURPOSE   Glue between the USB-Serial-JTAG CDC (ASCII commands), the pure-C parser,
 *           pulse generation, the awake-window logic and the power hardware.
 *           Flow: wake -> start awake window (NVS minutes, default 30) -> serve commands ->
 *           window over / SLEEP -> driver off, outputs low -> deep sleep (or idle while USB
 *           is present, see README "Power model").
 * USAGE     idf.py set-target esp32c3 && idf.py build      (see firmware/README.md)
 *           Connect to the USB CDC port (any baud rate), send e.g. "*IDN?\n".
 * CONSTANTS see tdr_limits.h and the local ones below.
 * STATE     Writes NVS key tdr/awake_min only on AWAKE:TIME and blob tdr/cfg (last configuration: generator step,
 *           generator on/off, PULSE:FREQ, PULSE:WIDTH) on every change; both are restored after wake-up and a
 *           generator that was running resumes by itself (user requirement 2026-12-31). Drives GPIO2/3/4/5/6/7.
 * STATUS    untested on hardware, not compiled (no ESP-IDF on the workstation) [?].
 */
#include <stdio.h>
#include <string.h>

#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_timer.h"
#include "nvs_flash.h"
#include "nvs.h"
#include "driver/usb_serial_jtag.h"

#include "awake_logic.h"
#include "board_pins.h"
#include "cmd_parser.h"
#include "genmode.h"
#include "power.h"
#include "pulse.h"
#include "tdr_limits.h"

/* Firmware version string reported by *IDN? (semantic version, set by hand). */
#define FW_VERSION "0.2.0"
/* USB CDC ring-buffer sizes [bytes]; commands are < 64 bytes, replies < 160. */
#define USB_RX_BUF 256
#define USB_TX_BUF 256
/* Timeout for one USB write [ms]; without a host the write must not block the loop. */
#define USB_TX_TIMEOUT_MS 20
/* Command-loop period while awake with USB or a running train [ms] = one LED slot. */
#define LOOP_MS TDR_LED_SLOT_MS
/* Interval between battery voltage checks while awake [s]; ADC read costs ~1 ms, so 10 s is cheap [?]. */
#define BAT_CHECK_S 10
/* NVS namespace and key of the persisted awake-window length. */
#define NVS_NS  "tdr"
#define NVS_KEY "awake_min"
/* NVS blob key of the last configuration (tdr_cfg_t, genmode.h). */
#define NVS_KEY_CFG "cfg"

typedef struct {
    awake_t aw;
    nvs_handle_t nvs;
    int nvs_ok;
    uint32_t freq, width;
    tdr_cfg_t cfg;     /* last known configuration, mirrored in NVS */
    btn_t btn;
    int sleep_req;
    int low_battery;
} app_t;

static app_t A;

static int64_t now_us(void) { return esp_timer_get_time(); }
static int window_open(void) { return !awake_expired(&A.aw, now_us()); }

/* ---- NVS persistence for awake_logic ------------------------------------------------- */
static int nvs_load(void *ctx, uint32_t *m)
{
    (void)ctx;
    return (A.nvs_ok && nvs_get_u32(A.nvs, NVS_KEY, m) == ESP_OK) ? 0 : -1;
}
static int nvs_save(void *ctx, uint32_t m)
{
    (void)ctx;
    if (!A.nvs_ok) return -1;
    if (nvs_set_u32(A.nvs, NVS_KEY, m) != ESP_OK) return -1;
    return nvs_commit(A.nvs) == ESP_OK ? 0 : -1;
}

/* ---- last-known configuration (NVS blob) ---------------------------------------------- */
static void cfg_save(void)
{
    if (!A.nvs_ok) return;
    A.cfg.freq_hz = A.freq;
    A.cfg.width_ns = A.width;
    if (nvs_set_blob(A.nvs, NVS_KEY_CFG, &A.cfg, sizeof A.cfg) == ESP_OK) nvs_commit(A.nvs);
}

/* Loads the stored configuration; anything missing, of another size/version or invalid becomes defaults. */
static void cfg_load(void)
{
    size_t len = sizeof A.cfg;
    tdr_cfg_t c;
    if (!A.nvs_ok || nvs_get_blob(A.nvs, NVS_KEY_CFG, &c, &len) != ESP_OK || len != sizeof c) cfg_default(&c);
    cfg_sanitize(&c);
    A.cfg = c;
    A.freq = c.freq_hz;
    A.width = c.width_ns;
}

/* ---- operations for the parser ------------------------------------------------------- */
static void refresh_battery(void)
{
    uint32_t mv;
    if (power_vbat_mv(&mv) == TDR_OK) A.low_battery = (mv < TDR_VBAT_LOW_MV);
}

static int op_single(void *c)
{
    (void)c;
    if (A.cfg.gen_on) return TDR_E_BUSY;   /* generator owns the pulse pin */
    if (!window_open()) return TDR_E_WINDOW;
    if (!power_drv_is_on()) return TDR_E_DRV_OFF;
    return pulse_single(A.width);
}
static int op_start(void *c)
{
    (void)c;
    if (A.cfg.gen_on) return TDR_E_BUSY;
    if (!window_open()) return TDR_E_WINDOW;
    if (!power_drv_is_on()) return TDR_E_DRV_OFF;
    return pulse_start(A.freq, A.width);
}
static int op_stop(void *c) { (void)c; pulse_stop(); return TDR_OK; }
static int op_set_freq(void *c, uint32_t hz)
{
    (void)c; A.freq = hz; cfg_save();
    return (pulse_is_running() && !A.cfg.gen_on) ? pulse_start(A.freq, A.width) : TDR_OK; /* apply live */
}
static uint32_t op_get_freq(void *c) { (void)c; return A.freq; }
static int op_set_width(void *c, uint32_t ns)
{
    (void)c; A.width = ns; cfg_save();
    return (pulse_is_running() && !A.cfg.gen_on) ? pulse_start(A.freq, A.width) : TDR_OK;
}
static uint32_t op_get_width(void *c) { (void)c; return A.width; }
static int op_out_enable(void *c, int on)
{
    (void)c;
    if (!on) {
        pulse_stop(); power_drv_enable(0);
        if (A.cfg.gen_on) { A.cfg.gen_on = 0; cfg_save(); }
        return TDR_OK;
    }
    if (!window_open()) return TDR_E_WINDOW;
    if (!power_drv_is_on()) {
        refresh_battery();
        power_drv_enable(1);
        vTaskDelay(pdMS_TO_TICKS(TDR_DRV_STARTUP_MS) + 1); /* start-up delay before any pulse */
    }
    return TDR_OK;
}
static int op_out_get(void *c) { (void)c; return power_drv_is_on(); }
/* ---- generator mode (square wave 1 kHz .. 20 MHz in a 1-2-5 series) ------------------- */
/* Applies the stored generator state: on -> driver on (with start-up delay) + 50 % square at the step frequency. */
static int gen_apply(void)
{
    if (!A.cfg.gen_on) { pulse_stop(); power_drv_enable(0); return TDR_OK; }
    int rc = op_out_enable(NULL, 1);
    if (rc != TDR_OK) return rc;
    return pulse_start_square(gen_freq_hz(A.cfg.gen_step));
}
static int op_gen_set_step(void *c, uint32_t step)
{
    (void)c;
    if (!gen_reachable(step)) return TDR_E_RANGE;
    A.cfg.gen_step = step; cfg_save();
    return A.cfg.gen_on ? gen_apply() : TDR_OK;
}
static uint32_t op_gen_get_step(void *c) { (void)c; return A.cfg.gen_step; }
static int op_gen_set_on(void *c, int on)
{
    (void)c;
    if (on && !window_open()) return TDR_E_WINDOW;
    A.cfg.gen_on = on ? 1u : 0u; cfg_save();
    return gen_apply();
}
static int op_gen_get_on(void *c) { (void)c; return (int)A.cfg.gen_on; }
static int op_awake_set(void *c, uint32_t m)
{
    (void)c;
    int rc = awake_set_minutes(&A.aw, m);
    return rc == 0 ? TDR_OK : (rc == -1 ? TDR_E_RANGE : TDR_E_HW);
}
static uint32_t op_awake_get(void *c) { (void)c; return A.aw.minutes; }
static uint32_t op_awake_left(void *c) { (void)c; return awake_left_s(&A.aw, now_us()); }
static int op_awake_extend(void *c) { (void)c; return awake_extend(&A.aw, now_us()); }
static int op_sleep(void *c) { (void)c; A.sleep_req = 1; return TDR_OK; }
static int op_bat(void *c, uint32_t *mv)
{
    (void)c;
    int rc = power_vbat_mv(mv);
    if (rc == TDR_OK) A.low_battery = (*mv < TDR_VBAT_LOW_MV);
    return rc;
}
static int op_running(void *c) { (void)c; return pulse_is_running(); }
static int op_vbus(void *c) { (void)c; return power_vbus(); }
static const char *op_reason(void *c) { (void)c; return power_reset_reason(); }

static void usb_send(const char *s)
{
    usb_serial_jtag_write_bytes(s, strlen(s), pdMS_TO_TICKS(USB_TX_TIMEOUT_MS));
}

/* Driver off, train stopped, outputs low (end of window or SLEEP). */
static void outputs_safe(void)
{
    pulse_stop();
    power_drv_enable(0);
    power_led(0);
}

void app_main(void)
{
    power_init();
    pulse_init();

    /* NVS: if the partition is damaged, continue with the default window (no erase). */
    A.nvs_ok = (nvs_flash_init() == ESP_OK) && (nvs_open(NVS_NS, NVS_READWRITE, &A.nvs) == ESP_OK);
    awake_store_t st = { nvs_load, nvs_save, NULL };
    awake_init(&A.aw, &st);
    cfg_load();                        /* last known configuration (step, on/off, freq, width) */
    btn_init(&A.btn, power_button_pressed());   /* the press that woke us is not a command */
    awake_start(&A.aw, now_us());      /* every boot/wake opens a window */
    refresh_battery();

    usb_serial_jtag_driver_config_t uc = { .rx_buffer_size = USB_RX_BUF, .tx_buffer_size = USB_TX_BUF };
    usb_serial_jtag_driver_install(&uc);

    static const tdr_ops_t ops = {
        .pulse_single = op_single, .pulse_start = op_start, .pulse_stop = op_stop,
        .set_freq = op_set_freq, .get_freq = op_get_freq, .set_width = op_set_width,
        .get_width = op_get_width, .out_enable = op_out_enable, .out_get = op_out_get,
        .awake_set = op_awake_set, .awake_get = op_awake_get, .awake_left = op_awake_left,
        .awake_extend = op_awake_extend, .sleep_now = op_sleep, .bat_mv = op_bat,
        .gen_set_step = op_gen_set_step, .gen_get_step = op_gen_get_step,
        .gen_set_on = op_gen_set_on, .gen_get_on = op_gen_get_on,
        .pulse_running = op_running, .vbus = op_vbus, .reset_reason = op_reason,
        .fw_version = FW_VERSION, .build_date = __DATE__ " " __TIME__,
    };
    cmd_t cmd; cmd_init(&cmd, &ops);
    cmd_linebuf_t lb; cmd_linebuf_init(&lb);
    int active = 1;                    /* 1 while the awake window is open */
    if (A.cfg.gen_on) gen_apply();     /* resume the generator that was running before sleep */
    int64_t last_t = now_us(), last_bat_us = last_t;

    for (;;) {
        int vbus = power_vbus();
        int64_t t = now_us();
        uint32_t slot = (uint32_t)((t / 1000) / TDR_LED_SLOT_MS) % TDR_LED_CYCLE_SLOTS;

        /* --- window end / SLEEP request --- */
        int expired = awake_expired(&A.aw, t);
        if (active && (expired || A.sleep_req)) {
            outputs_safe();
            if (A.sleep_req) A.aw.end_us = t;   /* SLEEP closes the window now */
            active = 0;
        }
        A.sleep_req = 0;   /* handled (or ignored while the window is already closed) */
        if (!active && !awake_expired(&A.aw, t)) active = 1;   /* AWAKE:EXTEND reopened it */

        if (!active) {
            /* POWER_WAIT_VBUS_LOW: USB present, deep sleep would wake at once -> idle;
             * POWER_DEEP_SLEEP: USB absent -> deep sleep (never returns). */
            if (awake_next_action(1, vbus, 0) == POWER_DEEP_SLEEP) {
                A.sleep_req = 0;
                power_deep_sleep();
            }
        }

        /* --- battery re-check every BAT_CHECK_S so the alarm follows the real voltage --- */
        if (t - last_bat_us >= (int64_t)BAT_CHECK_S * 1000000) { refresh_battery(); last_bat_us = t; }
        /* --- wake button: short click = start / next step, long press = generator off --- */
        {
            uint32_t dt = (uint32_t)((t - last_t) / 1000);
            if (dt > LOOP_MS) dt = LOOP_MS;    /* sleep time must not count as hold time */
            last_t = t;
            btn_event_t ev = btn_update(&A.btn, power_button_pressed(), dt);
            if (active && ev == BTN_SHORT) {
                if (!A.cfg.gen_on) A.cfg.gen_on = 1;                 /* first click starts at the stored step */
                else A.cfg.gen_step = gen_next_step(A.cfg.gen_step);  /* next click: next step, wraps 20 MHz -> 1 kHz */
                cfg_save();
                gen_apply();
            } else if (ev == BTN_LONG) {
                A.cfg.gen_on = 0; cfg_save(); gen_apply();
            }
        }
        /* --- status LED: low battery = 5 Hz alarm; generator on = blink code of the step; else status patterns --- */
        led_mode_t mode = led_select_mode(active, A.low_battery, power_drv_is_on());
        if (!active)                    power_led(0);
        else if (A.low_battery)         power_led(gen_alarm_level((uint32_t)((t / 1000) / TDR_LED_SLOT_MS)));
        else if (A.cfg.gen_on)          power_led(gen_led_level(A.cfg.gen_step, (uint32_t)((t / 1000) / TDR_LED_SLOT_MS) % gen_led_cycle(A.cfg.gen_step)));
        else                            power_led(led_level(mode, slot));

        /* --- idle strategy --- */
        if (active && !vbus && !pulse_is_running() && !power_drv_is_on() && !power_button_pressed() && !A.low_battery) {
            /* Battery, no USB host possible, nothing running: light-sleep until the LED
             * pattern changes or the window ends (whichever is first). */
            uint32_t ms = led_slots_until_change(mode, slot) * TDR_LED_SLOT_MS;
            uint32_t left_ms = awake_left_s(&A.aw, t) * 1000u;
            if (left_ms && left_ms < ms) ms = left_ms;
            power_light_sleep_ms(ms);
            continue;
        }

        /* --- USB command handling (blocks in the driver for up to LOOP_MS, CPU idles) --- */
        uint8_t rx[32];
        int n = usb_serial_jtag_read_bytes(rx, sizeof rx, pdMS_TO_TICKS(LOOP_MS));
        for (int i = 0; i < n; i++) {
            if (cmd_linebuf_push(&lb, (char)rx[i])) {
                char reply[TDR_REPLY_MAX];
                if (cmd_execute(&cmd, cmd_linebuf_line(&lb), reply, sizeof reply) > 0) {
                    usb_send(reply);
                    usb_send("\n");
                }
                cmd_linebuf_clear(&lb);
            }
        }
    }
}
