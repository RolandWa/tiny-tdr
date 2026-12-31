@echo off
:: flash_tiny_tdr.bat - wgrywa firmware Tiny TDR (XIAO ESP32-C3) przez USB (esptool).
:: Uzycie (katalog firmware\): flash_tiny_tdr.bat [COMx]
::   bez portu: autodetekcja pierwszego urzadzenia Espressif (VID 0x303A) przez detect_port.py.
:: Wymaga: build_out\tiny_tdr_full.bin z build_wsl.py; Python z esptool i pyserial.
:: Parametry: -b 460800 = predkosc (baud) wgrywania; offset 0x0 = obraz pelny (bootloader+ptable+app).
:: Status: untested. ZMIENIA STAN plytki (nadpisuje flash) - uruchamiac swiadomie.
:: Tryb bootloadera: jesli brak portu, przytrzymaj BOOT na XIAO i podlacz USB.
setlocal enabledelayedexpansion
set PYTHON=C:\Users\RWache\AppData\Local\Programs\Python\Python312\python.exe
set PORT=%~1
if "%PORT%"=="" (
    for /f %%P in ('"%PYTHON%" "%~dp0detect_port.py"') do set PORT=%%P
    if "!PORT!"=="" (
        echo ERROR: nie znaleziono ESP32-C3. Podlacz plytke lub podaj COMx.
        exit /b 1
    )
    echo Auto-detected port: !PORT!
)
"%PYTHON%" -m esptool -p !PORT! -b 460800 --chip esp32c3 write_flash 0x0 "%~dp0build_out\tiny_tdr_full.bin"
