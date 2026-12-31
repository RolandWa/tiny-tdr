/*
 * pulse.h - pulse generation on PULSE (GPIO6) for the Tiny TDR (ESP-IDF 5.x)
 *
 * PURPOSE   Single pulses (RMT, 25 ns resolution) and continuous pulse trains (LEDC,
 *           frequency + width) on the pin that feeds the SY58600U through 150 ohm and
 *           100 nF. The driver turns the GPIO edge into its fast CML edge.
 * USAGE     pulse_init();                      // pin low, nothing running
 *           pulse_single(width_ns);            // 0 = done, TDR_E_* otherwise
 *           pulse_start(freq_hz, width_ns);    // continuous train
 *           pulse_stop(); pulse_is_running();
 *         Limits: tdr_limits.h (TDR_FREQ_*, TDR_WIDTH_*). Arguments must already be validated
 *         by pulse_calc_check() (the command parser does that); functions re-check anyway.
 * STATE     Owns GPIO6 (RMT channel or LEDC channel, released after use; pin returns to
 *           output LOW). Not thread-safe: called from the single command task only.
 * STATUS    untested on hardware [?]; code written against ESP-IDF 5.x, not compiled
 *           (no ESP-IDF on this workstation, see README).
 */
#ifndef PULSE_H
#define PULSE_H

#include <stdint.h>

void pulse_init(void);
int  pulse_single(uint32_t width_ns);
int  pulse_start(uint32_t freq_hz, uint32_t width_ns);
int  pulse_start_square(uint32_t freq_hz);   /* generator mode: 50 % duty, freq 1 Hz..40 MHz (gen_ledc_square) */
void pulse_stop(void);
int  pulse_is_running(void);

#endif /* PULSE_H */
