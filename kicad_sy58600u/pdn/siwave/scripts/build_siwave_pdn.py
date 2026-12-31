"""build_siwave_pdn.py - prepare the Tiny TDR EDB for a SIwave SYZ (S/Z-parameter) PDN extraction: copy, circuit ports on supply pins, exec file.

PURPOSE  Bare-board N-port extraction: the supply planes/islands/traces of the imported board are solved by SIwave with one circuit port (+ = supply pin, - = nearest GND
         pin/via) at every point where a decoupling capacitor, ferrite, FET, regulator/battery or IC supply pin sits. Capacitors, ferrite, FET Ron and VRM are then connected
         in Python (pdn_postprocess.py) as lumped Y-terminations, so decap values / damping options can be varied WITHOUT a new field solve (method: nodal termination of an
         N-port Z/S matrix, Y_tot = inv(Z_board) + Y_elements, Z_kk = inv(Y_tot)[k,k]).
USAGE    python -B build_siwave_pdn.py [--src <aedb>] [--dst <aedb>] [--start 1e4] [--stop 2e10] [--per-decade 20] [--ncpu 4]
         Python 3.12, pyedb 0.81 (gRPC), AEDT 2026.1. Takes one local AEDT/EDB session for ~1 min (no solve).
PARAMETERS  --src  imported EDB (default ..\\edb\\tiny_tdr_full.aedb, never modified);  --dst  new EDB (default ..\\edb\\tiny_tdr_pdn_ports.aedb, refuses to overwrite);
            --start/--stop  sweep limits [Hz] (defaults 1e4 / 2e10 = 10 kHz..20 GHz, the TDR edge goal);  --per-decade  log points per decade (20);  --ncpu  SIwave cores (4);  --discrete  solve every point (default: SIwave interpolating sweep).
OUTPUT   <dst>; <dst without .aedb>.exec (ExecSyzSim, ExportTouchstone <dst>.s17p, SaveSiw); ..\\results\\port_map.json (port number -> name, component, pin, net, ref pin).
EXAMPLE  python -B build_siwave_pdn.py --dst D:\\Ansys_proj\\Tiny_TDR_RF\\siwave\\edb\\tiny_tdr_pdn_ports_v1.aedb   -> exit 0, port_map.json with 17 ports
STATE    creates a new .aedb folder + .exec + port_map.json. Status: see MANIFEST.md of the library copy.
"""
import argparse
import json
import math
import os
import shutil
import sys

from pyedb import Edb

HERE = os.path.dirname(os.path.abspath(__file__))
AEDT_VERSION = "2026.1"      # AEDT installation (ANSYSEM_ROOT261)
PORT_Z0 = 1.0                # [ohm] port reference impedance; 1 ohm keeps S-matrix of mohm-level PDN impedances well conditioned (Z0 irrelevant after S->Z). Choice of this script.
REF_COMP_PINS = ()   # components whose own GND pin is used as port reference. EMPTY: ports referenced to U1 own GND pins (v7) came out as open circuits (|S11| = 1, Z ~ 1e11 ohm), so all ports use free GND vias
GND = "GND"                # name of the ground net in the EDB (KiCad net name)
# Ports to create: (port name, component, pin, role).  Roles: IC = load pin to be probed, CAP = decoupling capacitor pad, FB/Q = ferrite/FET terminals, SRC = source point
# (regulator / battery connector). Derived from the netlist of tiny_tdr_sy58600u.kicad_pcb (7b66a33) via extract_board_pdn.py [V].
PORTS = [
    ("C6_VCC", "C6", "1", "CAP"),    # 100 nF at U2 (capacitors first: they get the nearest free GND via references)
    ("C7_VCC", "C7", "1", "CAP"),    # 10 nF at U2
    ("C10_VCC", "C10", "1", "CAP"),  # 100 nF at U3
    ("C2_VCC", "C2", "1", "CAP"),    # 10 uF bulk on /VCC_DRV
    ("C5_VT", "C5", "1", "CAP2"),    # 10 nF between /VT_REF and /VCC_DRV: pad 1 side (/VT_REF)
    ("C5_VCC", "C5", "2", "CAP2"),   # pad 2 side (/VCC_DRV)
    ("C9_3V3", "C9", "1", "CAP"),    # 10 uF bulk on /+3V3 near U1
    ("U2_VCC", "U2", "8", "IC"),     # SY58600U VCC pin
    ("U3_VCC", "U3", "5", "IC"),     # SN74LVC2G14 VCC pin
    ("U1_3V3", "U1", "12", "IC"),    # XIAO 3V3 pin (module regulator output / supply of ESP32-C3), net /+3V3
    ("U1_VBAT", "U1", "15", "IC"),   # XIAO BAT pad, net /VBAT
    ("J1_VBAT", "J1", "1", "SRC"),   # LiPo connector +, net /VBAT
    ("U1_VBUS", "U1", "14", "IC"),   # XIAO 5V pad, net /VBUS_5V
    ("FB1_A", "FB1", "1", "FB"),     # ferrite pad on Net-(Q1-D)
    ("FB1_B", "FB1", "2", "FB"),     # ferrite pad on /VCC_DRV
    ("Q1_S", "Q1", "2", "Q"),        # DMG2305UX source = /+3V3
    ("Q1_D", "Q1", "3", "Q"),        # drain = Net-(Q1-D) (before ferrite)
]


