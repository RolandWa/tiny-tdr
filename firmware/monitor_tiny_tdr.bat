@echo off
:: monitor_tiny_tdr.bat - monitor szeregowy/debug Tiny TDR. Uzycie: monitor_tiny_tdr.bat [COMx] [opcje monitor_tiny_tdr.py]
:: Przyklad: monitor_tiny_tdr.bat COM12 --send "STATUS?" --seconds 3
set PYTHON=C:\Users\RWache\AppData\Local\Programs\Python\Python312\python.exe
"%PYTHON%" "%~dp0monitor_tiny_tdr.py" %*
