/*
 * power.c - see power.h (purpose, usage, state, status documented there).
 */
#include "power.h"
#include "esp_idf_version.h"
/* IDF 6.x renamed the deep-sleep GPIO wake API (esp_deep_sleep_enable_gpio_wakeup -> ..._on_hp_periph_powerdown) [V build 2026-12-31] */
#if ESP_IDF_VERSION >= ESP_IDF_VERSION_VAL(6, 0, 0)
#define esp_deep_sleep_enable_gpio_wakeup esp_sleep_enable_gpio_wakeup_on_hp_periph_powerdown
#endif
#include "board_pins.h"
#include "cmd_parser.h"   /* TDR_OK / TDR_E_HW */

#include "driver/gpio.h"
#include "esp_adc/adc_oneshot.h"
#include "esp_adc/adc_cali.h"
#include "esp_adc/adc_cali_scheme.h"
#include "esp_rom_sys.h"
#include "esp_sleep.h"
#include "esp_system.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

/* ---- constants ---------------------------------------------------------------------- */
/* Dummy ADC conversions before averaging [count]: the sample-and-hold capacitor of the ADC
 * is charged through the ~235 k divider impedance; the 100 nF on the node supplies most of
 * the charge, discarded samples let the node recover. Estimate [?]. */
#define VBAT_SETTLE_SAMPLES 4
/* Samples averaged for one reading [count]; reduces noise by about 1/sqrt(16). [?] */
#define VBAT_AVG_SAMPLES    16
/* Pause between ADC samples [ms]; lets the 100 nF recover from the sampling kick-back
 * (time constant 235 k x 100 nF = 23.5 ms; 2 ms spacing is a compromise with read time). */
#define VBAT_SAMPLE_GAP_MS  2
/* ADC full scale without calibration [mV] for 12 dB attenuation (nominal about 2500 mV;
 * only used if eFuse calibration is missing). [?] */
#define VBAT_UNCAL_FULLSCALE_MV 2500
#define ADC_RAW_MAX         4095 /* 12-bit ADC */

static int s_drv_on = 0;

static void gpio_out(int pin, int level)
{
    gpio_reset_pin(pin);
    gpio_set_pull_mode(pin, GPIO_FLOATING);
    gpio_set_direction(pin, GPIO_MODE_OUTPUT);
    gpio_set_level(pin, level);
}

void power_init(void)
{
    /* After deep sleep the pads are still held: configure the levels first, then release
     * the hold, so that DRV_EN_N never glitches low. */
    gpio_out(PIN_DRV_EN_N, 1);               /* driver OFF */
    gpio_out(PIN_LED_STATUS, 1 - LED_ACTIVE_LEVEL);
    gpio_hold_dis(PIN_DRV_EN_N);
    gpio_hold_dis(PIN_LED_STATUS);
    gpio_hold_dis(PIN_PULSE);
    gpio_deep_sleep_hold_dis();
    s_drv_on = 0;

    /* Inputs: external pull-up (BTN) / divider (VBUS) on the PCB, so no internal pulls. */
    gpio_config_t in = {
        .pin_bit_mask = (1ull << PIN_BTN_WAKE) | (1ull << PIN_VBUS_SENSE),
        .mode = GPIO_MODE_INPUT, .pull_up_en = GPIO_PULLUP_DISABLE,
        .pull_down_en = GPIO_PULLDOWN_DISABLE, .intr_type = GPIO_INTR_DISABLE,
    };
    gpio_config(&in);
}

void power_drv_enable(int on)
{
    gpio_set_level(PIN_DRV_EN_N, on ? DRV_EN_ACTIVE_LEVEL : 1 - DRV_EN_ACTIVE_LEVEL);
    s_drv_on = on ? 1 : 0;
}

int power_drv_is_on(void) { return s_drv_on; }
int power_vbus(void) { return gpio_get_level(PIN_VBUS_SENSE) == VBUS_ACTIVE_LEVEL; }
int power_button_pressed(void) { return gpio_get_level(PIN_BTN_WAKE) == BTN_WAKE_ACTIVE_LEVEL; }
void power_led(int on) { gpio_set_level(PIN_LED_STATUS, on ? LED_ACTIVE_LEVEL : 1 - LED_ACTIVE_LEVEL); }

