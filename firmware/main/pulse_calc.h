/*
 * pulse_calc.h - pure-C pulse timing maths (no ESP-IDF)
 *
 * PURPOSE   Convert a requested repetition frequency and pulse width into LEDC timer
 *           settings (duty resolution in bits and duty count) and report the width
 *           that is actually achieved.
 * USAGE     pulse_calc_ledc(freq_hz, width_ns, &bits, &duty, &actual_ns);
 *           Returns 0 on success, -1 if freq/width are outside tdr_limits.h, -2 if the
 *           width is not shorter than the period.
 * ALGORITHM bits = largest b in [1, TDR_LEDC_MAX_BITS] with freq * 2^b <= LEDC clock
 *           (so the LEDC divider stays >= 1); duty = round(width * freq * 2^b / 1e9),
 *           clamped to [1, 2^b - 1]; actual = duty / (freq * 2^b). Granularity is
 *           1 / (freq * 2^b), i.e. 12.5..25 ns.
 * STATUS    Maths [V] by host tests (tests/test_host.c); LEDC behaviour on hardware [?].
 */
#ifndef PULSE_CALC_H
#define PULSE_CALC_H

#include <stdint.h>

int pulse_calc_ledc(uint32_t freq_hz, uint32_t width_ns,
                    uint32_t *bits, uint32_t *duty, uint32_t *actual_ns);

/* Returns 0 if freq and width are individually in range and width < period, else
 * -1 (out of range) or -2 (width >= period). Used by the command parser. */
int pulse_calc_check(uint32_t freq_hz, uint32_t width_ns);

#endif /* PULSE_CALC_H */
