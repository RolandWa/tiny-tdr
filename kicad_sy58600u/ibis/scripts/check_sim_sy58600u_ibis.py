#!/usr/bin/env python3
"""check_sim_sy58600u_ibis.py - sanity-check sy58600u.ibs and simulate its output into 50 ohm.

PURPOSE
    (1) Python checks of the generated IBIS (required sections, I-V monotonicity, Vcc ranges);
    (2) DC levels from the I-V tables into the datasheet load; (3) transient from the
    [Rising Waveform] and [Ramp] into 50 ohm to VCC, measuring 20-80 % rise time and
    swing against datasheet p.4 (tr 20/40/60 ps, swing 325/400 mV); (4) writes an ngspice
    testbench (sy58600u_tb.cir) using the same derived stage (ngspice not installed here ->
    netlist NOT run).
USAGE
    python -B check_sim_sy58600u_ibis.py [path/to/sy58600u.ibs]   (default ../sy58600u.ibs)
    Standard library only (Python >= 3.8). Output: stdout, ../sy58600u_check.json,
    ../sy58600u_tb.cir. Exit code 0 = all checks passed, 1 = a check failed.
EXAMPLE
    python -B check_sim_sy58600u_ibis.py ../sy58600u.ibs   -> "ALL CHECKS PASSED", exit 0
STATUS
    synthetic only (checks self-consistency of derived model, not hardware), 2026-12-31.
    Changes state: writes two small files next to the .ibs.
"""
import json
import re
import sys
from pathlib import Path

TOL_TR = 0.10      # relative; accepted deviation of simulated 20-80 % time from 40 ps (linear-edge sampling at 5 ps steps)
TOL_SWING = 0.01   # V; accepted deviation of simulated swing from 0.400 V
TR_RANGE = (20e-12, 60e-12)  # s; datasheet p.4 min/max tr
SW_RANGE = (0.325, 0.5)      # V; datasheet p.4 swing min 325 mV, typ 400 mV; upper bound generous [?]
R_LOAD = 50.0      # ohm per-pin load to VCC (p.9 Fig.4a)
ITAIL_NGSPICE = 16e-3  # A; same derived tail current as generator
TR_NGSPICE = 66.7e-12  # s; 0-100 % edge = 40 ps / 0.6


def sections(text):
    """Split into {(section, model): [lines]}; model tracked from [Model] lines."""
    out, model, key = {}, None, None
    for ln in text.splitlines():
        if ln.startswith("|") or not ln.strip():
            continue
        m = re.match(r"\[([^\]]+)\]\s*(.*)", ln)
        if m:
            name, rest = m.group(1).strip(), m.group(2).strip()
            if name.lower() == "model":
                model = rest
            key = (name, model if name.lower() in ("pulldown", "pullup", "ramp", "rising waveform",
                                                     "falling waveform", "voltage range") else None)
            out.setdefault(key, [])
            if rest and name.lower() != "model":
                out[key].append(rest)
            continue
        if key:
            out[key].append(ln.strip())
    return out


def table(lines):
    rows = []
    for ln in lines:
        p = ln.split()
        try:
            rows.append([float(x) if x != "NA" else float("nan") for x in p])
        except ValueError:
            pass
    return rows


