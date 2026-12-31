/*
 * test_host.c - host-side unit tests of the pure-C modules (no ESP-IDF, no hardware)
 *
 * PURPOSE   Checks cmd_parser (commands, errors, line assembler), awake_logic (window
 *           limits 1..240, default 30, persistence abstraction, sleep decision, LED
 *           patterns) and pulse_calc (LEDC maths) against fake hardware operations.
 * USAGE     powershell -File firmware\tests\run_host_tests.ps1
 *           or: gcc -std=c99 -Wall -Wextra -I../main test_host.c ../main/cmd_parser.c
 *               ../main/awake_logic.c ../main/pulse_calc.c -o test_host && ./test_host
 *           Exit code 0 = all checks passed, 1 = at least one failed. Prints the number
 *           of checks.
 * PARAMETERS none. Constants come from ../main/tdr_limits.h.
 * STATUS    verified (host gcc, see firmware/README.md). Says nothing about on-target behaviour.
 * STATE     No files written, no hardware access.
 */
#include <stdio.h>
#include <string.h>
#include "cmd_parser.h"
#include "awake_logic.h"
#include "pulse_calc.h"
#include "genmode.h"

static int g_checks = 0, g_fail = 0;
#define CHECK(cond) do { g_checks++; if (!(cond)) { g_fail++; \
    printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); } } while (0)
#define CHECK_STR(got, want) do { g_checks++; if (strcmp((got), (want)) != 0) { g_fail++; \
    printf("FAIL %s:%d: got \"%s\" want \"%s\"\n", __FILE__, __LINE__, (got), (want)); } } while (0)

/* ---- fake hardware ------------------------------------------------------------------ */
typedef struct {
    uint32_t freq, width;
    int out_on, running, vbus, sleep_req, window_open, bat_ok;
    uint32_t bat, awake_min, nvs_min; int nvs_has, nvs_fail;
    int n_single, n_start, n_stop, n_extend;
    uint32_t gstep; int gon;
    awake_t aw;
} fake_t;

static int f_nvs_load(void *c, uint32_t *m) { fake_t *f = c; if (!f->nvs_has) return -1; *m = f->nvs_min; return 0; }
static int f_nvs_save(void *c, uint32_t m) { fake_t *f = c; if (f->nvs_fail) return -1; f->nvs_min = m; f->nvs_has = 1; return 0; }

static int f_single(void *c) { fake_t *f = c; if (!f->window_open) return TDR_E_WINDOW; if (!f->out_on) return TDR_E_DRV_OFF; if (f->running) return TDR_E_BUSY; f->n_single++; return 0; }
static int f_start(void *c) { fake_t *f = c; if (!f->out_on) return TDR_E_DRV_OFF; f->running = 1; f->n_start++; return 0; }
static int f_stop(void *c) { fake_t *f = c; f->running = 0; f->n_stop++; return 0; }
static int f_setf(void *c, uint32_t v) { ((fake_t *)c)->freq = v; return 0; }
static uint32_t f_getf(void *c) { return ((fake_t *)c)->freq; }
static int f_setw(void *c, uint32_t v) { ((fake_t *)c)->width = v; return 0; }
static uint32_t f_getw(void *c) { return ((fake_t *)c)->width; }
static int f_out(void *c, int on) { fake_t *f = c; if (on && !f->window_open) return TDR_E_WINDOW; f->out_on = on; if (!on) f->running = 0; return 0; }
static int f_outget(void *c) { return ((fake_t *)c)->out_on; }
static int f_aset(void *c, uint32_t m) { fake_t *f = c; int rc = awake_set_minutes(&f->aw, m); return rc == 0 ? 0 : (rc == -1 ? TDR_E_RANGE : TDR_E_HW); }
static uint32_t f_aget(void *c) { return ((fake_t *)c)->aw.minutes; }
static uint32_t f_aleft(void *c) { (void)c; return 1790; }
static int f_aext(void *c) { ((fake_t *)c)->n_extend++; return 0; }
static int f_sleep(void *c) { ((fake_t *)c)->sleep_req = 1; return 0; }
static int f_bat(void *c, uint32_t *mv) { fake_t *f = c; if (!f->bat_ok) return TDR_E_HW; *mv = f->bat; return 0; }
static int f_running(void *c) { return ((fake_t *)c)->running; }
static int f_vbus(void *c) { return ((fake_t *)c)->vbus; }
static const char *f_reason(void *c) { (void)c; return "wake_button"; }
static int f_gset(void *c, uint32_t st) { ((fake_t *)c)->gstep = st; return 0; }
static uint32_t f_gget(void *c) { return ((fake_t *)c)->gstep; }
static int f_gon(void *c, int on) { ((fake_t *)c)->gon = on; return 0; }
static int f_gongot(void *c) { return ((fake_t *)c)->gon; }

