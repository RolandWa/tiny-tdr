#!/usr/bin/env python3
"""make_sy58600u_ibis.py - generate SY58600U.ibs (IBIS 4.2) from datasheet constants.

PURPOSE
    Micrel/Microchip SY58600U (2.5/3.3 V, 7 GHz / 10.7 Gbps CML line driver/receiver,
    MLF-8 2x2 mm) has no published IBIS/SPICE model found [O: Microchip product page, web
    search, Downloads and "Mrf data" folders, 2026-12-31]. This script writes a behavioural
    IBIS model whose tables are DERIVED from datasheet levels and the CML output topology
    (NOT measured, NOT vendor data).
USAGE
    python -B make_sy58600u_ibis.py [out_file]     (cwd: any; default ../sy58600u.ibs)
    Environment: Python >= 3.8, standard library only. Input: none (constants below).
    Output: the .ibs file (overwritten).
EXAMPLE
    python -B make_sy58600u_ibis.py ../sy58600u.ibs   -> prints "wrote ...", exit 0
STATUS
    synthetic only (derived model, not validated on hardware), 2026-12-31.
    Changes state: writes one file (overwrites the target).
ALGORITHM
    CML output = open-collector differential pair with an always-on 50 ohm pull-up to VCC on
    each pin (datasheet p.5 Fig.2b) plus a tail current I_TAIL steered to one pin.
      * always-on 50 ohm  -> present in BOTH tables ([Pullup] high state; added into [Pulldown]
                             in low state) so IBIS superposition K*Ipu + K*Ipd is exact
      * switched current  -> [Pulldown] I = I_TAIL*tanh(V/V_KNEE) (soft saturation) + 50 ohm
      * edges             -> [Ramp] and [Rising/Falling Waveform], linear edge into
                             R_FIX = 50 ohm to VCC; 20-80 % time = T_EDGE_2080.
    I_TAIL from swing = I_TAIL*(R_OUT||R_FIX): 0.400 V / 25 ohm = 16 mA.
"""
import math
import sys
from pathlib import Path

# ---- constants: value | unit | origin | effect of change ----
R_OUT_TYP, R_OUT_MIN, R_OUT_MAX = 50.0, 40.0, 60.0  # ohm; datasheet p.4 ROUT 40/50/60; pull-up slope
SWING_SE = {"typ": 0.400, "min": 0.325, "max": 0.400}  # V; p.4 VOUT min 325 / typ 400 mV into 50 ohm to VCC; max not given -> typ [?]
R_FIX = 50.0  # ohm; per-pin 50 ohm termination to VCC, p.9 Fig.4a/4b; defines swing basis
I_TAIL = {k: v / (R_OUT_TYP * R_FIX / (R_OUT_TYP + R_FIX)) for k, v in SWING_SE.items()}  # A; swing/25 ohm = 16 mA typ [?] derived
V_KNEE = 0.25  # V; tail-source saturation knee, arbitrary smooth clamp [?]
T_EDGE_2080 = {"typ": 40e-12, "min": 60e-12, "max": 20e-12}  # s; p.4 tr/tf 20-80 % = 20/40/60 ps min/typ/max; IBIS 'min' column = slowest
C_COMP_OUT = 0.25e-12  # F; die output capacitance, no datasheet value, estimate [?]
C_COMP_IN = 0.15e-12   # F; die input capacitance, estimate [?]
PKG_R = (0.14, 0.10, 0.20)           # ohm typ/min/max; Amkor DS572 p.1 (simulated @ 2 GHz): 12Ld 3x3 R = 138.9..141.8 mOhm, nearest/smallest listed body (no 2x2 8Ld row) -> upper bound for 2x2 [?]; typ 0.14, min/max +-30 % arbitrary
PKG_L = (0.60e-9, 0.40e-9, 0.90e-9)  # H; estimate, consistent with Amkor DS572 p.1 12Ld 3x3 L = 0.531..0.564 nH [?]
PKG_C = (0.20e-12, 0.15e-12, 0.25e-12)  # F; typ from Amkor DS572 p.1 12Ld 3x3 C = 0.203..0.220 pF; min/max arbitrary [?]
SUPPLIES = {"3V3": (3.3, 3.0, 3.6), "2V5": (2.5, 2.375, 2.625)}  # V typ/min/max; p.3 operating ratings
IN_THRESH = 0.05  # V; Vinh/Vinl = VT +/- 50 mV, VT = VCC-1.2 (VREF-AC, p.3); half of 100 mV min swing [?] derived
T_RANGE = (25, -40, 85)  # degC typ/min/max; p.3
WF_STEP, WF_N = 5e-12, 40  # s, count; waveform sampling 0..195 ps
WF_DELAY = 10e-12  # s; waveform start delay, arbitrary
SWEEP_N = 14  # points per I-V table


