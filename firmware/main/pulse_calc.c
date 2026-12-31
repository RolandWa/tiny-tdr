/*
 * pulse_calc.c - see pulse_calc.h (algorithm and status documented there).
 * Pure C99, host-testable.
 */
#include "pulse_calc.h"
#include "tdr_limits.h"

#define NS_PER_S 1000000000ull /* nanoseconds per second (unit conversion) */

int pulse_calc_check(uint32_t freq_hz, uint32_t width_ns)
{
    if (freq_hz < TDR_FREQ_MIN_HZ || freq_hz > TDR_FREQ_MAX_HZ) return -1;
    if (width_ns < TDR_WIDTH_MIN_NS || width_ns > TDR_WIDTH_MAX_NS) return -1;
    /* width >= period  <=>  width * freq >= 1e9 (64-bit: max 1e5 * 1e6 = 1e11) */
    if ((uint64_t)width_ns * freq_hz >= NS_PER_S) return -2;
    return 0;
}

int pulse_calc_ledc(uint32_t freq_hz, uint32_t width_ns,
                    uint32_t *bits, uint32_t *duty, uint32_t *actual_ns)
{
    int rc = pulse_calc_check(freq_hz, width_ns);
    if (rc != 0) return rc;

    uint32_t b = TDR_LEDC_MAX_BITS;
    while (b > 1 && ((uint64_t)freq_hz << b) > TDR_LEDC_CLK_HZ) b--;

    uint64_t full = 1ull << b;                                  /* counts per period */
    uint64_t d = ((uint64_t)width_ns * freq_hz * full + NS_PER_S / 2) / NS_PER_S;
    if (d < 1) d = 1;                    /* a zero duty would produce no pulse */
    if (d >= full) d = full - 1;         /* a full duty would produce a constant level */

    if (bits) *bits = b;
    if (duty) *duty = (uint32_t)d;
    if (actual_ns) *actual_ns = (uint32_t)((d * NS_PER_S) / ((uint64_t)freq_hz * full));
    return 0;
}