static void setup(cmd_t *cmd, tdr_ops_t *ops, fake_t *f)
{
    awake_store_t st = { f_nvs_load, f_nvs_save, f };
    memset(f, 0, sizeof *f);
    f->freq = TDR_FREQ_DEFAULT_HZ; f->width = TDR_WIDTH_DEFAULT_NS; f->window_open = 1;
    f->bat_ok = 1; f->bat = 3987; f->gstep = 10;
    awake_init(&f->aw, &st);
    memset(ops, 0, sizeof *ops);
    ops->ctx = f; ops->pulse_single = f_single; ops->pulse_start = f_start; ops->pulse_stop = f_stop;
    ops->set_freq = f_setf; ops->get_freq = f_getf; ops->set_width = f_setw; ops->get_width = f_getw;
    ops->out_enable = f_out; ops->out_get = f_outget; ops->awake_set = f_aset; ops->awake_get = f_aget;
    ops->awake_left = f_aleft; ops->awake_extend = f_aext; ops->sleep_now = f_sleep; ops->bat_mv = f_bat;
    ops->gen_set_step = f_gset; ops->gen_get_step = f_gget; ops->gen_set_on = f_gon; ops->gen_get_on = f_gongot;
    ops->pulse_running = f_running; ops->vbus = f_vbus; ops->reset_reason = f_reason;
    ops->fw_version = "9.9.9"; ops->build_date = "Jan 1 2026";
    cmd_init(cmd, ops);
}

static const char *run(cmd_t *c, const char *line)
{
    static char buf[TDR_REPLY_MAX];
    cmd_execute(c, line, buf, sizeof buf);
    return buf;
}

static void test_parser(void)
{
    cmd_t c; tdr_ops_t o; fake_t f; setup(&c, &o, &f);

    CHECK_STR(run(&c, "*IDN?"), "tiny-tdr,TinyTDR,fw 9.9.9,built Jan 1 2026");
    CHECK_STR(run(&c, "*idn?"), "tiny-tdr,TinyTDR,fw 9.9.9,built Jan 1 2026");   /* case-insensitive */
    CHECK_STR(run(&c, "  pulse:freq?  "), "1000");
    CHECK_STR(run(&c, "PULSE:FREQ 5000"), "OK");
    CHECK_STR(run(&c, "PULSE:FREQ?"), "5000");
    CHECK_STR(run(&c, "PULSE:FREQ 9"), "ERR range");                              /* below min */
    CHECK_STR(run(&c, "PULSE:FREQ 1000001"), "ERR range");                        /* above max */
    CHECK_STR(run(&c, "PULSE:FREQ 10"), "OK");
    CHECK_STR(run(&c, "PULSE:FREQ 1000000"), "OK");                               /* width 100 ns < 1000 ns period */
}

