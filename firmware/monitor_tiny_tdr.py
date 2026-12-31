#!/usr/bin/env python3
r"""
monitor_tiny_tdr.py - prosty monitor szeregowy (debug) Tiny TDR przez USB-CDC (XIAO ESP32-C3).

Cel: podglad logow debug firmware (ESP_LOG) i wysylanie komend (STATUS?, GEN:STEP 10 ...).
Uzycie (Windows, Python z pyserial):
    python monitor_tiny_tdr.py [COMx] [--baud 115200] [--send "STATUS?"] [--seconds 10]
  COMx      port; bez portu: autodetekcja (VID 0x303A, jak detect_port.py).
  --baud    int, domyslnie 115200 (USB-CDC ignoruje predkosc; wartosc tylko formalna).
  --send    komenda wyslana po otwarciu portu (zakonczona \n).
  --seconds float, czas nasluchu przed zakonczeniem; 0 = do Ctrl+C. Domyslnie 0.
Przyklad: python monitor_tiny_tdr.py --send "STATUS?" --seconds 3   (kod 0; 2 = brak portu)
Status: untested (brak plytki podczas pisania). Tylko odczyt/komendy; nic nie flashuje.
Uwaga: gdy plytka w deep sleep, port znika - wybudz przyciskiem; zmienia stan tylko przez wyslane komendy.
"""
import argparse, sys, time
import serial, serial.tools.list_ports

ESPRESSIF_VID = 0x303A  # USB VID Espressif (USB-Serial-JTAG ESP32-C3)

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("port", nargs="?")
ap.add_argument("--baud", type=int, default=115200)
ap.add_argument("--send")
ap.add_argument("--seconds", type=float, default=0.0)
a = ap.parse_args()
port = a.port
if not port:
    found = sorted(p.device for p in serial.tools.list_ports.comports() if p.vid == ESPRESSIF_VID)
    if not found:
        sys.exit(2)
    port = found[-1]
print("port", port, flush=True)
with serial.Serial(port, a.baud, timeout=0.2) as ser:
    if a.send:
        ser.write((a.send + "\n").encode())
    t0 = time.time()
    try:
        while a.seconds == 0 or time.time() - t0 < a.seconds:
            d = ser.read(256)
            if d:
                sys.stdout.write(d.decode(errors="replace")); sys.stdout.flush()
    except KeyboardInterrupt:
        pass