def fmt(x):
    """IBIS number, 6 significant digits, locale independent."""
    return f"{x:.6g}"


def triple(vals):
    return "  ".join(fmt(v) for v in vals)


def sweep(lo, hi, n=SWEEP_N):
    return [lo + (hi - lo) * i / (n - 1) for i in range(n)]


def pulldown_rows(vcc):
    """Vtable = V(pin)-GND, -VCC..2VCC. Low state = tail current I_TAIL*tanh(V/V_KNEE) into the pin PLUS the
    always-on pull-up (V-VCC)/R_OUT (current into pin, negative below VCC). min column = weak: R_OUT_MAX."""
    rows = []
    for v in sweep(-vcc, 2 * vcc):
        i = [I_TAIL[k] * math.tanh(v / V_KNEE) + (v - vcc) / r
             for k, r in (("typ", R_OUT_TYP), ("min", R_OUT_MAX), ("max", R_OUT_MIN))]
        rows.append(f"{fmt(v)}  " + triple(i))
    return rows


def pullup_rows(vcc):
    """Vtable = VCC-V(pin), -VCC..2VCC; high state = only the 50 ohm pull-up: I = -Vtable/R_OUT (out of pin)."""
    return [f"{fmt(v)}  " + triple([-v / r for r in (R_OUT_TYP, R_OUT_MAX, R_OUT_MIN)])
            for v in sweep(-vcc, 2 * vcc)]


def edge(vcc, rising):
    """Linear edge at R_FIX to VCC (typ only); 0-100 % time = T_EDGE_2080/0.6."""
    sw = SWING_SE["typ"]
    tfull = T_EDGE_2080["typ"] / 0.6
    out = []
    for k in range(WF_N):
        t = k * WF_STEP
        x = min(max((t - WF_DELAY) / tfull, 0.0), 1.0)
        frac = x if rising else 1.0 - x
        out.append(f"{fmt(t)}  {fmt(vcc - sw * (1 - frac))}  NA  NA")
    return out


def ramp_lines():
    """[Ramp] 20-80 %: dV = 0.6*swing, dt = T_EDGE_2080."""
    one = "  ".join(f"{fmt(0.6 * SWING_SE[k])}/{fmt(T_EDGE_2080[k])}" for k in ("typ", "min", "max"))
    return [f"dV/dt_r  {one}", f"dV/dt_f  {one}"]


def out_model(tag):
    v = SUPPLIES[tag]
    return ([f"[Model] SY58600U_OUT_{tag}", "Model_type  Output",
             "| Open-collector CML, 50 ohm pull-up (datasheet p.5 Fig.2b). Derived, approximate [?].",
             "Polarity  Non-Inverting",
             f"C_comp  {fmt(C_COMP_OUT)}  {fmt(C_COMP_OUT*0.8)}  {fmt(C_COMP_OUT*1.2)}",
             f"Vmeas = {fmt(v[0]-0.2)}", "Cref = 0", "Rref = 50", f"Vref = {fmt(v[0])}",
             f"[Voltage Range]  {triple(v)}", f"[Temperature Range]  {triple(T_RANGE)}",
             f"[Pullup Reference]  {triple(v)}", "[Pulldown Reference]  0  0  0",
             "| Pulldown (low state): I_TAIL = swing/(50||50) = 16 mA typ (13 mA min) + 50 ohm pull-up [?] derived",
             "[Pulldown]", "| Vtable  I(typ)  I(min)  I(max)"] + pulldown_rows(v[0]) +
            ["| Pullup (high state): only the 50 ohm pull-up to VCC (ROUT 40/50/60, p.4; min column = 60 ohm) [?] derived", "[Pullup]"] + pullup_rows(v[0]) +
            ["| Ramp 20-80 %: 40 ps typ, 60 ps min col, 20 ps max col (p.4); dV = 0.6*swing",
             "[Ramp]"] + ramp_lines() +
            ["| Waveforms: linear edge, 50 ohm to VCC fixture, 0-100 % = 66.7 ps [?] shape assumed",
             "[Rising Waveform]", "R_fixture = 50", f"V_fixture = {fmt(v[0])}", "| time V(typ) V(min) V(max)"] + edge(v[0], True) +
            ["[Falling Waveform]", "R_fixture = 50", f"V_fixture = {fmt(v[0])}", "| time V(typ) V(min) V(max)"] + edge(v[0], False) + [""])