static void test_parser2(void)
{
    cmd_t c; tdr_ops_t o; fake_t f; setup(&c, &o, &f);
    char buf[TDR_REPLY_MAX];

    CHECK_STR(run(&c, "PULSE:WIDTH 24"), "ERR range");
    CHECK_STR(run(&c, "PULSE:WIDTH 100001"), "ERR range");
    CHECK_STR(run(&c, "PULSE:WIDTH 250"), "OK");
    CHECK_STR(run(&c, "PULSE:WIDTH?"), "250");
    CHECK_STR(run(&c, "PULSE:FREQ 5000000"), "ERR range");
    CHECK_STR(run(&c, "PULSE:FREQ 1000000"), "OK");                               /* 250 ns < 1000 ns */
    CHECK_STR(run(&c, "PULSE:WIDTH 1000"), "ERR range");                          /* width >= period */
    CHECK_STR(run(&c, "PULSE:WIDTH 999"), "OK");
    CHECK_STR(run(&c, "PULSE:FREQ abc"), "ERR syntax");
    CHECK_STR(run(&c, "PULSE:FREQ"), "ERR syntax");
    CHECK_STR(run(&c, "PULSE:FREQ 12 34"), "ERR syntax");
    CHECK_STR(run(&c, "PULSE:FREQ -5"), "ERR syntax");
    CHECK_STR(run(&c, "PULSE:FREQ 99999999999"), "ERR syntax");                   /* > 10 digits */
    CHECK_STR(run(&c, "PULSE:FREQ 4294967296"), "ERR syntax");                    /* > uint32 */
    CHECK_STR(run(&c, "PULSE:FREQ? 1"), "ERR syntax");
    CHECK_STR(run(&c, "SLEEP now"), "ERR syntax");
    CHECK_STR(run(&c, "FOO"), "ERR unknown command");
    CHECK_STR(run(&c, "PULSE:SINGLEXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX"), "ERR unknown command");

    /* driver gating */
    CHECK_STR(run(&c, "PULSE:SINGLE"), "ERR driver off");
    CHECK_STR(run(&c, "PULSE:START"), "ERR driver off");
    CHECK_STR(run(&c, "OUT:ENABLE 2"), "ERR range");
    CHECK_STR(run(&c, "OUT:ENABLE 1"), "OK");
    CHECK_STR(run(&c, "OUT:ENABLE?"), "1");
    CHECK_STR(run(&c, "PULSE:SINGLE"), "OK");
    CHECK(f.n_single == 1);
    CHECK_STR(run(&c, "PULSE:START"), "OK");
    CHECK_STR(run(&c, "PULSE:SINGLE"), "ERR busy");
    CHECK_STR(run(&c, "PULSE:STOP"), "OK");
    CHECK(f.running == 0 && f.n_stop == 1);
    CHECK_STR(run(&c, "OUT:ENABLE 0"), "OK");
    f.window_open = 0;
    CHECK_STR(run(&c, "OUT:ENABLE 1"), "ERR window expired");

    /* SYSTEM:ERROR? remembers and clears the last error */
    CHECK_STR(run(&c, "SYSTEM:ERROR?"), "-4,window expired");
    CHECK_STR(run(&c, "SYSTEM:ERROR?"), "0,No error");

    /* awake / sleep / battery / status */
    f.window_open = 1;
    CHECK_STR(run(&c, "AWAKE:TIME?"), "30");
    CHECK_STR(run(&c, "AWAKE:TIME 0"), "ERR range");
    CHECK_STR(run(&c, "AWAKE:TIME 241"), "ERR range");
    CHECK_STR(run(&c, "AWAKE:TIME 240"), "OK");
    CHECK_STR(run(&c, "AWAKE:TIME?"), "240");
    CHECK_STR(run(&c, "AWAKE:LEFT?"), "1790");
    CHECK_STR(run(&c, "AWAKE:EXTEND"), "OK");
    CHECK(f.n_extend == 1);
    CHECK_STR(run(&c, "BAT?"), "3987");
    f.bat_ok = 0;
    CHECK_STR(run(&c, "BAT?"), "ERR hardware");
    f.bat_ok = 1;
    CHECK_STR(run(&c, "STATUS?"),
        "awake_left=1790 out_enable=0 pulse_state=idle vbus=0 vbat_mV=3987 reset_reason=wake_button gen=0 step=10");
    f.vbus = 1; f.running = 1; f.out_on = 1; f.bat_ok = 0;
    CHECK_STR(run(&c, "STATUS?"),
        "awake_left=1790 out_enable=1 pulse_state=running vbus=1 vbat_mV=NA reset_reason=wake_button gen=0 step=10");
    CHECK_STR(run(&c, "SLEEP"), "OK");
    CHECK(f.sleep_req == 1);

    /* empty line: no reply */
    CHECK(cmd_execute(&c, "   ", buf, sizeof buf) == 0);
    CHECK(cmd_execute(&c, "", buf, sizeof buf) == 0);
}

