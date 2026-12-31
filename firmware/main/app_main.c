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
 * STATE     Writes NVS key tdr/awake_min only on AWAKE:TIME. Drives GPIO2/3/4/5/6/7.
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
#include "power.h"
#include "pulse.h"
#include "tdr_limits.h"

/* Firmware version string reported by *IDN? (semantic version, set by hand). */
#define FW_VERSION "0.1.0"
/* USB CDC ring-buffer sizes [bytes]; commands are < 64 bytes, replies < 160. */
#define USB_RX_BUF 256
#define USB_TX_BUF 256
/* Timeout for one USB write [ms]; without a host the write must not block the loop. */
#define USB_TX_TIMEOUT_MS 20
/* Command-loop period while awake with USB or a running train [ms] = one LED slot. */
#define LOOP_MS TDR_LED_SLOT_MS
/* NVS namespace and key of the persisted awake-window length. */
#define NVS_NS  "tdr"
#define NVS_KEY "awake_min"

typedef struct {
    awake_t aw;
    nvs_handle_t nvs;
    int nvs_ok;
    uint32_t freq, width;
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

/* ---- operations for the parser ------------------------------------------------------- */
static void refresh_battery(void)
{
    uint32_t mv;
    if (power_vbat_mv(&mv) == TDR_OK) A.low_battery = (mv < TDR_VBAT_LOW_MV);
}

static int op_single(void *c)
{
    (void)c;
    if (!window_open()) return TDR_E_WINDOW;
    if (!power_drv_is_on()) return TDR_E_DRV_OFF;
    return pulse_single(A.width);
}
static int op_start(void *c)
{
    (void)c;
    if (!window_open()) return TDR_E_WINDOW;
    if (!power_drv_is_on()) return TDR_E_DRV_OFF;
    return pulse_start(A.freq, A.width);
}
static int op_stop(void *c) { (void)c; pulse_stop(); return TDR_OK; }
static int op_set_freq(void *c, uint32_t hz)
{
    (void)c; A.freq = hz;
    return pulse_is_running() ? pulse_start(A.freq, A.width) : TDR_OK; /* apply live */
}
static uint32_t op_get_freq(void *c) { (void)c; return A.freq; }
static int op_set_width(void *c, uint32_t ns)
{
    (void)c; A.width = ns;
    return pulse_is_running() ? pulse_start(A.freq, A.width) : TDR_OK;
}
static uint32_t op_get_width(void *c) { (void)c; return A.width; }
static int op_out_enable(void *c, int on)
{
    (void)c;
    if (!on) { pulse_stop(); power_drv_enable(0); return TDR_OK; }
    if (!window_open()) return TDR_E_WINDOW;
    if (!power_drv_is_on()) {
        refresh_battery();
        power_drv_enable(1);
        vTaskDelay(pdMS_TO_TICKS(TDR_DRV_STARTUP_MS) + 1); /* start-up delay before any pulse */
    }
    return TDR_OK;
}
static int op_out_get(void *c) { (void)c; return power_drv_is_on(); }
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
    A.freq = TDR_FREQ_DEFAULT_HZ;
    A.width = TDR_WIDTH_DEFAULT_NS;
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
        .pulse_running = op_running, .vbus = op_vbus, .reset_reason = op_reason,
        .fw_version = FW_VERSION, .build_date = __DATE__ " " __TIME__,
    };
    cmd_t cmd; cmd_init(&cmd, &ops);
    cmd_linebuf_t lb; cmd_linebuf_init(&lb);
    int active = 1;                    /* 1 while the awake window is open */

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

        /* --- status LED (tiny duty) --- */
        led_mode_t mode = led_select_mode(active, A.low_battery, power_drv_is_on());
        power_led(led_level(mode, slot));

        /* --- idle strategy --- */
        if (active && !vbus && !pulse_is_running() && !power_drv_is_on()) {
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