def in_model(tag):
    v = SUPPLIES[tag]
    vt = v[0] - 1.2
    return [f"[Model] SY58600U_IN_{tag}", "Model_type  Input",
            "| Single-ended view of the differential input. 2 x 50 ohm termination to VT is NOT in IBIS: add externally (README).",
            f"Vinh = {fmt(vt + IN_THRESH)}", f"Vinl = {fmt(vt - IN_THRESH)}",
            f"C_comp  {fmt(C_COMP_IN)}  {fmt(C_COMP_IN*0.8)}  {fmt(C_COMP_IN*1.2)}",
            f"[Voltage Range]  {triple(v)}", f"[Temperature Range]  {triple(T_RANGE)}", ""]


def build():
    H = ["| SY58600U - DERIVED behavioural IBIS model, NOT a vendor model.",
         "| Micrel/Microchip SY58600U CML driver/receiver, MLF-8 2x2 mm.",
         "| Datasheet Rev C, Aug 2007.",
         "| Tables derived from datasheet levels and topology;",
         "| [?] = approximate/unverified. See README_IBIS.md.",
         "|  Generated by make_sy58600u_ibis.py, 2026-12-31. Status: synthetic only.",
         "[IBIS Ver]  4.2", "[File Name]  sy58600u.ibs", "[File Rev]  0.1", "[Date]  December 31, 2026",
         "[Source]  Derived from Micrel SY58600U datasheet Rev C (pp.1-5, 8-9); package parasitics estimated",
         "[Notes]  Derived approximate model, not endorsed by Microchip. Validate before sign-off.",
         "[Disclaimer]  Provided as is, no warranty; derived from public datasheet data.",
         "[Copyright]  Datasheet data Micrel/Microchip; model tables by project author.", "",
         "[Component]  SY58600U", "[Manufacturer]  Micrel / Microchip Technology",
         "[Package]", "| variable  typ  min  max",
         f"R_pkg  {triple(PKG_R)}", f"L_pkg  {triple(PKG_L)}", f"C_pkg  {triple(PKG_C)}", "",
         "[Pin]  signal_name  model_name  R_pin  L_pin  C_pin",
         "| Pinout: datasheet p.2. Exposed pad = GND.",
         "1  IN  SY58600U_IN", "2  VT  NC", "3  VREF-AC  NC", "4  /IN  SY58600U_IN", "5  GND  GND",
         "6  /Q  SY58600U_OUT", "7  Q  SY58600U_OUT", "8  VCC  POWER", "EP  GND  GND", "",
         "[Diff Pin]  inv_pin  vdiff  tdelay_typ  tdelay_min  tdelay_max",
         "| Inputs: vdiff = 0.1 V (half the 0.2 V min differential swing, p.3). Pin skew not in datasheet -> 0 [?].",
         "1  4  0.100  0  0  0", "7  6  NA  0  0  0", "",
         "[Model Selector]  SY58600U_OUT", "SY58600U_OUT_3V3  VCC = 3.3 V +/-10 % (p.3)", "SY58600U_OUT_2V5  VCC = 2.5 V +/-5 % (p.3)", "",
         "[Model Selector]  SY58600U_IN", "SY58600U_IN_3V3  VCC = 3.3 V", "SY58600U_IN_2V5  VCC = 2.5 V", ""]
    for tag in SUPPLIES:
        H += in_model(tag)
    for tag in SUPPLIES:
        H += out_model(tag)
    H += ["| Propagation delay IN-to-Q 70/125/220 ps min/typ/max (p.4) is not representable in IBIS: add in the channel simulator.",
          "[End]", ""]
    return "\n".join(H)


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "sy58600u.ibs"
    out.write_text(build(), encoding="ascii", newline="\n")
    print("wrote", out)
