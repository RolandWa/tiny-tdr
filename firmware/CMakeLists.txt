# Tiny TDR firmware - top-level ESP-IDF project (ESP32-C3, ESP-IDF 5.x).
# Usage: idf.py set-target esp32c3 ; idf.py build   (see README.md). Do not flash without review.
# Derived in structure from wireless-esp8266-dap (CMake project + sdkconfig.defaults), but
# without CMSIS-DAP, WiFi, TCP, OpenOCD or gdb.
cmake_minimum_required(VERSION 3.16)
include($ENV{IDF_PATH}/tools/cmake/project.cmake)
project(tiny_tdr)