static void test_linebuf(void)
{
    cmd_linebuf_t lb; const char *s = "*IDN?\r\nBAT?\n"; int lines = 0; size_t i;
    cmd_linebuf_init(&lb);
    for (i = 0; s[i]; i++) {
        if (cmd_linebuf_push(&lb, s[i])) {
            lines++;
            if (lines == 1) CHECK_STR(cmd_linebuf_line(&lb), "*IDN?");
            if (lines == 2) CHECK_STR(cmd_linebuf_line(&lb), "BAT?");
            cmd_linebuf_clear(&lb);
        }
    }
    CHECK(lines == 2);

    /* overflow: over-long line is rejected, next line is fine */
    {
        cmd_t c; tdr_ops_t o; fake_t f; int done = 0; setup(&c, &o, &f);
        cmd_linebuf_clear(&lb);
        for (i = 0; i < TDR_LINE_MAX + 20; i++) CHECK(cmd_linebuf_push(&lb, 'A') == 0);
        done = cmd_linebuf_push(&lb, '\n');
        CHECK(done == 1);
        CHECK_STR(run(&c, cmd_linebuf_line(&lb)), "ERR unknown command");
        cmd_linebuf_clear(&lb);
        for (i = 0; "BAT?"[i]; i++) cmd_linebuf_push(&lb, "BAT?"[i]);
        CHECK(cmd_linebuf_push(&lb, '\n') == 1);
        CHECK_STR(run(&c, cmd_linebuf_line(&lb)), "3987");
    }
}

