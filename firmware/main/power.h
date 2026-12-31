/*
 * power.h - board power control of the Tiny TDR (ESP-IDF 5.x): driver switch, sensors,
 *           light sleep, deep sleep
 *
 * PURPOSE   Hardware side of the power model: DRV_EN_N (driver supply), VBUS_SENSE,
 *           VBAT_SENSE (on-demand ADC), LED, button, wake-up reason, light sleep (used
 *           only on battery with nothing running) and deep sleep with wake sources.
 * USAGE     power_init();                       // first call at boot; releases GPIO holds
 *           power_drv_enable(1);                // switches the driver supply (no delay here)
 *           power_vbus(); power_vbat_mv(&mv);
 *           power_led(level);
 *           power_light_sleep_ms(ms);           // only when VBUS is low
 *           power_deep_sleep();                 // never returns
 *           power_reset_reason() -> "poweron" | "wake_button" | "wake_vbus" | "sw" | ...
 * STATE     Owns GPIO2/3/4/5/7 (GPIO6 belongs to pulse.c). Deep sleep: DRV_EN_N held HIGH,
 *           PULSE and LED held LOW (gpio hold), wake on BTN_WAKE LOW and (if VBUS is low at
 *           entry) on VBUS_SENSE HIGH.
 * STATUS    untested on hardware [?]; written against ESP-IDF 5.2+ (ADC_ATTEN_DB_12), not
 *           compiled here. Battery accuracy: unverified [?].
 */
#ifndef POWER_H
#define POWER_H

#include <stdint.h>

void power_init(void);
void power_drv_enable(int on);
int  power_drv_is_on(void);
int  power_vbus(void);
int  power_button_pressed(void);
void power_led(int on);
/* Battery voltage in mV (average of 16 ADC samples x divider ratio). Returns 0 or TDR_E_HW. */
int  power_vbat_mv(uint32_t *mv);
const char *power_reset_reason(void);
void power_light_sleep_ms(uint32_t ms);
void power_deep_sleep(void) __attribute__((noreturn));

#endif /* POWER_H */
