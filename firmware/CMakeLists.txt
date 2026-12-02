# Firmware propio de PLC_ESP32 V2 (ESP-IDF v6.1, ESP32-C6-MINI-1)
cmake_minimum_required(VERSION 3.22)

set(PROJECT_VER "0.2.0")
include($ENV{IDF_PATH}/tools/cmake/project.cmake)
idf_build_set_property(MINIMAL_BUILD ON)
project(plc_esp32_v2)