static void test_awake(void)
{
    fake_t f; awake_t a; awake_store_t st = { f_nvs_load, f_nvs_save, &f };
    int64_t t0 = 1000000; /* arbitrary start [us] */

    memset(&f, 0, sizeof f);
    awake_init(&a, &st);
    CHECK(a.minutes == 30);                          /* default when nothing stored */
    awake_start(&a, t0);
    CHECK(awake_left_s(&a, t0) == 1800);
    CHECK(!awake_expired(&a, t0));
    CHECK(awake_left_s(&a, t0 + 1) == 1800);         /* rounds up */
    CHECK(awake_left_s(&a, t0 + 1800000000ll - 1) == 1);
    CHECK(awake_expired(&a, t0 + 1800000000ll));
    CHECK(awake_left_s(&a, t0 + 1800000000ll) == 0);

    CHECK(awake_set_minutes(&a, 0) == -1);           /* limits */
    CHECK(awake_set_minutes(&a, 241) == -1);
    CHECK(!f.nvs_has);                               /* rejected values are not persisted */
    CHECK(awake_set_minutes(&a, 1) == 0 && f.nvs_min == 1);
    CHECK(awake_set_minutes(&a, 240) == 0 && f.nvs_min == 240);
    awake_start(&a, t0);
    CHECK(awake_left_s(&a, t0) == 240u * 60u);

    /* persistence: a new instance reads the stored value */
    { awake_t b; awake_init(&b, &st); CHECK(b.minutes == 240); }
    /* corrupt stored value falls back to default */
    f.nvs_min = 9999; { awake_t b; awake_init(&b, &st); CHECK(b.minutes == 30); }
    f.nvs_min = 0;    { awake_t b; awake_init(&b, &st); CHECK(b.minutes == 30); }
    /* save failure is reported and the value is kept unchanged */
    f.nvs_min = 45; f.nvs_fail = 1;
    { awake_t b; awake_init(&b, &st); CHECK(b.minutes == 45); CHECK(awake_set_minutes(&b, 50) == -2); CHECK(b.minutes == 45); }

    /* extend restarts from now, window never exceeds 240 minutes from now */
    f.nvs_fail = 0; awake_set_minutes(&a, 240);
    awake_start(&a, t0);
    awake_extend(&a, t0 + 3600000000ll);              /* 1 h later */
    CHECK(awake_left_s(&a, t0 + 3600000000ll) == 240u * 60u);
    /* changing minutes while running does not change the running window */
    awake_set_minutes(&a, 5);
    CHECK(awake_left_s(&a, t0 + 3600000000ll) == 240u * 60u);

    /* sleep decision (VBUS rule) */
    CHECK(awake_next_action(0, 0, 0) == POWER_STAY_AWAKE);
    CHECK(awake_next_action(0, 1, 0) == POWER_STAY_AWAKE);
    CHECK(awake_next_action(1, 0, 0) == POWER_DEEP_SLEEP);
    CHECK(awake_next_action(1, 1, 0) == POWER_WAIT_VBUS_LOW);
    CHECK(awake_next_action(0, 0, 1) == POWER_DEEP_SLEEP);     /* SLEEP command */
    CHECK(awake_next_action(0, 1, 1) == POWER_WAIT_VBUS_LOW);

    /* LED patterns: duty and mode priority */
    {
        uint32_t s, on_awake = 0, on_drv = 0, on_low = 0, on_off = 0;
        for (s = 0; s < TDR_LED_CYCLE_SLOTS; s++) {
            on_awake += (uint32_t)led_level(LED_MODE_AWAKE, s);
            on_drv += (uint32_t)led_level(LED_MODE_DRIVER_ON, s);
            on_low += (uint32_t)led_level(LED_MODE_LOW_BATTERY, s);
            on_off += (uint32_t)led_level(LED_MODE_OFF, s);
        }
        CHECK(on_awake == 1 && on_drv == 4 && on_low == 20 && on_off == 0);
        CHECK(led_level(LED_MODE_AWAKE, 40) == 1);               /* wraps */
        CHECK(led_select_mode(0, 1, 1) == LED_MODE_OFF);
        CHECK(led_select_mode(1, 1, 1) == LED_MODE_LOW_BATTERY);
        CHECK(led_select_mode(1, 0, 1) == LED_MODE_DRIVER_ON);
        CHECK(led_select_mode(1, 0, 0) == LED_MODE_AWAKE);
        CHECK(led_slots_until_change(LED_MODE_AWAKE, 0) == 1);   /* on for one slot */
        CHECK(led_slots_until_change(LED_MODE_AWAKE, 1) == 39);  /* off until next flash */
        CHECK(led_slots_until_change(LED_MODE_OFF, 7) == TDR_LED_CYCLE_SLOTS);
    }
}


