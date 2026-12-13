# SPDX-FileCopyrightText: 2026 p4_lvgl contributors
# SPDX-License-Identifier: MIT

add_library(usermod_p4_dsi INTERFACE)
target_sources(usermod_p4_dsi INTERFACE
    ${CMAKE_CURRENT_LIST_DIR}/p4_dsi.c
    ${CMAKE_CURRENT_LIST_DIR}/runtime.c
    ${CMAKE_CURRENT_LIST_DIR}/thorvg_alloc.c
)
target_link_libraries(usermod_p4_dsi INTERFACE
    idf::esp_lcd
    idf::esp_hw_support
)
target_link_libraries(usermod INTERFACE usermod_p4_dsi)