def _edb_net(n):
    """KiCad net name -> EDB net name (identical in this import: '/VCC_DRV', '/+3V3', '/VBAT')."""
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=os.path.join(HERE, "..", "edb", "tiny_tdr_full.aedb"))
    ap.add_argument("--dst", default=os.path.join(HERE, "..", "edb", "tiny_tdr_pdn_ports.aedb"))
    ap.add_argument("--start", type=float, default=1e4)
    ap.add_argument("--stop", type=float, default=2e10)
    ap.add_argument("--per-decade", type=int, default=20)
    ap.add_argument("--ncpu", type=int, default=4)
    ap.add_argument("--caps-json", default="")   # v10: placement_v10.json of place_caps.py -> add a pad + GND via(s) + port for every PLACED capacitor C11..C20
    ap.add_argument("--discrete", action="store_true")   # discrete (non-interpolating) sweep: every frequency solved, needed to resolve sharp cavity resonances
    a = ap.parse_args()
    src, dst = os.path.abspath(a.src), os.path.abspath(a.dst)
    if os.path.exists(dst):
        raise FileExistsError(dst)
    shutil.copytree(src, dst)
    e = Edb(dst, version=AEDT_VERSION)
    pm = []
    try:
        comps = e.components.instances
        # candidate GND references: every GND pin of a component + every GND via/padstack not belonging to a component
        gnd = []
        for ref, c in comps.items():
            for pn, p in c.pins.items():
                if p.net_name == GND:
                    gnd.append((ref, pn, p))
        for pi in e.padstacks.instances.values():
            try:
                if pi.net_name == GND and not pi.is_pin:
                    gnd.append((None, str(pi.edb_uid), pi))
            except Exception:
                pass
        print("GND reference candidates:", len(gnd))
        disabled = set()
        used_ref = set()   # (component|None, pin|instance id) of GND references already used by a port (each may carry only one terminal)
        for name, ref, pin, role in PORTS:
            pos = comps[ref].pins[pin]
            px, py = pos.position[0], pos.position[1]
            # candidates: GND vias (any), plus the GND pins of the component itself when it is listed in REF_COMP_PINS; nearest UNUSED one wins
            cands = []
            for (r2, pn2, p2) in gnd:
                if (r2, pn2) in used_ref or not (r2 is None or (r2 == ref and ref in REF_COMP_PINS)):
                    continue
                d = math.hypot(p2.position[0] - px, p2.position[1] - py)
                if r2 == ref:
                    d *= 0.5   # own GND pin gets a bonus (the real return of an IC pin is its own GND pad)
                cands.append((d, r2, pn2, p2))
            cands.sort(key=lambda t: t[0])
            d, r2, pn2, p2 = cands[0]
            used_ref.add((r2, pn2))
            neg = e.components.instances[r2].pins[pn2] if r2 else p2
            pos = e.components.instances[ref].pins[pin]
            try:
                neg.name = "REF_" + name   # unique terminal name (default = instance name collides: "null Term object")
            except Exception as ex:
                print("cannot rename reference", name, str(ex)[:80])
            # Pin-to-pin circuit port: + = supply pin, - = nearest UNUSED GND via (or the own GND pin for U1). History (v1-v6, 2026-12-31): GND pads of 0402/0603 capacitors
            # are refused by EDB (null Term object); a GND via may carry only one terminal; ports of pin-to-layer type (create_port_between_pin_and_layer) are not seen by
            # SIwave SYZ ("No ports are detected"); a port whose reference is the pad of a DISABLED component (C9) or the U2 exposed pad is dropped by SIwave (15 of 17 ports solved).
            # Ports are created in PORTS order (capacitors first) so that the critical decoupling loops get the nearest references.
            print("port", name, ref, pin, "ref", r2, pn2, "d_mm", round(d * 1e3, 2), flush=True)
            e.excitation_manager.create_circuit_port_on_pin(pos, neg, PORT_Z0, name)
            pm.append({"port": len(pm) + 1, "name": name, "comp": ref, "pin": pin, "net": pos.net_name, "ref_comp": r2, "ref_pin": pn2,
                       "dist_mm": round(math.hypot(p2.position[0] - px, p2.position[1] - py) * 1e3, 3), "role": role})
            if role in ("CAP", "CAP2", "FB", "Q"):
                disabled.add(ref)
        if a.caps_json:
            # New capacitor sites (v10): F.Cu SMD pad (no hole) on the cap net at pad 1, GND via(s) of the existing via padstack at the ground pad, circuit port pad -> via.
            # Created AFTER the original ports so that the new vias are never picked as references of those. EDB frame: x = KiCad x, y = -KiCad y, metres.
            cj = json.load(open(a.caps_json))
            gvia = [pi for pi in e.padstacks.instances.values() if pi.net_name == GND and not pi.is_pin][0]
            vdef = gvia.padstack_def.name
            made = set()
            for c in cj:
                if c.get("status") != "PLACED":
                    continue
                size = c["size"]
                w, h = (0.46, 0.40) if size == "0201" else (1.00, 1.45)   # [mm] pad size of KiCad C_0201_0603Metric / C_0805_2012Metric (pad long axis = x at axis 0)
                dname = "CAPPAD_" + size
                if dname not in made:
                    e.padstacks.create(padstackname=dname, has_hole=False, pad_shape="Rectangle", x_size="%gmm" % w, y_size="%gmm" % h, start_layer="F.Cu", stop_layer="F.Cu",
                                       antipad_shape="Rectangle", anti_pad_x_size="%gmm" % (w + 0.3), anti_pad_y_size="%gmm" % (h + 0.3))
                    made.add(dname)
                rot = 0.0 if c["axis_deg"] in (0, 180) else 90.0
                if size == "0805":
                    rot = 90.0 if c["axis_deg"] in (0, 180) else 0.0   # 0805 pads are tall (1.0 x 1.45): long side perpendicular to the cap axis
                px, py = c["pad1_abs_mm"]
                pad = e.padstacks.place([px * 1e-3, -py * 1e-3], dname, net_name=_edb_net(c["net"]), via_name="CP_" + c["ref"], rotation=rot, is_pin=False)
                vias = []
                for k, (vx, vy) in enumerate(c["gnd_vias_abs_mm"]):
                    vias.append(e.padstacks.place([vx * 1e-3, -vy * 1e-3], vdef, net_name=GND, via_name="CV_%s_%d" % (c["ref"], k)))
                # port pad -> first GND via; a second via (0805) is tied in parallel by a dummy-free approach: only via 0 carries the port reference, via 1 remains a GND via
                e.excitation_manager.create_circuit_port_on_pin(pad, vias[0], PORT_Z0, "N_" + c["ref"])
                pm.append({"port": len(pm) + 1, "name": "N_" + c["ref"], "comp": c["ref"], "pin": "pad1", "net": c["net"], "ref_comp": None, "ref_pin": "via", "dist_mm": c.get("pad1_to_via_mm"), "role": "NEWCAP"})
        for ref in sorted(disabled):   # disabled only after all ports exist (changing components earlier invalidated pin handles)
            e.components.instances[ref].enabled = False   # discrete model removed: its pads carry the port, lumped model applied in post-processing
        setup = e.siwave.add_siwave_syz_analysis(accuracy_level=1, distribution="decade_count", start_freq=a.start, stop_freq=a.stop, step_freq=a.per_decade, discrete_sweep=a.discrete)
        e.save()
        print("setup", setup.name if hasattr(setup, "name") else setup)
    finally:
        e.close()
    base = dst[:-5]
    ts = base + ".s%dp" % len(PORTS)
    with open(base + ".exec", "w") as f:      # siwave_ng exec file: SYZ simulation (ExecAcSim = AC with sources, fails: no sources), Touchstone export, save project
        f.write("ExecSyzSim\n")
        f.write('ExportTouchstone "%s"\n' % ts)
        f.write("SetNumCpus %d\n" % a.ncpu)
        f.write("SaveSiw\n")
    res = os.path.join(HERE, "..", "results")
    os.makedirs(res, exist_ok=True)
    with open(os.path.join(res, "port_map.json"), "w") as f:
        json.dump({"edb": dst, "z0": PORT_Z0, "touchstone": ts, "ports": pm}, f, indent=1)
    print("ports", len(pm), "touchstone ->", ts)
    for p in pm:
        print(p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