static void test_gen(void)
{
    cmd_t c; tdr_ops_t o; fake_t f; setup(&c, &o, &f);
    uint32_t s, b, d;
    /* 1-2-5 series 1 kHz .. 100 MHz */
    CHECK(gen_freq_hz(1) == 1000 && gen_freq_hz(2) == 2000 && gen_freq_hz(3) == 5000 && gen_freq_hz(4) == 10000);
    CHECK(gen_freq_hz(13) == 10000000 && gen_freq_hz(14) == 20000000 && gen_freq_hz(15) == 50000000 && gen_freq_hz(16) == 100000000);
    CHECK(gen_freq_hz(0) == 0 && gen_freq_hz(17) == 0);
    for (s = 1; s <= 14; s++) CHECK(gen_reachable(s));
    CHECK(!gen_reachable(15) && !gen_reachable(16) && !gen_reachable(0));
    CHECK(gen_next_step(1) == 2 && gen_next_step(13) == 14 && gen_next_step(14) == 1 && gen_next_step(0) == 1);
    /* LEDC maths: exact 50 % duty, divider >= 1 */
    for (s = 1; s <= 14; s++) {
        CHECK(gen_ledc_square(gen_freq_hz(s), &b, &d) == 0);
        CHECK(d * 2u == (1u << b));
        CHECK(((uint64_t)gen_freq_hz(s) << b) <= TDR_LEDC_CLK_HZ);
    }
    CHECK(gen_ledc_square(20000000, &b, &d) == 0 && b == 2 && d == 2);
    CHECK(gen_ledc_square(50000000, &b, &d) == -1);
    /* blink codes: unique, correct flash counts, within cycle */
    for (s = 1; s <= 14; s++) {
        uint32_t cyc = gen_led_cycle(s), i, rises = 0, longs = 0, shorts = 0, run = 0;
        for (i = 0; i < cyc; i++) {
            if (gen_led_level(s, i)) { run++; if (i == 0 || !gen_led_level(s, i - 1)) rises++; }
            else { if (run >= 6) longs++; else if (run > 0) shorts++; run = 0; }
        }
        CHECK(longs == (s - 1) / 3 + 1);
        CHECK(shorts == (s - 1) % 3 + 1);
        CHECK(rises == longs + shorts);
        CHECK(gen_led_level(s, cyc - 1) == 0);               /* ends dark: pause before repeat */
    }
    {   /* all patterns differ pairwise */
        uint32_t a, bb, i, same;
        for (a = 1; a <= 14; a++) for (bb = a + 1; bb <= 14; bb++) {
            uint32_t n = gen_led_cycle(a) > gen_led_cycle(bb) ? gen_led_cycle(a) : gen_led_cycle(bb);
            same = 1;
            for (i = 0; i < n * 2; i++) if (gen_led_level(a, i) != gen_led_level(bb, i)) { same = 0; break; }
            CHECK(!same);
        }
    }
    CHECK(gen_alarm_level(0) == 1 && gen_alarm_level(1) == 1 && gen_alarm_level(2) == 0 && gen_alarm_level(3) == 0 && gen_alarm_level(4) == 1);
    /* button: short click, long press, wake-up press swallowed */
    {
        btn_t bt; int i; btn_event_t ev;
        btn_init(&bt, 0);
        CHECK(btn_update(&bt, 1, 50) == BTN_NONE && btn_update(&bt, 1, 50) == BTN_NONE);
        CHECK(btn_update(&bt, 0, 50) == BTN_SHORT);
        CHECK(btn_update(&bt, 0, 50) == BTN_NONE);
        btn_init(&bt, 0); ev = BTN_NONE;
        for (i = 0; i < 25; i++) { btn_event_t e = btn_update(&bt, 1, 50); if (e != BTN_NONE) ev = e; }
        CHECK(ev == BTN_LONG);
        CHECK(btn_update(&bt, 0, 50) == BTN_NONE);           /* release after long press: no extra short */
        btn_init(&bt, 1);                                   /* woke by this press */
        CHECK(btn_update(&bt, 1, 50) == BTN_NONE);
        CHECK(btn_update(&bt, 0, 50) == BTN_NONE);          /* swallowed */
        CHECK(btn_update(&bt, 1, 50) == BTN_NONE && btn_update(&bt, 0, 50) == BTN_SHORT);  /* next click counts */
    }
    /* persistent configuration sanitising */
    {
        tdr_cfg_t k; cfg_default(&k);
        CHECK(cfg_sanitize(&k) == 0 && k.gen_step == 10 && k.gen_on == 0);
        k.gen_step = 15; CHECK(cfg_sanitize(&k) == 1 && k.gen_step == 10);
        k.gen_on = 7; CHECK(cfg_sanitize(&k) == 1 && k.gen_on == 0);
        k.freq_hz = 5; CHECK(cfg_sanitize(&k) == 1 && k.freq_hz == TDR_FREQ_DEFAULT_HZ);
        k.version = 99; k.gen_step = 3; k.gen_on = 1; CHECK(cfg_sanitize(&k) == 1 && k.version == CFG_VERSION && k.gen_on == 0);
        cfg_default(&k); k.gen_step = 14; k.gen_on = 1; k.freq_hz = 20000; k.width_ns = 500;
        CHECK(cfg_sanitize(&k) == 0 && k.gen_step == 14 && k.gen_on == 1 && k.freq_hz == 20000 && k.width_ns == 500);
    }
    /* commands */
    CHECK_STR(run(&c, "GEN:STEP?"), "10,1000000");
    CHECK_STR(run(&c, "GEN:STEP 13"), "OK");
    CHECK_STR(run(&c, "gen:step?"), "13,10000000");
    CHECK_STR(run(&c, "GEN:STEP 15"), "ERR range");
    CHECK_STR(run(&c, "GEN:STEP 0"), "ERR range");
    CHECK_STR(run(&c, "GEN:STEP x"), "ERR syntax");
    CHECK_STR(run(&c, "GEN:STEP"), "ERR syntax");
    CHECK_STR(run(&c, "GEN:ON"), "OK");
    CHECK(f.gon == 1);
    CHECK_STR(run(&c, "GEN:OFF"), "OK");
    CHECK(f.gon == 0);
    CHECK_STR(run(&c, "GEN:ON 1"), "ERR syntax");
    CHECK_STR(run(&c, "GEN:TABLE?"), "1:1k,2:2k,3:5k,4:10k,5:20k,6:50k,7:100k,8:200k,9:500k,10:1M,11:2M,12:5M,13:10M,14:20M,15:50M(NA),16:100M(NA)");
    CHECK(strstr(run(&c, "STATUS?"), "gen=0 step=13") != NULL);
}

