/*
 * cmd_parser.c - see cmd_parser.h (usage, errors, status documented there).
 *
 * Algorithm: tokenise "<NAME>[ <arg>]" (NAME upper-cased, arg must be a plain unsigned
 * decimal), dispatch with a chain of strcmp(), call the matching ops function, format
 * the reply. No dynamic memory, no ESP-IDF; C99.
 */
#include "cmd_parser.h"
#include "pulse_calc.h"
#include "genmode.h"
#include <stdio.h>
#include <string.h>

#define NAME_MAX_LEN 24 /* longest command name ("PULSE:WIDTH?" = 12) plus margin [chars] */

void cmd_init(cmd_t *c, const tdr_ops_t *ops)
{
    c->ops = ops;
    c->last_err = 0;
}

static const char *err_text(int e)
{
    switch (e) {
    case TDR_E_RANGE:   return "range";
    case TDR_E_DRV_OFF: return "driver off";
    case TDR_E_BUSY:    return "busy";
    case TDR_E_WINDOW:  return "window expired";
    case TDR_E_HW:      return "hardware";
    case CMD_E_SYNTAX:  return "syntax";
    case CMD_E_UNKNOWN: return "unknown command";
    default:            return "error";
    }
}

static int reply_err(cmd_t *c, int e, char *out, size_t n)
{
    c->last_err = e;
    return snprintf(out, n, "ERR %s", err_text(e));
}

static int reply_rc(cmd_t *c, int rc, char *out, size_t n)
{
    if (rc == TDR_OK) return snprintf(out, n, "OK");
    return reply_err(c, rc, out, n);
}

static int reply_u32(uint32_t v, char *out, size_t n)
{
    return snprintf(out, n, "%lu", (unsigned long)v);
}

/* Strict unsigned decimal: digits only (surrounding spaces already trimmed), <= 10 digits,
 * must fit uint32. Returns 0 on success. */
static int parse_u32(const char *s, uint32_t *v)
{
    uint64_t acc = 0;
    size_t i = 0;
    if (s[0] == '\0') return -1;
    for (; s[i]; i++) {
        if (s[i] < '0' || s[i] > '9' || i >= 10) return -1;
        acc = acc * 10 + (uint64_t)(s[i] - '0');
    }
    if (acc > 0xFFFFFFFFull) return -1;
    *v = (uint32_t)acc;
    return 0;
}

static int cmd_status(cmd_t *c, char *out, size_t n)
{
    const tdr_ops_t *o = c->ops;
    uint32_t mv = 0;
    char bat[16];
    if (o->bat_mv(o->ctx, &mv) == TDR_OK) snprintf(bat, sizeof bat, "%lu", (unsigned long)mv);
    else snprintf(bat, sizeof bat, "NA");
    return snprintf(out, n,
        "awake_left=%lu out_enable=%d pulse_state=%s vbus=%d vbat_mV=%s reset_reason=%s gen=%d step=%lu",
        (unsigned long)o->awake_left(o->ctx), o->out_get(o->ctx) ? 1 : 0,
        o->pulse_running(o->ctx) ? "running" : "idle", o->vbus(o->ctx) ? 1 : 0, bat,
        o->reset_reason(o->ctx), o->gen_get_on(o->ctx) ? 1 : 0, (unsigned long)o->gen_get_step(o->ctx));
}

/* GEN:TABLE? - "1:1k,2:2k,...,14:20M,15:50M(NA),16:100M(NA)" (NA = not reachable with the ESP32-C3). */
static int gen_table(char *out, size_t n)
{
    size_t len = 0;
    for (uint32_t s = 1; s <= GEN_STEPS && len < n; s++) {
        int w = snprintf(out + len, n - len, "%s%lu:%s%s", s > 1 ? "," : "", (unsigned long)s, gen_label(s),
                         gen_reachable(s) ? "" : "(NA)");
        if (w < 0) break;
        len += (size_t)w;
    }
    return (int)(len < n ? len : n - 1);
}

