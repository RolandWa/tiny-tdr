/*
 * cmd_parser.h - ASCII command parser of the Tiny TDR (pure C99, no ESP-IDF)
 *
 * PURPOSE   Turns one text line into a reply by calling hardware operations through a
 *           table of function pointers (tdr_ops_t), so the same code runs on the
 *           ESP32-C3 and in host unit tests with fake operations.
 * USAGE     tdr_ops_t ops = { .ctx = &app, .pulse_single = ..., ... };  // all pointers set
 *           cmd_t c; cmd_init(&c, &ops);
 *           // byte stream -> lines:
 *           cmd_linebuf_t lb; cmd_linebuf_init(&lb);
 *           if (cmd_linebuf_push(&lb, byte)) {            // 1 = a line (or overflow) is ready
 *               char reply[TDR_REPLY_MAX];
 *               if (cmd_execute(&c, cmd_linebuf_line(&lb), reply, sizeof reply) > 0)
 *                   send(reply); send("\n");
 *               cmd_linebuf_clear(&lb);
 *           }
 *         Lines end with \n; \r is ignored (so \r\n works); empty lines are ignored.
 *         Command names are case-insensitive. Reply: "OK", a value, or "ERR <reason>".
 *         Command set: see README.md.
 * ERRORS    ops functions return 0 or a TDR_E_* code; the parser maps them to
 *           "ERR range", "ERR driver off", "ERR busy", "ERR window expired",
 *           "ERR hardware"; malformed input -> "ERR syntax", "ERR unknown command".
 *           SYSTEM:ERROR? returns "0,No error" or "<n>,<text>" for the last error and
 *           clears it.
 * STATUS    [V] host tests (tests/test_host.c). On-target behaviour [?].
 */
#ifndef CMD_PARSER_H
#define CMD_PARSER_H

#include <stddef.h>
#include <stdint.h>
#include "tdr_limits.h"

/* Return codes of the hardware operations. */
#define TDR_OK           0
#define TDR_E_RANGE     (-1)  /* argument out of range / inconsistent */
#define TDR_E_DRV_OFF   (-2)  /* driver supply is not enabled */
#define TDR_E_BUSY      (-3)  /* operation not allowed in the current pulse state */
#define TDR_E_WINDOW    (-4)  /* awake window is over (only AWAKE:EXTEND/query work) */
#define TDR_E_HW        (-5)  /* hardware/NVS failure */

typedef struct tdr_ops {
    void *ctx;                                   /* passed back as first argument */
    int      (*pulse_single)(void *ctx);
    int      (*pulse_start)(void *ctx);
    int      (*pulse_stop)(void *ctx);
    int      (*set_freq)(void *ctx, uint32_t hz);   /* range-checked by the parser, too */
    uint32_t (*get_freq)(void *ctx);
    int      (*set_width)(void *ctx, uint32_t ns);
    uint32_t (*get_width)(void *ctx);
    int      (*out_enable)(void *ctx, int on);      /* includes the start-up delay */
    int      (*out_get)(void *ctx);
    int      (*awake_set)(void *ctx, uint32_t minutes);  /* 0, TDR_E_RANGE, TDR_E_HW */
    uint32_t (*awake_get)(void *ctx);
    uint32_t (*awake_left)(void *ctx);              /* seconds */
    int      (*awake_extend)(void *ctx);
    int      (*sleep_now)(void *ctx);               /* only REQUESTS sleep; reply is sent first */
    int      (*bat_mv)(void *ctx, uint32_t *mv);    /* 0 or TDR_E_HW */
    int      (*pulse_running)(void *ctx);
    int      (*vbus)(void *ctx);
    const char *(*reset_reason)(void *ctx);
    int      (*gen_set_step)(void *ctx, uint32_t step);  /* 1..14; TDR_E_RANGE if not reachable; persists */
    uint32_t (*gen_get_step)(void *ctx);
    int      (*gen_set_on)(void *ctx, int on);           /* generator mode on/off (square wave, 50 %); persists */
    int      (*gen_get_on)(void *ctx);
    const char *fw_version;                         /* e.g. "0.1.0" */
    const char *build_date;                         /* e.g. __DATE__ " " __TIME__ */
} tdr_ops_t;

typedef struct {
    const tdr_ops_t *ops;
    int last_err;        /* last TDR_E_* / syntax error code for SYSTEM:ERROR? (0 = none) */
} cmd_t;

#define CMD_E_SYNTAX   (-100)
#define CMD_E_UNKNOWN  (-101)

void cmd_init(cmd_t *c, const tdr_ops_t *ops);

/* Executes one line. Writes the reply (no newline) to out. Returns reply length,
 * 0 if the line was empty (no reply). */
int cmd_execute(cmd_t *c, const char *line, char *out, size_t out_size);

/* ---- Line assembler ----------------------------------------------------------------- */
typedef struct {
    char buf[TDR_LINE_MAX];
    size_t len;
    int overflow;        /* current line exceeded TDR_LINE_MAX */
} cmd_linebuf_t;

void cmd_linebuf_init(cmd_linebuf_t *lb);
/* Feed one byte. Returns 1 when a line is complete (call cmd_linebuf_line(), then
 * cmd_linebuf_clear()), else 0. On overflow the completed line is replaced by the
 * single token "?", which cmd_execute() answers with "ERR unknown command". */
int cmd_linebuf_push(cmd_linebuf_t *lb, char ch);
const char *cmd_linebuf_line(const cmd_linebuf_t *lb);
void cmd_linebuf_clear(cmd_linebuf_t *lb);

#endif /* CMD_PARSER_H */
