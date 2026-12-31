"""Wypisuje port COM pierwszego podlaczonego urzadzenia Espressif (VID 0x303A).
Uzycie: python detect_port.py  -> np. COM12, kod 1 gdy brak. Tylko odczyt.
Wymaga pyserial. Zrodlo: wireless-esp8266-dap\\detect_port.py (verified tam)."""
import sys
import serial.tools.list_ports

ESPRESSIF_VID = 0x303A  # identyfikator USB Espressif (USB-JTAG/CDC w ESP32-C3)
ports = sorted((p for p in serial.tools.list_ports.comports() if p.vid == ESPRESSIF_VID),
               key=lambda p: p.device)
if not ports:
    sys.exit(1)
print(ports[-1].device)