static void test_pulse_calc(void)
{
    uint32_t bits = 0, duty = 0, act = 0;
    CHECK(pulse_calc_check(1000, 100) == 0);
    CHECK(pulse_calc_check(9, 100) == -1);
    CHECK(pulse_calc_check(1000000, 24) == -1);
    CHECK(pulse_calc_check(1000000, 1000) == -2);
    CHECK(pulse_calc_check(1000000, 999) == 0);
    CHECK(pulse_calc_check(10, 100000) == 0);

    /* 1 kHz: 14 bits (1000 * 2^14 = 16.4 M <= 80 M). 100 ns = 1.6384 counts -> 2 -> 122 ns */
    CHECK(pulse_calc_ledc(1000, 100, &bits, &duty, &act) == 0);
    CHECK(bits == 14 && duty == 2 && act == 122);
    /* 1 MHz: 6 bits (1e6 * 64 = 64 M <= 80 M; 128 M > 80 M). 500 ns = 32 counts */
    CHECK(pulse_calc_ledc(1000000, 500, &bits, &duty, &act) == 0);
    CHECK(bits == 6 && duty == 32 && act == 500);
    /* 1 MHz, 25 ns -> 1.6 counts -> 2 -> 31 ns (granularity 15.6 ns) */
    CHECK(pulse_calc_ledc(1000000, 25, &bits, &duty, &act) == 0);
    CHECK(bits == 6 && duty == 2 && act == 31);
    /* very long width close to period never reaches full duty */
    CHECK(pulse_calc_ledc(1000000, 999, &bits, &duty, &act) == 0);
    CHECK(duty == 63);
    /* 10 Hz: 14 bits, divider = 80e6 / (10 * 16384) = 488 <= 1023 */
    CHECK(pulse_calc_ledc(10, 100000, &bits, &duty, &act) == 0);
    CHECK(bits == 14 && duty >= 1);
    /* rejected inputs leave outputs untouched */
    bits = 77;
    CHECK(pulse_calc_ledc(5, 100, &bits, &duty, &act) == -1 && bits == 77);
    CHECK(pulse_calc_ledc(1000000, 1000, &bits, &duty, &act) == -2);
    /* every legal frequency keeps bits*freq within the LEDC clock */
    {
        uint32_t fr; int ok = 1;
        for (fr = TDR_FREQ_MIN_HZ; fr <= TDR_FREQ_MAX_HZ; fr += 997)
            if (pulse_calc_ledc(fr, TDR_WIDTH_MIN_NS, &bits, &duty, &act) == 0 &&
                (((uint64_t)fr << bits) > TDR_LEDC_CLK_HZ || bits < 1 || bits > 14)) ok = 0;
        CHECK(ok);
    }
}

int main(void)
{
    test_parser();
    test_parser2();
    test_linebuf();
    test_awake();
    test_pulse_calc();
    test_gen();
    printf("%d checks, %d failed\n", g_checks, g_fail);
    return g_fail ? 1 : 0;
}
