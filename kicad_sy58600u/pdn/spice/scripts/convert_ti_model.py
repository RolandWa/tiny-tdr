"""convert_ti_model.py - make an ngspice-compatible COPY of the TI PSPICE model SN74LVC2G14.cir.

Purpose : the KiCad ngspice.dll has no 'xfer' code model, so PSPICE 'E.. TABLE {expr} = (x,y)..' sources fail
          to parse (also VSWITCH -> SW; do NOT use ngbehavior=ps with the output, ps mode maps S to a missing code model). Each is rewritten as a behavioural B-source 'B.. n+ n- V = pwl(expr, x1,y1, ...)'. The vendor file is
          never modified; output is written next to this project (models\\SN74LVC2G14_ngspice.cir).
Usage   : python -B scripts\\convert_ti_model.py <vendor .cir> <output .cir>
Example : python -B scripts\\convert_ti_model.py "...\\vendor_models\\TI_SN74LVC2G14\\SN74LVC2G14.cir" models\\SN74LVC2G14_ngspice.cir
Status  : verified 2026-12-31 by test_ti_model.py (parses and runs in ngspice). State: writes the output file only.
"""
import re, sys
src, dst = sys.argv[1], sys.argv[2]
txt = open(src, encoding="latin-1").read().replace("\r", "")
# join continuation lines ('+' first char, ignoring a leading '+ +' quirk)
lines = []
for l in txt.split("\n"):
    if l.startswith("+") and lines:
        lines[-1] += " " + l[1:].strip()   # only the first "+" is the continuation marker (a second one is an operator)
    else:
        lines.append(l)
out = []
for l in lines:
    m = re.match(r"^(E\w+)\s+(\S+)\s+(\S+)\s+TABLE\s*\{(.*?)\}\s*=\s*(.*)$", l, re.I)
    if m:
        pts = re.findall(r"\(([^,()]+),([^,()]+)\)", m.group(5))
        out.append("B%s %s %s V = pwl(%s, %s)" % (m.group(1)[1:], m.group(2), m.group(3), m.group(4), ", ".join("%s,%s" % p for p in pts)))
        continue
    m = re.match(r"^\.MODEL\s+(\w+)\s+VSWITCH\s+VON\s*=\s*(\S+)\s+VOFF\s*=\s*(\S+)\s+RON\s*=\s*(\S+)\s+ROFF\s*=\s*(\S+)", l, re.I)
    if m:   # PSPICE VSWITCH (on above VON, off below VOFF) -> ngspice SW: Vt=(VON+VOFF)/2, Vh=(VON-VOFF)/2 (Vh may be negative)
        von, voff = m.group(2).strip("{}"), m.group(3).strip("{}")
        out.append(".MODEL %s SW (Vt={(%s+%s)/2} Vh={(%s-%s)/2} Ron=%s Roff=%s)" % (m.group(1), von, voff, von, voff, m.group(4), m.group(5)))
        continue
    out.append(l)
open(dst, "w", encoding="latin-1").write("\n".join(out) + "\n")
print("wrote", dst)