int cmd_execute(cmd_t *c, const char *line, char *out, size_t n)
{
    const tdr_ops_t *o = c->ops;
    char name[NAME_MAX_LEN];
    char arg[TDR_LINE_MAX];
    size_t i = 0, k = 0;
    uint32_t v = 0;
    int has_arg;

    out[0] = '\0';
    while (line[i] == ' ' || line[i] == '\t') i++;          /* skip leading blanks */
    if (line[i] == '\0') return 0;                           /* empty line: no reply */

    while (line[i] && line[i] != ' ' && line[i] != '\t') {   /* command token, upper-cased */
        char ch = line[i++];
        if (ch >= 'a' && ch <= 'z') ch = (char)(ch - 'a' + 'A');
        if (k >= sizeof name - 1) return reply_err(c, CMD_E_UNKNOWN, out, n);
        name[k++] = ch;
    }
    name[k] = '\0';

    while (line[i] == ' ' || line[i] == '\t') i++;           /* argument = rest, trimmed */
    k = 0;
    while (line[i]) { if (k < sizeof arg - 1) arg[k++] = line[i]; i++; }
    while (k > 0 && (arg[k - 1] == ' ' || arg[k - 1] == '\t')) k--;
    arg[k] = '\0';
    has_arg = (k > 0);

    /* ---- commands without argument ---- */
    if (!strcmp(name, "*IDN?")) {
        if (has_arg) return reply_err(c, CMD_E_SYNTAX, out, n);
        return snprintf(out, n, "tiny-tdr,TinyTDR,fw %s,built %s", o->fw_version, o->build_date);
    }
    if (!strcmp(name, "GEN:ON") || !strcmp(name, "GEN:OFF")) {
        if (has_arg) return reply_err(c, CMD_E_SYNTAX, out, n);
        return reply_rc(c, o->gen_set_on(o->ctx, !strcmp(name, "GEN:ON")), out, n);
    }
    if (!strcmp(name, "GEN:TABLE?")) {
        if (has_arg) return reply_err(c, CMD_E_SYNTAX, out, n);
        return gen_table(out, n);
    }
    if (!strcmp(name, "GEN:STEP?")) {
        if (has_arg) return reply_err(c, CMD_E_SYNTAX, out, n);
        uint32_t s = o->gen_get_step(o->ctx);
        return snprintf(out, n, "%lu,%lu", (unsigned long)s, (unsigned long)gen_freq_hz(s));
    }
    if (!strcmp(name, "GEN:STEP")) {
        if (!has_arg || parse_u32(arg, &v) != 0) return reply_err(c, CMD_E_SYNTAX, out, n);
        if (!gen_reachable(v)) return reply_err(c, TDR_E_RANGE, out, n);
        return reply_rc(c, o->gen_set_step(o->ctx, v), out, n);
    }
    if (!strcmp(name, "PULSE:SINGLE") || !strcmp(name, "PULSE:START") || !strcmp(name, "PULSE:STOP") ||
        !strcmp(name, "AWAKE:EXTEND") || !strcmp(name, "SLEEP")) {
        if (has_arg) return reply_err(c, CMD_E_SYNTAX, out, n);
        if (!strcmp(name, "PULSE:SINGLE")) return reply_rc(c, o->pulse_single(o->ctx), out, n);
        if (!strcmp(name, "PULSE:START"))  return reply_rc(c, o->pulse_start(o->ctx), out, n);
        if (!strcmp(name, "PULSE:STOP"))   return reply_rc(c, o->pulse_stop(o->ctx), out, n);
        if (!strcmp(name, "AWAKE:EXTEND")) return reply_rc(c, o->awake_extend(o->ctx), out, n);
        return reply_rc(c, o->sleep_now(o->ctx), out, n);
    }

    /* ---- queries ---- */
    if (!strcmp(name, "PULSE:FREQ?") || !strcmp(name, "PULSE:WIDTH?") || !strcmp(name, "OUT:ENABLE?") ||
        !strcmp(name, "AWAKE:TIME?") || !strcmp(name, "AWAKE:LEFT?") || !strcmp(name, "BAT?") ||
        !strcmp(name, "STATUS?") || !strcmp(name, "SYSTEM:ERROR?")) {
        if (has_arg) return reply_err(c, CMD_E_SYNTAX, out, n);
        if (!strcmp(name, "PULSE:FREQ?"))  return reply_u32(o->get_freq(o->ctx), out, n);
        if (!strcmp(name, "PULSE:WIDTH?")) return reply_u32(o->get_width(o->ctx), out, n);
        if (!strcmp(name, "OUT:ENABLE?"))  return reply_u32(o->out_get(o->ctx) ? 1u : 0u, out, n);
        if (!strcmp(name, "AWAKE:TIME?"))  return reply_u32(o->awake_get(o->ctx), out, n);
        if (!strcmp(name, "AWAKE:LEFT?"))  return reply_u32(o->awake_left(o->ctx), out, n);
        if (!strcmp(name, "STATUS?"))      return cmd_status(c, out, n);
        if (!strcmp(name, "SYSTEM:ERROR?")) {
            int e = c->last_err;
            c->last_err = 0;
            if (e == 0) return snprintf(out, n, "0,No error");
            return snprintf(out, n, "%d,%s", e, err_text(e));
        }
        /* BAT? */
        if (o->bat_mv(o->ctx, &v) != TDR_OK) return reply_err(c, TDR_E_HW, out, n);
        return reply_u32(v, out, n);
    }

    /* ---- commands with one unsigned argument ---- */
    if (!strcmp(name, "PULSE:FREQ") || !strcmp(name, "PULSE:WIDTH") || !strcmp(name, "OUT:ENABLE") ||
        !strcmp(name, "AWAKE:TIME")) {
        if (!has_arg || parse_u32(arg, &v) != 0) return reply_err(c, CMD_E_SYNTAX, out, n);
        if (!strcmp(name, "PULSE:FREQ")) {
            if (pulse_calc_check(v, o->get_width(o->ctx)) != 0) return reply_err(c, TDR_E_RANGE, out, n);
            return reply_rc(c, o->set_freq(o->ctx, v), out, n);
        }
        if (!strcmp(name, "PULSE:WIDTH")) {
            if (pulse_calc_check(o->get_freq(o->ctx), v) != 0) return reply_err(c, TDR_E_RANGE, out, n);
            return reply_rc(c, o->set_width(o->ctx, v), out, n);
        }
        if (!strcmp(name, "OUT:ENABLE")) {
            if (v > 1) return reply_err(c, TDR_E_RANGE, out, n);
            return reply_rc(c, o->out_enable(o->ctx, (int)v), out, n);
        }
        /* AWAKE:TIME: range check here so the ERR is consistent, ops re-checks and persists. */
        if (v < TDR_AWAKE_MIN_MIN || v > TDR_AWAKE_MAX_MIN) return reply_err(c, TDR_E_RANGE, out, n);
        return reply_rc(c, o->awake_set(o->ctx, v), out, n);
    }

    return reply_err(c, CMD_E_UNKNOWN, out, n);
}

/* ---- Line assembler ------------------------------------------------------------------ */
void cmd_linebuf_init(cmd_linebuf_t *lb) { cmd_linebuf_clear(lb); }

void cmd_linebuf_clear(cmd_linebuf_t *lb)
{
    lb->len = 0;
    lb->overflow = 0;
    lb->buf[0] = '\0';
}

int cmd_linebuf_push(cmd_linebuf_t *lb, char ch)
{
    if (ch == '\r') return 0;                       /* ignore CR: accepts CRLF and bare LF */
    if (ch == '\n') {
        if (lb->overflow) {                         /* replace the line by a guaranteed-bad token */
            lb->buf[0] = '?'; lb->buf[1] = '\0'; lb->len = 1;
        } else {
            lb->buf[lb->len] = '\0';
        }
        return 1;
    }
    if (lb->len < TDR_LINE_MAX - 1) lb->buf[lb->len++] = ch;
    else lb->overflow = 1;
    return 0;
}

const char *cmd_linebuf_line(const cmd_linebuf_t *lb) { return lb->buf; }