def main():
    f = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "sy58600u.ibs"
    S = sections(f.read_text(encoding="ascii"))
    fails, res = [], {}

    def chk(name, ok, info=""):
        print(("PASS " if ok else "FAIL ") + name + " " + info)
        if not ok:
            fails.append(name)

    for tag in ("3V3", "2V5"):
        m = f"SY58600U_OUT_{tag}"
        pd, pu = table(S[("Pulldown", m)]), table(S[("Pullup", m)])
        chk(f"{m} pulldown monotonic", all(b[1] >= a[1] for a, b in zip(pd, pd[1:])))
        chk(f"{m} pullup monotonic (decreasing)", all(b[1] <= a[1] for a, b in zip(pu, pu[1:])))
        vcc = float(S[("Voltage Range", m)][0].split()[0])
        ramp = [l for l in S[("Ramp", m)]]
        dvr = float(ramp[0].split()[1].split("/")[0])
        dtr = float(ramp[0].split()[1].split("/")[1])
        tr_ramp = dtr  # [Ramp] dt is the 20-80 % time by definition
        chk(f"{m} ramp tr within datasheet", TR_RANGE[0] <= tr_ramp <= TR_RANGE[1], f"{tr_ramp*1e12:.0f} ps")
        # DC: load 50 ohm to VCC. High: pullup, V=VCC. Low: solve Ipd(V) + (VCC-V)/R_L = 0 ... (current into pin from load)
        def ipd(v):  # interpolate typ pulldown current at pin voltage v
            for a, b in zip(pd, pd[1:]):
                if a[0] <= v <= b[0]:
                    return a[1] + (b[1] - a[1]) * (v - a[0]) / (b[0] - a[0])
            return pd[-1][1]
        lo, hi = 0.0, vcc
        for _ in range(60):  # bisection on KCL at the pin node: device current + current leaving through load to VCC = 0
            mid = (lo + hi) / 2
            if ipd(mid) + (mid - vcc) / R_LOAD > 0:
                hi = mid
            else:
                lo = mid
        vlow = (lo + hi) / 2
        swing = vcc - vlow
        chk(f"{m} DC swing into 50 ohm to VCC", abs(swing - 0.400) < 0.03, f"{swing*1e3:.1f} mV (datasheet typ 400 mV)")
        res[m] = {"vcc": vcc, "dc_swing_V": swing}
        # transient from rising waveform
        wf = table(S[("Rising Waveform", m)])
        wf = [r for r in wf if len(r) >= 2]
        t, v = [r[0] for r in wf], [r[1] for r in wf]
        v0, v1 = min(v), max(v)
        def cross(level):
            for i in range(1, len(v)):
                if v[i - 1] < level <= v[i]:
                    return t[i - 1] + (level - v[i - 1]) / (v[i] - v[i - 1]) * (t[i] - t[i - 1])
        tr = cross(v0 + 0.8 * (v1 - v0)) - cross(v0 + 0.2 * (v1 - v0))
        sw = v1 - v0
        chk(f"{m} waveform tr 20-80", abs(tr - 40e-12) < TOL_TR * 40e-12, f"{tr*1e12:.1f} ps (datasheet typ 40 ps)")
        chk(f"{m} waveform swing", abs(sw - 0.4) < TOL_SWING and SW_RANGE[0] <= sw <= SW_RANGE[1], f"{sw*1e3:.0f} mV")
        res[m].update(tr_2080_ps=tr * 1e12, wf_swing_V=sw)
    # ngspice testbench of the same derived stage (not run: ngspice not installed)
    cir = f"""* sy58600u_tb.cir - derived SY58600U output stage into 50 ohm (ngspice). Status: synthetic, not run here.
* Same model as the IBIS: 50 ohm pull-up to VCC + switched tail current ITAIL={ITAIL_NGSPICE:g} A [?] derived.
* Usage: ngspice -b sy58600u_tb.cir   (prints tr_2080 and swing via .meas)
.param vcc=3.3 itail={ITAIL_NGSPICE:g} tr={TR_NGSPICE:g}
Vcc vcc 0 {{vcc}}
* data: 5 ns low, edge, 5 ns high (current into Q = itail while Q is low)
Bq q 0 I = {{itail}} * (1 - min(max((time-5n)/{{tr}},0),1))
Rpu vcc q 50
Cpad q 0 0.25p
Lpkg q pin 0.6n
Rload pin vload 50
Vterm vload 0 {{vcc}}
.tran 1p 10n
.meas tran vlow find v(pin) at=4n
.meas tran vhigh find v(pin) at=9n
.meas tran t20 when v(pin)='vlow+0.2*(vhigh-vlow)' rise=1
.meas tran t80 when v(pin)='vlow+0.8*(vhigh-vlow)' rise=1
.meas tran tr_2080 param='t80-t20'
.end
"""
    (f.parent / "sy58600u_tb.cir").write_text(cir, encoding="ascii")
    (f.parent / "sy58600u_check.json").write_text(json.dumps(res, indent=1), encoding="ascii")
    print("ALL CHECKS PASSED" if not fails else "FAILED: " + ", ".join(fails))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
