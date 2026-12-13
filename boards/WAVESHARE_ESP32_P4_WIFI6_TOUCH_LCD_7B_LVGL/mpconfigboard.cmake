# SPDX-License-Identifier: MIT
# Keep all application/native-module settings outside the upstream board.
get_filename_component(P4_LVGL_BOARD_DIR "${CMAKE_CURRENT_LIST_DIR}" REALPATH)
get_filename_component(P4_BASE_BOARD_DIR
    "${P4_LVGL_BOARD_DIR}/../../../../ports/esp32/boards/WAVESHARE_ESP32_P4_WIFI6_TOUCH_LCD_7B"
    ABSOLUTE)
set(MICROPY_BOARD_DIR ${P4_BASE_BOARD_DIR})
include(${P4_BASE_BOARD_DIR}/mpconfigboard.cmake)
set(MICROPY_BOARD_DIR ${P4_LVGL_BOARD_DIR})
include(${P4_LVGL_BOARD_DIR}/../../board.cmake)
