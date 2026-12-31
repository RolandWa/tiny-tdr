#!/usr/bin/env python3
r"""
build_wsl.py - build the Tiny TDR firmware (ESP32-C3) in WSL Ubuntu with ESP-IDF.

Cel: kompilacja (domyslnie DEBUG) firmware\ w WSL, wg wzorca
wireless-esp8266-dap\build_WSL.py (IDF jest w WSL, nie na Windows).
Status: verified 2026-12-31 (build debug OK, tiny_tdr_full.bin 236.8 kB, IDF v6.1-dev w WSL Ubuntu; flash nie testowany).

Uzycie (z Windows, katalog firmware\):
    python build_wsl.py                 # build debug (IDF z --idf)
    python build_wsl.py --release       # bez CONFIG_ tuningu debug
    python build_wsl.py --clean         # usun katalog build przed budowa
    python build_wsl.py --idf v4.4.2    # inny IDF z ~/esp/esp-idf-<ver> (kod NIE buduje sie na 4.4: brak esp_adc/rmt_tx)
Z WSL: python3 build_wsl.py

Parametry:
  --idf   str   wersja IDF; domyslnie v6.1 = ~/esp/esp-idf (fallback, gdy brak
                ~/esp/esp-idf-<ver>). Python 3.10 shim tylko dla --idf v4*. Skutek: zla wersja = bledy API.
  --release     buduje bez opcji debug (domyslnie debug: -Og, log DEBUG, asserty).
  --clean       kasuje WYLACZNIE ~/build_tiny_tdr (katalog tymczasowy w WSL).
Wyjscie: ~/build_tiny_tdr (WSL), pelny obraz tiny_tdr_full.bin kopiowany do
firmware\build_out\ (bootloader 0x0 + ptable 0x8000 + app 0x10000).
Skutki: rsync repo do ~/tiny_tdr (sciezka bez spacji - kconfig/cmake nie znosza spacji).
Przyklad: python build_wsl.py --clean   -> kod wyjscia 0 i rozmiar w kB.
NIE flashuje (flash: flash_tiny_tdr.bat).
"""
import argparse, os, shutil, subprocess, sys

# --- Stale ---------------------------------------------------------------
IDF_DEFAULT = "v6.1"   # ~/esp/esp-idf = v6.1-dev (venv naprawiony: ~/esp/esp-idf/install.sh esp32c3, 2026-12-31); kod uzywa API 5.x+ (adc_oneshot, rmt_tx)
PY_SHIM = os.path.expanduser("~/idf_python_shim")  # python3->python3.10 (tworzy build_WSL.py z wireless); IDF 4.4 nie dziala z py3.14
IDF_TARGET = "esp32c3"          # XIAO ESP32-C3
BUILD_DIR = os.path.expanduser("~/build_tiny_tdr")   # katalog budowy w ext4 (szybki, bez spacji)
SRC_LINUX = os.path.expanduser("~/tiny_tdr")         # lustro zrodel bez spacji w sciezce
PROJECT_NAME = "tiny_tdr"       # nazwa projektu z CMakeLists.txt (sprawdz: project(...))
FLASH_OFFSETS = (("bootloader/bootloader.bin", "0x0"),   # offsety ESP32-C3 [V: docs wireless]
                 ("partition_table/partition-table.bin", "0x8000"),
                 (None, "0x10000"))                      # None = aplikacja <PROJECT_NAME>.bin


def relaunch_in_wsl():
    """Z Windows: przekieruj wywolanie do WSL ze sciezka /mnt/<dysk>/..."""
    if sys.platform != "win32":
        return
    drive, rest = os.path.splitdrive(os.path.abspath(__file__))
    wsl_path = "/mnt/" + drive[0].lower() + rest.replace("\\", "/")
    sys.exit(subprocess.run(["wsl", "python3", wsl_path] + sys.argv[1:]).returncode)


relaunch_in_wsl()


def run(cmd, **kw):
    print("  $", cmd if isinstance(cmd, str) else " ".join(cmd), flush=True)
    return subprocess.run(cmd, check=True, **kw)


def idf_dir(ver):
    """Zwraca sciezke IDF; wymaga export.sh."""
    for p in (f"~/esp/esp-idf-{ver}", "~/esp/esp-idf"):
        p = os.path.expanduser(p)
        if os.path.exists(os.path.join(p, "export.sh")):
            return p
    sys.exit(f"Brak IDF {ver} w ~/esp (zainstaluj wg wireless-esp8266-dap\\build_WSL.py).")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--idf", default=IDF_DEFAULT)
    ap.add_argument("--release", action="store_true")
    ap.add_argument("--clean", action="store_true")
    a = ap.parse_args()

    here = os.path.dirname(os.path.abspath(__file__))
    os.makedirs(SRC_LINUX, exist_ok=True)
    # rsync zrodel (bez build/, build_out/, sdkconfig - zawsze swieza konfiguracja)
    run(["rsync", "-a", "--delete", "--exclude=build/", "--exclude=build_out/",
         "--exclude=sdkconfig", "--exclude=sdkconfig.old", "--exclude=__pycache__/",
         "--exclude=tests/", here + "/", SRC_LINUX + "/"])
    if a.clean and os.path.isdir(BUILD_DIR):
        shutil.rmtree(BUILD_DIR)  # tylko wlasny katalog tymczasowy w WSL

    dbg = "" if a.release else "-D CMAKE_BUILD_TYPE=Debug "
    # export.sh + idf.py w jednej powloce bash (env nie przezywa miedzy procesami)
    shim = f'export PATH="{PY_SHIM}:$PATH"; ' if a.idf.startswith("v4") else ""  # python3.10 tylko dla IDF 4.x
    script = (f'{shim}. "{idf_dir(a.idf)}/export.sh" >/dev/null 2>&1 && '
              f'idf.py -C "{SRC_LINUX}" -B "{BUILD_DIR}" {dbg}set-target {IDF_TARGET} && '
              f'idf.py -C "{SRC_LINUX}" -B "{BUILD_DIR}" {dbg}build')
    run(["bash", "-c", script])

    # obraz pelny: bootloader + tablica partycji + aplikacja (merge przez esptool z IDF)
    out_dir = os.path.join(here, "build_out")
    os.makedirs(out_dir, exist_ok=True)
    full = os.path.join(out_dir, f"{PROJECT_NAME}_full.bin")
    parts = []
    for rel, off in FLASH_OFFSETS:
        parts += [off, os.path.join(BUILD_DIR, rel or f"{PROJECT_NAME}.bin")]
    merge = (f'{shim}. "{idf_dir(a.idf)}/export.sh" >/dev/null 2>&1 && '
             f'python -m esptool --chip {IDF_TARGET} merge_bin -o "{full}" ' + " ".join(f'"{p}"' for p in parts))
    run(["bash", "-c", merge])
    print(f"\n  {full}  {os.path.getsize(full)/1024:.1f} kB\n  Flash: flash_tiny_tdr.bat [COMx]")


if __name__ == "__main__":
    main()