int power_vbat_mv(uint32_t *mv)
{
    /* ADC is created for the measurement and deleted afterwards: nothing runs while idle. */
    adc_oneshot_unit_handle_t adc = NULL;
    adc_cali_handle_t cali = NULL;
    int rc = TDR_E_HW;
    adc_oneshot_unit_init_cfg_t uc = { .unit_id = ADC_UNIT_1 };
    if (adc_oneshot_new_unit(&uc, &adc) != ESP_OK) return TDR_E_HW;

    adc_oneshot_chan_cfg_t cc = { .atten = ADC_ATTEN_DB_12, .bitwidth = ADC_BITWIDTH_DEFAULT };
    if (adc_oneshot_config_channel(adc, (adc_channel_t)VBAT_ADC_CHANNEL, &cc) != ESP_OK) goto out;

    int have_cali = 0;
    adc_cali_curve_fitting_config_t kc = {
        .unit_id = ADC_UNIT_1, .chan = (adc_channel_t)VBAT_ADC_CHANNEL,
        .atten = ADC_ATTEN_DB_12, .bitwidth = ADC_BITWIDTH_DEFAULT,
    };
    if (adc_cali_create_scheme_curve_fitting(&kc, &cali) == ESP_OK) have_cali = 1;

    int raw = 0;
    for (int i = 0; i < VBAT_SETTLE_SAMPLES; i++) {
        adc_oneshot_read(adc, (adc_channel_t)VBAT_ADC_CHANNEL, &raw);
        vTaskDelay(pdMS_TO_TICKS(VBAT_SAMPLE_GAP_MS) ? pdMS_TO_TICKS(VBAT_SAMPLE_GAP_MS) : 1);
    }
    int64_t sum = 0;
    for (int i = 0; i < VBAT_AVG_SAMPLES; i++) {
        if (adc_oneshot_read(adc, (adc_channel_t)VBAT_ADC_CHANNEL, &raw) != ESP_OK) goto out;
        sum += raw;
        vTaskDelay(pdMS_TO_TICKS(VBAT_SAMPLE_GAP_MS) ? pdMS_TO_TICKS(VBAT_SAMPLE_GAP_MS) : 1);
    }
    int avg = (int)(sum / VBAT_AVG_SAMPLES);
    int pin_mv = 0;
    if (have_cali) {
        if (adc_cali_raw_to_voltage(cali, avg, &pin_mv) != ESP_OK) goto out;
    } else {
        pin_mv = avg * VBAT_UNCAL_FULLSCALE_MV / ADC_RAW_MAX;   /* rough, uncalibrated */
    }
    *mv = (uint32_t)pin_mv * VBAT_DIVIDER_RATIO;
    rc = TDR_OK;
out:
    if (cali) adc_cali_delete_scheme_curve_fitting(cali);
    adc_oneshot_del_unit(adc);
    return rc;
}

const char *power_reset_reason(void)
{
    switch (esp_sleep_get_wakeup_cause()) {
    case ESP_SLEEP_WAKEUP_GPIO: {
        /* Which pin woke us: GPIO2 (button) or GPIO4 (VBUS). */
        uint32_t st = (uint32_t)esp_sleep_get_gpio_wakeup_status();
        if (st & (1u << PIN_BTN_WAKE)) return "wake_button";
        if (st & (1u << PIN_VBUS_SENSE)) return "wake_vbus";
        return "wake_gpio";
    }
    default: break;
    }
    switch (esp_reset_reason()) {
    case ESP_RST_POWERON:  return "poweron";
    case ESP_RST_SW:       return "sw";
    case ESP_RST_BROWNOUT: return "brownout";
    case ESP_RST_PANIC:    return "panic";
    case ESP_RST_DEEPSLEEP: return "deepsleep";
    default:               return "other";
    }
}

void power_light_sleep_ms(uint32_t ms)
{
    /* Used only when VBUS is low (no USB host possible) and no pulse train runs (LEDC clock
     * would stop). Wake on timer or when USB appears. */
    if (ms == 0) return;
    esp_sleep_enable_timer_wakeup((uint64_t)ms * 1000ull);
    gpio_wakeup_enable(PIN_VBUS_SENSE, GPIO_INTR_HIGH_LEVEL);
    gpio_wakeup_enable(PIN_BTN_WAKE, GPIO_INTR_LOW_LEVEL);   /* button press ends light sleep (generator step / stop) */
    esp_sleep_enable_gpio_wakeup();
    esp_light_sleep_start();
}

void power_deep_sleep(void)
{
    /* Outputs to their safe levels before holding them through deep sleep. */
    gpio_set_level(PIN_DRV_EN_N, 1);                       /* driver supply OFF */
    gpio_set_level(PIN_PULSE, 0);
    gpio_set_level(PIN_LED_STATUS, 1 - LED_ACTIVE_LEVEL);
    s_drv_on = 0;
    gpio_hold_en(PIN_DRV_EN_N);
    gpio_hold_en(PIN_PULSE);
    gpio_hold_en(PIN_LED_STATUS);
    gpio_deep_sleep_hold_en();

    /* Wake on button LOW always; wake on VBUS HIGH only if VBUS is LOW now, otherwise the
     * chip would wake immediately. Per-pin levels via two calls (ESP32-C3 supports a level
     * per pin in deep-sleep GPIO wake-up) [?]. */
    esp_deep_sleep_enable_gpio_wakeup(1ull << PIN_BTN_WAKE, ESP_GPIO_WAKEUP_GPIO_LOW);
    if (!power_vbus())
        esp_deep_sleep_enable_gpio_wakeup(1ull << PIN_VBUS_SENSE, ESP_GPIO_WAKEUP_GPIO_HIGH);
    esp_deep_sleep_start();
    for (;;) { }   /* not reached */
}
